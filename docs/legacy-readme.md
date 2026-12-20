# 來橋一下

目前版本是四人、兩隊、四輪的《來橋一下》Bridge-inspired 遊戲，保留既有 Bidding、合約、跟牌、13 墩與自訂計分規則。Phase 0–5.3、6A、6B、7A-1、7A-2、7B-1、7B-2、7C 與 7D 核心稽核已完成；目前 25/25 種正式功能牌皆有 Server handler：01–25（第 13 號有三張實體卡，共 27 張）。Phase 8A/8A.1、8B、8C、8C.1、8D、8E、8F.1 及 8F.1.1–8F.1.12 GUI 工作已完成；Phase 8G.1 及 8G.2–8G.3 已完成網路可行性、安全邊界、端點診斷與延遲回歸；Phase 8F.2B–8F.2D、8F.3A–8F.3B 正式美術、媒體、發牌與結算演出，以及 Phase 8F.2E、8F.2F、8F.4、8F.4.1 的 GUI 回饋、叫牌資訊與操作引導已完成，尚未提供的技能專屬媒體除外。Phase 9A 已完成 Windows 原生打包設定與可重現腳本；目前仍未產生或驗證 Windows EXE/ZIP。

## 環境與安裝

- Python 3.10 或以上（程式使用現代型別註記；以目前執行環境測試）。
- 執行測試需要 `pytest`；版本宣告位於 `requirements.txt`。
- Phase 8A 需要 `pygame==2.6.1`；建議使用下列虛擬環境安裝方式，不會修改系統 Python。

建議使用虛擬環境：

```bash
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
```

本專案遊戲與 TCP prototype 只使用 Python standard-library；Pygame 供 GUI 使用。正式媒體層使用可選的 `imageio-ffmpeg` wheel 逐幀播放主選單 MP4；缺少它或解碼失敗時仍使用靜態背景 fallback。Phase 8E 的主選單、LAN 房間、單人練習、圖鑑、規則頁與設定頁仍只是既有 TCP Client／Server 的 GUI 入口，不擁有遊戲規則。Phase 8F.1.5–8F.4 的全畫面牌桌、贏墩牌堆、技能回饋、持續狀態與操作引導仍是 presentation layer，缺少素材時仍使用 vector fallback。

正式資產已內建官方 Noto Sans CJK TC Regular 與 SIL OFL 1.1 授權檔，GUI 會優先使用內建字型；若檔案無法載入，才依序使用 `BRIDGE_GAME_FONT`、常見系統 CJK 字型及 DejaVu fallback。Windows、macOS 原生建置與跨平台 Actions 請見 [`WINDOWS_BUILD_GUIDE.md`](../WINDOWS_BUILD_GUIDE.md)、[`MACOS_BUILD_GUIDE.md`](../MACOS_BUILD_GUIDE.md) 與 [`GITHUB_ACTIONS_GUIDE.md`](../GITHUB_ACTIONS_GUIDE.md)。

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

Phase 3 僅驗證同一台機器上的 `127.0.0.1` 連線；目前仍沒有 LAN discovery、身份驗證、重連或觀戰。Phase 4A 提供 LAN bind 準備，Phase 8E 提供 GUI 房間入口，但跨電腦正式可達性仍待 Phase 9 驗證。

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

## Phase 8A Pygame GUI 基礎預覽

Phase 8A/8A.1 建立可獨立執行的 Pygame 牌桌預覽，不建立第二套遊戲狀態。`TableScene` 只消費序列化 `PlayerView` 形狀的資料；8A.1 另以集中式幾何避免玩家面板與中央牌區重疊，並加入繁中／英文共用換行及邊界 Tooltip。Phase 8B 的 `GuiNetworkSession` 將既有 `NetworkClient` 的 socket 接收放到背景 thread，主迴圈只輪詢最新 `PLAYER_VIEW`，並由 `GuiActionController` 將點擊／鍵盤輸入轉成既有 `ActionRequest`。

安裝及啟動 GUI：

```bash
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m bridge_game.gui --preview normal
```

預覽視窗使用 1280×720 邏輯畫布，支援 1600×900、1920×1080 等可縮放視窗；F1–F10 可切換 `normal`、`skill_selection`、`bidding`、`flash`、`shuffled`、`public_cards`、`replay`、`duel`、`swapped_seats`、`round_result`。無顯示器環境可產生真實 Pygame PNG：

```bash
SDL_VIDEODRIVER=dummy ./.venv/bin/python -m bridge_game.gui \
  --preview flash --headless --screenshot preview_output/flash.png
```

完整產生十張預覽圖可使用：

```bash
SDL_VIDEODRIVER=dummy ./.venv/bin/python -c \
  "from pathlib import Path; from bridge_game.gui.preview import PREVIEW_NAMES; from bridge_game.gui.app import save_preview; root=Path('preview_output'); [save_preview(name, root / f'{name}.png') for name in PREVIEW_NAMES]"
```

### Phase 8B/8C Network GUI

連接已經啟動的 Server：

```bash
python3 -m bridge_game.network.server --host 127.0.0.1 --port 8765 --skills
./.venv/bin/python -m bridge_game.gui --connect --host 127.0.0.1 --port 8765 --name Alice
```

一鍵啟動本機 Server、GUI 真人及三個 Bot（技能模式）：

```bash
./.venv/bin/python -m bridge_game.gui --demo --skills --name Alice --seed 42
```

無技能 demo 移除 `--skills`。GUI 只使用伺服器授權的 `PLAYER_VIEW`；Phase 8C 的正常路徑由滑鼠按鈕完成，舊文字欄只在 `--debug-controls` 下顯示。Server 拒絕操作時會保留目前牌桌並等待下一個授權 View，不會由 GUI 自行修改遊戲狀態。

Phase 8C 將正常遊戲操作改為滑鼠優先：手牌會依手牌數自適應排列，重疊時按可見層命中；Phase 8F.1.4 起第一次點牌只選取，第二次點擊同一張合法牌確認出牌。叫牌、Pass、Skip、功能牌、目標、花色、合約、交換張數、05 秘密多選、Flash 白牌及 REPLAY_CARD 都由授權 View 產生的按鈕完成。文字指令欄預設隱藏，只能用 `--debug-controls` 作為除錯 fallback。

### Phase 8C.1 GUI 穩定化驗收

Phase 8C.1 修正了兩類真實 TCP GUI 問題：Lobby 測試不再假設並行 JOIN 的 client list 順序；GUI 的技能 Action payload 不會把 Flash 的 `legal` 顯示欄位誤送回 Server，06／09 的授權目標鍵也與 PlayerView 一致。所有 25 張技能均以真正 TCP Server、GUI 滑鼠事件及三個外接 Bot 完成至少一次矩陣測試。

GUI demo 指令：

