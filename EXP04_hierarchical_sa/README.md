# EXP04 — individual-parameter (hierarchical) SA: BPIC 2012 server pilot, 2026-12-12

Execution validation only: T1, 100 cases, seeds 100, 2 workers, code `c936d30`.
The Morris normalization of EXP04 is being revised, so these index values are not for interpretation.

Files in `BPIC_2012/server_pilot_2026-12-12/`:

- `logs/`: per-group run logs and `/usr/bin/time` measurements of the first run.
- `reports/`: analysis reports of the first run (CSV; the JSON versions hold the same content).
  The recovery rerun produced identical reports except for the output path in `analysis_summary`.
- `recovery_rerun_logs/`: logs of the exact rerun (0 new simulations, all records reused).
- `setup/`: environment, test and generation-preflight logs.
- The record store (302 simulation records, 2.67 MB) stays on the server.
