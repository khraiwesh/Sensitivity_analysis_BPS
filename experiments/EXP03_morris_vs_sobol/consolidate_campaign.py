"""Create descriptive CSV and JSON tables from validated EXP03 campaign jobs."""

import argparse
import csv
import json
from pathlib import Path

import campaign_analysis
from comparison_metrics import THRESHOLDS, _top, compare_scores
from compare_jobs import METRICS
from historical_exp02 import HISTORICAL_PACKAGE_SHA, audit_sources
from run_job import PACKAGE, load_job, read_json, sha256
from validate_preflight_pairs import validate_pair


TABLES = (
    "scores", "rankings", "top_k", "method_agreement", "gateway_agreement",
    "seed_stability", "sample_size_convergence", "replication_stability",
    "practical_tiers", "uncertainty", "sobol_st_minus_s1", "completion_diagnostics",
    "computational_cost", "missing_incompatible", "seed_variability",
    "replication_variability",
)
KEYS = ("dataset", "method", "variant", "sampling_seed", "sample_size", "replications")


def _identity(key, result, origin="current EXP03"):
    return {
        **dict(zip(KEYS, key)), "job_id": result["job_id"], "origin": origin,
        "job_sha256": result.get("job_sha256"), "manifest_sha256": result.get("manifest_sha256"),
        "preflight_sha256": result.get("preflight_sha256"),
        "execution_sha256": result.get("execution_sha256"),
        "design_sha256": result.get("design_sha256"),
        "package_manifest_sha256": result["provenance"].get("package_manifest_sha256"),
    }


def _pair_ids(left, right):
    return {f"{side}_{name}": value for side, item in (("left", left), ("right", right))
            for name, value in item.items()}


def _rank_summary(data):
    result = data["comparison"]
    if result is None:
        return {"undefined_groups": data["undefined_groups"], "full_ranking_agreement": None,
                "spearman": None, "pairwise_order_agreement": None, "top_k": None,
                "relative_gaps": None}
    return {"undefined_groups": [], "full_ranking_agreement": result["full_ranking_agreement"],
            "spearman": result["spearman"], "pairwise_order_agreement": result["pairwise_order_agreement"],
            "top_k": result["top_k"], "relative_gaps": result["pairs"]}


def _job_tables(tables, key, result, origin):
    identity = _identity(key, result, origin)
    for metric in METRICS:
        analysis = result["analysis"][metric]
        indices = ("mu_star",) if key[1] == "morris" else ("S1", "ST")
        for index in indices:
            scores = analysis[index]
            confidence = analysis["mu_star_conf" if index == "mu_star" else index + "_conf"]
            ranking = compare_scores(scores, scores)
            for group, score in scores.items():
                base = {**identity, "metric": metric, "index": index, "group": group}
                tables["scores"].append({**base, "score": score,
                                         "status": "defined" if score is not None else "undefined"})
                tables["uncertainty"].append({**base, "bootstrap_half_width": confidence[group],
                                              "kind": "analysis bootstrap, not replication variability"})
            comparison = ranking["comparison"]
            tables["rankings"].append({**identity, "metric": metric, "index": index,
                                       "ranking": None if comparison is None else comparison["left_ranking"],
                                       "undefined_groups": ranking["undefined_groups"]})
            for k in range(1, len(scores) + 1):
                tables["top_k"].append({**identity, "metric": metric, "index": index, "k": k,
                                        "members": None if comparison is None else sorted(_top(scores, k)),
                                        "undefined_groups": ranking["undefined_groups"]})
            for threshold in THRESHOLDS:
                tables["practical_tiers"].append({
                    **identity, "metric": metric, "index": index, "relative_gap_threshold": threshold,
                    "tiers": campaign_analysis._tiers(scores, threshold),
                    "definition": "connected adjacent relative gaps",
                })
        if key[1] == "sobol":
            for group, value in analysis["ST_minus_S1"].items():
                tables["sobol_st_minus_s1"].append({**identity, "metric": metric, "group": group,
                                                   "ST_minus_S1": value})
        variability = result.get("replication_kpi_variability", {}).get(metric)
        if variability is not None:
            tables["replication_variability"].append({**identity, "metric": metric, **variability})
    tables["completion_diagnostics"].append({**identity, "diagnostics": result["diagnostics"],
                                             "aggregation": "per-sample" if origin.startswith("historical")
                                             else "selected replication view aggregate"})
    counts = result.get("execution_counts", {})
    historical = origin.startswith("historical")
    runtimes = result.get("record_runtime_seconds")
    record_runtime = sum(runtimes.values()) if runtimes is not None else result["diagnostics"]["runtime_seconds"]
    tables["computational_cost"].append({
        **identity, "gross_required_simulations": result["configurations"] * key[5],
        "latest_attempt_scheduled": counts.get("scheduled"),
        "latest_attempt_new_simulations": counts.get("newly_executed"),
        "latest_attempt_reused_records": counts.get("reused"),
        "latest_attempt_invalidated": counts.get("invalidated"),
        "latest_attempt_failed": counts.get("failed"),
        "repeated_simulations": None,
        "original_record_runtime_seconds": record_runtime,
        "historical_record_runtime_by_sample_seconds": runtimes,
        "selected_replication_runtime_seconds": result.get("replication_runtime_seconds"),
        "latest_attempt_wall_seconds": result.get("execution_wall_seconds"),
        "incremental_execution_wall_seconds": (
            result.get("execution_wall_seconds")
            if not historical and counts.get("reused") and counts.get("newly_executed") else None),
        "preflight_wall_seconds": result.get("report_preflight_wall_seconds"),
        "sensitivity_analysis_runtime_seconds": None,
        "total_wall_clock_seconds": None,
        "counting_note": ("Historical original execution; not new EXP03 simulations." if historical else
                          "Latest attempt covers the completed execution, not necessarily this K view. "
                          "Rows are not additive: jobs and views can share recovery records."),
    })


