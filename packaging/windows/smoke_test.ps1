param(
    [string]$BundlePath = "",
    [string]$ZipPath = "",
    [string]$Python = ""
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$PackagingRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = (Resolve-Path (Join-Path $PackagingRoot "..\..")).Path
$Validator = Join-Path $ProjectRoot "packaging\common\runtime_validate.py"
if (-not $Python) { $Python = (Get-Command python.exe -ErrorAction Stop).Source }
$ExtractRoot = ""
$SmokeRoot = ""
$LocationPushed = $false
function Remove-TemporaryDirectory {
    param([string]$PathToRemove)
    if (-not $PathToRemove -or -not (Test-Path -LiteralPath $PathToRemove)) { return }
    for ($Attempt = 1; $Attempt -le 10; $Attempt++) {
        try {
            Remove-Item -LiteralPath $PathToRemove -Recurse -Force -ErrorAction Stop
            return
        } catch {
            if ($Attempt -eq 10) {
                Write-Warning "Temporary smoke directory remained locked after retries: $PathToRemove"
                return
            }
            Start-Sleep -Milliseconds 500
        }
    }
}
try {
if ($ZipPath) {
    if (-not (Test-Path -LiteralPath $ZipPath -PathType Leaf)) {
        throw "ZIP artifact was not found: $ZipPath"
    }
    $ExtractRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("BridgeGame-extract-" + [Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Force -Path $ExtractRoot | Out-Null
    Expand-Archive -LiteralPath (Resolve-Path $ZipPath).Path -DestinationPath $ExtractRoot
    $BundlePath = $ExtractRoot
}
if (-not $BundlePath) {
    $BundlePath = Join-Path $PackagingRoot "dist\BridgeGame"
}
$BundlePath = (Resolve-Path $BundlePath).Path
$Executable = Join-Path $BundlePath "BridgeGame.exe"
$RuntimeRoot = Join-Path $BundlePath "_internal"
if (-not (Test-Path $RuntimeRoot -PathType Container)) {
    throw "Windows PyInstaller runtime root was not found: $RuntimeRoot"
}
$RequiredFiles = @(
    "BridgeGame.exe",
    "assets\manifest.json",
    "assets\fonts\NotoSansCJKtc-Regular.otf",
    "assets\fonts\OFL-1.1.txt",
    "assets\logo.png",
    "assets\backgrounds\menu.png",
    "assets\backgrounds\menu_loop.mp4",
    "assets\backgrounds\table.png",
    "assets\audio\music\menu_ambient.ogg",
    "assets\audio\sfx\button_click.wav",
    "PLAYING_GUIDE.txt",
    "THIRD_PARTY_NOTICES.txt",
    "BUILD_INFO.txt",
    "LICENSES\pygame-LGPL.txt",
    "LICENSES\imageio-ffmpeg-BSD-2-Clause.txt"
)
foreach ($RelativePath in $RequiredFiles) {
    $Path = if ($RelativePath -eq "BridgeGame.exe") {
        $Executable
    } else {
        Join-Path $RuntimeRoot $RelativePath
    }
    if (-not (Test-Path $Path -PathType Leaf)) {
        throw "Missing release file: $RelativePath"
    }
}

$Forbidden = @("tests", "artifacts", ".git", ".venv", "art_import_v2")
foreach ($Name in $Forbidden) {
    if (Test-Path (Join-Path $BundlePath $Name)) {
        throw "Development-only content was included: $Name"
    }
}

$SmokeRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("BridgeGame-smoke-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $SmokeRoot | Out-Null
$Screenshot = Join-Path $SmokeRoot "menu.png"
    Push-Location $SmokeRoot
    $LocationPushed = $true
    $SmokeProcess = Start-Process -FilePath $Executable -ArgumentList @(
        "--menu",
        "--headless",
        "--screenshot",
        $Screenshot
    ) -WorkingDirectory $SmokeRoot -Wait -PassThru -NoNewWindow
    if ($SmokeProcess.ExitCode -ne 0) {
        throw "BridgeGame.exe returned exit code $($SmokeProcess.ExitCode) during menu smoke test."
    }
    if (-not (Test-Path $Screenshot -PathType Leaf)) {
        throw "Menu smoke test did not produce a screenshot."
    }
    $ValidatorProcess = Start-Process -FilePath $Python -ArgumentList @(
        $Validator,
        "--bundle",
        $BundlePath,
        "--platform",
        "windows"
    ) -WorkingDirectory $ProjectRoot -Wait -PassThru -NoNewWindow
    if ($ValidatorProcess.ExitCode -ne 0) { throw "Frozen bundle resource validation failed with exit code $($ValidatorProcess.ExitCode)." }
} finally {
    if ($LocationPushed) { Pop-Location }
    Remove-TemporaryDirectory $SmokeRoot
    Remove-TemporaryDirectory $ExtractRoot
}

Write-Host "Smoke test passed from a separate working directory: $BundlePath"
