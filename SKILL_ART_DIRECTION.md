# 功能牌名稱與致敬方向

本文件只記錄玩家可見的正式名稱與美術方向，不是遊戲規則來源，也不包含
受著作權保護的圖片、角色素材或音效。技能的 ID、效果、強度、使用窗口、
參數、資訊權限與生命周期仍以程式 Registry 及 V4.1 規格為準。

## 已確認的正式名稱

| 編號 | 正式名稱 | 致敬方向 |
| --- | --- | --- |
| 01 | 世界 | JOJO：DIO／The World |
| 04 | 天堂製造 | JOJO：Pucci／Made in Heaven |
| 05 | ROOM | One Piece：Trafalgar Law |
| 06 | 六眼 | Jujutsu Kaisen：Gojo |
| 07 | 脫椅子 | Toyz 賭博事件迷因 |
| 08 | 斤眩封 | Toyz／金旋風迷因；名稱暫維持既有正式版本 |
| 09 | 月讀 | Naruto：Itachi |
| 10 | 怪到積德 | Detective Conan／Kaito Kid 方向；名稱暫維持既有正式版本 |
| 11 | 隱者之紫 | JOJO：Joseph |
| 12 | 誅伏賜死 | Jujutsu Kaisen：Higuruma |
| 15 | Flash | Valorant 的閃光技能方向 |
| 16 | 尚書大人可真機靈 | 《九品芝麻官》 |
| 17 | 光碟 DISC | JOJO：White Snake |
| 20 | 敗者食塵 | JOJO：Killer Queen |
| 21 | 別天神 | Naruto：Shisui |
| 22 | 黃金體驗鎮魂曲 | JOJO：Giorno |

## 暫定名稱

以下名稱本階段不擅自改動，待後續規格確認：

`02 讓我看看你多大`、`03 讓我看看你多小`、`07 脫椅子`、`08 斤眩封`、
`10 怪到積德`、`13 我想不到其他功能牌了`、`14 我說的蒜`、`18 預言家`、
`19 換我了啦`、`23 偶偶偶`、`24 奇奇奇`、`25 乾坤大挪移`。

其中 `08` 不改為「金旋風」、`10` 不改為「怪盜基德」、`18` 不改為「墓誌銘」。

## 實作約束

- 正式名稱唯一由 `bridge_game.skills.registry` 的 Registry 定義提供。
- 事件、Terminal、GUI、圖鑑及測試 fixture 使用技能編號查詢名稱，不以名稱判斷規則。
- 致敬只作為文字與未來原創視覺方向；本專案不下載或嵌入動漫、遊戲及真人事件的受保護素材。
