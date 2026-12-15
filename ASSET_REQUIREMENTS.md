# Bridge Game 美術資源需求表（Phase 8F.2B–8F.3B、8F.2E–8F.2F）

以下是依目前實際 Renderer、1280×720 邏輯畫布及 AssetManager manifest 整理的需求。所有項目均為呈現層資源；沒有任何圖片會新增技能效果或改變合法性。

| 類別 | 檔案／模式 | 目錄 | 建議尺寸／比例 | 透明 | 數量 | 必要性 | Phase 8F.2E 狀態 |
|---|---|---|---|---|---:|---|---|
| Logo | `logo.png` | `assets/` | 880×168，約 5.24:1 | 是 | 1 | 推薦 | 缺少時使用文字標題 |
| 主選單背景 | `menu.png` | `assets/backgrounds/` | 1920×1080，16:9 | 否 | 1 | 可選 | 缺少時使用深色 fallback |
| 牌桌背景 | `table.png` | `assets/backgrounds/` | 1920×1080，16:9 | 否 | 1 | 可選 | 缺少時使用深綠牌桌 |
| 普通牌面 | `card_{rank}_{suit}.png` | `assets/cards/playing/` | 512×640，4:5 | 建議 | 52 或共用模板 | 可選 | 程式模板已存在；桌面手牌約 70×88 |
| 普通牌背 | `playing_back.png` | `assets/cards/backs/` | 512×640，4:5 | 可選 | 1 | 可選 | 程式牌背已存在 |
| 功能牌完整牌面參考 | `skill_01.png`–`skill_25.png` | `assets/cards/skill_faces/` | 512×640，4:5 | 是 | 25 | 已提供 | 以 Registry 名稱／強度為正式資料 |
| 功能牌空白框 | `skill_card_gold/silver/neutral.png` | `assets/frames/` | 512×640，4:5 | 是 | 3 | 已提供 | Renderer 動態繪製名稱／星數 |
| 功能牌背 | `skill_back_gold/silver/neutral.png` | `assets/cards/backs/` | 512×640，4:5 | 可選 | 3 | 已提供 | 未授權持有牌只用 neutral |
| 普通牌框 | `ordinary_card.png` | `assets/frames/` | 512×640，4:5 | 是 | 1 | 可選 | Renderer 邊框 fallback |
| 功能牌框 | `skill_card.png` | `assets/frames/` | 512×640，4:5 | 是 | 1 | 可選 | Renderer 框架 fallback |
| 預設頭像 | `default.png` | `assets/avatars/` | 256×256，1:1 | 是 | 1 | 可選 | 姓名首字母 fallback |
| 玩家頭像 | `player_1.png`–`player_4.png` | `assets/avatars/` | 256×256，1:1 | 是 | 4 | 可選 | 尚未載入正式頭像 |
| 隊伍圖示 | `team_t0.png`、`team_t1.png` | `assets/icons/` | 128×128，1:1 | 是 | 2 | 推薦 | 文字隊伍名稱保留 |
| UI 圖示 | 返回／確認／警告等 | `assets/icons/` | 128×128，1:1 | 是 | 依需求 | 可選 | 文字按鈕 fallback |
| 贏墩牌堆縮圖 | `playing_back.png`／普通牌面 | `assets/cards/backs/`、`assets/cards/playing/` | 約 42×54 顯示，4:5 | 可選 | 1 背面／既有牌面 | 可選 | `TrickCollectionMotion` 與牌堆 fallback |
| 特效 | `flash.png`、`trick_win.png` 等 | `assets/effects/` | 512×512，1:1 | 是 | 依需求 | 可選 | 現有向量／Tween 動畫 |
| 字型 | Noto CJK 或合法替代 | `assets/fonts/` | 依字型格式 | 否 | 1+ | 推薦 | 系統 Noto CJK fallback |
| 主選單／牌局背景音樂 | `menu_ambient.ogg`、`table_ambient.ogg` | `assets/audio/music/` | OGG，循環 | 否 | 2 | 已提供 | AudioManager，可缺省 fallback |
| 基礎音效 | `button_click/card_play/trick_collect.wav` | `assets/audio/sfx/` | WAV，44.1kHz | 否 | 3 | 已提供 | 事件去重與音量控制 |
| 主選單影片 | `menu_loop.mp4` | `assets/backgrounds/` | 1280×720、24 FPS、8 秒 H.264 | 否 | 1 | 已提供 | imageio-ffmpeg；menu.png fallback |

第 13 號只需要一張 `skill_13.png`；三張實體卡的 instance ID 不由圖片處理。若不製作 52 張完整牌面，也可以只提供框架與花色素材，讓程式保留目前的牌面文字模板。Phase 8F.1.12 的正式背景仍應涵蓋全畫布，不切出固定資訊或一般操作 Block；中央十字牌、四個玩家錨點、四個贏墩牌堆、下方 70×88 普通牌帶、右下功能牌帶及右下操作文字／小型按鈕區都必須保留低對比安全區。素材不得預先繪製任何固定姓名、卡牌、按鈕或私人資訊。Phase 8F.2E 已驗證同一套 4:5 牌卡幾何可重用於持有牌、三選一、圖鑑、指定情境及自訂分配；程式不把完整技能參考牌面放進舊版寬橫插圖槽。
