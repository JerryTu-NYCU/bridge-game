# GitHub Actions 跨平台打包指南

`.github/workflows/build-release.yml` 只接受 `workflow_dispatch`，不會因每次
push 自動消耗打包額度，也不會建立正式 GitHub Release。Workflow 會在原生
runner checkout 指定的 branch/tag/commit，安裝固定 runtime/build dependencies，
執行平台 regression、PyInstaller、manifest validation、frozen smoke test，
再上傳 ZIP 與 SHA-256 sidecar。

## 手動執行

1. commit/push 要打包的程式碼。
2. 開啟 GitHub repository 的 **Actions**。
3. 選擇 **Build cross-platform release artifacts**。
4. 點擊 **Run workflow**。
5. 在 `platform` 選 `windows`、`macos-arm64`、`macos-intel` 或 `all`。
6. 在 `ref` 輸入 branch、tag 或 commit SHA；預設是 `main`。
7. 等待對應 job 完成，再從 job 的 Artifacts 下載 ZIP 與 `.sha256`。

`all` 會並行建立三個平台；Intel job 是獨立且可選的。`fail-fast: false` 會讓
其他平台在單一平台失敗時仍繼續執行。Workflow 不使用 PAT、SSH key、付費
service、larger runner、billing 設定或 secrets。

## Runner 與費用邊界

目前 workflow 使用 GitHub 官方 standard labels：Windows x64 `windows-2025`、
Apple Silicon `macos-15`、Intel `macos-15-intel`。Runner labels 與架構應以
[GitHub-hosted runners 官方文件](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)
及 [runner-images 官方清單](https://github.com/actions/runner-images) 為準。

Public repository 的 standard runner 使用有 GitHub 規定的免費政策；Private
repository 會受帳戶方案、included minutes、macOS multiplier 與超額限制影響。
macOS runner 通常比 Linux/Windows 消耗更多計費分鐘，且 Artifact 也受 repository
保存期限與儲存額度限制。此 workflow 將 Artifact retention 設為 14 天，實際仍
受 repository 設定限制；Artifact 是測試下載物，不是永久 Release。

Artifact v4 為不可變 artifact，每個平台使用唯一名稱。使用前請查看帳戶方案與
當前 GitHub Actions billing/retention 政策，不要假設 Actions 無限免費。

## 版本與驗收

版本來自 `packaging/RELEASE_VERSION`，目前是 `v0.1.0-beta.1`。Build metadata
記錄版本、Git HEAD、平台、CPU 架構、Python、PyInstaller、UTC build time 與
dirty state。Workflow 只會上傳：

```text
BridgeGame-v0.1.0-beta.1-windows-x64.zip
BridgeGame-v0.1.0-beta.1-windows-x64.zip.sha256
BridgeGame-v0.1.0-beta.1-macos-arm64.zip
BridgeGame-v0.1.0-beta.1-macos-arm64.zip.sha256
BridgeGame-v0.1.0-beta.1-macos-x86_64.zip
BridgeGame-v0.1.0-beta.1-macos-x86_64.zip.sha256
```

GitHub runner headless smoke 只證明 frozen 啟動與資源載入，不代表 Finder/Explorer
雙擊、實際音效/MP4、四台實體電腦連線或無 Python 電腦遊玩。macOS 目前沒有
Developer ID signing/notarization；Windows/macOS 正式混合遊戲仍待 Phase 9B。