```bash
./.venv/bin/python -m bridge_game.gui --demo --name Alice --seed 42
./.venv/bin/python -m bridge_game.gui --demo --skills --name Alice --seed 42
./.venv/bin/python -m bridge_game.gui --demo --skills --scenario scenario_15_05 --name Alice
```

實際 TCP GUI 截圖輸出於 `artifacts/phase8c1/tcp/`；該目錄中的畫面由 TCP `PLAYER_VIEW` 驅動的 Pygame renderer 產生，不是離線 fixture。完整 25 張技能情境仍可使用 `bridge_game.testing.scenarios.SCENARIOS` 的 trusted `--scenario` 入口，遠端 Client 不能注入狀態。

GUI 技能情境可由既有 trusted scenario hook 啟動；遠端 Client 不能注入情境：

```bash
./.venv/bin/python -m bridge_game.gui --demo --skills --scenario scenario_15 --name Alice
./.venv/bin/python -m bridge_game.gui --demo --skills --scenario scenario_20_target --name Alice
./.venv/bin/python -m bridge_game.gui --demo --skills --scenario scenario_07 --name Alice
```

`--scenario` 可使用 `bridge_game.testing.scenarios.SCENARIOS` 中的既有情境（包含 25 張技能的代表組合）；它只適用本機 `--demo --skills`，不會改變正式牌庫或 Server 規則。牌海與輪末結果由 PlayerView 授權後以可關閉面板顯示，滑鼠滾輪可捲動技能列及牌海。

### Phase 8D GUI 非阻塞視覺動畫

Phase 8D 的動畫是獨立於遊戲規則的 presentation layer。動畫只由 GUI 收到的授權 `PLAYER_VIEW`、`EVENT`、`ACTION_RESULT` 觸發；Server、GameEngine、Action API、PlayerView 隱私隔離及滑鼠命中判定不會被動畫改寫。主迴圈使用實際 delta time 推進，不使用 `sleep()` 或阻塞等待；網路接收仍由 `GuiNetworkSession` 的背景接收執行緒處理。

動畫速度可用 `normal`、`fast` 或 `off`。`off` 仍保留全部操作及遊戲功能，只略過視覺動畫；Flash 的白牌隱私遮蔽仍由授權 PlayerView 控制，不會因關閉動畫而取消。

```bash
# 一真人加三 Bot：正常動畫
./.venv/bin/python -m bridge_game.gui --demo --skills --name Alice --seed 42 --animation-speed normal

# 快速檢查或自動化觀察
./.venv/bin/python -m bridge_game.gui --demo --skills --name Alice --seed 42 --animation-speed fast

# 關閉動畫但保留完整滑鼠操作
./.venv/bin/python -m bridge_game.gui --demo --skills --name Alice --seed 42 --animation-speed off

# 離線產生實際 Pygame 動畫預覽
SDL_VIDEODRIVER=dummy ./.venv/bin/python -m bridge_game.gui \
  --preview normal --animation-preview play_card --headless \
  --screenshot artifacts/phase8d/animations/play_card.png
```

Phase 8D 的共用元件位於 `bridge_game/gui/animations/`：包含 delta-time `Tween`、`Sequence`、`Parallel`、卡牌移動、Pulse、通知提示及動畫模式管理。所有 25 張技能均有不洩漏秘密參數的通用視覺提示；Flash、05 交換、04 重洗、20 重出、16/25 座位交換等效果不以 Client 私有資料重建規則。

十種既有預覽仍可用 F1–F10 切換；Phase 8D 產生的預覽截圖位於 `artifacts/phase8d/previews/`，動畫預覽位於 `artifacts/phase8d/animations/`。真實 TCP GUI 驗收包含 3 場無技能、10 場技能、fast 1 場及 off 1 場完整滑鼠遊戲。

### Phase 8E GUI 應用程式入口與房間流程

直接啟動正式 GUI 主選單：

```bash
./.venv/bin/python -m bridge_game.gui
```

主選單可以使用滑鼠建立 LAN 房間、加入房間、進入單人練習、閱讀規則、查看 25 張功能牌圖鑑、調整設定或離開。建立房間會以 `0.0.0.0` 啟動既有 Server，房主自己的 GUI Client 透過 loopback 加入；加入房間只關閉自己的 Client，不會停止外部 Server。單人練習會啟動既有 localhost Server 與三個 Bot，並在返回主選單時清理這些資源。

也保留 Phase 8A–8D 的開發入口：

```bash
./.venv/bin/python -m bridge_game.gui --demo --skills --name Alice --seed 42
./.venv/bin/python -m bridge_game.gui --connect --host 192.168.1.20 --port 8765 --name Alice
./.venv/bin/python -m bridge_game.gui --demo --skills --scenario scenario_15_05 --name Alice
```

設定保存於平台使用者設定目錄（Linux 預設 `~/.config/bridge_game/settings.json`；可用 `BRIDGE_GAME_SETTINGS_PATH` 覆蓋測試路徑），只保存名稱、視窗、動畫／Bot 速度與上次房主地址，不保存 GameState 或私人牌面。Phase 8E 截圖位於 `artifacts/phase8e/`；`tcp-lobby.png` 是短暫 localhost TCP Server 驅動的 Lobby 畫面，其餘頁面是離線 GUI Renderer 截圖。

### Phase 8F.1 可替換素材與視覺預覽

`assets/manifest.json` 是素材註冊表；`bridge_game/gui/assets.py` 的 `AssetManager` 以 repository 相對於模組的位置解析路徑，不依賴目前工作目錄，並快取不同尺寸的等比例圖片。缺少或損壞素材只記錄一次診斷，Renderer 自動回退至既有程式繪製，不會中斷遊戲。完整命名、尺寸、透明度與授權欄位見 [ASSET_GUIDE.md](../ASSET_GUIDE.md) 及 [ASSET_REQUIREMENTS.md](../ASSET_REQUIREMENTS.md)。

預覽可替換素材與 fallback（均為 headless-safe）：

```bash
./.venv/bin/python -m bridge_game.gui --asset-preview playing --headless --screenshot /tmp/bridge-playing.png
./.venv/bin/python -m bridge_game.gui --asset-preview skills --headless --screenshot /tmp/bridge-skills.png
./.venv/bin/python -m bridge_game.gui --asset-preview fallback --headless --screenshot /tmp/bridge-fallback.png
```

Phase 8F.1 沒有改動 GameEngine、SkillEngine、TCP Protocol、技能效果或動畫事件流程。技能 05 的真正 TCP GUI 測試重複 20 次，20/20 通過；這輪沒有重現斷線，因此不宣稱已找到新的斷線根因。預覽與回歸截圖位於 `artifacts/phase8f1/`，並標示為 static/headless 或 TCP 驅動。

### Phase 8F.1.1 正式主選單練習流程修正

