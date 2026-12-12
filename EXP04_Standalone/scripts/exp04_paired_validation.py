#!/usr/bin/env python3
"""Prepare and, only with explicit approval, run isolated EXP03/EXP04 pairs."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any
from unittest.mock import patch

sys.dont_write_bytecode = True


EXP03_COMMIT = "9ec6516930eef2eb96448707a7721d325afa8e15"
EXP04_COMMIT = "c936d30624ecb8a660dc8da05d56faf021b7453a"
EXP04_PUBLISHED_MANIFEST_SHA256 = "3789ec258ac50cea991256970389d2d6d8fc82579bc54be4342c78d1269a40f0"
EXP04_ADAPTER_SHA256 = "dd0989308781b6d5b89e8794dd7af7e8a36a1b1bb2e3f4d489d7ab3299b65b03"
EXP04_ANALYSIS_SHA256 = "f3c80abad0fe8a5e7fd8b3d94b1e2a2de8da781b92d03010ed2f36a964bc233a"
EXP04_EXECUTION_SHA256 = "0716f3df6899cf04112688be8b60a55620e6b5f6c99cfd44d23aa9aee18c4eea"
EXP04_GENERATOR_SHA256 = "8172688915e5a232c189862e434c3eb4404c9f843c50c548202654a90915d6fc"
EXP04_MODELS_MANIFEST_SHA256 = "f17a20f27854e259862669c9ff68e37f9afa4e36c714cb96439704a4591e7dbc"
EXP04_LOCK_SHA256 = "064e596550e4b1cf49c93ae472ef220fee7b4c95ed6252ee55ee352394d67979"
EXP03_ADAPTER_SHA256 = "5e2deffbb3da76bde71133d64e35100ea6e3e0161f9a293e0d5957d06f977440"
EXP03_BASE_SHA256 = "29f72d064ce810d5f1325b8e9c5ac13d25b2e0677dbf5fbaad81c78e65540b9b"
EXP03_CALENDAR_SHA256 = "4318626ec5ab41b7218555d282360dc5ab01c66fbaca9210ff0b29deda0f47a9"
EXP03_STATS_SHA256 = "9270591612c26f4e2c349244640d8dabfb93df2a1ec641f52867d28fdbe78292"
EXP03_LOCK_SHA256 = "0bb770e53cfb138317cb06f8c7c3f9fdad62936b65968e7ea7b130066a13044e"
SIMULATE_SAMPLES_SHA256 = "d89a9b5d0618a8fd1d92081f75aa66599b99c74207582e542ccc8f3d81e40894"

_REQUIRED_EXP04_FILES = {
    "backend/src/simulation_pipeline/simulation/prosimos_simulator.py": EXP04_ADAPTER_SHA256,
    "backend/src/simulation_pipeline/simulation/simulate_samples.py": SIMULATE_SAMPLES_SHA256,
    "backend/src/simulation_pipeline/individual_parameter_analysis.py": EXP04_ANALYSIS_SHA256,
    "backend/src/simulation_pipeline/individual_parameter_execution.py": EXP04_EXECUTION_SHA256,
    "experiments/EXP04_individual_parameters/generate_exp04.py": EXP04_GENERATOR_SHA256,
    "models/model_manifest.json": EXP04_MODELS_MANIFEST_SHA256,
    "backend/requirements-lock.txt": EXP04_LOCK_SHA256,
}
_REQUIRED_EXP03_FILES = {
    "backend/src/simulation_pipeline/simulation/prosimos_simulator.py": EXP03_ADAPTER_SHA256,
    "backend/src/simulation_pipeline/simulation/simulate_samples.py": SIMULATE_SAMPLES_SHA256,
    "backend/src/simulation_pipeline/simulation/base_simulator.py": EXP03_BASE_SHA256,
    "backend/src/simulation_pipeline/simulation/prosimos_calendar_compat.py": EXP03_CALENDAR_SHA256,
    "backend/src/simulation_pipeline/simulation/prosimos_stats_compat.py": EXP03_STATS_SHA256,
    "backend/requirements-lock.txt": EXP03_LOCK_SHA256,
}
_KNOWN_LOCK_DIFFERENCES = {
    "docutils": ("0.23", "0.23.1"),
    "idna": ("3.20", "3.21"),
    "lazy-object-proxy": ("1.13.0", "1.13.1"),
    "sqlalchemy": ("2.1.9", "2.1.10"),
}
_KPI_FIELDS = {
    "ACT": "cycle_time",
    "APT": "processing_time",
    "AWT": "waiting_time",
}
_TOLERANCE = {"rel_tol": 1e-12, "abs_tol": 1e-9}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def require_external_output(path: Path, package_root: Path) -> Path:
    resolved = path.resolve()
    if _is_within(resolved, package_root):
        raise ValueError(f"Outputs must be outside the EXP04 package: {resolved}")
    return resolved


def _lock_versions(path: Path) -> dict[str, str]:
    versions = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "==" not in line:
            continue
        name, version = line.split("==", 1)
        name = re.split(r"[\[;<>=!~ ]", name, maxsplit=1)[0].strip().lower().replace("_", "-")
        versions[name] = version.strip()
    return versions


def verify_dependency_locks(exp03_root: Path, exp04_root: Path) -> dict[str, Any]:
    source_lock = exp03_root / "backend/requirements-lock.txt"
    target_lock = exp04_root / "backend/requirements-lock.txt"
    if sha256_file(source_lock) != EXP03_LOCK_SHA256:
        raise ValueError("EXP03 dependency lock differs from published commit 9ec6516.")
    if sha256_file(target_lock) != EXP04_LOCK_SHA256:
        raise ValueError("EXP04 dependency lock differs from published commit c936d30.")
    source, target = _lock_versions(source_lock), _lock_versions(target_lock)
    differences = {
        name: (source.get(name), target.get(name))
        for name in sorted(set(source) | set(target))
        if source.get(name) != target.get(name)
    }
    if differences != _KNOWN_LOCK_DIFFERENCES:
        raise ValueError(f"Unreviewed source/target lock differences: {differences}")
    return {
        "source_lock_sha256": EXP03_LOCK_SHA256,
        "target_lock_sha256": EXP04_LOCK_SHA256,
        "differences": {
            name: {"EXP03": pair[0], "EXP04": pair[1]}
            for name, pair in differences.items()
        },
        "policy": (
            "Run both adapters in one interpreter/environment satisfying the EXP04 "
            "lock exactly; record the four published EXP03-only pin deltas. Any "
            "other difference is a hard preflight failure."
        ),
    }


def verify_runtime_versions(exp04_root: Path) -> dict[str, str]:
    pinned = _lock_versions(exp04_root / "backend/requirements-lock.txt")
    for distribution, expected in pinned.items():
        try:
            actual = importlib.metadata.version(distribution)
        except importlib.metadata.PackageNotFoundError as exc:
            raise ValueError(
                f"Locked runtime dependency is not installed: {distribution}=={expected}"
            ) from exc
        if actual != expected:
            raise ValueError(
                f"Runtime dependency mismatch for {distribution}: "
                f"expected {expected!r}, found {actual!r}."
            )
    checked = {}
    for distribution in ("prosimos", "numpy", "pandas"):
        expected = pinned.get(distribution)
        actual = importlib.metadata.version(distribution)
        if expected is None or actual != expected:
            raise ValueError(
                f"Runtime dependency mismatch for {distribution}: "
                f"expected {expected!r}, found {actual!r}."
            )
        checked[distribution] = actual
    return checked


def verify_exp04_package(package_root: Path) -> dict[str, Any]:
    package_root = package_root.resolve()
    manifest_path = package_root / "package_sha256.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files = manifest.get("files")
    if not isinstance(files, dict):
        raise ValueError("EXP04 package fingerprint manifest is invalid.")
    actual_paths = {
        path.relative_to(package_root).as_posix()
        for path in package_root.rglob("*")
        if path.is_file() and path != manifest_path
    }
    if actual_paths != set(files):
        raise ValueError("EXP04 package inventory does not match its manifest.")
    if any(path.is_symlink() for path in package_root.rglob("*")):
        raise ValueError("EXP04 package contains a symlink.")
    for relative, expected in files.items():
        path = package_root / Path(relative)
        if path.is_symlink() or sha256_file(path) != expected:
            raise ValueError(f"EXP04 package file does not match its manifest: {relative}")
    verified = {}
    for relative, expected in _REQUIRED_EXP04_FILES.items():
        if files.get(relative) != expected:
            raise ValueError(f"Corrected package changes published execution source: {relative}")
        path = package_root / Path(relative)
        actual = sha256_file(path)
        if actual != expected:
            raise ValueError(f"EXP04 source file differs from c936d30: {relative}")
        verified[relative] = actual
    return {
        "base_commit": EXP04_COMMIT,
        "published_manifest_sha256": EXP04_PUBLISHED_MANIFEST_SHA256,
        "manifest_sha256": sha256_file(manifest_path),
        "verified_files": verified,
    }


def verify_exp03_source(source_root: Path) -> dict[str, Any]:
    source_root = source_root.resolve()
    head = subprocess.run(
        ["git", "-C", str(source_root), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if head != EXP03_COMMIT:
        raise ValueError(f"EXP03 source must be exactly {EXP03_COMMIT}; found {head}.")
    backend_status = subprocess.run(
        ["git", "-C", str(source_root), "status", "--porcelain",
         "--untracked-files=all", "--", "backend"],
        check=True, capture_output=True, text=True,
    ).stdout
    if backend_status.strip():
        raise ValueError("EXP03 backend has tracked changes or untracked files.")
    verified = {}
    for relative, expected in _REQUIRED_EXP03_FILES.items():
        path = source_root / Path(relative)
        actual = sha256_file(path)
        if actual != expected:
            raise ValueError(f"EXP03 source differs from published commit: {relative}")
        verified[relative] = actual
    return {"commit": head, "verified_files": verified}


def _load_generation_api(package_root: Path):
    backend = str(package_root / "backend")
    if backend not in sys.path:
        sys.path.insert(0, backend)
    experiments = str(package_root / "experiments/EXP04_individual_parameters")
    if experiments not in sys.path:
        sys.path.insert(0, experiments)
    import generate_exp04

    return generate_exp04


def _positive_multi_branch_gateway(
    config: dict[str, Any], baseline: dict[str, Any] | None = None
) -> str | None:
    baseline_gateways = {
        gateway["gateway_id"]: gateway.get("probabilities")
        for gateway in (baseline or {}).get("gateway_branching_probabilities", [])
    }
    for gateway in config.get("gateway_branching_probabilities", []) or []:
        positive = [
            item
            for item in gateway.get("probabilities", []) or []
            if float(item.get("value", 0.0)) > 0.0
        ]
        if len(positive) >= 3 and (
            baseline is None
            or gateway.get("probabilities") != baseline_gateways.get(gateway.get("gateway_id"))
        ):
            return str(gateway.get("gateway_id"))
    return None


def prepare_configurations(
    package_root: Path,
    output_root: Path,
    *,
    dataset: str = "ACR",
    cases: int = 100,
    simulation_seed: int = 100,
    sampling_seed: int = 100,
    calendar_seed: int = 100,
    start: str = "2023-01-01T00:00:00+02:00",
) -> dict[str, Any]:
    package_root = package_root.resolve()
    output_root = require_external_output(output_root, package_root)
    if output_root.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {output_root}")
    if isinstance(cases, bool) or cases < 1:
        raise ValueError("cases must be a positive integer.")
    provenance = verify_exp04_package(package_root)
    runtime = verify_runtime_versions(package_root)
    api = _load_generation_api(package_root)
    data, bpmn_path, fingerprint = api.load_dataset(dataset)
    model_manifest = json.loads(
        (package_root / "models/model_manifest.json").read_text(encoding="utf-8")
    )
    model_entry = model_manifest["models"][dataset]
    source_config_path = package_root / "models" / model_entry["json"]
    source_model_bytes = source_config_path.read_bytes()
    bpmn_bytes = bpmn_path.read_bytes()
    if hashlib.sha256(source_model_bytes).hexdigest() != fingerprint["json_sha256"]:
        raise ValueError("Source model JSON bytes do not match the model fingerprint.")
    if hashlib.sha256(bpmn_bytes).hexdigest() != fingerprint["bpmn_sha256"]:
        raise ValueError("Source BPMN bytes do not match the model fingerprint.")

    from src.simulation_pipeline.configuration_g import ConfigurationGMagnitudes
    from src.simulation_pipeline.individual_parameter_analysis import (
        build_individual_morris_design,
        extract_exp04_parameters,
        generate_individual_morris_configuration,
        iter_resource_number_intervention_configurations,
    )

    medium = ConfigurationGMagnitudes.from_mapping(api.MEDIUM_CONFIGURATION_G)
    extracted = extract_exp04_parameters(
        data, bpmn_path=bpmn_path, calendar_seed=calendar_seed
    )
    tables = extracted[0]
    configs: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    configs["baseline"] = (
        {"kind": "unmodified source-model configuration"},
        json.loads(source_model_bytes.decode("utf-8")),
    )
    gateway_id = None
    for group in ("TRD", "AD", "RC", "AC", "GW"):
        design = build_individual_morris_design(
            dataset=dataset,
            group=group,
            data=data,
            bpmn_path=bpmn_path,
            n_trajectories=1,
            seed=sampling_seed,
            calendar_seed=calendar_seed,
            configuration_g=medium,
            extracted_parameters=extracted,
        )
        selected = None
        for sample_index in range(design.configuration_count):
            candidate = generate_individual_morris_configuration(
                data, design, sample_index
            )
            if candidate == data:
                continue
            if group == "GW":
                gateway_id = _positive_multi_branch_gateway(candidate, data)
                if gateway_id is None:
                    continue
            selected = (sample_index, candidate)
            break
        if selected is None:
            raise ValueError(
                f"Could not generate a changed, valid representative configuration for {group}."
            )
        sample_index, config = selected
        configs[group] = (
            {
                "kind": "first deterministic changed Morris configuration",
                "group": group,
                "sampling_seed": sampling_seed,
                "calendar_seed": calendar_seed,
                "trajectory_count": 1,
                "sample_index": sample_index,
                "medium_configuration_g": api.MEDIUM_CONFIGURATION_G,
                **(
                    {"multi_positive_gateway_id": gateway_id}
                    if group == "GW"
                    else {}
                ),
            },
            config,
        )

    rn_rows = tables["resource_numbers"]
    rn_items = iter_resource_number_intervention_configurations(
        data,
        rn_rows,
        dataset=dataset,
        simulation_seeds=(simulation_seed,),
    )
    rn_baseline = next(rn_items)
    rn_intervention = next(rn_items, None)
    if rn_intervention is None:
        raise ValueError("No resource-number intervention was generated.")
    rn_metadata, rn_config = rn_intervention
    configs["RN"] = (
        {
            **rn_metadata,
            "kind": "first deterministic paired resource-number intervention",
            "simulation_seed": simulation_seed,
            "calendar_seed": calendar_seed,
        },
        rn_config,
    )
    if json.loads(source_model_bytes.decode("utf-8")) != rn_baseline[1]:
        raise ValueError("RN baseline does not equal source model configuration.")
    if gateway_id is None:
        raise ValueError(
            "The selected GW representative does not change a gateway with at least three positive branches."
        )

    output_root.mkdir(parents=True)
    model_dir = output_root / "models"
    config_dir = output_root / "configurations"
    model_dir.mkdir()
    config_dir.mkdir()
    model_target = model_dir / Path(model_entry["bpmn"]).name
    model_target.write_bytes(bpmn_bytes)
    baseline_target = config_dir / "baseline.json"
    baseline_target.write_bytes(source_model_bytes)

    cases_manifest = []
    for case_name, (metadata, config) in configs.items():
        config_path = baseline_target if case_name == "baseline" else config_dir / f"{case_name}.json"
        if case_name != "baseline":
            config_path.write_bytes(canonical_json(config))
        cases_manifest.append(
            {
                "case_name": case_name,
                "configuration_path": str(config_path.resolve()),
                "configuration_sha256": sha256_file(config_path),
                "model_path": str(model_target.resolve()),
                "model_sha256": sha256_file(model_target),
                "metadata": metadata,
            }
        )
    manifest = {
        "schema_version": 1,
        "prepared_only": True,
        "simulations_executed": False,
        "dataset": dataset,
        "dataset_count": 1,
        "configuration_count": len(cases_manifest),
        "configuration_names": [item["case_name"] for item in cases_manifest],
        "pair_count": len(cases_manifest),
        "requested_cases": cases,
        "simulation_seed": simulation_seed,
        "sampling_seed": sampling_seed,
        "calendar_seed": calendar_seed,
        "start": start,
        "replications": 1,
        "expected_simulation_invocations": 2 * len(cases_manifest),
        "requested_case_executions": 2 * len(cases_manifest) * cases,
        "model_json_sha256": fingerprint["json_sha256"],
        "model_bpmn_sha256": fingerprint["bpmn_sha256"],
        "source_configuration_sha256": hashlib.sha256(source_model_bytes).hexdigest(),
        "multi_positive_gateway_id": gateway_id,
        "configuration_g": api.MEDIUM_CONFIGURATION_G,
        "generation_api": {
            "load_dataset": "generate_exp04.load_dataset",
            "individual": "build_individual_morris_design + generate_individual_morris_configuration",
            "rn": "iter_resource_number_intervention_configurations",
            "morris_sample": "first changed row from deterministic T=1 design; configuration generation only",
        },
        "provenance": provenance,
        "runtime_versions_at_preparation": runtime,
        "cases": cases_manifest,
        "limitations": [
            "No simulation was executed during preparation.",
            "A T=1 sample is used only to deterministically generate representative configurations; it is not an EXP04 scientific design.",
            "The live check enables the existing per-case diagnostic capture; residual tokens are not measured.",
        ],
    }
    manifest_path = output_root / "paired_validation_manifest.json"
    manifest_path.write_bytes(canonical_json(manifest))
    return manifest


def _as_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _as_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_as_json(item) for item in value]
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _approximately_equal(left: Any, right: Any) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return math.isclose(float(left), float(right), **_TOLERANCE)
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(
            _approximately_equal(left[key], right[key]) for key in left
        )
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(
            _approximately_equal(a, b) for a, b in zip(left, right)
        )
    return left == right


def _process_kpis(result: dict[str, Any]) -> dict[str, Any]:
    rows = result.get("process_rows")
    if not isinstance(rows, list):
        return {}
    by_metric = {
        row.get("metric"): row
        for row in rows
        if isinstance(row, dict) and row.get("metric")
    }
    return {
        short: by_metric.get(metric, {}).get("avg")
        for short, metric in _KPI_FIELDS.items()
    }


def compare_adapter_results(
    original: dict[str, Any],
    standalone: dict[str, Any],
    *,
    requested_cases: int,
) -> dict[str, Any]:
    original_kpis = _process_kpis(original)
    standalone_kpis = _process_kpis(standalone)
    kpi_comparisons = {}
    for key in _KPI_FIELDS:
        left, right = original_kpis.get(key), standalone_kpis.get(key)
        kpi_comparisons[key] = {
            "EXP03": left,
            "EXP04": right,
            "available_both": left is not None and right is not None,
            "match": (
                _approximately_equal(left, right)
                if left is not None and right is not None
                else None
            ),
            "meaning": {
                "ACT": "process-level average cycle time",
                "APT": "process-level average processing time",
                "AWT": "process-level average waiting time",
            }[key],
        }

    left_cases = original.get("case_rows")
    right_cases = standalone.get("case_rows")
    case_comparison: dict[str, Any] = {
        "available_EXP03": isinstance(left_cases, list),
        "available_EXP04": isinstance(right_cases, list),
        "residual_tokens_available": False,
    }
    if isinstance(left_cases, list) and isinstance(right_cases, list):
        def case_map(rows):
            return {
                str(row.get("case_id")): row
                for row in rows
                if isinstance(row, dict) and row.get("case_id") is not None
            }

        left_map, right_map = case_map(left_cases), case_map(right_cases)
        common_ids = sorted(left_map.keys() & right_map.keys())
        row_fields = ("started_at", "completed_at", "cycle_time_s")
        per_field = {}
        for field in row_fields:
            pairs = [
                (left_map[case_id].get(field), right_map[case_id].get(field))
                for case_id in common_ids
                if left_map[case_id].get(field) is not None
                and right_map[case_id].get(field) is not None
            ]
            per_field[field] = {
                "comparable_rows": len(pairs),
                "match": all(_approximately_equal(a, b) for a, b in pairs)
                if pairs
                else None,
            }
        case_comparison.update(
            {
                "EXP03_rows": len(left_cases),
                "EXP04_rows": len(right_cases),
                "common_case_ids": len(common_ids),
                "same_case_id_set": left_map.keys() == right_map.keys(),
                "per_case_fields": per_field,
                "expected_cases_match": (
                    len(left_cases) == requested_cases
                    and len(right_cases) == requested_cases
                    and len(left_map) == requested_cases
                    and len(right_map) == requested_cases
                ),
            }
        )
    else:
        case_comparison["status"] = "case rows unavailable on at least one side"

    diagnostic_comparison = {}
    left_diagnostics = original.get("diagnostic_case_rows")
    right_diagnostics = standalone.get("diagnostic_case_rows")
    if isinstance(left_diagnostics, list) and isinstance(right_diagnostics, list):
        def diagnostic_map(rows):
            return {str(row["case_id"]): row for row in rows
                    if isinstance(row, dict) and row.get("case_id") is not None}

        left_map = diagnostic_map(left_diagnostics)
        right_map = diagnostic_map(right_diagnostics)
        for field in ("cycle_time_s", "processing_time_s", "waiting_time_s"):
            pairs = [
                (left_map[key].get(field), right_map[key].get(field))
                for key in left_map.keys() & right_map.keys()
                if left_map[key].get(field) is not None
                and right_map[key].get(field) is not None
            ]
            diagnostic_comparison[field] = {
                "comparable_rows": len(pairs),
                "match": len(left_diagnostics) == requested_cases
                and len(right_diagnostics) == requested_cases
                and len(left_map) == requested_cases
                and len(right_map) == requested_cases
                and left_map.keys() == right_map.keys()
                and len(pairs) == requested_cases
                and all(_approximately_equal(a, b) for a, b in pairs),
            }
    case_comparison["per_case_diagnostic_kpis"] = diagnostic_comparison

    left_summary = original.get("completion_summary")
    right_summary = standalone.get("completion_summary")
    common_summary = {}
    if isinstance(left_summary, dict) and isinstance(right_summary, dict):
        common_keys = sorted(left_summary.keys() & right_summary.keys())
        common_summary = {
            key: {
                "EXP03": _as_json(left_summary[key]),
                "EXP04": _as_json(right_summary[key]),
                "match": _approximately_equal(
                    _as_json(left_summary[key]), _as_json(right_summary[key])
                ),
            }
            for key in common_keys
        }
    warnings_left = _as_json(original.get(
        "simulation_warnings",
        left_summary.get("warnings", []) if isinstance(left_summary, dict) else [],
    ))
    warnings_right = _as_json(standalone.get(
        "simulation_warnings",
        right_summary.get("warnings", []) if isinstance(right_summary, dict) else [],
    ))
    errors_left = original.get("error")
    errors_right = standalone.get("error")

    def completed(summary):
        if not isinstance(summary, dict) or not isinstance(summary.get("kpi_case_counts"), dict):
            return False
        return (
            summary.get("requested_cases") == requested_cases
            and summary.get("generated_cases") == requested_cases
            and summary.get("cases_reaching_end") == requested_cases
            and summary.get("cases_not_reaching_end") == 0
            and all(summary["kpi_case_counts"].get(metric) == requested_cases
                    for metric in _KPI_FIELDS.values())
        )

    criteria = {
        "no_adapter_errors": not errors_left and not errors_right,
        "ACT_APT_AWT_available_and_match": all(
            value["available_both"] and value["match"] is True
            for value in kpi_comparisons.values()
        ),
        "warnings_match": warnings_left == warnings_right,
        "completion_summaries_available": (
            isinstance(left_summary, dict) and isinstance(right_summary, dict)
        ),
        "common_completion_summary_fields_match": all(
            item["match"] for item in common_summary.values()
        ),
        "all_cases_generated_completed_and_counted": all(
            completed(summary) for summary in (left_summary, right_summary)
        ),
        "case_rows_available_both_and_expected_count": (
            case_comparison.get("available_EXP03")
            and case_comparison.get("available_EXP04")
            and case_comparison.get("expected_cases_match", False)
        ),
        "common_case_rows_match": (
            case_comparison.get("same_case_id_set", False)
            and all(
                item["match"] is True and item["comparable_rows"] == requested_cases
                for item in case_comparison.get("per_case_fields", {}).values()
            )
        ),
        "per_case_ACT_APT_AWT_available_and_match": (
            len(diagnostic_comparison) == 3
            and all(item["match"] for item in diagnostic_comparison.values())
        ),
    }
    exp04_diagnostics = (
        right_summary.get("parallel_join_diagnostics")
        if isinstance(right_summary, dict)
        else None
    )
    diag_status = (
        exp04_diagnostics.get("status")
        if isinstance(exp04_diagnostics, dict)
        else None
    )
    criteria["EXP04_parallel_join_diagnostic_acceptable"] = (
        diag_status == "not_applicable"
        or (
            diag_status == "verified"
            and exp04_diagnostics.get("checked_cases") == requested_cases
        )
    )
    return {
        "process_kpis": kpi_comparisons,
        "case_rows": case_comparison,
        "completion_summaries": {
            "available_EXP03": isinstance(left_summary, dict),
            "available_EXP04": isinstance(right_summary, dict),
            "common_fields": common_summary,
            "EXP03_only_fields": sorted(
                (left_summary or {}).keys() - (right_summary or {}).keys()
            ) if isinstance(left_summary, dict) and isinstance(right_summary, dict) else [],
            "EXP04_only_fields": sorted(
                (right_summary or {}).keys() - (left_summary or {}).keys()
            ) if isinstance(left_summary, dict) and isinstance(right_summary, dict) else [],
            "parallel_join_diagnostics_EXP03": (
                left_summary.get("parallel_join_diagnostics")
                if isinstance(left_summary, dict)
                else None
            ),
            "parallel_join_diagnostics_EXP04": (
                right_summary.get("parallel_join_diagnostics")
                if isinstance(right_summary, dict)
                else None
            ),
            "residual_tokens_claim": "not measured or verified by this adapter comparison",
        },
        "warnings": {"EXP03": warnings_left, "EXP04": warnings_right, "match": warnings_left == warnings_right},
        "errors": {
            "EXP03": _as_json(errors_left),
            "EXP04": _as_json(errors_right),
            "same_error_text": errors_left == errors_right,
        },
        "acceptance_criteria": criteria,
        "accepted": all(criteria.values()),
    }


def _worker_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend-root", type=Path, required=True)
    parser.add_argument("--adapter", choices=("exp03", "exp04"), required=True)
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--execute-approved", action="store_true")
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--cases", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--expected-model-sha256", required=True)
    parser.add_argument("--expected-configuration-sha256", required=True)
    parser.add_argument("--result", type=Path, required=True)
    args = parser.parse_args(argv)
    backend = args.backend_root.resolve()
    sys.path = [
        item
        for item in sys.path
        if Path(item or os.getcwd()).resolve() != backend
        and "simulation_pipeline" not in item
    ]
    sys.path.insert(0, str(backend))
    actual_model_hash = sha256_file(args.model)
    actual_config_hash = sha256_file(args.configuration)
    if (
        actual_model_hash != args.expected_model_sha256
        or actual_config_hash != args.expected_configuration_sha256
    ):
        raise ValueError("Input model/configuration bytes changed before adapter launch.")
    from src.simulation_pipeline.simulation.prosimos_simulator import ProsimosSimulator
    from src.simulation_pipeline.simulation.simulate_samples import simulate_sample
    if args.adapter == "exp04":
        from src.simulation_pipeline.individual_parameter_execution import (
            _default_simulation_executor,
        )

    adapter_file = Path(
        sys.modules["src.simulation_pipeline.simulation.prosimos_simulator"].__file__
    ).resolve()
    expected_adapter_hash = (
        EXP03_ADAPTER_SHA256 if args.adapter == "exp03" else EXP04_ADAPTER_SHA256
    )
    if sha256_file(adapter_file) != expected_adapter_hash:
        raise ValueError(f"Loaded adapter does not match the {args.adapter} published pin.")
    if args.preflight:
        envelope = {
            "adapter": args.adapter,
            "adapter_path": str(adapter_file),
            "adapter_sha256": sha256_file(adapter_file),
            "python": sys.version,
            "versions": {
                name: importlib.metadata.version(name)
                for name in ("prosimos", "numpy", "pandas")
            },
            "environment_sha256": os.environ.get(
                "EXP04_PAIRED_ENVIRONMENT_SHA256"
            ),
            "model_sha256_before": actual_model_hash,
            "configuration_sha256_before": actual_config_hash,
            "model_sha256_after": sha256_file(args.model),
            "configuration_sha256_after": sha256_file(args.configuration),
            "preflight_only": True,
            "simulation_executed": False,
        }
        args.result.write_bytes(canonical_json(envelope))
        return 0
    if not args.execute_approved or not os.environ.get("EXP04_PAIRED_EXECUTION_APPROVAL"):
        raise PermissionError("Paired worker requires the approved parent execution.")
    sample_data = json.loads(args.configuration.read_text(encoding="utf-8"))
    observed_configurations = []
    original_simulate = ProsimosSimulator.simulate
    diagnostics_dir = args.result.parent / f"{args.result.stem}_diagnostics"

    def observe_simulation(simulator, *args, **kwargs):
        path = Path(kwargs["json_path"])
        if json.loads(path.read_text(encoding="utf-8")) != sample_data:
            raise ValueError("Execution wrapper changed the prepared configuration.")
        observed_configurations.append(sha256_file(path))
        kwargs.update({
            "capture_diagnostics": True,
            "diagnostics_dir": str(diagnostics_dir),
            "sample_id": 0,
            "configuration_sha256": actual_config_hash,
        })
        return original_simulate(simulator, *args, **kwargs)

    with patch.object(ProsimosSimulator, "simulate", observe_simulation):
        if args.adapter == "exp03":
            result = simulate_sample(
                sample_id=0, sample_data=sample_data, bpmn_path=args.model,
                total_cases=args.cases, start_iso=args.start, simulation_seed=args.seed,
                configuration_sha256=args.expected_configuration_sha256,
                capture_completion_summary=True,
            )
        else:
            result = _default_simulation_executor(
                sample_id=0, sample_data=sample_data, bpmn_path=str(args.model),
                requested_cases=args.cases, starting_at=args.start,
                simulation_seed=args.seed,
                configuration_sha256=args.expected_configuration_sha256,
            )
    if len(observed_configurations) != 1:
        raise RuntimeError("Execution wrapper did not make exactly one simulator call.")
    if result.get("error"):
        raise RuntimeError(f"Adapter execution failed: {result['error']}")
    diagnostic_manifest = result.get("diagnostic_manifest")
    if not isinstance(diagnostic_manifest, dict):
        raise ValueError("Adapter did not produce the requested per-case diagnostics.")
    summary = diagnostic_manifest["summary"]
    summary_path = diagnostics_dir / "diagnostics_summary.json"
    if sha256_file(summary_path) != diagnostic_manifest["summary_sha256"]:
        raise ValueError("Per-case diagnostic summary checksum mismatch.")
    for name in ("cases.parquet", "events.parquet"):
        if sha256_file(diagnostics_dir / name) != summary["files"][name]["sha256"]:
            raise ValueError(f"Per-case diagnostic checksum mismatch: {name}")
    import pandas as pd

    diagnostic_cases = pd.read_parquet(diagnostics_dir / "cases.parquet")
    if len(diagnostic_cases) != args.cases:
        raise ValueError("Per-case diagnostic row count differs from requested cases.")
    result["diagnostic_case_rows"] = diagnostic_cases.to_dict(orient="records")
    envelope = {
        "adapter": args.adapter,
        "adapter_path": str(adapter_file),
        "adapter_sha256": sha256_file(adapter_file),
        "python": sys.version,
        "environment_sha256": os.environ.get(
            "EXP04_PAIRED_ENVIRONMENT_SHA256"
        ),
        "versions": {
            name: importlib.metadata.version(name)
            for name in ("prosimos", "numpy", "pandas")
        },
        "model_sha256_before": actual_model_hash,
        "configuration_sha256_before": actual_config_hash,
        "model_sha256_after": sha256_file(args.model),
        "configuration_sha256_after": sha256_file(args.configuration),
        "simulation_configuration_sha256": observed_configurations[0],
        "simulation_call": {
            "cases": args.cases,
            "seed": args.seed,
            "start": args.start,
        },
        "result": _as_json(result),
    }
    args.result.write_bytes(canonical_json(envelope))
    return 0


def run_paired_validation(
    package_root: Path,
    source_root: Path,
    prepared_root: Path,
    output_root: Path,
    *,
    allow_simulation: bool = False,
    approval_reference: str | None = None,
    accept_known_lock_difference: bool = False,
    timeout_seconds: int = 7200,
) -> dict[str, Any]:
    package_root, source_root = package_root.resolve(), source_root.resolve()
    prepared_root = prepared_root.resolve()
    output_root = require_external_output(output_root, package_root)
    if not allow_simulation or not approval_reference or not approval_reference.strip():
        raise PermissionError(
            "Live simulations require --allow-simulation and a separately approved "
            "--approval-reference. No simulation was started."
        )
    if os.environ.get("SIMULATION_GUARD_MARKER") or "no_simulation_guard" in os.environ.get(
        "PYTHONPATH", ""
    ).lower():
        raise PermissionError(
            "The live comparison must not inherit the no-simulation guard. "
            "Remove it only after separate written simulation approval."
        )
    if output_root.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {output_root}")
    if _is_within(output_root, source_root) or _is_within(output_root, prepared_root):
        raise ValueError("Results must be outside the EXP03 source and prepared inputs.")
    provenance = verify_exp04_package(package_root)
    source_provenance = verify_exp03_source(source_root)
    dependency_policy = verify_dependency_locks(source_root, package_root)
    if not accept_known_lock_difference:
        raise PermissionError(
            "Published EXP03/EXP04 lockfiles differ at four pinned versions; review "
            "the documented policy and pass --accept-known-lock-difference."
        )
    runtime = verify_runtime_versions(package_root)
    manifest_path = prepared_root / "paired_validation_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("simulations_executed") is not False:
        raise ValueError("Prepared manifest is not a preparation-only input.")
    names = ["baseline", "TRD", "AD", "RC", "AC", "GW", "RN"]
    cases = manifest.get("cases")
    if (
        not isinstance(cases, list)
        or len(cases) != 7
        or [case.get("case_name") for case in cases if isinstance(case, dict)] != names
        or manifest.get("configuration_names") != names
        or manifest.get("configuration_count") != 7
        or manifest.get("pair_count") != 7
        or manifest.get("expected_simulation_invocations") != 14
        or not isinstance(manifest.get("requested_cases"), int)
        or isinstance(manifest["requested_cases"], bool)
        or not 1 <= manifest["requested_cases"] <= 100
        or manifest.get("requested_case_executions") != 14 * manifest["requested_cases"]
    ):
        raise ValueError("Prepared input does not match the bounded seven-pair budget.")
    for case in cases:
        model, config = Path(case["model_path"]), Path(case["configuration_path"])
        if not _is_within(model, prepared_root) or not _is_within(config, prepared_root):
            raise ValueError("Prepared input paths must stay inside the preparation directory.")
        if sha256_file(model) != case["model_sha256"] or sha256_file(config) != case["configuration_sha256"]:
            raise ValueError(f"Prepared input hash mismatch for {case['case_name']}.")
    baseline = json.loads(Path(cases[0]["configuration_path"]).read_text(encoding="utf-8"))
    gateway = json.loads(Path(cases[5]["configuration_path"]).read_text(encoding="utf-8"))
    if _positive_multi_branch_gateway(gateway, baseline) != manifest.get("multi_positive_gateway_id"):
        raise ValueError("Prepared GW configuration must change a gateway with at least three positive branches.")
    output_root.mkdir(parents=True)

    common_env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "SIMULATION_GUARD_MARKER"):
        common_env.pop(key, None)
    common_env["PYTHONNOUSERSITE"] = "1"
    common_env["PYTHONDONTWRITEBYTECODE"] = "1"
    common_env["EXP04_PAIRED_EXECUTION_APPROVAL"] = approval_reference
    temp_root = output_root / "worker_tmp"
    temp_root.mkdir()
    common_env["TMP"] = str(temp_root)
    common_env["TEMP"] = str(temp_root)
    common_env["TMPDIR"] = str(temp_root)
    environment_for_fingerprint = {
        key: value for key, value in common_env.items() if key != "PYTHONPATH"
    }
    environment_sha256 = hashlib.sha256(
        canonical_json(environment_for_fingerprint)
    ).hexdigest()
    common_env["EXP04_PAIRED_ENVIRONMENT_SHA256"] = environment_sha256
    if not manifest.get("cases"):
        raise ValueError("Prepared manifest contains no comparison cases.")
    preflight_case = manifest["cases"][0]
    preflight_inputs = (
        Path(preflight_case["model_path"]),
        Path(preflight_case["configuration_path"]),
        preflight_case["model_sha256"],
        preflight_case["configuration_sha256"],
    )
    preflight_results = {}
    for side, root in (("EXP03", source_root), ("EXP04", package_root)):
        adapter_name = "exp03" if side == "EXP03" else "exp04"
        backend = root / "backend"
        preflight_result = output_root / f"preflight_{side.lower()}.json"
        env = common_env.copy()
        env["PYTHONPATH"] = str(backend)
        command = [
            sys.executable,
            str(Path(__file__).resolve()),
            "__worker",
            "--backend-root",
            str(backend),
            "--adapter",
            adapter_name,
            "--preflight",
            "--model",
            str(preflight_inputs[0]),
            "--configuration",
            str(preflight_inputs[1]),
            "--cases",
            str(manifest["requested_cases"]),
            "--seed",
            str(manifest["simulation_seed"]),
            "--start",
            manifest["start"],
            "--expected-model-sha256",
            preflight_inputs[2],
            "--expected-configuration-sha256",
            preflight_inputs[3],
            "--result",
            str(preflight_result),
        ]
        completed = subprocess.run(
            command,
            cwd=str(output_root),
            env=env,
            capture_output=True,
            text=True,
            timeout=min(timeout_seconds, 300),
            check=False,
        )
        (output_root / f"preflight_{side.lower()}.stdout.log").write_text(
            completed.stdout, encoding="utf-8"
        )
        (output_root / f"preflight_{side.lower()}.stderr.log").write_text(
            completed.stderr, encoding="utf-8"
        )
        if completed.returncode != 0 or not preflight_result.is_file():
            raise RuntimeError(f"{side} isolated adapter preflight failed.")
        envelope = json.loads(preflight_result.read_text(encoding="utf-8"))
        if (
            envelope.get("preflight_only") is not True
            or envelope.get("simulation_executed") is not False
            or envelope.get("adapter_sha256")
            != (
                EXP03_ADAPTER_SHA256
                if side == "EXP03"
                else EXP04_ADAPTER_SHA256
            )
            or envelope.get("versions") != runtime
            or envelope.get("environment_sha256") != environment_sha256
        ):
            raise ValueError(f"{side} isolated adapter preflight identity mismatch.")
        preflight_results[side] = envelope
    if preflight_results["EXP03"]["python"] != preflight_results["EXP04"]["python"]:
        raise ValueError("The paired workers do not use the same Python runtime.")
    comparisons = []
    for case in manifest["cases"]:
        model = Path(case["model_path"])
        config = Path(case["configuration_path"])
        model_hash = case["model_sha256"]
        config_hash = case["configuration_sha256"]
        if sha256_file(model) != model_hash or sha256_file(config) != config_hash:
            raise ValueError(f"Prepared input hash mismatch for {case['case_name']}.")
        sides = {}
        simulation_configuration_hashes = {}
        for side, root in (("EXP03", source_root), ("EXP04", package_root)):
            adapter_name = "exp03" if side == "EXP03" else "exp04"
            backend = root / "backend"
            side_result = output_root / f"{case['case_name']}_{side.lower()}.json"
            env = common_env.copy()
            env["PYTHONPATH"] = str(backend)
            command = [
                sys.executable,
                str(Path(__file__).resolve()),
                "__worker",
                "--backend-root",
                str(backend),
                "--adapter",
                adapter_name,
                "--execute-approved",
                "--model",
                str(model),
                "--configuration",
                str(config),
                "--cases",
                str(manifest["requested_cases"]),
                "--seed",
                str(manifest["simulation_seed"]),
                "--start",
                manifest["start"],
                "--expected-model-sha256",
                model_hash,
                "--expected-configuration-sha256",
                config_hash,
                "--result",
                str(side_result),
            ]
            completed = subprocess.run(
                command,
                cwd=str(output_root),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            (output_root / f"{case['case_name']}_{side.lower()}.stdout.log").write_text(
                completed.stdout, encoding="utf-8"
            )
            (output_root / f"{case['case_name']}_{side.lower()}.stderr.log").write_text(
                completed.stderr, encoding="utf-8"
            )
            if not side_result.is_file():
                raise RuntimeError(
                    f"{side} worker produced no result for {case['case_name']} "
                    f"(exit {completed.returncode})."
                )
            envelope = json.loads(side_result.read_text(encoding="utf-8"))
            if completed.returncode != 0:
                raise RuntimeError(
                    f"{side} worker failed for {case['case_name']}: "
                    f"{completed.stderr[-2000:]}"
                )
            if (
                envelope["model_sha256_before"] != model_hash
                or envelope["configuration_sha256_before"] != config_hash
                or envelope["model_sha256_after"] != model_hash
                or envelope["configuration_sha256_after"] != config_hash
                or envelope["simulation_call"]
                != {
                    "cases": manifest["requested_cases"],
                    "seed": manifest["simulation_seed"],
                    "start": manifest["start"],
                }
            ):
                raise ValueError(f"{side} worker input/run identity mismatch.")
            if envelope["versions"] != runtime:
                raise ValueError(f"{side} worker runtime differs from shared preflight.")
            if envelope["environment_sha256"] != environment_sha256:
                raise ValueError(f"{side} worker environment differs from its paired environment.")
            sides[side] = envelope["result"]
            simulation_configuration_hashes[side] = envelope["simulation_configuration_sha256"]
        if simulation_configuration_hashes["EXP03"] != simulation_configuration_hashes["EXP04"]:
            raise ValueError("The simulation wrappers wrote different configuration bytes.")
        compared = compare_adapter_results(
            sides["EXP03"], sides["EXP04"], requested_cases=manifest["requested_cases"]
        )
        comparisons.append(
            {
                "case_name": case["case_name"],
                "configuration_sha256": config_hash,
                "simulation_configuration_sha256": simulation_configuration_hashes["EXP03"],
                "model_sha256": model_hash,
                "metadata": case["metadata"],
                "EXP03": sides["EXP03"],
                "EXP04": sides["EXP04"],
                "comparison": compared,
            }
        )
    if verify_exp03_source(source_root) != source_provenance:
        raise ValueError("Pinned EXP03 source changed during paired execution.")
    if verify_exp04_package(package_root) != provenance:
        raise ValueError("Pinned EXP04 source changed during paired execution.")
    report = {
        "schema_version": 1,
        "experiment": "EXP04 paired adapter validation",
        "completed": True,
        "approval_reference": approval_reference,
        "source_provenance": source_provenance,
        "target_provenance": provenance,
        "dependency_policy": dependency_policy,
        "runtime_versions": runtime,
        "locked_distribution_count": len(
            _lock_versions(package_root / "backend/requirements-lock.txt")
        ),
        "python_executable": sys.executable,
        "python_version": sys.version,
        "paired_environment_sha256_excluding_import_path": environment_sha256,
        "isolated_preflight": {
            side: {
                "adapter_path": item["adapter_path"],
                "adapter_sha256": item["adapter_sha256"],
                "simulation_executed": item["simulation_executed"],
            }
            for side, item in preflight_results.items()
        },
        "input_manifest_sha256": sha256_file(manifest_path),
        "dataset_count": manifest["dataset_count"],
        "configuration_count": manifest["configuration_count"],
        "pair_count": len(comparisons),
        "simulation_invocations": 2 * len(comparisons),
        "requested_case_executions": 2 * len(comparisons) * manifest["requested_cases"],
        "cases": manifest["requested_cases"],
        "simulation_seed": manifest["simulation_seed"],
        "sampling_seed": manifest["sampling_seed"],
        "calendar_seed": manifest["calendar_seed"],
        "start": manifest["start"],
        "accepted_pair_count": sum(
            item["comparison"]["accepted"] for item in comparisons
        ),
        "all_pairs_accepted": all(item["comparison"]["accepted"] for item in comparisons),
        "residual_tokens": "not measured or verified",
        "per_case_kpis": "diagnostic ACT, APT and AWT compared for every case",
        "comparisons": comparisons,
    }
    (output_root / "paired_validation_results.json").write_bytes(canonical_json(report))
    return report


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare", help="Generate deterministic configs only.")
    prepare.add_argument("--package-root", type=Path, required=True)
    prepare.add_argument("--output", type=Path, required=True)
    prepare.add_argument("--dataset", default="ACR")
    prepare.add_argument("--cases", type=int, default=100)
    prepare.add_argument("--simulation-seed", type=int, default=100)
    prepare.add_argument("--sampling-seed", type=int, default=100)
    prepare.add_argument("--calendar-seed", type=int, default=100)
    prepare.add_argument("--start", default="2023-01-01T00:00:00+02:00")
    compare = commands.add_parser("compare", help="Run approved paired simulations.")
    compare.add_argument("--package-root", type=Path, required=True)
    compare.add_argument("--source-root", type=Path, required=True)
    compare.add_argument("--prepared", type=Path, required=True)
    compare.add_argument("--output", type=Path, required=True)
    compare.add_argument("--allow-simulation", action="store_true")
    compare.add_argument("--approval-reference")
    compare.add_argument("--accept-known-lock-difference", action="store_true")
    compare.add_argument("--timeout-seconds", type=int, default=7200)
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "__worker":
        return _worker_main(argv[1:])
    args = _parser().parse_args(argv)
    if args.command == "prepare":
        manifest = prepare_configurations(
            args.package_root,
            args.output,
            dataset=args.dataset,
            cases=args.cases,
            simulation_seed=args.simulation_seed,
            sampling_seed=args.sampling_seed,
            calendar_seed=args.calendar_seed,
            start=args.start,
        )
        print(json.dumps(manifest, indent=2, ensure_ascii=False))
        return 0
    report = run_paired_validation(
        args.package_root,
        args.source_root,
        args.prepared,
        args.output,
        allow_simulation=args.allow_simulation,
        approval_reference=args.approval_reference,
        accept_known_lock_difference=args.accept_known_lock_difference,
        timeout_seconds=args.timeout_seconds,
    )
    print(json.dumps({key: value for key, value in report.items() if key != "comparisons"}, indent=2))
    return 0 if report["all_pairs_accepted"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
