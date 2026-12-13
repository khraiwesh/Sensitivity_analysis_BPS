"""Write sources.json for build_results_tree.py (results branch exp03-exp04-results).

Usage: python results_sources.py --day2 DIR --s12 DIR --docs DIR --scripts DIR [--batch4 DIR] --out sources.json
Every source directory is an unpacked results tarball from the server (paths below as in the tarballs).
"""

import argparse
import json
from pathlib import Path

E3 = "EXP03_morris_vs_sobol"
E4 = "EXP04_hierarchical_sa"

TOP_README = """# EXP03 / EXP04 results — Sobol side, LRZ runs

Results branch for the journal paper on sensitivity analysis for data-driven business process
simulation (lead author: Samira Khraiwesh, TUM). Runs by Loran Pllana on the LRZ VM.
Morris runs of EXP03 (Doğukan) are not part of this branch.

This branch holds results only (no code changes). It is updated after every run batch;
`git log` of this branch is the update history.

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
"""

E3_README = """# EXP03 — Morris vs Sobol (Sobol side)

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
| fixes_sepsis_n16 | Sepsis | 16 | 128 / 112 | fixes branch; INVALID (0.2% of cases reach the end, see Sepsis/README.md) |

Each stage folder under `<DATASET>/runs/` has, where available: `logs/`, `jobs/` (job definitions and
manifest) and `outputs/<job>/` (execution summary, preflight summary, design and simulation settings).
Batch-level logs are in `campaign_logs/`.
"""

EXP04_README = """# EXP04 — individual-parameter (hierarchical) SA: BPIC 2012 server pilot, 2026-12-12

Execution validation only: T1, 100 cases, seeds 100, 2 workers, code `c936d30`.
The Morris normalization of EXP04 is being revised, so these index values are not for interpretation.

Files in `BPIC_2012/server_pilot_2026-12-12/`:

- `logs/`: per-group run logs and `/usr/bin/time` measurements of the first run.
- `reports/`: analysis reports of the first run (CSV; the JSON versions hold the same content).
  The recovery rerun produced identical reports except for the output path in `analysis_summary`.
- `recovery_rerun_logs/`: logs of the exact rerun (0 new simulations, all records reused).
- `setup/`: environment, test and generation-preflight logs.
- The record store (302 simulation records, 2.67 MB) stays on the server.
"""

PENDING = {
    "Sepsis": "# Sepsis\n\nRuns with the fixes branch (`fixes_sepsis_n16`) after the regression check in batch 4.\n",
}
SEPSIS_INVALID = """# Sepsis — results NOT valid (experiments suspended)

`runs/fixes_sepsis_n16` (fixes branch a0d0259, N16, both variants) ran without errors, but only 761 of 384,000
(with gateways) and 687 of 336,000 (without) simulated cases reach the process end event (0.2%). The unchanged
Sepsis model shows the same (about 1 of 500 cases), while ACR, BPIC 2012 and BPIC 2017 complete every case.
Cause: the Sepsis model contains inclusive (OR) joins inside cycles, and Prosimos fires an OR-join only when no
token remains anywhere structurally upstream of it, so cases deadlock; the activities "ER Triage" and "IV Liquid"
never occur. The indices in `exports/` therefore describe a simulation artefact and must not be interpreted.
All Sepsis experiments are suspended while the model is investigated
(evidence: `../reports/EXP03_batch4_part1_results_2026-12-12.md`; investigation and recommendation: `../reports/Sepsis_investigation_2026-12-13.md`). The fixes themselves do not change simulation results
(`../BPIC_2012/runs/fixes_regression_bpic2012_n16`: identical to stage2).
"""