正式主選單的「單人練習」與 CLI `--demo` 現在共用 `submit_gui_intent()`。修正前，正式 `NetworkTableScene` 將三選一的 `SELECT_SKILL` 誤當成純本地選取，沒有送出 ActionRequest；CLI 路徑則會正常送出。修正後，滑鼠候選卡點擊會經過相同的既有 `GuiActionController`、`GuiNetworkSession` 及 Server 驗證流程。

三選一畫面現在明確標示「本輪功能牌三選一（候選）」；可操作時顯示「請選擇一張候選功能牌」，等待其他玩家時顯示「等待其他玩家完成選擇」，並保留 Server 接受後的狀態更新。功能牌圖鑑改為左側可捲動 25 張卡片、右側完整詳細資訊及獨立捲動提示，不改變任何技能規則。

Phase 8F.1.1 的截圖及類型標記見 `artifacts/phase8f1_1/README.md`。正式主選單端到端測試使用真正 `run_application()`、Pygame Event Queue、滑鼠移動／點擊、localhost TCP Server 與三個 Bot；不以直接呼叫 TableScene 內部方法替代。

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
- `05 ROOM`：BEFORE_PLAY 使用，輸入交換張數 1、2 或 3；四人秘密提交完成後依真實座位順時鐘原子交換。
- `02 讓我看看你多大`：BEFORE_PLAY 使用，指定尚未出牌且不是首引者的其他玩家；目標回合依最新手牌強制最大首引花色牌，沒有首引花色時嘗試最大王牌。
- `17 光碟 DISC`：BEFORE_PLAY 秘密部署，透過共用 `EffectResolver` 抵銷下一個符合條件的其他技能首次生效；未觸發前只本人知道。
- `20 敗者食塵`：BEFORE_PLAY 指定本墩尚未出牌的玩家。目標第一次合法出牌會公開撤回，原牌留回手牌，必須以 `REPLAY_CARD` 打出另一張合法牌；若沒有替代牌或已成功強制出牌則自然失效。
- `16 尚書大人可真機靈`：BEFORE_PLAY 秘密指定敵人；下一墩開始或第 13 墩輪末結算後，依共同取消判定原子交換雙方 Seat ID 與 Team ID，Player ID、手牌、技能及個人分數不變。
- `19 換我了啦`：BEFORE_PLAY 秘密部署；從部署當墩起追蹤其他固定 Player ID 的連續兩墩，成功後由持有人取得下一墩首引權。
- `01 世界`：BEFORE_BID 使用；使用者完成自己的叫牌後，下一位正常叫牌玩家直接 Pass，不開啟該玩家的技能窗口。
- `03 讓我看看你多小`：BEFORE_PLAY 指定其他尚未出牌玩家；依最新手牌強制最小首引花色牌，否則嘗試最小王牌，與 02 共用強制牌及 DISC 機制。
- `08 斤眩封`：BEFORE_PLAY 使用；使用者本輪增加 20 分，並把使用當下兩名敵人的固定 Player ID 加入私人牌海查看權；計分先加後乘。
- `10 怪到積德`：BEFORE_PLAY 指定其他玩家；從對方 HELD 實體功能牌隨機轉移一張，使用者與原持有人私下得知卡名，不能立即再次使用。
- `11 隱者之紫`：BEFORE_PLAY 私下指定一張普通牌；只向使用者回報該牌在某玩家手中或本輪牌海，查詢目前墩桌面上的牌則自然失效。
- `04 天堂製造`：BEFORE_PLAY 公開使用；只重洗所有玩家尚未出手的普通牌，保留各自張數並清除 06 公開狀態。
- `06 六眼`：BEFORE_PLAY 指定其他玩家；Server 隨機公開目標最多三張未出手普通牌，直到目前墩結束。
- `09 月讀`：BEFORE_PLAY 指定其他玩家；Server 保存目標本輪剩餘手牌的亂序顯示，Renderer 不自行排序。
- `21 別天神`：BEFORE_PLAY 秘密指定四種花色之一；下一墩完成 19／16 等首引解析及首引者自己的立即技能後，由 Server 依最新手牌建立首引花色限制，正式首引牌仍決定實際 lead suit。
- `18 預言家`：PRE_BIDDING 秘密預測 1–7 級正式合約；最終合約階級與花色／NT 完全相同時，本輪個人分數建立 1.25 倍率。全員 Pass 時本次預測失效，重新發牌但不重新抽候選牌。
- `23 偶偶偶`／`24 奇奇奇`：BEFORE_PLAY 部署，僅檢查下一墩四張最終確認牌；全偶數（Q=12）或全奇數（A=1、J=11、K=13）時建立 1.5 倍率。撤回牌不列入判定。
- `15 Flash`：BEFORE_PLAY 部署，下一墩所有普通手牌在 Server 端以每位玩家獨立的不透明 token 顯示為白牌；Client 只知道合法位置，出牌後才公開真實牌面。token 會在 04／05／重出牌等手牌變更後失效並重建，不能以牌名繞過 Server 驗證。
- `12 誅伏賜死`：BEFORE_PLAY 指定本墩尚未出牌的其他玩家；Server 建立固定 Player ID 的贏墩資格集合，只比較使用者與目標。兩者都沒有本墩實際王牌或首引花色時，依點數再依黑桃、紅心、方塊、梅花比較。
- `22 黃金體驗鎮魂曲`：BEFORE_PLAY 秘密指定其他玩家及預測牌；只在目標完成 20 重出後的 `CARD_COMMITTED` 階段比對最終實體牌，命中才排除其本墩贏墩資格。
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

### Phase 8F.1.11 單人練習與指定技能情境

正式主選單的「單人練習」現在提供一般無技能、隨機功能牌、指定功能牌測試及自訂功能牌分配四種模式。指定功能牌列表直接讀取 `SkillRegistry` 的 25 張正式技能名稱與描述，並連結到既有受信任 `SCENARIOS`；Server 仍負責建立合法 GameState，Bot 仍只透過自己的 `PlayerView` 及 Action API 操作。

```bash
# 正式主選單：單人練習 → 指定功能牌測試
./.venv/bin/python -m bridge_game.gui

# CLI trusted scenario 仍可用於診斷或自動化
./.venv/bin/python -m bridge_game.gui --demo --skills --scenario scenario_11 --name Alice --animation-speed off
./.venv/bin/python -m bridge_game.testing.scenarios --scenario scenario_15 --all-bots --seed 915
```

自訂練習可為 P1（真人）及 P2–P4（Bot）設定第一輪候選功能牌；13 號受 3 張實體卡限制，其餘技能各 1 張，Server 會驗證 `SkillPool` 守恆。牌桌 Escape 選單提供「重新開始目前情境」及「重新選擇測試情境」，會清理舊 TCP Client、Server、Bot、GUI Selection Controller、動畫及私人通知，再建立新 Session。固定 Seed 可重現同一場練習，留白則為該場產生新的隨機 Seed。

