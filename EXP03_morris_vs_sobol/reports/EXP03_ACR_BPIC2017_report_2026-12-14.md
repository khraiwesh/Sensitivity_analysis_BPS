# EXP03 Sobol — ACR (N16–N128) and BPIC 2017 (N16–N512), seed 100 (batch 5, 2026-12-13/14, audited)

Source: batch-5 results tarball (`~/batch5_results.tar.gz`, 7,004,283 B). Export `exports/exp03_sobol_export_acr_bpic2017_20261213T223411Z.json` (SHA-256 8e02fcba…05ef; 20 jobs, 0 errors). Code 9ec6516, WORKERS=2, 3,000 cases, seeds 100/7, Configuration G. Criteria: `protocol/EXP03_Sobol_convergence_protocol.md` (C1a/C1b over two doublings, C2 max |ΔST| ≤ 0.05 over two doublings, C3 top-3 full CI width ≤ 0.10). Evaluation: `scripts/evaluate_convergence.py` (same as BPIC 2012). Independent audit 2026-12-14 (own re-implementation of the criteria from the export): all rows verified; corrections applied.

## Runs
- Batch 5 Part B started 14:47:18 UTC; ACR ladder N32→N64→N128 (planned maximum, see memory), then BPIC 2017 N32→…→N512; BPIC 2017 N1024 **not started**: memory guard (predicted 22,285 MB = 2.5 × 8,914 > 17,994 − 1,500 MB; the plain ×2 projection, 17,828 MB, also exceeds the 16,494 MB budget). Export 22:47:35 UTC; console END line 22:47:40 UTC.
- All jobs: 0 failed, 0 invalidated; every extension reused exactly the previous stage's records (all 16 extension jobs).
- New simulations: ACR 1,680 (with 896, without 784); BPIC 2017 7,440 (with 3,968, without 3,472); total 9,120.

| Stage | Job | New sims | Wall (s) | Execution wall (s) | Peak system memory (MB) | Stage size |
|---|---|---:|---:|---:|---:|---:|
| ACR N32 | with / without | 128 / 112 | 394 / 350 | 330 / 289 | 2,291 / 3,068 | 1.8 GB |
| ACR N64 | with / without | 256 / 224 | 752 / 664 | 635 / 552 | 5,327 / 5,688 | 3.6 GB |
| ACR N128 | with / without | 512 / 448 | 1,485 / 1,321 | 1,259 / 1,099 | 10,961 / 9,885 | 7.2 GB |
| BPIC 2017 N32 | with / without | 128 / 112 | 347 / 298 | 326 / 278 | 1,011 / 995 | 0.36 GB |
| BPIC 2017 N64 | with / without | 256 / 224 | 655 / 584 | 621 / 552 | 1,076 / 1,255 | 0.73 GB |
| BPIC 2017 N128 | with / without | 512 / 448 | 1,319 / 1,159 | 1,262 / 1,106 | 2,213 / 1,550 | 1.5 GB |
| BPIC 2017 N256 | with / without | 1,024 / 896 | 2,647 / 2,273 | 2,520 / 2,166 | 4,395 / 4,331 | 2.9 GB |
| BPIC 2017 N512 | with / without | 2,048 / 1,792 | 5,095 / 4,694 | 4,881 / 4,482 | 8,782 / 8,914 | 5.7 GB |

