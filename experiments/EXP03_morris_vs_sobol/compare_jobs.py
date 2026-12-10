"""Recompute and compare completed, provenance-checked EXP03 recovery jobs."""

import argparse
from contextlib import ExitStack
import inspect
import json
import math
from pathlib import Path
import statistics

import pandas as pd

from comparison_metrics import compare_scores
from run_job import (
    PACKAGE, backend_simulate_samples, digest, exclusive_lock, load_job,
    load_samples, read_json, read_record, recovery_context, sample_identity,
    sha256, validate_completion, validate_recovery_records, verify_preflight,
)
from validate_preflight_pairs import validate_pair
from src.sensitivity_analysis.morris_analysis import morris_analysis
from src.sensitivity_analysis.read_sa_inputs import read_sa_inputs
from src.sensitivity_analysis.sobol_analysis import sobol_analysis

METRICS = ("cycle_time", "processing_time", "waiting_time")


def _scores(frame, column, expected_groups):
    if len(frame) != len(expected_groups) or set(frame["group"]) != expected_groups:
        raise ValueError("Sensitivity output groups are incomplete or duplicated.")
    scores = {}
    for row in frame.to_dict("records"):
        value = row[column]
        scores[row["group"]] = float(value) if value is not None and math.isfinite(value) else None
    return scores


def _sobol_gap(s1, st):
    if set(s1) != set(st):
        raise ValueError("Sobol S1 and ST groups differ.")
    return {group: None if s1[group] is None or st[group] is None else st[group] - s1[group]
            for group in s1}


def analyze_records(rows, sa, method, cases):
    frame = pd.DataFrame(rows).groupby(["sample_id", "metric"], as_index=False)[
        ["min", "max", "avg", "total", "count"]
    ].mean()
    frame["num_cases"] = cases
    expected_groups = set(sa["problem"]["groups"])
    analysis = {}
    for metric in METRICS:
        data, config = read_sa_inputs(metric, "avg", frame, sa)
        common = dict(stat_type="avg", df_output_metric=data, problem=config["problem"],
                      seed=config["seed"], cases_list=config["cases_list"],
                      expected_total_samples=config["expected_total_samples"])
        if method == "morris":
            result = morris_analysis(**common, samples=config["samples"],
                                     conf_level=config["conf_level"], num_levels=config["num_levels"])
            result = result.rename(columns={"name": "group"})
            analysis[metric] = {name: _scores(result, name, expected_groups)
                                for name in ("mu_star", "mu_star_conf")}
        elif method == "sobol":
            result, _ = sobol_analysis(**common, calc_second_order=False)
            analysis[metric] = {name: _scores(result, name, expected_groups)
                                for name in ("S1", "S1_conf", "ST", "ST_conf")}
            analysis[metric]["ST_minus_S1"] = _sobol_gap(
                analysis[metric]["S1"], analysis[metric]["ST"]
            )
        else:
            raise ValueError(f"Unsupported method: {method}")
    return analysis


