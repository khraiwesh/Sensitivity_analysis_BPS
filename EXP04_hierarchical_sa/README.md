# EXP04 — individual-parameter (hierarchical) SA

Reports: `reports/EXP04_validation_v2_2026-12-13.md` (server validation of the corrected revision 7305bb7:
Linux tests, recovery on a copy of the pilot store, corrected reanalysis, importer, paired validation 7/7 accepted)
and `reports/EXP04_resource_estimate_2026-12-14.md` (disk, memory and runtime of the full run).

## validation_v2_2026-12-13/
- `logs/`: A1 setup, A2 tests, A3 recovery and store hashes, A4 importer, A5 paired prepare/compare.
- `corrected_reanalysis/`: reports (reporting v2) of the pilot store copy, and the recovery-rerun logs.
- `reports_with_exp03_import_{with,without}/`: hierarchical reports with the imported EXP03 job (CSV).
- `paired/`: paired-validation manifest and results (configurations stay on the server).

## measurements/
Local engineering measurements (cloud workspace, same commit, Python and pins) behind the resource estimate:
`bench/` (3,000 cases, T1 AD/AC/GW, three datasets: record sizes, temp space, memory) and `analysis_memory/`
(analysis peak memory vs report size). Memory rows marked contaminated in the estimate are not used.

## BPIC_2012/server_pilot_2026-12-12/ (code c936d30)
Execution validation only: T1, 100 cases, seeds 100, 2 workers. These reports use the old Morris normalization
(effects 10/9 too large; rankings identical to the corrected reanalysis), so the index values are not for interpretation.

Files in `BPIC_2012/server_pilot_2026-12-12/`:

- `logs/`: per-group run logs and `/usr/bin/time` measurements of the first run.
- `reports/`: analysis reports of the first run (CSV; the JSON versions hold the same content).
  The recovery rerun produced identical reports except for the output path in `analysis_summary`.
- `recovery_rerun_logs/`: logs of the exact rerun (0 new simulations, all records reused).
- `setup/`: environment, test and generation-preflight logs.
- The record store (302 simulation records, 2.67 MB) stays on the server.
