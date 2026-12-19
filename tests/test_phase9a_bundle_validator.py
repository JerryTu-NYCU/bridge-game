"""Regression tests for the platform-specific frozen bundle contract."""

from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
VALIDATOR_SPEC = spec_from_file_location(
    "bridge_game_runtime_validate", ROOT / "packaging/common/runtime_validate.py"
)
VALIDATOR = module_from_spec(VALIDATOR_SPEC)
assert VALIDATOR_SPEC.loader is not None
VALIDATOR_SPEC.loader.exec_module(VALIDATOR)


def test_repository_manifest_references_only_existing_concrete_assets():
    manifest = json.loads((ASSETS / "manifest.json").read_text(encoding="utf-8"))
    for section in ("assets", "skill_cards"):
        for relative in (manifest.get(section) or {}).values():
            if isinstance(relative, str) and "{" not in relative:
                assert (ASSETS / relative).is_file(), relative
    pattern = (manifest.get("playing_cards") or {}).get("pattern")
    assert isinstance(pattern, str)
    for rank in VALIDATOR.PLAYING_RANKS:
        for suit in VALIDATOR.PLAYING_SUITS:
            assert (ASSETS / pattern.format(rank=rank, suit=suit)).is_file()


def _make_bundle(tmp_path, platform_name, *, manifest_location="runtime", missing=None):
    bundle = tmp_path / ("BridgeGame" if platform_name == "windows" else "BridgeGame.app")
    runtime = bundle / "_internal" if platform_name == "windows" else bundle / "Contents" / "Resources"
    if manifest_location == "root":
        manifest_root = bundle
    elif manifest_location == "wrong":
        manifest_root = bundle / "wrong-runtime"
    else:
        manifest_root = runtime
    (manifest_root / "assets").mkdir(parents=True)
    manifest = {
        "assets": {"logo": "logo.png"},
        "skill_cards": {},
        "playing_cards": {},
    }
    (manifest_root / "assets" / "manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    if missing != "logo":
        (runtime / "assets" / "logo.png").parent.mkdir(parents=True, exist_ok=True)
        (runtime / "assets" / "logo.png").write_bytes(b"asset")
    for relative in (
        "PLAYING_GUIDE.txt",
        "THIRD_PARTY_NOTICES.txt",
        "BUILD_INFO.txt",
        "LICENSES/pygame-LGPL.txt",
        "LICENSES/imageio-ffmpeg-BSD-2-Clause.txt",
    ):
        path = runtime / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("test", encoding="utf-8")
    executable = bundle / "BridgeGame.exe" if platform_name == "windows" else bundle / "Contents" / "MacOS" / "BridgeGame"
    executable.parent.mkdir(parents=True, exist_ok=True)
    executable.write_bytes(b"exe")
    return bundle


@pytest.mark.parametrize("platform_name", ["windows", "macos"])
def test_valid_native_bundle_uses_its_declared_runtime_root(tmp_path, platform_name):
    bundle = _make_bundle(tmp_path, platform_name)
    assert VALIDATOR.validate_bundle(bundle, platform_name) == []


def test_windows_manifest_at_bundle_root_is_rejected(tmp_path):
    bundle = _make_bundle(tmp_path, "windows", manifest_location="root")
    with pytest.raises(RuntimeError, match="runtime manifest"):
        VALIDATOR.validate_bundle(bundle, "windows")


def test_macos_manifest_in_wrong_directory_is_rejected(tmp_path):
    bundle = _make_bundle(tmp_path, "macos", manifest_location="wrong")
    with pytest.raises(RuntimeError, match="runtime manifest"):
        VALIDATOR.validate_bundle(bundle, "macos")


def test_manifest_present_but_asset_missing_is_rejected(tmp_path):
    bundle = _make_bundle(tmp_path, "windows", missing="logo")
    errors = VALIDATOR.validate_bundle(bundle, "windows")
    assert "missing asset: logo.png" in errors


def test_validator_does_not_fallback_to_repository_or_stale_dist(tmp_path):
    source = tmp_path / "repository" / "assets"
    source.mkdir(parents=True)
    (source / "manifest.json").write_text("{}", encoding="utf-8")
    stale = tmp_path / "old-dist" / "BridgeGame" / "_internal" / "assets"
    stale.mkdir(parents=True)
    (stale / "manifest.json").write_text("{}", encoding="utf-8")
    current = tmp_path / "current-dist" / "BridgeGame"
    current.mkdir(parents=True)
    with pytest.raises(RuntimeError, match="runtime manifest"):
        VALIDATOR.validate_bundle(current, "windows")