def _reconstruct(job, job_hash, manifest_hash, requested_replications=None):
    root = Path(job["output_dir"]).resolve()
    state = verify_preflight(job, job_hash, manifest_hash)
    execution = read_json(root / "execution.json")
    replications = execution.get("replications")
    if (execution.get("status") != "finished" or execution.get("individual_recovery") is not True
            or execution.get("outcome", {}).get("returncode") != 0
            or isinstance(replications, bool) or not isinstance(replications, int)
            or replications < job["replications"]):
        raise ValueError("A finished individual-recovery execution is required.")
    if requested_replications is None:
        selected_replications = replications
    elif (isinstance(requested_replications, bool) or not isinstance(requested_replications, int)
          or requested_replications < 1 or requested_replications > replications):
        raise ValueError("Requested replication subset is unavailable.")
    else:
        selected_replications = requested_replications
    output = Path(execution["output"]).resolve()
    if not output.is_relative_to(root / "recovery_attempts"):
        raise ValueError("Execution output is outside the job recovery attempts.")
    allocation = output / f"allocation_seed_{job['resource_allocation_seed']}"
    if {key: digest(value) for key, value in load_samples(allocation).items()} != state["configuration_hashes"]:
        raise ValueError("Executed configurations differ from the verified preflight.")
    validate_completion({**job, "replications": replications}, allocation)
    context = recovery_context(job, state, job_hash, manifest_hash, None)
    validate_recovery_records(job, context, replications, allocation)
    start = inspect.signature(backend_simulate_samples).parameters["start_iso"].default
    rows = []
    record_checksums = {}
    replication_kpis = {metric: [[] for _ in range(selected_replications)] for metric in METRICS}
    replication_runtime = [0.0] * selected_replications
    diagnostics = {"generated_cases": 0, "cases_reaching_end": 0, "cases_not_reaching_end": 0,
                   "warning_count": 0, "loop_warning_count": 0, "execution_issue_count": 0,
                   "runtime_seconds": 0.0}
    for replication in range(1, selected_replications + 1):
        for sample in range(job["expected_configurations"]):
            identity = sample_identity(
                context, sample, context["samples"][str(sample)], replication,
                job["simulation_seed"] + replication - 1, job["cases"], start, True,
            )
            path = root / "recovery_records" / f"replication_{replication}" / f"sample_{sample}.json"
            payload = read_record(path, identity)
            record_checksums[f"{replication}:{sample}"] = sha256(path)
            result = payload["result"]
            rows.extend(row for row in result["process_rows"] if row["metric"] in METRICS)
            for metric in METRICS:
                matching = [row for row in result["process_rows"] if row["metric"] == metric]
                if len(matching) != 1:
                    raise ValueError(f"Recovery record has incomplete KPI rows: {sample}/{metric}")
                replication_kpis[metric][replication - 1].append(float(matching[0]["avg"]))
            replication_runtime[replication - 1] += payload["runtime_seconds"]
            summary = result["completion_summary"]
            for key in ("generated_cases", "cases_reaching_end", "cases_not_reaching_end"):
                diagnostics[key] += summary[key]
            for source, target in (("warnings", "warning_count"), ("loop_warnings", "loop_warning_count"),
                                   ("execution_issues", "execution_issue_count")):
                diagnostics[target] += len(summary[source])
            diagnostics["runtime_seconds"] += payload["runtime_seconds"]
    preflight = root / "preflight" / f"allocation_seed_{job['resource_allocation_seed']}"
    sa = read_json(preflight / "sensitivity_analysis_inputs" / "sa_config.json")
    analysis = analyze_records(rows, sa, job["method"], job["cases"])
    variability = {}
    for metric, vectors in replication_kpis.items():
        deviations = [statistics.stdev(values) for values in zip(*vectors)] if selected_replications > 1 else []
        variability[metric] = {
            "replications": vectors,
            "per_sample_standard_deviation": deviations if deviations else None,
            "mean_sample_standard_deviation": statistics.mean(deviations) if deviations else None,
        }
    return {
        "job_id": job["id"], "job_sha256": job_hash, "manifest_sha256": manifest_hash,
        "preflight_sha256": sha256(root / "preflight.json"),
        "execution_sha256": sha256(root / "execution.json"),
        "design_sha256": state["expected_design_sha256"], "sample_size": job["sample_size"],
        "configurations": job["expected_configurations"], "replications": selected_replications,
        "completed_replications": replications,
        "record_checksums": record_checksums,
        "configuration_hashes": state["configuration_hashes"],
        "replication_kpi_variability": variability, "replication_runtime_seconds": replication_runtime,
        "execution_counts": {key: execution.get(key) for key in
                             ("scheduled", "reused", "newly_executed", "failed", "invalidated")},
        "execution_wall_seconds": execution["outcome"].get("wall_seconds"),
        "provenance": state["provenance"], "environment": state["environment"],
        "diagnostics": diagnostics, "analysis": analysis,
    }


