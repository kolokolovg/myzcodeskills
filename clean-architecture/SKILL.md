---
name: clean-architecture
description: Clean architecture and hexagonal (ports & adapters) for Java/Spring: the dependency rule, layers, package structure, layer boundaries, DTO mapping, transaction boundaries, testing by layer, ArchUnit checks. Use when designing module/application structure, reviewing architecture, placing business logic, the "where to put this code" dilemma.
---

# Clean architecture for Java

The core is the dependency rule: **all dependencies point inward**.
The outer knows about the inner; the inner knows nothing about anyone.

## Layers (inside out)

1. **Domain (entities)** — business objects and rules: `Order`, `Money`,
   `Subscription`. Pure Java: no Spring/JPA/Jakarta annotations.
2. **Application (use cases)** — scenarios: `PlaceOrderUseCase`,
   `CancelSubscriptionService`. Depends only on domain. Declares ports:
   `OrderRepository`, `PaymentPort`, `NotificationPort`.
3. **Adapters** — implement the ports and the interfaces of the external
   world: inbound (REST controllers, message listeners, CLI) and outbound
   (JPA repositories, REST clients, SMTP, files).
4. **Infrastructure/frameworks** — Spring, drivers, configuration, the
   `Application` class, beans, configs.

Business logic does not live in controllers, repositories, or utilities.
The controller receives/validates/maps and calls the use case; the
repository stores and fetches.

## Package structure (Maven/Gradle)

```
com.acme.orders
├── domain/            # entities, value objects, ports, domain events
│   ├── Order.java
│   └── OrderRepository.java   # an interface!
├── application/       # use cases, orchestration, transactions
│   └── PlaceOrderService.java
├── adapter/
│   ├── in/web/        # REST: controllers, request/response DTOs, mappers
│   └── out/persistence/ # JPA: entities, Spring Data repositories, mappers
└── infrastructure/    # Spring configuration, beans, shared plumbing
```

The modular variant (Gradle multi-module / Maven multi-module):
`orders-domain` (no dependency on Spring), `orders-application`,
`orders-adapters`, `orders-app` — dependencies via pom/gradle forbid the
"inner" from importing the outer already at the build level.

## Boundaries: what to check and where

- Data is validated once at the input (adapter in): format, requiredness,
  sizes. Further down the layers — trust; inside — only business invariants
  in the domain's constructors/factory methods (`Objects.requireNonNull`,
  range checks, `assert`-like guards).
- No JPA entities in REST responses and vice versa: at every boundary
  crossing there is its own DTO and an explicit mapper (MapStruct or by
  hand). A shared model "for both the DB and the API" breaks the boundary:
  a table change instantly breaks the API.
- Errors are translated across the boundary: a domain exception → an HTTP
  code/problem (`@RestControllerAdvice`, Problem Details RFC 9457), and
  vice versa — input data is not turned into exceptions anew at every layer.

## Spring specifics

- Constructor injection, final fields; no `@Autowired` on fields.
- `@Transactional` — on the application service (the use case boundary),
  not on the controller and not on the repository (unless there is a
  deliberate reason).
- The domain is free of framework annotations; if a JPA entity is needed,
  it is a separate class in `adapter/out/persistence`, and the domain
  `Order` is mapped into `OrderJpaEntity`.
- Ports are interfaces in application/domain; implementations are Spring
  beans with `@Repository`, `@Component` in the adapter packages.
- Do not pull `spring-web`/`spring-data` into the domain module.

## Architecture review checklist

Walk through and answer each item:

- Import direction: is there any `domain` → `org.springframework`,
  `jakarta.persistence`, `org.springframework.web`?
  Quick check: `grep -r "import org.springframework" src/main/java/**/domain/`
  and `grep -r "import jakarta.persistence" .../domain/`.
- Business rules in controllers/repositories/SQL? Move them to the domain/
  use case.
- Implementation dependencies: `OrderRepository` (the interface) lives
  inside, `JpaOrderRepository` — outside and implements it?
- Has a JPA entity leaked into a REST response / the domain?
- `@Transactional` at the use case level? Side writes (audit, events) in
  the same transaction deliberately?
- A `util`/`common`/`misc` package — a dumping ground with no responsibility?
- One DTO mapping at the boundary, not three in a row?
- Do tests confirm the layering: do domain tests avoid requiring a Spring
  context?

## Automated checks (if configured)

- ArchUnit in tests: `noClasses().that().resideInAPackage("..domain..")
  .should().dependOnClassesThat().resideInAPackage("org.springframework..")`
  and similar rules for layers and naming.
- If ArchUnit is already in the project — run
  `mvn -q test -Dtest=ArchitectureTest` / `gradle test --tests '*Architecture*'`
  during review. If not — do not add it on your own; only the grep checks
  above.

## Testing by layer

- **Domain** — pure unit tests without Spring, fast and deterministic.
- **Application** — use case with port mocks (`PaymentPort` etc.); verify
  orchestration and business outcomes.
- **Adapters in** — `@WebMvcTest` (a controller slice), contract and
  mapping.
- **Adapters out** — `@DataJpaTest` for repositories.
- E2E (`@SpringBootTest`) — a few key scenarios, not the main bulk.

## Where to put this code (quick rules)

- A rule the business states → domain.
- The sequence of scenario steps → application.
- Protocol/storage format/serialization → adapter.
- Beans, configuration, profiles → infrastructure.
- In doubt between two layers — pick the inner one: moving it outward
  later is cheaper than the reverse.
