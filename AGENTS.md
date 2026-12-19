# Bridge Game Project

## Project Goal

This is a four-player, two-team, four-round bridge-inspired card game written
in Python. The project has a shared Terminal game, a server-authoritative TCP
prototype, and a Pygame GUI. The current work is presentation-only integration
of the user-provided 《來橋一下》 art/audio; game rules remain in the existing
core and later packaging/deployment phases must not be implemented prematurely.

## Current Development Phase

Phase 0, Phase 1A, Phase 1B, Phase 1C, Phase 2, Phase 3, Phase 4A, Phase 4B, Phase 4C, Phase 5, Phase 5.1, Phase 5.2, Phase 5.3, Phase 6A, Phase 6B, Phase 7A-1, Phase 7A-2, Phase 7B-1, Phase 7B-2, Phase 7C, Phase 7D, Phase 8A, Phase 8A.1, Phase 8B, Phase 8C, Phase 8C.1, Phase 8D, Phase 8E, Phase 8F.1, Phase 8F.1.1, Phase 8F.1.2, Phase 8F.1.3, Phase 8F.1.4, Phase 8F.1.5, Phase 8F.1.6, Phase 8F.1.7, Phase 8F.1.8, Phase 8F.1.9, Phase 8F.1.10, Phase 8F.1.11, Phase 8F.1.12, Phase 8G.1, Phase 8G.2–8G.3, Phase 8F.2B–8F.2D/8F.3A–8F.3B, Phase 8F.2E, Phase 8F.2F, Phase 8F.4, Phase 8F.4.1, Phase 8H, Phase 8H.1, Phase 9A.1, Phase 9A.2, Phase 9A.3, and Phase 9A.4 source-side preparation are implemented. Native Windows/macOS builds and validation remain pending. Phase 9B and later work have not started:

- Phase 0: repository baseline, requirements/runtime check, and documentation.
- Phase 1A: deal reset, 52-card integrity checks, injectable randomness, and
  regression coverage.
- Phase 1B: UI-independent `GameEngine` with programmatic bid/pass/play input;
  Terminal remains an adapter.
- Phase 1C: independent Player ID / Seat ID / Team ID, safe dynamic seat and
  team operations, seat-aware trick order, contract rebinding, immutable round
  team snapshots, and preview-versus-settlement scoring.
- Phase 2: serializable `ActionRequest` / `ActionResult`, trusted player
  identity boundary, action-window and monotonic state revision, request
  de-duplication, whitelisted per-player views, JSON-safe protocol helpers,
  public/private events, historical scalar snapshots, and explicit
  `POST_ROUND` / `GAME_END` lifecycle.
- Phase 3: localhost four-player TCP prototype using newline-delimited UTF-8
  JSON, a fixed four-player Lobby, session-to-Player ID binding, one
  server-authoritative `GameEngine`, a control queue for serialized mutations,
  per-player `PLAYER_VIEW`, disconnect handling, and real four-client
  integration tests.
- Phase 4A: configurable LAN bind address and port, startup connection
  guidance, best-effort LAN IPv4 display, bind failure handling, and LAN
  preparation tests. Cross-computer LAN play remains unverified.
- Phase 4B: development-only view-driven Bot Policy, Bot Client over the real
  `NetworkClient`, one-human/three-bot support, four-bot games, and seed-based
  Stress Test reporting.
- Phase 4C: read-only square-table Network Terminal Renderer using only the
  serialized per-player `PlayerView`, Seat ID based North/East/South/West
  layout, public trick and score display, private-hand legal-card markers,
  and renderer regression tests.
- Phase 5: optional SkillEngine framework, 25 definitions, 27 physical-card
  conservation ledger, private four-player selection window, public reward
  lifecycle, Action API and PlayerView extensions, ActiveEffect/Resolver and
  score-modifier boundaries, Terminal/Bot support, and regression tests.
- Phase 5.1: low-risk cleanup, documentation alignment, Terminal input
  regression checks, repository hygiene, and full localhost TCP validation.
- Phase 5.2: restored overhead square-table Network Terminal presentation,
  relative player perspective, fixed refresh, completed-trick visibility,
  recent events, formatted skill selection, and TCP wait/synchronization
  stabilization. No individual skill effects.
- Phase 5.3: removed the inappropriate whole-game deadline from human-plus-
  three-Bot play, added rejection resynchronization, slow-human coverage, and
  connection diagnostics.
