# Data sources and measurements

Internal facts the check relies on. All of it was read out of the installed
ZCode (desktop 4.0.0, runtime 0.18.0) on 2026-11-28. None of it is a documented
API, so re-check it after an app update.

## Balance record

The desktop app requests `GET https://zcode.z.ai/api/v1/zcode-plan/billing/balance`
and logs the whole response to `~/.zcode/v2/logs/YYYY-MM-DD.log`. Two loggers
write it with the same payload:

    [2026-11-28 11:41:19.977] [info] ... [usage-stats] billing/balance 请求完成 {...}
    [2026-11-28 11:26:20.687] [info] ... [coding-plan-availability] billing/balance 请求完成 {...}

A failed request is logged as `billing/balance 请求失败 {"error": ..., "providerId": ...}`.
The JSON ends the line. Its top level carries `balances` and `plans` summaries of
its own; `payload.data` is the part that matters:

```json
{
  "server_time": 1795854879,
  "plans": [{
    "plan_id": "zcode-v3-start-plan-1127", "name": "ZCODE WEEKEND BUILD",
    "status": "active", "starts_at": 1795778081, "ends_at": 1796000400,
    "entitlements": [{"effective_at": 1795791600, "grant_units": 300000000,
                      "capabilities": ["model:glm-5.3-flash"]}]
  }],
  "balances": [{
    "plan_id": "zcode-v3-start-plan-1127", "total_units": 300000000, "used_units": 0,
    "remaining_units": 300000000, "available_units": 300000000,
    "expires_at": 1796000400, "capabilities": ["model:glm-5.3-flash"]
  }]
}
```

All times are epoch seconds. With no grant both arrays are empty.

The app writes a record when its UI refreshes usage: 150 to 600 a day while
the user is active, none otherwise. That is why the script subtracts later
spending from the database instead of trusting the record alone.

## Session database

`~/.zcode/cli/db/db.sqlite`, table `model_usage`, one row per model request.
Columns used:

| Column | Meaning |
|---|---|
| `provider_id` | `account:zai-start-plan` for the plan |
| `query_source` | `main_turn`, `subagent`, `session_title`, ... |
| `agent` | agent type, stored as `zcode-<name>` for ZCode agents |
| `session_id` | for a subagent, the child session: one run |
| `started_at` | epoch milliseconds |
| `computed_total_tokens` | input + output, cache reads included |

The script opens the database read-only. An index on
`(started_at, provider_id, model_id)` serves the spending query. Requests still
running have no row yet; an open stream is found in `session` instead, see
"Open streams" below.

## Open streams

The plan carries three streams at once across every session, so the script
counts the streams open on it before it names the types to launch.

A stream is open in two cases:

- an agent run: a row of `session` with `task_type = 'subagent_child'`, written
  when the agent starts; `parent_id` is the session that launched it;
- any other session mid-step, a main session included.

| Column | Meaning |
|---|---|
| `last_outcome` | written when the session's turn ends: `completed`, `error`, `interrupted`; empty until then. An agent continued later keeps the old value while its new turn runs |
| `time_created` | when the session, and so an agent run, started: epoch milliseconds |
| `time_updated` | the last write to the session: no `model_usage`, `tool_usage` or `part` row of a finished run is ever newer |

A session is mid-step while its last `message` (the highest `sequence`) is an
assistant message without `time.completed`; the message's `time.created` says
when the step opened. An agent run is unfinished from the moment it starts, so
it counts while `last_outcome` is empty as well. An interrupted run ends with a
user message, a failed one with an assistant message that carries `error`.
Over several hundred runs the rule separated the runs at work from the rest
without a miss.

The plan and the agent type are known from the first moment of a run, before
any model request completes:

- `session_entry` of type `runtime/model_selection` for the session holds
  `{"modelSelection": {"providerId": "account:zai-start-plan", ...}}`, the
  newest entry being the current choice; it was there for every run seen;
- the first `message` whose data has `agent` names the type, `zcode-fixer-start`.

When either is missing the script falls back to `provider_id` and `agent` of
the session's `model_usage` rows.

Not every open stream is alive. When the app is closed or restarted while an
agent runs, nothing writes the outcome: one run was still unfinished hours
after a restart. `session_runtime_presence` is no help, it is registered for
some sessions only. So a stream counts while its session wrote something
within the last 30 minutes (`STALE_AFTER_MS`); the report notes the ones it
left out.

How long a living run can stay silent, from finished runs:

| What keeps it silent | Longest seen |
|---|---|
| one model request | about 13 minutes |
| one tool call (`Bash` with a 10 minute timeout) | 10 minutes |
| waiting between two writes | close to an hour, in one case |

An agent waiting that long holds no stream while it waits.

`ZCODE_SESSION_ID` is set in the environment of the session that runs the
script; streams whose session, or parent session, equals it are reported as
"this session".

## What the plan charges

Measured over several grants in November 2026: the plan charged between 1.13 and
1.40 units per token that ZCode counted. The low end belongs to a grant used
lightly, the high end to one used heavily; for a drained grant only a lower
bound on the ratio is known. Treat it as a stable planning figure, not an
exact conversion.

`computed_total_tokens` already includes cache reads, so the plan does not
discount them. `METERING_FACTOR` is the rounded middle of the range.

Grants seen: "ZCODE WEEKEND BUILD" from Friday 14:00 to Monday 04:00 MSK with
500M or 300M tokens, and "ZCODE GLOBAL BUILD" on weekdays from 14:00 to 04:00
with 300M.

## What one run of an agent takes

An agent's need is the 90th percentile of its own past runs, so it is known
only on the machine where those runs happened. The order of magnitude seen
so far:

| Kind of agent | Typical run | Heavy tail |
|---|---|---|
| scout (explorer) | about 10^5 tokens | around 10^6 |
| search and UI work (researcher, designer) | around 10^6 | a few times 10^6 |
| edits and fuzzing (fixer, fuzzer) | 10^6 to a few 10^6 | 10^7 and more |

An agent without history is admitted with a need of 0, so the first launch of
a new agent is judged by the plan's balance alone. The script recomputes the
figures from the database on every run.

## Failures seen on the plan

| Message | Kind | Behaviour |
|---|---|---|
| `exceed quota limit` | `invalid_request` | not retried; the turn fails at once; seen more than once |
| `user concurrency limit exceeded` | HTTP 429, `rate_limited` | not retried; rare (well under 1% of requests). Seen with one or two other streams open, and with exactly three `-start` agents of other sessions streaming: the plan refused the fourth |
| `Account request credential is unavailable: account:zai-start-plan` | `unknown` | once, transient |

Three parallel streams on the plan completed in every observed case.

Besides main sessions and `general-purpose`, the plan has carried `-start`
twins — scouts and editors — through whole tasks. Apart from the refusals
above no subagent died from a provider error in this history, and no request
was made after a grant expired, so the `exceed quota limit` path is inferred
rather than observed.

## Re-measuring

The ratio for one grant, with its window in epoch seconds:

```sql
select sum(computed_total_tokens), count(*) from model_usage
 where provider_id = 'account:zai-start-plan' and status = 'completed'
   and started_at >= :starts_at * 1000 and started_at < :ends_at * 1000;
```

Divide the plan's final `used_units` from the balance log by that sum.
