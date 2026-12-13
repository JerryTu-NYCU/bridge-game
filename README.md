# Bridge Game

目前版本是四人、兩隊、四輪的 Bridge-inspired 遊戲，保留既有 Bidding、合約、跟牌、13 墩與自訂計分規則。Phase 0–5.3、6A、6B、7A-1、7A-2、7B-1、7B-2、7C 與 7D 核心稽核已完成；目前 25/25 種正式功能牌皆有 Server handler：01–25（第 13 號有三張實體卡，共 27 張）。Phase 8 正式 GUI 與真正跨電腦 LAN 實測尚未完成。

## 環境與安裝

- Python 3.10 或以上（程式使用現代型別註記；以目前執行環境測試）。
- 執行測試需要 `pytest`；版本宣告位於 `requirements.txt`。

建議使用虛擬環境：

```bash
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
```

本專案遊戲與 TCP prototype 只使用 Python standard-library；`pytest` 主要供測試使用。

## 啟動遊戲

```bash
python3 main.py
```

Terminal 版本會以 North、East、South、West 建立四位玩家，依序進行四輪遊戲。玩家透過 Terminal 輸入叫牌、Pass 與出牌。

## Phase 3 localhost TCP prototype

開啟 server：

```bash
python3 -m bridge_game.network.server --host 127.0.0.1 --port 8765
```

再開啟四個 Terminal client（每個使用不同名稱）：

```bash
python3 -m bridge_game.network.client --host 127.0.0.1 --port 8765 --name Alice
python3 -m bridge_game.network.client --host 127.0.0.1 --port 8765 --name Bob
python3 -m bridge_game.network.client --host 127.0.0.1 --port 8765 --name Carol
python3 -m bridge_game.network.client --host 127.0.0.1 --port 8765 --name Dave
```

這個 prototype 使用 Python standard-library TCP socket、每行一個 UTF-8 JSON message，預設 port 為 8765。Server 維護唯一的 `GameEngine`，以固定 `P1`–`P4` session 綁定身份，並自動推進四輪；client 只提交 `ActionRequest`、接收自己的 `PLAYER_VIEW` 與授權事件。第五個連線會收到 `ROOM_FULL`。Lobby 階段斷線會釋放名額；遊戲開始後斷線會廣播 `GAME_ABORTED`，目前沒有 reconnect 或 AI 接管。

Phase 3 僅驗證同一台機器上的 `127.0.0.1` 連線。尚未提供 LAN discovery、身份驗證、重連、觀戰、持久化或 GUI；要給其他電腦連線仍需後續 Phase 4 的安全與部署工作。

## Phase 4A LAN bind 準備

預設仍只開放 localhost：

```bash
python3 -m bridge_game.network.server --host 127.0.0.1 --port 8765
```

若明確要讓同一區域網路的其他電腦嘗試連線，可使用：

```bash
python3 -m bridge_game.network.server --host 0.0.0.0 --port 8765
```

`0.0.0.0` 只代表 Server 的 bind address，Client 不應輸入它；Client 應輸入 Host 電腦的實際 LAN IP，例如：

```bash
python3 -m bridge_game.network.client --host 192.168.1.20 --port 8765 --name Alice
```

Server 啟動時會顯示 bind address、port、模式、目前玩家數量及可能的 LAN 連線指令。自動顯示的 IP 僅供參考，多網卡、公共 Wi-Fi 裝置隔離、Windows Firewall 及 WSL 網路模式都可能影響可達性；本專案不會修改 Firewall、WSL 或路由器設定。真正四台不同電腦的 LAN 測試目前尚未驗證。

## Phase 4B 開發用 Bot 與自動試玩

Bot 只透過真正 TCP 連線及自己的 `PlayerView` 操作，不會存取 Server 的完整 `GameState`，也不是正式 AI 或斷線接管功能。

### 一位真人＋三位 Bot

Terminal 1 啟動 Server：

```bash
python3 -m bridge_game.network.server --host 127.0.0.1 --port 8765
```

Terminal 2 啟動三個 Bot：

```bash
python3 -m bridge_game.testing.simulation --host 127.0.0.1 --port 8765 --bots 3 --seed 42
```

