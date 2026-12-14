# Phase 8F.1.1 GUI integration artifacts

- `static/main-menu.png`、`static/practice-setup.png`、`static/skill-gallery.png`：正式 Scene 的 headless Pygame 畫面。
- `static/skill-gallery-detail.png`：點擊候選功能牌後的完整詳細資訊面板。
- `static/skill-selection-fixture.png`：授權 PlayerView fixture 預覽，僅作版面對照。
- `tcp/skill-selection-player-view.png`：真正 localhost TCP Server、三個 Bot 與 GUI `PLAYER_VIEW` 驅動的功能牌三選一畫面。

本階段的端到端測試另以真正 `run_application()`、正式 Pygame Event Queue、滑鼠移動／點擊事件及 TCP Session 驗證選牌流程；圖片與測試類型分開標示，不將 headless fixture 宣稱為真人桌面實測。
