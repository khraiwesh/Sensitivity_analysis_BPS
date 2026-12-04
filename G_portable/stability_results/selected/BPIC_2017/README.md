# BPIC_2017 stability results

Role: selected dataset.

Experiment settings: [`experiment_settings.json`](experiment_settings.json).
Allocation-aware T20/K3 indices: [`allocation_aware_indices.csv`](allocation_aware_indices.csv).
Consolidated table: [`five_dataset_indices.csv`](../five_dataset_indices.csv).
Machine-readable artifact hashes and source namespace: [`analysis_provenance.json`](analysis_provenance.json).

## Included analysis outputs

- `analysis/allocation_replication_t20/allocation_realization.csv`
- `analysis/allocation_replication_t20/mean_kpi_vs_mean_replication.csv`
- `analysis/allocation_replication_t20/morris_statistics.csv`
- `analysis/allocation_replication_t20/mu_star_comparisons.csv`
- `analysis/allocation_replication_t20/provenance.csv`
- `analysis/allocation_replication_t20/ranking_comparisons.csv`
- `analysis/allocation_replication_t20/replication_stability.csv`
- `analysis/allocation_replication_t20/summary.json`
- `analysis/morris_seed_trajectory/calendar_feasibility_by_design.csv`
- `analysis/morris_seed_trajectory/convergence_against_T80.csv`
- `analysis/morris_seed_trajectory/cross_design_agreement_summary.csv`
- `analysis/morris_seed_trajectory/cross_design_ranking_by_trajectory_count.csv`
- `analysis/morris_seed_trajectory/morris_kpi_robustness_comparisons.csv`
- `analysis/morris_seed_trajectory/perturbation_comparability_diagnostics.csv`
- `analysis/morris_seed_trajectory/trajectory_convergence_summary.csv`
- `analysis/morris_seed_trajectory/trajectory_morris_statistics.csv`
- `analysis/perturbation_range_t20/morris_statistics.csv`
- `analysis/perturbation_range_t20/mu_star_comparisons.csv`
- `analysis/perturbation_range_t20/provenance.csv`
- `analysis/perturbation_range_t20/ranking_comparisons.csv`
- `analysis/perturbation_range_t20/realized_perturbations.csv`
- `analysis/perturbation_range_t20/replication_stability.csv`
- `analysis/perturbation_range_t20/stability_by_changed_group.csv`
- `analysis/perturbation_range_t20/summary.json`

The Morris-seed and trajectory-count comparisons are included under `analysis/morris_seed_trajectory/`. K5/K8 comparisons are allocation-seed-13 extensions; they are not six-allocation K5/K8 studies.

Raw generated configurations, simulation traces, and pair caches are not bundled. See the [technical report](../../Configuration_G_technical_report.md) and [`../archive_manifest.json`](../../archive_manifest.json) for experiment context and external archive requirements.
