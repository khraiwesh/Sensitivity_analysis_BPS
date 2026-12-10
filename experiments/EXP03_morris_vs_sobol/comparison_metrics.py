"""Tie-aware comparison of sensitivity scores; undefined indices remain undefined."""

import argparse
import itertools
import json
import math
from pathlib import Path

from scipy.stats import rankdata, spearmanr

THRESHOLDS = (0.01, 0.05, 0.10, 0.20)


def _score(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Scores must be numeric or null.")
    if not math.isfinite(value):
        raise ValueError("Non-finite scores must be represented explicitly as null.")
    return float(value)


def _ranking(scores):
    values = {}
    for group, score in scores.items():
        values.setdefault(score, []).append(group)
    return [{"score": value, "groups": sorted(values[value])}
            for value in sorted(values, reverse=True)]


def _top(scores, k):
    ordered = sorted(scores.values(), reverse=True)
    boundary = ordered[min(k, len(ordered)) - 1]
    return {group for group, value in scores.items() if value >= boundary}


def compare_scores(left, right):
    if not left or set(left) != set(right):
        raise ValueError("Both scores must contain the same nonempty groups.")
    left = {key: _score(value) for key, value in left.items()}
    right = {key: _score(value) for key, value in right.items()}
    undefined = sorted(group for group in left if left[group] is None or right[group] is None)
    if undefined:
        return {"undefined_groups": undefined, "comparison": None}
    groups = sorted(left)
    ranks_l = _ranking(left)
    ranks_r = _ranking(right)
    top = {}
    for k in range(1, min(4, len(groups)) + 1):
        a, b = _top(left, k), _top(right, k)
        top[str(k)] = {"left": sorted(a), "right": sorted(b), "agreement": a == b,
                       "overlap": len(a & b), "jaccard": len(a & b) / len(a | b)}
    pairs = []
    for a, b in itertools.combinations(groups, 2):
        l, r = left[a] - left[b], right[a] - right[b]
        denominator_l = max(abs(left[a]), abs(left[b]))
        denominator_r = max(abs(right[a]), abs(right[b]))
        gap_l = abs(l) / denominator_l if denominator_l else 0.0
        gap_r = abs(r) / denominator_r if denominator_r else 0.0
        pairs.append({"groups": [a, b], "left_gap": gap_l, "right_gap": gap_r,
                      "order_agreement": (l > 0) - (l < 0) == (r > 0) - (r < 0),
                      "within_tolerance": {
                          str(t): {"left": gap_l <= t, "right": gap_r <= t}
                          for t in THRESHOLDS}})
    lvals, rvals = [left[g] for g in groups], [right[g] for g in groups]
    rho = None
    if len(set(lvals)) > 1 and len(set(rvals)) > 1:
        rho = float(spearmanr(rankdata(lvals), rankdata(rvals)).statistic)
    return {
        "undefined_groups": [],
        "comparison": {
            "left_ranking": ranks_l, "right_ranking": ranks_r,
            "full_ranking_agreement": [x["groups"] for x in ranks_l] == [x["groups"] for x in ranks_r],
            "top_k": top, "spearman": rho, "pairs": pairs,
            "pairwise_order_agreement": (
                sum(pair["order_agreement"] for pair in pairs) / len(pairs) if pairs else None
            ),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True,
                        help="JSON with left and right mappings of group to score or null.")
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8"))
    print(json.dumps(compare_scores(data["left"], data["right"]), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
