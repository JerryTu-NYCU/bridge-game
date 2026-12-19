# Phase 8H.1 GUI/TCP Acceptance Stability

Phase 8H.1 is complete. It fixed acceptance-driver synchronization and
unnecessary dirty-frame rendering without changing game rules, skill effects,
scoring, TCP protocol, Server authority, or PlayerView privacy. No Windows EXE
was produced and no Windows or cross-computer result is claimed.

## Root-cause investigation

The historical failed nodes were:

- `tests/test_gui_phase8c.py::test_real_tcp_skill_mouse_games_are_repeatable[880]`
- `tests/test_gui_phase8c1.py::test_each_skill_uses_real_gui_mouse_path_and_tcp_action[2]`
- `tests/test_gui_phase8c1.py::test_each_skill_uses_real_gui_mouse_path_and_tcp_action[9]`
- `tests/test_gui_phase8c1.py::test_each_skill_uses_real_gui_mouse_path_and_tcp_action[13]`
- `tests/test_gui_phase8c1.py::test_each_skill_uses_real_gui_mouse_path_and_tcp_action[19]`

During the two earlier full-suite baselines, the same family also surfaced as
`tests/test_gui_phase8c.py::test_real_tcp_skill_mouse_games_are_repeatable[883]`
and matrix parameters `[3]`, `[7]`, `[10]`, and `[20]`. They were included in
the same diagnosis; the five original Phase 8F.4.1 nodes above were the
required repeated acceptance set.

The original assertion locations were the matrix `used and used_accepted`
assertion and the long-flow `final_result` assertion. The evidence separated
the causes as follows:

| Case | Actual state at deadline | Evidence | Classification |
| --- | --- | --- | --- |
| Skill matrix 02/09/13/19 | Server was still in round 1 bidding, P1 turn, revision 15, `bidding:r1:a1:turn0`; no target skill Action had been sent. | No rejected skill `ActionResult`; the socket close and `peer_closed` log happened only during test cleanup. | Test-driver synchronization plus high-frequency draw |
| Long flow 880 | Round 3, trick 2, `BEFORE_PLAY`, revision 354; Bot-3 reached its 120-second test timeout. | Server had continued advancing and did not abort at lobby or initial bidding. | Formal GUI acceptance driver rendering cost |
| Earlier long flow 883 | Round 4, trick 2, revision 487 before cleanup. | Bot timeout/broken pipe followed the test deadline, not a Server rule rejection. | Same rendering/deadline condition |

Monotonic diagnostics showed the matrix driver performing 2,577 draws in one
25-second failure, consuming 11.60 seconds in `draw()`; the maximum measured
draw was 118.9ms. `poll()` consumed only 95ms total. A successful long-flow
profile measured 273 draws, 13.70 seconds in draw, and a 108.1ms maximum. cProfile
identified 74,321 Pygame blits and repeated skill-card/font drawing as the main
cost; socket polling and PlayerView application were not the bottleneck.

There was no evidence for a stuck authoritative game, TCP framing loss, stale
View suppression of the required ActionResult, port collision, or residual
thread/listener from earlier tests. A transient `skill_selection` View without
the requested candidate was also observed; the old driver asserted immediately
instead of waiting for the next authorized View in the same finite deadline.

## Fixes

- Bound GUI acceptance rendering to a monotonic 60 FPS frame budget, rendering
  changed authorized state immediately and avoiding unchanged full-table draws
  when no animation is active.
- Read `GuiNetworkSession.latest_view` after draining protocol messages rather
  than making action decisions from a pre-drain local View.
- Bound every GUI pending latch to its exact `ActionRequest.request_id` and
  `action_window`.
- Wait for the authorized skill candidate View instead of assuming that the
  phase label and candidate payload arrive in the same test iteration.
- The long-flow driver now uses measured monotonic animation delta time and
  retries a rejected request only after the next authoritative View; it does
  not hide rejections or extend the deadline.
- Added regression coverage for dirty-frame rendering and request identity.

No production game rule, SkillEngine, protocol field, or authority boundary was
changed. The optimization is in the real Pygame/TCP acceptance driver; formal
GUI animation behavior remains available whenever an animation is active.

## Final acceptance results

