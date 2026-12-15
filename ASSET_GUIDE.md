# Bridge Game 美術資源指南（Phase 8F.1.9）

本階段建立的是可替換的資源介面與暫定程式繪製樣式，不是最終美術風格。遊戲規則、技能資料、牌面合法性及秘密資訊仍由既有 Server／PlayerView 提供；圖片檔名不會決定任何遊戲規則。新版全畫面牌桌使用同一份 `TableLayout` 幾何，素材不得把玩家資訊或未授權牌面烘焙進背景。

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
│   ├── skills/skill_01.png ... skill_25.png
│   └── backs/{playing_back,skill_back}.png
├── frames/{ordinary_card,skill_card}.png
├── icons/{team_t0,team_t1,avatar.default, ...}.png
├── avatars/
├── effects/
├── fonts/
└── audio/{music,sfx}/
```

`manifest.json` 是資源名稱與檔案路徑的唯一呈現層對照表。程式透過 `bridge_game.gui.assets.AssetManager` 讀取，路徑以 manifest 所在位置為根，不依賴目前工作目錄。AssetManager 會快取原圖與指定尺寸版本；缺少或損壞檔案只記錄一次診斷，Renderer 會繼續使用程式繪製 fallback。

## 卡牌規格

目前邏輯畫布的普通手牌卡片約為 `70×88 px`（13 張會自適應重疊），中央牌約為 `54×64 px`，贏墩牌堆縮圖約為 `42×54 px`；三選一浮動卡會依視窗使用約 `270×236 px`。實際牌面素材建議使用 `512×640 px`、比例 `4:5`，並保留四周 8% 安全邊界。素材載入採等比例 contain，不會因視窗縮放拉伸圖案。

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

## 功能牌插圖

使用者只需放入：

```text
assets/cards/skills/skill_01.png
assets/cards/skills/skill_02.png
...
assets/cards/skills/skill_25.png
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

目前沒有新增第三方圖片、音樂或音效。使用者提供正式素材時，請一併記錄來源、作者、授權條件及是否允許重新發布。Phase 8F.2 再確認正式 Logo、背景、卡牌插圖與整體美術方向；Phase 8F.3 才處理正式音效與背景音樂。本階段只使用既有 vector／Tween fallback，不開始正式美術素材製作。