- Phase 6A: implemented only skills 02, 05, 07, and 13 through the existing
  Action API, ActivationWindow, SecretChoiceWindow, EffectResolver,
  PlayerView, SkillPool, and Network Terminal. Added trusted local TCP
  scenarios.
- Phase 6B: implemented skills 17 DISC, 20 敗者食塵, and 16 尚書大人可真機靈.
  DISC uses the common EffectResolver cancellation hook; 20 uses the existing
  REPLAY_CARD ActionType; 16 uses the trusted atomic seat/team swap API.
  Added privacy, replay, dynamic-seat, final-round, and TCP scenario coverage.
- Phase 7A-1: implemented skills 01, 03, 08, 10, and 11. Added the formal
  BEFORE_BID window, shared minimum/maximum forced-card resolution, fixed
  Player-ID history permissions, additive score modifiers, physical-card
  transfers, private ordinary-card location queries, Bot support, trusted
  scenarios, and TCP integration coverage.
- Phase 7A-2: implemented skills 04, 06, and 09. Added server-owned ordinary
  hand redeal, time-limited public hand exposure, persistent per-player hand
  display order, Bot/Terminal support, and trusted TCP scenarios.
- Phase 7B-1: implemented skills 14, 19, and 21. Added separate contract and
  actual-trick trump state, delayed fixed-Player-ID leadership transfer,
  server-enforced next-lead suit restrictions, delayed DISC resolution,
  PlayerView/Terminal/Bot support, and unit/combination/TCP scenario coverage.
- Phase 7B-2: implemented skills 15 Flash, 18 預言家, 23 偶偶偶, and 24
  奇奇奇. Added the real PRE_BIDDING activation window, final-trick parity
  resolution, four-source Decimal score multipliers, server-side Flash opaque
  card-position tokens, token-aware PLAY/REPLAY/05 actions, and TCP privacy
  scenario coverage.
- Phase 7C: implemented skills 12 誅伏賜死, 22 黃金體驗鎮魂曲, and 25 乾坤大挪移.
  Added the shared per-trick winner-eligibility set, final-card prediction
  resolution after REPLAY_CARD, special duel comparison, activation-sequence
  seat-only swaps, POST_ROUND seat handling, PlayerView eligibility state,
  Bot support, trusted scenarios, and TCP coverage. All 25 skill definitions
  now have production handlers; Phase 8A preview work is tracked separately.
- Phase 7D: completed the final 25-skill rules, lifecycle, privacy, TCP, and
  conservation audit. Fixed skill 12 card lifecycle timing, trusted scenario
  reward ownership, and private event delivery when the bounded event ring is
  truncated at round end. Added the 82-scenario TCP audit and regression tests;
  no new gameplay skill or GUI work was introduced.
- Phase 8A/8A.1: added a Pygame read-only overhead table preview, reusable
  card and skill-card widgets, a PlayerView-shaped adapter, logical-canvas
  scaling and mouse coordinate conversion, ten offline preview scenes,
  headless PNG output, centralized table collision geometry, CJK/Latin text
  wrapping, bounded skill tooltips, and GUI regression tests. Phase 8B adds a
  non-blocking TCP session, existing ActionRequest translation, and a
  one-human/three-Bot demo while preserving these layout primitives.
- Phase 8C: adds server-order-preserving adaptive hand rectangles, overlap-aware
  hover and hit testing, mouse confirmation controls for bidding/cards/skills,
  shared data-driven skill parameter schemas, private history and result panels,
  and trusted `--scenario` GUI demo selection. It does not add gameplay rules or
  a second state store; the legacy text field is debug-only.
- Phase 8C.1: stabilizes the GUI TCP path after real mouse-play reproduction,
  removes Flash presentation-only fields from outgoing skill/card payloads,
  aligns 06/09 authorized target keys, makes the Lobby regression independent
  of concurrent JOIN ordering, and verifies all 25 skills through real TCP GUI
  interaction with external Bots.
- Phase 8D: adds a presentation-only, delta-time animation layer for card
  motion, trick wins, reshuffles, exchanges, skill feedback, round results and
  TCP event notifications. It supports normal/fast/off modes, explicit event
  de-duplication, duplicate-PlayerView-safe card motions, and keeps Flash
  privacy and all gameplay authority in the existing PlayerView/Action API
  boundary. It does not add rules, a second state model, blocking waits, or
  Phase 8E features.
