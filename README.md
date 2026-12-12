# Bridge Game

目前版本是四人、兩隊、四輪的 Terminal 遊戲，保留既有 Bidding、合約、跟牌、13 墩與自訂計分規則。技能卡、多人連線與 GUI 尚未實作。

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
- `bridge_game/cli/`：Terminal 輸入、顯示與牌桌渲染。
- `tests/`：核心規則、計分、Terminal 與 Game Engine 測試。

`GameEngine` 不依賴 `input()`、`print()` 或 Terminal，可由程式直接提交 bid、Pass 與 play-card 操作。`TerminalGame` 負責將 Terminal 操作轉換成 Engine 呼叫。

## 開發規範

請先閱讀 `AGENTS.md`。目前開發停留在 Phase 1B；不要在未完成後續架構與需求確認前實作技能卡、Socket multiplayer 或 GUI。