def _comparisons(tables, report, identities):
    for kind, table in (("seed", "seed_stability"), ("size", "sample_size_convergence"),
                        ("replication", "replication_stability")):
        for pair in report["comparisons"][kind]:
            base = _pair_ids(identities[tuple(pair["left"])], identities[tuple(pair["right"])])
            for metric, indices in pair["metrics"].items():
                for index, detail in indices.items():
                    common = {**base, "metric": metric, "index": index,
                              "design_relationship": pair["design_relationship"],
                              "missing_candidate_sizes_between": pair.get("missing_candidate_sizes_between"),
                              "nominal_gross_simulation_difference": pair["nominal_gross_simulation_difference"],
                              "additional_record_runtime_seconds_when_reuse_verified":
                                  pair["additional_record_runtime_seconds_when_reuse_verified"],
                              **_rank_summary(detail["ranking"])}
                    for group, change in detail["index_changes"].items():
                        tables[table].append({**common, "group": group, **change,
                                              "left_confidence_half_width":
                                                  detail["confidence_half_widths"]["left"][group],
                                              "right_confidence_half_width":
                                                  detail["confidence_half_widths"]["right"][group],
                                              "tier_comparisons": detail["practical_tiers"]})
    for pair in report["comparisons"]["method"]:
        base = _pair_ids(identities[tuple(pair["left"])], identities[tuple(pair["right"])])
        for metric, detail in pair["metrics"].items():
            for name, label in (("primary_mu_star_vs_ST", "ST"), ("secondary_mu_star_vs_S1", "S1")):
                tables["method_agreement"].append({
                    **base, "metric": metric, "sobol_index": label,
                    "priority": "primary" if label == "ST" else "secondary",
                    "relative_gross_budget_gap": pair["relative_gross_budget_gap"],
                    "within_configured_budget_gap": pair["within_configured_budget_gap"],
                    "explicit_candidate_level_pair": pair["explicit_candidate_level_pair"],
                    **_rank_summary(detail[name]),
                })
    for item in report["between_seed_index_variability"]:
        dataset, method, variant, size, reps = item["setting"]
        source_identities = [identity for key, identity in identities.items()
                             if (key[0], key[1], key[2], key[4], key[5]) ==
                             (dataset, method, variant, size, reps)]
        for group, values in item["groups"].items():
            tables["seed_variability"].append({"dataset": dataset, "method": method, "variant": variant,
                                               "sample_size": size, "replications": reps,
                                               "metric": item["metric"], "index": item["index"],
                                               "group": group, "sources": source_identities, **values})


