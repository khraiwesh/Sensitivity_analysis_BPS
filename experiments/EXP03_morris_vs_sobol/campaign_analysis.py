"""Compare validated EXP03 recovery jobs across seeds, sizes and replications."""

import argparse
from contextlib import ExitStack
import itertools
import json
import math
from pathlib import Path
import statistics

from comparison_metrics import THRESHOLDS, compare_scores
from compare_jobs import METRICS, _reconstruct
from prepare_extension import _check_design_prefix
from run_job import PACKAGE, exclusive_lock, load_job, read_json

PLANNED_DATASETS = ("ACR", "BPIC_2012", "BPIC_2017", "Sepsis")
DATASETS = PLANNED_DATASETS + ("CallCenter",)
SIZES = {"morris": (20, 40, 80, 160), "sobol": (16, 32, 64, 128, 256, 512, 1024, 2048)}
SEEDS = (100, 200, 300)
VARIANTS = ("with_gateway", "without_gateway")
REPLICATIONS = (1, 3)


def _number(value, name, minimum=0):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < minimum:
        raise ValueError(f"{name} must be a finite number >= {minimum}.")
    return float(value)


def _tiers(scores, threshold):
    if any(value is None for value in scores.values()):
        return None
    ordered = sorted(scores, key=lambda group: (-scores[group], group))
    tiers = [[ordered[0]]]
    for previous, group in zip(ordered, ordered[1:]):
        denominator = max(abs(scores[previous]), abs(scores[group]))
        gap = abs(scores[previous] - scores[group]) / denominator if denominator else 0.0
        if gap <= threshold:
            tiers[-1].append(group)
        else:
            tiers.append([group])
    return [sorted(tier) for tier in tiers]


def compare_index(left, right, near_zero):
    ranking = compare_scores(left, right)
    changes = {}
    for group in left:
        a, b = left[group], right[group]
        if a is None or b is None:
            changes[group] = {"left": a, "right": b, "absolute_change": None,
                              "relative_change": None, "relative_status": "undefined_index"}
        else:
            difference = b - a
            small = abs(a) <= near_zero
            changes[group] = {"left": a, "right": b, "absolute_change": abs(difference),
                              "signed_change": difference,
                              "relative_change": None if small else abs(difference) / abs(a),
                              "relative_status": "near_zero_baseline" if small else "defined"}
    tiers = {}
    for threshold in THRESHOLDS:
        a, b = _tiers(left, threshold), _tiers(right, threshold)
        tiers[str(threshold)] = {"left": a, "right": b,
                                 "agreement": None if a is None or b is None else a == b}
    return {"ranking": ranking, "index_changes": changes, "practical_tiers": tiers}


def _domain(design):
    problem = design["problem"]
    return {key: problem[key] for key in ("num_vars", "names", "groups", "bounds")}


def _key(observation):
    job = observation["job"]
    return (job["dataset"], job["method"], job["variant"], job["sampling_seed"],
            job["sample_size"], observation["result"]["replications"])


def _common_check(observations):
    by_dataset = {}
    fixed = ("model", "calendar_seed", "resource_allocation_seed", "simulation_seed",
             "cases", "max_workers", "completion_diagnostics", "kpis", "configuration_g")
    for item in observations:
        job, result = item["job"], item["result"]
        if job["dataset"] not in DATASETS or job["method"] not in SIZES or job["variant"] not in VARIANTS:
            raise ValueError("Unrecognized dataset, method or gateway variant.")
        expected = ["TRD", "AD", "RC", "AC", "RN"] + (["GW"] if job["variant"] == "with_gateway" else [])
        if (job["parameter_groups"] != expected or set(job["kpis"]) != set(METRICS)
                or job["completion_diagnostics"] is not True
                or (job["method"] == "morris" and job["morris_levels"] != 4)
                or (job["method"] == "sobol" and job["gateway_reference_morris_delta"] != 0.6)):
            raise ValueError("Incompatible groups, KPI or sampling settings.")
        if len(item["design"]["samples"]) != job["expected_configurations"]:
            raise ValueError("Incomplete sampling design.")
        current = ({key: job[key] for key in fixed}, result["provenance"], result["environment"])
        if job["dataset"] in by_dataset and by_dataset[job["dataset"]] != current:
            raise ValueError(f"Incompatible fixed settings, provenance or environment: {job['dataset']}")
        by_dataset[job["dataset"]] = current


