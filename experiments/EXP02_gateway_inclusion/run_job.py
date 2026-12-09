"""Preflight, run or validate one independent EXP02 job."""

import argparse
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EXP01 = HERE.parent / "EXP01_independent_seeds"
sys.path.insert(0, str(EXP01))
from experiment_common import read_json, sha256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("preflight", "simulate", "validate"), required=True)
    parser.add_argument("--jobs", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--variant", choices=("with_gateway", "without_gateway"), required=True)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--models", type=Path)
    parser.add_argument("--workers", type=int)
    parser.add_argument("--replications", type=int)
    parser.add_argument("--baseline-dir", type=Path)
    args = parser.parse_args()
    root = args.jobs.resolve()
    paired = read_json(root / "paired_jobs.json")
    entry = paired["variants"][args.variant]
    manifest_path = (root / entry["path"]).resolve()
    if not manifest_path.is_relative_to(root) or sha256(manifest_path) != entry["sha256"]:
        raise ValueError("Variant manifest fingerprint differs.")
    manifest = read_json(manifest_path)
    matches = [job for job in manifest["jobs"] if job["id"] == args.job_id]
    if len(matches) != 1:
        raise ValueError("Job ID is missing or duplicated in the manifest.")
    job = matches[0]
    if not all(char.isalnum() or char in "_-" for char in args.job_id):
        raise ValueError("Invalid job ID.")
    plan = (manifest_path.parent / job["plan"]).resolve()
    if not plan.is_relative_to(manifest_path.parent) or sha256(plan) != job["plan_sha256"]:
        raise ValueError("Job plan fingerprint differs.")
    output = args.results.resolve() / args.variant / args.job_id
    if args.phase == "validate":
        command = [sys.executable, "-B", str(EXP01 / "validate_results.py"), "--output", str(output)]
    else:
        if args.workers is None or args.workers < 1:
            raise ValueError("A positive --workers limit is required.")
        command = [sys.executable, "-B", str(EXP01 / "run_experiment.py"),
                   "--phase", args.phase, "--output", str(output), "--jobs", str(args.workers)]
        if args.baseline_dir:
            command.extend(["--baseline-dir", str(args.baseline_dir)])
        if args.phase == "preflight":
            if args.models is None:
                raise ValueError("--models is required for preflight.")
            if args.replications is not None:
                raise ValueError("--replications applies only to simulation.")
            command.extend(["--plan", str(plan), "--models", str(args.models)])
        else:
            command.append("--recovery")
            if args.replications is not None:
                command.extend(["--replications", str(args.replications)])
    subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
