# Phase 8F.4 驗收素材

本目錄的 `fixture_*.png` 是以授權 `PlayerView` 形狀資料建立的離線 Pygame
Renderer 預覽，用來檢查文字、提示、牌面比例與操作區域；它們不是 TCP 遊戲
截圖。若產生 `tcp_*.png`，才代表由真正 localhost TCP `PLAYER_VIEW` 驅動的
畫面；本次受執行環境 socket sandbox 限制，未宣稱有 TCP 截圖。

涵蓋項目：

- 技能發動卡面與事件通知
- ROOM 開始、選牌中、完成選擇、等待其他玩家
- 強制出牌／重新出牌、Flash opaque token、六眼授權公開牌
- 隱者之紫私人查詢結果、DISC 抵銷、16／25 換位
- 持續效果 badge、技能紀錄、多技能同時存在、Off 模式操作畫面

產生與驗證：

```bash
SDL_VIDEODRIVER=dummy ./.venv/bin/python -m pytest -q tests/test_phase8f4_feedback.py
SDL_VIDEODRIVER=dummy ./.venv/bin/python -m compileall -q bridge_game tests
```
