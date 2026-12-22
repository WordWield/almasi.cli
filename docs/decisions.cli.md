# CLI as an application protocol

## Objective

Make CLI a fourth application protocol alongside HTTP, MCP and Bus, preserving the generic App composition and Core lifecycle contracts. Keep almasi.cli as a separate library; expose application-specific commands through controllers/cli.

## Accepted decisions

### 1. Execution ownership

Application CLI controller operations execute inside the already running App instance. A command does not temporarily start an App to execute its controller. Universal start and stop commands remain outside the application controller catalog and belong to almasi.cli. They manage the application's process and delegate resource acquisition and release to its existing Lifecycle. App composition must not gain CLI-specific knowledge.

### 2. Instance addressing

The external `almasi <libname> start ...` command returns and prints the instance name. Subsequent commands address the instance as `almasi <libname> <instance> <action> ...`, including stop. The library name and instance name together identify the running application. This is the external CLI contract, not a change to the Core `Lifecycle.start()` return value (Lifetime Future). Instance name generation and safe cross-process resolution must be established using existing mechanisms wherever possible.

## Remaining decisions

3. Physical CLI transport and reuse of existing communication.
4. Publication and invocation contract for CLI controllers.
5. Preservation of existing commands and migration boundaries.

No production changes are authorized by this document alone.