def _cost(item):
    job, result = item["job"], item["result"]
    return {"configurations": job["expected_configurations"], "replications": result["replications"],
            "gross_simulations": job["expected_configurations"] * result["replications"],
            "record_runtime_seconds": result["diagnostics"]["runtime_seconds"],
            "replication_runtime_seconds": result["replication_runtime_seconds"],
            "latest_attempt_counts": result["execution_counts"],
            "latest_attempt_wall_seconds": result["execution_wall_seconds"],
            "note": "Summed record runtimes may include reused work and are not wall time."}


def _index_names(method):
    return ("mu_star",) if method == "morris" else ("S1", "ST")


def _pair(kind, left, right, near_zero):
    a, b = left["job"], right["job"]
    additional_runtime = None
    if kind == "seed":
        if a["sampling_seed"] == b["sampling_seed"] or _domain(left["design"]) != _domain(right["design"]):
            raise ValueError("Sampling-seed designs or domains are incompatible.")
        identical = left["design"]["samples"] == right["design"]["samples"]
        relation = ("distinct sampling seeds, not pooled or treated as nested; "
                    f"realized coordinate matrices identical: {identical}")
    elif kind == "size":
        _check_design_prefix(left["design"], right["design"])
        for sample in range(a["expected_configurations"]):
            key = str(sample)
            if left["result"]["configuration_hashes"][key] != right["result"]["configuration_hashes"][key]:
                raise ValueError(f"Nested design configuration differs for sample {sample}.")
        relation = "verified design and full-configuration prefix; not independent; record reuse not implied"
    elif kind == "replication":
        if (left["result"]["design_sha256"] != right["result"]["design_sha256"]
                or left["result"]["configuration_hashes"] != right["result"]["configuration_hashes"]):
            raise ValueError("Replication comparison requires the identical design and configurations.")
        left_checksums = left["result"]["record_checksums"]
        right_checksums = right["result"]["record_checksums"]
        reused = (Path(a["output_dir"]).resolve() == Path(b["output_dir"]).resolve()
                  and all(right_checksums.get(key) == value for key, value in left_checksums.items()))
        relation = ("identical K1 record files reused" if reused
                    else "identical design; K1 record reuse not established")
        if reused:
            additional_runtime = sum(right["result"]["replication_runtime_seconds"][left["result"]["replications"]:])
    else:
        raise ValueError(f"Unsupported comparison: {kind}")
    metrics = {}
    for metric in METRICS:
        metrics[metric] = {}
        for name in _index_names(a["method"]):
            l = left["result"]["analysis"][metric]
            r = right["result"]["analysis"][metric]
            confidence = "mu_star_conf" if name == "mu_star" else name + "_conf"
            metrics[metric][name] = {
                **compare_index(l[name], r[name], near_zero),
                "confidence_half_widths": {"left": l[confidence], "right": r[confidence]},
            }
    return {"left": list(_key(left)), "right": list(_key(right)),
            "design_relationship": relation, "left_cost": _cost(left), "right_cost": _cost(right),
            "nominal_gross_simulation_difference": (_cost(right)["gross_simulations"] -
                                                    _cost(left)["gross_simulations"]) if kind != "seed" else None,
            "additional_record_runtime_seconds_when_reuse_verified": additional_runtime,
            "metrics": metrics}


