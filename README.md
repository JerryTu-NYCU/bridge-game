# Bridge Game

目前版本是四人、兩隊、四輪的 Terminal 遊戲，保留既有 Bidding、合約、跟牌、13 墩與自訂計分規則。Phase 2 已加入可序列化的 Action API、state revision、action window、request_id 去重、白名單 Player View、公開／私人事件與 JSON 轉換。技能卡、多人連線與 GUI 尚未實作。

## 啟動遊戲

```bash
python3 main.py
```

Terminal 版本會以 North、East、South、West 建立四位玩家，依序進行四輪遊戲。玩家透過 Terminal 輸入叫牌、Pass 與出牌。

## 執行測試

```bash
python3 -m pytest -q
```

測試使用 `pytest`。實際套件版本以目前 Python 環境為準；`requirements.txt` 是依賴版本宣告，不會在執行遊戲時自動安裝套件。

## 程式結構

- `bridge_game/cards/`：Card、Deck、Hand。
- `bridge_game/players/`：Player、Team。
- `bridge_game/game/`：Bidding、Trick、Round、GameState、Scoring 與 `GameEngine`。
- `bridge_game/game/actions.py`：`ActionRequest`、`ActionResult`、Action type 與錯誤碼。
- `bridge_game/game/player_view.py`：只輸出固定欄位的個人 View builder。
- `bridge_game/game/events.py`：公開／指定玩家私人事件。
- `bridge_game/game/serialization.py`：Card、Bid、事件、結果與 View 的 JSON-safe 轉換。
- `bridge_game/players/seat.py`：Seat enum 與固定順時鐘座位順序。
- `bridge_game/cli/`：Terminal 輸入、顯示與牌桌渲染。
- `tests/`：核心規則、計分、Terminal 與 Game Engine 測試。

`GameEngine` 不依賴 `input()`、`print()` 或 Terminal，可由程式直接提交 bid、Pass、play-card、座位交換與隊伍交換操作。外部玩家操作應使用 `handle_action(authenticated_player_id, ActionRequest)`；座位／隊伍交換仍是受信任的內部操作，不是 Client Action。`GameState` 是目前座位映射與隊伍成員的唯一真實來源；`Player.position` 是相容用的唯讀投影。`TerminalGame` 透過同一套 Action API 提交正常叫牌、Pass 與出牌。

本輪分數由 `GameState.round_score_preview` 暫存並可重新計算，只有 `complete_current_round()` 才會將 `RoundResult.player_round_scores` 加入玩家累積分數。隊伍分數永遠由目前 Team 成員的個人累積分數加總。

第四輪結算後會先進入 `GamePhase.POST_ROUND`；沒有技能卡時由 `complete_post_round()` 完成空的 post-round，再進入正式 `GAME_END`。`GameState.is_finished` 仍代表四輪已完成、不可開始第五輪；正式結束則由 `GameEngine.is_game_end` 表示。

## Phase 2 protocol 範例

```json
{"protocol_version":"1.0","request_id":"r1-bid","action_type":"BID","parameters":{"level":1,"strain":"clubs"},"expected_action_window":"bidding:r1:turn0"}
```

```json
{"protocol_version":"1.0","request_id":"r1-pass","action_type":"PASS","parameters":{},"expected_action_window":"bidding:r1:turn1"}
```

```json
{"protocol_version":"1.0","request_id":"r1-card","action_type":"PLAY_CARD","parameters":{"card":{"suit":"Clubs","rank":14}},"expected_action_window":"play_card:r1:trick1:playerN"}
```

`ActionResult` 只回傳 accepted、錯誤碼、state revision 及已授權事件，不回傳完整 GameState。`PlayerView` 只含自己的完整手牌；其他玩家只有 hand count。正常手牌使用 `suit`／`rank`，未來 Flash 應改用 Server 產生且不可由牌面推導的 selection ID，本階段不實作 Flash。

## 開發規範

請先閱讀 `AGENTS.md`。目前 Phase 2 已完成；後續應先實作不含技能卡的四人 localhost TCP prototype，再進入技能卡。不要在未完成多人同步基礎前實作技能卡、正式 LAN server 或 GUI。
