# Sepsis stability results

Role: selected dataset.

Experiment settings: [`experiment_settings.json`](experiment_settings.json).
Allocation-aware T20/K3 indices: [`allocation_aware_indices.csv`](allocation_aware_indices.csv).
Consolidated table: [`five_dataset_indices.csv`](../five_dataset_indices.csv).
Machine-readable artifact hashes and source namespace: [`analysis_provenance.json`](analysis_provenance.json).

## Included analysis outputs

- `analysis/T20_K3/allocation_aware_indices.csv`
- `analysis/T20_K3/morris_statistics.csv`
- `analysis/T20_K3/provenance.csv`
- `analysis/T20_K3/ranking_comparisons.csv`
- `analysis/T20_K3/resource_realizations.csv`
- `analysis/T20_K3/summary.json`
- `analysis/T20_K3_K5/Cg_indices.csv`
- `analysis/T20_K3_K5/morris_statistics.csv`
- `analysis/T20_K3_K5/precision_screen.csv`
- `analysis/T20_K3_K5/ranking_comparisons.csv`
- `analysis/T20_K3_K5/simulation_se.csv`
- `analysis/T20_K3_K5/simulation_se_summary.csv`
- `analysis/T20_K3_K5/stability_summary.csv`
- `analysis/T20_K3_K5/summary.json`

The 20-minute calendar resolution is a model-specific implementation correction. Stage 0 raw/configuration/KPI artifacts are not included; Stage 1 raw/cache artifacts remain external.

Raw generated configurations, simulation traces, and pair caches are not bundled. See the [technical report](../../Configuration_G_technical_report.md) and [`../archive_manifest.json`](../../archive_manifest.json) for experiment context and external archive requirements.
