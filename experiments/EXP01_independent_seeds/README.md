# EXP01: independent Morris and calendar seeds

This package prepares and validates grouped-Morris experiments without using
the original repository or historical caches. It does not include ACR or BPIC
2017 models. Obtain the exact models through an authorized channel; model and
source-code redistribution permissions remain unresolved. Check the package
`LICENSES.md` before sharing. Only models matching `model_fingerprints.json`
are accepted.

The previously approved Windows pilot completed four ACR runs (100 cases,
T4, one replication), totaling 112 simulations. A further small Windows
pilot exercised interruption recovery, incremental K1-to-K3 extension and
cross-job checks. Pilot results are not bundled. The two-dataset full template
contains 18 runs (3,000 cases, T40, three replications), totaling 15,120
simulations. **Do not repeat a pilot or run a full template without separate
approval.** See `protocol.md` for checks and limitations.

Two additional three-dataset planning templates are available:
`configs/full_three_datasets_k1.template.json` (7,560 simulations) and
`configs/full_three_datasets_k3.template.json` (22,680 simulations). They
enable lightweight completion diagnostics. The paper-matching BPIC 2012
model must be obtained separately and match both recorded hashes.

Recovery and K1-to-K3 equivalence were exercised with real ACR simulations on
Windows; EXP02 also produced and validated five-group recovery records.
These small tests do not establish full-scale or Linux/LRZ behavior.
Preflight configurations are still regenerated for execution. Completion
diagnostics cannot be combined with legacy chunk resume.

## Plan independent jobs without simulation

From the package root, choose a new directory outside the package:

```powershell
.\.venv\Scripts\python.exe -B experiments\EXP01_independent_seeds\split_jobs.py --plan experiments\EXP01_independent_seeds\configs\full_three_datasets_k1.template.json --output C:\exp01\job-plans
```

```bash
.venv/bin/python -B experiments/EXP01_independent_seeds/split_jobs.py --plan experiments/EXP01_independent_seeds/configs/full_three_datasets_k1.template.json --output "$HOME/exp01/job-plans"
```

Each generated plan has one dataset and one seed pair; use a different fresh
result directory named for its job ID. After independently running and
validating all jobs, `validate_jobs.py --jobs <job-plans/jobs.json> --results
<results-root> --output <new-report.json>` checks completeness, source and
environment identity, per-job results, designs and cross-job calendar and
resource mappings. This is an offline-tested interface, not authorization
to launch a campaign.

For one authorized job, use the commands below only after approval and
successful preflight. Replace the ID and private
registry path. Repeat with distinct result directories for other jobs.
If the offline guard is enabled, perform preflight with it enabled; only
after simulation approval remove `PYTHONPATH` and `SIMULATION_GUARD_MARKER`
from the shell environment, or use a clean shell, before simulation.

```powershell
$e = "experiments\EXP01_independent_seeds"
$id = "ACR_m100_c100"
$out = "C:\exp01\results\$id"
.\.venv\Scripts\python.exe -B "$e\run_experiment.py" --phase preflight --plan "C:\exp01\job-plans\$id.json" --models "C:\private\models.json" --output $out --jobs 2
.\.venv\Scripts\python.exe -B "$e\run_experiment.py" --phase simulate --output $out --jobs 2 --recovery
.\.venv\Scripts\python.exe -B "$e\validate_results.py" --output $out
```

```bash
e=experiments/EXP01_independent_seeds
id=ACR_m100_c100
out="$HOME/exp01/results/$id"
.venv/bin/python -B "$e/run_experiment.py" --phase preflight --plan "$HOME/exp01/job-plans/$id.json" --models "$HOME/private/models.json" --output "$out" --jobs 2
.venv/bin/python -B "$e/run_experiment.py" --phase simulate --output "$out" --jobs 2 --recovery
.venv/bin/python -B "$e/validate_results.py" --output "$out"
```

The Linux commands and scheduler template remain unverified. Specify actual
CPU, memory, wall-time and concurrency limits with the LRZ scheduler.

## Preparation

Install Python 3.11 and dependencies following the package README. Use the
validated Windows environment snapshot for reproducing the Windows pilot;
Linux dependencies and LRZ execution remain unverified. Run the package tests
and EXP01 tests before launching simulations. Obtain ACR's validated
`ConsultaDataMining201618` BPMN/JSON pair; `ConsultationDataMining201618` is
not the validated identifier. Place the models in a private directory outside
the package. Copy `configs/models.template.json` to that directory, and replace
paths with the local files, relative to the copied registry or absolute. Only
models selected by the plan are required.

Preflight requires a fresh output directory. Keep the environment, package, model files and preflight output
unchanged through result validation. `--baseline-dir` is optional: when omitted,
the archived manifest hash is checked but baseline file contents are not. Supply
the actual frozen baseline to verify its files. The pilot allows at most two
workers; keep the no-simulation guard disabled for the approved simulation.

## Individual recovery and incremental replications

Use a plan with `"completion_diagnostics": true`. The following commands are
examples only, not approval to simulate. From the package root, after a
successful preflight:

```powershell
$e = "experiments\EXP01_independent_seeds"
$out = "C:\exp01\results\ACR_m100_c100"
# Start K1 or resume an interrupted K1:
.\.venv\Scripts\python.exe -B "$e\run_experiment.py" --phase simulate --output $out --jobs 2 --recovery --replications 1
# Extend K1 to K3, or resume an interrupted K3:
.\.venv\Scripts\python.exe -B "$e\run_experiment.py" --phase simulate --output $out --jobs 2 --recovery --replications 3
.\.venv\Scripts\python.exe -B "$e\validate_results.py" --output $out
```

