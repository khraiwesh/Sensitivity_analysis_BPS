"""Create paired independent EXP02 job manifests without running simulations."""

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "EXP01_independent_seeds"))
from experiment_common import PACKAGE, load_plan, read_json, sha256, write_json
from split_jobs import create_jobs


def prepare_jobs(plan_path, output):
    plan_path = Path(plan_path).resolve()
    raw = read_json(plan_path)
    if "parameter_groups" in raw:
        raise ValueError("The common EXP02 plan must not select a single variant.")
    plan = load_plan(plan_path)
    if not plan.get("completion_diagnostics"):
        raise ValueError("EXP02 requires completion diagnostics.")
    output = Path(output).resolve()
    if output.is_relative_to(PACKAGE) or output.exists():
        raise ValueError("Choose a fresh output directory outside the package.")
    output.mkdir(parents=True)
    common = ["TRD", "AD", "RC", "AC", "RN"]
    manifests = {}
    for variant, groups in (("with_gateway", common + ["GW"]), ("without_gateway", common)):
        variant_plan = output / f"{variant}.json"
        write_json(variant_plan, {**raw, "parameter_groups": groups})
        create_jobs(variant_plan, output / variant)
        manifest_path = output / variant / "jobs.json"
        manifests[variant] = {
            "path": str(manifest_path.relative_to(output)),
            "sha256": sha256(manifest_path),
        }
    count = len(plan["datasets"]) * len(plan["combinations"])
    result = {
        "schema_version": 1,
        "common_plan_sha256": sha256(plan_path),
        "variants": manifests,
        "paired_job_count": count,
        "configurations": count * plan["trajectories"] * 13,
        "simulations": count * plan["trajectories"] * 13 * plan["replications"],
        "requested_cases": count * plan["trajectories"] * 13 * plan["replications"] * plan["cases"],
    }
    write_json(output / "paired_jobs.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = prepare_jobs(args.plan, args.output)
    print(f"Prepared {result['paired_job_count']} paired jobs; {result['simulations']} planned simulations.")


if __name__ == "__main__":
    main()
