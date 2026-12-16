"""Cross-seed ranking comparison for EXP03 Sobol (seeds 100, 200, 300), from convergence_per_N.csv files."""
import csv, json, sys, collections
from pathlib import Path
BASE = Path(__file__).resolve().parent.parent  # EXP03_morris_vs_sobol/ in the results branch
# seed 100: <DATASET>/convergence/ (BPIC 2012 from batch 4, ACR and BPIC 2017 from batch 5);
# seeds 200 and 300: <DATASET>/convergence_seeds200_300/ (batch 6)
files = {(ds, sub): BASE / ds / sub / "convergence_per_N.csv"
         for ds in ("ACR", "BPIC_2012", "BPIC_2017") for sub in ("convergence", "convergence_seeds200_300")}
R = {}
for (ds, sub), f in files.items():
    for r in csv.DictReader(open(f)):
        if r["dataset"] != ds: continue
        seed = int(r.get("seed") or 100)
        if (sub == "convergence") != (seed == 100): continue
        R[(r["dataset"], r["variant"], r["kpi"], seed, int(r["N"]))] = r
def top(r, k):
    return [g.strip() for g in r["top3"].replace("|", ">").split(">")][:k]
combos = sorted({k[:3] for k in R})
assert len(combos) == 18, len(combos)
Ns = [16, 32, 64, 128]
out = {}
# A: N64 top-2 vs seed-100 reference (top-2 at seed-100 max N)
refN = {c: max(k[4] for k in R if k[:3] == c and k[3] == 100) for c in combos}
A = collections.Counter(); A_detail = []
for c in combos:
    ref = top(R[c + (100, refN[c])], 2)
    for s in (100, 200, 300):
        for n in Ns:
            ok = top(R[c + (s, n)], 2) == ref
            A[(s, n)] += ok
            if n == 64 and not ok: A_detail.append((c, s, top(R[c + (s, 64)], 2), ref, refN[c]))
out["top2_equal_seed100_maxN"] = {f"s{s}_N{n}": A[(s, n)] for s in (100, 200, 300) for n in Ns}
out["N64_mismatches"] = [dict(combo="/".join(c), seed=s, top2_N64=t, top2_ref=r, refN=n) for c, s, t, r, n in A_detail]
# B: all three seeds agree at each N
B = {}
for n in Ns:
    for name, k, ordered in (("top1", 1, True), ("top2_ordered", 2, True), ("top2_set", 2, False), ("top3_set", 3, False), ("top3_ordered", 3, True)):
        cnt = 0
        for c in combos:
            v = [tuple(top(R[c + (s, n)], k)) if ordered else frozenset(top(R[c + (s, n)], k)) for s in (100, 200, 300)]
            cnt += len(set(v)) == 1
        B[f"N{n}_{name}"] = cnt
out["all_three_seeds_agree"] = B
# C: per seed, first N (within 16..128) from which top-2 stays equal to its own N128 top-2
C = collections.Counter()
for c in combos:
    for s in (100, 200, 300):
        t128 = top(R[c + (s, 128)], 2); st = None
        for i, n in enumerate(Ns):
            if all(top(R[c + (s, m)], 2) == t128 for m in Ns[i:]): st = n; break
        C[(s, st)] += 1
out["top2_stable_from_within_N16_128"] = {f"s{s}": {f"N{n}": C[(s, n)] for n in Ns} for s in (100, 200, 300)}
# D: seed 200/300 criteria at N128 (and seed 100 at N128 for comparison)
D = collections.Counter()
for c in combos:
    for s in (100, 200, 300):
        r = R[c + (s, 128)]
        for crit in ("C1a", "C1b", "C2", "C3_0.10"):
            D[(s, crit)] += r[crit] in ("True", "true", "1", "yes", "Y")
out["criteria_met_at_N128"] = {f"s{s}": {crit: D[(s, crit)] for crit in ("C1a", "C1b", "C2", "C3_0.10")} for s in (100, 200, 300)}
# E: top-3 CI widths at N128 by seed (max over top3)
E = {}
for c in combos:
    E["/".join(c)] = {f"s{s}": round(float(R[c + (s, 128)]["max_top3_CI_width"]), 3) for s in (100, 200, 300)}
out["max_top3_CI_width_N128"] = E
# F: per-combo top-2 at N64 and N128 for each seed
out["top2_table"] = {"/".join(c): {f"s{s}": {f"N{n}": ">".join(top(R[c + (s, n)], 2)) for n in (64, 128)} for s in (100, 200, 300)} | {"ref": ">".join(top(R[c + (100, refN[c])], 2)) + f" (N{refN[c]})"} for c in combos}
json.dump(out, open(Path(__file__).resolve().parent / "seed_compare.json", "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if k not in ("top2_table", "max_top3_CI_width_N128")}, indent=1))