Terminal 3 啟動真人 Client：

```bash
python3 -m bridge_game.network.client --host 127.0.0.1 --port 8765 --name Human
```

Bot 會自動叫牌及出合法牌；真人仍只在自己的回合輸入操作。`--delay 0.5` 可讓 Bot 每次操作延遲約 0.5 秒，方便觀察。外接模式預設不設整場遊戲 deadline，真人可以在合法操作窗口長時間閱讀或思考；若要做自動化受控測試，可明確加上例如 `--timeout 60`。`--bots 3` 的 `--skills` 設定必須由 Server 指令提供，不會由 Bot 指令覆蓋。

若要保留連線診斷，可在 Server 及真人 Client 加上 `--debug`。正常畫面不顯示技術 log；發生斷線時 log 會記錄玩家、首先觀察到關閉的一端、原因，以及輪數、墩數、phase、Action Window 和 State Revision，不會記錄秘密手牌或技能卡。

### 四位 Bot

四 Bot 模式會自行建立一個使用系統可用 Port 的 Server：

```bash
python3 -m bridge_game.testing.simulation --bots 4 --games 1 --seed 42
```

### Stress Test

每場建立新的 Server 與四個真正 TCP Bot Client：

```bash
python3 -m bridge_game.testing.simulation --games 10 --seed 42
```

工具會回報每場 seed、完成輪數、完成墩數、最終結果一致性、失敗、timeout 及總時間。可用 `--timeout` 設定自動化單場上限；`--port 0`（預設）避免固定 Port 衝突。這個 timeout 只適用於四 Bot 自動測試；不要把它當成真人遊戲的 idle timeout。

## Phase 4C Network Terminal 四方形牌桌

Network Client 收到 `PLAYER_VIEW` 後，會使用 `bridge_game/cli/network_renderer.py` 顯示 North、East、South、West 四方牌桌。位置取自 View 內的 `seat_id`，不由固定 Player ID 推導；畫面包含玩家名稱、隊伍、剩餘手牌數、目前墩牌、目前操作玩家、輪數／墩數、合約／王牌、個人／隊伍分數，以及自己可見的編號手牌。合法牌以 `*` 標記，其他玩家只顯示手牌數，不顯示秘密手牌。

Renderer 只格式化序列化 `PlayerView`，不接觸完整 `GameState`、domain `Player`、`Round` 或 `Trick`，也不執行規則判定或修改狀態。技能手牌、公開效果及私人資訊依授權顯示；技能規則由 Server／SkillEngine 處理。叫牌／出牌輸入仍由 `NetworkClient` 送出 `ActionRequest`；格式錯誤、索引錯誤或 Server 拒絕後會回到同一操作視窗重新輸入。

## Phase 5.2 Network Terminal 牌桌 UI

Network Terminal 已恢復原始單機版的俯瞰式四方牌桌風格，但資料來源仍是伺服器授權的 `PlayerView`。畫面以目前 Client 為 SOUTH，依真實 `seat_id` 旋轉 NORTH／WEST／EAST；隊伍與座位分開顯示，不以固定 Player ID 推導位置。中央牌桌顯示四個相對位置的出牌，完成第四張後會保留上一墩及勝者，直到下一墩開始。

畫面固定由上而下包含遊戲資訊、叫牌紀錄、隊伍分數／墩數、中央俯瞰式牌桌、自己的普通手牌、自己的功能牌、公開獎勵／效果、最近事件及操作提示。牌桌沿用原始單機 `TerminalTableRenderer` 的上／左／右／下配置與中央牌區；左右玩家以窄欄位顯示座位、隊伍、手牌數及分數，避免推歪中央牌桌。自己的手牌依花色分組，牌面上方顯示操作編號，下方顯示 `*` 合法標記。

TTY 會使用標準 ANSI 清屏回到畫面頂端；輸入進行中暫緩刷新，避免 Bot 行動覆蓋玩家正在輸入的內容；非互動輸出則使用純文字 fallback。Renderer 不接觸完整 `GameState`、`Round`、`Trick`、`Player` 或 `SkillPool`，也不實作任何技能效果。

