# Configuration G: portable command-line tool

This package runs Configuration G grouped Morris and Sobol sensitivity
analysis with Prosimos 2.0.6. It reads a BPMN/Prosimos JSON model pair,
creates grouped perturbations, runs replicated simulations and computes
process KPI sensitivity results. No frontend or original repository is needed.
Before sharing, review `LICENSES.md`; licensing remains unresolved. This
distribution candidate is not yet approved for redistribution.

## Structure

- `backend/`: runtime, CLI, pinned dependencies and tests.
- `configs/`: smoke and editable experiment templates.
- `examples/minimal_process/`: synthetic smoke model.
- `models/`: five BPMN/parameter pairs (ACR, BPIC_2017, BPIC_2012, Sepsis,
  CallCenter), a ready registry (`models.json`) and hashes
  (`model_manifest.json`). Their redistribution rights remain to be confirmed;
  see `LICENSES.md`. CallCenter remains available as a model but is excluded
  from the EXP03 campaign. The minimal example is synthetic and its rights
  also remain to be confirmed.
- `scripts/lrz_job.sh`: illustrative, unverified scheduler example.
- `package_manifest.json`: file-level SHA-256 inventory.
- `experiments/EXP01_independent_seeds/`: seed-study plans and instructions.
- `experiments/EXP02_gateway_inclusion/`: matched gateway-study plans and instructions.
- `experiments/EXP03_morris_vs_sobol/`: Morris/Sobol jobs, recovery, comparison
  and consolidated reporting for ACR, BPIC_2012, BPIC_2017 and Sepsis.
- `STUDENT_GUIDE.md`: installation, guarded testing, job execution, recovery
  and result handoff instructions.

## Prerequisites and installation

Python 3.11 and pip are required. Windows has been tested; Linux/LRZ execution
requires independent verification. Create a fresh environment in the package
root. `requirements.txt` pins direct dependencies; transitive dependencies
can change. `requirements-validated-windows.txt` records the complete
environment used for this Windows validation; the earlier
`requirements-lock.txt` is a different snapshot. Neither snapshot has been
independently validated on Linux. No Node installation is needed.

Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m pip check
$env:PYTHONPATH = (Resolve-Path 'scripts\no_simulation_guard').Path + ';' + (Resolve-Path 'backend').Path
$env:SIMULATION_GUARD_MARKER = Join-Path $env:TEMP 'configuration-g-guard.txt'
.\.venv\Scripts\python.exe -B -m unittest discover -s backend\tests
.\.venv\Scripts\python.exe -B -m unittest discover -s experiments\EXP01_independent_seeds -p test_experiment.py
.\.venv\Scripts\python.exe -B -m unittest discover -s experiments\EXP02_gateway_inclusion -p test_exp02.py
.\.venv\Scripts\python.exe -B -m unittest discover -s experiments\EXP03_morris_vs_sobol -p 'test_*.py'
```

Linux:

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python -m pip check
export PYTHONPATH="$PWD/scripts/no_simulation_guard:$PWD/backend${PYTHONPATH:+:$PYTHONPATH}"
export SIMULATION_GUARD_MARKER="${TMPDIR:-/tmp}/configuration-g-guard.txt"
.venv/bin/python -B -m unittest discover -s backend/tests
.venv/bin/python -B -m unittest discover -s experiments/EXP01_independent_seeds -p test_experiment.py
.venv/bin/python -B -m unittest discover -s experiments/EXP02_gateway_inclusion -p test_exp02.py
.venv/bin/python -B -m unittest discover -s experiments/EXP03_morris_vs_sobol -p 'test_*.py'
```

Check command exit statuses and whether the marker was created. The guard
forbids Prosimos simulation in these tests; remove it from the environment
only when an actual simulation has been separately approved.

## Configure and run

Use the included smoke config or copy
`configs/recommended_t20_k3.template.json` and edit the copy. Input paths and
relative `output_dir` paths are resolved relative to the config file; absolute
paths are also accepted. Use a new output directory; an existing one is
rejected unless `resume_completed_chunks` is explicitly enabled for a
compatible run. Do not use the T20/K3 CallCenter template as a smoke test.

From the package root, for example:

```powershell
# Only after approval to simulate, in a shell without the offline guard:
.\.venv\Scripts\python.exe backend\run_configuration_g.py --config configs\quick_smoke.json --output-dir C:\scratch\g-smoke --jobs 1
```

```bash
# Only after approval to simulate, in a shell without the offline guard:
.venv/bin/python backend/run_configuration_g.py --config configs/quick_smoke.json --output-dir "$HOME/g-smoke" --jobs 1
```

To use your own authorized model, copy the recommended template and replace
`bpmn_path` and `json_path` with your matching model paths. Relative paths
resolve relative to the copied config, not the package root.

`--generate-only` writes sampled configurations and diagnostics without
running Prosimos. Use a different output directory for the subsequent full
run. `--jobs` overrides `n_jobs` in the config, which defaults to 1; both
configuration generation and simulations use this positive worker limit.
On a scheduler, do not request more workers than allocated CPUs. Native
numeric libraries may create threads; set `OMP_NUM_THREADS=1`,
`OPENBLAS_NUM_THREADS=1` and `MKL_NUM_THREADS=1` where appropriate.

