param(
    [string]$Version = "",
    [string]$Python = "",
    [switch]$SkipInstall,
    [switch]$Clean
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$PackagingRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = (Resolve-Path (Join-Path $PackagingRoot "..\..")).Path
$BuildRoot = Join-Path $PackagingRoot "build"
$DistRoot = Join-Path $PackagingRoot "dist"
$ReleaseRoot = Join-Path $PackagingRoot "release"
$SpecPath = Join-Path $PackagingRoot "BridgeGame.spec"
$DependencyFile = Join-Path $PackagingRoot "requirements-build.txt"
$CommonValidator = Join-Path $ProjectRoot "packaging\common\runtime_validate.py"
if (-not $Version) {
    $Version = (Get-Content -LiteralPath (Join-Path $ProjectRoot "packaging\RELEASE_VERSION") -Raw).Trim()
}

if ($Clean) {
    foreach ($PathToRemove in @($BuildRoot, $DistRoot, $ReleaseRoot)) {
        if (Test-Path $PathToRemove) {
            Remove-Item -LiteralPath $PathToRemove -Recurse -Force
        }
    }
}
foreach ($RequiredAsset in @(
    (Join-Path $ProjectRoot "assets\fonts\NotoSansCJKtc-Regular.otf"),
    (Join-Path $ProjectRoot "assets\fonts\OFL-1.1.txt")
)) {
    if (-not (Test-Path $RequiredAsset -PathType Leaf)) {
        throw "Required bundled font asset is missing: $RequiredAsset"
    }
}
New-Item -ItemType Directory -Force -Path $BuildRoot, $DistRoot, $ReleaseRoot | Out-Null

$PythonCommand = $Python
$PythonPrefix = @()
if (-not $PythonCommand) {
    $PyLauncher = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($PyLauncher) {
        $PythonCommand = $PyLauncher.Source
        $PythonPrefix = @("-3.12")
    } else {
        $PythonCommand = (Get-Command python.exe -ErrorAction Stop).Source
    }
}

function Invoke-NativePython {
    param([string[]]$Arguments)
    & $PythonCommand @PythonPrefix @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Windows Python command failed with exit code $LASTEXITCODE"
    }
}

$PlatformInfo = (& $PythonCommand @PythonPrefix -c "import platform,sys; print(platform.system()); print(platform.machine()); print(platform.python_version())")
if ($LASTEXITCODE -ne 0 -or $PlatformInfo.Count -lt 3) {
    throw "Unable to inspect the selected Windows Python interpreter."
}
if ($PlatformInfo[0].Trim() -ne "Windows") {
    throw "This script requires Windows-native Python; detected $($PlatformInfo[0])."
}
if ($PlatformInfo[1].Trim() -notmatch "^(AMD64|x86_64)$") {
    throw "This first release configuration requires Windows x64; detected $($PlatformInfo[1])."
}

if (-not $SkipInstall) {
    Invoke-NativePython @("-m", "pip", "install", "-r", $DependencyFile)
}
Invoke-NativePython @("-m", "PyInstaller", "--version")

$Head = (& git -C $ProjectRoot rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0) { throw "Unable to read Git HEAD." }
$StatusLines = @(git -C $ProjectRoot status --porcelain)
$Dirty = $StatusLines.Count -gt 0
$PythonVersion = (& $PythonCommand @PythonPrefix --version 2>&1 | Out-String).Trim()
$PyInstallerVersion = (& $PythonCommand @PythonPrefix -m PyInstaller --version | Out-String).Trim()
$DependencyVersions = (& $PythonCommand @PythonPrefix -c "from importlib.metadata import version; print('pygame: ' + version('pygame')); print('imageio-ffmpeg: ' + version('imageio-ffmpeg'))" | Out-String).Trim()
$BuildInfoPath = Join-Path $BuildRoot "BUILD_INFO.txt"
@"
Bridge Game 《來橋一下》
Release version: $Version
Executable: BridgeGame.exe
Target: Windows x64
Git HEAD: $Head
Working tree dirty at build time: $Dirty
Build UTC: $([DateTime]::UtcNow.ToString("o"))
$PythonVersion
PyInstaller: $PyInstallerVersion
$DependencyVersions
Packaging mode: onedir / windowed
Windows EXE and ZIP must be smoke-tested on Windows before distribution.
"@ | Set-Content -LiteralPath $BuildInfoPath -Encoding UTF8

$env:BRIDGE_GAME_BUILD_INFO = $BuildInfoPath
Invoke-NativePython @(
    "-m", "PyInstaller", "--clean", "--noconfirm",
    "--distpath", $DistRoot,
    "--workpath", (Join-Path $BuildRoot "pyinstaller"),
    $SpecPath
)

$BundleRoot = Join-Path $DistRoot "BridgeGame"
$Executable = Join-Path $BundleRoot "BridgeGame.exe"
if (-not (Test-Path $Executable)) {
    throw "PyInstaller completed without producing $Executable"
}

$GuideDestination = Join-Path $BundleRoot "PLAYING_GUIDE.txt"
$NoticesDestination = Join-Path $BundleRoot "THIRD_PARTY_NOTICES.txt"
Copy-Item -LiteralPath (Join-Path $PackagingRoot "PLAYING_GUIDE.txt") -Destination $GuideDestination -Force
Copy-Item -LiteralPath (Join-Path $PackagingRoot "THIRD_PARTY_NOTICES.txt") -Destination $NoticesDestination -Force
Copy-Item -LiteralPath $BuildInfoPath -Destination (Join-Path $BundleRoot "BUILD_INFO.txt") -Force
$LicenseDirectory = Join-Path $BundleRoot "LICENSES"
New-Item -ItemType Directory -Force -Path $LicenseDirectory | Out-Null
$PygameLicensePath = (& $PythonCommand @PythonPrefix -c "import os; os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'; import pathlib, pygame; print(pathlib.Path(pygame.__file__).parent / 'docs' / 'generated' / 'LGPL.txt')").Trim()
if (-not (Test-Path $PygameLicensePath -PathType Leaf)) {
    throw "Pygame LGPL notice was not found in the selected Windows wheel: $PygameLicensePath"
}
Copy-Item -LiteralPath $PygameLicensePath -Destination (Join-Path $LicenseDirectory "pygame-LGPL.txt") -Force
Invoke-NativePython @($CommonValidator, "--bundle", $BundleRoot, "--platform", "windows")

$ZipName = "BridgeGame-$Version-windows-x64.zip"
$ZipPath = Join-Path $ReleaseRoot $ZipName
if (Test-Path $ZipPath) { Remove-Item -LiteralPath $ZipPath -Force }
Compress-Archive -Path (Join-Path $BundleRoot "*") -DestinationPath $ZipPath -CompressionLevel Optimal
$Hash = (Get-FileHash -LiteralPath $ZipPath -Algorithm SHA256).Hash
$HashPath = "$ZipPath.sha256"
"$Hash  $ZipName" | Set-Content -LiteralPath $HashPath -Encoding ASCII

Write-Host "Windows x64 onedir bundle: $BundleRoot"
Write-Host "ZIP: $ZipPath"
Write-Host "SHA-256: $Hash"
Write-Host "Next step: run smoke_test.ps1 against $BundleRoot on Windows."
