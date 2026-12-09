"""Validate EXP01 outputs and save consolidated machine-readable results."""

import argparse
import json
import math
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from experiment_common import (
    PACKAGE, check_dependencies, check_package_and_baseline, load_samples, plan_groups,
    points_per_trajectory, read_json,
    recovery_context, validate_design, verify_models, write_json,
)

sys.path.insert(0, str(PACKAGE / "backend"))
from src.sensitivity_analysis.morris_analysis import _grouped_elementary_effect_statistics
from src.simulation_pipeline.simulation.recovery_records import read_record, sample_identity


def rankings(rows):
    ties = {}
    for row in rows:
        ties.setdefault(row["mu_star"], []).append(row["name"])
    return [{"mu_star": score, "groups": sorted(ties[score])}
            for score in sorted(ties, reverse=True)]


def validate_run(item, plan, outcome):
    errors = []
    result = {"dataset": item["dataset"], "id": item["id"],
              "morris_seed": item["morris_seed"], "calendar_seed": item["calendar_seed"],
              "scheduled": plan["trajectories"] * points_per_trajectory(plan) * plan["replications"],
              "successful": 0, "failed": 0, "incomplete": 0, "errors": errors,
              "terminal_case_completion_verified": False,
              "raw_kpis": [], "morris": {}, "rankings_with_exact_ties": {}, "runtime": []}
    allocation = Path(outcome.get("output", item["output"]) if outcome else item["output"]) / f"allocation_seed_{plan['resource_allocation_seed']}"
    pre = Path(item["preflight"]) / f"allocation_seed_{plan['resource_allocation_seed']}"
    if outcome is None or outcome["returncode"] != 0:
        errors.append("Simulation command did not complete successfully; inspect its log.")
    try:
        fingerprints = item.get("preflight_sha256")
        if plan.get("completion_diagnostics", False) and not fingerprints:
            raise ValueError("Missing preflight configuration fingerprints")
        if fingerprints:
            actual_samples = {path.relative_to(pre).as_posix() for path in (pre / "samples").glob("*.json")}
            expected_samples = {name for name in fingerprints if name.startswith("samples/")}
            if actual_samples != expected_samples:
                raise ValueError("Preflight sample file inventory differs")
            from experiment_common import sha256
            for name, fingerprint in fingerprints.items():
                if sha256(pre / name) != fingerprint:
                    raise ValueError(f"Preflight artifact changed: {name}")
        design = read_json(allocation / "sensitivity_analysis_inputs" / "sa_config.json")
        pre_design = read_json(pre / "sensitivity_analysis_inputs" / "sa_config.json")
        validate_design(design, plan["trajectories"], plan["levels"], plan_groups(plan))
        if design["problem"] != pre_design["problem"] or design["samples"] != pre_design["samples"]:
            raise ValueError("Simulation design differs from preflight")
        if load_samples(allocation) != load_samples(pre):
            raise ValueError("Generated configurations differ from preflight")
        if read_json(allocation / "configuration_g_diagnostics.json") != read_json(pre / "configuration_g_diagnostics.json"):
            raise ValueError("Configuration diagnostics differ from preflight")
        user = read_json(allocation / "user_config.json")
        expected = {"seed": item["morris_seed"], "calendar_seed": item["calendar_seed"],
                    "effective_calendar_seed": item["calendar_seed"],
                    "simulation_seed": plan["simulation_seed"],
                    "replication_runs": plan["replications"], "cases_list": [plan["cases"]],
                    "resume_completed_chunks": False, "generate_only": False,
                    "completion_diagnostics": plan.get("completion_diagnostics", False)}
        expected["is_gateway"] = "Gateways" in plan_groups(plan)
        for key, value in expected.items():
            recorded = user.get(key, False) if key == "completion_diagnostics" else user.get(key)
            if recorded != value:
                raise ValueError(f"Recorded setting {key} differs from plan")
        if user["configuration_g"]["resource_allocation_seed"] != plan["resource_allocation_seed"]:
            raise ValueError("Recorded allocation seed differs from plan")
        for key, value in plan["configuration_g"].items():
            if user["configuration_g"][key] != value:
                raise ValueError(f"Recorded magnitude {key} differs from plan")
    except (FileNotFoundError, KeyError, ValueError) as error:
        errors.append(f"Design/configuration validation: {error}")
        design = None

    raw_frames = []
    all_success = True
    expected_ids = set(range(plan["trajectories"] * points_per_trajectory(plan)))
    for replication in range(1, plan["replications"] + 1):
        run = allocation / "simulation_results" / f"sim_results_{plan['cases']}_cases" / f"run_{replication}"
        failures_path = run / "simulation_failures.jsonl"
        failures = []
        if failures_path.exists():
            failures = [json.loads(line) for line in failures_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        failure_ids = {int(row["sample_id"]) for row in failures}
        if len(failure_ids) != len(failures) or not failure_ids <= expected_ids:
            errors.append(f"Invalid failure records for replication {replication}")
        result["failed"] += len(failure_ids)
        if failures:
            result.setdefault("simulation_failures", []).extend(failures)
        files = sorted(run.glob("process_chunk_*.parquet"))
        raw = pd.concat([pd.read_parquet(path) for path in files], ignore_index=True) if files else pd.DataFrame()
        if not raw.empty:
            raw["replication"] = replication
            raw_frames.append(raw)
        success_ids = set()
        for sample in sorted(expected_ids - failure_ids):
            subset = raw.loc[raw["sample_id"] == sample] if not raw.empty else raw
            valid = True
            for metric in ("cycle_time", "processing_time", "waiting_time"):
                rows = subset.loc[subset["metric"] == metric] if not subset.empty else subset
                if len(rows) != 1:
                    valid = False
                    continue
                row = rows.iloc[0]
                if row["count"] != plan["cases"] or any(
                    not math.isfinite(float(row[column])) for column in ("min", "max", "avg", "total")
                ):
                    valid = False
            if valid:
                success_ids.add(sample)
        result["successful"] += len(success_ids)
        result["incomplete"] += len(expected_ids - failure_ids - success_ids)
        if plan.get("completion_diagnostics", False):
            diagnostic_files = sorted(run.glob("completion_chunk_*.json"))
            diagnostics = [row for path in diagnostic_files for row in read_json(path)]
            by_sample = {row["sample_id"]: row for row in diagnostics}
            if len(by_sample) != len(diagnostics) or set(by_sample) != success_ids:
                errors.append(f"Missing, duplicate or unexpected completion diagnostics in replication {replication}")
            for sample_id, row in by_sample.items():
                if (row["replication"] != replication or
                    row["simulation_seed"] != plan["simulation_seed"] + replication - 1 or
                    row["requested_cases"] != plan["cases"] or
                    row["cases_reaching_end"] + row["cases_not_reaching_end"] != row["generated_cases"]):
                    errors.append(f"Incorrect completion diagnostic identifiers for sample {sample_id}")
            result.setdefault("completion_diagnostics", []).extend(diagnostics)
        if failure_ids or len(success_ids) != len(expected_ids):
            all_success = False
        runtime_path = run / "runtime_attempts.jsonl"
        if not runtime_path.exists():
            errors.append(f"Missing runtime for replication {replication}")
        else:
            entries = [json.loads(line) for line in runtime_path.read_text(encoding="utf-8").splitlines() if line.strip()]
            if len(entries) != 1 or entries[0]["simulation_seed"] != plan["simulation_seed"] + replication - 1 or entries[0]["resume_completed_chunks"]:
                errors.append(f"Invalid runtime or seed record for replication {replication}")
            result["runtime"].extend(entries)
    if raw_frames:
        raw_all = pd.concat(raw_frames, ignore_index=True)
        if not set(raw_all["sample_id"]) <= expected_ids:
            errors.append("Raw KPIs contain unexpected sample IDs")
        result["raw_kpis"] = raw_all.replace({np.nan: None}).to_dict(orient="records")
    else:
        raw_all = pd.DataFrame()
    if result["failed"] or result["incomplete"]:
        errors.append("Some scheduled simulations failed or lack complete case/KPI records.")

    if all_success and design is not None:
        try:
            average = pd.read_parquet(allocation / "sensitivity_analysis_inputs" /
                                      f"run_avg_{plan['cases']}_cases" / f"process_kpis_{plan['cases']}_cases.parquet")
            columns = ["min", "max", "avg", "total", "count"]
            recomputed = raw_all.groupby(["sample_id", "metric"], as_index=False)[columns].mean()
            lhs = average.sort_values(["sample_id", "metric"]).reset_index(drop=True)
            rhs = recomputed.sort_values(["sample_id", "metric"]).reset_index(drop=True)
            pd.testing.assert_frame_equal(lhs, rhs, check_dtype=False, check_exact=False, rtol=1e-12, atol=1e-10)
            matrix = np.asarray(design["samples"], dtype=float)
            grouped = design["problem"]["groups"]
            for kpi in plan["kpis"]:
                rows = read_json(allocation / f"sensitivity_analysis_{kpi}_avg" / "morris_first_order.json")
                if len(rows) != len(plan_groups(plan)) or {row["name"] for row in rows} != plan_groups(plan):
                    raise ValueError(f"Invalid Morris group output for {kpi}")
                observations = average.loc[average["metric"] == kpi].sort_values("sample_id")
                if observations["sample_id"].tolist() != sorted(expected_ids):
                    raise ValueError(f"Incomplete averaged KPI output for {kpi}")
                independently = _grouped_elementary_effect_statistics(
                    design["problem"], matrix, observations["avg"].to_numpy(float), plan["levels"]
                )
                for row in rows:
                    if row["cases"] != plan["cases"]:
                        raise ValueError(f"Wrong case count in Morris output: {kpi}")
                    if not math.isfinite(row["mu_star"]) or row["mu_star"] < 0 or not math.isfinite(row["mu_star_conf"]):
                        raise ValueError(f"Invalid Morris score or confidence output: {kpi}")
                    if row["name"] == "Gateways" and grouped.count("Gateways") > 1:
                        if row["mu"] is not None or row["sigma"] is not None:
                            raise ValueError("Multi-coordinate gateway directional statistics must be null")
                    for field in ("mu", "mu_star", "sigma"):
                        expected = independently[row["name"]][field]
                        actual = row[field]
                        if math.isnan(expected):
                            if actual is not None:
                                raise ValueError(f"Expected undefined {field} for {row['name']}")
                        elif actual is None or not math.isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-8):
                            raise ValueError(f"Recomputed {field} differs for {kpi}, {row['name']}")
                result["morris"][kpi] = rows
                result["rankings_with_exact_ties"][kpi] = rankings(rows)
        except (FileNotFoundError, KeyError, ValueError, AssertionError) as error:
            errors.append(f"KPI/Morris validation: {error}")
    result["valid"] = not errors
    return result


