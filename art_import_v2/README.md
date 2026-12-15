# 來橋一下｜Phase 8F.2 美術與音效資源包 v2

這是可供試裝的 AI 生成及程式繪製視覺與合成音訊資源；不是已整合或經遊戲執行驗證的版本。依 Phase 8F.1 舊版 ASSET_GUIDE.md 檔名及尺寸建立相容候選檔案，最新本機 Renderer、manifest 與 Phase 8F.1.12 之後的實際尺寸，仍應由 Codex 檢查。現有 473 項測試為整合前基準。

## 預覽

- `previews/asset_overview.jpg`：整體美術設計。
- `previews/menu_mockup.jpg`：主選單排版示意，不是可互動的程式。保留遊戲規則等既有功能的入口，實際按鈕清單與位置由 Codex 依現有主選單安排。
- `previews/skill_cards_all.jpg`：25 種功能牌，未在牌面印刷 ID、標題、效果說明或其他文字。

## 檔案清單

| 資源 | 路徑（相對於 assets/） | 規格 |
|---|---|---|
| Logo | `logo.png` | 880×168 透明 PNG，青藍色「橋」；楷書風格字形 |
| 主選單靜態背景 | `backgrounds/menu.png` | 1920×1080 冷色系，河面視角、具深度的 3D 石拱橋 |
| 主選單動態背景 | `backgrounds/menu_loop.mp4` | 1280×720，24fps，8 秒，H.264，無音軌，週期性河水波紋 |
| 牌桌 | `backgrounds/table.png` | 1920×1080，深綠細緻 felt，無文字／無面板 |
| 普通牌面 | `cards/playing/card_{rank}_{suit}.png` | 52 個 512×640 PNG，保留原本白底、角落點數及花色風格 |
| 普通牌背 | `cards/backs/playing_back.png` | 512×640 紅白格紋 |
| 普通牌框 | `frames/ordinary_card.png` | 512×640 透明框線；若已用完整牌面，避免重複描邊 |
| 功能牌空白框 | `frames/skill_card_gold.png`、`skill_card_silver.png` | 512×640，黑色、金／銀條紋，無文字 |
| 功能牌完整牌面 | `cards/skill_faces/skill_01.png`–`skill_25.png` | 512×640、暫定金／銀分類、僅名稱及實際強度星數 |
| 功能牌背 | `cards/backs/skill_back_gold.png`、`skill_back_silver.png` | 512×640，與對應框一致，NYCU AOOP |
| 中性功能牌背 | `cards/backs/skill_back_neutral.png` | 不顯示秘密類別，NYCU AOOP |
| 相容預設資源 | `frames/skill_card.png`、`cards/backs/skill_back.png` | 空白金框、中性背；不得藉預設圖洩漏類別 |
| 選單按鈕 | `ui/buttons/menu_{normal,hover,pressed,disabled}.png` | 512×104，四態，透明圓角，文字由程式繪製 |
| 玩家頭像 | `avatars/player_1.png`–`player_4.png`、`default.png` | 256×256，透明，四種低彩度圖形頭像 |
| 隊伍圖示 | `icons/team_t0.png`、`team_t1.png` | 128×128，酒紅菱形盾／深藍箭形盾，形狀與色彩皆可區分 |
| 勝負標題 | `effects/victory_title.png`、`defeat_title.png` | 1024×320，透明，暖金／冷藍大字 |
| 勝負粒子光效 | `effects/victory_particles.png`、`defeat_particles.png` | 1280×720，透明疊加層 |
| 主選單音樂 | `audio/music/menu_ambient.ogg` | 原創合成、柔和電鋼琴／和聲，約24秒循環 |
| 牌局音樂 | `audio/music/table_ambient.ogg` | 原創合成、輕節奏，約22.33秒循環 |
| 按鈕音效 | `audio/sfx/button_click.wav` | 0.105秒，44.1kHz PCM |
| 出牌音效 | `audio/sfx/card_play.wav` | 0.19秒，44.1kHz PCM |
| 收牌音效 | `audio/sfx/trick_collect.wav` | 0.34秒，44.1kHz PCM |

`asset_mapping_reference.json` 是新資源對應參考，**不是可直接取代原本 manifest.json 的設定檔**。`animation_reference.json` 為結算與主選單動畫的建議參數，不代表現有程式已支援。此包不含任何字型檔、外部原作動漫素材、原作音訊或第三方錄音。

## 視覺決策（待使用者確認）

- Logo 以青藍色「橋」搭配其餘米白字、楷書風格。
- 主選單採冷色系具立體透視的生成式石拱橋，橋位於右方、左方留暗色按鈕空間。動態版只移動水面；八秒循環，靜態版可作 fallback。
- 功能牌不放角色插圖，藉留白、黑色漆面、金屬斜紋與小型幾何裝飾保留高級感。角色圖像之後可用於圖鑑或技能發動演出，不要硬塞到普通持有卡面。
- 暫定 01–13 黑金、14–25 黑銀，對應公開技能／陷阱類型，而非技能強度。未經使用者確認前可調整。**隱藏技能類別仍屬授權資料；對手或其他未授權觀看者一律使用中性背面，不能透過金銀顏色推知秘密技能。** 即使圖鑑知道類別，也不得從未公開持有牌的外觀推導類別。
- 技能名稱沿用已實作的七張改名，尚未確認的名稱維持原本名稱。13 號三張實體共享同一種美術。實際名稱、強度、ID 以最新版 Skill Registry 為唯一權威。

