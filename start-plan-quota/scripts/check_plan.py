#!/usr/bin/env python3
"""Tell whether the Z.AI Start Plan can carry a subagent launch right now.

The ZCode desktop app asks the plan for its balance and logs the whole response.
This script takes the newest of those records, subtracts what was spent on the
plan since, compares the rest with what the requested agents usually consume,
and names the subagent type to launch: the ``-start`` twin that runs on the
free plan, or the regular agent that runs on the paid coding plan.

The plan carries three streams at once wherever they were opened, so the script
counts the streams already open on it in every session and gives the free plan
only to as many of the requested agents as fit.

Exit codes: 0 at least one ``-start`` twin, 1 the regular agents,
2 cannot tell.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sqlite3
import sys
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path

PROVIDER_ID = "account:zai-start-plan"
DEFAULT_MODEL = "glm-5.3-flash"
TWIN_SUFFIX = "-start"
AGENT_DB_PREFIX = "zcode-"

# Plan units charged per token counted by ZCode. Measured over several grants
# in November 2026: 1.13 to 1.40, cache reads are not discounted.
METERING_FACTOR = 1.3
# A launch is admitted when the remainder covers this share of the agent's past runs.
APPETITE_QUANTILE = 0.9
# Agents the plan carries at once; a fourth is refused with ``user concurrency limit exceeded``.
MAX_PARALLEL = 3
# An unfinished run that wrote nothing for this long is not believed alive: the app
# was closed or restarted before it could record the outcome. A living run can stay
# silent for one model request (13 minutes seen) or one tool call (10 minutes at most).
STALE_AFTER_MS = 30 * 60 * 1000
# The last moment time.strftime prints: the end of year 9999. A later timestamp in a record is no time.
MAX_TIME_MS = 253402300799 * 1000
# A session title is shown this long.
TITLE_LENGTH = 48
# Characters that reorder or hide text; they are dropped from everything printed.
BIDI_CONTROLS = frozenset("\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
# An agent type or a model as the report may name it: one word, so it cannot forge a line.
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")

DONE_LABEL = "billing/balance 请求完成 "
FAIL_LABEL = "billing/balance 请求失败 "
LOG_LINE_TIME = "%Y-%m-%d %H:%M:%S"
LOG_LINE_TIME_LENGTH = 19

EXIT_TWIN = 0
EXIT_REGULAR = 1
EXIT_UNKNOWN = 2


@dataclass(frozen=True)
class Reading:
    """A successful balance response as the desktop app logged it."""

    at_ms: int  # server time of the response
    data: dict  # payload.data
    failed_after: bool  # the app's later request failed, so nothing newer is known
    source: str


@dataclass(frozen=True)
class Plan:
    state: str
    reason: str
    name: str = ""
    models: tuple[str, ...] = ()
    granted: int = 0
    used: int = 0
    available: int = 0  # at the time of the reading
    usable_from_ms: int | None = None
    expires_ms: int | None = None


@dataclass(frozen=True)
class Need:
    """Plan units one launch of an agent usually takes; both figures are ``None``
    when the agent's history could not be read."""

    agent: str
    runs: int | None  # past runs the figure comes from; 0 means there is no history
    need: int | None


@dataclass(frozen=True)
class Stream:
    """A model stream open on the plan: a subagent run at work or a session mid-step."""

    session: str
    kind: str  # ``agent`` for a subagent run, ``session`` for anything else
    name: str  # what the report calls it: the agent type or ``main session``
    owner: str  # the session it belongs to: the run's parent, or the session itself
    owner_title: str
    opened_ms: int  # when the run started or the step opened
    active_ms: int  # last write to the session