完整情境清單、25 張技能的建議操作、組合情境及擴充方式見 [SCENARIO_GUIDE.md](../SCENARIO_GUIDE.md)。指定情境入口仍不新增規則、技能效果或遠端 scenario 注入；正式美術與媒體整合另見 [MEDIA_GUIDE.md](../MEDIA_GUIDE.md)。

### Phase 8F.1.12 牌桌操作區簡化

一般遊戲流程現在只有一張完整牌桌。等待、正常出牌、叫牌、Pending、ROOM、重出、技能參數及錯誤狀態不再繪製中央大型操作面板；中央只保留目前墩、必要的首引提示及動畫。操作提示與必要按鈕集中在右下方的隱形幾何錨點，直接繪製於牌桌背景，普通牌及功能牌仍維持原本的滑鼠兩次點擊流程。

左上角顯示輪次、墩次、合約、莊家、合約王牌、本墩實際王牌及隊伍分數；右上角保留公開獎勵與最近公開事件。技能三選一、私人牌海、結算等獨立畫面仍可使用暫時性介面。`TableLayout` 的 `OPERATION`、`trick_card_rects()` 與 `trick_pile_rects()` 共用幾何來源，確保控制項不遮擋中央牌區、贏墩牌堆、手牌或功能牌。

本階段新增 `tests/test_gui_phase8f112.py` 的牌桌碰撞、等待／Pending 無中央面板、叫牌／技能參數右下控制及 13 張手牌命中測試；驗收圖放在 `artifacts/phase8f112/`，並標示 Static Preview、TCP Headless 或 Desktop Event Loop 類型。

### Phase 8G.1 網路可行性、安全邊界與延遲回歸

本階段沒有選定最終跨網路部署方式，也沒有修改防火牆、WSL、路由器或將
Server 暴露到公網。既有 `0.0.0.0` LAN bind、GUI 建房與 `--connect` 入口仍
可在操作者確認的私人 LAN／私人 Tailscale tailnet 內做後續實測；目前尚未
完成兩台實體電腦的 Tailscale 或 WSL 跨機驗收。詳細矩陣與限制見
[PHASE8G1_NETWORK.md](../PHASE8G1_NETWORK.md)。

遠端 JOIN 現在只接受玩家名稱，不能傳入 scenario、seed、普通手牌、功能牌
候選或 Bot policy。這些練習條件仍只能由本機受信任 `GameServer` 建構時注入。
GUI Session 對舊 `PLAYER_VIEW` 以 `state_revision` 防回退；延遲 ActionResult／
View 不會造成永久 Pending、重複操作或重新出現中央等待面板。新增
`tests/test_phase8g1_network.py` 覆蓋遠端初始化拒絕、訊息順序及實際 TCP 延遲
遊戲。

Phase 8G.1 試驗指令：

```bash
./.venv/bin/python -m bridge_game.network.server --host 0.0.0.0 --port 8765 --debug
./.venv/bin/python -m bridge_game.gui --connect --host <TAILSCALE_IPV4> --port 8765 --name Alice
./.venv/bin/python -m bridge_game.network.client --host <TAILSCALE_IPV4> --port 8765 --name Bob
```

上述指令只提供操作性測試入口；Tailscale 安裝位置、WSL2 NAT／forwarding、
ACL 與 Firewall 可達性仍須由操作者自行確認，不代表正式部署方案。

Phase 8G.1 驗收為完整 `464 passed、0 failed、0 skipped`；無技能與技能模式
各 10 場 TCP stress 均為 10/10 完成，沒有 timeout 或 abort。新增測試使用
受控 40ms localhost 接收延遲完成完整四人遊戲；跨電腦 Tailscale／WSL 仍未
宣稱驗收通過。

目前進度：

