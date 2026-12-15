# Bridge Game 私人網路操作指南

本指南描述目前 TCP prototype 的操作方式。它不提供公開房間、身份驗證、
Reconnect、NAT traversal 或 relay；只適合受信任朋友在可達的私人 LAN 或
私人 Tailscale tailnet 內嘗試。

## 目前支援邊界

- 房主執行一個 `GameServer`，房主自己的 GUI 也以 Client 加入。
- 其他玩家使用房主提供的 IPv4 或合法 hostname 與 Port 加入。
- TCP protocol、Server-authoritative `GameEngine`、PlayerView 資訊隔離及
  JOIN 安全驗證維持不變。
- Server 不接受遠端 JOIN 傳入 scenario、seed、手牌、功能牌、候選牌或 Bot
  policy。這些只能由同一個受信任的本機練習程序建立。
- 房主介面顯示的地址只是候選；顯示出來不代表該地址一定可達。

## 同一 Wi-Fi／有線 LAN

房主在自己的電腦啟動正式 GUI：

```bash
./.venv/bin/python -m bridge_game.gui
```

選「建立房間」，設定 Port（預設可使用 `8765`），選擇是否啟用功能牌。
Lobby 會顯示 Server 的 bind 狀態及分類後的候選地址。請分享實際的「區域網路
候選」地址與 Port，不要分享 `0.0.0.0`；`0.0.0.0` 只代表 Server 監聽所有
IPv4 介面。

其他玩家在自己的 GUI 選「加入房間」，輸入名稱、房主 IPv4 及 Port：

```bash
./.venv/bin/python -m bridge_game.gui \
  --connect --host <LAN_IPV4> --port 8765 --name Bob
```

也可以使用正式主選單的加入房間表單。`127.0.0.1` 只代表加入者自己的電腦，
不適合跨電腦加入。

## Tailscale 私人 tailnet

在每台參與遊戲的電腦上，操作者必須先自行完成 Tailscale 登入、裝置授權及
tailnet ACL 設定。遊戲不會安裝 Tailscale、修改 ACL、開啟防火牆或建立公開
轉發。

房主以 GUI 建立房間後，分享已由操作者確認的 Tailscale IPv4（通常在
`100.64.0.0/10` 範圍，但本程式不只靠位址範圍判斷 Tailscale），再由其他玩家
以該地址加入：

```bash
./.venv/bin/python -m bridge_game.gui \
  --connect --host <TAILSCALE_IPV4> --port 8765 --name Alice
```

若作業系統能可靠提供名為 `tailscale0` 的介面，Lobby 會將該地址標成
「Tailscale 候選」；否則只會顯示為需要操作者確認的系統候選。Tailscale 未安裝
不會影響 localhost、一般 LAN 或單人練習。

## Windows 與 WSL

目前沒有在本專案環境完成兩台 Windows/WSL 實體電腦的跨網路驗收，以下是部署
前的選項與限制，不是已成功保證的步驟。

### Windows 執行 Tailscale，WSL 執行 Server

這是應優先評估的配置：Windows Tailscale 提供 tailnet 連線，WSL 內的 Server
以 `0.0.0.0` 監聽。WSL2 預設 NAT 會產生獨立虛擬網路；Windows 的 Tailscale
介面不等於 WSL 內的可達介面，因此必須由操作者確認 Windows 到 WSL 的 Port
轉送、防火牆及路由。遊戲不會自動建立這些設定。

### WSL 內執行 Tailscale

Tailscale 官方將 WSL2 內執行列為進階配置。不要同時在 Windows 與同一個 WSL2
實例各執行一個 Tailscale 節點，除非操作者已理解其封包與節點限制。若採用
這個配置，請以 WSL 內實際顯示的 Tailscale 地址及 `tailscale0` 介面為準。

### Windows 原生 Server/GUI

未來 Windows 原生版本可沿用相同 TCP Client/Server：Server bind 使用
`0.0.0.0` 或操作者指定的本機介面，Client 使用房主實際 IPv4/hostname；不應
使用 `0.0.0.0` 作為目的地。Windows 原生打包尚未在本階段實作。

### NAT 與 mirrored networking

WSL2 NAT 與 Windows 11 22H2 以上的 mirrored networking 是不同路徑。mirrored
模式可改善 WSL 與 Windows 網路介面及 VPN 的相容性，但仍會受到 Windows
Firewall 與 Hyper-V 網路政策影響；是否採用、如何設定及重啟 WSL 必須由使用者
自行決定。不要未經確認修改 `%USERPROFILE%\\.wslconfig`。

## 連線診斷

GUI 會在加入連線的背景執行緒顯示以下分類，不阻塞 Pygame 主迴圈：

- 地址格式錯誤或目前不支援 IPv6。
- hostname/DNS 解析失敗。
- TCP 連線逾時。
- Server 拒絕連線或 Port 未監聽。
- 網路不可達。
- 房間已額滿。
- 房主關閉連線或遊戲途中玩家斷線。

可由操作者先做最小 TCP 檢查，不需要把 Server 暴露到公網：

```bash
# Linux/macOS：只檢查受信任房主地址
nc -vz <HOST_IPV4_OR_HOSTNAME> 8765

# Windows PowerShell
Test-NetConnection <HOST_IPV4_OR_HOSTNAME> -Port 8765
```

若 Port 檢查失敗，先確認房主 Server 仍在 Lobby、分享的是候選地址而不是
`0.0.0.0`，再檢查私人網路與防火牆政策。結束遊戲後房主應在 Lobby 選離開或
關閉視窗，並停止分享該地址；本版本不提供房間憑證或撤銷清單。

## 後續真人驗收清單

目前只有一台開發電腦時，不宣稱跨電腦測試已通過。後續 Phase 9B 可依序驗收：

1. 兩台實體電腦、同一 LAN：確認 TCP 可達及兩人加入 Lobby。
2. 兩台實體電腦、不同網路及私人 Tailscale：確認 TCP 可達及加入 Lobby。
3. 四台實體電腦或等效四個 GUI Client：確認四人開局。
4. 完成一場四輪無技能與功能牌遊戲。
5. 在代表性延遲、關閉房主、Lobby 離開及遊戲中斷線時確認回主選單。

## 已完成與尚未完成

本階段已以 localhost 真實 TCP、受控訊息延遲、非法遠端初始化及 GUI 房間
生命週期測試驗證。這些不是跨電腦 LAN/Tailscale 實測的替代品。尚未完成的
項目包括跨電腦可達性、身份驗證、Reconnect、房主轉移、公開部署及 Windows
打包。

參考官方網路說明：

- [Tailscale：Windows 與 WSL2 安裝及限制](https://tailscale.com/docs/install/windows/wsl2)
- [Tailscale：Tailscale IP 地址](https://tailscale.com/docs/concepts/tailscale-ip-addresses)
- [Microsoft：WSL networking](https://learn.microsoft.com/windows/wsl/networking)
- [Microsoft：WSL advanced configuration](https://learn.microsoft.com/en-us/windows/wsl/wsl-config)
