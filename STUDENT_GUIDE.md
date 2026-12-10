# EXP03 student execution guide

## Handoff status and safety

This is a code-only review candidate, **not yet cleared for execution or
external transfer**. Resolve project/model/dependency permissions, obtain
authorized model files, and complete an Ubuntu/LRZ validation before
scientific jobs. The Windows technical pilot has already used the full
authorization of 60 new simulations. Do not rerun it or launch additional
simulations without separate approval.

Planned campaign datasets are ACR, BPIC_2012, BPIC_2017 and Sepsis.
CallCenter is excluded from planned experiments for computational
feasibility. The common scientific settings are Prosimos, Configuration G,
3,000 cases, seeds 100/200/300, calendar seed 100, allocation seed 7,
simulation base seed 100, K1 initially, ACT/APT/AWT and both gateway
variants. T40 and N32 are comparison/reference settings, not established
convergence points. Do not generate or schedule every candidate
automatically.

The package supports individual recovery and within-EXP03 sample-size
extension. It does **not** implement general EXP01/EXP02 cross-experiment
result reuse or recovery imports. Only the read-only, pilot-specific
BPIC_2012 historical adapter exists. A Sobol-only run therefore cannot
produce a general Morris-versus-Sobol comparison from student EXP01/EXP02
records. Until compatibility is separately implemented and approved, either
report Sobol-only analyses or run compatible Morris jobs within this EXP03
package.

## 1. Obtain and install

Transfer only after the required permissions have been confirmed. Keep the
package unchanged after manifest verification. Use Python 3.11 and the
dependency pins supplied by the project:

```bash
cd /path/to/Configuration_G_Standalone
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r backend/requirements.txt
python -m pip check
```

Install on a compute/login environment consistent with LRZ policy. Do not
install dependencies into a shared system Python.

## 2. Provision exact model files

Obtain permission and exact BPMN/Prosimos JSON files for the four datasets.
Place them under `models/` at the relative paths listed in
`models/README.md`. Do not substitute similarly named or modified models.
The expected fingerprints are in
`experiments/EXP01_independent_seeds/model_fingerprints.json`.

Adding models changes the package inventory. Rebuild the manifest, then
validate it before making new jobs:

```bash
python -B scripts/build_manifest.py
PYTHONPATH="$PWD/experiments/EXP01_independent_seeds:$PWD/backend" \
  python -B -c "from experiment_common import check_package_and_baseline; print(check_package_and_baseline()['package_manifest_sha256'])"
```

Keep the resulting manifest with every job. Any package, model, environment,
job, or preflight change requires fresh job files and preflights.

## 3. Check server resources and validate offline

Use the approved LRZ partition and local scratch policy. Before each campaign
batch, record free disk, RAM, CPU and scheduler allocation:

```bash
df -h "$HOME" "${TMPDIR:-/tmp}"
free -h
nproc
ulimit -a
sinfo
scontrol show partition
```

Check `sinfo`/`scontrol` availability with the system administrator if
needed. Start with one job, two workers at most, and conservative limits
(the included example requests 2 CPUs, 8 GB RAM and 4 hours). Reserve
additional disk headroom for preflights, per-sample records, logs, recovery
attempts and consolidated reports; monitor actual usage before scaling.

Run the offline regression tests before preparing jobs. The guard blocks any
Prosimos simulation call and writes a marker if a test attempts one:

```bash
export PYTHONPATH="$PWD/scripts/no_simulation_guard:$PWD/backend${PYTHONPATH:+:$PYTHONPATH}"
export SIMULATION_GUARD_MARKER="${TMPDIR:-/tmp}/exp03-no-simulation-${USER}-$$"
python -B -m unittest discover -s experiments/EXP01_independent_seeds -p 'test_*.py'
python -B -m unittest discover -s experiments/EXP02_gateway_inclusion -p 'test_*.py'
python -B -m unittest discover -s experiments/EXP03_morris_vs_sobol -p 'test_*.py'
python -B -m unittest discover -s backend/tests -p 'test_*.py'
test ! -e "$SIMULATION_GUARD_MARKER"
unset PYTHONPATH SIMULATION_GUARD_MARKER
```