def main():
    p = argparse.ArgumentParser()
    for a in ("--day2", "--s12", "--docs", "--scripts", "--out"):
        p.add_argument(a, required=True)
    p.add_argument("--batch4")
    p.add_argument("--status-reports", nargs="*", default=[])
    p.add_argument("--status", default="")
    a = p.parse_args()
    d2, s12, docs, sc = Path(a.day2), Path(a.s12), Path(a.docs), Path(a.scripts)
    b3 = d2 / "exp03-runs/batch3/logs"
    copies = [
        [str(docs / "EXP03_Sobol_convergence_protocol.md"), f"{E3}/protocol"],
        [str(docs / "EXP03_issue_log.md"), f"{E3}/issues"],
        [str(docs / "EXP03_suggested_fixes.patch"), f"{E3}/issues"],
        [str(docs / "EXP03_EXP04_status_2026-12-12.md"), f"{E3}/reports"],
        [str(d2 / "exp03-runs/exports/exp03_sobol_export_20261212T125041Z.json"), f"{E3}/exports"],
        [str(s12 / "run_n16.sh"), f"{E3}/scripts"],
        [str(s12 / "lrz_job_exp03_lf.sh"), f"{E3}/scripts"],
        [str(b3 / "console.txt"), f"{E3}/campaign_logs/batch3/console.txt="],
        [str(b3 / "memory_samples.csv"), f"{E3}/campaign_logs/batch3"],
        [str(b3 / "walltime.csv"), f"{E3}/campaign_logs/batch3"],
        [str(b3 / "disk.txt"), f"{E3}/campaign_logs/batch3"],
        [str(b3 / "prepare_stage3_pilots_acr_bpic2017_n16.txt"), f"{E3}/campaign_logs/batch3"],
        [str(d2 / "exp03-runs/day2/console.txt"), f"{E3}/campaign_logs/day2/console.txt="],
        [str(d2 / "exp03-runs/day2/exp03_export.log"), f"{E3}/campaign_logs/day2"],
        [str(b3 / "*n16_ACR*"), f"{E3}/ACR/runs/stage3_pilots_acr_bpic2017_n16/logs"],
        [str(b3 / "*n16_BPIC_2017*"), f"{E3}/BPIC_2017/runs/stage3_pilots_acr_bpic2017_n16/logs"],
        [str(s12 / "stage1_bpic2012_n4"), f"{E3}/BPIC_2012/runs"],
        [str(s12 / "stage2_bpic2012_n16"), f"{E3}/BPIC_2012/runs"],
    ]
    for n in (32, 64, 128):
        copies.append([str(b3 / f"*stage4_bpic2012_n{n}_*"), f"{E3}/BPIC_2012/runs/stage4_bpic2012_n{n}/logs"])
        copies.append([str(b3 / f"*stage4_bpic2012_n{n}.txt"), f"{E3}/BPIC_2012/runs/stage4_bpic2012_n{n}/logs"])
    for name in ("run_batch3.sh", "run_day2.sh", "export_indices.py", "evaluate_convergence.py",
                 "compare_regression.py", "storage_test.sh", "run_batch4.sh", "build_results_tree.py",
                 "results_sources.py"):
        copies.append([str(sc / name), f"{E3}/scripts"])
    pilot = d2 / "exp04-results/bpic2012-server-pilot/logs"
    e4 = f"{E4}/BPIC_2012/server_pilot_2026-12-12"
    copies += [
        [str(pilot / "pilot.11WeI4YQ/*.log"), f"{e4}/logs"],
        [str(pilot / "pilot.11WeI4YQ/reports/*.csv"), f"{e4}/reports"],
        [str(pilot / "pilot.A1Sdv6C4/*.log"), f"{e4}/recovery_rerun_logs"],
        [str(d2 / "exp03-runs/day2/exp04_*"), f"{e4}/setup"],
        [str(d2 / "exp03-runs/day2/exp04-generation-preflight.*"), f"{e4}/setup"],
    ]
    for extra in a.status_reports:
        copies.append([extra, f"{E3}/reports"])
    top = TOP_README.replace("## Layout", f"## Status\n\n{a.status}\n\n## Layout") if a.status else TOP_README
    texts = {"README.md": top, f"{E3}/README.md": E3_README, f"{E4}/README.md": EXP04_README}
    split_exports = [[str(d2 / "exp03-runs/exports/exp03_sobol_export_20261212T125041Z.json"), E3]]
    split_csv = [[str(d2 / "conv/convergence_per_N.csv"), E3, "convergence"],
                 [str(d2 / "conv/convergence_summary.csv"), E3, "convergence"]]
    if a.batch4:
        b4 = Path(a.batch4)
        runs = b4 / "exp03-runs"
        copies.append([str(runs / "batch4/logs"), f"{E3}/campaign_logs/batch4/logs="])
        if (runs / "batch4/storage_test").exists():
            copies.append([str(runs / "batch4/storage_test"), f"{E3}/campaign_logs/batch4/storage_test="])
        for stage, ds in (("fixes_regression_bpic2012_n16", "BPIC_2012"), ("fixes_sepsis_n16", "Sepsis"),
                          ("stage3_pilots_acr_bpic2017_n16", None), ("stage4_bpic2012_n32", "BPIC_2012"),
                          ("stage4_bpic2012_n64", "BPIC_2012"), ("stage4_bpic2012_n128", "BPIC_2012"),
                          ("stage5_bpic2012_n256", "BPIC_2012"), ("stage5_bpic2012_n512", "BPIC_2012"),
                          ("stage5_bpic2012_n1024", "BPIC_2012")):
            if not (runs / stage).exists():
                continue
            for sub in ("jobs", "outputs"):
                for job in sorted((runs / stage / sub).glob("*")):
                    target_ds = ds or job.name.split("_sobol_")[0].replace(".json", "")
                    if ds is None and job.name == "jobs.json":
                        target_ds = "ACR"  # shared manifest of the two pilots: stored once, under ACR
                    copies.append([str(job), f"{E3}/{target_ds}/runs/{stage}/{sub}"])
        for exp in sorted((runs / "exports").glob("*.json")):
            copies.append([str(exp), f"{E3}/exports"])
            split_exports.append([str(exp), E3])
        for csv in sorted((b4 / "conv").glob("*.csv")) if (b4 / "conv").exists() else []:
            split_csv.append([str(csv), E3, "convergence"])
        texts["EXP03_morris_vs_sobol/Sepsis/README.md"] = SEPSIS_INVALID
    else:
        texts["EXP03_morris_vs_sobol/Sepsis/README.md"] = PENDING["Sepsis"]
    Path(a.out).write_text(json.dumps({"copies": copies, "split_exports": split_exports, "split_csv": split_csv,
                                       "texts": texts}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
