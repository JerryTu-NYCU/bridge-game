# Cross-platform Build Report

## Phase 9A.5.1 evidence-driven native build

Repository: `https://github.com/yoyo0213/bridge-game`

The bundle diagnosis and native build validation used only the repository's
manually dispatched GitHub Actions workflow. No GitHub Release was created,
and no other repository or ARG-NCTU resource was used.

### Root cause established from Windows evidence

The diagnostic Windows run was
[50522316395](https://github.com/yoyo0213/bridge-game/actions/runs/50522316395)
on commit `78c83e6287cf4a210b9f4448d276337d39bfc926`. Its restricted diagnostic
artifact recorded that `Analysis.datas` contained the source manifest with
destination `assets\\manifest.json`, and that the source and frozen manifest
SHA-256 values matched:
`00f8e69c54e8738e6bce66c88e16f205d548d797975f48fb7f56ea140d35432c9`.

The actual onedir output was `dist/BridgeGame/BridgeGame.exe` and
`dist/BridgeGame/_internal/assets/manifest.json`. The root-level
`dist/BridgeGame/assets/manifest.json` did not exist; the `_internal` manifest
and all 114 mapped asset files did exist. This was a runtime-root contract
mismatch (cases C and D), not a missing `Analysis.datas` entry or a failed
`COLLECT`. PyInstaller 6.22's onedir layout with
`contents_directory="_internal"` places runtime data under `_internal`, while
the validator had been checking the bundle root.

The first post-fix run then exposed stale manifest entries for unused,
nonexistent `effects/*` and `audio.skill` assets. Those source manifest
references were removed rather than weakening validation.

### Implemented contract and safety fixes

- Windows and macOS specs explicitly map assets and use `_internal` as the
  Windows onedir contents directory.
- `AssetManager`, `runtime_validate.py`, Windows smoke, and macOS smoke now use
  the same platform-specific runtime roots. Validators do not recursively
  search for a convenient manifest, fall back to the repository, or accept a
  stale dist directory.
- Validation rejects a missing manifest, wrong manifest directory, incomplete
  manifest resources, and repository-source fallback.
- Windows smoke runs the frozen executable and validator from separate
  temporary working directories, checks native process exit codes, retries
  temporary cleanup for Windows file locks, and fails before ZIP/checksum use
  when a build output is absent.
- macOS checksum validation compares the generated checksum with the exact ZIP
  path, avoiding a basename/cwd mismatch.
- A diagnostic-only artifact contains directory/TOC evidence and manifest
  hashes; it does not contain a release bundle, credentials, environment dump,
  user settings, or a full `dist` tree.

### Native build evidence before final report commit

All three successful runs below used commit
`023e8967ad8ce1d9a2a22745141aad73b5f5e84b`:

| Platform | Run | Native regression | Bundle and smoke | ZIP SHA-256 | Artifact |
| --- | --- | --- | --- | --- | --- |
| Windows x64 | [50525217391](https://github.com/yoyo0213/bridge-game/actions/runs/50525217391) | 23 passed | validator and frozen smoke passed | `af693b55acd18269a19a93e819ef75ac2a86141ebce050ff312804c623ff43c5` | [artifact 17323884685](https://github.com/yoyo0213/bridge-game/actions/runs/50525217391/artifacts/17323884685) |
| macOS arm64 | [50525023272](https://github.com/yoyo0213/bridge-game/actions/runs/50525023272) | 23 passed | validator and frozen smoke passed | `fa903221942bd519d956b95d3bf39c157910920477b5f5e6323473e708d80ff4` | [artifact 17324174560](https://github.com/yoyo0213/bridge-game/actions/runs/50525023272/artifacts/17324174560) |
| macOS x86_64 | [50525655675](https://github.com/yoyo0213/bridge-game/actions/runs/50525655675) | 23 passed | validator and frozen smoke passed | `f75810cd83c4812de1fe6b77cf72f87b95c947172fa82e90bbc24ea4966d6f2c` | [artifact 17324592994](https://github.com/yoyo0213/bridge-game/actions/runs/50525655675/artifacts/17324592994) |

The ZIP files are named `BridgeGame-v0.1.0-beta.1-windows-x64.zip`,
`BridgeGame-v0.1.0-beta.1-macos-arm64.zip`, and
`BridgeGame-v0.1.0-beta.1-macos-x86_64.zip`. The artifacts contain only each
ZIP and its `.sha256` sidecar. They are Actions artifacts, not a GitHub
Release.

### Local verification

On WSL/Linux, before the native runs:

- packaging-focused tests: 29 passed;
- the exact Actions platform test command: 23 passed;
- `actionlint`: passed;
- macOS shell syntax: passed;
- `compileall`: passed;
- `git diff --check`: passed.

The full 515-test game suite was not rerun because no shared game code,
rules, skill effects, scoring, TCP protocol, or GUI behavior was modified.
The existing Lobby timing flaky record is preserved: the historical full
source-side result was `511 passed, 1 failed` at
`tests/test_network_integration.py::test_lobby_disconnect_frees_a_slot_before_game_start`,
and rerunning that exact node passed (`1 passed`). It was not deleted,
skipped, xfailed, or hidden.

### Scope and remaining acceptance

The workflow remains `workflow_dispatch`-only with options `windows`,
`macos-arm64`, `macos-intel`, and `all`; it has no `push` or `pull_request`
trigger. Native GitHub-hosted runner builds and frozen smoke tests passed, but
the bundles have not been tested on the user's physical Windows or macOS
desktop. macOS artifacts are not Developer ID signed or notarized. No formal
Release was created.

For a manual run, open the
[Actions workflow](https://github.com/yoyo0213/bridge-game/actions/workflows/build-release.yml),
choose **Run workflow**, select a platform, set `ref` to the desired commit,
and leave `diagnostic` unchecked for a normal build. The final `all` run after
this report commit is the authoritative same-HEAD artifact set.