- Phase 8E: adds a single-window `SceneManager`, main menu, GUI-owned
  host/join/practice Session lifecycle, TCP-driven Lobby, LAN bind display,
  local settings persistence, 25-card gallery, rules page, in-game menu,
  result and disconnect scenes. It reuses the existing Server, NetworkClient,
  Bot Client, PlayerView, Action API, and TableScene; it does not add a
  protocol, engine, game-state store, reconnect system, or gameplay rule.
- Phase 8F.1: adds a replaceable, cwd-independent `AssetManager`, JSON asset
  manifest, cached aspect-ratio-aware image loading, diagnostic-once fallback,
  shared playing-card and skill-card artwork hooks, menu/table visual polish,
  asset preview sheets, `ASSET_GUIDE.md`, and the asset requirements table.
  It preserves the vector fallback, PlayerView privacy boundary, TCP actions,
  and existing animation/event behavior; no gameplay or protocol code is
  changed.
- Phase 8F.1.1: fixes the formal `SceneManager` practice path so its
  `NetworkTableScene` shares the CLI demo's GUI-intent dispatcher, allowing
  candidate skill selection to reach the existing `SELECT_SKILL` Action API.
  It also adds consistent skill-selection prompts, a bounded scrollable skill
  gallery detail panel, and a real `run_application()` plus Pygame Event Queue
  TCP regression.
- Phase 8F.1.2: fixes round dealing to shuffle each fresh Deck with the game's
  shared RNG, preserves explicit-seed reproducibility, gives unseeded GUI
  practice a generated game seed, and adds four-round, all-pass-redeal,
  formal-menu, TCP, PlayerView, and GUI hand-consistency coverage.
- Phase 8F.1.3–8F.1.4: unifies the seven confirmed player-visible skill names
  through the Skill Registry and documents their homage direction without
  importing protected media. Adds a shared GUI card-selection controller so
  candidate skills, held no-parameter skills, and ordinary cards use
  select-then-confirm clicks; parameter skills, ROOM multi-select, Flash
  opaque tokens, replay, and bidding keep their dedicated controls.
- Phase 8F.1.5–8F.1.8: expands the logical felt to a full-screen table,
  centralizes table/pile/floating-panel geometry, adds authorized won-trick
  piles and non-blocking collection animation, and renders skill 07/08 history
  permissions as per-client face-up piles. It preserves the shared selection
  controller, PlayerView privacy boundary, server winner authority, and
  normal/fast/off animation modes. No gameplay rule or TCP action was added.
- Phase 8F.1.9: removes the four permanent in-table information/operation
  blocks in favor of one full-felt tabletop with anchored player labels,
  direct ordinary/skill cards, contextual controls, and compact public
  notices. It adds a reviewable 25-skill visual-feedback timing table,
  longer deduplicated announcements, and PlayerView-authorized persistent
  status badges. No gameplay rule, TCP action, or formal art/audio system was
  added.
- Phase 8F.1.10: removes obsolete hit-test compatibility, coordinates normal
  card/bid actions through the authoritative skill-window skip, and persists
  private skill 11 query feedback without adding a central operation panel.
- Phase 8F.1.11: expands the formal GUI single-player practice flow with
  data-driven selection of all 25 existing trusted skill scenarios, a
  conservation-checked custom initial offer editor, fixed/random practice
  seeds, scenario-aware Bot attachment, and restart/selection cleanup. It
  reuses the existing TCP Server, GameEngine, PlayerView, Action API and
  Scenario Registry; it does not add gameplay rules or media playback.
- Phase 8F.1.10/8F.1.11: remove obsolete hit-test compatibility, coordinate
  ordinary actions through an authoritative SKIP_SKILL then next-PlayerView
  coordinator, persist skill 11 private query results, and provide the formal
  trusted 25-scenario/custom-practice selector. PRE_BIDDING, POST_BIDDING,
  skill selection, ROOM, and replay remain explicit exceptions; no gameplay
  rule or TCP protocol redesign was added.
- Phase 8F.1.12: removes the general-flow central operation backdrop, moves
  concise prompts and compact controls to a lower-right tabletop anchor, and
  separates top-left game information from top-right public notices. Normal
  play, waiting, bidding, pending, exchange, replay and parameter states no
  longer cover the central trick. Special skill-selection and settlement
  screens remain temporary exceptions. No game rule, TCP protocol, or formal
  art/media system was changed.
