# Bridge Game 美術資源需求表（Phase 8F.1）

以下是依目前實際 Renderer、1280×720 邏輯畫布及 AssetManager manifest 整理的需求。所有項目均為呈現層資源；沒有任何圖片會新增技能效果或改變合法性。

| 類別 | 檔案／模式 | 目錄 | 建議尺寸／比例 | 透明 | 數量 | 必要性 | Phase 8F.1 狀態 |
|---|---|---|---|---|---:|---|---|
| Logo | `logo.png` | `assets/` | 880×168，約 5.24:1 | 是 | 1 | 推薦 | 缺少時使用文字標題 |
| 主選單背景 | `menu.png` | `assets/backgrounds/` | 1920×1080，16:9 | 否 | 1 | 可選 | 缺少時使用深色 fallback |
| 牌桌背景 | `table.png` | `assets/backgrounds/` | 1920×1080，16:9 | 否 | 1 | 可選 | 缺少時使用深綠牌桌 |
| 普通牌面 | `card_{rank}_{suit}.png` | `assets/cards/playing/` | 512×640，4:5 | 建議 | 52 或共用模板 | 可選 | 程式模板已存在 |
| 普通牌背 | `playing_back.png` | `assets/cards/backs/` | 512×640，4:5 | 可選 | 1 | 可選 | 程式牌背已存在 |
| 功能牌插圖 | `skill_01.png`–`skill_25.png` | `assets/cards/skills/` | 384×384，1:1 | 是 | 25 | 推薦 | 通用幾何占位 |
| 功能牌背 | `skill_back.png` | `assets/cards/backs/` | 512×640，4:5 | 可選 | 1 | 可選 | 通用框架 fallback |
| 普通牌框 | `ordinary_card.png` | `assets/frames/` | 512×640，4:5 | 是 | 1 | 可選 | Renderer 邊框 fallback |
| 功能牌框 | `skill_card.png` | `assets/frames/` | 512×640，4:5 | 是 | 1 | 可選 | Renderer 框架 fallback |
| 預設頭像 | `default.png` | `assets/avatars/` | 256×256，1:1 | 是 | 1 | 可選 | 姓名首字母 fallback |
| 玩家頭像 | `player_1.png`–`player_4.png` | `assets/avatars/` | 256×256，1:1 | 是 | 4 | 可選 | 尚未載入正式頭像 |
| 隊伍圖示 | `team_t0.png`、`team_t1.png` | `assets/icons/` | 128×128，1:1 | 是 | 2 | 推薦 | 文字隊伍名稱保留 |
| UI 圖示 | 返回／確認／警告等 | `assets/icons/` | 128×128，1:1 | 是 | 依需求 | 可選 | 文字按鈕 fallback |
| 特效 | `flash.png`、`trick_win.png` 等 | `assets/effects/` | 512×512，1:1 | 是 | 依需求 | 可選 | 現有向量／Tween 動畫 |
| 字型 | Noto CJK 或合法替代 | `assets/fonts/` | 依字型格式 | 否 | 1+ | 推薦 | 系統 Noto CJK fallback |
| 背景音樂 | 未定檔名 | `assets/audio/music/` | 依格式 | 否 | 0+ | Phase 8F.3 | 尚未開始 |
| 音效 | 未定檔名 | `assets/audio/sfx/` | 依格式 | 否 | 0+ | Phase 8F.3 | 尚未開始 |

第 13 號只需要一張 `skill_13.png`；三張實體卡的 instance ID 不由圖片處理。若不製作 52 張完整牌面，也可以只提供框架與花色素材，讓程式保留目前的牌面文字模板。