- Phase 0–5.1：已完成。
- Phase 5.2：Network Terminal 俯瞰式牌桌、相對玩家視角、固定畫面刷新及技能三選一顯示，已完成。
- Phase 5.2 連線穩定性修正：外接真人模式不再套用自動化整場 timeout；拒絕 Action 後補送 PlayerView，並加入可選 TCP 斷線診斷與慢速真人替代 Client 測試。
- Phase 6A/6B/7A-1/7A-2/7B-1/7B-2/7C：25/25 種技能皆已完成 Server handler、Action API、PlayerView 與必要 Bot/情境測試；技能池仍為 27 張實體卡。
- 跨電腦 LAN：尚未實測；目前已驗證 GUI 建立 `0.0.0.0` LAN bind、localhost TCP 房間流程與提示用的 LAN IPv4 探測，但未宣稱任何跨電腦地址可達。
- Phase 8G.1：已完成遠端練習初始化欄位拒絕、GUI 延遲 View revision 防回退、實際 TCP 延遲遊戲與 Tailscale／WSL 可行性限制文件；跨電腦仍未宣稱通過。
- Phase 8A/8A.1：已完成 Pygame 俯瞰式牌桌基礎、卡牌／技能牌元件、PlayerView adapter、固定邏輯畫布縮放、滑鼠座標轉換、F1–F10 預覽場景、集中式牌桌幾何、技能牌自動換行／Tooltip、headless PNG 輸出與 GUI regression tests。
- Phase 8B/8C：已加入非阻塞 `GuiNetworkSession`、`GuiActionController`、真正 TCP `PLAYER_VIEW`／`EVENT`／`ACTION_RESULT` 接收、`--demo` 一真人加三 Bot 啟動入口、自適應 13 張手牌、重疊命中測試、滑鼠優先叫牌／出牌／技能參數面板、私人牌海／輪末面板，以及既有 trusted scenario 的 `--scenario` GUI 入口。
- Phase 8D：已完成不阻塞的 delta-time 動畫、事件回饋、normal／fast／off 模式與視覺回歸。
- Phase 8E：已完成 `SceneManager`、主選單、建立／加入房間、TCP Lobby、單人練習、設定持久化、25 張功能牌圖鑑、規則頁、遊戲內選單、最終結果／斷線頁及 Session 資源清理；新增 9 項 Phase 8E 應用程式／TCP 測試。
- Phase 8F.1：已完成 `AssetManager`、`assets/manifest.json`、cwd-independent cache、等比例 contain/cover、缺少／損壞素材 fallback、普通牌／功能牌共用圖片掛點、主選單／牌桌／圖鑑的低風險視覺整理、資產預覽 CLI、[ASSET_GUIDE.md](../ASSET_GUIDE.md) 與 [ASSET_REQUIREMENTS.md](../ASSET_REQUIREMENTS.md)。現有十種預覽、TCP action、PlayerView privacy、動畫及事件流程均保留。
- Phase 8F.1.1：已修正正式主選單單人練習與 CLI Demo 的 GUI intent 派送差異；兩者共用 `submit_gui_intent()`，正式入口可透過滑鼠送出 `SELECT_SKILL` 並收到新 PlayerView。新增正式 `run_application()`／Pygame Event Queue／TCP 回歸測試、三選一狀態提示及完整可捲動功能牌圖鑑詳細資訊。
- Phase 8F.1.2：修正每輪新建 `Deck` 後未呼叫 `shuffle()`，造成四輪重複同一組普通手牌的問題。現在整場遊戲共用同一個 RNG 並於每次發牌推進狀態；明確提供 seed 仍可重現，正式 GUI 單人練習未提供 seed 時會產生本場專用隨機 seed。新增四輪發牌、全員 Pass 重新發牌、正式主選單入口、TCP PlayerView 與 GUI 手牌一致性測試。
- Phase 8F.1.10：已移除舊 Phase 8A 不可見座標命中相容層；`BEFORE_PLAY`／`BEFORE_BID` 的普通牌與叫牌採確認後由 `SKIP_SKILL` → 最新 `PlayerView` → 正式 Action 的單一協調流程，特殊技能窗口仍維持明確操作。第 11 號隱者之紫的私人查詢事件會在正確 Client 的本輪紫色結果列及紀錄視窗持續呈現；新增空白區、同步、私人事件與真正 TCP GUI 回歸測試。
- Phase 8F.1.11：已加入正式主選單的四種單人練習模式、25 張資料驅動指定技能列表、既有 trusted scenario 對應、自訂 P1–P4 初始功能牌候選、13 號三張實體卡／其餘一張的 Server 守恆驗證、固定或隨機 Seed、scenario-aware Bot 及牌桌 Escape 選單的情境重開／重選。新增 [SCENARIO_GUIDE.md](../SCENARIO_GUIDE.md)；正式遊戲規則、TCP Protocol、PlayerView 隔離及 GUI 牌桌流程均保留。
- Phase 8F.1.3–8F.1.4：已由 `SkillRegistry` 統一 01、04、05、06、09、16、22 的正式玩家可見名稱，新增 [SKILL_ART_DIRECTION.md](../SKILL_ART_DIRECTION.md) 記錄致敬方向；新增共用 `CardSelectionController`，讓候選功能牌、無參數持有功能牌與普通牌採第一次選取、第二次同牌確認，並保留參數技能、ROOM 多選、Flash token、REPLAY_CARD、叫牌及既有 PlayerView／Action API。
- Phase 7A-1：已完成五張代表卡及其共用窗口、資訊隔離、Bot、指定情境與 TCP Integration Test。
- Phase 7A-2：已完成 04、06、09；包含普通牌原子重洗、限時公開手牌、Server 管理的亂序顯示、Bot、指定情境與回歸測試。
- Phase 7B-1：已完成 14、19、21；包含合約王牌與本墩實際王牌分離、固定 Player ID 連勝追蹤、延遲首引權轉移、首引花色的 Server 強制驗證、DISC 組合、Bot、指定情境與 TCP Integration Test。
- Phase 7B-2：已完成 15 Flash、18 預言家、23 偶偶偶、24 奇奇奇；包含 PRE_BIDDING、最終牌奇偶判定、四倍率 Decimal 結算、Flash Server opaque token、TCP PlayerView 資訊隔離、Bot 與指定情境 TCP Integration Test。
- Phase 7C：已完成 12 誅伏賜死、22 黃金體驗鎮魂曲、25 乾坤大挪移；包含共用贏墩資格集合、特殊決鬥比較、20 重出後最終牌預測、16/25 activation sequence、輪末座位交換、PlayerView 與 TCP 情境測試。
- Phase 7D：完成 25 張技能的規則、生命周期、資訊隔離、TCP 與守恆稽核。修正 12 在墩結束前過早回收、受信任情境的 REWARD 所有權，以及私人事件環形緩衝區在輪末漏送事件的問題；補充 82 個指定情境的完整 TCP 回歸與 7D regression tests。

已知限制：沒有 reconnect、身份驗證、LAN discovery、觀戰或正式 AI 接管；Phase 8E 的持久化只限本機 GUI 偏好設定，沒有遊戲狀態保存。跨電腦 LAN 仍未正式驗收。`imageio-ffmpeg` 是可選的影片播放依賴，缺少時主選單使用 `menu.png`；音訊裝置初始化失敗時遊戲仍可遊玩。Phase 8F.2B–8F.2D、8F.3A–8F.3B 已整合目前提供的正式美術、主選單影片、音樂、基礎音效、發牌及結算演出，Phase 8F.2E 已完成正式素材版面與規則頁修正；尚未整合 25 種技能專屬動漫影片、角色語音或專屬技能音效，技能仍使用既有程式繪製效果。部分極複雜技能參數仍依授權 View 顯示的候選值操作；Bot 只用於開發測試。Flash 下 05 私人交換結果目前採「只通知送出／收到張數」的暫定規則；18 全員 Pass 預測仍採暫不允許的暫定規則；部分尚未確認的技能衝突順序仍集中保留為暫定規則。V4.1 其他尚未確認的規則仍維持待確認。

## Phase 8F.1.3–8F.1.4 GUI 操作修正

- 技能 01、04、05、06、09、16、22 的玩家可見名稱已由 `SkillRegistry` 統一為：`世界`、`天堂製造`、`ROOM`、`六眼`、`月讀`、`尚書大人可真機靈`、`黃金體驗鎮魂曲`。Skill ID、Instance ID、效果與規則不變；致敬方向記錄於 `SKILL_ART_DIRECTION.md`。
- 正式主選單、CLI `--demo`、CLI `--connect` 及 Network GUI 共用 `submit_gui_intent()`。普通牌、候選技能及無參數持有技能採同一張牌連續兩次點擊確認；第一次只選取，第二次才送既有 Action API。
- 參數技能仍在第二次點擊後進入既有目標／參數流程；ROOM 多選、Flash 不透明 token、敗者食塵重出及叫牌控制維持原有專用流程。
- 選取狀態綁定 Player ID、Action Window、State Revision 與卡牌／技能實體識別；操作送出後阻止重複提交，拒絕後解除 Pending 並允許重試。

## Phase 8F.1.5–8F.1.8 全畫面牌桌與贏墩牌堆

`TableScene` 現在以整個 1280×720 邏輯畫布的深綠牌桌為主要操作區；玩家面板、中央十字出牌區、普通手牌、功能牌、公開資訊及情境式操作元件都使用 `bridge_game.gui.layout.TableLayout` 的同一份幾何資料。三選一改在牌桌中央顯示放大的候選卡，普通牌與持有功能牌仍保留 Phase 8F.1.4 的第一次選取、第二次確認及共用 `submit_gui_intent()`。