- Phase 8G.1: documents private-LAN/Tailscale/WSL feasibility without choosing
  a deployment solution, rejects trusted practice initialization fields at the
  remote JOIN boundary, and ignores stale delayed GUI PlayerViews by server
  State Revision. Added real-TCP delayed-delivery and remote-initialization
  regression coverage; no game rule, skill effect, public exposure, firewall,
  WSL, or router configuration was changed.
- Phase 8G.2–8G.3: adds advisory interface-labelled host addresses, IPv4/
  hostname endpoint validation, player-facing DNS/timeout/refusal/closure
  diagnostics, background join cancellation cleanup, request-aware delayed GUI
  acknowledgements, and private-LAN/Tailscale/WSL operating guidance. TCP
  protocol and game rules remain unchanged; cross-computer reachability is not
  claimed as tested.
- Phase 8F.2B–8F.2D/8F.3A–8F.3B: integrates the user-provided 《來橋一下》
  Logo, menu/table/card/avatar/team/result art, optional imageio-ffmpeg menu
  video with static fallback, AudioManager music/SFX, runtime four-way deal
  animation, and server-authoritative result presentation. It does not add
  skill-specific anime videos, voice, skill SFX, gameplay rules, or protocol
  changes.
- Phase 8F.2E: corrects the formal-art GUI presentation layer. Shared 4:5
  skill-card geometry, contain rendering, nine-slice button backgrounds,
  portrait selection/gallery/practice cards, readable topbar information,
  WSL title fallback, and scrollable player-oriented rules are covered by
  layout and renderer regression tests. No game rule or protocol changes.
- Phase 8F.2F: fixes public-information flow layout, removes the full-size
  black button shadow, adds reusable decorative/standard/compact Button
  styles, enlarges readable bidding controls, rebalances main-menu spacing,
  and removes out-of-phase central trick prompts. Added GUI renderer and
  screenshot regression coverage; no game rule or protocol changes.
- Phase 8F.4: expands the existing Skill Feedback presentation layer with an
  authorized PlayerView-derived skill state, persistent player-facing
  operation guidance, ROOM public progress, authorized target highlighting,
  bounded public/private skill history, and Registry-backed short skill-card
  activation feedback. Normal/Fast/Off animation modes remain non-blocking;
  no gameplay rule, Action, TCP field, secret-data boundary, or second state
  store was added. Fixture artifacts are under `artifacts/phase8f4/`; real
  TCP/desktop validation is reported separately from fixture previews.
- Phase 8F.4.1: fixes shared skill/bidding modal close paths and Esc priority,
  blocks modal click-through without clearing presentation selection, and adds
  PlayerView-authorized current/highest bidding, per-player recent bids,
  complete bidding history, and Server-projected `legal_bids` button states.
  It does not change game rules, skill effects, scoring, Action types, or the
  Server-authoritative boundary. Fixture/TCP screenshot evidence is under
  `artifacts/phase8f41/`.
- Phase 8H: performed release-readiness, real TCP/Bot stress, controlled
  one-way GUI delivery-delay, formal-menu/session, resource, and Windows
  pre-packaging audits. No Windows EXE, network redesign, rule change, or
  specialized skill media was added.
- Phase 8H.1: fixed the real-TCP GUI acceptance driver using request-aware
  pending, post-poll authorized View synchronization, monotonic dirty-frame
  rendering, measured animation delta, and bounded rejection recovery. Added
  frame-budget/request-identity regressions. Final acceptance is 20/20
  historical groups, 506 passed twice, 5/5 no-skill stress and 5/5 skills
  stress; no game rules, protocol fields, or PlayerView boundaries changed.
- Phase 9A: added a Windows-native PyInstaller onedir/windowed specification,
  PowerShell build and smoke-test scripts, release metadata, Traditional
  Chinese player instructions, third-party notices, frozen asset resolution,
  LocalAppData settings, and user-facing startup logging. The scripts reject
  non-Windows/non-x64 builders and do not claim an EXE, ZIP, or Windows test
  result until a native Windows run completes.
- Phase 9A.1: added the official Noto Sans CJK TC Regular font and SIL OFL 1.1
  license to `assets/fonts/`, registered it in the asset manifest, made the
  bundled font the normal FontBook priority with safe system fallback, and
  documented the WSL-to-Windows copy/build/smoke workflow. No Windows binary
  has been produced in WSL.