def comparison_report(dataset, matched, results):
    comparisons = {}
    gateway_comparisons = {}
    for metric in METRICS:
        comparisons[metric] = {}
        gateway_comparisons[metric] = {}
        for variant in ("with", "without"):
            m = results[f"morris_{variant}"]["analysis"][metric]["mu_star"]
            s = results[f"sobol_{variant}"]["analysis"][metric]
            comparisons[metric][variant + "_gateway"] = {
                name: compare_scores(m, s[name]) for name in ("S1", "ST")
            }
        for method, indices in (("morris", ("mu_star",)), ("sobol", ("S1", "ST"))):
            for name in indices:
                included = results[f"{method}_with"]["analysis"][metric][name]
                excluded = results[f"{method}_without"]["analysis"][metric][name]
                if not set(excluded) < set(included) or set(included) - set(excluded) != {"Gateways"}:
                    raise ValueError("Gateway variants have incompatible sensitivity groups.")
                gateway_comparisons[metric][f"{method}_{name}"] = compare_scores(
                    {group: included[group] for group in excluded}, excluded
                )
    report = {
        "schema_version": 1, "dataset": dataset, "statistic": "avg",
        "comparison_priority": {"primary": "Morris mu_star versus Sobol ST",
                                "secondary": "Morris mu_star versus Sobol S1"},
        "note": ("Rankings compare distinct estimands; raw Morris and Sobol magnitudes are not comparable. "
                 "Undefined scores are null; negative finite Sobol estimates are retained. "
                 "ST minus S1 is descriptive, not a pure pairwise interaction estimate; "
                 "confidence fields are analysis bootstrap half-widths, not replication uncertainty."),
        "matched_preflights": matched, "jobs": results, "comparisons": comparisons,
        "gateway_inclusion_comparisons": gateway_comparisons,
    }
    return report


def compare(manifest, ids, output):
    if set(ids) != {"morris_with", "morris_without", "sobol_with", "sobol_without"}:
        raise ValueError("Exactly four method/variant job IDs are required.")
    if len(set(ids.values())) != 4:
        raise ValueError("Comparison jobs must be distinct.")
    loaded = {key: load_job(manifest, value) for key, value in ids.items()}
    jobs = {key: value[0] for key, value in loaded.items()}
    output = Path(output).resolve()
    roots = [Path(job["output_dir"]).resolve() for job in jobs.values()]
    if (output.exists() or output.is_relative_to(PACKAGE)
            or any(output.is_relative_to(root) or root.is_relative_to(output) for root in roots)):
        raise ValueError("Choose a fresh output file outside the package and job outputs.")
    shared = ("dataset", "model", "sampling_seed", "calendar_seed", "resource_allocation_seed",
              "simulation_seed", "cases", "replications", "max_workers", "completion_diagnostics",
              "kpis", "configuration_g")
    reference = jobs["morris_with"]
    if set(reference["kpis"]) != set(METRICS):
        raise ValueError("All three process KPIs are required.")
    for key, job in jobs.items():
        method, variant = key.split("_")
        if (job["method"] != method or job["variant"] != variant + "_gateway"
                or any(job[name] != reference[name] for name in shared)):
            raise ValueError("Comparison jobs differ in method, variant or shared settings.")
    with ExitStack() as stack:
        for root in sorted(roots):
            stack.enter_context(exclusive_lock(root / ".recovery-job.lock"))
        matched = {
            method: validate_pair(manifest, ids[method + "_with"], ids[method + "_without"])
            for method in ("morris", "sobol")
        }
        results = {key: _reconstruct(*loaded[key]) for key in ids}
    first = results["morris_with"]
    for result in results.values():
        if (result["replications"] != first["replications"] or result["provenance"] != first["provenance"]
                or result["environment"] != first["environment"]):
            raise ValueError("Execution replications, source or environment differ.")
    report = comparison_report(reference["dataset"], matched, results)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")
    return report


