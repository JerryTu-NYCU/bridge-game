#!/usr/bin/env python3
"""Validate the contents of a frozen Bridge Game release bundle.

The validator derives the resource list from ``assets/manifest.json`` so the
Windows and macOS release scripts do not maintain separate asset inventories.
It intentionally validates files only; it never starts the game or inspects
player data.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


PLAYING_RANKS = ("2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A")
PLAYING_SUITS = ("clubs", "diamonds", "hearts", "spades")
FORBIDDEN_NAMES = (".git", ".venv", "tests", "artifacts", "art_import_v2", "__pycache__")


def find_runtime_root(bundle: Path) -> Path:
    candidates = (bundle, bundle / "Contents" / "Resources", bundle / "Contents" / "MacOS")
    for candidate in candidates:
        if (candidate / "assets" / "manifest.json").is_file():
            return candidate
    raise RuntimeError(f"assets/manifest.json was not found below {bundle}")


def required_asset_paths(manifest: dict) -> set[str]:
    required: set[str] = set()
    for value in (manifest.get("assets") or {}).values():
        if isinstance(value, str) and "{" not in value:
            required.add(value)
    for value in (manifest.get("skill_cards") or {}).values():
        if isinstance(value, str) and "{" not in value:
            required.add(value)
    pattern = (manifest.get("playing_cards") or {}).get("pattern")
    if isinstance(pattern, str):
        required.update(
            pattern.format(rank=rank, suit=suit)
            for rank in PLAYING_RANKS
            for suit in PLAYING_SUITS
        )
    return required


def validate_bundle(bundle: str | Path, platform_name: str) -> list[str]:
    bundle_path = Path(bundle).resolve()
    runtime_root = find_runtime_root(bundle_path)
    errors: list[str] = []
    manifest_path = runtime_root / "assets" / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return [f"invalid asset manifest: {error}"]
    if not isinstance(manifest, dict):
        return ["asset manifest must be a JSON object"]

    for relative in sorted(required_asset_paths(manifest)):
        if not (runtime_root / "assets" / relative).is_file():
            errors.append(f"missing asset: {relative}")

    required_files = ("PLAYING_GUIDE.txt", "THIRD_PARTY_NOTICES.txt", "BUILD_INFO.txt")
    required_files += ("LICENSES/pygame-LGPL.txt", "LICENSES/imageio-ffmpeg-BSD-2-Clause.txt")
    for relative in required_files:
        if not (runtime_root / relative).is_file():
            errors.append(f"missing release file: {relative}")

    executable = (
        runtime_root / "BridgeGame.exe"
        if platform_name == "windows"
        else bundle_path / "Contents" / "MacOS" / "BridgeGame"
    )
    if not executable.is_file():
        errors.append(f"missing executable: {executable.relative_to(runtime_root)}")

    for name in FORBIDDEN_NAMES:
        if (runtime_root / name).exists():
            errors.append(f"development-only content included: {name}")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--platform", choices=("windows", "macos"), required=True)
    args = parser.parse_args(argv)
    errors = validate_bundle(args.bundle, args.platform)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(f"Release bundle validation passed: {args.bundle}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
