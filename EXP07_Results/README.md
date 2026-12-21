# Experiment 7 results (ACR, BPIC_2017)

The results are stored externally because of their size:

**Results folder:** https://drive.google.com/drive/folders/1CFavqK2ifPxdg9mz6k43sK2W1GQCY-sY?usp=sharing

| Stage | Runs per dataset | Status | Archive in the folder |
|---|---|---|---|
| Technical pilot (2026-12-18) | 32 | completed, 32/32 records validated | `EXP07_technical_pilot_v2_20261218.tar.gz` |
| Primary (2026-12-19/20) | 160 (128 new + 32 reused from the pilot) | completed, all runs passed validation | `EXP07_primary_oat_20261221.tar.gz` |
| Directional OAT (2026-12-20/21) | 80 (50 new + 30 reused) | completed, all runs passed validation | `EXP07_primary_oat_20261221.tar.gz` |

In total, the K10 design ran 210 runs per dataset (420 for both datasets).

## Setup

- Package: `EXP07_Linux_Execution_Corrected.zip` (SHA-256 `ef8b6eef7f8c0b1584f54c499863e52ec34e5ec3ddee9cc3aea7c7bf76c00a89`)
- Cluster: COMA, single SLURM node, Python 3.11.18, Prosimos 2.0.6
- Seeds 71004–71013, 3,000 cases per run, start `2023-01-01T00:00:00+02:00`, `freeze_not_set`, `comprehensive`

## Notes

- The first OAT attempt (`oat-20261220`) stopped before running any simulation because of a bug in the wrapper's own check. It is included for completeness.
- The pilot and validation archives contain the validation logs from the COMA re-validation.
