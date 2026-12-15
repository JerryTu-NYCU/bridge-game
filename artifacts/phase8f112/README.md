# Phase 8F.1.12 GUI layout evidence

All `*-static.png` files in this directory were produced by the actual
`TableScene.draw()` renderer from serialized `PlayerView`-shaped fixtures.
They are Static Preview evidence, not hand-composed mockups.

- `before-central-panel.png` is the Phase 8F.1.9/8F.1.10 baseline showing the
  old information and central operation blocks.
- `after-full-table-static.png` and `normal-static.png` show the corrected
  single-felt table with top-left game information and lower-right prompt.
- `waiting-other-static.png`, `selected-card-static.png`,
  `trick-two-cards-static.png`, `trick-three-cards-static.png`, and
  `trick-four-cards-static.png` cover waiting, selection and trick progress.
- `bidding-static.png`, `operation-controls-static.png`,
  `skill-parameters-static.png`, and `room-exchange-static.png` cover compact
  controls without a central general-purpose panel.
- `hermit-result-static.png` preserves the private 隱者之紫 result text;
  `temporary-trump-static.png` distinguishes contract and actual trick trump;
  `multiple-skills-static.png`, `hand-13-static.png`, and
  `layout-marked-static.png` cover dense skill/hand/layout cases.
- `flash-static.png`, `replay-static.png`, `public-cards-static.png`,
  `swapped-seats-static.png`, and `round-result-static.png` are regression
  views from the ten existing preview family. The complete family is also
  emitted as `preview-normal.png`, `preview-skill_selection.png`,
  `preview-bidding.png`, `preview-flash.png`, `preview-shuffled.png`,
  `preview-public_cards.png`, `preview-replay.png`, `preview-duel.png`,
  `preview-swapped_seats.png`, and `preview-round_result.png`.

No real desktop-window capture was possible in the headless artifact
generator. TCP socket-backed GUI tests are run separately with localhost
socket permission. `tcp-headless-player-view.png` is the separate TCP
Headless capture: a real `GameServer`, `GuiNetworkSession` and three Bot
clients supplied the serialized `PLAYER_VIEW` consumed by `TableScene`.
It is not a real desktop-window capture.