- Rates (wall per new simulation, 2 workers): ACR N128 2.90 / 2.95 s (execution only 2.46 / 2.45 s; the difference is EXP03's job start, which loads all configurations); BPIC 2017 N512 2.49 / 2.62 s (execution 2.38 / 2.50 s).
- Disk after batch 5: 60 GB used, 134 GB free (194 GB filesystem).

## Memory limit
- EXP03 loads all configurations of a job into RAM; peak system memory roughly doubles per doubling of N (BPIC 2017: N256→N512 ×2.00 / ×2.06; ACR N64→N128 ×2.06 / ×1.74).
- Projected peaks (×2 per doubling): BPIC 2017 N1024 ≈ 17.6–17.8 GB vs 17,994 MB total RAM → not feasible on the LRZ VM. ACR N256 ≈ 20–22 GB, N512 ≈ 40–44 GB, N1024 ≈ 80–88 GB.
- Hence on the current VM and code: maximum ACR N128, BPIC 2017 N512 (BPIC 2012 reached N1024: peak 7.4 GB).
- Time if memory were available: BPIC 2017 N512→N1024 7,680 new sims ≈ 5.4 h; ACR N128→N1024 13,440 new sims ≈ 10.9 h (≈ 9.2 h execution only).

## Convergence results (seed 100)

| Dataset | Variant | KPI | Top-3 at N_max | C1a / C1b stable from | C2 stable from | max ΔST (N/2 vs N/4, N vs N/2) | Top-3 max CI width at N_max | N for C3 ≤ 0.10 (1/√N projection) |
|---|---|---|---|---|---|---|---:|---:|
| ACR | with | ACT | RC > AC > GW | 64 / 64 | 128 | 0.044, 0.047 | 0.281 | ≈ 1,000 |
| ACR | with | APT | TRD > GW > RN (TRD~GW overlap) | 64 / – | – | 0.066, 0.025 | 0.258 | ≈ 850 |
| ACR | with | AWT | RC > AC > GW | 128 / 128 | 128 | 0.043, 0.048 | 0.289 | ≈ 1,070 |
| ACR | without | ACT | RC > AC > AD | 128 / 128 | – | 0.149, 0.072 | 0.345 | ≈ 1,530 |
| ACR | without | APT | TRD > RN > AD (RN~AD) | – / – | – | 0.071, 0.031 | 0.364 | ≈ 1,700 |
| ACR | without | AWT | RC > AC > AD | 128 / 128 | – | 0.145, 0.069 | 0.346 | ≈ 1,540 |
| BPIC 2017 | with | ACT | RC > AC > AD (RC~AC) | 64 / 64 | – | 0.094, 0.044 | 0.201 | ≈ 2,070 |
| BPIC 2017 | with | APT | TRD > GW > RN | 128 / 128 | 512 | 0.022, 0.034 | 0.170 | ≈ 1,480 |
| BPIC 2017 | with | AWT | RC > AC > AD (RC~AC) | 64 / 64 | – | 0.106, 0.044 | 0.210 | ≈ 2,270 |
| BPIC 2017 | without | ACT | RC > AC > AD (RC~AC) | 64 / 64 | – | 0.116, 0.041 | 0.205 | ≈ 2,160 |
| BPIC 2017 | without | APT | TRD > RN > AC | 128 / 128 | 256 | 0.026, 0.035 | 0.168 | ≈ 1,440 |
| BPIC 2017 | without | AWT | RC > AC > AD (RC~AC) | 64 / 64 | – | 0.118, 0.043 | 0.207 | ≈ 2,200 |

- N* (all criteria) is not reached for any ACR or BPIC 2017 case. C3 (≤ 0.10) fails at every N in all 12 cases.
- Rankings (C1) stabilise early: BPIC 2017 from N64 (ACT/AWT) and N128 (APT); ACR from N64–N128 except APT (with: order TRD/GW not stable; without: third rank changes RC→AD at N128).
- Caveat (rank 3 vs rank 4): in 7 of 12 cases the third group's CI overlaps the fourth's (ACR with ACT/AWT GW~AD; ACR with APT RN~RC; ACR without ACT/AWT AD~RN; ACR without APT AD~AC; BPIC 2017 without APT AC 0.1752 vs AD 0.1736 — effectively a tie, so C1a there rests on a 0.0016 ST margin). Top-3 membership is therefore robust for ranks 1–2, less so for rank 3.
- C2: holds for ACR with gateways ACT/AWT (N128) and BPIC 2017 APT (N512 with, N256 without). For BPIC 2017 ACT/AWT the last change is 0.041–0.044 but the previous one 0.094–0.118, so C2 would need one more doubling (N1024).
- The C3 projection assumes CI width ∝ 1/√N (observed BPIC 2017 ACT with: N256→N512 ratio 0.76 vs 0.71 expected) — an extrapolation, not a measurement.

## Synthesis with BPIC 2012 (N16–N1024)
- BPIC 2012: N* only for APT with gateways at N1024; ACT/AWT C3 widths 0.156–0.165 at N1024 (≈ 2,500–2,800 needed).
- Across the three datasets: top-3 rankings stabilise at N64–N128; ST point estimates stabilise (C2) at N128–N1024 depending on dataset/KPI; the CI-width criterion would require roughly N ≈ 850–1,700 (ACR), 1,450–2,300 (BPIC 2017), 2,500–2,800 (BPIC 2012) — beyond the feasible budgets on the VM.

## Open decisions (asked 2026-12-14)
1. Accept the per-dataset maxima on LRZ (ACR N128, BPIC 2017 N512, BPIC 2012 N1024) and report non-convergence of C3 as a finding, or extend (code change so EXP03 does not hold all configurations in memory, with a regression check, or a larger machine).
2. Sample sizes for seeds 200/300 (at the current maxima ≈ 17.6 h per seed: BPIC 2012 N1024 10.6 h, BPIC 2017 N512 5.4 h, ACR N128 1.6 h).
