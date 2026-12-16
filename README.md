# EXP03 / EXP04 / EXP05 results — LRZ runs

Results branch for the journal paper on sensitivity analysis for data-driven business process
simulation (lead author: Samira Khraiwesh, TUM). Runs by Loran Pllana on the LRZ VM.
Morris runs of EXP03 (Doğukan) are not part of this branch.

This branch holds results only (no code changes). It is updated after every run batch;
`git log` of this branch is the update history.

## Status

Last update 2026-12-16. EXP03, sampling seed 100: BPIC 2012 N4–N1024, ACR N16–N128 and BPIC 2017 N16–N512 (ACR and BPIC 2017 stopped at the memory limit of the VM; see EXP03_morris_vs_sobol/reports/EXP03_ACR_BPIC2017_report_2026-12-14.md), regression check of the fixes branch (identical), storage test, and an investigation of processing the configurations incrementally (EXP03_morris_vs_sobol/reports/EXP03_incremental_configurations_investigation_2026-12-14.md). EXP03, sampling seeds 200 and 300: ACR, BPIC 2012 and BPIC 2017 N16–N128 (batch 6), compared with seed 100 incl. the cases with very close sensitivity values (EXP03_morris_vs_sobol/reports/EXP03_seeds200_300_report_2026-12-15.md). EXP04: server pilot, server validation of the corrected revision 7305bb7 (all checks passed) and full-run resource estimate (EXP04_hierarchical_sa/reports/; its runtime part is superseded: the full run is slower than estimated, and the measured timings will be added with the run's logs); the full EXP04 run is in progress on the LRZ VM and will be added when complete. EXP05: offline Linux validation of the validation package, no simulation (EXP05_coupled_uncoupled/). Sepsis is excluded from all experiments (invalid simulation model; decision 2026-12-13).

## Layout

```
EXP03_morris_vs_sobol/
  README.md                  stage overview and where to find what
  protocol/                  agreed convergence protocol (C1a, C1b, C2, C3; Nmax 1024)
  reports/                   status reports sent to Samira
  issues/                    issue log (ISSUE-1..6) and the fix patch
  scripts/                   every script used on the server and for the evaluation
  seed_comparison/           seeds 100/200/300: ranking agreement, rank gaps and CI overlaps
  exports/                   original export files (all datasets in one file)
  campaign_logs/             logs that cover several datasets (batch consoles, memory, wall time, disk)
  <DATASET>/                 ACR, BPIC_2012, BPIC_2017, Sepsis
    exports/                 per-dataset view of the export (indices, CIs, per-sample KPI means)
    convergence/             convergence tables, sampling seed 100 (per N, summary)
    convergence_seeds200_300/  convergence tables, sampling seeds 200 and 300 (N16-N128)
    runs/<stage>/            logs, job files and small job outputs of each stage
EXP04_hierarchical_sa/
  README.md                            what is where
  reports/                             validation report, full-run resource estimate
  BPIC_2012/server_pilot_2026-12-12/   execution validation pilot, code c936d30 (not for interpretation)
  validation_v2_2026-12-13/            server validation of the corrected revision 7305bb7
  measurements/                        local disk/memory measurements for the full-run estimate
EXP05_coupled_uncoupled/
  README.md                            what is where
  validation_2026-12-15/               offline Linux validation of the EXP05 package (no simulation)
SHA256SUMS                   checksum of every file in this branch
```

## Code versions

- EXP03 runs: branch `configuration-g-standalone-v1.1`, commit `9ec6516` (package manifest SHA-256
  `4561feca19505f443135ef32045674e54bc4821c996d782515d4b3c89a8609d1`). The BPIC 2012 sample-size ladder
  stays on this commit, because nested extensions require identical code provenance.
- Sepsis and the regression check: branch `configuration-g-standalone-v1.1-fixes` (commit `a0d0259`,
  manifest `ebdb75b976f692888575e17311cabf4eb9b8564dfc4b30a9e495103203ea1e05`) = 9ec6516 plus the fixes for
  ISSUE-1..3. Stages run with it are named `fixes_*`.
- EXP04 pilot: branch `configuration-g-exp04-standalone`, commit `c936d30`; corrected revision (Morris
  normalization, Linux importer, paired validation) commit `7305bb7`; standalone test fix: branch
  `exp04-standalone-test-fix`, commit `66bb2a6` (test and test fixture only).
- Fixed settings (EXP03): Prosimos, Configuration G, 3,000 cases, sampling seed 100 (batch 6: sampling seeds 200 and 300), calendar seed 100,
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
Files are otherwise as produced on the server or in the evaluation workspace; per-dataset export files are filtered views of the
original export and record its SHA-256 (`filtered_from_sha256`).
