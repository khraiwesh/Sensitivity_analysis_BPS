"""Read-only validation of the original EXP02 pilot for offline comparison."""

import importlib.util
import inspect
from pathlib import Path

from experiment_common import recovery_context as historical_context
from validate_results import validate_recovery, validate_run
from run_job import (
    PACKAGE, backend_simulate_samples, load_samples, read_json, read_record,
    sample_identity, sha256, verify_preflight,
)


# Exact audited differences between the historical execution source and this
# development backend. Any subsequent change requires a new compatibility audit.
AUDITED_DIFFERENCES = {
    "backend/run_configuration_g.py": (
        "23ba429e28f6a46b112c1931eebf1eba0f8830a59f5e74b916c7b60f0435ee6f",
        "f0379bd4934b22620235c941d698c1aa6d7c532f296e81c4b6ab8836f2832573",
        "Sobol gateway exclusion validation; Morris path unchanged"),
    "backend/src/simulation_pipeline/run_simulation_pipeline.py": (
        "873409391baafb8caee7667704254274b7d7dfb7ece7c9af69d1654dbf469e2d",
        "ad4bef411966689aa429acd960b4a6252127957de8a6db8c212f1848312b5226",
        "Sobol gateway exclusion validation; Morris path unchanged"),
    "backend/src/simulation_pipeline/sampling/run_sampling.py": (
        "f54e60768de5e76c03dd961c82ffc6b720d5dfd5ff026e775eba7cd386501de7",
        "8ecd0fac42b290c3bfb486077bb1a27ba645ac20af477059bb06e3163f240f1c",
        "Adds Sobol gateway projection; Morris projection unchanged"),
    "backend/src/simulation_pipeline/sampling/sobol_gateway_projection.py": (
        None, "a2cba115fa534c348212977626b9a1656b81ffacc6f85ee146195d415b7315fe",
        "New Sobol gateway projection"),
    "backend/src/simulation_pipeline/simulation/recovery_records.py": (
        "f0a2dc29a1da04e39aca8d1c37fa66d8587f8fd5c085d59ca45c42f5b6e51413",
        "c1251c986b9b5adf9423360aed27c61f65d1673ec05b19cf32b5f3cee26a85d5",
        "Adds extension references and resident-file checks; historical v1 records remain validated"),
}
HISTORICAL_PACKAGE_SHA = "8ca5b53a672fc7009bc5f71e7bf507000932dad30ae46fde20529a48f31d81a5"
METRICS = ("cycle_time", "processing_time", "waiting_time")


def audit_sources(old, current):
    a, b = old["source_sha256"], current["source_sha256"]
    def relevant(path):
        return path.startswith("backend/") and not path.startswith("backend/tests/")
    differences = {}
    for path in sorted(filter(relevant, set(a) | set(b))):
        if a.get(path) != b.get(path):
            reviewed = AUDITED_DIFFERENCES.get(path)
            if reviewed is None or (a.get(path), b.get(path)) != reviewed[:2]:
                raise ValueError(f"Unaudited execution source difference: {path}")
            differences[path] = {"historical": a.get(path), "current": b.get(path),
                                 "assessment": reviewed[2]}
    for path in ("experiments/EXP01_independent_seeds/experiment_common.py",
                 "experiments/EXP01_independent_seeds/validate_results.py"):
        if path not in a or a[path] != b.get(path):
            raise ValueError(f"Historical validation source differs: {path}")
    return differences


def verify_original_package(root, provenance):
    root = Path(root).resolve()
    manifest_path = root / "package_manifest.json"
    if sha256(manifest_path) != HISTORICAL_PACKAGE_SHA or provenance["package_manifest_sha256"] != HISTORICAL_PACKAGE_SHA:
        raise ValueError("Historical package manifest fingerprint differs.")
    manifest = read_json(manifest_path)
    for entry in manifest["files"]:
        path = (root / entry["path"]).resolve()
        if not path.is_relative_to(root) or path.stat().st_size != entry["size_bytes"] or sha256(path) != entry["sha256"]:
            raise ValueError(f"Historical package file differs: {entry['path']}")
    for name, fingerprint in provenance["source_sha256"].items():
        path = (root / name).resolve()
        if not path.is_relative_to(root) or sha256(path) != fingerprint:
            raise ValueError(f"Historical source fingerprint differs: {name}")


