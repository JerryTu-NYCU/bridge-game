# Phase 8F.1 GUI artifacts

這些檔案只記錄本階段驗收畫面，沒有被遊戲程式讀取。

- `before/`：Phase 8E 實際既有截圖，作為修正前對照。
- `after/`：目前 renderer 的十種離線預覽，使用授權 `PlayerView` fixture。
- `after/tcp-player-view.png`：真正 localhost TCP Server、GUI `PLAYER_VIEW` 與三個 Bot 產生的畫面。
- `assets/`：由 `--asset-preview` 產生的普通牌、功能牌、牌背與 fallback 素材預覽。

`before/` 與 `after/` 的離線圖片標記為 static/headless；只有 `tcp-player-view.png` 標記為 TCP 驅動。這裡沒有宣稱完成跨電腦 LAN 或長時間真人桌面手動驗收。
