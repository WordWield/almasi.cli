# CLI as an application protocol

## Objective

Make CLI a fourth application protocol alongside HTTP, MCP and Bus, preserving the generic App composition and Core lifecycle contracts. Keep almasi.cli as a separate library; expose application-specific commands through controllers/cli.

## Accepted decisions

### 1. Execution ownership

Application CLI controller operations execute inside the already running App instance. A command does not temporarily start an App to execute its controller. Universal start and stop commands remain outside the application controller catalog and belong to almasi.cli. They manage the application's process and delegate resource acquisition and release to its existing Lifecycle. App composition must not gain CLI-specific knowledge.

## Remaining decisions

2. Addressing and identity of running application instances.
3. Physical CLI transport and reuse of existing communication.
4. Publication and invocation contract for CLI controllers.
5. Preservation of existing commands and migration boundaries.

No production changes are authorized by this document alone.
