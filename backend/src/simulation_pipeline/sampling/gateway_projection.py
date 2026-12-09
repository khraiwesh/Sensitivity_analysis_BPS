"""Project grouped Morris trajectories while retaining their shared steps."""

import numpy as np


def project_without_gateway(problem, samples, num_levels):
    groups = list(problem["groups"])
    names = list(problem["names"])
    bounds = list(problem["bounds"])
    matrix = np.asarray(samples, dtype=float)
    if len(groups) != len(names) or len(bounds) != len(names):
        raise ValueError("Morris problem columns are inconsistent.")
    if problem["num_vars"] != len(names) or matrix.ndim != 2 or matrix.shape[1] != len(names):
        raise ValueError("Morris matrix does not match the problem.")
    if not isinstance(num_levels, int) or num_levels < 4 or num_levels % 2:
        raise ValueError("Morris levels must be even and at least four.")
    ordered_groups = list(dict.fromkeys(groups))
    if "Gateways" not in ordered_groups or len(ordered_groups) != 6:
        raise ValueError("Projection requires a six-group design with Gateways.")
    if not np.isfinite(matrix).all() or any(list(bound) != [0.05, 0.95] for bound in bounds):
        raise ValueError("Projection requires finite samples with Configuration G bounds.")
    grid = np.linspace(0.05, 0.95, num_levels)
    if not np.all(np.min(np.abs(matrix[..., None] - grid), axis=2) < 1e-10):
        raise ValueError("Morris samples are not on the required grid.")
    size = len(ordered_groups) + 1
    if not len(matrix) or len(matrix) % size:
        raise ValueError("The source Morris trajectories are incomplete.")

    step = 0.9 * num_levels / (2 * (num_levels - 1))
    retained = []
    gateway_steps = []
    for start in range(0, len(matrix), size):
        seen = []
        skip = None
        for offset, delta in enumerate(np.diff(matrix[start:start + size], axis=0)):
            changed = np.flatnonzero(np.abs(delta) > 1e-10)
            touched = {groups[index] for index in changed}
            if len(touched) != 1 or not np.allclose(
                np.abs(delta[changed]), step, rtol=0, atol=1e-10
            ):
                raise ValueError("Invalid grouped Morris elementary step.")
            group = next(iter(touched))
            seen.append(group)
            if group == "Gateways":
                skip = start + offset + 1
                gateway_steps.append([start + offset, skip])
        if len(set(seen)) != len(ordered_groups) or set(seen) != set(ordered_groups):
            raise ValueError("Every source trajectory must change each group once.")
        retained.extend(index for index in range(start, start + size) if index != skip)

    columns = [index for index, group in enumerate(groups) if group != "Gateways"]
    projected = {
        "num_vars": len(columns),
        "names": [names[index] for index in columns],
        "bounds": [bounds[index] for index in columns],
        "groups": [groups[index] for index in columns],
        "gateway_projection": {
            "source_sample_ids": retained,
            "gateway_steps": gateway_steps,
            "source_trajectory_size": size,
        },
    }
    return projected, matrix[np.ix_(retained, columns)], retained
