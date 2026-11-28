---
name: code-discipline
description: >
  Process discipline after Robert C. Martin (ub-mode), adapted for
  Java: "first make it work → then make it right → practice".
  TDD ordering, root cause elimination, quality gates (complexity,
  duplication, mutation testing via PMD/CPD/PIT), small verifiable
  steps. Use when implementing features, fixing bugs, refactoring,
  when HOW the result is obtained matters, not only the result.
---

# Discipline: Work → Right → Practice

Every change passes through three phases in order. Don't move on to
the next one until the previous one is completed with verification.

## Phase 1: First Make it Work

### Laziness protocol
- A minimal edit that solves the task. One solution — in one place.
- Don't build infrastructure "for the future".

### Reproduce first
- Reproduce the bug first with a failing test (or a minimal
  reproduction); make sure it fails for the expected reason.
- Don't fix what you cannot reproduce.

### TDD order
1. Write a failing test that reflects the expected behavior.
2. Make sure it fails for the reason you expect
   (not because of an NPE in the arrange part).
3. Make the minimal edit so that the test passes.
4. If an honest test is impossible (an untestable external system) —
   don't write a fake test; isolate the boundary with an adapter and
   test the logic next to it.

### Foundation before logic
- First the shape of the data (model, records, contract), then logic
  over it.
- If a concurrent writer is possible — don't share mutable state.

### Subtract before adding
- Before adding a new entity/branch/layer — remove the existing
  complexity that is in the way. Often the solution is to delete, not
  to add.

### Attack the premise
- If two edits built on the same assumption failed the same check —
  stop: state the premise in one sentence, check which side carries
  the skew, and fix the skew. New edits — after that.

### Domain model
- The domain lives in structures that make invalid states
  unrepresentable (records with checks in the canonical constructor,
  sealed hierarchies, enums instead of string codes).
- Keep a glossary of domain terms in the names.
- If the code is already clear and local — leave it as is.

### Boundaries and idempotency
- Validate data at the entrance, trust it inside (see
  `clean-architecture`).
- An operation run twice or after a failure in the middle must arrive
  at the same state (idempotent handlers, unique keys, `ON CONFLICT`,
  API idempotency keys).

## Phase 2: Then Make it Right

### Eliminate the root cause
- Reproduce → fix the cause. A guard that hides the crash is not a
  fix.
- "Works" and "right" are different gates.

### Small verifiable units
- One unit of work → verification (`mvn -q test` / `gradle test`) →
  the next one. Don't accumulate a big diff.

### Test behavior, not implementation
- A test approaches the code the way its caller does and verifies the
  result the caller sees.
- A test that would pass if every function returned nothing is to be
  thrown away.

### Quality gates (Java equivalents of crapper/dryer/mutator)

| Gate | Tool | Threshold |
|---|---|---|
| Function complexity | PMD CyclomaticComplexity / Checkstyle | ≤ 10 per method |
| Duplication | PMD CPD / Sonar | blocks ~0.8+ similarity — eliminate |
| Mutation testing | PIT (pitest), if connected | kill the surviving mutants, cover the uncovered |

- Use only the tools already configured in the build. If there are
  none — manual equivalents: complexity — counting branches by eye,
  duplication — searching for identical blocks, mutations — the
  question "which test would fail if this condition were flipped?".
- Dead code that the tests never reached — delete it, not "cover" it.

### Refactoring
- Pin the behavior down with tests → change the structure → prove the
  behavior did not change (green tests before and after).
- The rules for the cleanliness of the result are in
  `java-clean-code`; the structure — in `solid-principles`.

## Phase 3: Practice

### Log
- Write down what you did and why (briefly, step by step). Report
  with the log upon completion: what was checked, what was proven.

### Context hygiene
- The main thread stays short; bulk reads/outputs in portions,
  summaries instead of dumps.

### Commits
- Small ordered commits; each one answers: why, what changed, what
  proves it. Commit/push only when the user asked.

## Consolidated order of work on a task

1. Formulate the final verifiable state (the readiness criterion).
2. Reproduce/pin down the current behavior with a test.
3. A minimal edit to green.
4. Run the gates: tests of the whole module, complexity/duplication
   by eye or with a tool.
5. Refactoring with behavior preserved.
6. Report: what was done, what was checked, what remains.

## What not to do

- Don't write a test for the sake of a test (coverage as a number,
  not as quality).
- Don't add a layer/pattern "just in case".
- Don't hide a failure behind a fallback and a retry without a log
  and a limit (see the hunter agent — this is what it looks for).
- Don't leave "it just works" without an answer to the question "why
  is this correct".
