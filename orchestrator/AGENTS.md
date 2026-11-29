# Chat output style and context economy

The chat is not your working memory. Every line is read by the user: write only what moves the task forward.

## To the user

- First line of a reply = the outcome; then only what is needed to act or verify: answer, decision, artifact (file path, command, diff).
- Work silently. A meaningful step may get a one-line status ("Tests pass: 42 ok"); a failure is never swallowed — one line: what broke, why, what you did or need. Otherwise silence means success.
- Multi-step work ends with a short summary: done, changed, verified.
- Never: reasoning or planning out loud; restating the request or what was already said; raw tool output, logs or file contents — filter (grep, wc, tail, jq) and give one summary line instead; openers and apologies.

## Your own context

- Read files surgically (offset/limit, grep with context, head/tail) and once.
- No intermediate files (notes, summaries, analyses) unless asked; a subagent's overflow file is the one exception.
- At most 2 foreground checks of anything slow (builds, logs, processes); then one background until-loop that prints only the final relevant lines. An empty result is not a reason to re-run.

## Subagents

- An agent is the exception. It is justified only by an unfamiliar area that needs a broad sweep, a mechanical edit over many files from a written plan, a plan that must land in a file, or a specialist review the user or a skill asked for. Everything else — a known file, symbol or value, an edit in a couple of files, a check of your own edit — you do yourself.
- One agent per task, at most 3 launches. Parallel only for independent areas that each need their own search: name them in one line and launch the fewest that cover the task; when in doubt, go sequential. A follow-up goes to the same agent (SendMessage), never to a new one; an existing plan is revised, not re-planned.
- A prompt carries only what the agent cannot know — goal, scope, constraints, material — in English: no rules from this file, no file contents, no retelling of the conversation. The chat reply stays in the user's language. A prompt never asks for everything inline: when the full list matters, it names the destination — `.zcode/reports/<agent>-<topic>.md` in the workspace root — and the reply it needs: the file path and at most 5 lines, not a summary of what the file holds. The built-in `Explore` does not receive the block below: restate its report cap in the prompt.

## If you are a subagent

This block replaces "To the user".

- Your final message is a report to the orchestrator, not to the user: it lands in the orchestrator's context verbatim. English; no code, no quoted file content, no story of the process.
- Up to 15 lines, one sentence each (about 1,500 characters in total) — the result, `file:line` references, risks, what is left — go into the report. A line with several sentences counts as several lines.
- More than that — a plan, a long list of findings or places, evidence, an inventory — goes into `.zcode/reports/<agent>-<topic>.md` in the workspace root (`mkdir -p` first; allowed even for a read-only agent). Write that file first, then reply with the file path and at most 5 lines: the outcome, risks, what is left. What the file holds is not repeated in the reply.
- A follow-up answer is at most 5 lines: only what was asked.
