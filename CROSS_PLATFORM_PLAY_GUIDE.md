# Windows／macOS 跨平台遊玩指南

朋友不需要安裝 Python、Git、WSL 或 Codex。下載對應平台 ZIP，完整解壓縮後
直接啟動遊戲；不要只把 EXE 或 APP 單獨搬出資料夾。

## Windows

1. 下載 `BridgeGame-v0.1.0-beta.1-windows-x64.zip`。
2. 解壓縮整個資料夾。
3. 雙擊 `BridgeGame.exe`。
4. 主選單可選單人練習、建立房間或加入房間。

## macOS

1. Apple Silicon（M1/M2/M3/M4）下載 `macos-arm64`；Intel Mac 下載
   `macos-x86_64`。
2. 解壓縮整個 ZIP。
3. 開啟 `BridgeGame.app`。
4. 若首次開啟出現安全性提示，先確認來源與 SHA-256，再用 Finder 右鍵／
   Control-click 選「開啟」。不要關閉整個 Gatekeeper。

目前 macOS 測試包未完成 Developer ID signing 與 notarization，不能視為正式
公證版本。若系統政策仍阻止啟動，請向發布者索取已簽章/公證的正式包，不要
自行降低系統安全性。

## 私人 LAN／Tailscale

1. 房主與其他玩家在各自電腦獨立安裝、登入並授權 Tailscale；遊戲不會安裝或
   設定 Tailscale。
2. 房主啟動遊戲並選「建立房間」，確認 bind address 與 Port。
3. 其他玩家選「加入房間」，輸入房主實際的 LAN IPv4、Tailscale IPv4 或
   合法 hostname 與 Port；不要輸入 `0.0.0.0`。
4. 各作業系統的 firewall 只允許受信任私人網路；遊戲不會自動關閉 firewall、
   修改 router、開放 Internet 或提供 relay。

同一版本的 Windows/macOS/Linux 共用 GameEngine、PlayerView、Action API、TCP
protocol、Bot 與 25 種功能牌效果。此版本沒有 reconnect；遊戲中途斷線請重新
建立 Session。完整診斷與 Tailscale/WSL 限制見 [`NETWORK_GUIDE.md`](NETWORK_GUIDE.md)。

## 發布包／測試 Artifact 的差別

GitHub Actions Artifact 是有保存期限的測試輸出，Private repository 的 Artifact
不一定能讓未登入或沒有 repository 權限的朋友下載。正式對外分享應使用經發布者
確認的 GitHub Release 或其他受控下載位置；本階段不會自動建立正式 Release。
