"""Static regressions for native packaging command and artifact boundaries."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WINDOWS_BUILD = (ROOT / "packaging/windows/build.ps1").read_text(encoding="utf-8")
MACOS_BUILD = (ROOT / "packaging/macos/build.sh").read_text(encoding="utf-8")
WINDOWS_SPEC = (ROOT / "packaging/windows/BridgeGame.spec").read_text(encoding="utf-8")
MACOS_SPEC = (ROOT / "packaging/macos/BridgeGame.spec").read_text(encoding="utf-8")
WINDOWS_SMOKE = (ROOT / "packaging/windows/smoke_test.ps1").read_text(encoding="utf-8")
MACOS_SMOKE = (ROOT / "packaging/macos/smoke_test.sh").read_text(encoding="utf-8")
WORKFLOW = (ROOT / ".github/workflows/build-release.yml").read_text(encoding="utf-8")


def test_spec_mode_uses_only_valid_output_arguments():
    for script in (WINDOWS_BUILD, MACOS_BUILD):
        assert "--specpath" not in script
        assert "--distpath" in script
        assert "--workpath" in script
        assert '"$SPEC_PATH"' in script or "$SpecPath" in script


def test_specs_use_pyinstaller_spec_global_instead_of_undefined_file():
    for spec in (WINDOWS_SPEC, MACOS_SPEC):
        assert "SPEC_FILE = Path(SPEC).resolve()" in spec
        assert "__file__" not in spec
        assert "PROJECT_ROOT = SPEC_FILE.parents[2]" in spec


def test_specs_map_each_asset_to_the_runtime_assets_directory():
    for spec in (WINDOWS_SPEC, MACOS_SPEC):
        assert "def collect_asset_files(asset_root: Path)" in spec
        assert "path.relative_to(asset_root).parent" in spec
        assert '(Path("assets") / path.relative_to(asset_root).parent).as_posix()' in spec
        assert "*collect_asset_files(ASSET_ROOT)" in spec


def test_windows_diagnostic_records_analysis_and_post_build_layout():
    assert "BRIDGE_GAME_DIAGNOSTIC_PATH" in WINDOWS_SPEC
    assert "analysis_manifest_entries:" in WINDOWS_SPEC
    assert "collect_inputs=exe,analysis.binaries,analysis.datas" in WINDOWS_SPEC
    assert "[switch]$Diagnostic" in WINDOWS_BUILD
    assert "manifest_search_count=" in WINDOWS_BUILD
    assert "dist_file_tree:" in WINDOWS_BUILD
    assert "internal_asset_file_count=" in WINDOWS_BUILD


def test_workflow_diagnostic_is_manual_and_uploads_only_small_diagnostics():
    assert "diagnostic:" in WORKFLOW
    assert "type: boolean" in WORKFLOW
    assert "Upload Windows bundle diagnostics" in WORKFLOW
    assert "packaging/windows/build/diagnostics/" in WORKFLOW
    assert "always() && inputs.diagnostic" in WORKFLOW
    assert 'if ("${{ inputs.diagnostic }}" -eq "true")' in WORKFLOW
    assert '@diagnosticArgs' in WORKFLOW


def test_windows_spec_uses_collect_for_the_onedir_bundle():
    assert "analysis.scripts,\n    [],\n    exclude_binaries=True," in WINDOWS_SPEC
    assert 'contents_directory="_internal"' in WINDOWS_SPEC
    assert 'contents_directory="_internal"' in MACOS_SPEC


def test_native_build_scripts_fail_before_followup_steps():
    assert "$ErrorActionPreference = \"Stop\"" in WINDOWS_BUILD
    assert "if ($LASTEXITCODE -ne 0)" in WINDOWS_BUILD
    assert "set -euo pipefail" in MACOS_BUILD
    assert "if ($LASTEXITCODE -ne 0) { throw \"Windows packaging build failed" in WORKFLOW
    assert "if ! bash packaging/macos/build.sh" in WORKFLOW


def test_license_lookup_suppresses_pygame_import_prompt():
    assert "PYGAME_HIDE_SUPPORT_PROMPT" in WINDOWS_BUILD
    assert "PYGAME_HIDE_SUPPORT_PROMPT" in MACOS_BUILD


def test_workflow_rejects_missing_or_stale_windows_artifacts_before_smoke():
    assert "-Clean" in WORKFLOW
    assert '$zipFiles.Count -ne 1' in WORKFLOW
    assert '$zip.Name -ne $expectedName' in WORKFLOW
    assert 'Test-Path -LiteralPath $checksumPath -PathType Leaf' in WORKFLOW
    assert "-ZipPath $zip.FullName" in WORKFLOW
    assert "Select-Object -First 1" not in WORKFLOW


def test_workflow_rejects_missing_or_stale_macos_artifacts_before_smoke():
    assert "zip_files=()" in WORKFLOW
    assert "while IFS= read -r zip_file" in WORKFLOW
    assert '"${#zip_files[@]}" -ne 1' in WORKFLOW
    assert '$(basename "$zip_path")" != "$expected_name"' in WORKFLOW
    assert '[[ ! -f "$checksum_path" ]]' in WORKFLOW
    assert '--zip "$zip_path"' in WORKFLOW
    assert 'actual_hash="$(shasum -a 256 "$zip_path" | awk' in WORKFLOW
    assert 'macOS checksum mismatch' in WORKFLOW
    assert "find packaging/macos/release -maxdepth 1 -name '*.zip' -print -quit" not in WORKFLOW


def test_smoke_scripts_fail_clearly_for_missing_zip():
    assert 'Test-Path -LiteralPath $ZipPath -PathType Leaf' in WINDOWS_SMOKE
    assert 'ZIP artifact was not found: $ZipPath' in WINDOWS_SMOKE
    assert '[[ ! -f "$ZIP_PATH" ]]' in MACOS_SMOKE
    assert 'ZIP artifact was not found: $ZIP_PATH' in MACOS_SMOKE
    assert "function Remove-TemporaryDirectory" in WINDOWS_SMOKE
    assert "Start-Sleep -Milliseconds 500" in WINDOWS_SMOKE
    assert "Start-Process -FilePath $Executable" in WINDOWS_SMOKE
    assert "-Wait -PassThru -NoNewWindow" in WINDOWS_SMOKE
    assert "$SmokeProcess.ExitCode" in WINDOWS_SMOKE


def test_windows_bundle_contract_uses_pyinstaller_internal_root():
    assert '$RuntimeRoot = Join-Path $BundleRoot "_internal"' in WINDOWS_BUILD
    assert '$RuntimeRoot = Join-Path $BundlePath "_internal"' in WINDOWS_SMOKE
    assert 'Join-Path $RuntimeRoot $RelativePath' in WINDOWS_SMOKE
