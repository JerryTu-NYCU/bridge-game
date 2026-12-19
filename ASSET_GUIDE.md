# Bridge Game 美術資源指南（Phase 8F.2B–8F.3B、8F.2E–8F.2F、8F.4）

本階段將使用者提供的《來橋一下》資源接入既有 presentation layer。遊戲規則、技能資料、牌面合法性及秘密資訊仍由既有 Server／PlayerView 提供；圖片檔名不會決定任何遊戲規則。全畫面牌桌使用同一份 `TableLayout` 幾何，素材不得把玩家資訊或未授權牌面烘焙進背景。缺少非必要資源時仍使用 vector 或靜態 fallback。

## 資源目錄

```text
assets/
├── manifest.json
├── logo.png
├── backgrounds/
│   ├── menu.png
│   └── table.png
├── cards/
│   ├── playing/card_{rank}_{suit}.png
│   ├── skill_faces/skill_01.png ... skill_25.png
│   └── backs/{playing_back,skill_back}.png
├── frames/{ordinary_card,skill_card}.png
├── icons/{team_t0,team_t1,avatar.default, ...}.png
├── avatars/
├── effects/
├── fonts/
└── audio/{music,sfx}/
```

`manifest.json` 是資源名稱與檔案路徑的唯一呈現層對照表。程式透過 `bridge_game.gui.assets.AssetManager` 讀取，路徑以 manifest 所在位置為根，不依賴目前工作目錄。AssetManager 會快取原圖與指定尺寸版本；缺少或損壞檔案只記錄一次診斷，Renderer 會繼續使用程式繪製 fallback。影片由 `VideoPlayer` 使用可選 `imageio-ffmpeg` wheel 逐幀播放，失敗時使用 `backgrounds/menu.png`。

## 卡牌規格

目前邏輯畫布的普通手牌卡片約為 `70×88 px`（13 張會自適應重疊），中央牌約為 `54×64 px`，贏墩牌堆縮圖約為 `42×54 px`；三選一、圖鑑、指定情境及自訂分配都共用 4:5 直式功能牌幾何。實際牌面素材建議使用 `512×640 px`、比例 `4:5`，並保留四周 8% 安全邊界。素材載入採等比例 contain，不會因視窗縮放拉伸圖案。

普通牌面可選兩種方式：

1. 完整卡面：`cards/playing/card_A_hearts.png`。檔案包含牌面背景、點數與花色；合法、Hover、選取標記仍由 Renderer 疊加。
2. 未來可拆分的牌面模板：保留透明花色／圖案區，由程式保留點數與花色文字。Phase 8F.1 尚未要求製作 52 張正式圖片。

花色檔名使用小寫：`clubs`、`diamonds`、`hearts`、`spades`；點數使用 `2`–`10`、`J`、`Q`、`K`、`A`。

牌背建議 `512×640 px`、透明背景可選。普通牌背與功能牌背分開，不可使用牌背圖片傳遞秘密資訊。

Flash 白牌由 Server 授權的隱藏牌資料與 Renderer 顯示狀態控制，不載入真實牌面圖片，也不建立圖片與 token 的可推導映射。

## Phase 8F.1.9 無固定面板牌桌安全規格

`TableLayout` 的 1280×720 邏輯區域是一張完整 felt。`TABLE=(24,20,1232,680)` 是唯一主要牌桌背景；上方資訊只是直接印在桌面上的文字錨點，不是資訊面板。四個玩家錨點位於上／下／左／右，中央十字出牌區位於桌心，下方約 `HAND=(112,535,824,122)` 直接排列普通手牌，右下約 `SKILLS=(960,535,280,160)` 直接排列功能牌。`ACTION_PANEL` 只在叫牌、秘密交換、技能參數或錯誤時作暫時浮動控制，不應在背景或素材內預留永久操作欄。

背景 `backgrounds/table.png` 必須在整個 1280×720 安全區保留低對比空間；不要在背景內繪製姓名、分數、牌面、按鈕或事件。中央牌、普通牌、技能牌與四個牌堆周圍都要保留文字與 hover 邊界。

公開獎勵、最近事件及六眼公開牌以短文字、局部牌列或浮動通知放在桌面錨點；平時不繪製大型「公開資訊」區。遊戲選單入口是上方的小型按鈕，完整選單只在使用者點擊後開啟。技能通知約保留 3.8 秒，重要效果可同時以局部 pulse 提示；持續狀態（Flash、月讀、牌海權限、倍率等）由授權 PlayerView badge 維持，不依賴短動畫壽命。

贏墩牌堆只需要牌背、少量疊牌厚度及墩數視覺，不需要為 52 張牌建立專用素材。具有 Server 授權的 Client 才會收到已完成墩牌面並翻開牌堆；牌背圖片與資源名稱不可編碼任何玩家手牌或 Flash token。牌堆展開視窗仍使用普通牌面元件，並受同一個 PlayerView 權限控制。