Check every exit status and confirm the marker was not created. The preserved
synthetic `examples/minimal_process` fixture supports the backend workflow
tests. These tests use mocked simulators; they do not execute the experiment
jobs. Passing tests do not replace the required Linux technical validation.
Remove the guard from the environment before any separately approved real run.

## 4. Generate jobs and preflight both variants

Use fresh job/output directories outside the package. The N4 template is a
small server validation plan for BPIC_2012: it prepares 32 with-gateway and
28 without-gateway configurations (60 simulations at K1). Do not execute it
unless separately approved; the corresponding local Windows pilot is already
complete.

For the first small scientific tranche, the N16 template selects BPIC_2012,
seed 100, 3,000 cases and K1. It prepares 128 six-group plus 112 five-group
configurations (240 simulations) and is a candidate plan, not authorization.
After reviewing stability and uncertainty, adjust the plan deliberately.

```bash
PACKAGE="$PWD"
EXP="$PACKAGE/experiments/EXP03_morris_vs_sobol"
JOBS="$HOME/exp03-jobs-bpic2012-n16"
OUTPUTS="$HOME/exp03-results-bpic2012-n16"
python -B "$EXP/prepare_jobs.py" \
  --plan "$EXP/sobol_initial_bpic2012_n16.template.json" \
  --models "$PACKAGE/models/models.json" --jobs "$JOBS" --outputs "$OUTPUTS"
MANIFEST="$JOBS/jobs.json"
BASE="BPIC_2012_sobol_s100"
python -B "$EXP/run_job.py" --manifest "$MANIFEST" \
  --job-id "${BASE}_with_gateway" --phase preflight --workers 2
python -B "$EXP/run_job.py" --manifest "$MANIFEST" \
  --job-id "${BASE}_without_gateway" --phase preflight --workers 2
python -B "$EXP/validate_preflight_pairs.py" --manifest "$MANIFEST" \
  --with-id "${BASE}_with_gateway" --without-id "${BASE}_without_gateway"
```

Preflight generates configurations only; it performs no Prosimos simulation.
It checks model/package/dependency fingerprints, settings, design shape,
configuration completion and the exact baseline gateway probabilities in
the five-group variant. Stop if any command fails. Retain the job JSON files,
`jobs.json`, preflight records and validation output.

For the four-dataset N32 template, gross K1 Sobol simulations are 5,760:
for each dataset and seed, 8N=256 with gateways and 7N=224 without
gateways. This is a budget illustration only; do not generate or schedule
the full template unless the staged results justify it and approval is
given. Use one dataset and seed initially rather than all candidates.

## 5. Execute a separately approved server validation or tranche

The included `lrz_job.sh` is a template and has not been tested on Ubuntu or
LRZ. Verify partition, modules, scratch, job duration and permissions with
the server administrator. After both pair preflights pass and execution is
approved, submit one variant at a time:

```bash
export PACKAGE="$(pwd)"
export MANIFEST="$HOME/exp03-jobs-bpic2012-n16/jobs.json"
export PHASE=simulate
export WORKERS=2
export APPROVE_SIMULATION=YES
export JOB_ID="BPIC_2012_sobol_s100_with_gateway"
sbatch --export=ALL --cpus-per-task=2 --mem=8G --time=04:00:00 \
  experiments/EXP03_morris_vs_sobol/lrz_job.sh
export JOB_ID="BPIC_2012_sobol_s100_without_gateway"
sbatch --export=ALL --cpus-per-task=2 --mem=8G --time=04:00:00 \
  experiments/EXP03_morris_vs_sobol/lrz_job.sh
```

Set `PACKAGE`, `MANIFEST` and `JOB_ID` to the actual paths and IDs. The
launcher requires the literal `APPROVE_SIMULATION=YES` for simulation,
checks worker count against allocated CPUs, and invokes individual recovery.
The marker is an explicit gate, not a substitute for research approval.
Retain scheduler IDs and stdout/stderr logs.

## 6. Resume interrupted jobs

Use the same manifest, package, preflight and job ID. Resubmit the same job
with recovery; completed compatible sample/replication records are reused
and only missing work is run. Do not edit or replace the manifest or
preflight. Inspect `execution.json`, recovery events and logs for reused,
new, failed, invalidated and pending counts. Any compatibility error or
invalidation requires investigation before resubmission.

## 7. Extend sample size without repeating compatible simulations