def _historical_pair(jobs, results):
    path = PACKAGE / "experiments" / "EXP02_gateway_inclusion" / "validate_pairs.py"
    spec = importlib.util.spec_from_file_location("_historical_exp02_pairs", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.validate_pairs(jobs, results, complete=False)


def read_historical(jobs, results, evidence, original_package, current_jobs, analyze):
    jobs, results = Path(jobs).resolve(), Path(results).resolve()
    pair_validator = Path("experiments") / "EXP02_gateway_inclusion" / "validate_pairs.py"
    if sha256(PACKAGE / pair_validator) != sha256(Path(original_package) / pair_validator):
        raise ValueError("Historical paired validator source differs.")
    evidence_path = Path(evidence).resolve()
    evidence_data = read_json(evidence_path)
    if not evidence_data.get("valid") or len(evidence_data["paired_jobs"]) != 1:
        raise ValueError("Historical validation evidence is invalid.")
    for variant, count in (("with_gateway", 14), ("without_gateway", 12)):
        rows = evidence_data["variants"][variant]["jobs"]
        if len(rows) != 1 or not rows[0]["valid"] or rows[0]["successful"] != count:
            raise ValueError(f"Historical validation evidence is incomplete: {variant}")
    pair = _historical_pair(jobs, results)
    if len(pair["paired_jobs"]) != 1 or pair["paired_jobs"][0]["matched_samples"] != 12:
        raise ValueError("Historical paired design is incompatible.")
    output = {}
    old_provenance = old_environment = None
    for variant, count in (("with_gateway", 14), ("without_gateway", 12)):
        job, job_hash, manifest_hash = current_jobs[variant]
        current = verify_preflight(job, job_hash, manifest_hash)
        root = results / variant / pair["paired_jobs"][0]["id"]
        state = read_json(root / "preflight.json")
        execution = read_json(root / "execution.json")
        plan = state["plan"]
        if (state["status"] != "preflight_passed" or len(state["runs"]) != 1
                or execution["status"] != "finished" or execution.get("individual_recovery") is not True
                or execution["replications"] != 1 or len(execution["runs"]) != 1
                or execution["scheduled"] != count or execution["failed"] or execution["pending"]):
            raise ValueError(f"Historical execution is incomplete: {variant}")
        item, outcome = state["runs"][0], execution["runs"][0]
        if (item["dataset"] != "BPIC_2012" or plan["trajectories"] != 2 or plan["levels"] != 4
                or plan["cases"] != 100 or plan["replications"] != 1 or not plan["completion_diagnostics"]
                or set(plan["kpis"]) != set(METRICS)
                or (outcome["dataset"], outcome["id"], outcome["returncode"]) !=
                   (item["dataset"], item["id"], 0)):
            raise ValueError(f"Historical job identity differs: {variant}")
        if (job["method"] != "morris" or job["variant"] != variant
                or job["dataset"] != item["dataset"] or job["sample_size"] != plan["trajectories"]
                or job["morris_levels"] != plan["levels"]
                or job["cases"] != plan["cases"] or job["replications"] != 1
                or job["sampling_seed"] != item["morris_seed"]
                or job["calendar_seed"] != item["calendar_seed"]
                or job["simulation_seed"] != plan["simulation_seed"]
                or job["resource_allocation_seed"] != plan["resource_allocation_seed"]
                or job["configuration_g"] != plan["configuration_g"]
                or set(job["parameter_groups"]) != set(plan["parameter_groups"])
                or set(job["kpis"]) != set(plan["kpis"])
                or job["completion_diagnostics"] is not True):
            raise ValueError(f"Historical and current Morris settings differ: {variant}")
        model = state["models"][item["dataset"]]
        if any(model[k + "_sha256"] != job["model"][k + "_sha256"] for k in ("bpmn", "json")):
            raise ValueError(f"Historical model fingerprint differs: {variant}")
        if state["environment"] != current["environment"]:
            raise ValueError(f"Historical environment differs: {variant}")
        differences = audit_sources(state["provenance"], current["provenance"])
        if old_provenance is None:
            verify_original_package(original_package, state["provenance"])
            old_provenance, old_environment = state["provenance"], state["environment"]
        elif state["provenance"] != old_provenance or state["environment"] != old_environment:
            raise ValueError("Historical variant provenance differs.")
        old_allocation = Path(item["preflight"]) / f"allocation_seed_{plan['resource_allocation_seed']}"
        new_root = Path(job["output_dir"])
        new_allocation = new_root / "preflight" / f"allocation_seed_{job['resource_allocation_seed']}"
        sa = read_json(old_allocation / "sensitivity_analysis_inputs" / "sa_config.json")
        design = read_json(new_root / "expected_design.json")
        if (sa["problem"] != design["problem"] or sa["samples"] != design["samples"]
                or load_samples(old_allocation) != load_samples(new_allocation)):
            raise ValueError(f"Historical design or generated configurations differ: {variant}")
        validate_recovery(state, item, outcome, root, 1)
        checked = validate_run(item, plan, outcome)
        if not checked["valid"] or checked["successful"] != count:
            raise ValueError(f"Historical completion validation failed: {checked['errors']}")
        context = historical_context(state, item, root)
        start = inspect.signature(backend_simulate_samples).parameters["start_iso"].default
        if start != "2023-01-01T00:00:00+02:00":
            raise ValueError("Simulation start time differs from historical execution.")
        rows, checksums, runtimes, diagnostics = [], {}, {}, {}
        for sample in range(count):
            identity = sample_identity(context, sample, context["samples"][str(sample)], 1,
                                       plan["simulation_seed"], plan["cases"], start, True)
            path = Path(context["directory"]) / "replication_1" / f"sample_{sample}.json"
            payload = read_record(path, identity)
            rows.extend(payload["result"]["process_rows"])
            checksums[str(sample)] = sha256(path)
            runtimes[str(sample)] = payload["runtime_seconds"]
            diagnostics[str(sample)] = payload["result"]["completion_summary"]
        arrays = {}
        for metric in METRICS:
            selected = [row for row in rows if row["metric"] == metric]
            if len(selected) != count or {row["sample_id"] for row in selected} != set(range(count)):
                raise ValueError(f"Historical KPI coverage differs: {variant}/{metric}")
            arrays[metric] = [row["avg"] for row in sorted(selected, key=lambda row: row["sample_id"])]
        output[variant] = {
            "job_id": item["id"], "origin": "historical EXP02; not imported",
            "manifest_sha256": sha256(jobs / "paired_jobs.json"),
            "preflight_sha256": sha256(root / "preflight.json"),
            "execution_sha256": sha256(root / "execution.json"),
            "design_sha256": item["expected_design_sha256"],
            "sample_size": 2, "configurations": count, "replications": 1,
            "record_checksums": checksums, "record_runtime_seconds": runtimes,
            "execution_counts": {key: execution[key] for key in
                                 ("scheduled", "reused", "newly_executed", "failed", "invalidated")},
            "execution_wall_seconds": outcome["wall_seconds"],
            "diagnostics": diagnostics, "ordered_kpis": arrays,
            "provenance": state["provenance"], "environment": state["environment"],
            "model": model, "source_audit": differences,
            "analysis": analyze(rows, sa, "morris", plan["cases"]),
        }
    return output, {"historical_pair": pair, "historical_evidence_sha256": sha256(evidence_path)}