@dataclass(frozen=True)
class Verdict:
    state: str
    reason: str
    agents: tuple[str, ...]
    plan: Plan
    reading: Reading
    spent_since: int | None  # tokens ZCode counted on the plan after the reading
    needs: tuple[Need, ...]
    running: tuple[Stream, ...] | None  # streams open on the plan, from every session
    stalled: int | None  # unfinished streams on the plan silent for too long to be believed alive
    now_ms: int
    usable: bool
    twins: int  # how many of ``agents`` the plan carries: the first ones

    def launch_types(self) -> tuple:
        """Subagent types to launch: the first ``twins`` agents as twins, the rest on the paid plan."""
        return tuple(agent + (TWIN_SUFFIX if i < self.twins else "") for i, agent in enumerate(self.agents))


def _items(value) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _number(value) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def _int(value) -> int:
    number = _number(value)
    return 0 if number is None else int(number)


def _is_time(seconds: float) -> bool:
    return 0 <= seconds * 1000 <= MAX_TIME_MS


def _ms(seconds) -> int | None:
    """Seconds since the epoch as milliseconds; ``None`` when the field is absent.

    A number that is no time at all (not finite, negative, beyond year 9999) is an
    error: the record cannot be trusted, and the caller gets ``EXIT_UNKNOWN``.
    """
    number = _number(seconds)
    if number is None:
        return None
    if not _is_time(number):
        raise ValueError(f"timestamp out of range: {seconds!r}")
    return int(number * 1000)


def _at_ms(value) -> int | None:
    """A moment of a session record, already in milliseconds; ``None`` when the field
    is absent or no time. A single malformed stream is skipped, not the whole verdict."""
    number = _number(value)
    return int(number) if number is not None and 0 <= number <= MAX_TIME_MS else None


def _line(text) -> str:
    """Text for the report, on one line: line breaks become spaces, control
    characters, surrogates and bidirectional overrides are dropped, so nothing
    forges a line and nothing fails on the way to stdout."""
    kept = (" " if ch in "\n\r\t\v\f" else "" if unicodedata.category(ch) in ("Cc", "Cs") or ch in BIDI_CONTROLS
            else ch for ch in ("" if text is None else str(text)))
    return " ".join("".join(kept).split())


def _print(text: str) -> None:
    """``print`` for a stdout that may not carry every character: what it cannot
    encode turns into ``?`` instead of a traceback."""
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    handler = getattr(sys.stdout, "errors", None) or "strict"
    print(text.encode(encoding, "replace" if handler == "strict" else handler).decode(encoding, "replace"))


def _data(record: dict) -> dict | None:
    """``payload.data`` of a balance record, when it is an object."""
    payload = record.get("payload")
    data = payload.get("data") if isinstance(payload, dict) else None
    return data if isinstance(data, dict) else None


def _short(title: str) -> str:
    """A session title as the report shows it."""
    return title if len(title) <= TITLE_LENGTH else title[:TITLE_LENGTH - 1].rstrip() + "…"


def parse_record(line: str) -> tuple[bool, dict] | None:
    """``(succeeded, record)`` for a balance line about the plan, else ``None``."""
    for succeeded, label in ((True, DONE_LABEL), (False, FAIL_LABEL)):
        start = line.find(label)
        if start < 0:
            continue
        try:
            record = json.JSONDecoder().raw_decode(line[start + len(label):])[0]
        except ValueError:
            continue
        if isinstance(record, dict) and record.get("providerId") == PROVIDER_ID:
            return succeeded, record
    return None


def reading_time_ms(record: dict, line: str) -> int | None:
    data = _data(record)
    server_time = _ms(data.get("server_time")) if data is not None else None
    if server_time is not None:
        return server_time
    try:
        return int(time.mktime(time.strptime(line[1:1 + LOG_LINE_TIME_LENGTH], LOG_LINE_TIME)) * 1000)
    except (ValueError, OverflowError):
        return None


def latest_reading(log_dir: Path, files_to_scan: int) -> Reading | None:
    """The newest balance record for the plan; the newest logs are read first."""
    failed_after = False
    for path in sorted(log_dir.glob("*.log"))[-files_to_scan:][::-1]:
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in reversed(lines):
            if PROVIDER_ID not in line:
                continue
            parsed = parse_record(line)
            if parsed is None:
                continue
            succeeded, record = parsed
            if not succeeded:
                failed_after = True
                continue
            data = _data(record)
            at_ms = reading_time_ms(record, line)
            if data is not None and at_ms is not None:
                return Reading(at_ms, data, failed_after, path.name)
    return None