- Phase 9A.2–9A.4: added macOS native arm64/x86_64 app-bundle specs and
  build/smoke scripts, manifest-driven frozen resource validation shared by
  platforms, macOS Application Support/Library log paths, macOS interface
  address handling, a manual GitHub Actions workflow with independent native
  Windows/Apple Silicon/optional Intel jobs, ZIP/checksum/build metadata, and
  cross-platform operator/player guides. No workflow was triggered and no
  Windows EXE or macOS APP is claimed from WSL.

Current boundaries:

- Production handlers now exist for all 25 skill definitions: 01 through 25,
  with the physical-card count remaining 27 because skill 13 has three cards.
- Phase 3 supplies a localhost socket server/client and protocol; Phase 4A
  also supports explicitly requested `0.0.0.0` LAN binding. This remains a
  prototype and has not been tested across separate computers.
- Pygame is used for the offline preview, the Phase 8B/8C network GUI adapter,
  the Phase 8D presentation-only animation layer, and the Phase 8E application
  shell and the Phase 8F.1.5–8F.1.10 full-felt/pile/feedback presentation;
  it still never owns authoritative game state or game rules.
- No LAN discovery, authentication, reconnect protocol, game-state persistence,
  spectator mode, or Phase 9B/9C work is implemented. Phase 8E only persists
  local presentation settings; the current Phase 8F.2B–8F.2D/8F.3A–8F.3B
  integration is presentation-only and does not add formal game rules, skill
  media, or protocol changes. No system firewall,
  WSL, router, or network
  configuration is changed by the project.
- Native release builds are platform-specific PyInstaller outputs from
  `packaging/windows/` or `packaging/macos/`; the gameplay, GUI, TCP protocol,
  PlayerView, assets, and Bot remain shared. macOS test packages are not
  Developer ID signed or notarized by this repository.
- Bots are development/test tools only; they are not formal AI opponents and
  never take over a disconnected player.
- Phase 7B-2 uses only the centralized delayed-effect ordering needed by the
  implemented effects; it is not a general conflict resolver. Flash opaque
  tokens are per-player and per-current-hand, and are never a second card
  ledger. Phase 7B-1 uses only the centralized delayed-effect ordering needed by 14,
  19, and 21; it is not a general conflict resolver. Dynamic seat/team functions remain trusted
  internal operations; clients cannot invoke them as ordinary actions.
- Phase 5 is opt-in through `skills_enabled` or the `--skills` development
  switch. The default game remains the original no-skill game.
- Phase 8B/8C GUI network mode is an adapter over the existing TCP Client and
  PlayerView protocol. The default no-skill game remains unchanged, and
  trusted scenario setup is not exposed as a remote action.
- External three-Bot play attached to a human has no automatic whole-game
  deadline by default. Finite deadlines remain available for four-Bot stress
  tests. A rejected Action must be followed by an authorized PlayerView
  refresh before a client retries; this does not remove server validation.
- Optional `--debug` diagnostics may report the first observed connection
  close, reason, player/session, and non-secret game context. Diagnostics must
  never include another player's private hand or skill cards.
- GUI card selection is presentation state only. The shared controller binds
  a selection to the authorized Player ID, Action Window, State Revision, and
  skill instance or opaque card token; only `submit_gui_intent()` creates and
  sends ActionRequests.

## Architecture Principle

Keep game logic independent from UI and networking. Domain code must not
depend on `input()`, `print()`, Terminal rendering, Pygame, FastAPI,
WebSocket, browser code, or a specific GUI framework.

`GameEngine` owns game flow and accepts programmatic actions. Terminal code is
responsible for input, output, rendering, and translating user choices into
engine calls. Normal Terminal operations now use `handle_action()` with
`ActionRequest`. Future clients must not receive the complete authoritative
game state merely to hide private information in the UI; use
`build_player_view(player_id)` instead.

`GameState.is_finished` means that four rounds have been settled and a fifth
round cannot start. The fourth-round boundary then enters
`GamePhase.POST_ROUND`; trusted future post-round effects may run before
`complete_post_round()` marks formal `GAME_END`. Skill card ownership remains
centralized in `SkillPool`; `Player` does not become a second skill-card
authority.

## Multiplayer Direction

The Phase 3 target is four players on one machine through `127.0.0.1`:

- The server owns the authoritative engine and may be paired with four local
  clients.
- The prototype uses Python's standard TCP sockets and newline-delimited JSON
  messages.
