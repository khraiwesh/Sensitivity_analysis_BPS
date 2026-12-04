#!/usr/bin/env python
"""Write a portable inventory of package files and SHA-256 digests."""

import argparse
import hashlib
import json
from pathlib import Path


EXCLUDED_PARTS = {
    ".git",
    ".venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
}
EXCLUDED_TOP_LEVEL = {"outputs"}
MANIFEST_NAME = "package_manifest.json"


def sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--package-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Path to the standalone Configuration_G folder",
    )
    args = parser.parse_args()
    root = args.package_root.resolve()
    files = []
    directories = set()
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name == MANIFEST_NAME:
            continue
        relative = path.relative_to(root)
        if relative.parts[0] in EXCLUDED_TOP_LEVEL or any(
            part in EXCLUDED_PARTS for part in relative.parts
        ) or relative.parts[:2] == ("frontend", "dist"):
            continue
        files.append(
            {
                "path": relative.as_posix(),
                "size_bytes": path.stat().st_size,
                "sha256": sha256(path),
            }
        )
        for index in range(1, len(relative.parts)):
            directories.add(Path(*relative.parts[:index]).as_posix())
    manifest = {
        "schema_version": 1,
        "root": "Configuration_G",
        "exclusions": sorted(EXCLUDED_TOP_LEVEL | EXCLUDED_PARTS) + ["frontend/dist"],
        "manifest_self_hash": "omitted; this file is excluded from its own file list",
        "file_count": len(files),
        "total_bytes_excluding_manifest": sum(entry["size_bytes"] for entry in files),
        "directories": sorted(directories),
        "files": files,
    }
    output = root / MANIFEST_NAME
    output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(
        f"Wrote {output.name}: {len(files)} files, "
        f"{manifest['total_bytes_excluding_manifest']:,} bytes excluding the manifest."
    )


if __name__ == "__main__":
    main()