每位玩家前方的贏墩牌堆由授權 `PlayerView.completed_tricks` 和 `private_trick_history` 投影：未取得牌海權限的 Client 只看到牌背及墩數；具備 `private_history_access` 的 Client 會直接看到翻面牌堆，點擊後可展開已完成墩。新增欄位只表示「本人是否獲授權查看牌海」，不包含其他玩家資料或牌面映射。Server 仍是唯一的贏墩者、牌海及計分權威。

四張正式完成牌的收牌動畫使用 `TrickCollectionMotion`，以輪次／墩次／Winner Player ID 去重，不阻塞 Pygame 或 TCP。`normal`、`fast`、`off` 三種模式均可使用；`off` 直接呈現最終牌堆。跨輪會清除牌堆、展開視窗及舊動畫，座位交換時依固定 Player ID 重新映射位置。

新版 headless 截圖及分類記錄位於 `artifacts/phase8f15_18/`；正式桌面視窗與 TCP 驗證需使用具備 socket／display 權限的環境。啟動指令：

```bash
./.venv/bin/python -m bridge_game.gui
./.venv/bin/python -m bridge_game.gui --demo --skills --name Human --animation-speed normal
```

本階段沒有修改遊戲規則、GameEngine、SkillEngine、Action API 或新增 GUI 狀態帳本；`private_history_access` 是為了讓「已有權限但尚未完成任何一墩」的 Client 也能正確顯示翻面狀態的最小 PlayerView 授權欄位。

## Phase 8F.1.9 無固定面板牌桌與技能回饋

牌桌現在只有一個 1280×720 felt 主要 Block。`TableLayout.TABLE` 覆蓋整個邏輯畫布；輪次／合約／隊伍分數、四位玩家身份、中央十字出牌、四方贏墩牌堆、自己的普通手牌與功能牌都直接繪製在桌面錨點上。原本的「公開資訊」、「操作」、「我的普通手牌」、「我的功能牌」四個永久 `draw_panel()` 已移除；`HAND`、`SKILLS`、`SIDE_INFO` 只保留集中式排列與 hit testing 幾何，`ACTION_PANEL` 只有在叫牌、秘密交換、技能參數或錯誤時作短暫浮動控制。遊戲選單是上方小型入口，完整選單仍由 `NetworkTableScene` 管理。

普通牌約為 `70×88`，13 張會在 `HAND` 錨點自適應重疊；功能牌在右下直接以兩欄排列，數量增加時沿用捲動狀態。四位玩家牌堆、07／08 授權翻面、ROOM 多選、Flash 白牌、20 重出、兩次點擊選牌及 TCP PlayerView 邏輯均保留。公開六眼牌只從授權 `public_hand_exposures` 顯示在對應玩家附近。

技能回饋分成短暫發動／效果通知與由授權 View 維持的持續 badge。25 種技能均有 `SKILL_FEEDBACK_SPECS` 檢查表；技能通知約 3.8 秒、一般事件約 2.6 秒，`normal`／`fast`／`off` 只改變 presentation 動畫，不延遲 Server 或 Bot。重複 EVENT 仍以事件 envelope 去重，新的 PlayerView 不會清除仍存在的 Flash、月讀、牌海權限、倍率或其他授權持續效果；秘密陷阱只有合法 private event 或公開成功／抵銷事件才會顯示。

Phase 8F.1.9 預覽與素材記錄位於 `artifacts/phase8f19/`，包含單一牌桌、13 張手牌、功能牌、中央出牌、牌堆、公開通知、浮動控制、技能狀態、07／08、Flash、DISC、換位及 Layout 標記圖。這些截圖分別標示 static preview、headless TCP 或真正桌面視窗驗證類型，不把靜態圖宣稱為完整動畫流暢度驗收。Phase 8F.1.12 進一步移除一般流程的中央操作背景，控制項只使用右下角小型按鈕，提示與公開資訊直接繪製在同一張牌桌上。

## Phase 8F.1.10 GUI 操作同步與隱者之紫結果

正式牌桌已移除只為舊 Phase 8A 測試保留的不可見手牌／功能牌座標命中區。測試現在從 `TableScene` 的實際 `TableLayout` 卡牌矩形取得點擊位置；新版空白區不會意外選牌，縮放仍先透過 `Viewport.to_logical()` 轉回邏輯畫布。

普通出牌與叫牌在可選技能的 `BEFORE_PLAY`／`BEFORE_BID` 窗口採兩次確認：第一次點擊只選取，第二次確認後由共用 `submit_gui_intent()` 先送一次授權的 `SKIP_SKILL`，等 `ActionResult` 與下一個 `PlayerView` 後再以最新合法資料送出原本的 `PLAY_CARD`、`REPLAY_CARD`、`BID` 或 `PASS`。GUI 不猜測 revision／action window，也不會在原牌失效時替玩家改選另一張。`PRE_BIDDING`、`POST_BIDDING`、三選一、ROOM 秘密交換、技能參數及 REPLAY 仍使用各自的明確操作。

第 11 號「隱者之紫」的 Server 私人 `SKILL_CARD_LOCATION_RESULT`／失效事件由既有 TCP `EVENT` 私人通道傳給正確 Client；GUI 會將結果存入本輪 client-local 紀錄、以紫色小型結果列顯示，並可開啟「查看隱者之紫」查看最近紀錄。結果與約 1.8 秒技能演出分離，成功通知至少保留 6 秒，下一個 PlayerView、Bot 行動或重繪不會清除；換輪會清除。其他 Client 不會收到查詢參數或結果。

Phase 8F.1.10 的驗收素材位於 `artifacts/phase8f110/`，各檔案標示為 static preview、TCP headless 或 desktop event-loop validation；截圖不代表正式美術素材。常用啟動方式：

```bash
./.venv/bin/python -m bridge_game.gui
./.venv/bin/python -m bridge_game.gui --demo --skills --name Human --animation-speed normal
./.venv/bin/python -m bridge_game.gui --demo --skills --scenario scenario_11 --name Human --animation-speed off
```

## Phase 8F.2B–8F.2D、8F.3A–8F.3B 正式美術與媒體

正式遊戲名稱為「來橋一下」，但 Python package 仍維持 `bridge_game`。正式素材已由 `art_import_v2/assets/` 匯入專案自己的 `assets/`，執行時只讀 `assets/manifest.json`，不依賴匯入目錄或絕對路徑。主選單使用正式 Logo、石拱橋靜態／動態背景及四態按鈕；牌桌使用正式 felt 背景、52 張普通牌、牌背、金銀／中性功能牌框、頭像、隊伍圖示與勝負素材。

