# EXP04 full run: disk, memory and runtime estimate (2026-12-14, audited)

Answer to Samira's questions of 2026-12-14: (1) fix the path issue so the standalone package works independently of the repository; (2) estimate total disk incl. intermediate files and peak memory before deciding LRZ vs COMA; (3) does the 63 h estimate account for the Sepsis exclusion?

Scope: T16, K1, three Morris sampling seeds (100/200/300), one RN seed, 3,000 cases, ACR + BPIC 2012 + BPIC 2017 (Sepsis excluded), 2 workers, commit 7305bb7 + test fix.

## 1. Test path fix
- Branch `exp04-standalone-test-fix`, commit 66bb2a6 (parent 7305bb7).
- The lock-policy test read `<package parent>/backend/requirements-lock.txt`. It now copies a bundled byte copy of the published EXP03 lock (`backend/tests/fixtures/exp03_requirements-lock_9ec6516.txt`, SHA-256 0bb770e5…044e) into the test's temporary output and calls the unchanged `verify_dependency_locks`, which still checks that hash and the four known lock differences. No change to simulation, analysis, reporting or `exp04_paired_validation.py`. `package_sha256.json` updated (81 files).
- Checks (pinned environment, guarded; repeated by the auditor from a clean `git archive`): standalone copy with no repository parent: 45 EXP04 tests OK, paired module 6 OK, no simulation; verify_package 81 files, all pins match. An altered fixture makes the tests fail.
- Caveat: the paired-test setUp writes scratch output to the package's parent directory (removed afterwards), so that parent must be writable.

## 2. Workload and runtime
Per-dataset counts from the server generation preflight (2026-12-13); T16 × 3 seeds:

| Dataset | Morris dims | Morris assignments | RN | Total (upper bound) | Rate (s/sim, 2 workers, EXP03) | Hours |
|---|---:|---:|---:|---:|---:|---:|
| ACR | 1,029 | 49,632 | 562 | 50,194 | 2.36 | 32.9 |
| BPIC 2012 | 251 | 12,288 | 48 | 12,336 | 2.53 | 8.7 |
| BPIC 2017 | 551 | 26,688 | 106 | 26,794 | 2.40 | 17.9 |
| Sepsis (excluded) | 106 | 5,328 | 26 | 5,354 | 2.53 (assumed) / 4.26 (measured) | 3.8 / 6.3 |
| **Without Sepsis** | 1,831 | 88,608 | 716 | **89,324** | | **≈ 59.4** |

- The earlier 63.2 h estimate included Sepsis (priced at the BPIC 2012 rate; 65.8 h at Sepsis's measured rate). Without Sepsis ≈ 59 h; with the execution rates measured at larger N in batch 5 (ACR 2.46, BPIC 2017 2.44 s/sim) ≈ 61 h. Upper bound: identical configurations are simulated once.
- Assumption (from the pilot): EXP04 per-simulation cost equals EXP03's for the same dataset and case count.

## 3. Disk — measured locally at 3,000 cases (same commit, Python and pins; T1 AD/AC/GW for the three datasets, 56 simulations)
- EXP04 does not store configurations or event logs (only the design .npz and identity hashes). Configurations are generated lazily in batches ≤ 2 × workers; each simulation writes one temporary JSON configuration that is deleted afterwards. Peak temporary space for both workers together: 0.21 MB BPIC 2012, 0.45 MB BPIC 2017, 1.23 MB ACR.
- Recovery record per simulation: mean 9.36 KB (7.5–11.4 KB) at 3,000 cases vs 8.8 KB at 100 cases → essentially independent of case count; ≈ 11.8 KB allocated. Event file per simulation per run attempt 0.37 KB (4 KB allocated).
- Full run (89,324 simulations): records + events ≈ 1.42 GB; each additional run attempt ≈ 0.37 GB.
- Analysis report: guide projection 834.9 MB; local check (BPIC 2012 T16 GW/RC views): measured report growth ≈ 10% above the formula → ≈ 0.92 GB per analysis.
- Total ≈ 2.5 GB for one complete run plus one analysis; ≤ 6 GB with generous headroom.

## 4. Peak memory
- Simulation phase (measured, 3,000 cases, 2 workers): largest single process 325–341 MB; total of all EXP04 processes 892–975 MB (975 MB a start-up spike; steady ≈ 908–917 MB). Memory does not grow with T or the number of simulations. With 4 workers ≈ 1.6–1.7 GB (estimate).
- Analysis phase (all views in one process): measured 187 MB (report 6.8 MB) and 235 MB (report 16.4 MB) → ≈ 5 MB per MB of report; linear extrapolation 4.3–4.7 GB → working figure ≈ 4–5 GB, not measured (two points from one dataset, extended ~55-fold). To be measured on the first completed dataset.

## 5. Implication
- Disk and memory allow running on LRZ. The constraint is time: ≈ 60 h of exclusive use of the VM with 2 workers, during which EXP03 cannot run. EXP04 is resume-safe and can be split into blocks (e.g. per dataset).

Measurement scripts and raw outputs: `measurements/` (local cloud workspace runs, engineering only).