def _same_plan(balance: dict, plan: dict) -> bool:
    if balance.get("user_plan_id") and plan.get("user_plan_id"):
        return balance["user_plan_id"] == plan["user_plan_id"]
    return balance.get("plan_id") == plan.get("plan_id")


def _covers(balance: dict, model: str) -> bool:
    capabilities = [str(c).lower() for c in balance.get("capabilities") or []]
    return not capabilities or f"model:{model.lower()}" in capabilities


def _models(balance: dict) -> list[str]:
    """Models the balance's capabilities name, lowercased and on one line each."""
    return [model for c in balance.get("capabilities") or [] if isinstance(c, str) and c.lower().startswith("model:")
            if (model := _line(c.split(":", 1)[1]).lower())]


def _available(balance: dict) -> int:
    if _number(balance.get("available_units")) is not None:
        return _int(balance["available_units"])
    if _number(balance.get("remaining_units")) is not None:
        return _int(balance["remaining_units"])
    return max(0, _int(balance.get("total_units")) - _int(balance.get("used_units")))


def assess_plan(data: dict, model: str, now_ms: int) -> Plan:
    """State of the grant as a balance response describes it."""
    plans = _items(data.get("plans"))
    if not plans:
        return Plan("no_plan", "no plan is granted to this account at the moment")
    active = [p for p in plans if str(p.get("status", "")).lower() == "active"]
    if not active:
        statuses = ", ".join(sorted({_line(str(p.get("status"))) for p in plans}))
        return Plan("inactive", f"the plan status is {statuses}")

    balances = _items(data.get("balances"))
    live, starting, ending = [], [], []
    for plan in active:
        own = [b for b in balances if _same_plan(b, plan)]
        effective = [v for v in (_ms(e.get("effective_at")) for e in _items(plan.get("entitlements"))) if v is not None]
        ends = _ms(plan.get("ends_at"))
        if ends is None:
            ends = max((_ms(b.get("expires_at")) for b in own if _ms(b.get("expires_at")) is not None), default=None)
        entry = (plan, own, ends, min(effective) if effective else None)
        if effective and min(effective) > now_ms:
            starting.append(entry)
        elif entry[2] is not None and entry[2] <= now_ms:
            ending.append(entry)
        else:
            live.append(entry)

    def ends_at(bucket) -> int | None:
        return max((entry[2] for entry in bucket if entry[2] is not None), default=None)

    if not live:
        if starting:
            return Plan("pending", "the plan is not in effect yet",
                        usable_from_ms=min(entry[3] for entry in starting), expires_ms=ends_at(starting))
        if ending:
            return Plan("expired", "the plan is over", expires_ms=ends_at(ending))
        return Plan("no_balance", "the plan is active but has nothing to spend")

    name = _line(str(live[0][0].get("name") or live[0][0].get("plan_id") or ""))
    models = tuple(sorted({model for _, own, _, _ in live for b in own for model in _models(b)}))
    own = [b for _, bs, _, _ in live for b in bs]
    expires_ms = ends_at(live)
    if own and not any(_covers(b, model) for b in own):
        return Plan("model_not_covered", f"the grant covers {', '.join(models) or 'other models'}, not {model}",
                    name=name, models=models, expires_ms=expires_ms)
    covered = [b for b in own if _covers(b, model)]
    return Plan("active", "", name=name, models=models,
                granted=sum(_int(b.get("total_units")) for b in covered),
                used=sum(_int(b.get("used_units")) for b in covered),
                available=sum(_available(b) for b in covered),
                expires_ms=expires_ms)


def _open_db(db_path: Path) -> sqlite3.Connection | None:
    if not db_path.is_file():
        return None
    try:
        return sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True, timeout=2)
    except sqlite3.Error:
        return None


