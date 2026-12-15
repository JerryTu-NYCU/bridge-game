# Bridge Game Scenario Guide（Phase 8F.1.11）

本文件整理目前受信任的本機測試情境，以及正式 Pygame「單人練習」的進入方式。
情境只由本機 `GameServer` 建立；一般遠端 Client、LAN 房間及正式隨機遊戲不能注入手牌、技能持有人或進度。

## 從正式主選單開始

```bash
./.venv/bin/python -m bridge_game.gui
```

選「單人練習」後可選：

- 一般練習：正常隨機發牌、無功能牌。
- 功能牌練習：正常隨機發牌及完整三選一。
- 指定功能牌測試：由資料驅動列表選擇 25 張技能之一，再使用對應的既有 trusted scenario。
- 自訂功能牌練習：選擇 P1（真人）及 P2–P4（Bot）的第一輪候選牌；每位最多三張，13 號最多三張實體卡，其餘每張只有一張。

固定 Seed 可在設定頁輸入；留白會為本次練習產生一個隨機 Seed。Bot 速度沿用遊戲設定，動畫速度也沿用同一份本機設定。

## 25 張代表情境

| 技能 | 情境 | 測試重點 | 真人建議操作 |
| --- | --- | --- | --- |
| 01 世界 | `scenario_01` | 下一位叫牌者 Pass | 叫牌前使用技能，觀察下一位被迫 Pass |
| 02 讓我看看你多大 | `scenario_02` | 最大合法指定牌 | 指定目標並確認其被限制的牌 |
| 03 讓我看看你多小 | `scenario_03` | 最小合法指定牌 | 指定目標並確認最小牌限制 |
| 04 天堂製造 | `scenario_04` | 剩餘牌重洗 | 在出牌前使用並觀察手牌張數不變 |
| 05 ROOM | `scenario_05` | 四人秘密交換 | 選擇交換張數及牌，等待四人完成 |
| 06 六眼 | `scenario_06` | 公開目標普通牌 | 選擇目標查看公開資訊區 |
| 07 脫椅子 | `scenario_07` | 私人完整牌海 | 先完成牌局中的墩，再開啟牌海查看 |
| 08 斤眩封 | `scenario_08` | 額外加分及牌海權限 | 使用後查看自己的授權資訊及輪末分數 |
| 09 月讀 | `scenario_09` | 持續手牌亂序 | 使用後確認 Server 顯示順序改變 |
| 10 怪到積德 | `scenario_10` | 偷取未使用技能 | 選目標後確認取得的功能牌 |
| 11 隱者之紫 | `scenario_11` | 私人牌位置查詢 | 使用技能、選牌並只查看自己的查詢結果 |
| 12 誅伏賜死 | `scenario_12` | 決鬥及贏墩資格 | 選目標後依牌桌提示完成該墩 |
| 13 我想不到其他功能牌了 | `scenario_13` | 個人分數倍率 | 合約成立後在 POST_BIDDING 使用 |
| 14 我說的蒜 | `scenario_14` | 下一墩臨時王牌 | 選花色後觀察下一墩 |
| 15 Flash | `scenario_15` | 白牌及盲選 | 使用後只按合法白牌位置出牌 |
| 16 尚書大人可真機靈 | `scenario_16` | 座位及隊伍交換 | 選目標並觀察相對座位更新 |
| 17 光碟 DISC | `scenario_17` | 抵銷下一個技能 | 等待其他技能窗口並觀察抵銷事件 |
| 18 預言家 | `scenario_18` | 預測最終合約 | 發牌後、叫牌前輸入合法預測 |
| 19 換我了啦 | `scenario_19` | 連勝後首引轉移 | 依提示完成前置墩 |
| 20 敗者食塵 | `scenario_20` | 撤回及重新出牌 | 第一次出牌後選另一張合法牌 |
| 21 別天神 | `scenario_21` | 首引花色限制 | 指定花色後觀察下一墩首引 |
| 22 黃金體驗鎮魂曲 | `scenario_22` | 預測牌及贏墩資格 | 選目標及預測牌，完成該墩 |
| 23 偶偶偶 | `scenario_23` | 四張偶數牌倍率 | 讓下一墩形成四張偶數最終牌 |
| 24 奇奇奇 | `scenario_24` | 四張奇數牌倍率 | 讓下一墩形成四張奇數最終牌 |
| 25 乾坤大挪移 | `scenario_25` | 只交換座位 | 選目標並確認隊伍不交換 |