## Phase 5 功能牌共用架構

預設仍是無技能模式，原本啟動方式及四人 Bot Stress Test 不變。若要驗證 Phase 5 的技能牌基礎流程，可啟用 `--skills`：

```bash
python3 -m bridge_game.network.server --host 127.0.0.1 --port 8765 --skills
python3 -m bridge_game.testing.simulation --games 10 --seed 42 --skills
```

一真人加三 Bot 的技能框架試玩需要三個 Terminal：

```bash
# Terminal 1: 啟用技能框架的伺服器
python3 -m bridge_game.network.server --host 127.0.0.1 --port 8765 --skills

# Terminal 2: 真人 Network Terminal
python3 -m bridge_game.network.client --name Alice --host 127.0.0.1 --port 8765 --debug

# Terminal 3: 連入同一伺服器的三個 Bot
python3 -m bridge_game.testing.simulation --bots 3 --host 127.0.0.1 --port 8765 --seed 42
```

無技能模式則移除 Server 指令的 `--skills`。`--skills` 必須加在 Server；`--bots 3` 只是連入既有 Server，不會自行改變 Server 的技能設定。

Phase 5 已建立 25 種 `SkillDefinition`、27 張唯一 `SkillInstance`、中央 `SkillPool` 守恆帳本、四人秘密三選一、前三輪公開合約獎勵、跨輪 HELD 持有、技能 Action API、ActiveEffect／EffectResolver、DISC 抵銷介面及 ScoreModifier 邊界。`PlayerView` 只提供本人技能手牌／候選牌／私人事件，公開獎勵及允許公開的效果則提供給全體；完整牌庫、其他玩家候選及秘密部署不會傳給 Client。

Phase 6A/6B/7A-1/7A-2/7B-1/7B-2/7C 已在共用架構上正式註冊全部 25 張技能；12、22、25 也已通過合法 Action API、DISC、PlayerView、Bot 與 TCP 情境驗證。受信任情境工具可固定手牌及持有人，但普通遠端 Client 不能注入狀態。

## Terminal 操作

單機與 Network Terminal 都使用編號輸入：

- 叫牌：輸入 `Pass`，或輸入例如 `1 clubs`、`3 hearts` 的「階級 花色」。
- 出牌：輸入目前自己手牌旁的牌號。
- 技能模式：Server 必須以 `--skills` 啟動；三選一輸入候選編號。全部 25 張已實作卡會在其合法窗口顯示為可使用。12 可輸入 `12 P3` 建立本墩決鬥；22 可輸入 `22 P2 AS` 秘密預測下一墩目標的普通牌；25 可輸入 `25 P2` 只交換雙方座位、不交換隊伍。04 只重洗尚未出手的普通牌；06 公開目標最多三張手牌直到本墩結束；09 由 Server 控制目標本輪剩餘手牌的亂序顯示。07／08 可依 Server 授權查看本輪牌海；10 的偷牌卡名只通知偷取雙方；11 可輸入 `11 AS` 或 `11 10H` 查詢單張普通牌位置；14 可輸入 `14 hearts` 或 `14 nt` 指定下一墩臨時王牌；18 可輸入 `18 3 nt` 進行 PRE_BIDDING 預測；15、23、24 不需額外參數；19 不需參數，其他玩家連勝兩墩後由持有人取得下一墩首引；20 觸發後使用 `REPLAY_CARD` 輸入另一張合法牌；21 可輸入 `21 hearts` 限制下一墩最終首引者只能出紅心。Flash 生效時普通手牌顯示白牌位置及合法標記，輸入仍使用畫面編號，Server 以不透明 token 驗證。
- 輸入 `0`、負數、非數字或超出範圍的牌號會要求重新輸入，不會選到最後一張牌。
- Server 拒絕的叫牌、出牌或技能選擇會回到相同操作窗口；斷線或遊戲結束後 Client 會停止。

收到過期或被拒絕的 Action 時，Server 會只向提交者補送最新授權 `PlayerView`；Client／Bot 會等待這個 View 再重新判斷，不會移除 Server 的操作驗證，也不會因重複 View 或正常等待而自行斷線。這仍不是 reconnect system：真正的 TCP 斷線會中止進行中的遊戲。

