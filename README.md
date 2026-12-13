# EXP03 / EXP04 results — Sobol side, LRZ runs

Results branch for the journal paper on sensitivity analysis for data-driven business process
simulation (lead author: Samira Khraiwesh, TUM). Runs by Loran Pllana on the LRZ VM.
Morris runs of EXP03 (Doğukan) are not part of this branch.

This branch holds results only (no code changes). It is updated after every run batch;
`git log` of this branch is the update history.

## Status

Last update 2026-12-13. Completed: BPIC 2012 N4–N1024 (seed 100), ACR and BPIC 2017 N16, regression check of the fixes branch (identical), storage test, EXP04 pilot. Sepsis: results invalid, experiments suspended; investigation recommends exclusion (see EXP03_morris_vs_sobol/reports/Sepsis_investigation_2026-12-13.md).

## Layout

```
EXP03_morris_vs_sobol/
  README.md                  stage overview and where to find what
  protocol/                  agreed convergence protocol (C1a, C1b, C2, C3; Nmax 1024)
  reports/                   status reports sent to Samira
  issues/                    issue log (ISSUE-1..4) and the fix patch
  scripts/                   every script used on the server and for the evaluation
  exports/                   original export files (all datasets in one file)
  campaign_logs/             logs that cover several datasets (batch consoles, memory, wall time, disk)
  <DATASET>/                 ACR, BPIC_2012, BPIC_2017, Sepsis
    exports/                 per-dataset view of the export (indices, CIs, per-sample KPI means)
    convergence/             convergence tables (per N, summary)
    runs/<stage>/            logs, job files and small job outputs of each stage
EXP04_hierarchical_sa/
  BPIC_2012/server_pilot_2026-12-12/   execution validation pilot (not for interpretation)
SHA256SUMS                   checksum of every file in this branch
```

## Code versions

- EXP03 runs: branch `configuration-g-standalone-v1.1`, commit `9ec6516` (package manifest SHA-256
  `4561feca19505f443135ef32045674e54bc4821c996d782515d4b3c89a8609d1`). The BPIC 2012 sample-size ladder
  stays on this commit, because nested extensions require identical code provenance.
- Sepsis and the regression check: branch `configuration-g-standalone-v1.1-fixes` (commit `a0d0259`,
  manifest `ebdb75b976f692888575e17311cabf4eb9b8564dfc4b30a9e495103203ea1e05`) = 9ec6516 plus the fixes for
  ISSUE-1..3. Stages run with it are named `fixes_*`.
- EXP04 pilot: branch `configuration-g-exp04-standalone`, commit `c936d30`.
- Fixed settings (EXP03): Prosimos, Configuration G, 3,000 cases, sampling seed 100, calendar seed 100,
  resource-allocation seed 7, simulation seed 100, K1, KPIs cycle time (ACT), processing time (APT),
  waiting time (AWT), with- and without-gateway variants, 2 workers.

## What is not in this branch (kept on the server)

- Generated simulation configurations (`preflight/`, `recovery_attempts/` of every job): 96–99% of the
  disk use, hundreds of MB per job. They can be regenerated from the job files and the code version.
- Per-simulation result records (`recovery_records/`, 15–24 KB per simulation).
  The exports contain, for every job, all Sobol indices with confidence intervals, the run diagnostics
  and the mean KPI value of every sample, which is enough to recompute the indices.

## Sanitization

Server details were removed from all text files: the server address and host name, the SSH host key,
the user name and the home directory (`/home/<user>` is written as `~`). Nothing else was changed.
Files are otherwise as produced on the server; per-dataset export files are filtered views of the
original export and record its SHA-256 (`filtered_from_sha256`).
