#!/usr/bin/env python3
"""Verify the standalone package's allowlisted files and pinned dependencies."""

import argparse
import hashlib
import importlib.metadata
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-dependencies", action="store_true")
    args = parser.parse_args()
    manifest_path = ROOT / "package_sha256.json"
    expected = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors = []
    actual_paths = {
        path.relative_to(ROOT).as_posix()
        for path in ROOT.rglob("*")
        if path.is_file() and path != manifest_path
    }
    for path in ROOT.rglob("*"):
        if path.is_symlink():
            errors.append(f"Symlink is not allowed: {path}")
    expected_paths = set(expected["files"])
    for name in sorted(expected_paths - actual_paths):
        errors.append(f"Missing file: {name}")
    for name in sorted(actual_paths - expected_paths):
        errors.append(f"Unexpected file: {name}")
    for name in sorted(expected_paths & actual_paths):
        actual = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        if actual != expected["files"][name]:
            errors.append(f"Fingerprint mismatch: {name}")
    if args.check_dependencies:
        for line in (ROOT / "backend" / "requirements-lock.txt").read_text(
            encoding="utf-8"
        ).splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            name, version = line.strip().split("==", 1)
            try:
                installed = importlib.metadata.version(name)
            except importlib.metadata.PackageNotFoundError:
                errors.append(f"Missing dependency: {name}=={version}")
                continue
            if installed != version:
                errors.append(f"{name}: expected {version}, installed {installed}")
    for error in errors:
        print(error, file=sys.stderr)
    if errors:
        return 1
    print(f"Verified {len(expected_paths)} package files.")
    if args.check_dependencies:
        print("All pinned package versions match.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
