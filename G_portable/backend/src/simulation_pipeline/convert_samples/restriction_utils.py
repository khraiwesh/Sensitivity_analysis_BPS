"""
Shared, additive helpers for the A/B/C perturbation-magnitude robustness
study (ICPM reviewer response).

Every helper here is OPT-IN: existing callers are unaffected unless they
explicitly pass a restriction parameter. No existing behavior (Configuration
A) is changed by importing this module.

Per the review requirements: a restriction is NEVER silently relaxed or
substituted. If a +/-R window around a parameter's baseline mean is not a
valid, non-degenerate sub-interval of its original truncation bounds, an
`InvalidRestrictionError` is raised so the caller can report/handle it
explicitly (e.g. exclude that specific parameter, or abort config C).
"""
from typing import Tuple


class InvalidRestrictionError(ValueError):
    """Raised when a +/-R tightened bound is mathematically invalid for a
    specific distribution instance. Must be handled explicitly by the
    caller -- never caught-and-ignored internally."""


def tighten_duration_bounds(
    mean: float,
    low: float,
    high: float,
    relative: float,
    *,
    min_width_fraction: float = 0.01,
    label: str = "",
) -> Tuple[float, float]:
    """
    Tighten a [low, high] truncation window to
        [max(low, mean*(1-relative)), min(high, mean*(1+relative))].

    Raises InvalidRestrictionError (never silently falls back to the
    original window) if:
      - the baseline mean is non-positive, or
      - the tightened window is empty/inverted (t_low >= t_high), or
      - the tightened window collapses to less than `min_width_fraction`
        of the original window's width (numerically degenerate).
    """
    if mean is None or mean <= 0:
        raise InvalidRestrictionError(
            f"{label}: non-positive baseline mean ({mean}); cannot apply a "
            f"+/-{relative:.0%} restriction."
        )
    t_low = max(low, mean * (1 - relative))
    t_high = min(high, mean * (1 + relative))
    if not (t_low < t_high):
        raise InvalidRestrictionError(
            f"{label}: tightened window [{t_low}, {t_high}] is empty/inverted "
            f"for mean={mean}, original=[{low},{high}], R={relative:.0%}."
        )
    orig_width = high - low
    if orig_width > 0 and (t_high - t_low) / orig_width < min_width_fraction:
        raise InvalidRestrictionError(
            f"{label}: tightened window collapses to "
            f"{(t_high - t_low) / orig_width:.4%} of the original width "
            f"(mean={mean}, original=[{low},{high}], R={relative:.0%})."
        )
    return t_low, t_high


def retained_fraction_corrected(u, min_retained_fraction: float = 0.05):
    """
    Map a percentile `u` already in [0.05, 0.95] (SALib's own sampling
    bounds) directly onto a retained-fraction output range
    [min_retained_fraction, 1.0], WITHOUT re-normalizing by the realized
    sample column's own empirical min/max (the bug present in the original
    `uniforms_to_hours_resource_calendars` / `uniforms_to_hours_arrival_calendar`).

    min_retained_fraction=0.05 reproduces the *intended* (bug-free) output
    range of the original implementation (Configuration B).
    min_retained_fraction=0.70 implements the restricted range (Configuration C).
    """
    return min_retained_fraction + (1.0 - min_retained_fraction) * ((u - 0.05) / 0.90)


def theta_from_percentile(u, theta_lo: float = 0.7, theta_hi: float = 1.3):
    """
    Map a percentile `u` already in [0.05, 0.95] (SALib's own sampling
    bounds) onto a multiplicative scaling factor theta in
    [theta_lo, theta_hi], via the same affine-remap pattern used by
    `retained_fraction_corrected`.

    By construction, theta(0.5) == 1.0 (up to floating-point precision,
    since 0.5 is the exact midpoint of [0.05, 0.95]) -- i.e. the midpoint
    of the SALib sampling range always corresponds to the UNPERTURBED
    baseline distribution, satisfying "theta=1 reproduces baseline".
    """
    return theta_lo + (theta_hi - theta_lo) * ((u - 0.05) / 0.90)


# Required distribution_params length per family, per the Prosimos/
# pix_framework convention (DurationDistribution.from_dict), verified
# directly against the installed dependency:
#   fix: [value] ; uniform: [min, max] ; expon: [mean, min, max] ;
#   norm/gamma/lognorm: [mean, var_or_std, min, max]
_FAMILY_PARAM_COUNT = {
    "fix": 1,
    "uniform": 2,
    "expon": 3,
    "norm": 4,
    "gamma": 4,
    "lognorm": 4,
}