- Historical five-node groups: **20/20 groups passed**, 341.22 seconds total.
- Full pytest after the final fix: **506 passed, 0 failed** twice:
  - 444.06 seconds
  - 447.49 seconds
- Formal GUI/session/Event Queue focused suite: **67 passed**.
- No-skill TCP stress: **5/5** complete four-round games, 20 rounds, 260
  tricks, 0 timeout.
- Skills-enabled TCP stress: **5/5** complete four-round games, 20 rounds,
  260 tricks, 0 timeout, no Action rejection accumulation.
- `compileall -q bridge_game tests`: passed.
- `git diff --check`: passed.
- Final cleanup inspection found no residual project test process or Bridge
  Game TCP listener (pre-existing unrelated localhost services were left
  untouched). The acceptance runs used real TCP sockets, real Pygame Surfaces and
  the existing GUI hit-testing path; they were not converted to mocks or direct
  GameEngine calls.

## Current release status

The Python/Pygame prototype is stable for the tested localhost and controlled
delivery-delay scenarios. Cross-computer LAN/Tailscale play, native Windows
packaging, and clean Windows SDL/audio/video validation remain pending. The
official Noto Sans CJK TC Regular font and its SIL OFL 1.1 license are now
bundled in `assets/fonts/` and covered by a Pygame glyph regression.
The following remain intentionally paused: 25 skill-specific animations, skill
SFX, character voices, anime video integration, and additional art. Existing
music, base SFX, generic animations, and operation guidance remain.

## Windows pre-packaging conditions

The existing audit found cwd-independent AssetManager paths, platform-specific
settings locations, IPv4/hostname validation, and static media fallback. A
future distribution still needs a bundled interpreter, package/assets/manifest,
an authorized CJK font, optional `imageio-ffmpeg` handling, writable settings
and log paths, and clean Windows validation. Runtime assets are about 26MB,
including the bundled CJK font, and
`art_import_v2` about 12MB; source assets remain intentionally preserved.

## Phase 9A follow-up validation (not completed here)

Run the native Windows build and smoke test from `WINDOWS_BUILD_GUIDE.md`, then
verify Pygame/audio/font/video fallback and socket/thread cleanup on a clean
Windows environment. The WSL checkout cannot produce a Windows EXE.

## Phase 9B cross-network acceptance suggestion (not started)

Use four physical computers for one complete no-skill LAN game and one complete
skills game over privately authorized Tailscale, recording one-way and round
trip latency separately. Also verify human idle time, join cancellation, room
full/close, in-game disconnect, stale ActionResult/View behavior, normal exit,
and Flash/private-query/secret-trap PlayerView isolation.

Phase 8H.1 stopped before packaging. No commit, push, Windows binary build,
new skill media, network redesign, or rule changes were performed.

## Phase 9A packaging preparation

Phase 9A packaging configuration is now present under `packaging/windows/`:

- `BridgeGame.spec` targets a native Windows x64 `onedir/windowed` build and
  collects only the runtime package, `assets/`, the Windows
  `imageio-ffmpeg` wheel data, and release notices/instructions.
- `build.ps1` checks the native OS and architecture, records Git HEAD and dirty
  state, builds `BridgeGame.exe`, creates the ZIP and SHA-256 sidecar, and
  refuses to treat a non-Windows interpreter as a builder.
- `smoke_test.ps1` checks representative resources and launches the bundle from
  a separate working directory.
- Frozen asset resolution, LocalAppData settings, and a user-writable log at
  `%LOCALAPPDATA%\BridgeGame\logs\bridge_game.log` are supported by the GUI.

The current WSL session contains Windows interop paths but cannot successfully
invoke `powershell.exe` or Windows Python (`UtilBindVsockAnyPort` / exit 1), and
there is no Linux PyInstaller in the project environment. Therefore this
checkout has **not** produced or validated a Windows EXE/ZIP, and no ZIP size or
checksum is reported. The repository now includes one official bundled CJK
Regular font and its license; native Windows loading and smoke verification
remain a release prerequisite.
The first native Windows operator command is documented in
`WINDOWS_BUILD_GUIDE.md`.

The Phase 9A.1 source-side regression pass completed with 510 passed tests,
`compileall -q bridge_game tests`, and `git diff --check`. The focused
the packaging/runtime regression file passed 4 tests. Real localhost stress passed 3/3
no-skill games and 3/3 skills-enabled games (12 rounds and 156 tricks per
group, no timeout). These are Linux source/TCP results; they do not upgrade to
Windows EXE validation.

