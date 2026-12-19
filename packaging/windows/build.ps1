param(
    [string]$Version = "",
    [string]$Python = "",
    [switch]$SkipInstall,
    [switch]$Clean,
    [switch]$Diagnostic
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
$DiagnosticRoot = Join-Path $BuildRoot "diagnostics"
if ($Diagnostic) {
    New-Item -ItemType Directory -Force -Path $DiagnosticRoot | Out-Null
    $env:BRIDGE_GAME_DIAGNOSTIC_PATH = Join-Path $DiagnosticRoot "spec-analysis.txt"
}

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

if ($Diagnostic) {
    $SourceAssetRoot = Join-Path $ProjectRoot "assets"
    $SourceManifest = Join-Path $SourceAssetRoot "manifest.json"
    $SourceAssets = @(Get-ChildItem -LiteralPath $SourceAssetRoot -Recurse -File)
    $SourceManifestHash = if (Test-Path -LiteralPath $SourceManifest -PathType Leaf) {
        (Get-FileHash -LiteralPath $SourceManifest -Algorithm SHA256).Hash.ToLowerInvariant()
    } else {
        "<missing>"
    }
    @(
        "phase=pre-pyinstaller"
        "repository_root=$ProjectRoot"
        "source_assets_root=$SourceAssetRoot"
        "source_manifest=$SourceManifest"
        "source_manifest_exists=$(Test-Path -LiteralPath $SourceManifest -PathType Leaf)"
        "source_manifest_sha256=$SourceManifestHash"
        "source_asset_file_count=$($SourceAssets.Count)"
        "spec_path=$SpecPath"
        "pyinstaller_version=$PyInstallerVersion"
    ) | Set-Content -LiteralPath (Join-Path $DiagnosticRoot "build-before.txt") -Encoding UTF8
    Get-Content -LiteralPath (Join-Path $DiagnosticRoot "build-before.txt") | ForEach-Object { Write-Host "DIAGNOSTIC: $_" }
}

$env:BRIDGE_GAME_BUILD_INFO = $BuildInfoPath
Invoke-NativePython @(
    "-m", "PyInstaller", "--clean", "--noconfirm",
    "--distpath", $DistRoot,
    "--workpath", (Join-Path $BuildRoot "pyinstaller"),
    $SpecPath
)

if ($Diagnostic) {
    $BundleRootForDiagnostic = Join-Path $DistRoot "BridgeGame"
    $DiagnosticLines = [System.Collections.Generic.List[string]]::new()
    $DiagnosticLines.Add("phase=post-pyinstaller-before-validator")
    $DiagnosticLines.Add("dist_root=$DistRoot")
    $DiagnosticLines.Add("bundle_root=$BundleRootForDiagnostic")
    $DiagnosticLines.Add("executable_expected=$(Join-Path $BundleRootForDiagnostic 'BridgeGame.exe')")
    $DiagnosticLines.Add("executable_exists=$(Test-Path -LiteralPath (Join-Path $BundleRootForDiagnostic 'BridgeGame.exe') -PathType Leaf)")
    $DiagnosticLines.Add("internal_root=$(Join-Path $BundleRootForDiagnostic '_internal')")
    $DiagnosticLines.Add("internal_root_exists=$(Test-Path -LiteralPath (Join-Path $BundleRootForDiagnostic '_internal') -PathType Container)")
    $DiagnosticLines.Add("validator_candidates:")
    foreach ($Candidate in @(
        (Join-Path $BundleRootForDiagnostic "assets\manifest.json"),
        (Join-Path $BundleRootForDiagnostic "_internal\assets\manifest.json"),
        (Join-Path $BundleRootForDiagnostic "Contents\Resources\assets\manifest.json"),
        (Join-Path $BundleRootForDiagnostic "Contents\MacOS\assets\manifest.json")
    )) {
        $DiagnosticLines.Add("candidate=$Candidate exists=$(Test-Path -LiteralPath $Candidate -PathType Leaf)")
    }
    $ManifestFiles = @(Get-ChildItem -LiteralPath $DistRoot -Recurse -Filter "manifest.json" -File -ErrorAction SilentlyContinue)
    $DiagnosticLines.Add("manifest_search_count=$($ManifestFiles.Count)")
    foreach ($ManifestFile in $ManifestFiles) {
        $ManifestHash = (Get-FileHash -LiteralPath $ManifestFile.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        $RelativeManifest = $ManifestFile.FullName.Substring($DistRoot.Length).TrimStart('\')
        $DiagnosticLines.Add("manifest=$RelativeManifest sha256=$ManifestHash")
    }
    $BundleFiles = @(Get-ChildItem -LiteralPath $DistRoot -Recurse -File -ErrorAction SilentlyContinue)
    $DiagnosticLines.Add("dist_file_count=$($BundleFiles.Count)")
    $DiagnosticLines.Add("dist_file_tree:")
    foreach ($BundleFile in $BundleFiles) {
        $RelativePath = $BundleFile.FullName.Substring($DistRoot.Length).TrimStart('\')
        $DiagnosticLines.Add($RelativePath)
    }
    $InternalAssetRoot = Join-Path $BundleRootForDiagnostic "_internal\assets"
    $InternalAssetFiles = @(Get-ChildItem -LiteralPath $InternalAssetRoot -Recurse -File -ErrorAction SilentlyContinue)
    $DiagnosticLines.Add("internal_asset_file_count=$($InternalAssetFiles.Count)")
    $DiagnosticLines.Add("internal_asset_categories=$(($InternalAssetFiles | ForEach-Object { $_.FullName.Substring($InternalAssetRoot.Length).TrimStart('\').Split('\')[0] } | Sort-Object -Unique) -join ',')")
    $DiagnosticLines | Set-Content -LiteralPath (Join-Path $DiagnosticRoot "bundle-after.txt") -Encoding UTF8
    $DiagnosticLines | ForEach-Object { Write-Host "DIAGNOSTIC: $_" }
}

$BundleRoot = Join-Path $DistRoot "BridgeGame"
$Executable = Join-Path $BundleRoot "BridgeGame.exe"
$RuntimeRoot = Join-Path $BundleRoot "_internal"
if (-not (Test-Path $Executable)) {
    throw "PyInstaller completed without producing $Executable"
}
if (-not (Test-Path $RuntimeRoot -PathType Container)) {
    throw "PyInstaller completed without producing the Windows runtime root: $RuntimeRoot"
}

$GuideDestination = Join-Path $RuntimeRoot "PLAYING_GUIDE.txt"
$NoticesDestination = Join-Path $RuntimeRoot "THIRD_PARTY_NOTICES.txt"
Copy-Item -LiteralPath (Join-Path $PackagingRoot "PLAYING_GUIDE.txt") -Destination $GuideDestination -Force
Copy-Item -LiteralPath (Join-Path $PackagingRoot "THIRD_PARTY_NOTICES.txt") -Destination $NoticesDestination -Force
Copy-Item -LiteralPath $BuildInfoPath -Destination (Join-Path $RuntimeRoot "BUILD_INFO.txt") -Force
$LicenseDirectory = Join-Path $RuntimeRoot "LICENSES"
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