First prepare and complete the larger target's matched preflights. Generate
source and target manifests with identical dataset, method, seed, fixed
settings, model hashes and Configuration G values; only the nested sample
size should differ. Run this offline for each gateway variant:

```bash
python -B "$EXP/prepare_extension.py" \
  --source-manifest "$SOURCE_MANIFEST" --source-job-id "$SOURCE_JOB_ID" \
  --target-manifest "$TARGET_MANIFEST" --target-job-id "$TARGET_JOB_ID"
```

The extension validator checks that the target design preserves the exact
source prefix and configurations and that source recovery records are
complete. It writes extension references; it does not run simulations.
Then run the target using the same approved recovery submission as above.
The engine reconstructs the full target KPI arrays and recomputes indices;
it does not concatenate old sensitivity indices. Preserve source records
and extension ledgers unchanged. Sample-size extensions are within EXP03
only; EXP01/EXP02 records are not automatically imported.

## 8. Increase replications from K1 to K3

Keep the same job manifest and completed preflight. Resubmit that job with
the requested replication count:

```bash
export JOB_ID="BPIC_2012_sobol_s100_with_gateway"
export REPLICATIONS=3
sbatch --export=ALL --cpus-per-task=2 --mem=8G --time=04:00:00 \
  experiments/EXP03_morris_vs_sobol/lrz_job.sh
```

The recovery runner validates and reuses K1 records and runs only the two
missing replications. Replication seeds are the simulation base seed plus
replication index minus one. Do not decrease the requested replication
count or change the job identity. Check the `reused` and `newly_executed`
counts.

## 9. Validate, compare and export

Each job must finish with zero failed and pending simulations and pass its
completion and recovery-record validation. Confirm the expected sample
count, cases, end events, KPI observations, warnings, diagnostic flags,
sample ordering, gateway baseline and runtime/storage accounting. Preserve
`preflight.json`, `execution.json`, `recovery_records/`,
`recovery_attempts/`, logs and diagnostics.

For a complete Morris/Sobol comparison, `compare_jobs.py` requires matched
Morris and Sobol jobs for both gateway variants, with compatible settings
and completed records in this package. The general EXP01/EXP02 import
adapter is not implemented. Do not present an EXP01/EXP02 comparison as
validated using this package unless compatibility is separately established.
The special historical adapter only covers the already audited BPIC_2012
T2/K1/100-case pilot and its original package/evidence.

Create a campaign input JSON listing each selected manifest, job ID and
replication view, plus the scope to report. Then run:

```bash
python -B "$EXP/campaign_analysis.py" \
  --input /path/to/campaign-input.json \
  --output /path/to/campaign-analysis.json
python -B "$EXP/consolidate_campaign.py" \
  --input /path/to/campaign-input.json \
  --output /path/to/consolidated-report
```

To include the validated historical pilot report, add
`--historical-comparison /path/to/validated-comparison.json`; preserve its
original provenance and evidence. The reporter does not import historical
records into recovery. It writes `campaign.json`, `tables.json`,
`summary.md` and CSV tables for scores, rankings, top-k, method/gateway
agreement, stability, practical tiers, uncertainty, Sobol ST-S1,
completion diagnostics, costs and missing/incompatible combinations.
The summary distinguishes ranking, numerical, practical-tier, sampling
and replication outcomes. It does not declare convergence or universal
recommendations.

## 10. Preserve and return these files

For each job, return:

- The exact plan, generated job JSON files, `jobs.json` and package manifest.
- Both gateway preflights and the matched-pair validation output.
- `preflight.json`, every `execution.json`, recovery records, extension
  ledgers/references and attempt logs.
- Scheduler submission IDs and stdout/stderr, resource snapshots, warnings,
  completion diagnostics, runtime and storage measurements.
- Comparison JSON, campaign input, campaign analysis, consolidated JSON/CSV
  tables and `summary.md`.
- A concise issue log for failed, invalidated, missing or incompatible work.

Do not delete or overwrite prior attempts or source records. Return only the
selected experiment outputs; do not send credentials, unrelated event logs,
or personal data.

## Validation distinction

The BPIC_2012 N4 technical pilot and guarded tests were executed on Windows.
No Ubuntu/LRZ tests or simulations have been completed. The SLURM file is an
example requiring local review. Package/model permissions, authorized model
provisioning, resource checks and Linux validation remain handoff blockers.
