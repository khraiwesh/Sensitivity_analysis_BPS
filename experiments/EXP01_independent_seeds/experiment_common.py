"""Shared EXP01 plan, fingerprint and generated-design checks."""

import hashlib
import importlib.metadata
import itertools
import json
import math
import platform
from pathlib import Path
import subprocess
import sys

import numpy as np

EXPERIMENT = Path(__file__).resolve().parent
PACKAGE = EXPERIMENT.parents[1]
BASELINE_HASH = "1eeecf2008841595beae18928af38526f65f036b4bbb32de7aae24e078c80923"
GROUPS = {
    "Gateways", "Tasks and Resources Distributions", "Arrival Calendar",
    "Resource Calendars", "Arrival Distribution", "Resource Numbers",
}

def plan_groups(plan):
    selection = plan.get("parameter_groups", ["TRD", "AD", "RC", "AC", "RN", "GW"])
    if not isinstance(selection, list) or not all(isinstance(item, str) for item in selection):
        raise ValueError("parameter_groups must be a list of group identifiers")
    shared = {"TRD", "AD", "RC", "AC", "RN"}
    if len(selection) != len(set(selection)) or set(selection) not in (shared, shared | {"GW"}):
        raise ValueError("parameter_groups must contain TRD, AD, RC, AC and RN, optionally GW")
    return GROUPS if "GW" in selection else GROUPS - {"Gateways"}


def points_per_trajectory(plan):
    return len(plan_groups(plan)) + 1


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_inventory(root, manifest):
    entries = manifest["files"]
    names = [entry["path"] for entry in entries]
    if len(set(names)) != len(names):
        raise ValueError("Manifest contains duplicate paths")
    excluded = {".git", ".venv", "__pycache__", "outputs", "node_modules"}
    actual = {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and path.name != "package_manifest.json"
        and not any(part in excluded for part in path.relative_to(root).parts)
        and path.suffix != ".pyc"
    }
    if set(names) != actual:
        raise ValueError(f"Manifest inventory differs: missing={set(names) - actual}, extra={actual - set(names)}")
    for entry in entries:
        path = (root / entry["path"]).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file():
            raise ValueError(f"Missing or invalid manifest path: {entry['path']}")
        if path.stat().st_size != entry["size_bytes"] or sha256(path) != entry["sha256"]:
            raise ValueError(f"Manifest mismatch: {entry['path']}")


def check_package_and_baseline(baseline_dir=None):
    embedded = EXPERIMENT / "baseline_v1_manifest.json"
    if sha256(embedded) != BASELINE_HASH:
        raise ValueError("Embedded version 1.0 manifest fingerprint differs")
    baseline_status = "archived manifest verified; baseline files not provided"
    if baseline_dir is not None:
        baseline = Path(baseline_dir).resolve()
        if sha256(baseline / "package_manifest.json") != BASELINE_HASH:
            raise ValueError("Frozen baseline manifest fingerprint differs")
        verify_inventory(baseline, read_json(embedded))
        baseline_status = "all frozen baseline manifest files verified"
    package_manifest = PACKAGE / "package_manifest.json"
    verify_inventory(PACKAGE, read_json(package_manifest))
    return {
        "baseline_manifest_sha256": BASELINE_HASH,
        "baseline_verification": baseline_status,
        "package_manifest_sha256": sha256(package_manifest),
        "source_sha256": {
            path.relative_to(PACKAGE).as_posix(): sha256(path)
            for folder in (PACKAGE / "backend", EXPERIMENT)
            for path in sorted(folder.rglob("*.py"))
            if "__pycache__" not in path.parts
        },
    }


