# 來橋一下

《來橋一下》是一款以 Python 製作的四人卡牌遊戲。遊戲結合橋牌的叫牌與吃墩玩法，並加入可選用的技能牌。透過 Pygame 主選單，可以和三位 Bot 進行單人練習。

![牌桌畫面](artifacts/phase8f13_14/normal.png)

## 特色

- 四人分兩隊，進行四輪叫牌、出牌與計分。
- 25 種技能，包含改變牌面資訊、出牌行為與計分的效果。
- Pygame 圖形介面支援滑鼠操作、動畫、音樂與技能圖鑑。
- 可關閉技能，或選擇指定技能情境練習。
- 另有 Terminal 遊戲入口與開發用 Bot 模擬。

## 快速開始

需要 Python 3.10 以上。

### Windows

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m bridge_game.gui
```

### macOS / Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m bridge_game.gui
```

在主選單選擇「單人練習」，設定是否使用技能牌後開始遊戲。若要使用共用 Terminal 版本，可執行 `python main.py`。

## 專案結構

| 路徑 | 用途 |
| --- | --- |
| `bridge_game/game/` | 遊戲流程、叫牌、出牌與計分 |
| `bridge_game/cards/`、`players/` | 牌、手牌、玩家與隊伍 |
| `bridge_game/skills/` | 技能定義、牌庫與效果 |
| `bridge_game/gui/`、`cli/` | 圖形介面與 Terminal 介面 |
| `bridge_game/network/` | 本機伺服器與用戶端 |
| `bridge_game/testing/` | 開發用 Bot、模擬與測試情境 |
| `assets/` | 圖像、音樂、音效與字型 |
| `tests/` | 自動化測試 |

遊戲規則由 `GameEngine` 管理。介面透過 Action API 提交操作，並使用各玩家的 `PlayerView` 顯示獲授權的資訊。

## 開發與測試

在虛擬環境中執行測試

```bash
python -m pytest
```

四位 Bot 的本機模擬

```bash
python -m bridge_game.testing.simulation --bots 4 --games 1 --seed 42 --skills
```

跨網路遊玩目前暫緩。現階段建議使用本機單人練習。

## 文件

- [遊戲與技能情境](SCENARIO_GUIDE.md)
- [素材指南](ASSET_GUIDE.md) 和 [媒體指南](MEDIA_GUIDE.md)
- [Windows 建置](WINDOWS_BUILD_GUIDE.md) 與 [macOS 建置](MACOS_BUILD_GUIDE.md)
- [跨平台遊玩指南](CROSS_PLATFORM_PLAY_GUIDE.md)
- [更新紀錄](CHANGELOG.md) 與 [舊版 README／開發歷程](docs/legacy-readme.md)
- [專案開發規範](AGENTS.md)
