"""Reconstruct EXP03 screening from its original, independently verified run."""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
GROUPS = {
    "Tasks and Resources Distributions": "TRD",
    "Arrival Distribution": "AD",
    "Resource Calendars": "RC",
    "Arrival Calendar": "AC",
    "Resource Numbers": "RN",
    "Gateways": "GW",
}
KPIS = {"cycle_time": "ACT", "processing_time": "APT", "waiting_time": "AWT"}
RELEVANT_FILES = (
    "backend/src/simulation_pipeline/configuration_g.py",
)
ADAPTER = "backend/src/simulation_pipeline/simulation/prosimos_simulator.py"
AUDITED_ADAPTER_PAIRS = {
    (
        "5e2deffbb3da76bde71133d64e35100ea6e3e0161f9a293e0d5957d06f977440",
        "dd0989308781b6d5b89e8794dd7af7e8a36a1b1bb2e3f4d489d7ab3299b65b03",
    ),
}
AUDITED_VALIDATORS = {
    "experiments/EXP03_morris_vs_sobol/compare_jobs.py": "043def43bca23da7031918fe52c6c3852a9ecb0d33bb7328adc2fe76b13a1379",
    "experiments/EXP03_morris_vs_sobol/run_job.py": "d2cf87f83d76777a24efb77e9caaac497553762c8a0c34db5f9cef5058ed1be2",
    "experiments/EXP03_morris_vs_sobol/comparison_metrics.py": "6daccbda4368b8b46db8bc07d647a6e84ab007092b9f9214fa4c1bb86c1bc28d",
    "experiments/EXP03_morris_vs_sobol/prepare_extension.py": "00427767ee8bbd8584dadf24bfafa3b233f62f2f65e9992a80ea55aa2ba5bf15",
    "experiments/EXP03_morris_vs_sobol/prepare_jobs.py": "306337595d39a0c2304c933aadbbcd3bb6ae5983b766a39345d61ab3db673b28",
    "experiments/EXP03_morris_vs_sobol/validate_preflight_pairs.py": "3d4e78bece8170ac78d35c712ae366ee18fb6670c370bb9c2174e34c4c57e1ca",
    "experiments/EXP01_independent_seeds/experiment_common.py": "d38e46ae5623173351f7fdf1bd4de353c861e511c7ef3c3e20856fd26cedef0a",
    "backend/src/simulation_pipeline/simulation/recovery_records.py": "c1251c986b9b5adf9423360aed27c61f65d1673ec05b19cf32b5f3cee26a85d5",
    "backend/src/sensitivity_analysis/morris_analysis.py": "bf50bc6767022311f17306b07e63a35222b6fb23886903e5bd1e033a05583c6d",
    "backend/src/sensitivity_analysis/sobol_analysis.py": "33edd2d5f3d2a2c899e1f9066288b1f5b5240b57dd726008659d14ee433bc3f0",
    "backend/src/sensitivity_analysis/read_sa_inputs.py": "3fda6f8acd94c85bb9d57cf358efce6975febc60cd37f760b7a62733fffbadc3",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _source_path(base: Path, value: Any) -> Path:
    if not isinstance(value, str) or not value:
        raise ValueError("EXP03 import descriptor contains a missing path.")
    path = Path(value)
    return (path if path.is_absolute() else base / path).resolve()


def _source_python_path(base: Path, value: Any) -> Path:
    if not isinstance(value, str) or not value:
        raise ValueError("EXP03 import descriptor contains a missing Python interpreter.")
    path = Path(value)
    return (path if path.is_absolute() else base / path).absolute()


def _verify_source_before_execution(package: Path, manifest: Path, job_id: str) -> None:
    jobs = json.loads(manifest.read_text(encoding="utf-8"))
    entries = [item for item in jobs["jobs"] if item.get("id") == job_id]
    if jobs.get("schema_version") != 1 or len(entries) != 1:
        raise ValueError("EXP03 job manifest is invalid or ambiguous.")
    job_path = (manifest.parent / entries[0]["path"]).resolve()
    if not job_path.is_relative_to(manifest.parent) or _sha256(job_path) != entries[0]["sha256"]:
        raise ValueError("EXP03 job fingerprint differs.")
    job = json.loads(job_path.read_text(encoding="utf-8"))
    state_path = Path(job["output_dir"]) / "preflight.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    if (state.get("status") != "preflight_passed" or state.get("job") != job
            or state.get("job_sha256") != _sha256(job_path)
            or state.get("manifest_sha256") != _sha256(manifest)):
        raise ValueError("EXP03 preflight does not match the job and manifest.")
    package_manifest = package / "package_manifest.json"
    if state["provenance"]["package_manifest_sha256"] != _sha256(package_manifest):
        raise ValueError("EXP03 source package manifest does not match the run.")
    inventory = json.loads(package_manifest.read_text(encoding="utf-8"))["files"]
    names = [entry["path"] for entry in inventory]
    if len(set(names)) != len(names):
        raise ValueError("EXP03 source package manifest contains duplicate paths.")
    import_roots = (
        "backend", "experiments/EXP01_independent_seeds",
        "experiments/EXP03_morris_vs_sobol",
    )
    code_suffixes = {".py", ".pyc", ".pyd", ".so"}
    expected_code = {
        name for name in names
        if any(name.startswith(root + "/") for root in import_roots)
        and Path(name).suffix in code_suffixes
    }
    actual_code = {
        path.relative_to(package).as_posix()
        for root in import_roots
        for path in (package / root).rglob("*")
        if path.is_file() and path.suffix in code_suffixes
        and not {".venv", "__pycache__", "outputs"}.intersection(path.relative_to(package).parts)
    }
    if actual_code != expected_code:
        raise ValueError("EXP03 importable source inventory differs from its manifest.")
    for entry in inventory:
        path = (package / entry["path"]).resolve()
        if (not path.is_relative_to(package) or not path.is_file()
                or path.stat().st_size != entry["size_bytes"] or _sha256(path) != entry["sha256"]):
            raise ValueError(f"EXP03 source package file differs: {entry['path']}")
    for name, fingerprint in state["provenance"]["source_sha256"].items():
        path = (package / name).resolve()
        if not path.is_relative_to(package) or _sha256(path) != fingerprint:
            raise ValueError(f"EXP03 run source fingerprint differs: {name}")
    for name, fingerprint in AUDITED_VALIDATORS.items():
        if _sha256(package / name) != fingerprint:
            raise ValueError(f"EXP03 validator or analysis source is not audited: {name}")