每個代表情境都使用正式 TCP `PLAYER_VIEW`、`ACTION_RESULT` 及 `EVENT`。Bot 仍只根據各自授權 View 行動；玩家選擇不同但合法的行動時，效果仍由正式 Engine 判定，不會由情境強制成功。

## 現有情境清單

既有 Scenario Registry 包含單卡、技能組合、失效、DISC、重出、Flash、預測、換位及倍率等情境。完整名稱可由：

```bash
./.venv/bin/python -c "from bridge_game.testing.scenarios import SCENARIOS; print('\\n'.join(SCENARIOS))"
```

目前主要群組如下：

- Phase 6A：`scenario_13`、`scenario_07`、`scenario_05`、`scenario_02`、`scenario_02_05`。
- Phase 7A：`scenario_01`、`scenario_03`、`scenario_08`、`scenario_10`、`scenario_11`、`scenario_04`、`scenario_06`、`scenario_09`。
- Phase 7B：`scenario_14`、`scenario_19`、`scenario_21`、`scenario_15`、`scenario_18`、`scenario_23`、`scenario_24`。
- Phase 7C：`scenario_12`、`scenario_22`、`scenario_25` 及其 `fallback`、`_20`、`_17`、`_16`、`_19`、`_final`、`_05`、`_24`、`_23` 組合。
- 綜合倍率：`scenario_18_13`、`scenario_23_24`、`scenario_all_multipliers`。

目前共 82 個 Registry ID：

`scenario_01`, `scenario_01_end`, `scenario_02`, `scenario_02_03`, `scenario_02_05`, `scenario_02_20`, `scenario_03`, `scenario_03_20`, `scenario_04`, `scenario_04_02`, `scenario_05`, `scenario_06`, `scenario_06_04`, `scenario_06_05`, `scenario_06_20`, `scenario_07`, `scenario_08`, `scenario_08_13`, `scenario_08_16`, `scenario_09`, `scenario_09_04`, `scenario_09_05`, `scenario_09_16`, `scenario_10`, `scenario_10_trap`, `scenario_11`, `scenario_12`, `scenario_12_14`, `scenario_12_17`, `scenario_12_22`, `scenario_12_23`, `scenario_12_fallback`, `scenario_13`, `scenario_14`, `scenario_14_02`, `scenario_14_19_21`, `scenario_14_21`, `scenario_14_nt`, `scenario_15`, `scenario_15_02`, `scenario_15_04`, `scenario_15_05`, `scenario_15_06`, `scenario_15_09`, `scenario_15_20`, `scenario_15_21`, `scenario_16`, `scenario_16_05`, `scenario_16_25`, `scenario_16_final`, `scenario_17`, `scenario_17_02`, `scenario_17_02_03`, `scenario_17_02_20`, `scenario_17_05`, `scenario_17_15`, `scenario_17_16_final`, `scenario_17_20`, `scenario_18`, `scenario_18_13`, `scenario_18_pass`, `scenario_19`, `scenario_19_16`, `scenario_19_21`, `scenario_20`, `scenario_20_target`, `scenario_21`, `scenario_21_05`, `scenario_22`, `scenario_22_17`, `scenario_22_20`, `scenario_22_24`, `scenario_23`, `scenario_23_20`, `scenario_23_24`, `scenario_24`, `scenario_25`, `scenario_25_05`, `scenario_25_16`, `scenario_25_19`, `scenario_25_final`, `scenario_all_multipliers`.

CLI 仍可用於診斷與四 Bot 回歸：

```bash
./.venv/bin/python -m bridge_game.gui --demo --skills --scenario scenario_11 --name Human --animation-speed off
./.venv/bin/python -m bridge_game.testing.scenarios --scenario scenario_15 --all-bots --seed 915
```

## 重新開始與擴充

牌桌 Escape 選單中的「重新開始目前情境」會關閉舊 Client、Server、Bot threads，再以相同 trusted 設定重新建立；「重新選擇測試情境」會回到設定頁。新的 GUI 情境只需：

1. 在 `SCENARIOS` 加入現有技能持有者配置。
2. 在 `configure_scenario()` 加入必要的合法手牌／前置狀態 factory。
3. 在 `ScenarioBotPolicy` 加入可重複的合法 Bot 行動。
4. 在 `bridge_game/gui/practice.py` 為需要的技能指定代表情境與操作說明。
5. 補上 Server/TCP/GUI 測試；不得在 Renderer 或 GUI 直接修改 GameState。

目前本階段不加入媒體播放、跨網路連線、Reconnect 或正式美術系統。
