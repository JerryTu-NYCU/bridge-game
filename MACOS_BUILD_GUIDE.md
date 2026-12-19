# macOS 原生打包指南

Phase 9A.3 使用 PyInstaller 在目標 macOS runner 上建立 `BridgeGame.app`。
Apple Silicon 與 Intel 是兩個獨立 bundle；本專案不把兩個 binary 合併後宣稱
Universal 2。WSL/Linux 不能產生 macOS APP。

## 原生建置

在對應架構的 macOS checkout 根目錄執行：

```bash
python3 -m venv .venv-macos
. .venv-macos/bin/activate
python -m pip install -r requirements.txt
python -m pip install -r packaging/macos/requirements-build.txt

# Apple Silicon
bash packaging/macos/build.sh --python "$(command -v python)" --arch arm64 --skip-install --clean

# Intel Mac
bash packaging/macos/build.sh --python "$(command -v python)" --arch x86_64 --skip-install --clean
```

輸出在 `packaging/macos/release/`：

```text
BridgeGame-v0.1.0-beta.1-macos-arm64.zip
BridgeGame-v0.1.0-beta.1-macos-arm64.zip.sha256
BridgeGame-v0.1.0-beta.1-macos-x86_64.zip
BridgeGame-v0.1.0-beta.1-macos-x86_64.zip.sha256
```

驗收必須從解壓縮後的 APP 執行：

```bash
bash packaging/macos/smoke_test.sh --zip packaging/macos/release/BridgeGame-v0.1.0-beta.1-macos-arm64.zip
```

smoke test 會驗證完整 manifest 資源、字型、MP4、音訊、授權文件、build
metadata、APP executable architecture，並以 SDL dummy video/audio 啟動主選單
產生 screenshot。這是 headless smoke test，不等同 Finder 雙擊或真人滑鼠驗收。

## App 內容與相容性

`.app` 內含正式 `assets/`、`BridgeGame` runtime、`imageio-ffmpeg` 對應原生
wheel、Noto Sans CJK TC/OFL 授權、第三方 notices、繁中遊玩說明與
`BUILD_INFO.txt`。設定不寫入 bundle：macOS 使用
`~/Library/Application Support/BridgeGame/settings.json`，log 使用
`~/Library/Logs/BridgeGame/bridge_game.log`。

主選單建立房間、加入房間、單人練習與既有 TCP protocol 都與 Windows/Linux
共用。影片解碼或音訊初始化失敗時，仍使用現有靜態背景與安全忽略 fallback。

## 簽章與首次開啟

本階段沒有完成 Apple Developer ID signing，也沒有完成 Apple notarization。
未簽章或 ad-hoc signed 測試包都不能宣稱為 Apple 正式公證版本；ad-hoc signing
只代表測試用途的簽章，不等於 Developer ID。

可信來源的測試 ZIP 解壓後，若 Finder 以安全性提示阻止首次開啟，請在確認
來源與 checksum 後，使用 macOS 對該 APP 的「右鍵／Control-click → 開啟」，
並在系統提示中確認；也可依 [Apple 的安全開啟 App 指引](https://support.apple.com/en-us/102445)
在「Privacy & Security」使用 **Open Anyway**。不要關閉整個 Gatekeeper、不要
執行降低系統安全性的指令。
正式公開下載前仍應由發布者另行完成 Developer ID 與 notarization。

## 尚待真人驗證

原生 build/smoke、Finder 雙擊、Retina/視窗縮放、實際音效、MP4 視覺效果、
無 Python 電腦遊玩及 Windows/macOS 混合 TCP 遊戲，均須在對應實機或 GitHub
runner 之外的測試機另行記錄；本 WSL checkout 不宣稱已完成。
