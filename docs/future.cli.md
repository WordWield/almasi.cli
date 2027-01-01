# Future CLI composition commands

## Deferred intent

Expose existing owner operations through CLI when composition management from a terminal becomes necessary. Platform owns Projects; Project owns Petals (Apps in the Project role). CLI delegates to the existing owner and does not implement domain behavior. Do not introduce add/remove aliases or new domain operations merely for symmetry.

## Current scope

Only direct startup commands are in scope for the current CLI design:

```sh
almasi platform start [name] [url]
almasi project start <name> [url] [ip] [port]
almasi app start <name> [url]
```

Platform name defaults to platform. Project and App names are required. Common defaults belong to App.Constants; specialized defaults remain with their natural owners. This is the accepted target contract, not a statement that all commands are implemented. Existing unrelated CLI commands are not removed.

## Existing operations to expose later

Platform service (full user.project identity):
- create_project(name)
- delete_project(name)
- start_project(name)
- stop_project(name)

Project service (short Petal identity):
- create_petal(name, description=None, *, source=None)
- delete_petal(name)
- start_petal(name)
- stop_petal(name)
- rename_petal(name, new_name)

Additional candidates from the existing Project Development API: list_apps, copy_app, get_app_state, get_app_stdout, get_app_stderr, instructions. Review natural ownership before exposure; do not create a CLI dependency on a sibling protocol.

## Resumption

Revisit after the current B → C → A work is complete and the owner requests composition commands. Determine how a CLI invocation selects and communicates with an already-running owner; explicit Project identity versus execution context is unresolved. Preserve admission, lifecycle, and destructive deletion semantics. Creation/deletion and start/stop are distinct. Reuse existing operations and mechanisms; no new APIs or refactoring are authorized by this record.

References: [Platform service](https://github.com/WordWield/almasi.platform/blob/master/root/services/platform.py), [Project service](https://github.com/WordWield/almasi.project/blob/lifecycle-parent/root/services/project.py), [Project Development API](https://github.com/WordWield/almasi.project/blob/lifecycle-parent/root/controllers/mcp/development.py).
