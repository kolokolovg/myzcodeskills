---
name: rust-clean-code-base
description: >
  "Clean" Rust conventions (universal, not tied to a project):
  domain modeling in types (newtype, enum instead of bool and sentinels),
  ownership, lifetimes, errors, async, FFI/unsafe, numbers and casts,
  performance, workspace structure, tests, read-only review mode.
  Use when writing, editing, or reviewing Rust code: modules,
  functions, types, errors, tests, Cargo.toml.
---

# Clean Rust code

We write safe, performant, idiomatic Rust: the type system eliminates
classes of bugs at compile time. The behavioral contract is set by the
task requirements and project rules (specs, README, design documents),
if any exist; how exactly the requirements are implemented is a free
choice: data structures, the execution model, and crates are determined
by the requirements, not the other way around.

## Core principles

- Correctness first, performance second. The compiler is an ally:
  don't fight the borrow checker — redesign the data flow.
- `unsafe` only when strictly necessary; every block comes with a
  `// SAFETY:` comment about the invariant.
- Zero-cost abstractions: if an abstraction adds runtime overhead —
  reconsider.
- Unrepresentable invalid states: enum and the type system instead of
  sets of bool/Option (a process status is an enum of outcomes, not
  three flags).

## Domain modeling in types

- A string/number with domain meaning (email, token, id) is a newtype
  with a private field and a `parse`/`new` constructor: the invariant
  is proven once and cannot be bypassed. A bare `String` erases domain
  knowledge.
- A boolean parameter/field is almost always an enum: `true`/`false`
  are unreadable at the call site and cannot grow a third state.
  Several related bool fields are a state machine in disguise.
- `Option<bool>` and nested `Option`s — name the states with enum
  variants instead of making the reader decipher a truth table.
- A struct with a `kind` field plus `Option` payload fields is an
  undescribed enum: move the data into variants, delete the impossible
  states.
- A closed set of variants is an enum, not `dyn Trait`: zero dispatch
  cost and an exhaustive match. Generics/`dyn` are for genuinely open
  sets.
- Parallel collections sharing a key (two maps, `Vec<A>`+`Vec<B>` by
  one index) are a single collection of structs: consistency is kept
  by the type, not by discipline.
- Sentinel values (`""`, `0`, `-1`, `u64::MAX`) meaning "no value" —
  `Option<T>`: a sentinel is invisible to the type and lives in
  someone else's code.
- Parse, don't validate: the boundary (serde/FFI/CLI) parses into the
  domain type once; further down the flow the invariant is not
  rechecked — it is in the type. A missing required field is a parse
  error, not a default.
- A match over your own enum is exhaustive, without `_ =>`: a new
  variant must break the build. `_ =>` is for foreign
  `#[non_exhaustive]` types and primitives.

## Ownership and borrowing

- Owned types by default (`String`, `Vec<T>`, `PathBuf`); read-only
  parameters take `&str`/`&[T]`; `impl AsRef<str>` when both are
  needed.
- `Cow<'_, str>` when the function can get by without an allocation.
- `Clone` is not a band-aid for borrow checker errors: restructure the
  code so the lifetimes line up naturally.
- `std::mem::take`/`mem::replace` — take a value out of a `&mut`
  without a clone, leaving a default or a replacement in place.
- `Arc<T>` is shared ownership between threads; `Mutex<T>`/`RwLock<T>`
  — interior mutability within.

## Lifetimes

- Elide where the compiler infers them itself; annotate only when it
  demands it.
- Meaningful names in complex signatures: `'input`, `'conn` —
  not `'a`.
- If a struct holds a reference, the data outlives the struct; complex
  lifetimes are a signal to move to owned data.
- `'static` only for genuinely static data or as a trait-bound
  requirement (e.g., `tokio::spawn`).

## Error handling

- Applications use `anyhow`; library crates with external consumers
  use `thiserror` with typed variants. Messages are in the project's
  language, with error context.
- Conversions via `From<SourceError>` (or `#[from]` when the meaning
  is preserved), propagation with the `?` operator.
- `.unwrap()` only in tests. `.expect("почему инвариант верен")` only
  with a documented and provable invariant.
- `Result<T, E>` for all fallible operations; `Option<T>` only for
  genuinely optional values, not as an error code.

## Async runtime

- `tokio` is the default async runtime, its version pinned in
  `Cargo.toml`.
- `tokio::spawn` for independent concurrent tasks; `tokio::join!` for
  tasks that must all complete; `tokio::select!` for racing futures,
  always with a cancellation-safe branch.
- Don't block the runtime: CPU-heavy work and synchronous I/O go to
  `tokio::task::spawn_blocking`.
- Inter-task communication uses `tokio::sync` channels (`mpsc`,
  `broadcast`, `watch`); bounded by default (backpressure), unbounded
  only with a justified upper bound on the flow.
