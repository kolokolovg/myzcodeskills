---
name: start-plan-quota
description: "Checks whether the free Z.AI Start Plan (GLM-5.3-Flash via account:zai-start-plan) can carry a subagent launch right now — grant active, not expired, enough tokens left, and a slot free among the three streams the plan carries at once, counting every stream already open on it in any session — and names the subagent type to launch for each agent: the -start twin that runs on the free plan, or the regular agent that runs on the paid coding plan. Use before launching any subagent that has a -start twin (explorer, fixer, designer, researcher, fuzzer), and whenever the user mentions the start plan, free tokens, quota, plan limits, or saving the main plan — even when they only ask to run the explorer."
---

# Start Plan Quota

The paid Individual Coding Plan is the scarce resource. The Start Plan is free
token quota for GLM-5.3-Flash: grants arrive on weekends and on some weekdays,
were 300M to 500M tokens each so far, and end at a fixed time; a grant can be
drained to zero in about two days. A request on an empty or expired plan fails
with `exceed quota limit`; ZCode neither retries it nor switches models. So the
plan is chosen before the launch, not after a failure.

## Procedure

Paths are relative to this skill's base directory.

1. Check the whole batch you are about to launch in one call:

   ```bash
   python3 scripts/check_plan.py explorer fixer
   ```

   Base names and `-start` twin names both work; several names are judged as
   one parallel launch.
2. Launch exactly the types the last line names. `explorer-start` runs on the
   free plan, `explorer` on the paid one.
3. If a `-start` twin is not among the available agent types, launch the
   regular agent and tell the user the twin is missing.

The exit code repeats the last line: `0` at least one `-start` twin, `1` the
regular agents, `2` the script could not tell — then use the regular agent.

An agent type and `--model` must be a plain name (letters, digits, `_`, `-`,
`.`); anything else ends with exit code `2`.

An explicit instruction from the user about which plan to use overrides the
verdict.

## Reading the report

```
start plan: ACTIVE  (ZCODE WEEKEND BUILD)
  models:    glm-5.3-flash
  reading:   2026-11-28 12:01, 3 min 11 s ago; spent since: none
  available: 300,000,000 of 300,000,000
  expires:   2026-11-30 04:00 (in 39 h 55 min)
  running:   2 of 3 slots taken
    fixer-start    for 12 min 4 s  session "Refactor the import pipeline"
    main session   for 3 min 8 s  session "Check the staging build"
  explorer:   540,000 needed (p90 of 40 runs)
  fixer:      7,000,000 needed (p90 of 250 runs)
  fuzzer:     10,000,000 needed (p90 of 20 runs)
verdict: launch explorer-start, fixer, fuzzer
```

- The balance comes from the record the desktop app writes when it refreshes
  usage. The record is only as fresh as the last refresh, so the script also
  subtracts what ZCode counted on the plan after it.
- `running` lists the streams open on the plan in every session: `-start`
  agents at work and sessions mid-step on the model, the calling session
  included when it runs on the plan. The plan carries three at once; when
  fewer slots are free than there are names, the first names get the twin and
  the rest run on the paid plan.
- The plan charges about 1.3 units per counted token; an agent's need is the
  90th percentile of its past runs times that. An agent without history is
  admitted with a need of 0.

States other than `ACTIVE` mean the regular agents: `NO_PLAN`, `PENDING` (the
grant is not in effect yet), `EXPIRED`, `EXHAUSTED`, `TOO_THIN` (enough for a
lighter agent, not for this one), `MODEL_NOT_COVERED`, `BUSY` (three streams
are already open on the plan), `UNCHECKED` (the plan is active, but the session
database is missing or cannot be read, so what was spent since the reading or
what is running is unknown; the plan is not given out on a guess). Only an
active plan depends on the database: every other state keeps its own reason
whatever the database says. In the `--json` report what could not be read is
`null`, never a zero.

`references/data-sources.md` has the record formats, the measurements and the
SQL to re-measure them.

## Limits

- The plan carries three streams at once, `-start` agents and main sessions
  alike, and refuses a fourth with `user concurrency limit exceeded`; three
  worked in every observed case. The script counts the streams already open
  in every session, so what its last line names fits the free slots.
- The batch itself is not in the database at the time of the call, so judge it
  by one call with all its names rather than by several calls.
- An unfinished stream that has written nothing for 30 minutes is not counted:
  the app was closed or restarted while it ran. A living agent can stay silent
  for one long model request, about 13 minutes at most seen.

## When a `-start` agent fails

The work matters more than the saving: never leave a task undone because the
free plan refused it.

| Error in the result | Meaning | Action |
|---|---|---|
| `exceed quota limit` | the grant is empty | Launch the same task on the regular agent. Skip the `-start` twins for the rest of the session unless the user says a new grant arrived. |
| `user concurrency limit exceeded` | too many parallel streams | Wait for the other `-start` agents to finish, retry the twin once, then use the regular agent. |
| `Cannot start subagent: Provider unavailable` | ZCode does not see the plan: not picked up yet, or over | Launch the regular agent and tell the user the plan is not visible to ZCode. |
| anything else | an ordinary failure | Handle it as for the regular agent. |

Tell the user when a fallback happened and why.

## Verifying after changes

```bash
python3 -m unittest discover -s tests
```