def _adapt_exp03(payload: dict[str, Any], manifest: Path) -> dict[str, Any]:
    job, state, result = payload["job"], payload["state"], payload["result"]
    if job.get("method") not in ("morris", "sobol"):
        raise ValueError("EXP03 screening method must be Morris or Sobol.")
    expected_groups = {"TRD", "AD", "RC", "AC", "RN"}
    if job.get("variant") == "with_gateway":
        expected_groups.add("GW")
    elif job.get("variant") != "without_gateway":
        raise ValueError("EXP03 gateway variant is invalid.")
    if set(job["parameter_groups"]) != expected_groups or len(job["parameter_groups"]) != len(expected_groups):
        raise ValueError("EXP03 group selection does not match the gateway variant.")
    if set(job["kpis"]) != set(KPIS) or job["completion_diagnostics"] is not True:
        raise ValueError("EXP03 KPI or completion-diagnostic contract differs.")
    if job["method"] == "morris" and job["morris_levels"] != 4:
        raise ValueError("EXP03 Morris levels differ.")
    if job["method"] == "sobol" and job["gateway_reference_morris_delta"] != 0.6:
        raise ValueError("EXP03 Sobol gateway reference step differs.")
    if result["diagnostics"]["cases_not_reaching_end"] != 0:
        raise ValueError("EXP03 screening contains incomplete cases.")
    if result["configurations"] != job["expected_configurations"]:
        raise ValueError("EXP03 configuration count differs.")
    count = result["configurations"] * result["replications"]
    if len(result["record_checksums"]) != count:
        raise ValueError("EXP03 recovery record set is incomplete.")
    if result["manifest_sha256"] != _sha256(manifest):
        raise ValueError("EXP03 job manifest changed.")

    source_hashes = state["provenance"]["source_sha256"]
    source_root = Path(payload["source_package"])
    relevant = list(RELEVANT_FILES)
    for folder in ("convert_samples", "extract_parameters"):
        directory = ROOT / "backend" / "src" / "simulation_pipeline" / folder
        relevant.extend(path.relative_to(ROOT).as_posix() for path in directory.rglob("*.py"))
    for relative in relevant:
        source = source_root / relative
        target = ROOT / relative
        if source_hashes.get(relative) != _sha256(source) or _sha256(source) != _sha256(target):
            raise ValueError(f"Relevant scientific source is unverified or differs: {relative}")
    source_adapter = _sha256(source_root / ADAPTER)
    target_adapter = _sha256(ROOT / ADAPTER)
    if (source_hashes.get(ADAPTER) != source_adapter
            or (source_adapter != target_adapter
                and (source_adapter, target_adapter) not in AUDITED_ADAPTER_PAIRS)):
        raise ValueError(f"Simulator adapter is unverified or differs: {ADAPTER}")
    version = state["environment"]["direct_versions"].get("prosimos")
    if not isinstance(version, str) or not version:
        raise ValueError("EXP03 simulator version is not recorded.")
    configuration_g = {
        **job["configuration_g"],
        "resource_allocation_seed": job["resource_allocation_seed"],
    }
    method = job["method"]
    metric = "mu_star" if method == "morris" else "ST"
    confidence = "mu_star_conf" if method == "morris" else "ST_conf"
    records = []
    for source_kpi, kpi in KPIS.items():
        indices = result["analysis"][source_kpi]
        scores, widths = indices[metric], indices[confidence]
        if set(scores) != set(widths) or {GROUPS.get(name) for name in scores} != expected_groups:
            raise ValueError(f"EXP03 {source_kpi} screening groups are incomplete.")
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
               for v in scores.values()):
            raise ValueError(f"EXP03 {source_kpi} screening has undefined indices.")
        ranking = []
        for name in sorted(scores, key=lambda group: (-scores[group], GROUPS[group])):
            width = widths[name]
            if width is not None and (isinstance(width, bool) or not isinstance(width, (int, float))
                                      or not math.isfinite(width) or width < 0):
                raise ValueError("EXP03 screening confidence half-width is invalid.")
            score = float(scores[name])
            ranking.append({
                "group": GROUPS[name],
                "rank": 1 + sum(float(other) > score for other in scores.values()),
                "score": score,
                "confidence_half_width": None if width is None else float(width),
            })
        records.append({
            "kpi": kpi,
            "screening_seed": job["sampling_seed"],
            "screening_view_id": result["job_sha256"],
            "screening_simulation_count": count,
            "screening_runtime_seconds": result["diagnostics"]["runtime_seconds"],
            "screening_runtime_scope": "sum_simulation_record_runtime",
            "group_rankings": ranking,
        })
    return {
        "schema_version": 1,
        "experiment": "EXP04_group_screening_provenance",
        "source_experiment": "EXP03",
        "source_analysis_id": job["id"],
        "source_manifest_path": str(manifest),
        "source_manifest_sha256": result["manifest_sha256"],
        "dataset": job["dataset"],
        "screening_method": method,
        "screening_metric": metric,
        "model_fingerprint": {
            "bpmn_sha256": job["model"]["bpmn_sha256"],
            "json_sha256": job["model"]["json_sha256"],
        },
        "settings": {
            "requested_cases": job["cases"],
            "starting_at": payload["starting_at"],
            "simulator": "Prosimos",
            "simulator_version": version,
            "configuration_g": configuration_g,
            "calendar_seed": job["calendar_seed"],
            "simulation_seeds": list(range(job["simulation_seed"], job["simulation_seed"] + result["replications"])),
            "replications": result["replications"],
        },
        "source_evidence": {
            "job_sha256": result["job_sha256"],
            "preflight_sha256": result["preflight_sha256"],
            "execution_sha256": result["execution_sha256"],
            "design_sha256": result["design_sha256"],
            "package_manifest_sha256": state["provenance"]["package_manifest_sha256"],
            "record_checksums": result["record_checksums"],
            "gateway_variant": job["variant"],
            "simulation_cost_overlap": "not_verified_across_experiments",
        },
        "records": records,
    }


