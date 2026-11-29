---
name: clj-engineering-principles
description: Apply implementation and review principles for behavior, design, tests, and cost. Use before non-trivial implementation or code review.
---

# Engineering principles

Use these principles before non-trivial implementation and during code review.

## Principles

* **Behavior and contracts.** Solve the underlying problem, not just the described behavior. Make consequential assumptions, design choices and tradeoffs explicit. Keep requirements, failure paths and connected callers in view. Follow changed interfaces through producers and consumers, and ensure separately maintained formats or mappings agree.

* **Start from the data model.** Get the data shape right before writing logic: define core types early, trace access patterns, and choose structures that match the dominant paths. Use state machines, typed models, registries, reducers, indexes or normalized collections when they remove branches or invalid states. Use static types when practical to make illegal states unrepresentable, brand semantic primitives and exhaust variants; derive from authoritative schemas when one exists. Do not force abstraction; keep local, boring code when the shape is clear. Scaffold enabling work before feature work.

* **Boundary discipline.** Validate, narrow types and handle errors where data crosses a system boundary: CLI arguments, configuration, network input and external APIs. Parse raw input into domain types there. Inside the boundary, trust those types: avoid re-validation and redundant nil checks. Keep transport and framework types out of the public surface. Put business logic in pure functions and keep the shell that calls them thin. If data is not crossing a boundary, do not validate it again.

* **High cohesion and low coupling.** Keep complexity belonging to one concern close together. Choose boundaries and ownership so a split isolates a responsibility rather than scattering its details.

* **Naming and readability.** Use file, type, function, variable and test names that communicate their role and relevant distinctions. Keep names consistent with actual contents and behavior. Avoid misleading, ambiguous or inconsistent names, and do not rename for preference alone.

* **Visual structure.** Use statement order, blank lines and local grouping to expose the code's logical steps. Keep closely related operations together and separate distinct phases or cases. Avoid dense blocks that hide structure and excessive separation that obscures dependencies. Prefer small layout changes when sufficient; do not extract helpers solely to shorten a function.

* **Minimize reader load.** Reader load is the work required to answer where a value comes from and what can change it. Reduce layers that only forward: collapse one-caller wrappers, adapters with no second implementation and pass-through methods. Shrink state scope: prefer returns over mutations, locals over fields, fields over module state and module state over globals. Derive values instead of keeping copies in sync. Define locals close to where they are used, but let high cohesion win when proximity and ownership conflict. Name an invariant once at the boundary, not in every consumer.

* **Reuse.** Prefer existing helpers and shared decisions over duplicating logic. Compare contracts before sharing; weigh saved maintenance against added dependencies and abstraction costs.

* **Minimal change and necessity.** Make the smallest change that solves the problem and bias toward deletion. Remove dead code, redundant validators, stub references and speculative guards before adding. Consolidate repeated decisions into one source of truth. Design for observed usage, not speculative edge cases. Before removing code, verify what depends on it; extra code can confuse maintainers about a purpose that does not exist. When minimalism and model-driven design conflict, add structure only when it removes invalid states, branches, duplicated decisions or likely drift; otherwise prefer the simpler code.

* **Backward compatibility is opt-in.** Assume backward compatibility is not required unless project guidance, a public contract or external users establish it. When changing an internal API, migrate all callers and delete the old path in the same change. Do not add compatibility shims, duplicate implementations, versioned aliases or deprecation layers by default. When backward compatibility is required, state the contract, migration path and when the old path will be removed.

* **Tests and automation.** Write assertions that catch realistic bugs in the changed behavior. Keep tests loose from implementation details where possible. Group related cases in the file's existing style so they are easy to find and understand. Ensure important tests run at the right time, including CI, nightly or justified manual runs.

* **Cost.** Assess data structures and algorithms against actual operations and input bounds. Skip work entirely where a configuration or input makes it unnecessary, such as when a feature is disabled. Do not optimize without evidence that the change matters.
