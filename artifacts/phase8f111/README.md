# Phase 8F.1.11 GUI artifacts

These PNGs were rendered by the production Pygame scene/widgets with the
headless SDL driver, not by hand-written mock images:

- `main-menu.png` — actual `run_application()` menu screenshot.
- `skill-scenario-list.png` — `PracticeScenarioScene`, all 25 registry-backed entries.
- `practice-setup-hermit.png` — formal practice setup after selecting `scenario_11`.
- `custom-assignment.png` — `CustomPracticeScene` with P1/P2/P3 assignments.
- `combo-scenarios.png` — existing multi-skill scenario entries, including the
  all-multipliers option.
- `disc-test.png` — production `TableScene` after receiving a DISC cancellation
  event.
- `flash-test.png` — existing production `TableScene` Flash preview.

The TCP path was separately started with `GuiGameSession.start_practice(...,
scenario="scenario_11")`; it reached the authorized `skill_selection` view with
one GUI client and three scenario-aware Bot Clients. The bots were then closed
by the test harness, so the screenshot set does not claim a completed manual
skill action.
