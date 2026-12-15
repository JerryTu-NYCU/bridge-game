# Phase 8F.1.10 GUI 驗收素材

本資料夾的 PNG 由目前 `TableScene`／`PlayerView` renderer 產生。沒有把靜態預覽宣稱成真人桌面驗證：

- `normal.png`、`bidding.png`、`skill_selection.png`、`flash.png`、`replay.png`、`round_result.png`：正式 renderer 的 headless static preview。
- `beforeplay-no-panel.png`：`BEFORE_PLAY` 授權 View，中央沒有永久跳過技能操作方塊。
- `ordinary-card-selected.png`：普通手牌第一次點擊後的抬升／選取狀態。
- `auto-skip-pending.png`：第二次確認後，等待 `SKIP_SKILL` 與下一個權威 View 的非阻塞狀態。
- `hermit-parameters.png`：第 11 號「隱者之紫」的實際參數浮動介面，支援四花色及 A–K。
- `hermit-query-result.png`：已授權的私人查詢事件進入 renderer 後的紫色結果列。
- `hermit-query-after-bot-view.png`：無關的下一個 PlayerView 後，私人結果仍保留。
- `hermit-query-failed.png`：查詢目前墩桌面牌而自然失效的私人提示。

上一階段移除前的中央／舊版畫面保留於 `../phase8f19/before-panels.png`，作為修改前對照；該檔案是前一階段產生的 headless renderer 素材。

真正 TCP GUI 驗證使用 `tests/test_gui_phase8c1.py` 的 25 技能滑鼠矩陣，其中第 11 號現在額外確認收到正確 Client 的 `SKILL_CARD_LOCATION_RESULT` 並由 `TableScene` 保存。正式啟動指令：

```bash
./.venv/bin/python -m bridge_game.gui
./.venv/bin/python -m bridge_game.gui --demo --skills --name Human --animation-speed normal
./.venv/bin/python -m bridge_game.gui --demo --skills --scenario scenario_11 --name Human --animation-speed off
```