- A task that owns a resource (a socket reader, an fd, a buffer) must
  terminate when the resource closes: teardown via abort/a shutdown
  channel, not a dropped `JoinHandle` (detach ≠ completion). The
  broken/close/drop paths are checked for task and descriptor leaks.
- Waiting for a permit/semaphore in the control loop BEFORE
  dispatching chokes the queue for all subsequent commands, including
  cheap and emergency ones: bypass paths are read before waiting for
  a slot; both running and pending tasks are limited.
- A long await inside a select-loop branch (a network call, persist)
  holds up the whole loop: interruptibility by shutdown is designed
  explicitly, not only in the select header.
- Don't hold a lock guard across `.await`: narrow the acquisition
  scope or restructure ownership (std mutexes all the more so).
- Synchronous `std` without async is a legitimate choice; the decision
  is made based on requirements (latency, responsive shutdown) and
  recorded in the project's rules/design document.

## FFI and unsafe

- FFI calls live in safe wrappers, the unsafe boundary is minimal.
- `bindgen` for generating bindings from C headers.
- Pointers from foreign code are validated before dereferencing.
- Every `unsafe` block gets `// SAFETY:` with an explanation of the
  invariant.
- `#[repr(C)]` for structs crossing the FFI boundary.

## Performance

- Benchmarks with `criterion`, profiling with
  `perf`/`flamegraph`/`samply`: when there is a measurable problem,
  not in advance. This does not remove the need to assess the
  complexity of degradation paths in review: compress/retry with full
  reserialization or rebuilding at every step gives quadratic behavior
  in the number of elements — a finding without a benchmark.
- Stack instead of heap for small fixed-size collections;
  `SmallVec`/`ArrayVec` for usually-small ones.
- Hot paths are free of needless allocations: buffers are reused via
  `clear()`, allocations are moved out of the loop.
- `with_capacity` when the collection size is known; the entry API
  for insert-or-update in a map.
- Large enum variants (more than a couple of machine words) get a
  `Box` inside the variant: otherwise every enum value bloats to the
  maximum size.
- `#[inline]` only for small, frequently called library functions; in
  application code the compiler decides.
- Iterators instead of index loops — for code over strings this is
  also correctness (char boundaries), not only optimization.

## Numbers and casts

- Narrowing casts use `TryFrom`/`try_into()`, not `as` (silent loss);
  widening ones use `From`.
- Overflow is explicit: `checked_`/`saturating_`/`wrapping_` according
  to the semantics (a debug build panics on overflow).
- A product of an external multiplier by the input size (comp, ratio,
  count from a frame/header) — the upper limit is checked BEFORE the
  first allocation and applies at every step of buffer growth, not
  after a failure.
- Don't compare floats with `==`: a tolerance or `total_cmp` for
  ordering.

## Project structure

- The workspace is crates by domains/layers; boundaries are enforced
  by dependencies in `Cargo.toml`, not by self-discipline: a lower
  layer knows nothing about a higher one.
- A typical application slice: transport/codec → domain (flow,
  logic) → API contract crate (request/response/event types) →
  storage → composition root (daemon/server) → a thin CLI on top of
  the library. The API contract crate is the single point shared by
  the client and the service.
- The composition root is the only place where dependencies are
  assembled (engine, supervisors, servers); other crates receive
  their dependencies as parameters.
- The binary crate is a thin subcommand dispatcher; the logic lives in
  the library part (`lib.rs`) so that it can be tested.
- Modules by domain, not by kind (`conn`, `frame`, `session`,
  `bridge` — not `models`/`utils`/`helpers`).
- `pub(crate)` for internals; `pub` only for the public contract.
- A new crate only with explicit justification.
- Dependencies: minimal; `default-features = false` plus explicit
  features; every crate comes with a justifying comment in
  `Cargo.toml`; before adding a crate, check whether `std` already
  solves it. Compile-time crates (proc-macro) are allowed. Shared
  versions go through `[workspace.dependencies]`; `Cargo.lock` is
  committed.

## Tests

- Unit tests are `#[cfg(test)] mod tests` inside the module;
  integration tests live in the crate's `tests/` and target the
  public API.
- Golden-file references are for wire formats and codecs: fixtures in
  the crate's `testdata/`, loaded via
  `include_str!`/`include_bytes!`. Tests must not contain real
  personal data (phone numbers, identifiers, machine names) — only
  neutral constants or structural checks.
- For byte parsers and data transformations — property-based tests
  (`proptest`/`quickcheck`) and table cases on real bytes: a valid
  frame, a truncated one, desync in the middle of a frame, compressed
  and uncompressed.
- Functions over arbitrary text (masking, search, rendering) are
  total: the property test "any UTF-8 string (including address-like
  garbage and overlaps) does not panic". Manual index arithmetic over
  string bytes without such a test is a review finding.
- A guarantee test builds a hostile ordering (occupy all slots → an
  extra heavy command → an emergency/bypass one; EOF between
  accumulation and flush), rather than demonstrating the ideal one: a
  demonstration test misses the failure precisely in the violated
  ordering.
