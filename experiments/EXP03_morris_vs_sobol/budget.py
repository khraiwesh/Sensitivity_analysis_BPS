"""Calculate gross or theoretical nested budgets without assuming reuse."""

import argparse
import json


def budget(method, size, replications, datasets=1, seeds=1):
    if method not in ("morris", "sobol"):
        raise ValueError("Method must be morris or sobol.")
    for value in (size, replications, datasets, seeds):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError("Size and multipliers must be positive integers.")
    if method == "sobol" and size & (size - 1):
        raise ValueError("Sobol base size must be a power of two.")
    a = size * (7 if method == "morris" else 8)
    b = size * (6 if method == "morris" else 7)
    multiplier = replications * datasets * seeds
    return {"method": method, "size": size, "replications": replications,
            "datasets": datasets, "seeds": seeds,
            "with_gateway": a * multiplier, "without_gateway": b * multiplier,
            "total": (a + b) * multiplier}


def theoretical_extension(method, previous, size, replications, datasets=1, seeds=1):
    if previous >= size:
        raise ValueError("The previous size must be smaller than the new size.")
    before = budget(method, previous, replications, datasets, seeds)
    after = budget(method, size, replications, datasets, seeds)
    return {"assumption": "all prior sample and replication records independently verified",
            "with_gateway": after["with_gateway"] - before["with_gateway"],
            "without_gateway": after["without_gateway"] - before["without_gateway"],
            "total": after["total"] - before["total"]}


def theoretical_combined_extension(method, previous_size, previous_replications,
                                   size, replications, datasets=1, seeds=1):
    before = budget(method, previous_size, previous_replications, datasets, seeds)
    after = budget(method, size, replications, datasets, seeds)
    if (previous_size > size or previous_replications > replications
            or (previous_size == size and previous_replications == replications)):
        raise ValueError("The target must extend size, replications, or both.")
    return {
        "assumption": "all prior sample and replication records independently verified",
        "reusable": before["total"],
        "with_gateway": after["with_gateway"] - before["with_gateway"],
        "without_gateway": after["without_gateway"] - before["without_gateway"],
        "total": after["total"] - before["total"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--method", required=True, choices=("morris", "sobol"))
    parser.add_argument("--size", required=True, type=int)
    parser.add_argument("--replications", required=True, type=int)
    parser.add_argument("--datasets", default=1, type=int)
    parser.add_argument("--seeds", default=1, type=int)
    parser.add_argument("--previous", type=int)
    parser.add_argument("--previous-replications", type=int)
    args = parser.parse_args()
    result = {"gross": budget(args.method, args.size, args.replications,
                              args.datasets, args.seeds)}
    if args.previous_replications is not None:
        result["theoretical_extension"] = theoretical_combined_extension(
            args.method, args.previous if args.previous is not None else args.size,
            args.previous_replications, args.size, args.replications, args.datasets, args.seeds
        )
    elif args.previous is not None:
        result["theoretical_extension"] = theoretical_extension(
            args.method, args.previous, args.size, args.replications, args.datasets, args.seeds
        )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