def validate_recovery(state, item, outcome, output, replications):
    context = recovery_context(state, item, output)
    plan = state["plan"]
    root = Path(outcome["output"]) / f"allocation_seed_{plan['resource_allocation_seed']}" / "simulation_results" / f"sim_results_{plan['cases']}_cases"
    expected_ids = set(context["samples"])
    for replication in range(1, replications + 1):
        run = root / f"run_{replication}"
        files = sorted(run.glob("process_chunk_*.parquet"))
        raw = pd.concat([pd.read_parquet(path) for path in files], ignore_index=True)
        if set(map(str, raw["sample_id"])) != expected_ids:
            raise ValueError(f"Recovery KPI inventory differs for replication {replication}")
        diagnostic_files = sorted(run.glob("completion_chunk_*.json"))
        diagnostics = [row for path in diagnostic_files for row in read_json(path)]
        by_sample = {row["sample_id"]: row for row in diagnostics}
        if len(by_sample) != len(diagnostics) or set(map(str, by_sample)) != expected_ids:
            raise ValueError(f"Recovery diagnostic inventory differs for replication {replication}")
        directory = Path(context["directory"]) / f"replication_{replication}"
        if {path.stem.removeprefix("sample_") for path in directory.glob("sample_*.json")} != expected_ids:
            raise ValueError(f"Recovery record inventory differs for replication {replication}")
        for sample in sorted(expected_ids, key=int):
            sample_id = int(sample)
            identity = sample_identity(context, sample_id, context["samples"][sample], replication,
                                       plan["simulation_seed"] + replication - 1, plan["cases"],
                                       "2023-01-01T00:00:00+02:00", True)
            payload = read_record(directory / f"sample_{sample}.json", identity)
            expected_rows = pd.DataFrame(payload["result"]["process_rows"]).sort_values("metric").reset_index(drop=True)
            actual_rows = raw.loc[raw["sample_id"] == sample_id].sort_values("metric").reset_index(drop=True)
            pd.testing.assert_frame_equal(actual_rows, expected_rows, check_dtype=False,
                                          check_like=True, check_exact=True)
            summary = {"sample_id": sample_id, "replication": replication,
                       "simulation_seed": plan["simulation_seed"] + replication - 1,
                       **payload["result"]["completion_summary"]}
            if by_sample[sample_id] != summary:
                raise ValueError(f"Completion diagnostics differ from recovery record for sample {sample}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    state = read_json(output / "preflight.json")
    provenance = check_package_and_baseline()
    if provenance["package_manifest_sha256"] != state["provenance"]["package_manifest_sha256"]:
        raise ValueError("Package changed since preflight")
    dependencies = check_dependencies()
    if (dependencies["python"] != state["environment"]["python"] or
            dependencies["installed"] != state["environment"]["installed"] or
            ("platform" in state["environment"] and dependencies["platform"] != state["environment"]["platform"])):
        raise ValueError("Python, platform or installed dependencies changed since preflight")
    verify_models(state["models"])
    execution_path = output / "execution.json"
    execution = read_json(execution_path) if execution_path.exists() else {"runs": [], "status": "missing"}
    by_id = {(row["dataset"], row["id"]): row for row in execution["runs"]}
    plan = dict(state["plan"])
    if execution.get("individual_recovery"):
        plan["replications"] = execution["replications"]
    results = [validate_run(item, plan, by_id.get((item["dataset"], item["id"])))
               for item in state["runs"]]
    if execution.get("individual_recovery"):
        for item, result in zip(state["runs"], results):
            outcome = by_id.get((item["dataset"], item["id"]))
            if outcome is not None:
                try:
                    validate_recovery(state, item, outcome, output, plan["replications"])
                except (FileNotFoundError, KeyError, ValueError, TypeError, AssertionError) as error:
                    result["errors"].append(f"Recovery validation: {error}")
                    result["valid"] = False
    summary = {
        "preflight": state, "execution_status": execution["status"],
        "scheduled": sum(row["scheduled"] for row in results),
        "successful": sum(row["successful"] for row in results),
        "failed": sum(row["failed"] for row in results),
        "incomplete": sum(row["incomplete"] for row in results),
        "runs": results, "valid": execution["status"] == "finished" and all(row["valid"] for row in results),
    }
    if execution.get("individual_recovery"):
        summary["replications"] = plan["replications"]
        summary["execution_counts"] = {
            key: execution[key] for key in
            ("scheduled", "reused", "newly_executed", "failed", "pending", "invalidated")
        }
    destination = (output / f"consolidated_results_{execution['attempt']}.json"
                   if execution.get("individual_recovery") else output / "consolidated_results.json")
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite {destination}")
    write_json(destination, summary)
    print(f"Scheduled={summary['scheduled']}, successful={summary['successful']}, failed={summary['failed']}, incomplete={summary['incomplete']}")
    print("Successful means KPI counts are complete; reaching BPMN end events is not independently verified.")
    for row in results:
        print(f"{row['dataset']} {row['id']}: valid={row['valid']}; errors={row['errors']}")
    if not summary["valid"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
