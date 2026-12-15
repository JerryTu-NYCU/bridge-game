# Phase 8G.1 網路可行性與安全邊界

本階段只整理既有 TCP prototype 在跨網路、Tailscale 與 WSL 環境的可行性
及限制，不選定最終部署方案，也不把 Server 暴露到公網。

## 已確認的架構邊界

- `GameServer` 是唯一建立 `GameEngine` 的權威端；Client 只能送既有
  `ActionRequest`。
- 遠端 `JOIN` 只接受玩家名稱。`scenario`、`seed`、初始手牌、功能牌候選、
  Bot policy 及其他練習初始化欄位會被拒絕。
- `scenario_setup`、`random_source`、custom assignments 與 scenario-aware
  Bot 只由同一個本機程序建立 `GameServer` 時注入，沒有 TCP Action 或 JOIN
  路徑可以設定它們。
- `PLAYER_VIEW` 仍是每位玩家各自授權的唯一牌桌資料來源；秘密手牌、技能卡、
  Flash token、私人事件不會因跨網路而改成完整 GameState。
- `GuiNetworkSession` 將 socket 接收放在背景 thread，主迴圈只輪詢 mailbox。
  延遲封包抵達時，較舊 `state_revision` 的 View 不會覆蓋較新的 View。
- Server 不因真人等待而套用整場 deadline；有限 timeout 只留給自動化 Bot。

## 建議的隔離測試方式

目前可在私人 LAN 或私人 Tailscale tailnet 內進行操作性測試，但這不是正式
部署建議，也尚未宣稱跨電腦可達：

```bash
# WSL／主機端：只在本機所有介面監聽，不會開啟防火牆或路由器設定
./.venv/bin/python -m bridge_game.network.server \
  --host 0.0.0.0 --port 8765 --debug

# 遠端 GUI Client：<TAILSCALE_IPV4> 必須由操作者自行確認
./.venv/bin/python -m bridge_game.gui \
  --connect --host <TAILSCALE_IPV4> --port 8765 --name Alice

# 遠端 Terminal Client
./.venv/bin/python -m bridge_game.network.client \
  --host <TAILSCALE_IPV4> --port 8765 --name Bob
```

`0.0.0.0` 是 Server bind address，不是 Client 目的地。Tailscale 若安裝在
Windows 主機而不是 WSL，WSL2 NAT、Windows port forwarding、Windows Firewall
及網路介面路由可能使 WSL 內的 listener 無法直接由 tailnet IP 抵達；若
Tailscale 安裝在 WSL，則仍須由操作者確認其介面與 ACL。這些情況尚未在本
工作環境完成兩台電腦的實測，本專案不會自動修改其中任何設定。

## 延遲與排序

測試涵蓋實際 TCP Client 加入固定接收延遲，以及 GUI mailbox 收到新 View 後
才收到舊 ActionResult／舊 View 的順序。GUI 不會以延遲 View 回退畫面，也不
會把正常等待變成中央等待面板。Action Window、State Revision 與 Server 的
合法性驗證仍然有效；重複 Action 仍由 Server 去重。

ROOM 秘密選擇、隱者之紫私人事件、Flash opaque token、收牌動畫與持續技能
狀態仍依原本 `PlayerView`／`EVENT` 權限傳送。這些測試驗證的是本機 TCP
延遲與訊息排序，不等同於已完成跨電腦 Tailscale 驗收。

本次驗收結果：完整 pytest 為 `464 passed、0 failed、0 skipped`；
`compileall` 與 `git diff --check` 通過。無技能 TCP stress 10/10 完成（40
輪、520 墩、0 timeout），技能 TCP stress 10/10 完成（40 輪、520 墩、所有
Client 最終結果一致、0 timeout）。新增的 40ms 實際 TCP Client 接收延遲完整
四人遊戲測試通過；這是受控 localhost 延遲驗證，不是跨機 Tailscale 測試。

## 尚未提供的能力

- 沒有身份驗證、加密層、Reconnect、觀戰或 AI 接管。
- 沒有 LAN/Tailscale discovery、公開房間或雲端 relay。
- 沒有自動 WSL port forwarding、Firewall 修改或公網部署腳本。
- 目前 GUI `host_room()` 的 LAN bind 仍是既有 prototype 行為；正式跨電腦
  部署方案留待後續階段與使用者確認。
