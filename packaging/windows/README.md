# Windows 原生打包準備

這個目錄提供 Phase 9A 的 Windows x64 `PyInstaller --onedir --windowed`
設定。PyInstaller 不是 cross-compiler；必須在 Windows 原生 Python 執行
`build.ps1`。WSL 的 `.venv`、Linux wheel 與 Linux FFmpeg 不可搬到 Windows。

## 建置

在 Windows PowerShell，從專案根目錄執行：

```powershell
Set-ExecutionPolicy -Scope Process Bypass
PowerShell -ExecutionPolicy Bypass -File .\packaging\windows\build.ps1 -Clean
```

腳本會：

- 確認 Python 是 Windows x64，預設使用 `py -3.12`。
- 安裝只供 Windows 打包使用的 `requirements-build.txt`。
- 讀取目前 Git HEAD 及工作樹 dirty 狀態，寫入 `BUILD_INFO.txt`。
- 以 `BridgeGame.spec` 建立 `packaging\windows\dist\BridgeGame\BridgeGame.exe`。
- 收錄 `assets/`、選單影片、音訊、說明及 notices，但排除 `.git`、`.venv`、tests、artifacts 與 `art_import_v2`。
- 建立 `BridgeGame-v0.1.0-beta.1-windows-x64.zip` 與 `.sha256`。

若 Windows 沒有 Python 3.12：先從 python.org 安裝 64-bit Python 3.12，安裝時勾選 Python Launcher，重新開啟 PowerShell 後重跑。也可以指定：

```powershell
PowerShell -ExecutionPolicy Bypass -File .\packaging\windows\build.ps1 -Python 'C:\Path\To\python.exe'
```

`-SkipInstall` 只適合已經以同一個 Windows Python 安裝完成 build dependencies 的環境。

## Smoke test

建置完成後執行：

```powershell
PowerShell -ExecutionPolicy Bypass -File .\packaging\windows\smoke_test.ps1
```

測試會從另一個 temporary working directory 啟動 EXE、檢查正式資源與說明文件，並以 `--menu --headless --screenshot` 驗證主選單能啟動。這不是完整 Windows GUI、音效、MP4、多人或跨電腦驗收；那些結果必須另行記錄。

發布包會包含 `LICENSES/pygame-LGPL.txt`（從選定的 Windows Pygame wheel
複製）及 `LICENSES/imageio-ffmpeg-BSD-2-Clause.txt`。

## 字型與已知前置條件

- `assets/fonts/NotoSansCJKtc-Regular.otf` 與 `assets/fonts/OFL-1.1.txt` 已隨正式資產收錄。來源是官方 `notofonts/noto-cjk`，授權為 SIL Open Font License 1.1。`FontBook` 在 bundle 內優先使用此字型，失敗時才使用系統 fallback。
- `imageio-ffmpeg` 會由 Windows wheel 提供 Windows 對應 FFmpeg binary；不要把 WSL wheel 複製進 bundle。
- `packaging/common/runtime_validate.py` 會依 `assets/manifest.json` 展開完整正式資源清單，Windows 與 macOS 共用同一個 frozen bundle validator。

macOS 原生 bundle 與 workflow 請見專案根目錄的 `MACOS_BUILD_GUIDE.md`、
`GITHUB_ACTIONS_GUIDE.md` 及 `CROSS_PLATFORM_PLAY_GUIDE.md`。
- Windows Firewall 可能詢問私人網路權限。遊戲不會自動修改防火牆、路由器或 Tailscale。
- Tailscale 是使用者自行安裝、登入及授權的獨立工具，不會打包進遊戲。
- 本工作區無法操作 Windows 原生 Python/PyInstaller，因此目前沒有 EXE、ZIP、大小、checksum 或 Windows smoke-test 結果可宣稱。