def import_exp03(descriptor_path: Path) -> dict[str, Any]:
    descriptor_path = descriptor_path.resolve()
    descriptor = json.loads(descriptor_path.read_text(encoding="utf-8"))
    if descriptor.get("schema_version") != 1 or descriptor.get("format") != "exp03_recovery_job":
        raise ValueError("Only EXP03 recovery-job import descriptors are supported.")
    base = descriptor_path.parent
    package = _source_path(base, descriptor.get("source_package"))
    python = _source_python_path(base, descriptor.get("source_python"))
    manifest = _source_path(base, descriptor.get("jobs_manifest"))
    job_id = descriptor.get("job_id")
    if not isinstance(job_id, str) or not job_id:
        raise ValueError("EXP03 job_id is missing.")
    _verify_source_before_execution(package, manifest, job_id)
    guard = ROOT / "scripts" / "no_simulation_guard"
    worker = ROOT / "scripts" / "exp03_screening_worker.py"
    with tempfile.TemporaryDirectory(prefix="exp04-screening-") as directory:
        result_path = Path(directory) / "reconstruction.json"
        marker = Path(directory) / "simulation_attempted"
        environment = os.environ.copy()
        environment.update({
            "PYTHONPATH": str(guard),
            "SIMULATION_GUARD_MARKER": str(marker),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
        })
        try:
            process = subprocess.run(
                [str(python), "-B", str(worker), str(package), str(manifest), job_id, str(result_path)],
                capture_output=True, text=True, env=environment, check=False,
            )
        except OSError as error:
            raise ValueError(f"Cannot execute EXP03 Python interpreter {python}: {error}") from error
        if marker.exists():
            raise RuntimeError("EXP03 screening reconstruction attempted a simulation.")
        if process.returncode:
            raise ValueError(f"EXP03 source validation failed:\n{process.stderr.strip()}")
        payload = json.loads(result_path.read_text(encoding="utf-8"))
        _verify_source_before_execution(package, manifest, job_id)
        run = Path(payload["job"]["output_dir"])
        for name in ("preflight", "execution"):
            if _sha256(run / f"{name}.json") != payload["result"][f"{name}_sha256"]:
                raise ValueError(f"EXP03 {name} changed after reconstruction.")
        for key, fingerprint in payload["result"]["record_checksums"].items():
            replication, sample = key.split(":")
            record = run / "recovery_records" / f"replication_{replication}" / f"sample_{sample}.json"
            if _sha256(record) != fingerprint:
                raise ValueError("EXP03 recovery record changed after reconstruction.")
        return _adapt_exp03(payload, manifest)
