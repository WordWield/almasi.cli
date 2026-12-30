# Almasi CLI

The dynamically acquired command interface of [Almasi](https://github.com/WordWield/almasi).
The loader acquires and updates this library before executing its entry.

```sh
almasi <controller> <method> <args>
almasi project start alexander.demo
almasi platform start
almasi lib test o
almasi lib run o --help
almasi project --help
```

Controller modules live under `root/controllers/`. A module's snake_case
filename defines its controller name; it contains a corresponding PascalCase
`a.Singleton` subclass with a parameterless constructor. Native `view_modules`
discovers the controllers. Public methods declared on each controller define commands, method docstrings
supply help, scalar annotations define positional argument types, scalar
parameters with defaults are optional positional arguments, and a final
`list[str]` parameter receives remaining arguments unchanged. Private methods
and inherited framework methods are not exposed.

The CLI admits the selected method as the root operation of a Core Thread.
Synchronous and asynchronous commands share that execution. A returned Core
Future transfers the command lifetime to the dispatcher: the dispatcher waits
for it and requests actual cancellation on interruption. Commands returning
ordinary values finish immediately, except terminal Platform start, which composes
native tail after readiness. Project exposes an explicit native stop operation; it does not change application Future handling.
The existing Project and Platform entry selections extend their respective
application namespaces in the main CLI module before execution. Selection is
independent of lifetime handling: inside-container Platform and Project start return the shared Project Lifetime
Future. Direct host Platform start returns None after native readiness.

The `lib` controller replaces `library` and preserves existing execution behavior: run executes the
selected library's standalone entry from the caller's directory; test executes
`root/test.py` from that library's checkout. Both delegate acquisition,
dependency installation and process replacement to the loader. Neither returns
on successful execution.

The project controller requires explicit full project identities:

```sh
almasi project start <user.project> [url] [host] [port]
```

The selected user's private UTF-8 file
`~/almasi/users/<user>/.secrets/.env` (chmod 600) must contain
`GH_WORDWIELD_CLOUD_TOKEN`. The native Project Constants singleton supplies
default repository owners `wordwield-cloud` and `WordWield`, overridable
in .env. Ambient environment variables do not select the user or owners.
Start uses the shared Project library, not a concrete Project repository.
The optional URL controls public publication; host and port configure the
listener independently. The existing Project defaults apply when omitted.
Project start runs in the foreground through one CLI lifecycle; Ctrl+C
or SIGTERM invokes the native application stop.

The active Platform application uses the same Project controller to manage
native containers: `await cli.controllers.Project.start(name)` restores an
existing container, while passing its assigned URL, host and port provisions
it when absent. Both return only after native readiness and provide the actual
published URL to Platform. `await cli.controllers.Project.stop(name)` removes
the container and its owned network while preserving the durable Project
directory and ontology. The Engine socket remains exclusive to trusted Platform.
Project directories live under `~/almasi/users/<user>/projects/<project>/`.
Platform owns domain-level Project state and publication. CLI owns native Project containers and per-Project network topology; the running Project owns its Petals.

The argument-free `almasi platform start` creates or acquires the owned
`platform` Docker container from the Platform repository, waits for native
Discovery health and then follows stdout/stderr. Run with the approved
fine-grained read-only GitHub credential in the existing GH_TOKEN environment
variable; the operator must verify its repository scope and Contents read-only
permission before invoking the command. Do not use a Petal write credential.
The trusted Platform receives the existing durable Almasi directory at its
absolute host path and the native Engine socket. It does not publish a host
backend port. The root private .secrets/.env remains the source of application
configuration; configure a fixed positive PORT (default 8080). Inside Docker
the same CLI command starts the actual application at its native ingress IP.
Ordinary Projects must not receive the Engine socket. No application image build.

```sh
almasi platform start
almasi platform tail stdout stderr
```

Ctrl+C while observing logs does not stop Platform. Programmatic
`await cli.controllers.Platform.start()` on the host returns None after
native readiness and does not observe logs. A direct tail call accepts a list
of selected native channels (empty selects both). This revision does not yet
establish concurrent create/start convergence, private credential permission
verification, or multi-network restart listener selection. Those remain
native acceptance gates.

The loader's `almasi --version` remains an offline installer diagnostic.
The CLI is trusted executable code acquired using the same Git policy
as any other Almasi library.
