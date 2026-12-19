# Windows Portable Release Guide

Phase 9A.1 prepares a native-Windows `PyInstaller --onedir --windowed`
build. PyInstaller does not cross-compile Windows binaries from WSL. The
Windows build must run with native Windows x64 Python and Windows wheels.

## Bundled Traditional Chinese font

The release assets include only the required Regular face:

- `assets/fonts/NotoSansCJKtc-Regular.otf`
- `assets/fonts/OFL-1.1.txt`

The font was obtained from the official [`notofonts/noto-cjk` Traditional
Chinese OTF](https://github.com/notofonts/noto-cjk/blob/main/Sans/OTF/TraditionalChinese/NotoSansCJKtc-Regular.otf)
source. The accompanying license is the repository's official
[`Sans/LICENSE`](https://github.com/notofonts/noto-cjk/blob/main/Sans/LICENSE),
which states SIL Open Font License 1.1. SHA-256 checksums in this checkout are:

```text
dce08bd4fd91aa8aa76ed8fea4b694c2dfb8550f67871e326843212ddbeb88b4  assets/fonts/NotoSansCJKtc-Regular.otf
6a73f9541c2de74158c0e7cf6b0a58ef774f5a780bf191f2d7ec9cc53efe2bf2  assets/fonts/OFL-1.1.txt
```

`AssetManager` registers the font in `assets/manifest.json`. `FontBook`
resolves the bundled file before system fonts when running from the repository
or a PyInstaller bundle. `BRIDGE_GAME_FONT` remains an explicit override; if a
font file is missing or cannot be opened, Pygame falls back to Windows/Linux
system font resolution rather than aborting startup. The regression test uses
Pygame to render Traditional Chinese, `♣ ♦ ♥ ♠`, and `★` with the bundled font.

## Copy the dirty WSL checkout to Windows

Run this in **Windows PowerShell**. It copies the complete current checkout,
including `.git` and uncommitted files, to a new Windows directory. It does
not modify the WSL source. Do not use the WSL `.venv`; the copy command
explicitly excludes it and common caches. Replace `Ubuntu` if `wsl.exe -l -q`
shows a different distribution name.

```powershell
wsl.exe -l -q

$Distro = "Ubuntu"
$Source = "\\wsl.localhost\$Distro\home\asus_linux\projects\bridge_game"
$Destination = Join-Path $env:USERPROFILE "Documents\BridgeGame-build-9A1"

Test-Path $Source
New-Item -ItemType Directory -Force -Path $Destination | Out-Null
robocopy $Source $Destination /E /COPY:DAT /DCOPY:DAT /R:2 /W:2 /XJ `
  /XD .venv .venv-win __pycache__ .pytest_cache `
      "packaging\windows\build" "packaging\windows\dist" "packaging\windows\release"
if ($LASTEXITCODE -ge 8) { throw "robocopy failed with exit code $LASTEXITCODE" }

Set-Location $Destination
git status --short
Test-Path .\.venv
```

The final `Test-Path` should be `False`. If the destination already exists,
use a new directory name or remove only that destination after checking it;
never delete or reset the WSL source. The copied `.git` directory lets the
build script record the copied checkout's HEAD and dirty state.

## Build on Windows PowerShell

Install 64-bit Python 3.12 from [python.org](https://www.python.org/downloads/windows/)
with the Python Launcher enabled, and install Git for Windows so the build can
record Git metadata. Then run the following from the copied project root:

```powershell
Set-Location "$env:USERPROFILE\Documents\BridgeGame-build-9A1"
Set-ExecutionPolicy -Scope Process Bypass

py -3.12 --version
py -3.12 -c "import platform, sys; print(sys.executable); print(platform.system(), platform.machine())"
git --version

py -3.12 -m venv .venv-win
& .\.venv-win\Scripts\Activate.ps1
python --version
python -c "import platform; assert platform.system() == 'Windows'; assert platform.machine() in ('AMD64', 'x86_64'); print('Windows x64 OK')"

python -m pip install --upgrade pip
python -m pip install -r .\packaging\windows\requirements-build.txt

PowerShell -ExecutionPolicy Bypass -File .\packaging\windows\build.ps1 `
  -Python (Get-Command python).Source -Clean

$Bundle = (Resolve-Path .\packaging\windows\dist\BridgeGame).Path
PowerShell -ExecutionPolicy Bypass -File .\packaging\windows\smoke_test.ps1 `
  -BundlePath $Bundle

$Exe = (Resolve-Path (Join-Path $Bundle "BridgeGame.exe")).Path
$Zip = Get-ChildItem .\packaging\windows\release\BridgeGame-*.zip |
  Sort-Object LastWriteTime | Select-Object -Last 1
$Sha = Get-Item "$($Zip.FullName).sha256"
Write-Host "EXE: $Exe"
Write-Host "ZIP: $($Zip.FullName)"
Write-Host "SHA256 file: $($Sha.FullName)"
Get-FileHash $Zip.FullName -Algorithm SHA256
```

Expected output locations are:

- EXE: `packaging\windows\dist\BridgeGame\BridgeGame.exe`
- ZIP: `packaging\windows\release\BridgeGame-v0.1.0-beta.1-windows-x64.zip`
- checksum: the same ZIP path with `.sha256` appended

The build script verifies Windows x64, checks the bundled font and license,
installs the Windows dependency set when `-SkipInstall` is not used, collects
all runtime assets, and writes `BUILD_INFO.txt`. The smoke test checks the EXE,
font, license, manifest, representative media, notices and build metadata from
a separate temporary working directory.

## What this does not claim

No Windows EXE, ZIP, checksum, or native Windows smoke-test result exists in
the WSL checkout until the commands above are run on Windows. The source-side
Pygame/font regression, `compileall`, and `git diff --check` do not replace
that native verification. Real GUI interaction, audio, MP4 playback,
localhost multiplayer, and cross-computer LAN/Tailscale play require separate
Windows tests.

Keep generated `packaging/windows/build`, `dist`, and `release` files out of
Git. Tailscale remains an independently installed, logged-in, and authorized
network tool; it is not included in the game package.

## GitHub Actions alternative

The repository also provides a manual native build workflow. See
[`GITHUB_ACTIONS_GUIDE.md`](GITHUB_ACTIONS_GUIDE.md) and choose `windows` from
the `Build cross-platform release artifacts` workflow. The Windows job uses the
official `windows-2025` x64 runner, runs the same PowerShell build/smoke scripts,
and uploads the ZIP plus SHA-256 sidecar. This WSL checkout still does not claim
that the workflow has run until a user manually starts it.