- `mockall` for mocking traits.
- By default there are no live tests with direct network connections
  in CI — behavior is verified with mocks or pure functions; live
  checks are performed by a human unless the project explicitly
  allows them.

## Style and comments

- Comments and doc comments are in the language adopted by the
  project; identifiers are strictly in English.
- `///` is the contract of an entity (what and why); `//` only for
  non-trivial decisions. Commented-out code and "diary-style"
  comments are to be deleted.
- Constants are UPPER_SNAKE; magic numbers and strings in logic are a
  finding.
- User-facing output goes to stderr/stdout per the project's
  contract; a machine-readable format only if it is a stated
  requirement.

## Review checklist

Reasons to check (a smell by itself does not prove a bug):

- `unwrap` outside tests without justification;
- `Clone` as a workaround for the borrow checker;
- a new dependency without justification in `Cargo.toml` or with
  unneeded features;
- blocking the async runtime (synchronous I/O outside
  `spawn_blocking`);
- `unsafe` without `// SAFETY:`;
- magic numbers/strings instead of constants;
- `pub` without need (not a public contract);
- `_ =>` on your own enum (hides new variants);
- `bool`/`Option<bool>` as state or a parameter instead of an enum;
- a parallel collection with the same key instead of one collection
  of structs;
- a lock guard living across `.await`;
- a sentinel value (`""`, `0`, `MAX`) instead of `Option`; at the
  protocol boundary, substituting a default for a MISSING required
  field (`unwrap_or(0)` on an id) before validation and side effects
  is a finding;
- a narrowing `as` cast instead of `try_into`;
- duplicated knowledge between `lib` and `tests` (a constant in two
  places);
- allocations inside a hot loop;
- manual index arithmetic over string bytes (char boundaries, rolling
  back a `truncate` over mismatched indices after mutations) without
  a totality property test;
- the error text/schema lying to its own check (the range in the
  message ≠ the range in the code or the schema);
- behavior beyond the stated requirements of the task.

### Concurrency and resource limits

- A write error, a timeout, and cancellation do not leave a reader, a
  socket, or a background task without an owner responsible for
  completing it. Dropping a `JoinHandle` does not cancel the task;
  also check held `Arc`s and cleanup on the error paths.
- When worker slots are exhausted, control commands remain
  responsive: check the ordering "occupy the slots → enqueue an extra
  heavy command → shutdown/status". A bypass list is not enough if
  the main loop is already waiting on a permit. Limit both running
  and pending tasks, not just the number of running ones; don't cure
  blocking with unbounded spawn.
- A long await inside the selected select branch does not delay
  shutdown beyond the contractual budget; check cancellation-safety
  inside the handlers too, not only in the select header.
- After a reconnect/instance switch, stale event buffers and query
  responses do not override a fresh probe. Pending form states are
  consistent with input availability and result handling.
- Sizes and products derived from the input are checked BEFORE the
  first allocation; the ceiling applies both to the initial buffer
  and to every growth step.
- The response budget accounts for JSON escaping but does not create
  unbounded work: check repeated serializations, scanning cost, and
  intermediate allocations. Functions over arbitrary text (masks,
  parsers, rendering) are total on any UTF-8.
- An unbounded channel/queue without a stated upper bound on the
  flow: with a slow consumer, memory grows without limit — a bound or
  an explicit justification of the ceiling is needed.

## Read-only review mode

- Don't fix code and don't run autoformatting, generators, or
  autofixes: a review returns the text of findings, not edits.
- Separate: a reproduced defect; a statically confirmed scenario; an
  unconfirmed risk; a contradiction between
  requirements/documentation.
- A finding needs `путь:строки`, preconditions, the call path, a
  provable consequence, existing safeguards, and test gaps. Sort by
  importance; list smells and hypotheses separately.
- Don't attribute a leak, data loss, deadlock, or attack exposure
  without a traced path; state limitations and premises explicitly.

## Before submitting the task

1. `cargo clippy --all-targets -- -D warnings` — clean.
2. `cargo nextest run` — green (if `cargo nextest` is available,
   otherwise `cargo test`).
3. `cargo fmt --check` — clean (otherwise `cargo fmt`).
4. Every `unsafe` block comes with `// SAFETY:`.
5. When editing `Cargo.toml` — `cargo build` succeeds, `Cargo.lock`
   is committed together with the manifest.
6. Don't run full passes over one working tree in parallel — a single
   final pass after merging the edits.

## Application order

1. Read the environment: how things are done in the surrounding code —
   follow the local conventions, not your own habits.
2. When editing: a minimal diff; don't refactor "while you're at it"
   what wasn't asked for.
3. When reviewing: keep the read-only mode, go through the checklist
   (including the "Concurrency and resource limits" subsection), and
   separate proven findings from risks.
4. Verify behavior against the task requirements and project rules
   (specs, README, design documents), if any exist.