def spent_since(db_path: Path, since_ms: int) -> int | None:
    """Tokens ZCode counted on the plan after the reading; ``None`` when unknown."""
    db = _open_db(db_path)
    if db is None:
        return None
    try:
        row = db.execute(
            "select sum(computed_total_tokens) from model_usage where provider_id = ? and started_at > ?",
            (PROVIDER_ID, since_ms),
        ).fetchone()
    except sqlite3.Error:
        return None
    finally:
        db.close()
    return _int(row[0]) if row else 0


def past_runs(db_path: Path, agent: str) -> list[int] | None:
    """Tokens of every finished run of the agent or of its ``-start`` twin."""
    db = _open_db(db_path)
    if db is None:
        return None
    names = tuple(prefix + name for name in (agent, agent + TWIN_SUFFIX) for prefix in ("", AGENT_DB_PREFIX))
    try:
        rows = db.execute(
            "select session_id, sum(computed_total_tokens) from model_usage "
            "where query_source = 'subagent' and agent in (?, ?, ?, ?) group by session_id",
            names,
        ).fetchall()
    except sqlite3.Error:
        return None
    finally:
        db.close()
    return [_int(total) for _, total in rows if total]


def quantile(values: list[int], q: float) -> int:
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    low = math.floor(position)
    high = min(low + 1, len(ordered) - 1)
    return round(ordered[low] + (ordered[high] - ordered[low]) * (position - low))


def need_for(db_path: Path, agent: str) -> Need:
    """The need; its figures are ``None`` when the history could not be read."""
    runs = past_runs(db_path, agent)
    if runs is None:
        return Need(agent, None, None)
    if not runs:
        return Need(agent, 0, 0)
    return Need(agent, len(runs), math.ceil(quantile(runs, APPETITE_QUANTILE) * METERING_FACTOR))


def base_name(agent: str) -> str:
    """``explorer`` for both ``explorer`` and its ``explorer-start`` twin."""
    return agent[: -len(TWIN_SUFFIX)] if agent.endswith(TWIN_SUFFIX) else agent


# One row per session that may have a stream open. The plan is read from the
# model selection stored at launch or chosen later, the agent type from the
# prompt message; both exist before the first model request completes.
STREAMS_SQL = """
select s.id, s.task_type, coalesce(s.parent_id, ''), coalesce(p.title, ''), s.title,
       s.time_created, s.time_updated, s.last_outcome,
       coalesce((select case when json_valid(e.data) then json_extract(e.data, '$.modelSelection.providerId') end
                  from session_entry e where e.session_id = s.id and e.type = 'runtime/model_selection'
                  order by e.time_created desc limit 1),
                (select m.provider_id from model_usage m where m.session_id = s.id
                  order by m.started_at desc limit 1), ''),
       coalesce((select case when json_valid(m.data) then json_extract(m.data, '$.agent') end from message m
                  where m.session_id = s.id
                    and case when json_valid(m.data) then json_extract(m.data, '$.agent') end is not null
                  order by m.sequence limit 1),
                (select m.agent from model_usage m where m.session_id = s.id
                  order by m.started_at desc limit 1), ''),
       (select case when json_valid(m.data) then json_extract(m.data, '$.role') end from message m
          where m.session_id = s.id order by m.sequence desc limit 1),
       (select case when json_valid(m.data) then json_extract(m.data, '$.time.completed') end from message m
          where m.session_id = s.id order by m.sequence desc limit 1),
       (select case when json_valid(m.data) then json_extract(m.data, '$.time.created') end from message m
          where m.session_id = s.id order by m.sequence desc limit 1)
from session s left join session p on p.id = s.parent_id
where (s.task_type = 'subagent_child' and s.last_outcome is null) or s.time_updated > ?
"""