The worker count must match preflight. Existing legacy runs cannot be adopted
as recovery records. A successful record is reused only after checking its
inputs, payload hash, KPI completeness and diagnostics; invalid records are
moved to an `invalid` folder with their reason and re-executed. Each attempt
has separate outputs, logs and per-simulation status events; the top-level
`execution.json` describes the latest attempt and previous summaries remain
under `recovery_attempts`. A hard interruption can leave the live summary
stale until the next attempt; inspect the retained events and records.
For unverified network filesystems, confirm that their file locks and atomic
rename semantics are supported before use. Keep the same package fingerprint,
Python, installed dependencies, model files and platform throughout a job.

## Legacy pilot commands (not recoverable)

From the package root, with the private model registry already prepared:

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -B -m unittest discover -s backend\tests
.\.venv\Scripts\python.exe -B -m unittest discover -s experiments\EXP01_independent_seeds -p test_experiment.py
$experiment = "experiments\EXP01_independent_seeds"
$registry = "C:\private\exp01\models.json"
$output = "C:\private\exp01\pilot-output"
$baseline = "C:\private\Configuration_G_Standalone_v1.0"
.\.venv\Scripts\python.exe -B "$experiment\run_experiment.py" --phase preflight --plan "$experiment\configs\pilot.json" --models $registry --output $output --baseline-dir $baseline --jobs 2
# Only proceed if preflight passed and the pilot is authorized.
.\.venv\Scripts\python.exe -B "$experiment\run_experiment.py" --phase simulate --output $output --baseline-dir $baseline --jobs 2
.\.venv\Scripts\python.exe -B "$experiment\validate_results.py" --output $output
```

If the frozen baseline is unavailable, omit `--baseline-dir` from both runner
commands; this does not verify its files. Legacy commands use a fresh output
directory for each attempt and do not support individual recovery.
On Windows, choose a short output path such as `C:\exp01\pilot`; deep
directories may exceed the system's path-length limit even after preflight
passes.

## Linux / LRZ (proposed, unverified)

From the package root, after installation and preparing an external registry:

```bash
.venv/bin/python -m pip check
.venv/bin/python -B -m unittest discover -s backend/tests
.venv/bin/python -B -m unittest discover -s experiments/EXP01_independent_seeds -p test_experiment.py
E=experiments/EXP01_independent_seeds
OUT="$HOME/private/exp01/pilot-output"
.venv/bin/python -B "$E/run_experiment.py" --phase preflight --plan "$E/configs/pilot.json" --models "$HOME/private/exp01/models.json" --output "$OUT" --jobs 2
# Only after preflight and approval:
.venv/bin/python -B "$E/run_experiment.py" --phase simulate --output "$OUT" --jobs 2
.venv/bin/python -B "$E/validate_results.py" --output "$OUT"
```

`lrz_job.sh` is a phase-specific template, not a validated LRZ submission.
Set `PACKAGE`, `PLAN` (one prepared job plan), `MODELS`, `OUT` and
`PHASE=preflight`, then submit with `sbatch --export=ALL
"$PACKAGE/experiments/EXP01_independent_seeds/lrz_job.sh"`. Inspect successful
preflight and obtain separate simulation approval before submitting again
with `PHASE=simulate` and `REPLICATIONS=1`. For an approved extension, use
`REPLICATIONS=3`; validate via `PHASE=validate`. Keep the same worker count.
Check scheduler, partition, Python modules, storage, permissions, memory,
time limits, locks and atomic rename behavior with LRZ before submitting.
Never submit the full template without approval.

## Outputs and configuration

External output contains `preflight.json`, `execution.json`,
`consolidated_results.json` (or `consolidated_results_<attempt>.json` for
recovery), per-run configs and logs, preflight-generated
configurations, and simulation results under dataset/Morris seed/calendar
seed/case and replication settings. The files retain inputs' hashes, source
hashes, installed packages, designs, model configurations, diagnostics, raw
KPIs, Morris statistics, exact-tie rankings, runtime and logged warnings.
`validate_results.py` exits nonzero for missing or invalid results and records
failed and incomplete simulations. Inspect logs and failure JSONL even after a
zero process exit. A successful KPI count means all requested KPI aggregates
contain the requested number of traces. Legacy pilot outputs did not retain
per-case end reachability; with completion diagnostics enabled, inspect the
saved end-event counts separately. Reaching an end does not prove that every
parallel branch terminated. Reported confidence intervals are checked for finite output;
the elementary-effect statistics are recomputed by the package's existing
corrected grouped-analysis helper.

To prepare another budget, copy `configs/full.template.json` outside the
package, edit datasets, seed arrays, cases, trajectories, replications, levels
and `max_workers`, and use the copy as `--plan`. For individual recovery, set
`completion_diagnostics` to `true`; it is not enabled in the older
`full.template.json`. Avoid changing the listed
perturbation magnitudes when comparing the approved methodology. `--jobs`
cannot exceed the plan's worker cap. Historical caches are not used.

## Export

After validation, retain the entire external job output tree, including
preflight, generated configurations, recovery records, all attempts, logs,
warnings and consolidated validation JSON. Transfer it securely according to
the model/data permissions; outputs can include sensitive model information
and absolute paths. This package has no dedicated export or anonymization
command. Copying only the sensitivity tables is not a reproducible archive.
