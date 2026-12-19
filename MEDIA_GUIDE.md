# 《來橋一下》媒體整合指南

本階段整合的是使用者提供的正式呈現素材與可替換媒體掛點。媒體層只讀
Server 授權的 `PlayerView`、事件與最終結果，不建立遊戲狀態，也不改變
規則、計分、Action API 或 TCP protocol。

## 正式資源

正式執行時只使用 repository 內的 `assets/`，由
`assets/manifest.json` 解析；`art_import_v2/` 是匯入來源與參考資料，不是
runtime dependency。

- `logo.png`：主選單 Logo；視窗標題為「來橋一下」。
- `backgrounds/menu.png`：影片不可用時的靜態主選單背景。
- `backgrounds/menu_loop.mp4`：1280×720、24 FPS、8 秒、H.264、無音軌，主選單循環影片。
- `backgrounds/table.png`：正式深綠牌桌背景。
- `cards/playing/`：52 張完整普通牌面；Renderer 不重畫牌面文字。
- `cards/backs/playing_back.png`：發牌、隱藏普通牌與未授權牌堆使用的牌背。
- `frames/skill_card_gold.png`、`skill_card_silver.png`、`skill_card_neutral.png`：功能牌框。
- `cards/backs/skill_back_neutral.png`：未授權技能牌一律使用中性牌背；金銀牌背只保留給正式授權呈現。
- `avatars/`、`icons/team_t0.png`、`icons/team_t1.png`：固定 Player ID 頭像與目前 Team ID 圖示。
- `effects/victory_*`、`effects/defeat_*`：非阻塞最終結算演出。
- `audio/music/*.ogg`、`audio/sfx/*.wav`：主選單／牌局音樂與基礎音效。

技能名稱與強度永遠來自 Skill Registry；正式技能牌面只繪製動態名稱與星數，
不使用圖片文字覆蓋規則資料，也不把完整卡面塞進舊版插圖槽。01–13 暫用黑金、
14–25 暫用黑銀是 presentation mapping，不是遊戲規則。

## 播放與 fallback

`bridge_game.gui.media.VideoPlayer` 以主迴圈 delta time 逐幀解碼，不建立
影片全幀快取。優先使用 `imageio-ffmpeg` 的平台 wheel（內含可攜式 FFmpeg），
也保留注入 PyAV decoder 的擴充點。缺少 wheel、影片損壞或解碼失敗時，
`MainMenuScene` 立即使用 `backgrounds/menu.png`；音訊缺少檔案或 mixer 初始化
失敗時 `AudioManager` 將請求安全忽略，遊戲仍可操作。

離開主選單會關閉影片 generator／container；關閉 GUI 會清理影片、音效 cache、
music channel 與 mixer。Scene 音樂以 stable key 去重，PlayerView 重繪不會重播；
button/card/trick 音效由事件觸發並有最短間隔，避免 52 張發牌造成爆音。

## 動畫

發牌動畫不播放 `previews/deal_preview.mp4`。`TableScene` 收到授權的
`ROUND_STARTED`、`SKILL_SELECTION_FINISHED` 或 `CARDS_REDEALT` 後，以
`CardMotion` 從中央牌堆向本機相對 top/right/bottom/left 位置發送牌背。發牌事件
以事件類型與輪次去重，Scenario 中途開局不偽造 52 張牌。動畫只是 presentation；
Server 可以繼續推進，GUI 不延遲發牌、不改 RNG、不新增牌、不透露對手牌面。

速度由 `normal`、`fast`、`off` 控制；`off` 直接顯示授權 View。結算演出只依
`final_result.winning_team_id` 與目前 Player ID 的 Team ID 判定勝敗；平手不使用
勝利／失敗素材，並保留正式分數與按鈕。

## 未來媒體掛點

本階段不含技能專屬 MP4、PNG sequence、技能 SFX 或角色語音。未來可依
`audio.skill:{skill_number}` 和技能／事件映射加入 `assets/audio/skills/`，
或在 media manager 增加影片／序列播放器；不得由 Renderer 讀取完整 GameState，
也不得自行下載或生成第三方動漫素材。任何新素材需先提供來源與授權說明。

Phase 8F.4 只建立 `skill_feedback.{number:02d}` 的未來素材掛點，暫時使用
Skill Registry 動態卡面與程式繪製提示，不搜尋或下載第三方素材。必要操作
提示、結果通知、技能紀錄與持續 badge 不依賴技能專屬媒體。

## 驗收與來源

```bash
./.venv/bin/python -m pytest -q
./.venv/bin/python -m compileall -q bridge_game tests
git diff --check
```

資源預覽與正式美術／媒體 Renderer 截圖存於 `artifacts/phase8f2_media/`；
Phase 8F.2E 的版面回歸截圖存於 `artifacts/phase8f2e/`；Phase 8F.2F 的
按鈕樣式、公開資訊與叫牌可讀性截圖存於 `artifacts/phase8f2f/`；Phase 8F.4
技能回饋、ROOM 操作引導與持續狀態預覽存於 `artifacts/phase8f4/`。本階段使用者
提供的 `art_import_v2` 包含 AI 生成背景、程式／合成卡牌與音訊；其 README 的
預覽圖片與 `deal_preview.mp4` 是參考，不被宣稱為正式遊戲畫面或 runtime 動畫。