## Phase 6A–7C 二十五張正式功能牌

只有使用 `--skills` 的 Server 才會啟用技能流程；無技能模式完全保留原本玩法。

- `13 我想不到其他功能牌了`：POST_BIDDING 使用，本輪個人分數乘以 1.25，使用者的倍率跟著 Player ID 並在輪末結算。
- `14 我說的蒜`：BEFORE_PLAY 秘密指定下一墩實際王牌，可指定四種花色或 NT；不改變原合約，下一墩結束後恢復。
- `07 脫椅子`：BEFORE_PLAY 使用，授予本人本輪完整已完成牌海的私人查看權；輸入 `history`／`h` 不會消耗行動。
- `05 窩咬歡牌`：BEFORE_PLAY 使用，輸入交換張數 1、2 或 3；四人秘密提交完成後依真實座位順時鐘原子交換。
- `02 讓我看看你多大`：BEFORE_PLAY 使用，指定尚未出牌且不是首引者的其他玩家；目標回合依最新手牌強制最大首引花色牌，沒有首引花色時嘗試最大王牌。
- `17 光碟 DISC`：BEFORE_PLAY 秘密部署，透過共用 `EffectResolver` 抵銷下一個符合條件的其他技能首次生效；未觸發前只本人知道。
- `20 敗者食塵`：BEFORE_PLAY 指定本墩尚未出牌的玩家。目標第一次合法出牌會公開撤回，原牌留回手牌，必須以 `REPLAY_CARD` 打出另一張合法牌；若沒有替代牌或已成功強制出牌則自然失效。
- `16 上書大人可真機靈`：BEFORE_PLAY 秘密指定敵人；下一墩開始或第 13 墩輪末結算後，依共同取消判定原子交換雙方 Seat ID 與 Team ID，Player ID、手牌、技能及個人分數不變。
- `19 換我了啦`：BEFORE_PLAY 秘密部署；從部署當墩起追蹤其他固定 Player ID 的連續兩墩，成功後由持有人取得下一墩首引權。
- `01 你休息一下`：BEFORE_BID 使用；使用者完成自己的叫牌後，下一位正常叫牌玩家直接 Pass，不開啟該玩家的技能窗口。
- `03 讓我看看你多小`：BEFORE_PLAY 指定其他尚未出牌玩家；依最新手牌強制最小首引花色牌，否則嘗試最小王牌，與 02 共用強制牌及 DISC 機制。
- `08 斤眩封`：BEFORE_PLAY 使用；使用者本輪增加 20 分，並把使用當下兩名敵人的固定 Player ID 加入私人牌海查看權；計分先加後乘。
- `10 怪到積德`：BEFORE_PLAY 指定其他玩家；從對方 HELD 實體功能牌隨機轉移一張，使用者與原持有人私下得知卡名，不能立即再次使用。
- `11 隱者之紫`：BEFORE_PLAY 私下指定一張普通牌；只向使用者回報該牌在某玩家手中或本輪牌海，查詢目前墩桌面上的牌則自然失效。
- `04 聽說你牌很好`：BEFORE_PLAY 公開使用；只重洗所有玩家尚未出手的普通牌，保留各自張數並清除 06 公開狀態。
- `06 嘿嘿嘿`：BEFORE_PLAY 指定其他玩家；Server 隨機公開目標最多三張未出手普通牌，直到目前墩結束。
- `09 眼花撩亂`：BEFORE_PLAY 指定其他玩家；Server 保存目標本輪剩餘手牌的亂序顯示，Renderer 不自行排序。
- `21 別天神`：BEFORE_PLAY 秘密指定四種花色之一；下一墩完成 19／16 等首引解析及首引者自己的立即技能後，由 Server 依最新手牌建立首引花色限制，正式首引牌仍決定實際 lead suit。
- `18 預言家`：PRE_BIDDING 秘密預測 1–7 級正式合約；最終合約階級與花色／NT 完全相同時，本輪個人分數建立 1.25 倍率。全員 Pass 時本次預測失效，重新發牌但不重新抽候選牌。
- `23 偶偶偶`／`24 奇奇奇`：BEFORE_PLAY 部署，僅檢查下一墩四張最終確認牌；全偶數（Q=12）或全奇數（A=1、J=11、K=13）時建立 1.5 倍率。撤回牌不列入判定。
- `15 Flash`：BEFORE_PLAY 部署，下一墩所有普通手牌在 Server 端以每位玩家獨立的不透明 token 顯示為白牌；Client 只知道合法位置，出牌後才公開真實牌面。token 會在 04／05／重出牌等手牌變更後失效並重建，不能以牌名繞過 Server 驗證。
- `12 誅伏賜死`：BEFORE_PLAY 指定本墩尚未出牌的其他玩家；Server 建立固定 Player ID 的贏墩資格集合，只比較使用者與目標。兩者都沒有本墩實際王牌或首引花色時，依點數再依黑桃、紅心、方塊、梅花比較。
- `22 傑傑傑`：BEFORE_PLAY 秘密指定其他玩家及預測牌；只在目標完成 20 重出後的 `CARD_COMMITTED` 階段比對最終實體牌，命中才排除其本墩贏墩資格。
- `25 乾坤大挪移`：BEFORE_PLAY 秘密指定其他玩家；下一個墩界或輪末以 `activation_sequence` 原子交換 Seat ID，不交換 Team ID、Player ID、手牌、技能或分數。

