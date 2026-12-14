# EXP03 — Morris vs Sobol (Sobol side)

Agreed criteria: `protocol/EXP03_Sobol_convergence_protocol.md`. Latest results and numbers:
the newest file in `reports/`. Convergence tables: `<DATASET>/convergence/`.

## Stages (seed 100, 3,000 cases, both gateway variants, code 9ec6516 unless noted)

| Stage | Dataset | N | Configurations (with / without gateways) | Notes |
|---|---|---|---|---|
| stage1_bpic2012_n4 | BPIC 2012 | 4 | 32 / 28 | server validation, 100 cases |
| stage2_bpic2012_n16 | BPIC 2012 | 16 | 128 / 112 | |
| stage3_pilots_acr_bpic2017_n16 | ACR, BPIC 2017 | 16 | 128 / 112 each | cost pilots |
| stage4_bpic2012_n32, n64, n128 | BPIC 2012 | 32, 64, 128 | 256/224, 512/448, 1,024/896 | nested extensions of the previous stage |
| stage5_bpic2012_n256, n512, n1024 | BPIC 2012 | 256, 512, 1,024 | 2,048/1,792, 4,096/3,584, 8,192/7,168 | batch 4, nested extensions |
| fixes_regression_bpic2012_n16 | BPIC 2012 | 16 | 128 / 112 | fixes branch; identical to stage2 (all 240 samples) |
| fixes_sepsis_n16 | Sepsis | 16 | 128 / 112 | fixes branch; INVALID (0.2% of cases reach the end); Sepsis excluded, see Sepsis/README.md |
| stage6_acr_n32, n64, n128 | ACR | 32, 64, 128 | 256/224, 512/448, 1,024/896 | batch 5, nested extensions of stage3; N128 = memory limit of the VM |
| stage7_bpic2017_n32 … n512 | BPIC 2017 | 32, 64, 128, 256, 512 | 256/224 … 4,096/3,584 | batch 5, nested extensions of stage3; N1024 not run (memory limit) |

Each stage folder under `<DATASET>/runs/` has, where available: `logs/`, `jobs/` (job definitions and
manifest) and `outputs/<job>/` (execution summary, preflight summary, design and simulation settings).
Batch-level logs are in `campaign_logs/`.