def _method_pair(left, right, budget_tolerance, candidate_levels):
    a, b = left["job"], right["job"]
    if _domain(left["design"]) != _domain(right["design"]):
        raise ValueError("Morris and Sobol sampling domains differ.")
    lc, rc = _cost(left), _cost(right)
    gap = abs(lc["gross_simulations"] - rc["gross_simulations"]) / max(
        lc["gross_simulations"], rc["gross_simulations"])
    candidate = (a["sample_size"] in candidate_levels["morris"] and
                 b["sample_size"] in candidate_levels["sobol"])
    if gap > budget_tolerance and not candidate:
        return None
    metrics = {}
    for metric in METRICS:
        m = left["result"]["analysis"][metric]
        s = right["result"]["analysis"][metric]
        metrics[metric] = {
            "primary_mu_star_vs_ST": compare_scores(m["mu_star"], s["ST"]),
            "secondary_mu_star_vs_S1": compare_scores(m["mu_star"], s["S1"]),
            "sobol_ST_minus_S1": s["ST_minus_S1"],
            "morris_confidence_half_widths": m["mu_star_conf"],
            "sobol_S1_confidence_half_widths": s["S1_conf"],
            "sobol_ST_confidence_half_widths": s["ST_conf"],
        }
    return {"left": list(_key(left)), "right": list(_key(right)),
            "relative_gross_budget_gap": gap, "within_configured_budget_gap": gap <= budget_tolerance,
            "explicit_candidate_level_pair": candidate, "left_cost": lc, "right_cost": rc, "metrics": metrics,
            "note": ("Indices are distinct estimands; Morris uses a discrete grid and Sobol continuous "
                     "latent inputs. ST minus S1 is descriptive, not pairwise interaction.")}


def _missing(observations, scope):
    available = {_key(item) for item in observations}
    expected = itertools.chain.from_iterable(
        itertools.product(scope["datasets"], (method,), VARIANTS, scope["sampling_seeds"],
                          scope["sample_sizes"][method], scope["replications"])
        for method in ("morris", "sobol"))
    return [list(key) for key in expected if key not in available]


def _successive_indicators(pairs, index_change_limits):
    groups = {}
    for pair in pairs:
        key = pair["left"]
        groups.setdefault((key[0], key[1], key[2], key[3], key[5]), []).append(pair)
    indicators = []
    for setting, chain in sorted(groups.items()):
        chain.sort(key=lambda pair: pair["left"][4])
        for metric in METRICS:
            for index in _index_names(setting[1]):
                entries = [pair["metrics"][metric][index] for pair in chain]
                top = {}
                for k in ("1", "2", "3", "4"):
                    values = [entry["ranking"]["comparison"]["top_k"][k]["agreement"]
                              if entry["ranking"]["comparison"] is not None else None
                              for entry in entries]
                    top[k] = (all(values) if len(values) >= 2 and all(value is not None for value in values)
                              else None)
                tiers = {}
                for threshold in THRESHOLDS:
                    values = [entry["practical_tiers"][str(threshold)]["agreement"] for entry in entries]
                    tiers[str(threshold)] = (
                        all(values) if len(values) >= 2 and all(value is not None for value in values) else None)
                index_changes = {}
                for limit in index_change_limits:
                    values = [change["relative_change"]
                              for entry in entries for change in entry["index_changes"].values()]
                    index_changes[str(limit)] = (
                        all(value <= limit for value in values)
                        if len(entries) >= 2 and all(value is not None for value in values) else None)
                indicators.append({"setting": list(setting), "metric": metric, "index": index,
                                   "successive_comparisons": len(entries),
                                   "candidate_sequence_has_gaps": any(
                                       pair["missing_candidate_sizes_between"] for pair in chain),
                                   "top_k_agreement_across_comparisons": top,
                                   "tier_agreement_across_comparisons": tiers,
                                   "relative_index_changes_within_supplied_limits": index_changes,
                                   "interpretation": "Descriptive only; not a convergence or stopping decision."})
    return indicators