- A disconnected lobby session frees its fixed slot; a disconnect during a
  game aborts the game. Reconnect and AI takeover are intentionally absent.

The Phase 4 target is four players on one LAN:

- One player's computer runs the authoritative server and may also be a client.
- Other players connect using the host's LAN IP address and port.
- It must be free to use and must not require cloud hosting, accounts,
  databases, public domains, port forwarding, NAT traversal, or relay services.
- Client identity is bound to a stable `Player ID`, never inferred from a seat
  or team ID.
- Room codes, browser gameplay, and web deployment are not current requirements.

Phase 4A only prepares explicit LAN binding and operator instructions. Phase
4B adds Bot Clients and stress simulations so development does not require four
physical computers. Phase 4C restores the square-table Terminal experience for
network clients without weakening the server-authoritative or PlayerView
privacy boundary. Phase 5 adds optional secret selection over the same Action
API and per-player View; cross-computer LAN validation remains deferred.

## Development Order

1. Phase 0: project baseline and documentation.
2. Phase 1A: foundation bug fixes and regression tests.
3. Phase 1B: Game Engine / Terminal separation.
4. Phase 1C: dynamic player seats, teams, contracts, and scoring architecture.
5. Phase 2: Action API, Player View, serialization, and lifecycle boundary.
6. Phase 3: four-player localhost multiplayer prototype (implemented).
7. Phase 4A: LAN connection preparation (implemented; cross-computer test pending).
8. Phase 4B: development Bot Client and Stress Test (implemented).
9. Phase 4C: Network Terminal square-table Renderer (implemented).
10. Phase 5: Skill Engine, skill lifecycle, and event system (framework
    implemented; individual effects remain unavailable).
11. Phase 5.1: cleanup and stabilization (implemented; no individual effects).
12. Phase 5.2: Terminal UI restoration and fixed refresh (implemented).
13. Phase 5.3: TCP wait/synchronization stabilization and diagnostics
    (implemented).
14. Phase 6A: representative cards 13, 07, 05, and 02 (implemented).
15. Phase 6B: cards 17, 20, and 16 (implemented).
16. Phase 7A-1: cards 01, 03, 08, 10, and 11 (implemented).
17. Phase 7A-2: cards 04, 06, and 09 (implemented).
18. Phase 7B-1: cards 14, 19, and 21 (implemented).
19. Phase 7B-2: cards 15, 18, 23, and 24 (implemented).
20. Phase 7C: cards 12, 22, and 25 (implemented; 25/25 skill handlers).
21. Phase 7D: final 25-skill audit, TCP/privacy/conservation regression, and
    documentation (implemented).
22. Phase 8A: Pygame GUI foundation and offline previews (implemented).
23. Phase 8A.1: GUI geometry, text layout, tooltips, and resize fixes (implemented).
24. Phase 8B: network GUI vertical slice over TCP and one-human/three-Bot demo
    (implemented).
25. Phase 8C: adaptive hand layout, mouse-first controls, shared skill
    selectors, private-history/result panels, and trusted scenario GUI entry
    (implemented).
26. Phase 8C.1: GUI TCP stability, 25-skill mouse matrix, and regression audit
    (implemented).
27. Phase 8D: non-blocking GUI animation layer, TCP event feedback, animation
    modes, preview artifacts, and regression/integration audit (implemented).
28. Phase 8E: main menu, GUI-owned LAN room/session flow, practice mode,
    settings, gallery, rules, result and disconnect scenes (implemented).
29. Phase 8F.1: replaceable assets, visual polish, asset preview tooling, and
    GUI fallback/resource documentation (implemented).
30. Phase 8F.1.1: formal-menu practice integration fix, shared GUI intent
    dispatch, skill-selection prompt consistency, gallery detail scrolling,
    and end-to-end TCP event-queue regression (implemented).
31. Phase 8F.1.2: round-deal RNG fix, unseeded practice seed handling, and
    four-round/formal-entry hand consistency regression (implemented).
32. Phase 8F.1.3–8F.1.4: player-visible skill-name alignment and shared
    select-then-confirm GUI selection controller (implemented).
33. Phase 8F.1.5–8F.1.8: full-table layout, won-trick piles, authorized pile
    reveal, collection animation, and GUI/TCP regression audit (implemented).
34. Phase 8F.1.9: single-felt tabletop, contextual operation controls,
    public notices, persistent skill statuses, and visual-feedback regression
    audit (implemented).