12、22、25 的部署及未命中結果維持私人；12 的決鬥成立、22 命中及 25 實際座位交換才公開必要事件。三者都經過共用 DISC 入口；自然失效不消耗 DISC。

Flash 不只是 Renderer 遮蔽：`PlayerView`、`ACTION_RESULT` 與 TCP JSON 都不傳送未出手牌的花色、點數或可逆的 card ID。公開 06 資訊、已完成墩、合約及技能牌仍依原授權規則提供；Flash 下 05 的私人結果暫時只提供送出／收到張數。

13、18、23、24 共用 `ScoreModifier`，以 Decimal 將 `(基本分數 + 08 加分)` 乘上所有獨立倍率，最後只四捨五入一次。完整範例為 `(100 + 20) × 1.25 × 1.25 × 1.5 × 1.5 = 421.875 → 422`。

技能牌仍由 Server 的 SkillPool 唯一管理。其他玩家的技能手牌、秘密交換選擇及未授權牌海不會出現在 PlayerView、EVENT 或 ACTION_RESULT。

### 一真人＋三 Bot 的技能試玩

一般技能模式：

```bash
# Terminal 1
python3 -m bridge_game.network.server --host 127.0.0.1 --port 8765 --skills

# Terminal 2：先連線，取得 P1
python3 -m bridge_game.network.client --host 127.0.0.1 --port 8765 --name Human --debug

# Terminal 3
python3 -m bridge_game.testing.simulation --bots 3 --host 127.0.0.1 --port 8765 --seed 42
```

指定技能情境由受信任的本機 Server 配置候選牌，普通遠端 Client 不能改手牌或牌庫。Phase 7C 情境包括 `scenario_12`、`scenario_12_fallback`、`scenario_12_14`、`scenario_12_17`、`scenario_22`、`scenario_22_20`、`scenario_22_17`、`scenario_12_22`、`scenario_12_23`、`scenario_22_24`、`scenario_25`、`scenario_25_05`、`scenario_25_16`、`scenario_16_25`、`scenario_25_19`、`scenario_25_final`：

```bash
# Terminal 1：啟動情境 Server（以下名稱可替換為 scenario_14、scenario_19、scenario_21 等）
python3 -m bridge_game.testing.scenarios --scenario scenario_12 --server --host 127.0.0.1 --port 8765

# Terminal 2：先連入真人；依畫面三選一選取指定功能牌
python3 -m bridge_game.network.client --host 127.0.0.1 --port 8765 --name Human

# Terminal 3：連入三個情境 Bot
python3 -m bridge_game.testing.scenarios --scenario scenario_12 --bots --host 127.0.0.1 --port 8765 --timeout 60
```