```bash
# 正式主選單；有 imageio-ffmpeg 時播放 menu_loop.mp4，否則自動使用 menu.png
./.venv/bin/python -m bridge_game.gui

# 一真人加三 Bot 的正式 TCP GUI
./.venv/bin/python -m bridge_game.gui --demo --skills --name Alice --seed 42 --animation-speed normal

# 不播放視覺動畫但保留正式遊戲狀態與操作
./.venv/bin/python -m bridge_game.gui --demo --skills --name Alice --seed 42 --animation-speed off

# 資產預覽
SDL_VIDEODRIVER=dummy ./.venv/bin/python -m bridge_game.gui --asset-preview skills --headless --screenshot artifacts/phase8f2_media/skills.png
```

主選單 MP4 由 `VideoPlayer` 在 Pygame 主迴圈以逐幀、受控時鐘解碼，不建立無限 frame cache、不阻塞 TCP；離開 Scene 時釋放 decoder。`imageio-ffmpeg` wheel 內含可攜式 FFmpeg，因此不要求系統安裝 FFmpeg。若依賴、檔案或解碼器不可用，`AssetManager`／`VideoPlayer` 會安全回退到 `assets/backgrounds/menu.png`。

發牌動畫由既有 `TableScene`、`TableLayout`、`CardMotion` 和授權 `PLAYER_VIEW`／Server deal event 驅動，不播放 `art_import_v2/previews/deal_preview.mp4`。依本機玩家相對座位順時針從中央牌背發向四方；動畫速度保留 `normal`、`fast`、`off`，同一發牌事件以 round／event identity 去重，不會改變 Server 發牌、RNG、Action Window 或牌張守恆。正式勝負結算使用 Server `final_result` 與目前 Player ID 的 Team ID，並以勝利／失敗標題與粒子素材作非阻塞演出；平手維持中性文字結果。

`AudioManager` 共用管理 menu/table OGG、按鈕／出牌／收牌 WAV、快取、音量、靜音、Scene 音樂去重與短時間 SFX 去重。設定頁可調整背景音樂、遊戲音效及靜音；角色語音保留內部音量欄位但尚未顯示無作用的控制項。25 種技能專屬影片、語音與技能音效不在本階段，待使用者提供素材後才整合。

驗收素材位於 `artifacts/phase8f2_media/`；每張圖會標示或由報告區分實際 Pygame Renderer、headless Renderer 與資產預覽。`MEDIA_GUIDE.md` 記錄正式資源、fallback、媒體依賴、動畫速度、授權與未完成的技能媒體掛點。

## Phase 8F.2E 正式美術版 GUI 排版修正

正式功能牌素材為 512×640 的 4:5 直式卡面。`bridge_game/gui/widgets/skill_card.py`
提供共用 `fit_skill_card_rect()`、`skill_card_rect()` 與文字排版流程；持有牌、三選一、圖鑑、詳細預覽、指定情境、自訂分配及公開獎勵均使用同一套比例、框架、名稱與星星 Renderer。卡框使用 contain，不再以 cover 裁切角落；按鈕背景使用 nine-slice 保留正式裝飾邊角。

牌桌左上角分行顯示輪次、墩次、合約、莊家、王牌、首引及隊伍分數；三選一卡牌避開上下玩家資訊。規則頁改為玩家導向繁體中文並支援內容捲動。WSL／WSLg 的原生視窗標題可使用 `Bridge Game` fallback，遊戲畫面仍保留正式中文 Logo。驗收截圖位於 `artifacts/phase8f2e/`。

Phase 8F.2E 新增的共用卡片、按鈕、圖鑑、指定情境、自訂分配、規則頁及牌桌資訊回歸測試，已與既有 TCP／GUI 測試合併通過 `488 passed、0 failed、0 skipped`；本階段沒有修改 GameEngine、SkillEngine、計分或 TCP protocol。

## Phase 8F.2F GUI 細節排版修正

右上角公開獎勵與最近事件現在依獎勵牌實際底部及字型行高排列，最近事件只保留兩筆並以單行省略，避免與功能牌或遊戲選單重疊。叫牌區改用較大的 Compact Button，1–7、花色、NT、合約及確認／Pass 均在右下角直接排列；Compact Button 使用獨立文字安全區，不會把單字數字誤截成省略號。叫牌規則、Server 驗證、Action API 與自動 SKIP 流程不變。

共用 `Button` 提供 `decorative`、`standard`、`compact` 三種 presentation style：主選單使用正式裝飾素材，房間／設定／遊戲選單使用簡潔向量按鈕，叫牌及小型參數控制使用 Compact Button。裝飾素材只在大型按鈕使用，透明圓角外側不再繪製全尺寸黑色陰影；主選單房間操作與單人練習間距也已重新平衡。完整驗收為 `493 passed、0 failed、0 skipped`，截圖位於 `artifacts/phase8f2f/`。

## Phase 8F.4 功能牌視覺回饋與操作引導

Phase 8F.4 擴充既有 `SkillFeedback` 與 `TableScene`，由授權
`PlayerView` 產生技能階段、玩家可讀操作提示、合法牌引導、ROOM 選牌進度、
等待其他玩家進度及持續狀態 badge。短暫事件通知與必要操作提示分離；
`Normal`／`Fast`／`Off` 三種動畫模式都保留必要提示、結果通知與授權狀態。

技能事件現在可由牌桌右上角的「技能紀錄」入口重新查看，並區分公開事件與
本玩家收到的私人事件。已授權的公開技能事件會使用 Registry 動態產生短暫
功能牌牌面演出；秘密 trap 部署、Flash 真實牌面與 opaque token 不會被演出
推導或公開。所有 25 張技能都有 presentation contract，但不新增技能規則、
Action、TCP 欄位或第二套遊戲狀態。

Phase 8F.4 fixture 預覽與驗收標記位於 [`artifacts/phase8f4/`](../artifacts/phase8f4/)。
其中 `fixture_*.png` 是離線授權 View 預覽；若有 `tcp_*.png`，才代表真正
TCP PlayerView 驅動的截圖。跨電腦 LAN、Reconnect、技能專屬影片／語音／音效
仍不在本階段。

## Phase 8F.4.1 GUI 操作與叫牌資訊修正

功能牌紀錄與叫牌紀錄共用同一套 modal 關閉與遮罩事件路徑，支援右上角 `×`、
再次點擊入口、modal 外空白區域及 `Esc`；`Esc` 會先關閉桌面紀錄，不會直接開啟
遊戲選單，且 modal 開啟時不會把滑鼠事件穿透到手牌或功能牌。

Bidding 期間左上角顯示授權 `PlayerView.bidding_history` 的目前最高叫牌、叫牌者及
目前行動玩家；四位玩家標籤顯示各自最近一次叫牌，右上角提供非永久占位的完整
「叫牌紀錄」視窗。`Pass` 保留在歷史中但不覆蓋最高叫牌；正式合約成立後仍切回
既有合約、莊家及王牌資訊。為讓右下角按鈕能標示不可用的階級／花色，
`PlayerView` 增加最小公開 `legal_bids` 投影；它由 Server 產生，GUI 不自行判定叫牌。