def _gateway(tables, report, identities, sources):
    keyed = {tuple(item["key"]): item["result"] for item in report["jobs"]}
    for key, included in keyed.items():
        if key[2] != "with_gateway":
            continue
        excluded_key = (key[0], key[1], "without_gateway", *key[3:])
        if excluded_key not in keyed:
            continue
        left, right = identities[key], identities[excluded_key]
        base = _pair_ids(left, right)
        a, b = sources[key], sources[excluded_key]
        if a["manifest"] != b["manifest"]:
            tables["missing_incompatible"].append({
                **base, "status": "unverified_gateway_pair",
                "reason": "Gateway pair validation requires both jobs in the same manifest."})
            continue
        try:
            verification = validate_pair(a["manifest"], left["job_id"], right["job_id"])
        except ValueError as error:
            tables["missing_incompatible"].append({**base, "status": "incompatible_gateway_pair",
                                                   "reason": str(error)})
            continue
        excluded = keyed[excluded_key]
        for metric in METRICS:
            for index in (("mu_star",) if key[1] == "morris" else ("S1", "ST")):
                x, y = included["analysis"][metric][index], excluded["analysis"][metric][index]
                if set(x) - set(y) != {"Gateways"} or not set(y) < set(x):
                    raise ValueError("Gateway comparison has incompatible sensitivity groups.")
                tables["gateway_agreement"].append({
                    **base, "metric": metric, "index": index, "verification": verification,
                    **_rank_summary(compare_scores({group: x[group] for group in y}, y)),
                })


def _historical(tables, report, identities, sources, path):
    historical = read_json(path)
    if (historical.get("dataset") != "BPIC_2012" or not historical.get("historical_verification")
            or set(historical.get("jobs", {})) != {"morris_with", "morris_without", "sobol_with", "sobol_without"}):
        raise ValueError("Expected a separately validated historical EXP02 pilot comparison output.")
    jobs = historical["jobs"]
    matched = {}
    for variant, count in (("with", 14), ("without", 12)):
        old, sobol = jobs["morris_" + variant], jobs["sobol_" + variant]
        if (old.get("origin") != "historical EXP02; not imported" or old.get("sample_size") != 2
                or old.get("configurations") != count or old.get("replications") != 1
                or old["provenance"].get("package_manifest_sha256") != HISTORICAL_PACKAGE_SHA):
            raise ValueError("Historical output is not the validated BPIC 2012 T2 K1 pilot.")
        candidates = [item for item in report["jobs"]
                      if item["key"][0] == "BPIC_2012" and item["key"][1] == "sobol"
                      and item["key"][2] == variant + "_gateway" and item["key"][3] == 100
                      and item["key"][5] == 1 and item["result"]["job_id"] == sobol["job_id"]]
        if len(candidates) != 1 or any(
                candidates[0]["result"].get(field) != sobol.get(field)
                for field in ("job_sha256", "manifest_sha256", "execution_sha256", "design_sha256",
                              "record_checksums", "provenance", "environment", "analysis")):
            raise ValueError(f"Historical comparison Sobol results are not identical to campaign: {variant}")
        key = tuple(candidates[0]["key"])
        current_job, _, _ = load_job(sources[key]["manifest"], sobol["job_id"])
        if (any(old["model"][name + "_sha256"] != current_job["model"][name + "_sha256"]
                for name in ("bpmn", "json")) or old["environment"] != sobol["environment"]
                or current_job["cases"] != 100):
            raise ValueError(f"Historical model, environment or case count differs: {variant}")
        audit_sources(old["provenance"], sobol["provenance"])
        matched[variant] = identities[key]
    reference = {"historical_comparison_sha256": sha256(path),
                 "historical_evidence_sha256": historical["historical_verification"]["historical_evidence_sha256"]}
    for variant in ("with", "without"):
        old = jobs["morris_" + variant]
        key = ("BPIC_2012", "morris", variant + "_gateway", 100, 2, 1)
        _job_tables(tables, key, old, "historical EXP02; not imported")
        left = {**_identity(key, old, "historical EXP02; not imported"), **reference}
        right = matched[variant]
        for metric in METRICS:
            m = old["analysis"][metric]["mu_star"]
            s = jobs["sobol_" + variant]["analysis"][metric]
            for index in ("ST", "S1"):
                tables["method_agreement"].append({
                    **_pair_ids(left, right), "metric": metric, "sobol_index": index,
                    "priority": "primary" if index == "ST" else "secondary",
                    "relative_gross_budget_gap": None, "within_configured_budget_gap": None,
                    "explicit_candidate_level_pair": None, **_rank_summary(compare_scores(m, s[index])),
                })
    for metric in METRICS:
        a, b = jobs["morris_with"], jobs["morris_without"]
        x, y = a["analysis"][metric]["mu_star"], b["analysis"][metric]["mu_star"]
        if set(x) - set(y) != {"Gateways"} or not set(y) < set(x):
            raise ValueError("Historical gateway comparison has incompatible groups.")
        left = {**_identity(("BPIC_2012", "morris", "with_gateway", 100, 2, 1), a,
                            "historical EXP02; not imported"), **reference}
        right = {**_identity(("BPIC_2012", "morris", "without_gateway", 100, 2, 1), b,
                             "historical EXP02; not imported"), **reference}
        tables["gateway_agreement"].append({
            **_pair_ids(left, right), "metric": metric, "index": "mu_star",
            "verification": historical["historical_verification"]["historical_pair"],
            **_rank_summary(compare_scores({group: x[group] for group in y}, y)),
        })


