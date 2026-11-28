---
name: java-clean-code
description: >
  "Clean Code" principles (Robert C. Martin) for Java: naming, functions,
  comments, error handling, boundaries, unit tests, code smells.
  Use when writing, editing, or reviewing Java code: classes, methods,
  exceptions, tests, refactoring.
---

# Clean Code for Java

Goal: code that reads like prose from top to bottom. Every principle
below is a working criterion, not a wish. If an item is violated — it
is a finding.

## Naming

- Classes and interfaces are nouns (`CustomerRepository`, `PaymentProcessor`);
  methods are verbs (`calculateTotal`, `findByEmail`).
- A name must answer the questions: why it exists, what it does, how
  it is used. If a comment is required — the name is bad.
- Boolean methods: `isActive`, `hasAccess`, `canProcess`.
- Constants are UPPER_SNAKE; no magic numbers or strings in logic.
- One concept — one word across all the code: don't mix
  `fetch`/`retrieve`/`get` for the same action.
- Don't encode the type in the name (`nameString`, `userList`) and
  don't add dead context (`Customer.CustomerAddress` → `Customer.Address`).

## Functions

- A function does one thing. A method that fits in ~20 lines and needs
  no scrolling is a working guideline; 40+ lines is almost always a
  finding.
- No more than 3–4 parameters; more — gather into an object
  (`record AddressQuery(...)`).
- No flag parameters (`process(order, true)`): it is two functions in
  one. Split them (`processExpress`, `processStandard`) or pass an
  enum.
- One level of abstraction per function: either high-level
  orchestration or details — not mixed.
- No hidden side effects: a `checkPassword` that also logs sign-ins is
  a lie in the name.
- A `switch` (if-chains) on the type of an object — replace with
  polymorphism; acceptable exceptions are `switch` expressions with
  pattern matching (Java 21+) over a sealed hierarchy in a single
  factory place.

## Comments

- Good code explains itself. A comment is an admission of defeat in
  naming; first try to fix the code.
- Unacceptable: commented-out code, obvious comments
  (`i++; // увеличиваем i`), "diary-style" ones
  (`// изменил, чтобы работало`).
- Acceptable: legal ones (`// (c) ...`), a warning about
  consequences, a TODO with context and author, javadoc for public
  APIs.
- Javadoc is mandatory for public API methods of libraries; for
  internal ones — only non-trivial contracts (null contract, units,
  thread safety).

## Objects and data structures

- Don't expose internals without need: an object hides data behind
  behavior, a DTO simply carries data. Don't make hybrids.
- Law of Demeter: don't write chains
  `order.getCustomer().getAddress().getCity()` — ask the immediate
  neighbor for what you need (`order.getShippingCity()`).
- No "anemic domain": an entity with 20 getters/setters and logic
  living in a service next to it is a smell (see the
  `solid-principles` skill).
- Immutable-first: `record`, `final` fields, unmodifiable collections
  (`List.copyOf`) — where possible.
- Primitive obsession: `String email, BigDecimal amount` in
  parameters → `record Email(String value)`, `Money`.

## Error handling

- Exceptions, not return codes: no `-1`/`null` as an error marker.
- Don't swallow: an empty `catch`,
  `catch (Exception e) { log.warn }` and continuing — a hidden
  failure (see the hunter skill-agent).
- `try-with-resources` for everything `AutoCloseable`; never a manual
  `close()`.
- The exception message carries context: what was being done, to
  what, the key values: `throw new OrderNotFoundException(orderId)`,
  not `"not found"`.
- Checked — for recoverable business cases, unchecked — for
  programming errors; don't wrap one into the other without a reason.
- Don't return `null` from collection methods → an empty collection;
  for single values — `Optional<T>`, but not as a parameter and not
  as a field.
- In constructors/setters — `Objects.requireNonNull(x, "x")` for
  invariants.
- Don't use exceptions for flow control (parse "probes" in a loop).

## Boundaries

- Validate data where it enters (controller, consumer, reader) —
  further along the code trust it and don't recheck.
- Map external models (DTOs from an API, JPA entities, JSON) into
  domain ones at the boundary; don't drag external types into the
  domain (more in `clean-architecture`).
- Wrap third-party code in your own adapter with the interface you
  need.

## Unit tests

- F.I.R.S.T.: Fast, Independent, Repeatable, Self-validating, Timely.
- AAA structure: Arrange–Act–Assert; one concept per test; the test
  name is the scenario:
  `returnsDiscountedTotal_whenSeasonalSaleActive`.
- Test behavior as its caller sees it, not internals: a test that
  would pass with stubs returning nothing is to be thrown away.
- One concept per test; `@ParameterizedTest` for tables of cases.
- Don't check logs, mock invocation counters, or the order of internal
  calls in unit tests — those are brittle implementation tests.
- Build verification after edits: `mvn -q test` / `gradle test` is
  mandatory.

## Review checklist (code smells)

A finding — if the code has:

- a method of 40+ lines or a class of 300+ lines;
- a method with 5+ parameters or a flag parameter;
- a block duplicated in 3+ places (DRY);
- duplicated knowledge: a constant/rule living in two places;
- dead code, commented-out code, unused fields/imports;
- magic numbers/strings;
- an empty catch or a catch that only logs;
- call chains of 3+ dots (Law of Demeter);
- a class with 8+ dependencies in the constructor (time to split, SRP);
- a comment that can be replaced with a good name;
- a public API without a contract (null? units? exceptions?).

## Tools (if configured in the project)

- Style: checkstyle / spotless (`mvn spotless:check`).
- Complexity and smells: PMD, CPD (duplicates).
- Coverage/quality: JaCoCo, SonarQube.
Don't set them up yourself — use what is already in the build.

## Application order

1. Read the environment: how things are named, how they are formatted
   nearby — follow the local conventions, not your own.
2. When editing: a minimal diff that follows the principles; don't
   refactor "while you're at it" what wasn't asked for.
3. When reviewing: go through the checklist above and return a list
   of `путь:строка — запах — как чинить`, sorted by importance.