35. Phase 8F.1.10: remove obsolete hit-test compatibility, coordinate normal
    action auto-skip, and persist private skill 11 query feedback (implemented).
36. Phase 8F.1.11: formal-menu skill scenario selector, custom practice
    assignment, trusted scenario Bot flow, fixed/random seed controls, and
    practice restart cleanup (implemented; not committed).
37. Phase 8F.1.12: no-central-panel tabletop prompts, lower-right controls,
    top-left game information, top-right public notices, and GUI layout
    regression coverage (implemented; not committed).
38. Phase 8G.1: cross-network feasibility, Tailscale/WSL analysis, trusted
    initialization boundary, and delayed TCP/GUI regression coverage
    (implemented; not committed).
39. Phase 8G.2–8G.3: endpoint-labelled host/join flow, player-facing network
    diagnostics, cancellation cleanup, delayed-action identity handling, and
    private-network operating documentation (implemented; not committed).
40. Phase 8F.2B–8F.2D/8F.3A–8F.3B: official art/audio integration, optional
    menu video fallback, four-way deal animation, base SFX, and result
    presentation (implemented; not committed).
41. Phase 8F.2E: formal-art GUI layout, shared skill-card/button rendering,
  portrait selection/gallery/practice layout, readable rules, and renderer
  regression coverage (implemented; not committed).
42. Phase 8F.2F: public-information spacing, button style tiers, compact
  bidding controls, transparent button silhouettes, menu spacing, and GUI
  renderer regression coverage (implemented; not committed).
43. Phase 8F.4: authorized skill feedback state, persistent operation guidance,
    ROOM progress, skill event history, activation card feedback, and GUI
    regression coverage (implemented; not committed).
44. Phase 8F.4.1: modal interaction fixes, authorized bidding feedback, legal
    bid presentation, Pygame Event Queue coverage, and GUI/TCP regression
    coverage (implemented; not committed).
45. Phase 8H: release-readiness, TCP/Bot stress, GUI/session audit, controlled
  latency, and Windows pre-packaging audit (implemented).
46. Phase 8H.1: GUI/TCP acceptance stability, measured draw profiling,
  request-aware test synchronization, and final regression audit (implemented;
  no rules, protocol, or network architecture changes).
47. Phase 9A: Windows portable packaging preparation (implemented; native
  Windows build and validation pending).
48. Phase 9A.1: Windows build final preparation, bundled CJK font, and
  operator documentation (implemented; native Windows build and validation
  pending).
49. Phase 9A.2–9A.4: cross-platform native packaging, manual GitHub Actions,
  manifest validation, ZIP/checksum metadata, and operator/player guides
  (source-side implementation complete; native builds and validation pending).
50. Phase 9B: cross-computer LAN/Tailscale playtest (not started).
51. Phase 9C: balancing and polish (not started).

Do not implement later phases prematurely. V4.1 rules marked as pending
confirmation must remain pending; do not silently turn recommendations into
formal game rules.

## OOP and Software Design

This project should be designed primarily using object-oriented programming.

Prefer appropriate use of:

- Encapsulation
- Abstraction
- Inheritance when there is a genuine "is-a" relationship
- Polymorphism
- Composition
- Abstract Base Classes (ABC)
- Properties when appropriate
- Enums for fixed domain concepts
- Type hints
- Dataclasses when they improve clarity
- Dependency injection when useful
- SOLID principles where appropriate
- Design patterns when they solve a real architectural problem

Important principles:

- Prefer composition over unnecessary inheritance.
- Do not introduce inheritance only to demonstrate OOP.
- Avoid overly complex abstractions.
- Each class should have a clear responsibility.
- Keep coupling between modules low.
- Keep game logic independent from UI and networking.
- Prefer interfaces/abstractions at boundaries where future implementations may change.

When implementing a feature, consider whether an OOP or advanced OOP technique would improve the design.

If introducing an advanced OOP technique or design pattern, briefly explain:
1. What technique is being used.
2. Why it is appropriate here.
3. What problem it solves.

## Development Workflow

For each feature:

1. Inspect the existing repository.
2. Implement only the requested feature.
3. Add or update tests.
4. Run pytest.
5. Avoid modifying unrelated files.
6. Explain major architectural changes before making them.

## Git

Keep changes small and focused.

Do not commit generated files, virtual environments, secrets, or cache files.