新版 Layout 標記圖可由下列 headless 截圖產生；圖中區域是程式幾何與 fallback，不是最終美術稿：

```bash
./.venv/bin/python -m bridge_game.gui --preview normal --headless \
  --screenshot artifacts/phase8f19/layout-marked.png
```

## 正式功能牌框架與牌背

`cards/skill_faces/skill_01.png`–`skill_25.png` 是完整牌面參考；目前正式持有牌 Renderer 使用共用空白金／銀框與 Skill Registry 動態繪製名稱及星數，避免圖片文字與正式資料不一致。01–13 暫用金框、14–25 暫用銀框只屬於 presentation mapping。未授權技能資訊一律使用 `skill_back_neutral.png`，不得以金銀牌背洩漏秘密類別。

Phase 8F.2E 的共用 `skill_card_rect()`／`fit_skill_card_rect()` 會讓實際繪製範圍與點擊範圍保持相同 4:5 比例；卡框以 contain 顯示，名稱由 Registry 動態換行，星星依卡片寬度縮放。Phase 8F.2F 的 `Button` 分為 `decorative`、`standard`、`compact` 三種 style；只有大型主選單按鈕使用 nine-slice 素材，小型控制項使用向量背景與獨立文字安全區，避免大型裝飾被縮小後遮住字，並保留透明圓角外側。牌桌右上角資訊也依實際卡片底部與字型行高安排，不在固定同一座標堆疊文字。

Phase 8F.4 的技能回饋使用 `SkillFeedbackState` 及既有 `PlayerView` 欄位，
不要求新的技能圖片。公開／已授權事件可使用 `skill_feedback.01`–
`skill_feedback.25` 作為未來專屬演出掛點；目前 fallback 是 Registry 動態
功能牌與非阻塞文字／脈衝。任何未授權牌面、Flash token 或秘密 trap 參數都
不得透過素材或動畫推導。必要操作提示、技能紀錄與持續 badge 不依賴圖片存在。

## 功能牌插圖

使用者只需放入：

```text
assets/cards/skill_faces/skill_01.png
assets/cards/skill_faces/skill_02.png
...
assets/cards/skill_faces/skill_25.png
```

建議每張插圖 `384×384 px`、`1:1`、PNG、透明背景；主體放在中央 80% 安全區。插圖只佔共用功能牌模板的獨立插圖區，卡名、編號、強度、效果、使用時機與合法狀態仍由程式顯示。第 13 號三張實體卡共用 `skill_13.png`，instance ID 仍由遊戲資料分開管理。

不要把完整規則文字烘焙進插圖。未來修改技能描述時不需要重新繪製圖片。公開功能牌及秘密陷阱的框架／標記由 Renderer 依授權 PlayerView 決定。

## 背景、Logo、頭像與圖示

- `logo.png`：建議 `880×168 px`，透明 PNG，內容只包含 Logo；主選單會縮放到約 `220×42 px`。
- `backgrounds/menu.png`：建議 `1920×1080 px`，`16:9`，不透明；使用 cover 裁切。
- `backgrounds/table.png`：建議 `1920×1080 px`，`16:9`，中央及下方保留低對比區域，避免文字與牌面難以閱讀。
- `avatars/*.png`：建議 `256×256 px`，`1:1`，透明 PNG；目前缺少時使用姓名首字母圓形 fallback。
- `icons/*.png`：建議 `128×128 px`，`1:1`，透明 PNG；隊伍圖示、返回、確認、警告等可共用。
- `effects/*.png`：建議 `512×512 px`，透明 PNG；只作視覺效果，不得包含未授權牌面。

## 替換方式

1. 依上方檔名把 PNG 放入 `assets/` 對應資料夾。
2. 若使用不同檔名，修改 `assets/manifest.json` 的呈現層路徑，不修改遊戲規則或 Skill Registry。
3. 執行資源預覽：

   ```bash
   ./.venv/bin/python -m bridge_game.gui --asset-preview playing --screenshot /tmp/playing.png --headless
   ./.venv/bin/python -m bridge_game.gui --asset-preview skills --screenshot /tmp/skills.png --headless
   ./.venv/bin/python -m bridge_game.gui --asset-preview fallback --screenshot /tmp/fallback.png --headless
   ```

4. 確認普通牌仍可 Hover／選取、功能牌文字未被插圖遮住、牌桌與圖鑑顯示一致。

AssetManager 不使用目前工作目錄；Windows 打包時應將 `assets/` 與程式套件一起放入 distribution，或在建立 AssetManager 時注入打包後的資源根目錄。Phase 8F.1 不處理 Windows 打包本身。

## 授權與交付

本階段使用者提供的 AI 生成背景、程式／合成卡牌與音訊，來源及未來重新發布條件以 `art_import_v2/README.md` 為準；沒有自行下載動漫或第三方錄音。技能專屬影片、技能音效與角色語音仍待使用者提供並確認授權。正式音效與背景音樂已由 `AudioManager` 接入，缺少音訊裝置時仍使用安全 fallback。
