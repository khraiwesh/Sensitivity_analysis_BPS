# Offline reconciliation of Morris trajectory summaries

## Scope and method

This is an offline audit only. No simulator was invoked, no new simulation
was launched, and Configuration G was not modified. The primary
estimand is the Morris index computed from the per-configuration mean KPI
across simulation seeds 100, 101, and 102. For each saved nested T80
design, T10/T20/T40/T80 use the first 70/140/280/560 design rows
(7 rows per trajectory). Morris analysis used four levels, 100
bootstrap resamples, and analysis seed 100.

Corrected `corrected_avg` values were averaged across simulation seeds
at each design row before Morris analysis. This is the `mean_kpi`
estimand, not the arithmetic mean of separate per-seed Morris indices.
T10 statistics were reconstructed from the first 10 trajectories of
the persisted T80 designs because no separate T10 statistics file was
present in the saved trajectory-convergence output.

## Findings

- Reconstructed and checked 216 saved T20/T40/T80
  `mean_kpi` group indices against the corrected trajectory statistics;
  ranks match and maximum absolute differences for `mu*` and its
  uncertainty half-width are reported in `validation_summary.json`.
- The packaged combined comparison table contains 72 trajectory rows.
  Its corrected comparison fields disagree with the reconstructed
  `mean_kpi` results in 80
  fields. `trajectory_pair_reconciliation.csv` identifies each affected
  field; the reconciled full table updates only corrected trajectory
  columns and preserves historical columns and all non-trajectory rows.
- The old table's corrected comparisons also do not reproduce the
  alternative arithmetic mean of per-seed `mu*` vectors. This rules out
  that simple aggregation substitution as a complete explanation, but
  does not identify the missing producer's exact error.
- Corrected allocation, perturbation-range, and replication comparison
  rows were independently rebuilt from their corrected group-score
  vectors. The current-code case-count group indices and ranking rows
  were also checked against their corrected source indices.

### Trajectory-count comparison against T80

T80 is a finite reference, not evidence of convergence. Leader, top-three,
and full-rank stability are distinct from `mu*` magnitude stability.

| T | Median/P90 relative `mu*` change | Leader | Exact top three | Mean overlap | Full rank | Strict pairs | Tolerance-aware pairs (1/5/10/20%) | Decision-tier Jaccard (1/5/10/20%) |
|---:|---:|---:|---:|---:|---:|---:|---|---|
| 10 | 11.8%/23.9% | 10/12 | 10/12 | 2.83/3 | 8/12 | 96.1% | 96.1%/96.1%/96.7%/98.3% | 0.833/0.792/0.861/0.722 |
| 20 | 6.5%/16.0% | 10/12 | 10/12 | 2.83/3 | 7/12 | 95.6% | 95.6%/95.6%/97.8%/98.9% | 0.833/0.792/0.917/0.833 |
| 40 | 3.0%/14.2% | 11/12 | 10/12 | 2.83/3 | 7/12 | 95.6% | 95.6%/96.7%/97.8%/99.4% | 0.917/0.833/0.917/0.958 |
| 80 | 0.0%/0.0% | 12/12 | 12/12 | 3.00/3 | 12/12 | 100.0% | 100.0%/100.0%/100.0%/100.0% | 1.000/1.000/1.000/1.000 |

### Tolerance-aware reversals and leading importance tiers

A reversed pair is treated as near-equivalent at threshold `t` only
when its relative separation is at most `t` at both endpoints.
Agreement is one minus material reversals divided by pairs strictly
ordered at both endpoints. Leading-tier membership is defined
descriptively as groups within the same relative threshold of the
largest `mu*`; every threshold is retained, not selected as a
universal cutoff. The leading-tier Jaccard is a descriptive
decision-stability proxy for whether the same groups would be
prioritized for analyst attention; it is not evidence about an
actual downstream intervention.

