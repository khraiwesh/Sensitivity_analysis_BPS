"""Project first/total-order Saltelli blocks onto the shared groups."""

import numpy as np


def project_sobol_without_gateway(problem, samples, *, calc_second_order=False):
    if calc_second_order:
        raise ValueError("Gateway Sobol projection supports first/total order only.")
    names = list(problem["names"])
    groups = list(problem["groups"])
    bounds = list(problem["bounds"])
    matrix = np.asarray(samples, dtype=float)
    if len(names) != len(groups) or len(names) != len(bounds):
        raise ValueError("Sobol problem columns are inconsistent.")
    if problem["num_vars"] != len(names) or matrix.ndim != 2 or matrix.shape[1] != len(names):
        raise ValueError("Sobol matrix does not match the problem.")
    ordered = list(dict.fromkeys(groups))
    if len(ordered) != 6 or "Gateways" not in ordered:
        raise ValueError("Projection requires six groups including Gateways.")
    if not np.isfinite(matrix).all() or any(list(bound) != [0.05, 0.95] for bound in bounds):
        raise ValueError("Projection requires finite samples and Configuration G bounds.")
    if np.any(matrix < 0.05 - 1e-12) or np.any(matrix > 0.95 + 1e-12):
        raise ValueError("Sobol samples are outside the configured bounds.")
    block_size = len(ordered) + 2
    if not len(matrix) or len(matrix) % block_size:
        raise ValueError("Incomplete first/total-order Saltelli blocks.")
    group_array = np.asarray(groups, dtype=object)
    keep_columns = np.flatnonzero(group_array != "Gateways")
    retained = []
    for start in range(0, len(matrix), block_size):
        a = matrix[start]
        b = matrix[start + block_size - 1]
        retained.append(start)
        for offset, group in enumerate(ordered, start=1):
            expected = np.where(group_array == group, b, a)
            if not np.array_equal(matrix[start + offset], expected):
                raise ValueError(f"Invalid Saltelli hybrid for {group}.")
            if group != "Gateways":
                retained.append(start + offset)
        retained.append(start + block_size - 1)
    projected = {
        "num_vars": len(keep_columns),
        "names": [names[i] for i in keep_columns],
        "bounds": [bounds[i] for i in keep_columns],
        "groups": [groups[i] for i in keep_columns],
        "gateway_projection": {
            "method": "sobol_first_total",
            "source_sample_ids": retained,
            "source_block_size": block_size,
        },
    }
    return projected, matrix[np.ix_(retained, keep_columns)], retained
