# Phase 8F.1.9 驗收素材

本目錄的圖片由目前 repository 的 `TableScene`、`TableLayout`、`GuiViewModel`
及現有 Pygame fallback 實際產生；沒有手工重畫遊戲狀態。

## 類型

- `before-panels.png`：Phase 8F.1.5–8F.1.8 已保存的修改前牌桌，用於對照。
- `after-table.png`：目前無固定面板牌桌的 static preview。
- `previews/`：目前十種既有 preview 場景的 renderer 輸出。
- `hand-13.png`、`skills-many.png`、`central-trick.png`、`piles.png`：牌桌元件。
- `public-events.png`、`floating-bidding.png`、`skill-parameters.png`：公開通知與情境式操作。
- `skill-announcement.png`、`disc-cancelled.png`、`history-flipped.png`、`flash.png`、`swapped-seats.png`：技能回饋／持續狀態。
- `layout-marked.png`：在實際 renderer 畫面上標註共享幾何的 Layout 標記圖。
- `animations/skill_notification_start.png`、`middle.png`、`end.png`：同一授權技能事件的通知動畫影格。

## 驗證分類

上述圖片是 static/headless renderer 素材，不代表完整動畫流暢度或跨電腦 LAN
驗證。正式 TCP 與 Pygame Event Queue 驗收結果應以開發報告和測試輸出為準。
