"""Build the GitHub results-branch tree (organized by experiment and dataset) from collected run outputs.

Re-runnable: rebuilds the whole tree from the sources on every call, so later runs only need new sources.
Text files are sanitized (server address, host name, host key, user name and home path removed);
binary files are copied unchanged. Writes SHA256SUMS for every file of the tree.

Usage: python build_results_tree.py --config sources.json --private private.json --out TREE_DIR
sources.json: {"copies": [[src_path_or_glob, dest_dir_relative], ...], "split_exports": [[export_json, dest_root]],
               "split_csv": [[csv, dest_root, subdir]], "texts": {dest_relative: text}}
"""

import argparse
import glob
import hashlib
import json
import re
import shutil
from pathlib import Path

SANITIZE = []  # filled from the private --private file (never part of the published tree)


def load_private(path):
    """Private JSON: {"server": ip, "host": name, "host_key": "SHA256:...", "user": name, "id": tum_id}."""
    p = json.loads(Path(path).read_text(encoding="utf-8"))
    rules = [
        (re.compile(re.escape(f"{p['user']}@{p['server']}")), "<user>@<server>"),
        (re.compile(re.escape(p["server"])), "<server>"),
        (re.compile(re.escape(p["host_key"])), "<host-key>"),
        # host name only where it names the machine (in backticks, after @, or as a shell prompt "host:")
        (re.compile(r"(?<=`)" + re.escape(p["host"]) + r"(?=`)|(?<=@)" + re.escape(p["host"]) + r"\b|"
                    + re.escape(p["host"]) + r"(?=:[~/ ])"), "<host>"),
        # host name in `uname -a` output ("Linux <host> <kernel>")
        (re.compile(r"(?<=Linux )" + re.escape(p["host"]) + r"\b"), "<host>"),
        (re.compile(re.escape(f"/home/{p['user']}") + r"\b"), "~"),
        (re.compile(r"\b" + re.escape(p["id"]) + r"\b"), "<id>"),
        (re.compile(r"(?<![A-Za-z0-9])" + re.escape(p["user"]) + r"(?![A-Za-z0-9])"), "<user>"),
        # any private (RFC 1918) IPv4 address, e.g. from mount or network output
        (re.compile(r"(?<![\d.])(?:10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])|192\.168)\.\d{1,3}\.\d{1,3}(?![\d.])"), "<private-ip>"),
    ]
    probe = re.compile("|".join(re.escape(x) for x in (f"/home/{p['user']}", p["server"], p["host_key"], p["id"]))
                       + "|`" + re.escape(p["host"]) + "`|@" + re.escape(p["host"]) + r"\b" + "|Linux " + re.escape(p["host"]) + r"\b"
                       + r"|(?<![A-Za-z0-9])" + re.escape(p["user"]) + r"(?![A-Za-z0-9])"
                       + r"|(?<![\d.])(?:10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])|192\.168)\.\d{1,3}\.\d{1,3}(?![\d.])")
    return rules, probe
TEXT_SUFFIXES = {".md", ".txt", ".log", ".csv", ".json", ".sh", ".py", ".patch", ".err", ""}


def sanitize_file(path):
    if path.suffix not in TEXT_SUFFIXES:
        return 0
    try:
        with open(path, encoding="utf-8", newline="") as f:  # keep line endings (incl. bare CR) unchanged
            text = f.read()
    except UnicodeDecodeError:
        return 0
    count = 0
    for pattern, repl in SANITIZE:
        text, n = pattern.subn(repl, text)
        count += n
    if count:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)
    return count


def copy(src, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".*.lock", "*.lock"))
    else:
        shutil.copy2(src, dest)


def split_export(path, dest_root, out):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    by_dataset = {}
    for job in data["jobs"]:
        by_dataset.setdefault(job["dataset"], []).append(job)
    for dataset, jobs in by_dataset.items():
        target = out / dest_root / dataset / "exports" / (Path(path).stem + f"_{dataset}.json")
        target.parent.mkdir(parents=True, exist_ok=True)
        view = {k: v for k, v in data.items() if k != "jobs"}
        view.update({"filtered_from": Path(path).name, "filtered_from_sha256": digest, "dataset": dataset, "jobs": jobs})
        target.write_text(json.dumps(view, indent=1, allow_nan=False) + "\n", encoding="utf-8")


def split_csv(path, dest_root, subdir, out):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    header, rows = lines[0], lines[1:]
    groups = {}
    for row in rows:
        groups.setdefault(row.split(",", 1)[0], []).append(row)
    for dataset, rows in groups.items():
        target = out / dest_root / dataset / subdir / Path(path).name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join([header] + rows) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--private", required=True)
    args = parser.parse_args()
    rules, probe = load_private(args.private)
    SANITIZE.extend(rules)
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    out = Path(args.out)
    if out.exists():
        for child in out.iterdir():
            if child.name != ".git":
                shutil.rmtree(child) if child.is_dir() else child.unlink()
    out.mkdir(parents=True, exist_ok=True)
    for pattern, dest in cfg.get("copies", []):
        matches = sorted(glob.glob(pattern))
        if not matches:
            raise SystemExit(f"no source matches {pattern}")
        for match in matches:
            src = Path(match)
            copy(src, out / dest / src.name if not dest.endswith("=") else out / dest[:-1])
    for path, dest_root in cfg.get("split_exports", []):
        split_export(path, dest_root, out)
    for path, dest_root, subdir in cfg.get("split_csv", []):
        split_csv(path, dest_root, subdir, out)
    for dest, text in cfg.get("texts", {}).items():
        (out / dest).parent.mkdir(parents=True, exist_ok=True)
        (out / dest).write_text(text, encoding="utf-8")
    replaced = 0
    files = sorted(p for p in out.rglob("*") if p.is_file() and ".git" not in p.parts)
    for p in files:
        replaced += sanitize_file(p)
    leftovers = []
    for p in files:
        if p.suffix in TEXT_SUFFIXES:
            try:
                t = p.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            if probe.search(t):
                leftovers.append(str(p))
    if leftovers:
        raise SystemExit(f"sanitization incomplete: {leftovers[:5]}")
    sums = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(out).as_posix()}" for p in files
            if p.name != "SHA256SUMS"]
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")
    print(json.dumps({"files": len(files), "replacements": replaced,
                      "bytes": sum(p.stat().st_size for p in files)}))


if __name__ == "__main__":
    main()