| Setting | Meaning |
|---|---|
| `bpmn_path`, `json_path` | Matching BPMN and Prosimos simulation JSON |
| `output_dir` | New output directory, relative to config or absolute |
| `method` | `morris` for the validated workflow |
| `n_trajectories`, `num_levels` | Morris T and levels; study setting uses 4 levels |
| `cases_list`, `replication_runs` | Case count(s) and replications per configuration |
| `seed` | Morris sampling seed; also the calendar seed when `calendar_seed` is omitted or null |
| `calendar_seed` | Optional nonnegative integer for calendar peel orders, independent of `seed` |
| `simulation_seed` | First replication seed; subsequent seeds increment by one |
| `resource_allocation_seeds` | Independent resource-allocation profiles |
| `n_jobs` | Positive worker limit, default 1 |
| `kpis` | `cycle_time`, `processing_time`, `waiting_time` for ACT/APT/AWT |
| `configuration_g` | Six independent perturbation magnitudes |
| `parameter_groups` | All six groups, or the five shared groups without GW for matched Morris designs |
| `generate_only`, `resume_completed_chunks` | Generate without simulation; resume matching completed chunks |
| `completion_diagnostics` | Optional per-sample case/end-event summaries; defaults to false and cannot be combined with legacy chunk resume |

For example, `"seed": 100, "calendar_seed": 200,
"resource_allocation_seeds": [7], "simulation_seed": 100` selects separate
sampling, shared RC/AC calendar, resource-allocation and simulation seeds.
Leave `calendar_seed` absent or `null` to reproduce version 1.0 behavior:
calendar peeling uses `seed`. Zero is a valid explicit calendar seed.
`user_config.json` records both the configured `calendar_seed` and
`effective_calendar_seed`. Identical calendar seeds fix the mapping from a
given calendar input level to its mask, not the sampled levels in different
Morris designs. Compare resource allocations at the same RN level.

Medium magnitudes are `trd_f=0.20`, `ad_f=0.20`, `rc_f=0.20`,
`ac_f=0.20`, `gateway_aitchison_step=0.230`, and
`resource_quantity_f=0.20`. For the earlier Low/High range profiles, the
corresponding scalar magnitudes are 0.10/0.30 and the gateway steps are
0.115/0.460. These change different kinds of parameters and are not
interchangeable physical units. Keep the chosen settings and seeds with the
results.

## Outputs and interpretation

Each allocation folder contains `user_config.json`,
`configuration_g_diagnostics.json`, extraction warnings when applicable,
`samples/` configuration chunks, raw and averaged KPI Parquet tables,
`runtime_attempts.jsonl`, and `sensitivity_analysis_inputs/sa_config.json`.
The three `sensitivity_analysis_<kpi>_avg/` directories include sorted Morris
JSON and Excel tables. The root `run_summary.json` records output locations.
Separate per-event diagnostic sidecars are not enabled by the standard CLI.

Morris `mu_star` ranks absolute elementary effects for the selected ranges;
`mu` is signed and `sigma` is the effect standard deviation where defined.
For multi-coordinate groups such as GW, signed `mu` and `sigma` are undefined.
Confidence half-widths are not proof of convergence. For non-fixed supported
duration/inter-arrival distributions, G scales distribution parameters and
Prosimos samples them; originally fixed distributions remain fixed. Unsupported
families produce extraction warnings. Small calendars and resource pools may
be frozen or coarse; inspect the diagnostic JSON.

## LRZ and troubleshooting

The illustrative `scripts/lrz_job.sh` uses SLURM and `--jobs`; adapt and
verify its partition, modules, scratch policy, resource limits and job
commands against your particular LRZ system. It has not been run on LRZ.
After adapting the script and installing dependencies on that system, an
example submission is:

```bash
export G_PACKAGE_ROOT="$HOME/Configuration_G_Standalone"
export G_CONFIG="$G_PACKAGE_ROOT/configs/quick_smoke.json"
export G_OUTPUT_DIR="$HOME/g-smoke-job"
sbatch --export=ALL --cpus-per-task=2 --mem=4G --time=00:30:00 scripts/lrz_job.sh
```

- If imports fail, check Python 3.11, activate the intended venv and run
  `python -m pip check`.
- If an output directory exists, choose another; only resume a matching run.
- If a model lacks a perturbable dimension for any group, G stops with an
  error. Gateway probabilities must contain at least one gateway with two
  positive branches. Check matching BPMN/JSON IDs and extraction warnings.
- If a sampling or KPI error occurs, retain and inspect logs, generated JSON,
  warnings and error chunks; do not treat incomplete samples as valid.
- Keep Windows paths short if long-path support is unavailable.

## Known limitations

The launcher supports all six groups or the five shared groups without GW;
there is no separate RC-versus-AC calendar seed or within-group G mode.
EXP02 uses the matched gateway projection, not an independently sampled
five-group design. Matched initial simulation seeds
across design points do not guarantee event-level common random numbers.
Inherited Sobol functionality is not part of this Morris validation. BIMP,
Scylla, the frontend, historical caches and historical result reproduction
are outside this package's validated scope. The small smoke test is a wiring
check, not evidence that research rankings have converged.