def active_streams(db_path: Path, now_ms: int) -> tuple[list[Stream], int] | None:
    """``(streams open on the plan, unfinished ones silent for too long)``; ``None`` when unknown.

    A session has a stream open while its last message is an assistant message
    that has not completed. A subagent run counts from the moment it starts:
    its outcome is written when its turn ends, and an agent continued later
    keeps the old outcome while the new turn runs.
    """
    db = _open_db(db_path)
    if db is None:
        return None
    try:
        rows = db.execute(STREAMS_SQL, (now_ms - STALE_AFTER_MS,)).fetchall()
    except sqlite3.Error:
        return None
    finally:
        db.close()
    live, stalled = [], 0
    for session, kind, parent, parent_title, title, raw_created, raw_active, outcome, provider, agent, role, completed, opened in rows:
        created, active = _at_ms(raw_created), _at_ms(raw_active)
        if created is None or active is None:
            continue  # cannot be placed in time, so it is counted nowhere
        step_open = role == "assistant" and completed is None
        if provider != PROVIDER_ID or not (step_open or (kind == "subagent_child" and outcome is None)):
            continue
        if active <= now_ms - STALE_AFTER_MS:
            stalled += 1
        elif kind == "subagent_child":
            live.append(Stream(session, "agent", _line(str(agent).removeprefix(AGENT_DB_PREFIX)) or "?",
                               parent, _line(parent_title), created, active))
        else:
            name = "main session" if kind in ("interactive", "fork") else _line(kind.replace("_", " "))
            live.append(Stream(session, "session", name, session, _line(title), _at_ms(opened) or created, active))
    live.sort(key=lambda stream: stream.opened_ms)
    return live, stalled


def _unreadable(spent: int | None, needs: tuple[Need, ...], running: tuple[Stream, ...] | None) -> str:
    """Why the session database cannot settle an active plan; empty when it can."""
    unknown = [what for what, known in (("what was spent since the reading", spent is not None),
                                        ("the agents' past runs", all(need.need is not None for need in needs)),
                                        ("the streams open on the plan", running is not None)) if not known]
    if not unknown:
        return ""
    joined = ", ".join(unknown[:-1]) + " and " + unknown[-1] if len(unknown) > 1 else unknown[0]
    return (f"the session database could not be read, so {joined} "
            f"{'are' if len(unknown) > 1 else 'is'} unknown")


def decide(reading: Reading, plan: Plan, agents: list[str], needs: tuple[Need, ...],
           spent: int | None, running: tuple[Stream, ...] | None, stalled: int | None, now_ms: int) -> Verdict:
    """The verdict. What the session database did not tell (``None``) withholds an
    active plan; every other state is the plan's own, whatever the database says."""
    state, reason, twins = plan.state, plan.reason, 0
    if state == "active":
        unreadable = _unreadable(spent, needs, running)
        if unreadable:
            state, reason = "unchecked", unreadable
        else:
            spent_units = math.ceil(spent * METERING_FACTOR)
            estimated = plan.available - spent_units
            required = sum(need.need for need in needs)
            free = max(0, MAX_PARALLEL - len(running))
            if estimated <= 0:
                state, reason = "exhausted", (f"{plan.available:,} were left at the reading "
                                              f"and about {spent_units:,} were spent after it")
            elif required and estimated < required:
                state, reason = "too_thin", (f"about {estimated:,} are left, less than the {required:,} "
                                             "this launch usually takes")
            elif not free:
                state, reason = "busy", (f"{len(running)} streams are already open on the plan "
                                         f"and it carries {MAX_PARALLEL} at most")
            else:
                twins = min(free, len(agents))
                if twins < len(agents):
                    rest = agents[twins:]
                    reason = (f"{len(running)} of {MAX_PARALLEL} slots are taken, so {', '.join(rest)} "
                              f"{'runs' if len(rest) == 1 else 'run'} on the paid plan")
    return Verdict(state, reason, tuple(agents), plan, reading, spent, needs,
                   running, stalled, now_ms, state == "active", twins)


def _name(value: str, what: str) -> str:
    if not NAME.fullmatch(value):
        raise ValueError(f"{value!r} is not a valid {what}")
    return value