def check_dependencies():
    if sys.version_info[:2] != (3, 11):
        raise ValueError("EXP01 requires the validated Python 3.11 environment")
    versions = {}
    for line in (PACKAGE / "backend" / "requirements.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        name, required = line.strip().split("==", 1)
        actual = importlib.metadata.version(name)
        if actual != required:
            raise ValueError(f"{name} version is {actual}; expected {required}")
        versions[name] = actual
    subprocess.run([sys.executable, "-m", "pip", "check"], check=True)
    freeze = subprocess.check_output([sys.executable, "-m", "pip", "freeze"], text=True).splitlines()
    return {"python": sys.version, "direct_versions": versions, "installed": freeze,
            "platform": {"system": platform.system(), "machine": platform.machine(),
                         "python_implementation": platform.python_implementation()}}


def load_plan(path):
    path = Path(path).resolve()
    plan = read_json(path)
    plan_groups(plan)
    for key in ("cases", "trajectories", "levels", "replications", "max_workers"):
        if isinstance(plan[key], bool) or not isinstance(plan[key], int) or plan[key] < 1:
            raise ValueError(f"{key} must be a positive integer")
    if plan["levels"] < 4 or plan["levels"] % 2:
        raise ValueError("Morris levels must be even and at least four")
    for key in ("simulation_seed", "resource_allocation_seed"):
        if isinstance(plan[key], bool) or not isinstance(plan[key], int) or plan[key] < 0:
            raise ValueError(f"{key} must be a nonnegative integer")
    if plan["simulation_seed"] + plan["replications"] - 1 > 2**32 - 1:
        raise ValueError("Simulation replication seeds exceed the NumPy seed range")
    if not plan["datasets"] or len(set(plan["datasets"])) != len(plan["datasets"]):
        raise ValueError("Datasets must be nonempty and unique")
    if not plan["kpis"] or set(plan["kpis"]) - {"cycle_time", "processing_time", "waiting_time"}:
        raise ValueError("Select one or more valid process KPIs")
    if len(set(plan["kpis"])) != len(plan["kpis"]):
        raise ValueError("KPI names must be unique")
    if not isinstance(plan.get("completion_diagnostics", False), bool):
        raise ValueError("completion_diagnostics must be a boolean")
    if "run_configs" in plan:
        combinations = [read_json(path.parent / name) for name in plan["run_configs"]]
    else:
        combinations = [
            {"id": f"m{m}_c{c}", "morris_seed": m, "calendar_seed": c}
            for m, c in itertools.product(plan["morris_seeds"], plan["calendar_seeds"])
        ]
    for item in combinations:
        for key in ("morris_seed", "calendar_seed"):
            if isinstance(item[key], bool) or not isinstance(item[key], int) or item[key] < 0:
                raise ValueError(f"{key} must be a nonnegative integer")
    pairs = [(item["morris_seed"], item["calendar_seed"]) for item in combinations]
    if not pairs or len(set(pairs)) != len(pairs):
        raise ValueError("Seed combinations must be nonempty and unique")
    if len({item["id"] for item in combinations}) != len(combinations):
        raise ValueError("Run IDs must be unique")
    plan["combinations"] = combinations
    return plan


def load_models(registry_path, datasets):
    path = Path(registry_path).resolve()
    registry = read_json(path)
    expected = read_json(EXPERIMENT / "model_fingerprints.json")
    models = {}
    for dataset in datasets:
        entry = registry[dataset]
        models[dataset] = {"identifier": expected[dataset]["identifier"]}
        for kind in ("bpmn", "json"):
            model_path = (path.parent / entry[kind]).resolve()
            actual = sha256(model_path)
            if actual != expected[dataset][f"{kind}_sha256"]:
                raise ValueError(f"{dataset} {kind} input fingerprint mismatch")
            models[dataset][kind] = str(model_path)
            models[dataset][f"{kind}_sha256"] = actual
    return models


def verify_models(models):
    for dataset, entry in models.items():
        for kind in ("bpmn", "json"):
            if sha256(entry[kind]) != entry[f"{kind}_sha256"]:
                raise ValueError(f"{dataset} {kind} changed since preflight")


def load_samples(run):
    samples = {}
    for path in sorted((Path(run) / "samples").glob("*.json")):
        for sample, value in read_json(path).items():
            if sample in samples:
                raise ValueError(f"Duplicate sample ID {sample}")
            samples[sample] = value
    return samples


def recovery_context(state, item, output):
    from src.simulation_pipeline.simulation.recovery_records import digest

    pre = Path(item["preflight"]) / f"allocation_seed_{state['plan']['resource_allocation_seed']}"
    expected = item.get("preflight_sha256")
    if not expected:
        raise ValueError("Recovery requires preflight artifact fingerprints")
    sample_files = {p.relative_to(pre).as_posix() for p in (pre / "samples").glob("*.json")}
    if sample_files != {name for name in expected if name.startswith("samples/")}:
        raise ValueError("Preflight sample inventory changed")
    for name, fingerprint in expected.items():
        if sha256(pre / name) != fingerprint:
            raise ValueError(f"Preflight artifact changed: {name}")
    config_path = Path(item["config"])
    if sha256(config_path) != item["config_sha256"]:
        raise ValueError("Simulation configuration changed since preflight")
    config = read_json(config_path)
    if sha256(config["expected_sampling_design_path"]) != item["expected_design_sha256"]:
        raise ValueError("Expected sampling design changed since preflight")
    sample_hashes = {key: digest(value) for key, value in load_samples(pre).items()}
    if set(sample_hashes) != {str(index) for index in range(state["plan"]["trajectories"] * points_per_trajectory(state["plan"]))}:
        raise ValueError("Preflight samples are incomplete")
    identity_plan = {key: value for key, value in state["plan"].items()
                     if key not in ("replications", "max_workers", "name")}
    return {
        "directory": str(Path(output) / "recovery_records" / item["dataset"] / item["id"]),
        "identity": {"dataset": item["dataset"], "models": state["models"][item["dataset"]],
                     "provenance": state["provenance"], "environment": state["environment"],
                     "plan": identity_plan, "morris_seed": item["morris_seed"],
                     "calendar_seed": item["calendar_seed"],
                     "resource_allocation_seed": state["plan"]["resource_allocation_seed"],
                     "design_sha256": item["expected_design_sha256"], "preflight_sha256": expected},
        "samples": sample_hashes,
    }


def validate_design(design, trajectories, levels, expected_groups=None):
    problem = design["problem"]
    groups = problem["groups"]
    expected_groups = GROUPS if expected_groups is None else expected_groups
    if set(groups) != expected_groups:
        raise ValueError(f"Unexpected Morris groups: {set(groups)}")
    matrix = np.asarray(design["samples"], dtype=float)
    width = len(groups)
    per_trajectory = len(expected_groups) + 1
    if matrix.shape != (trajectories * per_trajectory, width) or not np.isfinite(matrix).all():
        raise ValueError(f"Unexpected Morris matrix shape or non-finite values: {matrix.shape}")
    expected_grid = np.linspace(0.05, 0.95, levels)
    if not np.all(np.min(np.abs(matrix[..., None] - expected_grid), axis=2) < 1e-10):
        raise ValueError("Morris samples fall outside the specified grid")
    expected_step = 0.9 * (levels / (2 * (levels - 1)))
    for start in range(0, len(matrix), per_trajectory):
        visited = []
        for delta in np.diff(matrix[start:start + per_trajectory], axis=0):
            changed = np.flatnonzero(np.abs(delta) > 1e-10)
            touched = {groups[index] for index in changed}
            if len(touched) != 1 or not np.allclose(np.abs(delta[changed]), expected_step, rtol=0, atol=1e-10):
                raise ValueError("Invalid grouped Morris elementary step")
            visited.append(next(iter(touched)))
        if set(visited) != expected_groups or len(set(visited)) != len(expected_groups):
            raise ValueError("A Morris trajectory does not change every group once")
    return {"shape": list(matrix.shape), "groups": sorted(set(groups)), "step": expected_step}


def slots_from_periods(periods, base):
    days = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]
    slots = set()
    for period in periods:
        start, stop = days.index(period["from"].upper()), days.index(period["to"].upper())
        selected = []
        while True:
            selected.append(days[start])
            if start == stop:
                break
            start = (start + 1) % 7
        if period["beginTime"] >= period["endTime"]:
            raise ValueError("Unsupported overnight generated calendar period")
        mask = (
            base["day"].isin(selected)
            & (base["beginTime"] >= period["beginTime"])
            & (base["endTime"] <= period["endTime"])
        )
        slots.update(int(value) for value in base.loc[mask, "slot_id"])
    return frozenset(slots)