本階段驗收圖位於 [`artifacts/phase8f41/`](../artifacts/phase8f41/)，並以 README
區分 fixture View 與真正 TCP View 來源。

## 執行測試

```bash
python3 -m pytest -q
```

測試使用 `pytest`。實際套件版本以目前 Python 環境為準；`requirements.txt` 是依賴版本宣告，不會在執行遊戲時自動安裝套件。

## Phase 8H Release Readiness

Phase 8H.1 已完成 GUI/TCP acceptance stability 修正。歷史五個偶發案例已
連續 20/20 組通過；完整 pytest 在最終工作樹連續兩次均為 `506 passed,
0 failed`（444.06 秒、447.49 秒）。修正只涉及 acceptance driver 的
request-aware 同步、有限 monotonic frame budget、dirty-frame rendering、
實際動畫 delta 與拒絕後等待下一個授權 View；沒有修改遊戲規則、技能效果、
TCP protocol、Server authority 或 PlayerView 隱私邊界。

最初失敗的矩陣案例是在第一輪 bidding、revision 15 等待錯誤的測試側
pending；長流程案例則因 `TableScene.draw()` 每幀重畫整桌，在測試 deadline
前由大量 Pygame blit／技能卡字型繪製消耗時間。現在正式 GUI/TCP focused
suite 為 67 passed，無技能 TCP stress 5/5、技能 TCP stress 5/5，詳情與
完整診斷見 [`RELEASE_READINESS.md`](../RELEASE_READINESS.md)。

Windows EXE 與 macOS APP 尚未在本 WSL checkout 製作；跨電腦 LAN/Tailscale、
Windows/macOS 實機 SDL／音效／字型／MP4 驗證仍待原生 runner 或實機。Phase
9A.2–9A.4 的 native 打包設定、Actions 操作與玩家下載說明見
[`WINDOWS_BUILD_GUIDE.md`](../WINDOWS_BUILD_GUIDE.md)、[`MACOS_BUILD_GUIDE.md`](../MACOS_BUILD_GUIDE.md)、
[`GITHUB_ACTIONS_GUIDE.md`](../GITHUB_ACTIONS_GUIDE.md) 與
[`CROSS_PLATFORM_PLAY_GUIDE.md`](../CROSS_PLATFORM_PLAY_GUIDE.md)。

Windows EXE 尚未製作；未來打包應隨包帶上程式、`assets/`、manifest、已授權
字型與可選 media fallback，使玩家不需要 WSL、手動 Python、pip、Terminal 或
手動搬移素材。25 張技能專屬動畫、技能音效、角色語音、動漫影片及額外美術
仍依決策暫停；既有背景音樂、基本音效、通用動畫與操作引導保留。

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
- `bridge_game/network/diagnostics.py`：IPv4／hostname endpoint 驗證、玩家可理解的
  TCP 連線錯誤分類，以及不保證可達性的本機介面地址候選。
- `bridge_game/testing/bot_policy.py`：只讀 PlayerView 的可重現 Bot Policy 及未來情境測試用 Scripted Policy。
- `bridge_game/testing/bot_client.py`：沿用 `NetworkClient` 的開發用 Bot Client 與執行結果紀錄。
- `bridge_game/testing/simulation.py`：三 Bot 外接模式、四 Bot 自動遊戲與多場 Stress Test CLI。
- `bridge_game/testing/scenarios.py`：受信任的 Phase 6A/6B/7A-1/7A-2/7B-1 指定技能情境與真人加三 Bot 啟動工具。
- `bridge_game/gui/`：Phase 8A–8D 牌桌、PlayerView adapter、滑鼠操作與動畫元件，Phase 8E 的 `SceneManager`／主選單／房間／Lobby／設定／圖鑑／規則／結果 Scene，以及 Phase 8F.1–8F.3 的 AssetManager、VideoPlayer、AudioManager、正式素材掛點與 fallback。
- `assets/`：由 `manifest.json` 管理的背景、普通牌、功能牌、牌背、按鈕、icon、avatar、effect、font 與 audio 資源目錄；缺少非必要素材時保留 vector／靜態 fallback。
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

## Phase 8G.2–8G.3 私人網路準備

房主仍可由正式主選單建立 `0.0.0.0` LAN 房間；Lobby 現在會將可取得的本機
IPv4 候選標示為區域網路、Tailscale、WSL 或需要確認的虛擬介面。這些標示是
操作提示，不是 discovery 或連線保證；`0.0.0.0` 不能當作 Client 目的地。
加入房間接受 IPv4 與合法 hostname，並在背景執行緒區分地址錯誤、DNS 失敗、
逾時、拒絕、不可達、房滿及房主關閉，不阻塞 Pygame 主迴圈。取消加入、關閉
房間及返回主選單會清理 socket、接收 thread、Server、Bot 與 pending join。

```bash
# 房主：正式 GUI 選「建立房間」；或使用既有 CLI Server
./.venv/bin/python -m bridge_game.network.server --host 0.0.0.0 --port 8765 --debug

# 其他玩家：使用房主確認過的 LAN 或私人 Tailscale 地址
./.venv/bin/python -m bridge_game.gui \
  --connect --host <HOST_IPV4_OR_HOSTNAME> --port 8765 --name Alice
```

跨電腦 Tailscale／WSL 的實際可達性仍未在本環境宣稱通過；Windows Tailscale、
WSL NAT 或 mirrored networking、Windows Firewall 及必要的管理員設定都由使用者
自行確認，專案不會自動修改。完整操作及後續真人驗收清單見
[`NETWORK_GUIDE.md`](../NETWORK_GUIDE.md)。本階段保留 25 種技能、GUI 無面板牌桌、
PlayerView 隱私隔離及既有 TCP protocol；未實作 Reconnect、房主轉移或公網部署。
本次工作樹整合前完整回歸基準為 `473 passed、0 failed、0 skipped`；另完成無技能及技能
四 Bot TCP Stress 各 10/10（各 40 輪、520 墩、0 timeout）。

## 開發規範

請先閱讀 `AGENTS.md`。目前 Phase 4A LAN bind 準備、Phase 4B 開發用 Bot／Stress Test、Phase 4C Network Terminal 四方形牌桌、Phase 5 功能牌共用架構、Phase 6A–7D 技能效果、Phase 8A–8E GUI 應用程式入口、Phase 8F.1–8F.4 GUI 與正式素材整合、Phase 8G.1–8G.3 網路安全邊界／端點診斷／私人網路操作準備，以及 Phase 9A.2–9A.4 的跨平台打包設定、Actions 與文件已完成。原生 Windows/macOS binary、簽章／公證、真正跨電腦 LAN 實測、身份驗證與重連仍未完成。不可把 Bot 當成正式 AI 或 Reconnect，也不要開始 Phase 9B/9C。
