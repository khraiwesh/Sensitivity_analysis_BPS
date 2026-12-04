# Production stability results

Role: supplementary dataset.

Experiment settings: [`experiment_settings.json`](experiment_settings.json).
Allocation-aware T20/K3 indices: [`allocation_aware_indices.csv`](allocation_aware_indices.csv).
Consolidated table: [`supplementary_final_indices.csv`](../supplementary_final_indices.csv).
Machine-readable artifact hashes and source namespace: [`analysis_provenance.json`](analysis_provenance.json).

## Included analysis outputs

- `analysis/T20_K3/allocation_aware_indices.csv`
- `analysis/T20_K3/morris_statistics.csv`
- `analysis/T20_K3/provenance.csv`
- `analysis/T20_K3/ranking_comparisons.csv`
- `analysis/T20_K3/resource_realizations.csv`
- `analysis/T20_K3/source_campaign_summary.json`
- `analysis/T20_K5/k3_k5_index_comparison.csv`
- `analysis/T20_K5/k3_k5_ranking_comparisons.csv`
- `analysis/T20_K5/k5_allocation_aware_indices.csv`
- `analysis/T20_K5/k5_morris_statistics.csv`
- `analysis/T20_K5/k5_trajectory_precision.csv`
- `analysis/T20_K5/k5_trajectory_precision_summary.csv`
- `analysis/T20_K5/provenance.csv`
- `analysis/T20_K5/replication_pairwise_stability.csv`
- `analysis/T20_K5/response_mean_precision.csv`
- `analysis/T20_K5/source_campaign_summary.json`

K5 artifacts are separate from the common K3 basis and reuse the T20/K3 configurations while adding seeds 103 and 104.

The K3/K5 `source_campaign_summary.json` files describe the shared BPIC 2012,
BPIC 2013, and Production campaigns; their elapsed times must not be attributed
to Production alone.

Raw generated configurations, simulation traces, and pair caches are not bundled. See the [technical report](../../Configuration_G_technical_report.md) and [`../archive_manifest.json`](../../archive_manifest.json) for experiment context and external archive requirements.
