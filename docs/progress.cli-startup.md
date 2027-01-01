# Direct CLI startup

Owner-approved scope: B (direct startup commands), C (unchanged public/internal paths), A (coordinated merge). Composition commands are deferred in [future.cli.md](https://github.com/WordWield/almasi.cli/blob/docs/future-cli/docs/future.cli.md).

- B: source changes published to cli-startup branches in CLI, App and Project. CLI commands are bound by existing dispatcher. App delegates to the concrete checkout entry, and Project launches Petals through CLI. Common defaults moved to App.Constants. Explicit Platform name is currently constrained to the existing configured root identity; independent arbitrary root names require a further ownership decision.
- C: canonical Petal URL separator corrected in Project. Remaining transport/relay work depends on preserving full local mount paths even when no external origin is available.
- A: pending. No tests run, no code PR opened; current workflow starts CI on PR creation. Open or update coordinated PRs only when ready for merge acceptance. Existing PRs and pins from Core lifecycle-parent roadmap remain binding.

Iteration bases: CLI main 61c08893dd3f08a0e39002175f697578899b9d94; App external-url-cascade 31ad4831ec9d10cf6258a40f0eb3f95510e47390; Project lifecycle-parent c20bf38736fc8e532cee9d33509668273cb9d7ea. See [original progress](https://github.com/WordWield/almasi.a/blob/master/docs/progress.lifecycle-parent.md).
