"""Evaluate the agreed EXP03 Sobol convergence criteria (protocol of 2026-12-11).

Input: one or more JSON files written by export_indices.py.
Per dataset x sampling seed x gateway variant x KPI, over the available doubling ladder:
  C1a top-3 membership identical at N/4, N/2, N
  C1b top-3 order identical at N/4, N/2, N (point estimates; CI overlaps reported, not resolved)
  C2  max_i |ST_i(N)-ST_i(N/2)| <= 0.05 and max_i |ST_i(N/2)-ST_i(N/4)| <= 0.05
  C3  full 95% CI width 2*ST_conf <= 0.10 for each top-3 group at N (primary); <= 0.05 reported
Recorded per criterion: the first N from which it holds at every larger tested N ("stable from").
N* = smallest tested N at which C1a, C1b, C2 and C3(0.10) all hold.
"""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

METRICS = {"cycle_time": "ACT", "processing_time": "APT", "waiting_time": "AWT"}
SHORT = {"Tasks and Resources Distributions": "TRD", "Arrival Distribution": "AD",
         "Resource Calendars": "RC", "Arrival Calendar": "AC", "Resource Numbers": "RN",
         "Gateways": "GW"}
C2_LIMIT, C3_PRIMARY, C3_STRICT = 0.05, 0.10, 0.05


def short(name):
    return SHORT.get(name, name)


def load(paths):
    jobs = []
    for path in paths:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        jobs.extend(j for j in data["jobs"] if not j.get("skipped"))
    return jobs


def top3(st):
    return [g for g, _ in sorted(st.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]


def overlaps(st, conf, groups):
    pairs = []
    for a, b in zip(groups, groups[1:]):
        if st[a] - conf[a] <= st[b] + conf[b]:
            pairs.append(f"{short(a)}~{short(b)}")
    return pairs


def stable_from(ns, holds):
    """First N from which the criterion holds at every larger tested N (None if never)."""
    result = None
    for n in reversed(ns):
        if holds.get(n):
            result = n
        else:
            break
    return result


def evaluate(jobs):
    ladders = defaultdict(dict)
    for job in jobs:
        if job["method"] != "sobol":
            continue
        key = (job["dataset"], job["sampling_seed"], job["variant"])
        if job["N"] in ladders[key]:
            raise ValueError(f"Duplicate N {job['N']} for {key}")
        ladders[key][job["N"]] = job
    per_n_rows, summary_rows = [], []
    for (dataset, seed, variant), by_n in sorted(ladders.items()):
        ns = sorted(by_n)
        for metric, label in METRICS.items():
            info = {}
            for n in ns:
                a = by_n[n]["analysis"][metric]
                st, conf = a["ST"], a["ST_conf"]
                if any(st[g] is None or conf[g] is None for g in st):
                    raise ValueError(f"Missing index for {dataset} {variant} N{n} {label}")
                t3 = top3(st)
                info[n] = {"st": st, "conf": conf, "s1": a["S1"], "top3": t3,
                           "widths": {g: 2 * conf[g] for g in st}}
            c1a, c1b, c2, c3, c3s = {}, {}, {}, {}, {}
            for i, n in enumerate(ns):
                cur = info[n]
                c3[n] = all(cur["widths"][g] <= C3_PRIMARY for g in cur["top3"])
                c3s[n] = all(cur["widths"][g] <= C3_STRICT for g in cur["top3"])
                max_dst = None
                if i >= 1 and ns[i - 1] * 2 == n:
                    prev = info[ns[i - 1]]
                    max_dst = max(abs(cur["st"][g] - prev["st"][g]) for g in cur["st"])
                if i >= 2 and ns[i - 1] * 2 == n and ns[i - 2] * 4 == n:
                    p1, p2 = info[ns[i - 1]], info[ns[i - 2]]
                    c1a[n] = set(cur["top3"]) == set(p1["top3"]) == set(p2["top3"])
                    c1b[n] = cur["top3"] == p1["top3"] == p2["top3"]
                    d1 = max(abs(cur["st"][g] - p1["st"][g]) for g in cur["st"])
                    d2 = max(abs(p1["st"][g] - p2["st"][g]) for g in cur["st"])
                    c2[n] = d1 <= C2_LIMIT and d2 <= C2_LIMIT
                per_n_rows.append({
                    "dataset": dataset, "seed": seed, "variant": variant, "kpi": label, "N": n,
                    "top3": " > ".join(short(g) for g in cur["top3"]),
                    "top3_ci_overlaps": ";".join(overlaps(cur["st"], cur["conf"], cur["top3"])) or "none",
                    "max_abs_dST_vs_prev": None if max_dst is None else round(max_dst, 4),
                    "max_top3_CI_width": round(max(cur["widths"][g] for g in cur["top3"]), 4),
                    "C1a": c1a.get(n), "C1b": c1b.get(n), "C2": c2.get(n),
                    "C3_0.10": c3[n], "C3_0.05": c3s[n],
                    **{f"ST_{short(g)}": round(cur["st"][g], 4) for g in sorted(cur["st"], key=short)},
                    **{f"CIw_{short(g)}": round(cur["widths"][g], 4) for g in sorted(cur["st"], key=short)},
                    **{f"S1_{short(g)}": None if cur["s1"][g] is None else round(cur["s1"][g], 4)
                       for g in sorted(cur["st"], key=short)},
                })
            nstar = next((n for n in ns if c1a.get(n) and c1b.get(n) and c2.get(n) and c3[n]), None)
            summary_rows.append({
                "dataset": dataset, "seed": seed, "variant": variant, "kpi": label,
                "N_tested": ",".join(map(str, ns)),
                "C1a_stable_from": stable_from(ns, c1a), "C1b_stable_from": stable_from(ns, c1b),
                "C2_stable_from": stable_from(ns, c2), "C3_0.10_stable_from": stable_from(ns, c3),
                "C3_0.05_stable_from": stable_from(ns, c3s),
                "N_star": nstar if nstar is not None else "not yet",
                "top3_at_max_N": " > ".join(short(g) for g in info[ns[-1]]["top3"]),
            })
    return per_n_rows, summary_rows


def write_csv(rows, path):
    keys = []
    for row in rows:
        keys.extend(k for k in row if k not in keys)
    with open(path, "w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exports", nargs="+")
    parser.add_argument("--out", required=True, help="output directory")
    args = parser.parse_args()
    per_n, summary = evaluate(load(args.exports))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(per_n, out / "convergence_per_N.csv")
    write_csv(summary, out / "convergence_summary.csv")
    for row in summary:
        print(row)


if __name__ == "__main__":
    main()