def level_mappings(design, samples, base):
    groups = design["problem"]["groups"]
    columns = {
        "arrival": groups.index("Arrival Calendar"),
        "resource": groups.index("Resource Calendars"),
        "quantity": groups.index("Resource Numbers"),
    }
    output = {key: {} for key in columns}
    cache = {}

    def convert(periods):
        key = tuple((p["from"], p["to"], p["beginTime"], p["endTime"]) for p in periods)
        if key not in cache:
            cache[key] = slots_from_periods(periods, base)
        return cache[key]

    for index, row in enumerate(design["samples"]):
        config = samples[str(index)]
        values = {
            "arrival": convert(config["arrival_time_calendar"]),
            "resource": {
                item["id"]: convert(item["time_periods"])
                for item in config["resource_calendars"]
            },
            "quantity": config["resource_profiles"],
        }
        for group, column in columns.items():
            level = round(row[column], 8)
            previous = output[group].get(level)
            if previous is not None and previous != values[group]:
                raise ValueError(f"{group} has inconsistent outputs at level {level}")
            output[group][level] = values[group]
    return output


def compare_preflight(runs):
    checks = []
    for (a, left), (b, right) in itertools.combinations(runs.items(), 2):
        if left["dataset"] != right["dataset"]:
            continue
        summary = {"left": a, "right": b}
        if left["morris_seed"] == right["morris_seed"]:
            if left["design"]["problem"] != right["design"]["problem"] or left["design"]["samples"] != right["design"]["samples"]:
                raise ValueError(f"Morris design differs for fixed seed: {a}, {b}")
            summary["same_morris_design"] = True
        for group in ("arrival", "resource", "quantity"):
            lmap, rmap = left["mappings"][group], right["mappings"][group]
            common = sorted(set(lmap) & set(rmap))
            summary[group + "_common_levels"] = common
            if not common:
                raise ValueError(f"No common {group} levels for comparison: {a}, {b}")
            for level in common:
                x, y = lmap[level], rmap[level]
                if group == "quantity" or left["calendar_seed"] == right["calendar_seed"]:
                    if x != y:
                        raise ValueError(f"{group} mapping differs at {level}: {a}, {b}")
                elif group == "arrival":
                    if len(x) != len(y):
                        raise ValueError(f"Arrival calendar magnitude differs at {level}: {a}, {b}")
                else:
                    if {k: len(v) for k, v in x.items()} != {k: len(v) for k, v in y.items()}:
                        raise ValueError(f"Resource calendar magnitude differs at {level}: {a}, {b}")
        checks.append(summary)
    return checks