指定情境工具提供 `scenario_15`、`scenario_15_02`、`scenario_15_21`、`scenario_15_04`、`scenario_15_05`、`scenario_15_06`、`scenario_15_09`、`scenario_15_20`、`scenario_17_15`、`scenario_18`、`scenario_18_pass`、`scenario_18_13`、`scenario_23`、`scenario_24`、`scenario_23_20`、`scenario_23_24`、`scenario_all_multipliers`，以及既有 Phase 6A/6B/7A-1/7A-2/7B-1 情境。情境配置只由本機受信任 Server 使用，遠端 Client 不能改手牌或牌庫；23、24 的成功 TCP 情境會在發牌後配置完整合法 52 張牌，正式模式不會縮減或改寫牌庫。

例如：

```bash
python3 -m bridge_game.testing.scenarios --scenario scenario_17_05 --all-bots --seed 42
python3 -m bridge_game.testing.scenarios --scenario scenario_20 --all-bots --seed 42
python3 -m bridge_game.testing.scenarios --scenario scenario_16 --all-bots --seed 42
python3 -m bridge_game.testing.scenarios --scenario scenario_16_final --all-bots --seed 42
python3 -m bridge_game.testing.scenarios --scenario scenario_01 --all-bots --port 0 --seed 9101
python3 -m bridge_game.testing.scenarios --scenario scenario_03 --all-bots --port 0 --seed 9300
python3 -m bridge_game.testing.scenarios --scenario scenario_08 --all-bots --port 0 --seed 9401
python3 -m bridge_game.testing.scenarios --scenario scenario_10 --all-bots --port 0 --seed 9301
python3 -m bridge_game.testing.scenarios --scenario scenario_11 --all-bots --port 0 --seed 9403
python3 -m bridge_game.testing.scenarios --scenario scenario_17_20 --all-bots --port 0 --seed 42
python3 -m bridge_game.testing.scenarios --scenario scenario_04 --all-bots --port 0 --seed 704
python3 -m bridge_game.testing.scenarios --scenario scenario_06 --all-bots --port 0 --seed 706
python3 -m bridge_game.testing.scenarios --scenario scenario_09 --all-bots --port 0 --seed 709
python3 -m bridge_game.testing.scenarios --scenario scenario_15 --all-bots --port 0 --seed 915
python3 -m bridge_game.testing.scenarios --scenario scenario_18 --all-bots --port 0 --seed 918
python3 -m bridge_game.testing.scenarios --scenario scenario_23 --all-bots --port 0 --seed 923
python3 -m bridge_game.testing.scenarios --scenario scenario_24 --all-bots --port 0 --seed 924
python3 -m bridge_game.testing.scenarios --scenario scenario_12 --all-bots --port 0 --seed 912
python3 -m bridge_game.testing.scenarios --scenario scenario_22 --all-bots --port 0 --seed 922
python3 -m bridge_game.testing.scenarios --scenario scenario_22_20 --all-bots --port 0 --seed 92220
python3 -m bridge_game.testing.scenarios --scenario scenario_25 --all-bots --port 0 --seed 925
```

真人情境模式仍是三個 Terminal：先啟動情境 Server，再以普通 Network Client 取得 P1，最後執行相同情境的 `--bots`。真人模式不設整場 deadline；Bot 自動測試才可使用有限 timeout。

若只需自動驗證，可使用：

```bash
python3 -m bridge_game.testing.scenarios --scenario scenario_13 --all-bots --seed 42
```

普通技能模式的四 Bot 與壓力測試：

```bash
python3 -m bridge_game.testing.simulation --bots 4 --games 10 --seed 42
python3 -m bridge_game.testing.simulation --bots 4 --games 10 --seed 42 --skills
```

以上 `simulation` 的 `--skills` 仍須放在 Server 建立模式或 Server 啟動指令；外接三 Bot 不會自行改變已存在 Server 的技能設定。真人模式不設整場 deadline；四 Bot 自動測試才使用有限 timeout。

## 測試與目前進度

```bash
python3 -m pytest -q
python3 -m compileall -q bridge_game tests
git diff --check
```

目前進度：

