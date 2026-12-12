"""Export verified EXP03 Sobol indices and KPI vectors for convergence analysis.

Read-only: runs no simulations and changes no job files. For every finished job
in the given stage directories it uses the package's own verified reconstruction
(compare_jobs._reconstruct: checks preflight, execution, completion diagnostics and
every recovery record, follows extension references), then writes one compact JSON.

Usage (on the server, package venv active):
  python -B export_indices.py --runs ~/exp03-runs --output ~/exp03-runs/exports/<name>.json STAGE [STAGE ...]
"""

import argparse
import json
import sys
import time
from pathlib import Path

PACKAGE = Path.home() / "exp03-package"
EXP03 = PACKAGE / "experiments" / "EXP03_morris_vs_sobol"


def _setup_path(package):
    exp03 = Path(package) / "experiments" / "EXP03_morris_vs_sobol"
    for path in (exp03, exp03.parent / "EXP01_independent_seeds", Path(package) / "backend"):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))


def export_job(manifest, job_id):
    import compare_jobs
    from run_job import load_job, read_json
    job, job_hash, manifest_hash = load_job(manifest, job_id)
    execution = read_json(Path(job["output_dir"]) / "execution.json")
    if execution.get("status") != "finished":
        return {"job_id": job_id, "status": execution.get("status"), "skipped": True}
    start = time.time()
    result = compare_jobs._reconstruct(job, job_hash, manifest_hash)
    kpis = {metric: values["replications"][0]
            for metric, values in result["replication_kpi_variability"].items()}
    return {
        "job_id": job_id, "dataset": job["dataset"], "variant": job["variant"],
        "method": job["method"], "sampling_seed": job["sampling_seed"], "N": job["sample_size"],
        "groups": job["parameter_groups"], "cases": job["cases"],
        "configurations": result["configurations"], "replications": result["replications"],
        "job_sha256": job_hash, "manifest_sha256": manifest_hash,
        "preflight_sha256": result["preflight_sha256"], "execution_sha256": result["execution_sha256"],
        "design_sha256": result["design_sha256"],
        "execution_counts": result["execution_counts"],
        "execution_wall_seconds": result["execution_wall_seconds"],
        "simulation_runtime_seconds_sum": result["diagnostics"]["runtime_seconds"],
        "diagnostics": result["diagnostics"],
        "analysis": result["analysis"],          # per KPI: S1, S1_conf, ST, ST_conf, ST_minus_S1
        "kpi_avg_by_sample": kpis,               # per KPI: list of sample-level average KPI values
        "export_seconds": round(time.time() - start, 2),
    }


def export(runs, stages, output):
    from run_job import read_json
    runs = Path(runs).expanduser().resolve()
    rows, errors = [], []
    for stage in stages:
        manifest = runs / stage / "jobs" / "jobs.json"
        for entry in read_json(manifest)["jobs"]:
            try:
                row = export_job(manifest, entry["id"])
                row["stage"] = stage
                rows.append(row)
                status = "skipped" if row.get("skipped") else "ok"
                print(f"== EXPORT {stage} {entry['id']}: {status}", flush=True)
            except Exception as exc:  # report and continue with the other jobs
                errors.append({"stage": stage, "job_id": entry["id"], "error": repr(exc)})
                print(f"== EXPORT {stage} {entry['id']}: ERROR {exc!r}", flush=True)
    output = Path(output).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        json.dump({"schema_version": 1, "exported_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "jobs": rows, "errors": errors}, stream, indent=1, allow_nan=False)
    print(f"== WROTE {output} ({len(rows)} jobs, {len(errors)} errors)")
    return rows, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", default=str(Path.home() / "exp03-runs"))
    parser.add_argument("--package", default=str(PACKAGE))
    parser.add_argument("--output", required=True)
    parser.add_argument("stages", nargs="+")
    args = parser.parse_args()
    _setup_path(args.package)
    _, errors = export(args.runs, args.stages, args.output)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
