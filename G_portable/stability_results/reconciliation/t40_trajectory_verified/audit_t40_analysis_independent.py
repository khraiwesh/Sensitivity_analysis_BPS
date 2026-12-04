"""Independently audit saved T20/T40 comparisons without simulations."""

import csv
import hashlib
import json
import math
import statistics
import argparse
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(name):
    with (ROOT / name).open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def gap(a, b):
    return abs(a - b) / max(abs(a), abs(b)) if max(abs(a), abs(b)) else 0


def percentile(values, p):
    values = sorted(values)
    i = (len(values) - 1) * p
    j = math.floor(i)
    return values[j] + (values[math.ceil(i)] - values[j]) * (i - j)


def main():
    global ROOT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    ROOT = parser.parse_args().root
    manifest = json.loads((ROOT / "manifest.json").read_text())
    assert manifest["status"] == "passed"
    for name, expected in manifest["files"].items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected
    responses, indices, comparisons, reversals, reconciliation = (
        read(name) for name in (
            "mean_responses.csv", "morris_indices.csv", "ranking_comparisons.csv",
            "ranking_reversals.csv", "t20_reconciliation.csv",
        )
    )
    assert [len(x) for x in (responses, indices, comparisons, reconciliation)] == [
        15120, 648, 54, 162
    ]
    assert len({(x["dataset"], x["allocation"], x["sample_id"], x["metric"])
                for x in responses}) == 15120
    assert all(math.isfinite(float(x["avg"])) for x in responses)
    response_lookup = {
        (r["dataset"], r["allocation"], r["sample_id"], r["metric"]): float(r["avg"])
        for r in responses
    }
    by_key = defaultdict(dict)
    for row in indices:
        key = (row["dataset"], row["profile"], row["kpi"], row["trajectories"])
        assert row["group"] not in by_key[key]
        assert all(math.isfinite(float(row[k])) for k in ("mu_star", "mu_star_conf"))
        assert float(row["mu_star"]) >= 0 and float(row["mu_star_conf"]) >= 0
        by_key[key][row["group"]] = row
    assert len(by_key) == 108 and all(len(v) == 6 for v in by_key.values())
    metrics = {"ACT": "cycle_time", "APT": "processing_time", "AWT": "waiting_time"}
    designs = {
        name: json.loads((ROOT / "designs" / f"{name}_design_t40.json").read_text())
        for name in ("BPIC_2012", "Sepsis", "CallCenter")
    }
    max_error = 0.0
    for (dataset, profile, kpi, t), result in by_key.items():
        design = designs[dataset]
        groups = design["problem"]["groups"]
        samples = design["samples"][:int(t) * 7]
        assert len(samples) == int(t) * 7
        effects = defaultdict(list)
        for start in range(0, len(samples), 7):
            seen = set()
            for step in range(6):
                a, b = samples[start + step:start + step + 2]
                changed = {groups[i] for i, (x, y) in enumerate(zip(a, b))
                           if abs(x - y) > 1e-12}
                assert len(changed) == 1
                group = changed.pop()
                assert group not in seen
                seen.add(group)
                key = (dataset, profile.removeprefix("seed_"))
                before = response_lookup[(*key, str(start + step), metrics[kpi])]
                after = response_lookup[(*key, str(start + step + 1), metrics[kpi])]
                effects[group].append(abs(after - before) / (2 / 3))
            assert seen == set(result)
        for group, values in effects.items():
            computed = statistics.mean(values)
            actual = float(result[group]["mu_star"])
            max_error = max(max_error, abs(computed - actual))
            assert math.isclose(computed, actual, rel_tol=1e-10, abs_tol=1e-6), (
                dataset, profile, kpi, t, group, computed, actual
            )
    grouped = defaultdict(list)
    changes = defaultdict(list)
    ci_changes = defaultdict(list)
    ci_increase = Counter()
    total_reversals = total_pairs = near = 0
    for row in comparisons:
        dataset, profile, kpi = (row[k] for k in ("dataset", "profile", "kpi"))
        left, right = (by_key[(dataset, profile, kpi, t)] for t in ("20", "40"))
        lv = {g: float(x["mu_star"]) for g, x in left.items()}
        rv = {g: float(x["mu_star"]) for g, x in right.items()}
        assert lv.keys() == rv.keys()
        leaders = lambda v: {g for g in v if v[g] == max(v.values())}
        ranks = lambda v: {g: 1 + sum(v[h] > v[g] for h in v) for g in v}
        tops = lambda v: {g for g, rank in ranks(v).items() if rank <= 3}
        assert (leaders(lv) == leaders(rv)) == (row["leader_exact"] == "True")
        assert (tops(lv) == tops(rv)) == (row["top3_exact"] == "True")
        assert (ranks(lv) == ranks(rv)) == (row["full_ranking_exact"] == "True")
        assert len(tops(lv) & tops(rv)) == int(row["top3_intersection"])
        eligible = [(a, b) for a, b in combinations(sorted(lv), 2)
                    if lv[a] != lv[b] and rv[a] != rv[b]]
        flips = [(a, b) for a, b in eligible
                 if (lv[a] > lv[b]) != (rv[a] > rv[b])]
        close = [(a, b) for a, b in flips
                 if gap(lv[a], lv[b]) <= .1 and gap(rv[a], rv[b]) <= .1]
        assert len(eligible) == int(row["comparable_pairs"])
        assert len(flips) == int(row["strict_reversals"])
        assert len(close) == int(row["near_reversals_10pct"])
        for t in (.01, .05, .1, .2):
            name = f"{round(t * 100)}pct"
            for vals, label in ((lv, "t20"), (rv, "t40")):
                tier = {g for g in vals if gap(vals[g], max(vals.values())) <= t}
                assert tier == set(row[f"tier_{label}_{name}"].split(" | "))
        for g in lv:
            if max(lv[g], rv[g]) > 0:
                changes[(dataset, kpi)].append(gap(lv[g], rv[g]))
            c20, c40 = (float(x[g]["mu_star_conf"]) for x in (left, right))
            if c20 > 0:
                ci_changes[(dataset, kpi)].append(c40 / c20)
                ci_increase[(dataset, kpi)] += c40 > c20
        grouped[(dataset, kpi)].append(row)
        total_pairs += len(eligible)
        total_reversals += len(flips)
        near += len(close)
    assert len(reversals) == total_reversals
    print("ALL:", len(comparisons), "comparisons;", total_pairs, "eligible pairs;",
          total_reversals, "reversals;", near, "near at 10% at both endpoints")
    print("Independently reconstructed all 648 mu-star values; max absolute difference:",
          max_error)
    print("T20 reconciliation maxima:", {
        field: max(float(r["max_abs_difference"]) for r in reconciliation
                   if r["field"] == field)
        for field in ("mu_star", "mu_star_conf", "rank")
    })
    for (dataset, kpi), rows in sorted(grouped.items()):
        print("\n", dataset, kpi,
              "leader/top3/full/tier10:",
              *(sum(r[f] == "True" for r in rows) for f in (
                  "leader_exact", "top3_exact", "full_ranking_exact", "tier_exact_10pct")),
              "reversals", sum(int(r["strict_reversals"]) for r in rows),
              "10%near", sum(int(r["near_reversals_10pct"]) for r in rows),
              "ties", sum(int(r["tied_pairs_excluded"]) for r in rows),
              "mu median/p90", round(statistics.median(changes[(dataset, kpi)]) * 100, 2),
              round(percentile(changes[(dataset, kpi)], .9) * 100, 2),
              "CI ratio median/inc/n", round(statistics.median(ci_changes[(dataset, kpi)]), 3),
              ci_increase[(dataset, kpi)], len(ci_changes[(dataset, kpi)]))
        for t in ("20", "40"):
            part = by_key[(dataset, "seed_13", kpi, t)]
            print("  seed13 T" + t, "; ".join(
                f"{g}={float(r['mu_star']):.3f} +/- {float(r['mu_star_conf']):.3f}"
                for g, r in sorted(part.items(), key=lambda x: -float(x[1]["mu_star"]))
            ))
    print("\nAll changed top3 or leaders: ")
    for row in comparisons:
        if row["leader_exact"] == "False" or row["top3_exact"] == "False":
            print(row["dataset"], row["profile"], row["kpi"],
                  "leaders", row["t20_leaders"], "=>", row["t40_leaders"],
                  "top3", row["t20_top3_including_ties"], "=>", row["t40_top3_including_ties"])
    print("audit passed")


if __name__ == "__main__":
    main()
