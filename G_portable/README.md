# Configuration G: standalone sensitivity analysis

This package performs six-group sensitivity analysis of a Prosimos BPMN/JSON
model. It generates Configuration G inputs, runs replicated simulations and
computes Morris or Sobol indices. It includes a small synthetic example, the
converted CallCenter model, a Flask/React interface and compact historical
Morris results. BIMP and Scylla are not included.

**Before public distribution:** the Configuration G source has no assigned
license. Original historical provenance contains machine-specific paths,
and several historical models and raw caches are absent. See
[`LICENSES.md`](LICENSES.md) and [`PORTABILITY_REPORT.md`](PORTABILITY_REPORT.md).
Those paths are historical evidence, not required runtime inputs. Redacted
derivatives, if provided, are not the authenticated byte-identical originals.
Do not publish the package without resolving the issues in the report.

## 1. Obtain the package and install dependencies

This folder is the package root. If it is published as the root of a Git
branch, clone that branch and enter the cloned directory. Substitute the
actual repository URL and branch name supplied by the maintainer; no new
branch is assumed to exist:

```powershell
git clone --branch <branch-name> <repository-url> configuration-g
Set-Location configuration-g
```

The commands below are for Windows PowerShell, from the package root.
Use **Python 3.11** and Node.js **20.19 or later in the 20.x series, or
22.12 or later** (Vite's engine requirement; Node 21 is not supported).
Other Python versions and platforms have not been independently certified.
Install Node.js and Python from their official distributions first.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
Set-Location frontend
npm ci
npm run build
Set-Location ..
```

If PowerShell prevents environment activation, call
`.\.venv\Scripts\python.exe` instead of `python` in subsequent commands.
Direct Python requirements are pinned in
[`backend/requirements.txt`](backend/requirements.txt); the optional
[`backend/requirements-lock.txt`](backend/requirements-lock.txt) records
the earlier full environment. The frontend lockfile is
[`frontend/package-lock.json`](frontend/package-lock.json). The generated
`frontend/dist/` is deliberately not distributed: rebuild it after cloning.
No SIMOD model-discovery workflow is required for a supplied model pair.

## 2. Start the interface

```powershell
python backend\app.py
```

Open <http://127.0.0.1:5000> on the same machine. The backend is a local
development server, not a secured public service. Leave it running while
using the interface; stop it with Ctrl+C. If the page says the frontend build
is missing, run the frontend installation and build commands above.

In the sampling/simulation panel:

1. Select both the BPMN and matching Prosimos JSON files. The synthetic pair
   is in [`examples/minimal_process/`](examples/minimal_process/); the
   converted CallCenter pair is in [`models/CallCenter/`](models/CallCenter/).
   For your own model, upload a compatible Prosimos 2.0.6 BPMN/JSON pair with
   matching task, gateway, resource and calendar identifiers.
2. Select Morris, enter trajectories and levels, case count, replication
   count, sampling seed, base simulation seed and allocation seed(s). The
   same base simulation seed is used across configurations; replication
   seeds are consecutive, beginning with that seed.
3. Expand **Configuration G perturbation magnitudes** to review or edit the
   six factors. Give the run a new name. Select **Generate configurations
   only** first to inspect diagnostics without running simulations.
4. Run the full simulation, then open the sensitivity-analysis panel. Enter
   the run folder *including* its allocation subfolder, for example
   `my-run/allocation_seed_1`; choose the process KPI and statistic, and run
   the analysis. Repeat for other KPIs or allocations. The export link
   downloads a run bundle. A blank run-folder field selects the latest
   analyzable allocation, so specify it explicitly for comparisons.

The interface offers `cycle_time`, `processing_time`, `waiting_time`,
`idle_time`, `idle_cycle_time` and `idle_processing_time`; the research
tables focus on the averages of the first three (ACT, APT and AWT).
SIMOD discovery is available separately but has not been demonstrated as a
complete independent workflow in the earlier package verification.

## 3. Command-line smoke test

The following small integration check runs Morris T2, four levels, 10 cases
and K1 on the synthetic model. It is not a scientific experiment and its
original duration and arrival distributions are fixed, so it does not
demonstrate stochastic distribution preservation on its own.

```powershell
python backend\run_configuration_g.py --config configs\quick_smoke.json
```

Outputs are written to `outputs/quick_smoke/allocation_seed_7/`; the runner
then analyzes the three configured KPIs. To inspect configurations instead
without simulation, use a fresh output directory and:

```powershell
python backend\run_configuration_g.py --config configs\quick_smoke.json --generate-only
```

The example refuses to overwrite an existing output directory when resume is
off. For repeated checks copy the JSON file, choose a new `output_dir`, and
run that copy. Config-relative model paths must remain valid in the copy.

## 4. Configure your own run

Copy [`configs/recommended_t20_k3.template.json`](configs/recommended_t20_k3.template.json)
within `configs/` and edit the copy. Alternatively use
[`configs/callcenter_t20_k3.json`](configs/callcenter_t20_k3.json) for the
included model; it represents a **large** research run, not a quick test.
Model paths and `output_dir` are resolved relative to the config file.
Output paths must be relative and remain inside the package. User model
inputs may be elsewhere; do not modify the model while a run is in progress.

```powershell
python backend\run_configuration_g.py --config configs\my_run.json --generate-only
python backend\run_configuration_g.py --config configs\my_full_run.json
```

Use separate output paths for these two commands, or enable
`resume_completed_chunks` only when intentionally resuming a compatible run.
Never reuse an output folder for a different experiment. Inspect
`configuration_g_diagnostics.json` and any extraction warnings before
committing to a large run.

| JSON field | Meaning |
|---|---|
| `method` | `morris` or `sobol` |
| `n_trajectories`, `num_levels` | Morris T and sampling levels; the study used four levels |
| `cases_list` | Case counts, e.g. `[3000]`; each is evaluated separately |
| `replication_runs` | K simulations per configuration |
| `seed` | Sampling/design seed |
| `simulation_seed` | First simulation seed; K3 with 100 uses 100, 101, 102 |
| `resource_allocation_seeds` | Allocation profiles, each in its own folder |
| `kpis` | Process metric names to analyze; the CLI uses `avg` |
| `configuration_g` | Six independent perturbation magnitudes below |
| `generate_only`, `resume_completed_chunks` | Generate without simulation, or reuse compatible completed chunks |

The six groups are gateways (GW), task-resource durations (TRD), arrival
calendar (AC), resource calendars (RC), inter-arrival distribution (AD), and
resource numbers (RN). The medium settings are:

| Field | Default | Meaning |
|---|---:|---|
| `trd_f` | 0.20 | Task-resource duration scale range |
| `ad_f` | 0.20 | Inter-arrival duration scale range |
| `rc_f` | 0.20 | Resource-calendar reduction range |
| `ac_f` | 0.20 | Arrival-calendar reduction range |
| `gateway_aitchison_step` | 0.230 | Gateway ILR/Aitchison step |
| `resource_quantity_f` | 0.20 | Resource quantity range |

These are different kinds of perturbation, not physically equivalent
percentage changes. Calendar slots and integer quantities can limit
realizable changes. See the diagnostics and the technical report before
interpreting zeros or comparing rankings. Changing values defines a new
experiment; retain the settings and seeds alongside results.

## 5. Sobol use and limitations

Sobol sampling and analysis are implemented and have passed a tiny synthetic
first/total-order smoke, but are less extensively validated than the completed
Morris research campaigns. First generate a
Morris design for the same model and settings. Read
`gateway_scale_calibration.reference_morris_delta` from the generated
`configuration_g_diagnostics.json`
and supply that value as `gateway_reference_morris_delta` in a copy of
[`configs/sobol_template.json`](configs/sobol_template.json), or in the
interface's **Reference Morris gateway step** field. Set `n_samples`,
`calc_second_order`, cases, K and seeds before running. A Sobol sample size
is not a Morris trajectory count; simulation cost can be much larger than
the base sample size. Use generate-only and a tiny test before any campaign.
Adaptive stopping is not part of the default tool.

## 6. Interpretation and stochastic behavior

For supported `uniform`, `expon`, `norm`, `gamma` and `lognorm` duration
families, Configuration G scales parameters while retaining the family and
relative variability; Prosimos samples the resulting distribution during
simulation. Originally `fix` distributions remain fixed after scaling.
Unsupported families or invalid parameters are not evidence of stochastic
preservation; inspect warnings and generated configurations. Gateway choices
and scheduling may still contribute randomness. The runtime installs
calendar-intersection and interval-union fixes for Prosimos process KPIs.

For the crisp-calendar models, the process `processing_time` is the union
of task execution intervals intersected with each assigned resource's work
calendar; `waiting_time` is the union of enabled-to-start intervals.
`cycle_time` is elapsed case duration minus the idle portion of task
execution intervals. These are Prosimos's process-level definitions, not
necessarily elapsed wall-clock cycle time or sums of individual task times.
Reported ACT/APT/AWT use the corresponding per-case averages.

For each allocation, CLI sensitivity outputs are under
`sensitivity_analysis_<kpi>_avg/`, alongside the persisted design and process
KPI inputs. Morris `mu_star` is a mean absolute elementary effect;
`mu_star_conf` is a bootstrap confidence-interval half-width. Large `mu_star`
indicates greater response sensitivity within the chosen design and ranges,
not causation or a universal ranking. Grouped signed `mu` and `sigma` may be
undefined. Near-ties and wide intervals warrant caution; allocation profiles
are separate conditional analyses, not independent datasets. See the output
tables and [`stability_results/Configuration_G_technical_report.md`](stability_results/Configuration_G_technical_report.md).

## 7. Existing results and reproduction

Completed T40/K3 extensions for BPIC 2012, Sepsis and CallCenter are
documented in Section 20 of the technical report. Compact verification and
T20/T40 results are in
[`stability_results/reconciliation/t40_trajectory_verified/`](stability_results/reconciliation/t40_trajectory_verified/).
The main T20/K3 tables are in
[`stability_results/selected/`](stability_results/selected/), with supplementary
datasets in [`stability_results/supplementary/`](stability_results/supplementary/).
T20/K3 used four levels, 3,000 cases, sampling seed 100, simulation seeds
100-102 and allocation seeds 1, 7, 13, 29, 53 and 97; see
[`stability_results/reproduction/experiment_matrix.csv`](stability_results/reproduction/experiment_matrix.csv)
for actual coverage. These are comparison settings, not a guarantee of
convergence.

**Important historical correction:** a later offline audit found that some
ACR and BPIC 2017 development trajectory tables used historical KPI means,
whereas the replication study used final-calendar values. ACT and APT
indices can differ. The later adaptive evaluation recomputed consistent
development indices without overwriting historical files. Its completed
[report](stability_results/reconciliation/development_final_calendar/retrospective_report.pdf),
corrected response and index tables, and provenance manifests are in
[`development_final_calendar/`](stability_results/reconciliation/development_final_calendar/).
They document retrospective research, not a validated automatic stopping
feature. Do not combine the historical series without the reconciliation.
See [`PORTABILITY_REPORT.md`](PORTABILITY_REPORT.md).

This folder does not contain all original model pairs, generated
configurations, raw simulation caches or a public archive for them. Thus the
included compact tables are useful for inspection but are not enough to
independently reproduce every historical result. Obtain exact, checksum-matched
inputs and archives from the study custodian; see
[`models/model_manifest.json`](models/model_manifest.json) and
[`stability_results/archive_manifest.json`](stability_results/archive_manifest.json).
Do not substitute similarly named models. `AcademicCredentials` is not the
ACR model used in the results.

## 8. Verification and redistribution

Run the checklist in [`TESTING_CHECKLIST.md`](TESTING_CHECKLIST.md) and consult
[`PORTABILITY_REPORT.md`](PORTABILITY_REPORT.md) for what was actually tested
and remaining gaps. To run focused backend tests and artifact checks:

```powershell
python -m unittest discover -s backend\tests
python scripts\verify_stability_artifacts.py
```

The package inventory excludes runtime outputs, environments and the
rebuildable frontend bundle. After intentional package changes, regenerate it
with `python scripts\build_package_manifest.py`.

The converted CallCenter pair derives from
[Zenodo record 12126071](https://doi.org/10.5281/zenodo.12126071), whose
metadata declares Apache-2.0; retain its notice and license. Other exact
historical models are not bundled because redistribution rights were not
established. Dependencies have their own licenses. The Configuration G
source itself has no assigned license; obtain permissions and make a licensing
decision before public redistribution.
