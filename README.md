# Almasi CLI

The dynamically acquired command interface of [Almasi](https://github.com/WordWield/almasi).
The loader acquires and updates this library before executing its entry.

```sh
almasi <controller> <method> <args>
almasi project start alexander.demo
almasi platform start
almasi library test o
almasi library run o --help
almasi project --help
```

Controller modules live under `root/commands/`. A module's snake_case
filename defines its controller name; it contains a corresponding PascalCase
class with a parameterless constructor. Python package discovery finds these
modules automatically. Public bound methods define commands, method docstrings
supply help, scalar annotations define positional argument types, scalar
parameters with defaults are optional positional arguments, and a final
`list[str]` parameter receives remaining arguments unchanged. Private methods
are not exposed.

The library controller preserves existing execution behavior: run executes the
selected library's standalone entry from the caller's directory; test executes
`root/test.py` from that library's checkout. Both delegate acquisition,
dependency installation and process replacement to the loader. Neither returns
on successful execution.

The project controller requires explicit full project identities:

```sh
almasi project start <user.project> [url] [host] [port]
almasi project delete <user.project>
almasi project rename <user.project> <user.new_project>
almasi project copy <user.project> <user.new_project>
almasi project copy <user.project.petal> <user.other_project.new_petal>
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
or SIGTERM invokes the native application stop. Only `project start` emits the
flushed `ALMASI_PROJECT_READY` record after successful startup.
Workspaces live under
`~/almasi/users/<user>/projects/<project>/`. The former workspace is not
migrated automatically. Ctrl+C stops the foreground project. Use the
filesystem to list local projects. Delete delegates to Project.delete.
Rename preserves repository history and moves the local workspace.
Copy delegates to Project.copy, creates independent private remote repositories
from the published source, and preserves descriptions. A full project copy
includes every valid petal repository. A petal copy requires an existing
destination project. Both identities must belong to the same user and have
the same kind. No ontology, local changes, old Git history or process state
is copied. Copy never launches or stops a project or petal. A destination
collision is rejected; remote failures may leave a partially created family.
Stop all project and app processes before delete or rename. These operations
are not atomic across repositories; failures propagate. There is no reset.

The argument-free `almasi platform start` runs the root Platform in the
foreground through the same CLI lifecycle. It uses the root's
private configuration rather than a user's Project configuration. Ctrl+C
stops the root application; independent Project containers retain their own
lifetimes. Use Python 3.11 or later, with Docker Engine and the Docker CLI available. The Docker CLI and SDK must
address the same Engine. A missing shared image is built before startup.

The previous flat `almasi run` and `almasi test` commands are now
`almasi library run` and `almasi library test`.

The loader's `almasi --version` remains an offline installer diagnostic.
The CLI is trusted executable code acquired using the same Git policy
as any other Almasi library.
