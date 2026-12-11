# Almasi CLI

The dynamically acquired command interface of [Almasi](https://github.com/WordWield/almasi).
The loader acquires and updates this library before executing its entry.

```sh
almasi <controller> <method> <args>
almasi project start alexander.demo
almasi library test o
almasi library run o --help
almasi project --help
```

Controller modules live under `root/controllers/`. A module's snake_case
filename defines its controller name; it contains a corresponding PascalCase
class with a parameterless constructor. Python package discovery finds these
modules automatically. Public bound methods define commands, method docstrings
supply help, scalar annotations define positional argument types, and a final
`list[str]` parameter receives remaining arguments unchanged. Private methods
are not exposed.

The library controller preserves existing execution behavior: run executes the
selected library's standalone entry from the caller's directory; test executes
`root/test.py` from that library's checkout. Both delegate acquisition,
dependency installation and process replacement to the loader. Neither returns
on successful execution.

The project controller requires explicit full project identities:

```sh
almasi project start <user.project>
almasi project delete <user.project>
almasi project rename <user.project> <user.new_project>
```

The selected user's private UTF-8 file
`~/almasi/users/<user>/.secrets/.env` (chmod 600) must contain
`GH_WORDWIELD_CLOUD_TOKEN`. The native Project Constants singleton supplies
default repository owners `wordwield-cloud` and `WordWield`, overridable
in .env. Ambient environment variables do not select the user or owners.
Start acquires the concrete project repository from almasi.project.template
if absent and executes its entry. Workspaces live under
`~/almasi/users/<user>/projects/<project>/`. The former workspace is not
migrated automatically. Ctrl+C stops the foreground project. Use the
filesystem to list local projects. Delete delegates to Project.delete.
Rename preserves repository history and moves the local workspace.
Stop all project and app processes before delete or rename. These operations
are not atomic across repositories; failures propagate. There is no reset.

The previous flat `almasi run` and `almasi test` commands are now
`almasi library run` and `almasi library test`.

The loader's `almasi --version` remains an offline installer diagnostic.
The CLI is trusted executable code acquired using the same Git policy
as any other Almasi library.