- Phase 0–5.1：已完成。
- Phase 5.2：Network Terminal 俯瞰式牌桌、相對玩家視角、固定畫面刷新及技能三選一顯示，已完成。
- Phase 5.2 連線穩定性修正：外接真人模式不再套用自動化整場 timeout；拒絕 Action 後補送 PlayerView，並加入可選 TCP 斷線診斷與慢速真人替代 Client 測試。
- Phase 6A/6B/7A-1/7A-2/7B-1/7B-2/7C：25/25 種技能皆已完成 Server handler、Action API、PlayerView 與必要 Bot/情境測試；技能池仍為 27 張實體卡。
- 跨電腦 LAN：尚未實測；目前只驗證 localhost TCP 與可用的 LAN bind 設定。
- GUI：尚未實作。
- Phase 7A-1：已完成五張代表卡及其共用窗口、資訊隔離、Bot、指定情境與 TCP Integration Test。
- Phase 7A-2：已完成 04、06、09；包含普通牌原子重洗、限時公開手牌、Server 管理的亂序顯示、Bot、指定情境與回歸測試。
- Phase 7B-1：已完成 14、19、21；包含合約王牌與本墩實際王牌分離、固定 Player ID 連勝追蹤、延遲首引權轉移、首引花色的 Server 強制驗證、DISC 組合、Bot、指定情境與 TCP Integration Test。
- Phase 7B-2：已完成 15 Flash、18 預言家、23 偶偶偶、24 奇奇奇；包含 PRE_BIDDING、最終牌奇偶判定、四倍率 Decimal 結算、Flash Server opaque token、TCP PlayerView 資訊隔離、Bot 與指定情境 TCP Integration Test。
- Phase 7C：已完成 12 誅伏賜死、22 傑傑傑、25 乾坤大挪移；包含共用贏墩資格集合、特殊決鬥比較、20 重出後最終牌預測、16/25 activation sequence、輪末座位交換、PlayerView 與 TCP 情境測試。正式 GUI 尚未開始。
- Phase 7D：完成 25 張技能的規則、生命周期、資訊隔離、TCP 與守恆稽核。修正 12 在墩結束前過早回收、受信任情境的 REWARD 所有權，以及私人事件環形緩衝區在輪末漏送事件的問題；補充 82 個指定情境的完整 TCP 回歸與 7D regression tests。Phase 8 正式 GUI 尚未開始。

已知限制：沒有 reconnect、身份驗證、LAN discovery、持久化、觀戰、正式 AI 接管或正式 GUI；Bot 只用於開發測試。Flash 下 05 私人交換結果目前採「只通知送出／收到張數」的暫定規則；18 全員 Pass 預測仍採暫不允許的暫定規則；部分尚未確認的技能衝突順序仍集中保留為暫定規則。V4.1 其他尚未確認的規則仍維持待確認。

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
- `bridge_game/skills/`：可選的功能牌定義、27 張實體牌、牌庫、窗口、效果及生命週期。
- `bridge_game/players/seat.py`：Seat enum 與固定順時鐘座位順序。
- `bridge_game/cli/`：Terminal 輸入、顯示與牌桌渲染。
- `bridge_game/cli/network_renderer.py`：只讀序列化 PlayerView 的 Network Terminal 相對視角俯瞰式牌桌 Renderer。
- `bridge_game/skills/definition.py`：不可變技能定義及啟用階段。
- `bridge_game/skills/instance.py`：實體技能卡及 POOL／OFFER／REWARD／HELD／ACTIVE 狀態。
- `bridge_game/skills/registry.py`：25 種 V4.1 技能定義 Registry。
- `bridge_game/skills/pool.py`：27 張實體卡的唯一所有權與守恆驗證。
- `bridge_game/skills/windows.py`：多人秘密選擇及單人技能使用窗口。
- `bridge_game/skills/effects.py`：ActiveEffect、EffectResolver、DISC 入口及 ScoreModifier。
- `bridge_game/skills/engine.py`：GameEngine 持有的功能牌生命週期協調器。
- `bridge_game/network/framing.py`：TCP byte stream 的 newline-delimited JSON framing、UTF-8 分段與訊息大小限制。
- `bridge_game/network/protocol.py`：Phase 3 message envelope、JOIN／ACTION／VIEW／EVENT 類型與 ActionRequest 轉換。
- `bridge_game/network/session.py`：連線 session、固定 Player ID、送出鎖與 request ID 記錄。
- `bridge_game/network/server.py`：localhost TCP listener、Lobby、單一 control queue、權威 GameEngine、個人 View 廣播與斷線處理。
- `bridge_game/network/client.py`：可程式化的 `NetworkClient` 與簡易互動式 Terminal client。
- `bridge_game/testing/bot_policy.py`：只讀 PlayerView 的可重現 Bot Policy 及未來情境測試用 Scripted Policy。
- `bridge_game/testing/bot_client.py`：沿用 `NetworkClient` 的開發用 Bot Client 與執行結果紀錄。
- `bridge_game/testing/simulation.py`：三 Bot 外接模式、四 Bot 自動遊戲與多場 Stress Test CLI。
- `bridge_game/testing/scenarios.py`：受信任的 Phase 6A/6B/7A-1/7A-2/7B-1 指定技能情境與真人加三 Bot 啟動工具。
- `tests/`：核心規則、計分、Terminal 與 Game Engine 測試。