def build_tables(report, sources, historical_path=None):
    tables = {name: [] for name in TABLES}
    identities = {}
    for item in report["jobs"]:
        key, result = tuple(item["key"]), item["result"]
        identities[key] = _identity(key, result)
        _job_tables(tables, key, result, "current EXP03")
    for key in report["missing_combinations"]:
        tables["missing_incompatible"].append({**dict(zip(KEYS, key)), "status": "missing", "reason": None})
    _comparisons(tables, report, identities)
    _gateway(tables, report, identities, sources)
    if historical_path is not None:
        historical_tables = {name: [] for name in TABLES}
        try:
            _historical(historical_tables, report, identities, sources, Path(historical_path))
        except ValueError as error:
            tables["missing_incompatible"].append({
                "dataset": "BPIC_2012", "status": "incompatible_historical_comparison",
                "reason": str(error), "historical_comparison_sha256": sha256(historical_path)})
        else:
            for name in TABLES:
                tables[name].extend(historical_tables[name])
    seen = set()
    for row in tables["computational_cost"]:
        identity = (row["origin"], row["manifest_sha256"], row["job_sha256"],
                    row["job_id"], row["execution_sha256"])
        if identity in seen:
            for name in ("latest_attempt_scheduled", "latest_attempt_new_simulations",
                         "latest_attempt_reused_records", "latest_attempt_invalidated",
                         "latest_attempt_failed", "latest_attempt_wall_seconds",
                         "incremental_execution_wall_seconds", "preflight_wall_seconds"):
                row[name] = None
            row["counting_note"] += " Attempt counts and times already reported for another view."
            row["accounting_status"] = "execution already reported"
        else:
            row["accounting_status"] = "first view of execution"
            seen.add(identity)
    return tables