## Codex 整合建議

1. 在本機專案建立 Git checkpoint（自行檢查 staging 內容），解壓此包到獨立 staging 目錄，例如 `art_import_v2/`；不要整包直接覆蓋目前 `assets/`。先檢查實際 manifest 格式、檔名、最新 TableLayout、Renderer、AssetManager、音訊與視窗縮放。
2. 先整合靜態 Logo、背景、牌面、牌背、頭像、隊伍圖示與選單按鈕。主選單可採左側排列，但必須保留現有 Host、Join、Lobby、練習、圖鑑、規則、設定、退出等全部功能。牌桌維持單一 felt、左上角純文字資訊、右上公開資訊、右下操作、中央不遮擋牌。
3. 功能牌的 `skill_faces` 是完整牌面候選，不是舊版 `cards/skills/skill_XX.png` 插圖槽。不要把完整卡面塞進 384×384 插圖區。建議正式 Renderer 使用 `frames/skill_card_gold.png` 或銀框，加上依 Skill Registry 動態繪製的名稱及實際星數；或使用完整牌面且禁止重複疊字。卡面無 ID、無「強度」等開頭、無規則文字；Tooltip／圖鑑／參數視窗保留完整說明與合法性。名稱或強度更改時以 Registry 為準。
4. 普通牌面已包含花色與點數，Renderer 不應再畫一次；合法、選取、Hover、可讀性提示仍由程式疊加。Flash 仍使用白牌與 opaque token，絕不能用實際牌面或可推導映射。所有技能牌及普通牌可操作範圍仍來自實際 TableLayout。
5. MP4 不可假設 Pygame 會原生播放；正式媒體階段選擇支援的解碼方案（例如 PyAV／其他適當方案），逐幀解碼、非阻塞、循環、離開主選單時清理。沒有播放器時載入 `menu.png`。背景動畫不應干擾點擊、縮放或 TCP。結果演出可重用既有 Tween，淡入標題及粒子；Off 模式直接顯示正式結果。勝負以 Server 為準，不自行計分；平手維持中性結算。
6. 正式音效階段：OGG 音樂循環、WAV 音效非阻塞播放，預設音樂音量較低，音效與語音分開控制，切換 Scene 不重複疊加音樂。缺音訊或沒有音效裝置時仍可遊玩。音樂原始合成音色偏簡潔，實際聽感由使用者確認。
7. 技能專屬動漫片段、技能音效、角色語音本次不含，待使用者提供合法可用來源及對應 Skill ID。不要自行下載。
8. 保留 473 項既有測試驗證語意，新增資源載入、fallback、文字可讀性、隱私、事件去重、縮放、正常／快速／關閉動畫的回歸。先使用預覽及指定技能情境試裝；真正跨網路與 Windows 打包仍是後續階段。不要宣稱僅有 PNG／MP4／OGG 就已完成遊戲整合。

## 授權／來源

本包新版主畫面背景為 AI 生成圖像，河水動畫為程式化局部波紋；其餘卡框、圖示、頭像、文字圖形、合成音樂及音效為程式繪製／合成，不含原版動漫圖像或錄音。文字渲染使用環境已安裝的楷書與 Noto CJK、DejaVu 字型，僅輸出圖像，不附字型檔。動漫及其他原版素材的授權需另外處理。

## V2 新增與取代

- `assets/backgrounds/menu.png` 已換成新版立體石橋圖；`menu_loop.mp4` 已由同一張新圖重製，8 秒週期波紋只作用於前景水面，非真正流體模擬。
- `previews/deal_preview.mp4`、`deal_preview_mid.jpg`：使用現有牌桌及紅白牌背製作的快速四向發牌示意，從中央依序飛往四家，下方手牌逐張排列，約 1.7 秒完成、全片約 2.73 秒。這是離線示意，不能當遊戲 UI 影片或真實 TCP 驗證。正式遊戲由 Pygame Tween 依實際 TableLayout、PlayerView、座位及發牌事件呈現；不可把影片蓋在牌桌上。
- `animation_reference.json` 新增 deal 建議設定；`asset_mapping_reference.json` 仍僅供參考。其餘 V1 正式素材保留，不附舊橋背景。
- 最新專案仍需由 Codex 檢查 manifest、Renderer、實際資源尺寸以及遊戲內呈現。


## V2.1 河水動畫更新
僅替換 menu_loop.mp4，水面波紋與反光振幅加大，橋體與天空維持靜止。格式、路徑、8 秒循環與 24 FPS 不變。