`GameEngine` 不依賴 `input()`、`print()` 或 Terminal，可由程式直接提交 bid、Pass、play-card、座位交換與隊伍交換操作。外部玩家操作應使用 `handle_action(authenticated_player_id, ActionRequest)`；座位／隊伍交換仍是受信任的內部操作，不是 Client Action。`GameState` 是目前座位映射與隊伍成員的唯一真實來源；`Player.position` 是相容用的唯讀投影。`TerminalGame` 透過同一套 Action API 提交正常叫牌、Pass 與出牌。

本輪分數由 `GameState.round_score_preview` 暫存並可重新計算，只有 `complete_current_round()` 才會將 `RoundResult.player_round_scores` 加入玩家累積分數。隊伍分數永遠由目前 Team 成員的個人累積分數加總。

第四輪結算後會先進入 `GamePhase.POST_ROUND`；`complete_post_round()` 完成 post-round 後進入正式 `GAME_END`。`GameState.is_finished` 仍代表四輪已完成、不可開始第五輪；正式結束則由 `GameEngine.is_game_end` 表示。技能模式只在每輪開始插入 `SKILL_SELECTION`，全員完成後才發 52 張普通牌。

## Phase 2/3 protocol 範例

```json
{"protocol_version":"1.0","request_id":"r1-bid","action_type":"BID","parameters":{"level":1,"strain":"clubs"},"expected_action_window":"bidding:r1:a1:turn0"}
```

```json
{"protocol_version":"1.0","request_id":"r1-pass","action_type":"PASS","parameters":{},"expected_action_window":"bidding:r1:a1:turn1"}
```

```json
{"protocol_version":"1.0","request_id":"r1-card","action_type":"PLAY_CARD","parameters":{"card":{"suit":"Clubs","rank":14}},"expected_action_window":"play_card:r1:trick1:playerN"}
```

`ActionResult` 只回傳 accepted、錯誤碼、state revision 及已授權事件，不回傳完整 GameState。Network server 會把 ActionResult 作為操作確認，把公開／私人事件透過 `EVENT` message 發送，並在每次成功操作後為每個連線送出新的 `PLAYER_VIEW`。`PlayerView` 只含自己的完整手牌；其他玩家只有 hand count。Flash 期間自己的未出手牌只使用 Server 產生的不透明 token，12/22/25 的秘密參數不會進入其他玩家的 View、EVENT 或 ACTION_RESULT。

## 開發規範

請先閱讀 `AGENTS.md`。目前 Phase 4A LAN bind 準備、Phase 4B 開發用 Bot／Stress Test、Phase 4C Network Terminal 四方形牌桌、Phase 5 功能牌共用架構及 Phase 6A–7C 技能效果已完成；真正跨電腦 LAN 實測及正式 GUI 仍待後續階段驗證。不可把 Bot 當成正式 AI 或 Reconnect。
