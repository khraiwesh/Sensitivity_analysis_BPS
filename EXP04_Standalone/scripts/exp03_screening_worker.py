#!/usr/bin/env python3
"""Reconstruct one EXP03 job using its own original analysis package."""

import contextlib
import inspect
import json
import sys
from pathlib import Path


def main():
    import sitecustomize
    import prosimos.simulation_engine

    guard = Path(__file__).resolve().parent / "no_simulation_guard" / "sitecustomize.py"
    if (Path(sitecustomize.__file__).resolve() != guard
            or prosimos.simulation_engine.run_simulation is not sitecustomize._forbid_simulation):
        raise RuntimeError("The EXP04 no-simulation guard was not installed.")
    package, manifest, job_id, destination = sys.argv[1:]
    package = Path(package).resolve()
    sys.path.insert(0, str(package / "experiments" / "EXP03_morris_vs_sobol"))
    with contextlib.redirect_stdout(sys.stderr):
        from compare_jobs import _reconstruct
        from run_job import backend_simulate_samples, load_job, sha256, verify_preflight

        job, job_hash, manifest_hash = load_job(manifest, job_id)
        root = Path(job["output_dir"]).resolve()
        preflight_path = root / "preflight.json"
        execution_path = root / "execution.json"
        before = (sha256(preflight_path), sha256(execution_path))
        state = verify_preflight(job, job_hash, manifest_hash)
        result = _reconstruct(job, job_hash, manifest_hash)
        if load_job(manifest, job_id) != (job, job_hash, manifest_hash):
            raise ValueError("EXP03 job or job manifest changed during reconstruction.")
        if before != (sha256(preflight_path), sha256(execution_path)):
            raise ValueError("EXP03 run state changed during reconstruction.")
        if result["preflight_sha256"] != before[0] or result["execution_sha256"] != before[1]:
            raise ValueError("EXP03 run fingerprints differ.")
        if result["diagnostics"]["cases_not_reaching_end"] != 0:
            raise ValueError("EXP03 screening contains cases that did not reach an end event.")
        for key, expected in result["record_checksums"].items():
            replication, sample = key.split(":")
            path = root / "recovery_records" / f"replication_{replication}" / f"sample_{sample}.json"
            if sha256(path) != expected:
                raise ValueError("EXP03 recovery record changed during reconstruction.")
        payload = {
            "job": job,
            "job_sha256": job_hash,
            "manifest_sha256": manifest_hash,
            "source_package": str(package),
            "state": state,
            "result": result,
            "starting_at": inspect.signature(backend_simulate_samples).parameters["start_iso"].default,
        }
    Path(destination).write_text(json.dumps(payload, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main()