def compare_historical(manifest, ids, output, historical_jobs, historical_results,
                       historical_evidence, historical_package):
    from historical_exp02 import read_historical

    if set(ids) != {"morris_with", "morris_without", "sobol_with", "sobol_without"} or len(set(ids.values())) != 4:
        raise ValueError("Four distinct current method/variant preflight IDs are required.")
    loaded = {key: load_job(manifest, value) for key, value in ids.items()}
    jobs = {key: value[0] for key, value in loaded.items()}
    roots = [Path(job["output_dir"]).resolve() for job in jobs.values()]
    output = Path(output).resolve()
    protected = roots + [PACKAGE.resolve(), Path(historical_jobs).resolve(),
                         Path(historical_results).resolve(), Path(historical_package).resolve()]
    if (output.exists() or any(output.is_relative_to(root) or root.is_relative_to(output)
                               for root in protected)
            or output == Path(historical_evidence).resolve()):
        raise ValueError("Choose a fresh output outside all input and job directories.")
    shared = ("dataset", "model", "sampling_seed", "calendar_seed", "resource_allocation_seed",
              "simulation_seed", "cases", "replications", "max_workers", "completion_diagnostics",
              "kpis", "configuration_g")
    reference = jobs["morris_with"]
    if set(reference["kpis"]) != set(METRICS):
        raise ValueError("All three process KPIs are required.")
    for key, job in jobs.items():
        method, variant = key.split("_")
        if (job["method"] != method or job["variant"] != variant + "_gateway"
                or any(job[name] != reference[name] for name in shared)):
            raise ValueError("Comparison jobs differ in method, variant or shared settings.")
    with ExitStack() as stack:
        for root in sorted(roots):
            stack.enter_context(exclusive_lock(root / ".recovery-job.lock"))
        matched = {method: validate_pair(manifest, ids[method + "_with"], ids[method + "_without"])
                   for method in ("morris", "sobol")}
        historical, verification = read_historical(
            historical_jobs, historical_results, historical_evidence, historical_package,
            {"with_gateway": loaded["morris_with"], "without_gateway": loaded["morris_without"]},
            analyze_records,
        )
        for variant in ("with", "without"):
            morris, sobol = jobs[f"morris_{variant}"], jobs[f"sobol_{variant}"]
            problem_m = read_json(Path(morris["output_dir"]) / "expected_design.json")["problem"]
            problem_s = read_json(Path(sobol["output_dir"]) / "expected_design.json")["problem"]
            if (any(problem_m[key] != problem_s[key] for key in ("num_vars", "names", "groups", "bounds"))
                    or morris["parameter_groups"] != sobol["parameter_groups"]
                    or sobol["gateway_reference_morris_delta"] != 0.6):
                raise ValueError(f"Sampling domains or gateway scale differ: {variant}")
        results = {"morris_with": historical["with_gateway"],
                   "morris_without": historical["without_gateway"],
                   "sobol_with": _reconstruct(*loaded["sobol_with"]),
                   "sobol_without": _reconstruct(*loaded["sobol_without"])}
        first = results["sobol_with"]
        for result in (results["sobol_without"],):
            if (result["replications"] != 1 or result["provenance"] != first["provenance"]
                    or result["environment"] != first["environment"]):
                raise ValueError("Sobol execution replications, source or environment differ.")
        if first["replications"] != 1:
            raise ValueError("Historical pilot comparison requires K1 Sobol executions.")
    report = comparison_report(reference["dataset"], matched, results)
    report["historical_verification"] = verification
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    for key in ("morris-with", "morris-without", "sobol-with", "sobol-without"):
        parser.add_argument("--" + key, required=True)
    parser.add_argument("--historical-jobs", type=Path)
    parser.add_argument("--historical-results", type=Path)
    parser.add_argument("--historical-evidence", type=Path)
    parser.add_argument("--historical-package", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    ids = {key: getattr(args, key) for key in ("morris_with", "morris_without", "sobol_with", "sobol_without")}
    historical = (args.historical_jobs, args.historical_results,
                  args.historical_evidence, args.historical_package)
    if any(value is not None for value in historical):
        if any(value is None for value in historical):
            parser.error("All four historical input options must be provided together.")
        compare_historical(args.manifest, ids, args.output, *historical)
    else:
        compare(args.manifest, ids, args.output)


if __name__ == "__main__":
    main()