def evaluate(log_dir: Path, db_path: Path, agents: list[str], model: str = DEFAULT_MODEL,
             files_to_scan: int = 4, now_ms: int | None = None) -> Verdict | None:
    """Verdict for launching the agents, or ``None`` when no balance record exists."""
    now = int(time.time() * 1000) if now_ms is None else now_ms
    _name(model, "model")
    agents = list(dict.fromkeys(_name(base_name(agent), "agent type") for agent in agents))
    reading = latest_reading(log_dir, files_to_scan)
    if reading is None:
        return None
    plan = assess_plan(reading.data, model, now)
    spent = spent_since(db_path, reading.at_ms)
    needs = tuple(need_for(db_path, agent) for agent in agents)
    counted = active_streams(db_path, now)
    # A database that cannot be read must not pass for "nothing was spent on the plan".
    running, stalled = (None, None) if counted is None else (tuple(counted[0]), counted[1])
    return decide(reading, plan, agents, needs, spent, running, stalled, now)


def format_duration(ms: int) -> str:
    hours, rest = divmod(ms // 1000, 3600)
    minutes, seconds = divmod(rest, 60)
    if hours:
        return f"{hours} h {minutes} min"
    if minutes:
        return f"{minutes} min {seconds} s"
    return f"{seconds} s"


def format_time(ms: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ms / 1000))


def format_iso(ms: int | None) -> str | None:
    return None if ms is None else time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(ms / 1000))


def _where(stream: Stream) -> str:
    """The session an open stream belongs to, as the reader sees it."""
    if stream.owner == os.environ.get("ZCODE_SESSION_ID"):
        return "this session"
    if not stream.owner_title:
        return f"session {stream.owner}"
    return f'session "{_short(stream.owner_title)}"'


def render(verdict: Verdict) -> str:
    plan, reading = verdict.plan, verdict.reading
    lines = [f"start plan: {verdict.state.upper()}" + (f"  ({plan.name})" if plan.name else "")]
    if plan.models:
        lines.append(f"  models:    {', '.join(plan.models)}")
    if plan.state == "active":
        if verdict.spent_since is None:
            spent = "unknown"
        elif verdict.spent_since == 0:
            spent = "none"
        else:
            units = math.ceil(verdict.spent_since * METERING_FACTOR)
            spent = f"{verdict.spent_since:,} tokens x{METERING_FACTOR} = {units:,} units"
        age = format_duration(max(0, verdict.now_ms - reading.at_ms))
        lines.append(f"  reading:   {format_time(reading.at_ms)}, {age} ago; spent since: {spent}")
        lines.append(f"  available: {plan.available:,} of {plan.granted:,}")
        if verdict.running:
            lines.append(f"  running:   {len(verdict.running)} of {MAX_PARALLEL} slots taken")
            for stream in verdict.running:
                lines.append(f"    {stream.name:<15}for {format_duration(max(0, verdict.now_ms - stream.opened_ms))}  {_where(stream)}")
        elif verdict.running is None:
            lines.append("  running:   unknown")
    if plan.usable_from_ms is not None:
        lines.append(f"  starts:    {format_time(plan.usable_from_ms)}")
    if plan.expires_ms is not None:
        left = plan.expires_ms - verdict.now_ms
        when = f"in {format_duration(left)}" if left > 0 else f"{format_duration(-left)} ago"
        lines.append(f"  expires:   {format_time(plan.expires_ms)} ({when})")
    if verdict.stalled:
        streams = "streams are" if verdict.stalled != 1 else "stream is"
        lines.append(f"  note:      {verdict.stalled} unfinished {streams} on the plan, silent for over "
                     f"{STALE_AFTER_MS // 60_000} min, and not counted")
    for note in filter(None, (verdict.reason, "the app's later balance request failed; this reading may be outdated"
                                if reading.failed_after else "")):
        lines.append(f"  note:      {note}")
    for need in verdict.needs:
        if need.need is None:
            lines.append(f"  {need.agent + ':':<12}unknown (the agent's history could not be read)")
            continue
        basis = f"p{int(APPETITE_QUANTILE * 100)} of {need.runs} runs" if need.runs else "no history"
        lines.append(f"  {need.agent + ':':<12}{need.need:,} needed ({basis})")
    if verdict.agents:
        lines.append("verdict: launch " + ", ".join(verdict.launch_types()))
    else:
        lines.append("verdict: start plan is " + ("usable" if verdict.usable else "not usable"))
    return "\n".join(lines)


