"""Prepare independent single-dataset, single-seed-pair EXP01 plans."""

import argparse
from pathlib import Path

from experiment_common import PACKAGE, load_plan, sha256, write_json


def create_jobs(plan_path, output):
    plan_path = Path(plan_path).resolve()
    plan = load_plan(plan_path)
    output = Path(output).resolve()
    if output.is_relative_to(PACKAGE):
        raise ValueError("Choose a job directory outside the standalone package")
    if output.exists():
        raise FileExistsError(f"Job directory already exists: {output}")
    output.mkdir(parents=True)
    jobs = []
    for dataset in plan["datasets"]:
        for pair in plan["combinations"]:
            job_id = f"{dataset}_m{pair['morris_seed']}_c{pair['calendar_seed']}"
            if not all(c.isalnum() or c in "_-" for c in job_id):
                raise ValueError(f"Invalid dataset or job identifier: {job_id}")
            job_plan = {key: value for key, value in plan.items()
                        if key not in ("combinations", "run_configs", "morris_seeds", "calendar_seeds")}
            job_plan.update(name=job_id, datasets=[dataset],
                            morris_seeds=[pair["morris_seed"]],
                            calendar_seeds=[pair["calendar_seed"]])
            path = output / f"{job_id}.json"
            write_json(path, job_plan)
            jobs.append({"id": job_id, "dataset": dataset,
                         "morris_seed": pair["morris_seed"],
                         "calendar_seed": pair["calendar_seed"],
                         "plan": path.name, "plan_sha256": sha256(path)})
    manifest = {"schema_version": 1, "plan_sha256": sha256(plan_path),
                "job_count": len(jobs), "jobs": jobs}
    write_json(output / "jobs.json", manifest)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = create_jobs(args.plan, args.output)
    print(f"Prepared {manifest['job_count']} independent job plans; no simulations were run.")


if __name__ == "__main__":
    main()