def write_outputs(output, tables):
    output = Path(output)
    for name, rows in tables.items():
        columns = sorted({key for row in rows for key in row}) if rows else list(KEYS)
        with (output / (name + ".csv")).open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            for row in rows:
                writer.writerow({key: json.dumps(row.get(key), ensure_ascii=False, allow_nan=False)
                                 for key in columns})
    with (output / "tables.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump({"schema_version": 1, "tables": tables}, stream, indent=2, allow_nan=False)
        stream.write("\n")
    counts = "\n".join(f"- {name}: {len(rows)} rows" for name, rows in tables.items())
    def agreement(table, field):
        values = [row[field] for row in tables[table] if row.get(field) is not None]
        return f"{sum(value is True for value in values)}/{len(values)} available rows agree"
    changes = [row for name in ("seed_stability", "sample_size_convergence", "replication_stability")
               for row in tables[name]]
    absolute = [row["absolute_change"] for row in changes if row.get("absolute_change") is not None]
    relative = [row["relative_change"] for row in changes if row.get("relative_change") is not None]
    def value_range(values):
        return f"{min(values):.6g} to {max(values):.6g}" if values else "unavailable"
    tier_counts = []
    for threshold in THRESHOLDS:
        values = [row["tier_comparisons"][str(threshold)]["agreement"] for row in changes
                  if row["tier_comparisons"][str(threshold)]["agreement"] is not None]
        tier_counts.append(f"{threshold:.0%}: {sum(value is True for value in values)}/{len(values)}")
    top_counts = []
    for k in ("1", "2", "3", "4"):
        values = [row["top_k"][k]["agreement"] for row in changes if row.get("top_k") is not None]
        top_counts.append(f"k={k}: {sum(value is True for value in values)}/{len(values)}")
    summary = (
        "# EXP03 descriptive scientific outputs\n\n"
        "These tables describe available validated jobs; they do not declare convergence, select a top-k, "
        "approve a campaign, or provide universal recommendations.\n\n"
        "Strict ranking, numerical index changes, and practical tiers are separate outcomes. "
        "Practical tiers retain 1%, 5%, 10%, and 20% connected adjacent-gap thresholds. "
        "Bootstrap half-widths represent sampling-analysis uncertainty, not simulation replication "
        "variability. Replication variability is reported separately when available.\n\n"
        "Morris mu-star versus Sobol ST is primary; S1 is secondary. Their magnitudes are distinct "
        "estimands. ST minus S1 is descriptive, not isolated pairwise interaction.\n\n"
        "Costs are per job/view or latest attempt, not additive campaign totals. Original record "
        "runtimes can include reused work. Repeated simulations, sensitivity-analysis time, and "
        "total wall-clock time are null when not recorded. Historical records are never imported.\n\n"
        f"Seed strict-ranking agreement: {agreement('seed_stability', 'full_ranking_agreement')}. "
        f"Adjacent-size strict-ranking agreement: {agreement('sample_size_convergence', 'full_ranking_agreement')}. "
        f"Replication strict-ranking agreement: {agreement('replication_stability', 'full_ranking_agreement')}. "
        "These rows can repeat the same ranking for different parameter groups and are not independent trials.\n\n"
        f"Undefined score rows: {sum(row['score'] is None for row in tables['scores'])}. "
        f"Absolute index-change range: {value_range(absolute)}; relative change range: {value_range(relative)}. "
        "Relative changes with undefined or near-zero baselines are omitted from this range.\n\n"
        f"Top-k membership agreement (available comparison rows): {', '.join(top_counts)}. "
        f"Practical-tier agreement: {', '.join(tier_counts)}. "
        "Each threshold is descriptive, not a universal decision rule.\n\n"
        f"Bootstrap half-widths available: {sum(row['bootstrap_half_width'] is not None for row in tables['uncertainty'])}"
        f"/{len(tables['uncertainty'])}. Replication-variability rows with sample deviations: "
        f"{sum(row.get('per_sample_standard_deviation') is not None for row in tables['replication_variability'])}"
        f"/{len(tables['replication_variability'])}. "
        "Consult index changes and all tier thresholds rather than inferring numerical or practical "
        "stability from ranking agreement alone.\n\n"
        "Historical comparison JSON is a separately validated input: this reporter checks its compatibility "
        "with the current Sobol records and audited source hashes, but does not authenticate or revalidate "
        "its historical source records. Preserve that input and its original evidence.\n\n"
        "## Available rows\n\n" + counts + "\n"
    )
    (output / "summary.md").write_text(summary, encoding="utf-8")


def run(config_path, output, historical=None):
    config_path, output = Path(config_path).resolve(), Path(output).resolve()
    if output.exists() or output.is_relative_to(PACKAGE) or config_path.is_relative_to(output):
        raise ValueError("Choose a fresh output directory outside the package and inputs.")
    config = read_json(config_path)
    sources = {}
    roots = []
    for entry in config["jobs"]:
        manifest = (config_path.parent / entry["manifest"]).resolve()
        job, _, _ = load_job(manifest, entry["job_id"])
        key = (job["dataset"], job["method"], job["variant"], job["sampling_seed"],
               job["sample_size"], entry["replications"])
        sources[key] = {"manifest": manifest}
        roots.append(Path(job["output_dir"]).resolve())
    if any(output.is_relative_to(root) or root.is_relative_to(output) for root in roots):
        raise ValueError("Output must be outside all job directories.")
    if historical is not None and Path(historical).resolve().is_relative_to(output):
        raise ValueError("Output must be outside historical inputs.")
    output.mkdir(parents=True)
    try:
        report = campaign_analysis.run(config_path, output / "campaign.json")
    except ValueError as error:
        tables = {name: [] for name in TABLES}
        tables["missing_incompatible"].append({"status": "campaign_validation_failed", "reason": str(error)})
        write_outputs(output, tables)
        raise
    for item in report["jobs"]:
        source = sources[tuple(item["key"])]
        job, _, _ = load_job(source["manifest"], item["result"]["job_id"])
        state = read_json(Path(job["output_dir"]) / "preflight.json")
        item["result"]["report_preflight_wall_seconds"] = state.get("preflight_wall_seconds")
    tables = build_tables(report, sources, historical)
    write_outputs(output, tables)
    return tables


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Campaign input JSON.")
    parser.add_argument("--output", type=Path, required=True, help="Fresh output directory.")
    parser.add_argument("--historical-comparison", type=Path,
                        help="Separately validated BPIC 2012 EXP02 pilot comparison JSON.")
    args = parser.parse_args()
    tables = run(args.input, args.output, args.historical_comparison)
    print(json.dumps({name: len(rows) for name, rows in tables.items()}, indent=2))


if __name__ == "__main__":
    main()