## Phase 9A.2–9A.4 cross-platform release preparation

Source-side release configuration now includes:

- `packaging/macos/BridgeGame.spec` for native macOS `BridgeGame.app` bundles,
  with separate arm64 and x86_64 builds and no Universal 2 claim.
- `packaging/macos/build.sh` and `smoke_test.sh`, including extracted-ZIP
  validation, architecture checks, full manifest resource checks, and headless
  menu startup.
- `packaging/common/runtime_validate.py`, which expands the shared asset
  manifest and checks formal assets, font/license, media, notices, guide,
  metadata, executable and forbidden development content for both platforms.
- `.github/workflows/build-release.yml`, a manually triggered workflow using
  `windows-2025`, `macos-15`, and optional `macos-15-intel`; jobs are independent,
  use minimal `contents: read`, create ZIP/checksum artifacts, and do not publish
  a GitHub Release.
- `MACOS_BUILD_GUIDE.md`, `GITHUB_ACTIONS_GUIDE.md`, and
  `CROSS_PLATFORM_PLAY_GUIDE.md`.

macOS settings use `~/Library/Application Support/BridgeGame`; logs use
`~/Library/Logs/BridgeGame`. Linux behavior and Windows LocalAppData behavior
remain unchanged. The GUI, GameEngine, SkillEngine, Action API, PlayerView and
TCP protocol remain shared; no gameplay, scoring, reconnect or GUI redesign was
introduced.

This WSL environment has not generated or executed a native Windows EXE or
macOS APP. No GitHub Actions run, commit, push, signing, notarization, or formal
GitHub Release was performed. Native build, Finder/Explorer launch, actual
audio/video, no-Python play, Windows/macOS mixed TCP, and four-computer network
play remain explicitly unverified.

The final local source-side check after the macOS frozen-resource fix reported
`511 passed, 1 failed`; the sole failure was the existing lobby slot timing test
`tests/test_network_integration.py::test_lobby_disconnect_frees_a_slot_before_game_start`.
Rerunning that exact node passed (`1 passed`), so no test was skipped, weakened,
or changed. The full result remains a Linux/WSL source and localhost TCP result,
not native Windows/macOS acceptance.

## Phase 9A.5.1 native bundle evidence and current readiness

The native build process has now been validated on GitHub-hosted standard
runners. Detailed evidence, checksums, run links, and the manifest diagnosis
are recorded in
[`CROSS_PLATFORM_BUILD_REPORT.md`](CROSS_PLATFORM_BUILD_REPORT.md).

The Windows diagnostic artifact proved that `Analysis.datas` and `COLLECT`
were correct: PyInstaller placed the manifest and its 114 mapped assets under
`dist/BridgeGame/_internal/assets/`. The failure was the validator expecting
the manifest at the onedir bundle root. The runtime-root contract is now
shared by the Windows/macOS specs, `AssetManager`, bundle validator, and both
frozen smoke tests. Stale manifest references were also removed after the
first corrected build exposed them.

The latest pre-report-commit native runs all passed on commit
`023e8967ad8ce1d9a2a22745141aad73b5f5e84b`:

- Windows x64: run `50525217391`, 23 platform regression tests passed,
  validator passed, frozen smoke passed, ZIP/checksum uploaded.
- macOS arm64: run `50525023272`, 23 platform regression tests passed,
  validator passed, frozen smoke passed, ZIP/checksum uploaded.
- macOS x86_64: run `50525655675`, 23 platform regression tests passed,
  validator passed, frozen smoke passed, ZIP/checksum uploaded.

The historical Lobby timing flaky record remains unchanged. The source-side
baseline that reported `511 passed, 1 failed` still identifies
`tests/test_network_integration.py::test_lobby_disconnect_frees_a_slot_before_game_start`;
the exact test passed when rerun, and no test was deleted, skipped, xfailed, or
weakened.

These are native GitHub-hosted runner results, not physical desktop
acceptance. Windows Explorer launch, macOS Finder launch, unsigned-app
Gatekeeper behavior, actual user hardware audio/video, and cross-computer play
remain pending. The macOS bundles are not signed or notarized. No public
GitHub Release was created.