def to_dict(verdict: Verdict) -> dict:
    plan = verdict.plan
    return {
        "state": verdict.state,
        "usable": verdict.usable,
        "reason": verdict.reason,
        "launch": list(verdict.launch_types()),
        "plan": {
            "name": plan.name,
            "models": list(plan.models),
            "granted": plan.granted,
            "used_at_reading": plan.used,
            "available_at_reading": plan.available,
            "usable_from": format_iso(plan.usable_from_ms),
            "expires": format_iso(plan.expires_ms),
        },
        "reading": {
            "at": format_iso(verdict.reading.at_ms),
            "source": verdict.reading.source,
            "request_failed_after": verdict.reading.failed_after,
        },
        "spent_since_tokens": verdict.spent_since,
        "needs": [{"agent": need.agent, "runs": need.runs, "need": need.need} for need in verdict.needs],
        # ``None`` where the database could not be read: never a zero that reads as "nothing"
        "slots": None if verdict.running is None else {"limit": MAX_PARALLEL, "taken": len(verdict.running),
                                                      "free": max(0, MAX_PARALLEL - len(verdict.running))},
        "running": None if verdict.running is None else [
            {"kind": stream.kind, "name": stream.name, "session": stream.session,
             "owner": stream.owner, "owner_title": _short(stream.owner_title),
             "opened": format_iso(stream.opened_ms), "active": format_iso(stream.active_ms)}
            for stream in verdict.running],
        "stalled": verdict.stalled,
    }


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    default_zcode = os.environ.get("ZCODE_HOME", str(Path.home() / ".zcode"))
    parser = argparse.ArgumentParser(description="Tell whether the Z.AI Start Plan can carry a subagent launch.")
    parser.add_argument("agents", nargs="*", metavar="AGENT",
                        help="agent types about to be launched, e.g. explorer fixer; "
                             "a -start twin name stands for its base agent")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"model the launch needs (default: {DEFAULT_MODEL})")
    parser.add_argument("--json", action="store_true", help="print the verdict as JSON")
    parser.add_argument("--zcode-dir", default=default_zcode, help="ZCode data directory (default: $ZCODE_HOME or ~/.zcode)")
    parser.add_argument("--log-dir", help="app log directory (default: <zcode-dir>/v2/logs)")
    parser.add_argument("--db", help="session database (default: <zcode-dir>/cli/db/db.sqlite)")
    parser.add_argument("--log-files", type=int, default=4, help="how many newest daily logs to search (default: 4)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None, now_ms: int | None = None) -> int:
    args = parse_args(argv)
    zcode_dir = Path(args.zcode_dir)
    log_dir = Path(args.log_dir) if args.log_dir else zcode_dir / "v2" / "logs"
    db_path = Path(args.db) if args.db else zcode_dir / "cli" / "db" / "db.sqlite"
    try:  # an agent runs this: say what went wrong instead of crashing
        verdict = evaluate(log_dir, db_path, args.agents, args.model, args.log_files, now_ms)
        if verdict is not None:
            _print(json.dumps(to_dict(verdict), ensure_ascii=False, indent=2) if args.json else render(verdict))
            return EXIT_TWIN if verdict.usable else EXIT_REGULAR
        failure = "no balance record for the plan"
    except Exception as error:
        failure = f"{type(error).__name__}: {error}"
    try:
        _print(_line(f"start plan: UNKNOWN - {failure} (logs: {log_dir})"))
    except OSError:  # nobody is reading; the exit code still says it
        pass
    return EXIT_UNKNOWN


if __name__ == "__main__":
    raise SystemExit(main())
