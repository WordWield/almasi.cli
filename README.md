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
ordinary values finish immediately. No controller-specific stop lookup exists.
The existing Project and Platform entry selections extend their respective
application namespaces in the main CLI module before execution. Selection is
independent of lifetime handling: both start methods return the shared Project
Lifetime Future, and CLI does not invoke component-specific stop methods.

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
Both start commands run in the foreground through one CLI lifecycle; Ctrl+C
or SIGTERM invokes the native application stop.
Workspaces live under `~/almasi/users/<user>/projects/<project>/`.
Platform owns independent Project management; the running Project owns its Petals.

The argument-free `almasi platform start` runs the root Platform in the
foreground through the same CLI lifecycle. It uses the root's
private configuration rather than a user's Project configuration. Ctrl+C
stops the root application; independent Project containers retain their own
lifetimes. Use Python 3.11 or later, with Docker Engine and the Docker CLI available. The Docker CLI and SDK must
address the same Engine. A missing shared image is built before startup.

The loader's `almasi --version` remains an offline installer diagnostic.
The CLI is trusted executable code acquired using the same Git policy
as any other Almasi library.
