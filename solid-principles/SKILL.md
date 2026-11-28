---
name: solid-principles
description: SOLID principles (SRP, OCP, LSP, ISP, DIP) with Java specifics: diagnosing violations by code smells, applying them when designing classes and interfaces, module boundaries, Spring beans. Use when designing and refactoring Java classes, reviewing code structure, splitting services.
---

# SOLID for Java

Each principle: definition → how it gets violated → how to fix it. Diagnosis
is by code smells, not by the letter of the definition.

## S — Single Responsibility

A class changes for one reason; the reason = one group of actors
("accounting", "admin", "warehouse"), not "one function".

Violation:
- `OrderService` computes the total, sends email, writes audit, and maps DTOs.
- A class with 8+ dependencies, 500+ lines, whose public methods are unrelated
  to each other.
- Changing the "change the email format" requirement requires edits in the
  calculation class.

Fix: extract classes by actor/reason for change: `OrderCalculator`,
`OrderNotifier`, `OrderAuditWriter`. Orchestration is a thin service.

## O — Open/Closed

Open for extension, closed for modification: new behavior means a new
class/strategy, not editing a switch in three places.

Violation:
- `switch (discountType)` in several methods, and every new discount type
  requires edits in all of them.
- `if (user.isPremium())` multiplied across the codebase.

Fix: a strategy interface (`DiscountPolicy`) + implementations; the choice
lives in a factory/configuration (Spring: a list of beans
`List<DiscountPolicy>`, filtering by `supports(...)`). The modern option is
a `sealed interface` + pattern matching in a single dispatch location.

## L — Liskov Substitution

A subtype replaces the base type everywhere without surprises: it does not
strengthen preconditions, does not weaken postconditions, does not throw
unexpected exceptions, does not violate the base type's invariants.

Violation (classic):
- `Square extends Rectangle`: `setW` also changes `setH` — the contract is
  broken.
- The implementation throws `UnsupportedOperationException` for some of the
  methods.
- The subclass silently ignores the call (an "empty" `close()`).
- Code working with the base type checks `instanceof` — a sure sign of an
  LSP violation in the hierarchy.

Fix: if a subclass cannot uphold the contract, it is not a subtype; extract
a different hierarchy or a common interface, composition instead of
inheritance. Inheritance is only for "is-a with the full contract"; code
reuse goes through composition/delegation.

## I — Interface Segregation

Interfaces belong to the consumer: a client must not depend on methods
it does not use.

Violation:
- A "fat" `CustomerService` with 30 methods that gets mocked in tests for
  the sake of three.
- A REST controller depends on a service interface where 90% of the methods
  are unnecessary for it.

Fix: split by use cases: `CustomerReader`, `CustomerWriter` (or role
interfaces for a specific client). Java 17+: small interfaces pair perfectly
with `record` and default methods. Do not do the opposite: don't spawn
interfaces 1:1 with a class without a second implementation/test — that is
a false abstraction (see DIP below).

## D — Dependency Inversion

High-level policy does not depend on low-level details; both depend on
abstractions. Direction of dependencies: details → abstraction ← policy.

Violation:
- `OrderService` directly instantiates `new MySqlOrderRepository(...)` or
  imports JPA/JDBC classes.
- A domain service depends on `org.springframework.*`, HTTP types, the DB
  driver.
- A utility static call `PaymentGateway.charge(...)` from the domain.

Fix:
- Define the interface (port) where the policy lives: `OrderRepository`,
  `PaymentPort` — in the domain/application package.
- The detail (JPA implementation, REST client) implements the port and lives
  on the outside.
- Constructor injection (Spring): no `@Autowired` on fields, final fields,
  mandatory dependencies in the constructor.
- Introduce an abstraction where a second implementation exists (a test
  double counts) — not "just in case".

## Diagnostic checklist

The code asks for SOLID if:

- "To add X, you will have to edit classes A, B, C" → OCP.
- "A test requires mocking half of a giant service" → SRP + ISP.
- "We are afraid to swap the implementation — behavior will drift" → LSP.
- "The domain knows about Spring/JPA/HTTP" → DIP (next — `clean-architecture`).
- `instanceof` checks or a type-based switch in the code → OCP/LSP.
- A class has two unrelated groups of public methods → SRP.
- Changing one requirement pulls a commit across 10 files → SRP/OCP.

## Anti-patterns (don't overdo it)

- Interface-everything: an interface with a single implementation and no
  test-driven need is an extra layer.
- Layered "Manager/Helper/Util" instead of an honest responsibility name.
- Decomposition for decomposition's sake: a class consisting of a single
  pass-through method that tore apart cohesive logic.

## Order of application

1. Find a smell in the checklist → determine which principle is violated.
2. Minimal refactoring step: behavior pinned down by tests (see
   `java-clean-code`, unit tests), then the structural edit.
3. After the edit: `mvn -q test` / `gradle test`; when designing "from
   scratch" — boundaries and interfaces first, implementations after.