def scale_distribution_params(
    distribution_name: str,
    params: list,
    theta: float,
) -> list:
    """
    Scale a baseline distribution's parameters by theta, implementing
    Y = theta * X for the family, which (per the closed-form derivation):
      - preserves the distribution FAMILY and all shape parameters
        (Gamma's shape `a`, Lognormal's `sigma`) EXACTLY, for any theta > 0;
      - changes the coefficient of variation NOT AT ALL (CV is scale-
        invariant) but changes the absolute variance by theta**2 and the
        absolute std by theta;
      - reduces to the identity transform at theta == 1.0.

    Parameters
    ----------
    distribution_name : str
        One of "fix", "uniform", "expon", "norm", "gamma", "lognorm".
    params : list of float
        Baseline distribution_params values, in the exact order expected
        by Prosimos (see `_FAMILY_PARAM_COUNT`/module docstring).
    theta : float
        Positive scaling factor (theta=1 => unchanged baseline).

    Returns
    -------
    list of float
        Scaled parameters, same length and order as `params`.

    Raises
    ------
    ValueError
        If theta <= 0, or distribution_name is not one of the six
        supported families, or params has the wrong length for that
        family -- never silently truncated/padded.
    """
    if theta is None or theta <= 0:
        raise ValueError(f"theta must be > 0, got {theta!r}")
    d = distribution_name.lower()
    if d not in _FAMILY_PARAM_COUNT:
        raise ValueError(f"Unsupported distribution_name for scaling: {distribution_name!r}")
    expected_n = _FAMILY_PARAM_COUNT[d]
    if len(params) != expected_n:
        raise ValueError(
            f"{d}: expected {expected_n} distribution_params, got {len(params)}: {params}"
        )

    if d == "fix":
        # [value]
        return [theta * params[0]]
    elif d == "uniform":
        # [min, max] -- scale both bounds
        return [theta * params[0], theta * params[1]]
    elif d == "expon":
        # [mean, min, max]
        return [theta * params[0], theta * params[1], theta * params[2]]
    elif d in ("norm",):
        # [mean, std, min, max] -- scale ALL FOUR by theta (std scales
        # linearly, not quadratically, unlike variance)
        return [theta * p for p in params]
    elif d in ("gamma", "lognorm"):
        # [mean, var, min, max] -- mean/min/max scale by theta, VARIANCE
        # scales by theta**2 (Var(theta*X) = theta**2 * Var(X))
        mean, var, low, high = params
        return [theta * mean, (theta ** 2) * var, theta * low, theta * high]


def baseline_mean(distribution_name: str, params: list) -> float:
    """
    Compute the baseline central-tendency value for a distribution,
    consistent with the convention used elsewhere in this pipeline
    (parameter_1 is 'mean' for norm/gamma/lognorm/expon/fix; for uniform,
    the mean is the midpoint of [min, max]).
    """
    d = distribution_name.lower()
    if d == "uniform":
        return (params[0] + params[1]) / 2.0
    return params[0]


def achievable_levels(baseline_hours: int, min_retained_fraction: float) -> list:
    """
    Integer hour-counts h in [1, baseline_hours] with h/baseline_hours in
    [min_retained_fraction, 1.0], assuming CEILING rounding is used for
    discretization (the only rounding mode that guarantees the floor is
    respected). Returns the list of achievable levels.
    """
    import math
    lo = math.ceil(min_retained_fraction * baseline_hours)
    return list(range(lo, int(baseline_hours) + 1))


def count_frozen_calendars(base_hours_by_name: dict, min_retained_fraction: float) -> dict:
    """
    For a {calendar_name: baseline_working_hours} mapping, determine which
    calendars have <2 achievable integer levels within
    [min_retained_fraction, 1.0] under ceiling rounding -- i.e. which
    calendars will ALWAYS render at exactly baseline (100%, frozen) and
    therefore cannot meaningfully vary within the restricted range.

    This must be surfaced explicitly to the user/report -- never silently
    hidden -- per the "do not silently change the intended perturbation
    bounds" requirement.

    Returns
    -------
    dict with keys:
      "frozen": list of (name, baseline_hours) pairs with <2 achievable levels,
      "variable": list of (name, baseline_hours, n_levels) pairs with >=2 levels,
      "n_frozen": int, "n_variable": int, "n_total": int.
    """
    frozen, variable = [], []
    for name, h in base_hours_by_name.items():
        levels = achievable_levels(h, min_retained_fraction)
        if len(levels) <= 1:
            frozen.append((name, h))
        else:
            variable.append((name, h, len(levels)))
    return {
        "frozen": frozen,
        "variable": variable,
        "n_frozen": len(frozen),
        "n_variable": len(variable),
        "n_total": len(base_hours_by_name),
    }