def analyze(observations, scope, near_zero, budget_tolerance, candidate_levels, index_change_limits=()):
    if not observations:
        raise ValueError("At least one validated completed-job result is required.")
    _common_check(observations)
    keyed = {_key(item): item for item in observations}
    if len(keyed) != len(observations):
        raise ValueError("Duplicate campaign setting.")
    for key in keyed:
        if (key[0] not in scope["datasets"] or key[3] not in scope["sampling_seeds"]
                or key[4] not in scope["sample_sizes"][key[1]] or key[5] not in scope["replications"]):
            raise ValueError(f"Job is outside the declared campaign scope: {key}")
    groups = {}
    for key, item in keyed.items():
        dataset, method, variant, seed, size, reps = key
        for kind, group in (("seed", (dataset, method, variant, size, reps)),
                            ("size", (dataset, method, variant, seed, reps)),
                            ("replication", (dataset, method, variant, seed, size))):
            groups.setdefault((kind, group), []).append(item)
    comparisons = {"seed": [], "size": [], "replication": [], "method": []}
    seed_variability = []
    for (kind, group), items in sorted(groups.items()):
        if kind == "seed":
            items.sort(key=lambda item: item["job"]["sampling_seed"])
            for left, right in itertools.combinations(items, 2):
                comparisons[kind].append(_pair(kind, left, right, near_zero))
            if len(items) > 1:
                for metric in METRICS:
                    for index in _index_names(items[0]["job"]["method"]):
                        data = [item["result"]["analysis"][metric][index] for item in items]
                        variability = {}
                        for name in data[0]:
                            values = [row[name] for row in data if row[name] is not None]
                            variability[name] = {"available": len(values),
                                                 "mean": statistics.mean(values) if values else None,
                                                 "sample_standard_deviation": statistics.stdev(values) if len(values) > 1 else None,
                                                 "range": max(values) - min(values) if values else None}
                        seed_variability.append({"setting": list(group), "metric": metric,
                                                 "index": index, "groups": variability})
        elif kind == "size":
            items.sort(key=lambda item: item["job"]["sample_size"])
            for left, right in zip(items, items[1:]):
                pair = _pair(kind, left, right, near_zero)
                low, high = left["job"]["sample_size"], right["job"]["sample_size"]
                pair["missing_candidate_sizes_between"] = [
                    size for size in sorted(scope["sample_sizes"][left["job"]["method"]])
                    if low < size < high
                ]
                comparisons[kind].append(pair)
        else:
            items.sort(key=lambda item: item["result"]["replications"])
            for left, right in zip(items, items[1:]):
                comparisons[kind].append(_pair(kind, left, right, near_zero))
    for left, right in itertools.product(observations, repeat=2):
        a, b = _key(left), _key(right)
        if a[1] == "morris" and b[1] == "sobol" and (a[0], a[2], a[3], a[5]) == (b[0], b[2], b[3], b[5]):
            compared = _method_pair(left, right, budget_tolerance, candidate_levels)
            if compared is not None:
                comparisons["method"].append(compared)
    return {
        "schema_version": 1, "scope": scope, "missing_combinations": _missing(observations, scope),
        "settings": {"near_zero_baseline": near_zero, "method_budget_relative_gap": budget_tolerance,
                     "candidate_levels": candidate_levels, "relative_gap_thresholds": list(THRESHOLDS),
                     "relative_index_change_limits": list(index_change_limits)},
        "notes": ["Strict ranking, index magnitude and adjacent-gap tiers are separate descriptive outcomes.",
                  "Tiers use connected adjacent rank gaps; they are not validated decision thresholds.",
                  "Bootstrap half-widths are not simulation replication variability.",
                  "No sample size is ground truth; no convergence or stopping decision is automatic."],
        "jobs": [{"key": list(_key(item)), "result": item["result"]} for item in observations],
        "comparisons": comparisons, "between_seed_index_variability": seed_variability,
        "successive_size_indicators": _successive_indicators(comparisons["size"], index_change_limits),
    }


