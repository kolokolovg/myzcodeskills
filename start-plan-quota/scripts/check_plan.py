#!/usr/bin/env python3
"""Tell whether the Z.AI Start Plan can carry a subagent launch right now.

The ZCode desktop app asks the plan for its balance and logs the whole response.
This script takes the newest of those records, subtracts what was spent on the
plan since, compares the rest with what the requested agents usually consume,
and names the subagent type to launch: the ``-start`` twin that runs on the
free plan, or the regular agent that runs on the paid coding plan.

Exit codes: 0 launch the ``-start`` twin, 1 launch the regular agent,
2 cannot tell.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

PROVIDER_ID = "account:zai-start-plan"
DEFAULT_MODEL = "glm-5.3-flash"
TWIN_SUFFIX = "-start"
AGENT_DB_PREFIX = "zcode-"

# Plan units charged per token counted by ZCode. Measured over five grants in
# November 2026: 1.13 to 1.40, cache reads are not discounted.
METERING_FACTOR = 1.3
# A launch is admitted when the remainder covers this share of the agent's past runs.
APPETITE_QUANTILE = 0.9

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
    """Plan units one launch of an agent usually takes."""

    agent: str
    runs: int  # past runs the figure comes from; 0 means there is no history
    need: int


@dataclass(frozen=True)
class Verdict:
    state: str
    reason: str
    agents: tuple[str, ...]
    plan: Plan
    reading: Reading
    spent_since: int | None  # tokens ZCode counted on the plan after the reading
    needs: tuple[Need, ...]
    now_ms: int
    usable: bool

    def launch_types(self) -> tuple:
        """Subagent types to launch: the twins on a usable plan, the regular ones otherwise."""
        suffix = TWIN_SUFFIX if self.usable else ""
        return tuple(agent + suffix for agent in self.agents)


def _items(value) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _number(value) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def _int(value) -> int:
    number = _number(value)
    return 0 if number is None else int(number)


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
    data = (record.get("payload") or {}).get("data")
    server_time = _number(data.get("server_time")) if isinstance(data, dict) else None
    if server_time is not None:
        return int(server_time * 1000)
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
            data = (record.get("payload") or {}).get("data")
            at_ms = reading_time_ms(record, line)
            if isinstance(data, dict) and at_ms is not None:
                return Reading(at_ms, data, failed_after, path.name)
    return None


def _same_plan(balance: dict, plan: dict) -> bool:
    if balance.get("user_plan_id") and plan.get("user_plan_id"):
        return balance["user_plan_id"] == plan["user_plan_id"]
    return balance.get("plan_id") == plan.get("plan_id")


def _covers(balance: dict, model: str) -> bool:
    capabilities = [str(c).lower() for c in balance.get("capabilities") or []]
    return not capabilities or f"model:{model.lower()}" in capabilities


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
        statuses = ", ".join(sorted({str(p.get("status")) for p in plans}))
        return Plan("inactive", f"the plan status is {statuses}")

    balances = _items(data.get("balances"))
    live, starting, ending = [], [], []
    for plan in active:
        own = [b for b in balances if _same_plan(b, plan)]
        effective = [v for v in (_number(e.get("effective_at")) for e in _items(plan.get("entitlements"))) if v is not None]
        ends = _number(plan.get("ends_at"))
        if ends is None:
            ends = max((_number(b.get("expires_at")) for b in own if _number(b.get("expires_at")) is not None), default=None)
        entry = (plan, own, None if ends is None else int(ends * 1000), int(min(effective) * 1000) if effective else None)
        if effective and min(effective) * 1000 > now_ms:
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

    name = str(live[0][0].get("name") or live[0][0].get("plan_id") or "")
    models = tuple(sorted({str(c).split(":", 1)[1].lower()
                           for _, own, _, _ in live for b in own for c in b.get("capabilities") or []
                           if isinstance(c, str) and c.lower().startswith("model:")}))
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
    runs = past_runs(db_path, agent)
    if not runs:
        return Need(agent, 0, 0)
    return Need(agent, len(runs), math.ceil(quantile(runs, APPETITE_QUANTILE) * METERING_FACTOR))


def base_name(agent: str) -> str:
    """``explorer`` for both ``explorer`` and its ``explorer-start`` twin."""
    return agent[: -len(TWIN_SUFFIX)] if agent.endswith(TWIN_SUFFIX) else agent


def decide(reading: Reading, plan: Plan, agents: list[str], needs: tuple[Need, ...],
           spent: int | None, now_ms: int) -> Verdict:
    state, reason = plan.state, plan.reason
    if state == "active":
        spent_units = 0 if spent is None else math.ceil(spent * METERING_FACTOR)
        estimated = plan.available - spent_units
        required = sum(need.need for need in needs)
        if estimated <= 0:
            state, reason = "exhausted", (f"{plan.available:,} were left at the reading "
                                          f"and about {spent_units:,} were spent after it")
        elif required and estimated < required:
            state, reason = "too_thin", (f"about {estimated:,} are left, less than the {required:,} "
                                         "this launch usually takes")
    return Verdict(state, reason, tuple(agents), plan, reading,
                   spent, needs, now_ms, state == "active")


def evaluate(log_dir: Path, db_path: Path, agents: list[str], model: str = DEFAULT_MODEL,
             files_to_scan: int = 4, now_ms: int | None = None) -> Verdict | None:
    """Verdict for launching the agents, or ``None`` when no balance record exists."""
    now = int(time.time() * 1000) if now_ms is None else now_ms
    agents = list(dict.fromkeys(base_name(agent) for agent in agents))
    reading = latest_reading(log_dir, files_to_scan)
    if reading is None:
        return None
    plan = assess_plan(reading.data, model, now)
    spent, needs = None, ()
    if plan.state == "active":
        spent = spent_since(db_path, reading.at_ms)
        needs = tuple(need_for(db_path, agent) for agent in agents)
    return decide(reading, plan, agents, needs, spent, now)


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
    if plan.usable_from_ms is not None:
        lines.append(f"  starts:    {format_time(plan.usable_from_ms)}")
    if plan.expires_ms is not None:
        left = plan.expires_ms - verdict.now_ms
        when = f"in {format_duration(left)}" if left > 0 else f"{format_duration(-left)} ago"
        lines.append(f"  expires:   {format_time(plan.expires_ms)} ({when})")
    for note in filter(None, (plan.reason, "the app's later balance request failed; this reading may be outdated"
                                if reading.failed_after else "")):
        lines.append(f"  note:      {note}")
    for need in verdict.needs:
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
    try:
        verdict = evaluate(log_dir, db_path, args.agents, args.model, args.log_files, now_ms)
    except Exception as error:  # an agent runs this: say what went wrong instead of crashing
        verdict, failure = None, f"{type(error).__name__}: {error}"
    else:
        failure = "no balance record for the plan"
    if verdict is None:
        print(f"start plan: UNKNOWN - {failure} (logs: {log_dir})")
        return EXIT_UNKNOWN
    print(json.dumps(to_dict(verdict), ensure_ascii=False, indent=2) if args.json else render(verdict))
    return EXIT_TWIN if verdict.usable else EXIT_REGULAR


if __name__ == "__main__":
    raise SystemExit(main())
