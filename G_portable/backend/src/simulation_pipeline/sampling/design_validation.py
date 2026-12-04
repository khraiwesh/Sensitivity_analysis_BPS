import json
from pathlib import Path
from typing import Any

import numpy as np


def assert_sampling_design_matches(
    problem: dict[str, Any],
    samples: np.ndarray,
    persisted_design_path: str | Path,
) -> None:
    """Require exact equality with a persisted sampling problem and matrix."""
    with Path(persisted_design_path).open("r", encoding="utf-8") as file:
        persisted = json.load(file)

    if not isinstance(persisted, dict):
        raise ValueError("Persisted sampling design must be a JSON object.")
    if "problem" not in persisted or "samples" not in persisted:
        raise ValueError(
            "Persisted sampling design must contain 'problem' and 'samples'."
        )
    if problem != persisted["problem"]:
        raise RuntimeError(
            "Regenerated sampling problem definition does not exactly match "
            f"the persisted design at {persisted_design_path}."
        )

    expected_samples = np.asarray(persisted["samples"], dtype=float)
    if (
        samples.ndim != 2
        or expected_samples.ndim != 2
        or samples.shape != expected_samples.shape
        or not np.array_equal(samples, expected_samples)
    ):
        raise RuntimeError(
            "Regenerated sample matrix does not exactly match "
            f"the persisted design at {persisted_design_path}."
        )