def run(config_path, output_path):
    config_path, output_path = Path(config_path).resolve(), Path(output_path).resolve()
    config = read_json(config_path)
    required = {"jobs", "scope", "near_zero", "method_budget_relative_gap", "candidate_levels"}
    if required - set(config) or set(config) - (required | {"relative_index_change_limits"}):
        raise ValueError("Campaign input has missing or unrecognized settings.")
    near_zero = _number(config["near_zero"], "near_zero")
    budget = _number(config["method_budget_relative_gap"], "method_budget_relative_gap")
    if budget > 1:
        raise ValueError("Method budget relative gap must not exceed one.")
    limits = config.get("relative_index_change_limits", [])
    if not isinstance(limits, list):
        raise ValueError("Relative index change limits must be a list.")
    limits = [_number(value, "relative index change limit") for value in limits]
    if len(set(limits)) != len(limits):
        raise ValueError("Relative index change limits must not contain duplicates.")
    scope = config["scope"]
    if set(scope) != {"datasets", "sampling_seeds", "sample_sizes", "replications"}:
        raise ValueError("Campaign scope is incomplete.")
    if (not scope["datasets"] or len(set(scope["datasets"])) != len(scope["datasets"])
            or set(scope["datasets"]) - set(DATASETS)
            or not scope["sampling_seeds"] or len(set(scope["sampling_seeds"])) != len(scope["sampling_seeds"])
            or set(scope["sampling_seeds"]) - set(SEEDS)
            or not scope["replications"] or len(set(scope["replications"])) != len(scope["replications"])
            or set(scope["replications"]) - set(REPLICATIONS)
            or set(scope["sample_sizes"]) != set(SIZES)):
        raise ValueError("Invalid campaign scope.")
    for method, sizes in scope["sample_sizes"].items():
        if not sizes or len(set(sizes)) != len(sizes) or any(
                isinstance(size, bool) or not isinstance(size, int) or size <= 0 or
                (method == "sobol" and size & (size - 1)) for size in sizes):
            raise ValueError(f"Invalid candidate sample sizes for {method}.")
    levels = config["candidate_levels"]
    if set(levels) != set(SIZES) or any(set(levels[method]) - set(scope["sample_sizes"][method]) for method in SIZES):
        raise ValueError("Explicit candidate levels must be within the declared sample sizes.")
    if not isinstance(config["jobs"], list) or not config["jobs"]:
        raise ValueError("Campaign jobs must be a nonempty list.")
    loaded = []
    for entry in config["jobs"]:
        if set(entry) != {"manifest", "job_id", "replications"}:
            raise ValueError("Each job requires manifest, job_id and replications.")
        manifest = (config_path.parent / entry["manifest"]).resolve()
        job, jh, mh = load_job(manifest, entry["job_id"])
        loaded.append((job, jh, mh, entry["replications"]))
    roots = {Path(item[0]["output_dir"]).resolve() for item in loaded}
    if (output_path.exists() or output_path.is_relative_to(PACKAGE)
            or output_path == config_path or any(output_path.is_relative_to(root) for root in roots)):
        raise ValueError("Choose a fresh output outside the package and job directories.")
    with ExitStack() as stack:
        for root in sorted(roots):
            stack.enter_context(exclusive_lock(root / ".recovery-job.lock"))
        observations = []
        for job, jh, mh, replications in loaded:
            result = _reconstruct(job, jh, mh, requested_replications=replications)
            design = read_json(Path(job["output_dir"]) / "expected_design.json")
            observations.append({"job": job, "result": result, "design": design})
        report = analyze(observations, scope, near_zero, budget, levels, limits)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.input, args.output)


if __name__ == "__main__":
    main()
