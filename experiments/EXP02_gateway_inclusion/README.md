# EXP02 gateway inclusion versus exclusion

This package prepares matched gateway-included and gateway-excluded grouped Morris jobs. See [protocol.md](protocol.md) for the design, interpretation and provisional budgets. A 26-simulation Windows technical pilot has completed. **These instructions do not authorize repeating it or running a full campaign.** Obtain separate approval first. Linux/LRZ instructions below are proposals, not validated execution.

The Python 3.11 environment must satisfy the pinned standalone requirements. Create a private model registry outside the package using the existing `experiments/EXP01_independent_seeds/configs/models.template.json` format; replace placeholders with approved paths. For the pilot only BPIC_2012 is needed. The runner verifies fingerprints and will reject a different model. Use short external paths on Windows to avoid path-length failures, and never overwrite existing outputs.

## Windows: prepare and preflight

From the standalone package root, with the verified interpreter and a private registry:

```powershell
$python = 'C:\path\to\validated\python.exe'
$e = 'experiments\EXP02_gateway_inclusion'
$root = 'C:\EXP02_pilot_NEW'
$models = 'C:\private\models.json'
if (Test-Path $root) { throw 'Choose a new output root' }
& $python -B "$e\prepare_jobs.py" --plan "$e\configs\pilot.json" --output "$root\jobs"
if ($LASTEXITCODE -ne 0) { throw 'Job preparation failed' }
$env:PYTHONPATH = (Resolve-Path 'scripts\no_simulation_guard').Path
$env:SIMULATION_GUARD_MARKER = "$root\guard_attempted.txt"
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONNOUSERSITE = '1'
$env:OMP_NUM_THREADS = '1'
$env:OPENBLAS_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
foreach ($variant in @('with_gateway', 'without_gateway')) {
    & $python -B "$e\run_job.py" --phase preflight --jobs "$root\jobs" --results "$root\results" --variant $variant --job-id BPIC_2012_m100_c100 --models $models --workers 2
    if ($LASTEXITCODE -ne 0) { throw "$variant preflight failed" }
}
& $python -B "$e\validate_pairs.py" --jobs "$root\jobs" --results "$root\results" --output "$root\preflight_validation.json"
if ($LASTEXITCODE -ne 0 -or (Test-Path $env:SIMULATION_GUARD_MARKER)) { throw 'Preflight validation failed or simulation was attempted' }
```

Inspect the paired validation and warnings. For a full plan, use `configs\full_k1.json` or `configs\full_k3.json` in place of `pilot.json`, then preflight every job listed under both variant manifests. Each combination has a unique variant/job directory. The plan determines cases, trajectories and maximum workers; change them only with scientific approval.

## Windows: simulation and validation after separate approval

Disable the offline guard **only after approval**. Preflight both variants and pass the paired validator first. Run the following in a fresh shell with the same Python environment and variables; jobs can be scheduled independently, but use the same `--workers` value as their preflight. Do not launch an unapproved pilot or campaign.

```powershell
Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
foreach ($variant in @('with_gateway', 'without_gateway')) {
    & $python -B "$e\run_job.py" --phase simulate --jobs "$root\jobs" --results "$root\results" --variant $variant --job-id BPIC_2012_m100_c100 --workers 2 --replications 1
    if ($LASTEXITCODE -ne 0) { throw "$variant simulation failed; inspect execution records" }
    & $python -B "$e\run_job.py" --phase validate --jobs "$root\jobs" --results "$root\results" --variant $variant --job-id BPIC_2012_m100_c100
    if ($LASTEXITCODE -ne 0) { throw "$variant validation failed" }
}
& $python -B "$e\validate_pairs.py" --jobs "$root\jobs" --results "$root\results" --complete --output "$root\completed_validation.json"
if ($LASTEXITCODE -ne 0) { throw 'Completed pair validation failed' }
```

For approved incremental K1-to-K3 extension, invoke the same simulation command with `--replications 3` and then validate the new attempt. A validated prior attempt remains on disk; do not reuse an output from a different group selection, platform, dependency set or package fingerprint.

## Proposed Linux/LRZ

The included [lrz_job.sh](lrz_job.sh) is an untested SLURM template. Confirm scheduler, account, time, memory, filesystem behavior and dependency compatibility with LRZ. Prepare jobs using `prepare_jobs.py` with Linux paths, then submit preflight and simulation as separate phases, performing paired validation between them. For example, after setting `PACKAGE`, `JOBS_ROOT`, `RESULTS_ROOT`, `MODELS`, `PYTHON`, `VARIANT` and `JOB_ID`, a proposed submission is:

```bash
export PHASE=preflight
sbatch --export=ALL "$PACKAGE/experiments/EXP02_gateway_inclusion/lrz_job.sh"
```

After both preflights finish, invoke `validate_pairs.py` with the job and results directories on Linux. Only after explicit simulation approval and successful preflight should a separate submission use `PHASE=simulate`; run `PHASE=validate` after completion and then `validate_pairs.py --complete`. Recovery is environment-specific. Do not claim Linux/LRZ compatibility until tested there.