| T | Gap tolerance | Eligible pairs | Strict reversals | Near-equivalent reversals | Material reversals | Tolerance-aware agreement | Exact leading-tier set | Mean leading-tier Jaccard |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10 | 1% | 180 | 7 | 0 | 7 | 96.1% | 10/12 | 0.833 |
| 10 | 5% | 180 | 7 | 0 | 7 | 96.1% | 9/12 | 0.792 |
| 10 | 10% | 180 | 7 | 1 | 6 | 96.7% | 9/12 | 0.861 |
| 10 | 20% | 180 | 7 | 4 | 3 | 98.3% | 5/12 | 0.722 |
| 20 | 1% | 180 | 8 | 0 | 8 | 95.6% | 10/12 | 0.833 |
| 20 | 5% | 180 | 8 | 0 | 8 | 95.6% | 9/12 | 0.792 |
| 20 | 10% | 180 | 8 | 4 | 4 | 97.8% | 10/12 | 0.917 |
| 20 | 20% | 180 | 8 | 6 | 2 | 98.9% | 8/12 | 0.833 |
| 40 | 1% | 180 | 8 | 0 | 8 | 95.6% | 11/12 | 0.917 |
| 40 | 5% | 180 | 8 | 2 | 6 | 96.7% | 9/12 | 0.833 |
| 40 | 10% | 180 | 8 | 4 | 4 | 97.8% | 10/12 | 0.917 |
| 40 | 20% | 180 | 8 | 7 | 1 | 99.4% | 11/12 | 0.958 |
| 80 | 1% | 180 | 0 | 0 | 0 | 100.0% | 12/12 | 1.000 |
| 80 | 5% | 180 | 0 | 0 | 0 | 100.0% | 12/12 | 1.000 |
| 80 | 10% | 180 | 0 | 0 | 0 | 100.0% | 12/12 | 1.000 |
| 80 | 20% | 180 | 0 | 0 | 0 | 100.0% | 12/12 | 1.000 |

### Design-seed differences

The two Morris designs are separate seeds, not nested prefixes of
one another. Their comparison therefore captures design-seed
dependence at a fixed trajectory count and must not be attributed
to increasing T.

| T | Median relative `mu*` difference | P90 difference | Leader match | Exact top-three set | Exact full ranking | Mean strict pairwise agreement | Mean Spearman |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 10 | 14.9% | 37.2% | 4/6 | 4/6 | 2/6 | 92.2% | 0.895 |
| 20 | 11.1% | 37.9% | 4/6 | 4/6 | 2/6 | 91.1% | 0.905 |
| 40 | 8.4% | 33.7% | 5/6 | 4/6 | 3/6 | 93.3% | 0.933 |
| 80 | 7.8% | 26.6% | 4/6 | 5/6 | 4/6 | 95.6% | 0.952 |

## Prior experiment summary validation

| Analysis | Checked rows | Mismatches | Result |
|---|---:|---:|---|
| Existing `convergence_against_T80_mean_kpi` | 36 | 0 | validated |
| Existing `trajectory_convergence_summary_mean_kpi` | 18 | 0 | validated |
| Existing `cross_design_ranking_by_trajectory_count_mean_kpi` | 18 | 0 | validated |
| Existing `cross_design_agreement_summary_mean_kpi` | 18 | 0 | validated |
| Corrected allocation comparisons | 90 | 0 | validated |
| Corrected range comparisons | 108 | 0 | validated |
| Corrected replication comparisons | 18 | 0 | validated |
| Corrected case-count group indices | 1440 | 0 | validated |
| Corrected case-count rankings | 240 | 0 | validated |

The case-count validation uses the later `exp1_current_3000_verification`
consolidated output, which points to the new current-implementation
3,000-case baseline. The first-stage case-count files and historical
3,000-case baseline are not substituted for this corrected summary.

## Discrepancy assessment and limitations

The demonstrated root cause is an artifact-level inconsistency:
corrected rank-comparison fields in the packaged combined table do
not follow from its saved corrected `mean_kpi` Morris indices. The
exact table-producing code was not found in the repository or
preserved provenance, and no separate T10 statistics file was
available. Alternative mean-of-replication-statistics comparisons
also fail to reproduce the packaged fields. Therefore a specific
join, stale-input, or coding error cannot be proven from available
evidence; those remain possible mechanisms, not findings.

The original package table is preserved unchanged. Use
`morris_kpi_robustness_comparisons_reconciled.csv` for corrected
trajectory fields. The historical comparison fields remain as
originally reported. This audit covers the saved corrected traces,
designs, and summaries for ACR and BPIC 2017 only; it does not
establish convergence beyond T80 or generalize to other datasets.

## Reproducibility

`manifest.json` records SHA-256 hashes for source inputs and all
generated outputs. Run `rebuild_reconciliation.py` from this
directory with Python, NumPy, SciPy, and SALib installed. No
simulation or Configuration G runner is called.
