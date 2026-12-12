# Bridge Game Project

## Project Goal

This is a four-player, two-team, four-round bridge-inspired card game written
in Python. The current playable target is a shared Terminal game. Future work
may add skill cards, a free LAN multiplayer prototype, and a GUI, but those
features are separate phases and must not be implemented prematurely.

## Current Development Phase

Phase 0, Phase 1A, Phase 1B, Phase 1C, and Phase 2 are implemented:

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

Current boundaries:

- No skill card is implemented.
- No socket server/client or multiplayer protocol is implemented.
- No GUI framework is selected or implemented.
- No formal TCP socket server/client, LAN lobby, reconnect protocol, or GUI is
  implemented. Phase 2 only supplies the data boundary for them.
- No skill card, Skill Engine, DISC resolver, or skill event priority system is
  implemented. Dynamic seat/team functions remain trusted internal operations;
  clients cannot invoke them as ordinary actions.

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
`complete_post_round()` marks formal `GAME_END`. No skill effect is currently
registered, so Terminal explicitly completes the empty window.

## Multiplayer Direction

The first multiplayer target is four players on one LAN:

- One player's computer runs the authoritative server and may also be a client.
- Other players connect using the host's LAN IP address and port.
- The prototype should use Python's standard TCP sockets and JSON messages.
- It must be free to use and must not require cloud hosting, accounts,
  databases, public domains, port forwarding, NAT traversal, or relay services.
- Client identity is bound to a stable `Player ID`, never inferred from a seat
  or team ID.
- Room codes, browser gameplay, and web deployment are not current requirements.

## Development Order

1. Phase 0: project baseline and documentation.
2. Phase 1A: foundation bug fixes and regression tests.
3. Phase 1B: Game Engine / Terminal separation.
4. Phase 1C: dynamic player seats, teams, contracts, and scoring architecture.
5. Phase 2: Action API, Player View, serialization, and lifecycle boundary.
6. Phase 3: four-player localhost multiplayer prototype.
7. Phase 4: free four-computer LAN multiplayer.
8. Phase 5: Skill Engine, skill lifecycle, and event system.
9. Phase 6: representative cards 13, 07, 05, 02, 17, 20, 16.
10. Phase 7: remaining cards and conflict tests.
11. Phase 8: formal GUI.
12. Phase 9: packaging, playtesting, balancing, and polish.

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
