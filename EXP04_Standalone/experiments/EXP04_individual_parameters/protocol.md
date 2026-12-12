# EXP04 individual-parameter analysis protocol

## Objective and questions

EXP04 evaluates whether group-level sensitivity screening can identify
influential individual BPS parameters while reducing the cost of comprehensive
within-group analysis. The datasets are ACR, BPIC_2012, BPIC_2017, and Sepsis;
CallCenter is excluded.

The reference approach runs conditional individual-parameter Morris analysis
for every eligible parameter in TRD, RC, GW, AD, and AC. In a group-specific
analysis, all other groups remain at the exact source-model baseline. RN uses
paired one-resource capacity interventions, not Morris indices.

The hierarchical approach screens groups first and then selects top-one,
top-two, top-three, or top-four groups. It uses the same group-specific
individual designs and transformations as the reference approach. RN selection
dispatches to paired interventions. Reference outcomes are keyed by dataset,
model fingerprints, group, design seeds, levels, trajectory count, and
Configuration G settings so they can be filtered and reused offline. Reuse
requires exact key compatibility.

Research questions:

1. How well do group-level rankings identify influential individual
   parameters?
2. How do recall and missed influential parameters change with top-k?
3. How stable are individual rankings and sensitivity indices across sampling
   seeds, datasets, and KPIs?
4. What computational effort and runtime are saved by screening?
5. How do results differ by dataset, KPI, and number of selected groups?

## Individual-parameter inventory

Counts below are from Configuration G extraction at calendar seed 100. “Total”
is the extracted parameter or branch count; “eligible” is the active individual
design dimension count. TRD eligibility is determined by applying the actual
Configuration G scale transformation: supported distributions that change are
retained, including positive fixed point masses; zero-valued fixed point masses
are excluded and recorded with their reason. Gateway Morris dimensions are
independent ILR balances, not raw branch rows.

| Dataset | TRD extracted / active | Fixed total / positive active / zero excluded | RC total / eligible | GW branch rows / ILR dimensions | AD total / eligible | AC total / eligible | RN resources |
|---|---:|---:|---:|---:|---:|---:|---:|
| ACR | 1,422 / 452 | 1,127 / 157 / 970 | 561 / 557 | 35 / 18 | 1 / 1 | 1 / 1 | 561 |
| BPIC_2012 | 191 / 191 | 15 / 15 / 0 | 47 / 47 | 22 / 11 | 1 / 1 | 1 / 1 | 47 |
| BPIC_2017 | 433 / 432 | 43 / 42 / 1 | 105 / 105 | 23 / 12 | 1 / 1 | 1 / 1 | 105 |
| Sepsis | 56 / 55 | 1 / 0 / 1 | 25 / 25 | 36 / 24 | 1 / 1 | 1 / 1 | 25 |
| **Total** | **2,102 / 1,130** | **1,186 / 214 / 972** | **738 / 734** | **116 / 65** | **4 / 4** | **4 / 4** | **738** |

TRD includes fixed distributions in the extracted baseline inventory. The
extracted families are `fix`, `gamma`, `uniform`, `lognorm`, `expon`, and
`norm`; the active TRD set consists of all rows whose distribution parameters
change under Configuration G scaling. A fixed value `x` maps to `theta*x`.
Thus positive fixed values are active, whereas a fixed zero remains zero and is
excluded from the Morris dimensions. Excluded rows stay at their exact source
model values in every generated configuration, and the generation manifest
records their parameter IDs, baseline values, and exclusion reasons.

There are 1,186 fixed-family rows: 214 positive values are active and 972 zero
values are excluded. AD is gamma for all four models. All RN baseline amounts
are one. ACR has four RC entries frozen because they have fewer than two
achievable integer calendar sizes in the 80–100% retention range; the
remaining 557 are eligible. No AC entry is frozen.

| Dataset | TRD distribution-family counts |
|---|---|
| ACR | fix 1,127; gamma 105; uniform 58; lognorm 54; expon 43; norm 35 |
| BPIC_2012 | lognorm 70; gamma 48; expon 42; fix 15; norm 8; uniform 8 |
| BPIC_2017 | lognorm 138; gamma 120; expon 95; fix 43; norm 23; uniform 14 |
| Sepsis | gamma 26; lognorm 21; expon 5; uniform 3; fix 1 |

GW has 116 branch rows across 51 compositions and 65 positive-support ILR
coordinates. These four extracted models contain no zero-probability branch
rows; the converter retains any structural zeros if present in another model.
The number of composition dimensions is the sum of `positive branches - 1` for
each gateway.

## Transformations and constraints

All Morris designs use four levels, SALib percentile bounds `[0.05, 0.95]`,
sampling seeds 100, 200, and 300, and candidate trajectory sizes T=16, 32, 64,
and 128. For four levels, the sampled percentile-coordinate step is 0.6;
the corresponding unit-interval analysis step is 2/3.

* **TRD and AD:** Use the existing Configuration G scale transform. For the
  medium setting `f=0.2`, each sampled percentile maps affinely to a multiplier
  in `[0.9, 1.1]`, with 0.5 mapping to the unmodified baseline. The same
  multiplier scales fixed values, locations, and bounds; normal standard
  deviations scale by theta, while gamma/lognormal variances scale by
  theta-squared. Distribution families and shape are preserved. Positive
  fixed durations remain fixed-family distributions with a scaled fixed value.
  A zero fixed duration is invariant under multiplication, so it is excluded
  from individual TRD Morris sampling, retained exactly at baseline, and listed
  in the manifest with the reason `zero fixed duration is unchanged by
  multiplicative Configuration G scaling`.
* **RC and AC:** Map percentiles to retained fractions `[0.8, 1.0]`, apply
  ceiling rounding to the retained number of slots, and remove slots in the
  extracted peel order. Frozen calendars are carried into every output at
  baseline. The generator records theoretical and realized integer levels;
  a calendar with fewer than two achievable levels is excluded from Morris.
* **GW:** Use one Morris input for each positive-support ILR balance. For a
  gateway with `m` balances, the existing Configuration G formula maps an
  elementary percentile step of 0.6 to an ILR-coordinate displacement of
  `0.23 / sqrt(m)`. The inverse ILR mapping yields valid probability
  compositions and retains structural zeros exactly. Raw branch probabilities
  are never perturbed independently.
* **RN:** For each eligible resource, generate one paired intervention from
  amount 1 to 2 with all other quantities and all other model parameters at
  baseline. The maximum additions are `floor(0.20 * baseline total capacity)`;
  each individual intervention adds one, which is within the limit for these
  datasets. The Prosimos parser check verifies two interchangeable instances
  with the same calendar, cost, and pool assignment. RN effects are absolute
  and relative ACT, APT, and AWT changes against a shared baseline per
  simulation seed. They are not Morris indices.

At the smallest candidate design T16, all active calendars realized a
reduction. Calendar level diagnostics were:

| Dataset | RC eligible | RC adequate / coarse / frozen / no reduction | AC adequate / coarse / frozen / no reduction |
|---|---:|---:|---:|
| ACR | 557 | 550 / 7 / 4 / 0 | 1 / 0 / 0 / 0 |
| BPIC_2012 | 47 | 46 / 1 / 0 / 0 | 1 / 0 / 0 / 0 |
| BPIC_2017 | 105 | 105 / 0 / 0 / 0 | 1 / 0 / 0 / 0 |
| Sepsis | 25 | 25 / 0 / 0 / 0 | 1 / 0 / 0 / 0 |

“Adequate” means at least two distinct reduced integer sizes were realized
within that calendar's T16 Morris samples; “coarse” means one reduced size.
Frozen ACR calendars are structurally ineligible and are excluded from Morris.
At T=1 several calendars are coarse or show no reduction, so T16 is the
appropriate minimum candidate for interpreting calendar effects.

The `hierarchical_group_analysis_plan` dispatches RN to
`paired_capacity_intervention` and the other groups to
`conditional_individual_morris`. It marks RN scores as inapplicable to Morris
indices. The implementation establishes reusable design/result keys; actual
simulation, KPI aggregation, statistical comparison, and top-k evaluation are
not part of this generation-only step.

Morris generation manifests use schema version 2. A TRD reuse key includes the
active parameter IDs, excluded parameter IDs, and the eligibility-policy
version. Configuration filenames use the versioned form
`exp04-v2-{dataset}-{group-lowercase}-L{levels}-T{trajectories}-S{seed}-{scopehash}-{index}.json`.
This prevents outputs created with the earlier all-fixed-rows TRD scope from
being mistaken for the corrected design. The Prosimos model JSON itself is not
modified to carry experiment metadata.

Single-parameter AD and AC designs still use a valid two-configuration,
four-level Morris effect. Because the installed SALib grouped sampler fails
for a one-group problem, the generator projects the target-factor edge from a
two-factor trajectory and validates the resulting one-dimensional design.

## Reference and hierarchical designs

For a group with D eligible dimensions, one Morris trajectory requires D+1
configurations. Each individual input changes exactly once per trajectory.
The conditional interpretation is group-specific: parameters in other groups
are fixed to their source baseline, not sampled from their group-level
distributions.

The reference analysis executes all eligible Morris groups and the separate RN
intervention set. A hierarchical study can select top-k groups from group-level
results and reuse the corresponding reference outputs offline. This offline
filtering does not retroactively save the cost of generating the full
reference set. Computational savings arise only when the prospective
hierarchical workflow executes individual analyses for selected groups rather
than every group.

Do not treat global individual-parameter effects and conditional within-group
effects as identical estimands. Do not normalize Morris indices across groups
as if they had a common input scale or parameter count. Report within-group
rankings and effects; compare normalized ranks only as a distinct, explicitly
defined summary. RN must remain a separate paired-intervention result family.

## Configuration budget

Morris configuration counts per trajectory (D+1 for each group):

| Dataset | TRD | RC | GW | AD | AC | Total per trajectory |
|---|---:|---:|---:|---:|---:|---:|
| ACR | 453 | 558 | 19 | 2 | 2 | 1,034 |
| BPIC_2012 | 192 | 48 | 12 | 2 | 2 | 256 |
| BPIC_2017 | 433 | 106 | 13 | 2 | 2 | 556 |
| Sepsis | 56 | 26 | 25 | 2 | 2 | 111 |
| **All datasets** | **1,134** | **738** | **69** | **8** | **8** | **1,957** |

| Morris trajectories | Configurations, one sampling seed | Three sampling seeds |
|---:|---:|---:|
| T16 | 31,312 | 93,936 |
| T32 | 62,624 | 187,872 |
| T64 | 125,248 | 375,744 |
| T128 | 250,496 | 751,488 |

RN is independent of Morris T and sampling seed: ACR 562, BPIC_2012 48,
BPIC_2017 106, and Sepsis 26 configurations, for **742 total** (738
interventions plus four shared baselines). With K simulation seeds, there are
742 generated configurations and 742×K dataset/configuration/seed result
assignments; each baseline result is reused across interventions for that
dataset and seed.

These are configuration counts, not simulator job approvals. Runtime has not
been measured because no simulations were run. Scaling the previous source-JSON
estimate by the corrected configuration count gives approximately 0.62 GB of
raw JSON per Morris trajectory across datasets and groups. This implies about
9.9 GB per sampling seed at T16 and 79 GB at T128 before filesystem overhead or
compression; three seeds imply about 29.6 GB and 237 GB, respectively. These
are planning estimates, not measured storage. RN’s 742 JSON files remain
approximately 0.24 GB using the same source-size approximation.

The corrected ACR TRD design has 452 dimensions. Its float64 sample matrix
alone is approximately 0.024 GiB at T16 and 0.195 GiB at T128, before
temporary arrays, model copies, and serialization. Generate and validate
smaller designs first; do not materialize all candidate sizes at once. Step 3
stores the sample matrix once and generates each Prosimos configuration only
when its bounded execution batch is formed; it does not write all model JSONs
in advance.

## Validation and generation commands

Run the offline validation from the repository root in an environment with
`backend/requirements.txt` installed:

```powershell
python .\experiments\EXP04_individual_parameters\validate_generation.py
```

The validator checks registered JSON/BPMN fingerprints, parameter inventories,
unique identifiers, zero-fixed exclusions and exact baseline preservation,
T=1 design dimensions and steps, deterministic repeated design generation,
preservation of nonselected groups, family preservation, gateway composition
sums and structural zeros, calendar diagnostics, RN capacity constraints, and
Prosimos resource-profile expansion. It generates and checks de-duplicated
first, middle, and last T=1 configurations for each Morris group (52
representative configurations total, both rows for one-dimensional groups).
The full T=1 candidate count is 1,957 across the five Morris groups; the
validator does not materialize every Morris configuration. It builds T16 RC/AC
designs for realized-level diagnostics and generates all 742 RN configurations,
checking all 738 interventions with Prosimos' resource-profile parser.
Configurations are kept in memory and no simulator is called. Run all tests
and this validator with `scripts/no_simulation_guard` on `PYTHONPATH` and a
unique `SIMULATION_GUARD_MARKER`; a missing marker confirms that no simulator
call was attempted.

Example generation commands (outputs should be directed to an approved
experiment output directory):

```powershell
python .\experiments\EXP04_individual_parameters\generate_exp04.py morris --dataset ACR --group TRD --trajectories 16 --sampling-seed 100 --calendar-seed 100 --output outputs\EXP04\ACR\TRD\T16-S100
python .\experiments\EXP04_individual_parameters\generate_exp04.py rn --dataset ACR --simulation-seeds 11 23 --calendar-seed 100 --output outputs\EXP04\ACR\RN
```

The RN seed example only records future simulation seed assignments; the
generator itself does not execute simulations. Confirm model fingerprints and
the generation manifest before any separately approved simulation workflow.

## Evaluation and limitations

For each dataset and KPI (ACT, APT, AWT), report:

* the influential individual-parameter definition and threshold;
* recall and missed influential parameters relative to the comprehensive
  within-group reference;
* ranking stability across sampling seeds and sensitivity-index stability;
* selected groups and top-k;
* configuration count, simulation count, and measured runtime;
* dependence on dataset and KPI.

Choose any “influential” cutoff before examining the results and report
sensitivity to that cutoff. Compare RN interventions using paired absolute and
relative KPI differences, not Morris `mu*`, `sigma`, or normalized Morris
indices. With one intervention per resource, RN tests discrete capacity
decisions and does not estimate interactions among resources. Calendar
rounding produces tied realized values, and group-specific conditional effects
do not capture changes caused by jointly perturbing groups.

## Step 3 implementation: execution and recovery

The execution path is implemented but has **not** been run against Prosimos.
All Step 3 validation used mocked KPI results or generation-only checks with
the no-simulation guard enabled.

### Execution architecture

`backend/src/simulation_pipeline/individual_parameter_execution.py` is the
bounded execution API. The separate
`experiments/EXP04_individual_parameters/run_exp04.py` command runs one Morris
group or the RN intervention set. The generation-only
`generate_exp04.py` command remains non-simulating.

The runner reuses EXP03's `simulate_sample` adapter and the atomic,
integrity-checked `recovery_records` helpers (`digest`, `execute_or_reuse`,
`read_record`, and `atomic_json`). It requests ACT/APT/AWT and the Prosimos
completion summary; recovery validation rejects missing/non-finite KPI values,
wrong case counts, and invalid completion diagnostics.

Each analysis view stores its sample matrix/problem metadata, a SQLite map
from design row to configuration hash and simulation-record identities,
per-attempt events, and (when complete) KPI arrays ordered as
`configuration × replication × KPI`. Simulation records are stored separately
under content-addressed hashes. Their identity includes dataset/model
fingerprints, generated-configuration hash, Prosimos version, case count,
start time, simulation seed, replication, diagnostics/KPI contract, and
versioned generation/execution policies. The design row, group, and analysis
view ID are not part of simulation identity, so exactly identical compatible
model configurations can be reused across views; incompatible settings get a
different identity. Corrupt records are quarantined by the shared recovery
helper and rerun rather than treated as complete.

The runner converts and dispatches at most a configured bounded batch of
configurations (default: one per worker; maximum: two per worker). It does not
materialize all simulation JSON files. The Morris design matrix is persisted
once in compressed NPZ form; configurations and model copies are transient.
The map and records preserve enough information to reconstruct KPI arrays
deterministically without retaining Prosimos traces or task/resource/case
detail tables.

K1-to-K3 replication extension is supported through exact record identity:
matching seed/configuration/case/simulator records are reused, while new seeds
are simulated. Morris trajectory extension is opt-in via `--extend-from` and
is accepted only if the prior view is complete, the design matrix is an exact
trajectory prefix, design/model/settings match, simulation seeds are a prefix,
and regenerated configuration hashes match every source prefix row. The
installed SALib implementation was checked offline for BPIC_2012 AD: for each
approved sampling seed (100/200/300), T1→T16→T32→T64→T128 designs are exact
prefixes. The runtime still repeats the check for the specific source view.

For RN, each view maps one baseline and all individual interventions. Every
pair record is checked for equal model, simulator, case count, start time,
replication, seed, and KPI contract; `rn_pairs.json` points all interventions
to the shared baseline record for that replication. The same seed is a matched
seed assignment, not a guarantee Prosimos consumes identical random streams
after a resource intervention.

### Pilot preparation (not executed)

The BPIC_2012 engineering pilot is T1 for the five Morris groups plus all RN
interventions: TRD 192, RC 48, GW 12, AD 2, AC 2, and RN 48, for **304
configurations per replication**. It uses 100 cases, K1, sampling/calendar
seed 100, and simulation seed 1000. T1 is restricted to the explicit
`--engineering-smoke` mode and is not a scientific Morris design. From the
EXP04_Development repository root, the following commands are prepared for
later authorization; **do not run them as part of this Step 3 validation**:

```powershell
python .\experiments\EXP04_individual_parameters\run_exp04.py morris --dataset BPIC_2012 --group TRD --trajectories 1 --engineering-smoke --sampling-seed 100 --calendar-seed 100 --cases 100 --replications 1 --simulation-seed 1000 --workers 2 --batch-size 2 --store .\outputs\EXP04\BPIC_2012\pilot
python .\experiments\EXP04_individual_parameters\run_exp04.py morris --dataset BPIC_2012 --group RC --trajectories 1 --engineering-smoke --sampling-seed 100 --calendar-seed 100 --cases 100 --replications 1 --simulation-seed 1000 --workers 2 --batch-size 2 --store .\outputs\EXP04\BPIC_2012\pilot
python .\experiments\EXP04_individual_parameters\run_exp04.py morris --dataset BPIC_2012 --group GW --trajectories 1 --engineering-smoke --sampling-seed 100 --calendar-seed 100 --cases 100 --replications 1 --simulation-seed 1000 --workers 2 --batch-size 2 --store .\outputs\EXP04\BPIC_2012\pilot
python .\experiments\EXP04_individual_parameters\run_exp04.py morris --dataset BPIC_2012 --group AD --trajectories 1 --engineering-smoke --sampling-seed 100 --calendar-seed 100 --cases 100 --replications 1 --simulation-seed 1000 --workers 2 --batch-size 2 --store .\outputs\EXP04\BPIC_2012\pilot
python .\experiments\EXP04_individual_parameters\run_exp04.py morris --dataset BPIC_2012 --group AC --trajectories 1 --engineering-smoke --sampling-seed 100 --calendar-seed 100 --cases 100 --replications 1 --simulation-seed 1000 --workers 2 --batch-size 2 --store .\outputs\EXP04\BPIC_2012\pilot
python .\experiments\EXP04_individual_parameters\run_exp04.py rn --dataset BPIC_2012 --calendar-seed 100 --cases 100 --replications 1 --simulation-seed 1000 --workers 2 --batch-size 2 --store .\outputs\EXP04\BPIC_2012\pilot
```

Acceptance checks for a separately authorized pilot: all six views report
`complete`; configuration counts are 192/48/12/2/2/48; every requested
simulation record contains 100 generated cases and valid ACT/APT/AWT and
completion diagnostics; each RN intervention has a verified pair to the
shared baseline at seed 1000; design-order KPI arrays can be rebuilt; and
rerunning commands reuses intact records without repeating successful work.
The pilot tests engineering behavior only and cannot support sensitivity
conclusions.

### Step 3 validation and limits

The 10 new mocked execution tests cover on-demand sample ordering, bounded
parallel dispatch, atomic recovery/retry after interruption, K1-to-K3 record
reuse, exact Morris prefix acceptance and rejection, corrupted-record
quarantine, incompatible-case rejection, completion-diagnostic rejection,
deterministic KPI-array reconstruction, and RN shared-baseline pairing.
The complete backend unittest suite passed: 122 tests.
The Step 2 generation validator also passed for all four datasets: 1,957 T1
Morris candidates, 52 representative Morris configurations checked, and all
742 RN configurations generated (738 interventions parser-checked). The
no-simulation guard marker was absent for both validation commands. Runtime
and actual Prosimos process-memory use remain unmeasured because no
simulations were run. The portable memory metric is traced Python heap peak;
it does not include native allocations or provide process RSS.

The execution adapter is Prosimos-only, consistent with the current
standalone Configuration G execution path; BIMP was not adapted or tested.
It stores process KPI rows and completion summaries, not full event logs or
per-case/task/resource outputs. Increasing T and K creates a distinct
analysis-view manifest while exact compatible simulation records are reused
from the shared record store.

## Step 4 implementation: sensitivity indices and hierarchical evaluation

### Implementation

* `backend/src/simulation_pipeline/individual_parameter_reporting.py` reads
  completed EXP04 views, verifies their design order and provenance against
  sample maps and integrity-checked simulation records, computes Morris and RN
  results, and writes deterministic CSV/JSON reports. Invalid, missing, or
  incomplete views are listed in `missing_incompatible_results`; Morris
  parameters from a known incomplete view remain present with undefined
  statistics rather than being silently dropped.
* `experiments/EXP04_individual_parameters/analyze_exp04.py` is the offline
  command-line entry point. It imports the existing recovery reader but never
  invokes Prosimos.
* `backend/tests/test_exp04_reporting.py` tests the calculations and report
  pipeline using fabricated, integrity-shaped records only.

Run from the EXP04_Development root after simulation views have been
authorized and collected:

```powershell
python .\experiments\EXP04_individual_parameters\analyze_exp04.py --store .\outputs\EXP04\BPIC_2012 --output .\outputs\EXP04\BPIC_2012\analysis
```

Impact thresholds are deliberately not assigned universal defaults. Prepare a
pre-specified JSON mapping in each KPI's output units and pass it with
`--impact-thresholds .\impact_thresholds.json`, for example
`{"ACT": 2.0, "APT": 1.0, "AWT": 1.0}` only if those units and values are
scientifically justified. The decision-relevant impact measure is mean
absolute observed KPI change across the sampled Morris edge (step 0.6);
it is separate from `mu_star`. The same KPI-unit threshold is applied to RN's
paired absolute KPI changes. Without a threshold, coverage is explicitly
unclassified.

### Statistics and comparisons

For each persisted design edge, the signed effect is
`(KPI_after - KPI_before) / ((x_after - x_before) / (0.95 - 0.05))`.
The signed sampled-coordinate difference is checked to be `+/-0.6` and the
unit-interval denominator is therefore `+/-2/3`, matching SALib's four-level
Morris convention. Each trajectory changes each individual factor exactly
once. `mu`, `mu_star`, and sample `sigma` (`ddof=1`) are calculated over
trajectories using the mean KPI over independent simulation replications.
Per-replication estimates and signed effects are also retained. No output-range
normalization is applied to `mu_star`. The actual `input_delta` remains in
the signed-effect reports alongside `normalized_input_delta`; view metadata
and the analysis summary identify the reporting method.

Published commit `c936d30` divided by the sampled step 0.6 instead, making
its effects, indices, sigma and confidence limits 10/9 of corrected values
for the same KPI changes. Reanalysis needs no new simulations and must use a
new report directory. Raw KPI-step impacts and RN effects are unchanged.
Uniform scaling preserves mathematical rankings and relative tolerances, but
a fixed absolute near-tie tolerance may classify ties differently. Reporting
schema remains v2; `exp04-reporting-v2-normalized-morris` identifies this
analysis implementation and distinguishes it from earlier v2 reports.

The 95% percentile bootstrap resamples whole trajectories and, for K>1,
independent simulation replications. With K=1 it resamples trajectories only.
This bootstrap interval is not SALib's confidence-interval algorithm, even
though the elementary-effect normalization agrees with SALib.
For T=1, `sigma` and the bootstrap interval are undefined and are recorded as
such. Analysis rejects bad array shapes/order, non-finite KPIs, mismatched
model/settings/configuration hashes, and missing or corrupt simulation
records.

Morris rankings and raw indices remain conditional and group-specific.
Stability reports compare matched settings across sampling seeds, trajectory
sizes, and K1/K3 seed-prefix replications; they include top-1/3/5/10
agreement/overlap, Spearman correlation, tie-aware pairwise order agreement,
index changes, and CI widths. Convergence thresholds are optional CLI
settings. A convergence candidate is only marked when both configured
thresholds pass and the smaller design is an exact trajectory prefix of the
larger design; absent thresholds or unverified prefixes cannot be reported as
convergence.

RN remains a separate paired-intervention result family. Per-seed and mean
absolute KPI changes, relative percentages, direction, intervention ranking,
sign consistency, and t intervals (only with at least two independent seeds)
are reported. Relative change is undefined for a zero baseline KPI; absolute
change remains available. RN results are never assigned Morris indices or
combined with Morris `mu_star` rankings.

### Hierarchical evaluation and provenance

The public analyzer accepts an EXP03 recovery-job descriptor, not arbitrary
screening JSON. The source package, preflight, execution and recovery records
are checked and the original EXP03 analysis reconstructs indices offline.
The source package's validator hashes and scientific transformations must
match audited files; a manifest hash alone is insufficient. The simulator
adapter may be the audited original/EXP04 pair whose difference adds
completion diagnostics without changing simulation or KPI calculation.
Model fingerprints,
case count, start time, simulator/version, calendar seed and Configuration G
(including allocation seed) must match individual reference views. Dataset and
sampling seed must also match. Missing or incompatible evidence is not used.
The screening method, trajectory/design size, replication count and
simulation seeds may differ but are recorded and require scientific review.
Only one source job is imported per invocation. EXP01 and EXP02 adapters and
historical summary-only imports are unsupported.

For each compatible seed/KPI/reference setting, top-one through top-four
screening selections filter the exhaustive individual results offline.
Reports include retained/excluded eligible parameters, overall and
within-Morris-group influential-parameter coverage, missed parameters, and
RN intervention coverage separately. Across multiple KPIs, computational
savings use the union of selected groups and unique content-addressed
simulation identities, so shared Morris configurations and RN baselines are
not counted repeatedly. Screening overhead is counted once per screening view
across KPIs. Cross-experiment identity overlap is not verified: combined
costs and net savings are undefined, with an explicit upper bound instead.
Measured runtime is summed simulation-record runtime, not a wall-clock
prediction. Costs are incomplete when an RN reference is unavailable.

The raw group-level `mu_star` values are not compared as universal scales
across heterogeneous groups. The optional common practical KPI-impact
threshold is a separately defined decision criterion, not a replacement
sensitivity index. Use KPI- and dataset-specific thresholds only when KPI
units are commensurate and the cutoff is established before inspecting
individual results.

### Reports and synthetic validation

The analyzer writes paired CSV and JSON files for:

* `individual_sensitivity_indices` and `signed_elementary_effects`;
* `individual_rankings` and `rn_intervention_effects`;
* `ranking_stability` and `convergence`;
* `hierarchical_comparison` and `influential_parameter_coverage`;
* `computational_savings` and `missing_incompatible_results`;
* `analysis_summary`, which records analysis options and row counts.

Report schema v2 keeps scientific result fields in each report row and moves
view-wide provenance, including the complete parameter list, into the shared
`report_metadata.json` and `report_metadata.csv` registries. Rows reference
view metadata by `analysis_view_id`; screening provenance is referenced by the
source-manifest SHA-256. `read_exp04_json_report` rehydrates v2 JSON rows and
continues to read schema v1 reports. CSV consumers join on the same IDs and
read the registry's `metadata_json` column. The canonical CSV and JSON files
remain uncompressed; an optional compressed archive may be produced for
transfer, but is not a replacement for the canonical reports.

On the completed BPIC_2012 pilot, the original 22 report files total 46,974,001
bytes. The separate `outputs/EXP04/BPIC_2012/pilot/reports_storage_v2`
directory contains 24 files totaling 6,498,750 bytes, an 86.165% reduction.
The analysis took 1.531 seconds. All ten report JSON row sets rehydrated
identically to the originals after normalizing the Windows long-path prefix;
all retained CSV row values also matched. The original reports and recovery
records were not overwritten.

Planning estimates for the four-dataset report campaign are below. They assume
one simulation seed (K1), no screening-result rows, and three sampling seeds
where noted. The estimate scales signed-effect rows by active dimensions and
T, index/ranking rows by active dimensions, and RN rows by resource count,
extrapolating from the BPIC_2012 T1 files. It excludes recovery/configuration
storage and is not a measured full-campaign result; parameter-ID lengths,
K3, extra provenance, and hierarchical rows can change the totals.

| T | One sampling seed, K1 | Three sampling seeds, K1 |
|---:|---:|---:|
| 16 | 298.8 MB | 883.2 MB |
| 32 | 560.4 MB | 1,668.3 MB |
| 64 | 1,083.8 MB | 3,238.3 MB |
| 128 | 2,130.5 MB | 6,378.5 MB |

These are corrected, coarse decimal-MB estimates. They scale the five Morris
groups using all 1,937 active dimensions, not the 1,130 TRD dimensions alone.
RN is included once per distinct set of RN simulation seeds, not once per
Morris sampling seed. The two columns assume one and three independent Morris
sampling seeds respectively, but the same single RN simulation seed. Per-T
estimates represent separate reports; they do not imply that nested T views
can be combined without extra storage. See the standalone student guide for
the calculation and substantial exclusions.

Synthetic examples exercise a linear response with slope 2 in percentile
coordinates (`mu=mu_star=1.8`, `sigma=0`, bootstrap CI `[1.8,1.8]`),
an undefined T=1 interval, RN paired changes,
near/exact ties, source-setting mismatch rejection, bad RN-pair rejection,
deterministic report bytes, and unique-cost accounting across KPI unions.
One intentionally duplicated synthetic fixture yielded 12 exhaustive unique
simulation identities versus 8 selected individual identities plus 3
screening jobs (11 total); this tests de-duplication only and is not a
scientific saving estimate.

The EXP04_Development copy contains EXP01-03 code/configuration templates but
no completed group-level screening result manifests suitable for independent
provenance and setting verification. Therefore no real top-k selection,
influence coverage, scientific ranking, runtime saving, or convergence result
is produced at this step. The synthetic fixtures are not simulation evidence.

## Step 6A: diagnostic and packaging preparation

The Prosimos adapter now records an optional `parallel_join_diagnostics`
summary from Prosimos execution statistics. For each end-reaching case, the
check uses the BPMN graph's required parallel joins and recorded split arcs;
`verified` means those required joins fired and every checked split arc was
recorded. `incomplete` identifies a missing join or arc, and `unsupported`
means the graph cannot support a conservative check. The legacy
`parallel_branch_completion_verified` remains false and
`residual_tokens_available` remains false: the diagnostic does not inspect
Prosimos's final token state and therefore does not prove that no residual
tokens remain. Reaching an end event alone is not treated as proof of branch
completion. Existing pilot records are not rewritten; their earlier schema
does not contain this added diagnostic.

For loop-frequency review, retain per-case activity-execution counts from the
original event log and compare their distributions with counts from the
discovered model and Prosimos execution statistics. Map BPMN task IDs to log
activity labels, separate cases by process variant where possible, and
summarize the count distribution (including zero, one, repeated, upper
quantiles, and maximum) rather than flagging a high absolute count. Check
unusual counts against explicit BPMN cycles, gateway paths, the observed log
variants, and the per-case execution limit/warnings. A discrepancy is a
review signal, not a simulation failure; legitimate observed loops must be
retained. The current recovery output does not persist full per-case activity
frequencies, so this comparison requires an optional compact frequency
diagnostic in a future authorized run or a preserved event log, and should not
be inferred from aggregate execution-frequency warnings alone.

### Group-screening compatibility status

The development copy's `experiments/EXP01_independent_seeds/baseline_v1_manifest.json`
is a source-file hash inventory, not a completed run manifest: it does not
establish case counts, simulator version, start time, or run seeds. The main
checkout contains candidate Configuration G T20/K3 results for the four
EXP04 datasets. Their documented common settings are 3,000 cases, four
levels, Morris seed 100, simulation seeds 100/101/102, and medium magnitudes
(`trd_f=ad_f=rc_f=ac_f=0.2`, gateway step 0.23, resource quantity 0.2).
They also report allocation profiles 1, 7, 13, 29, 53, and 97. These are
candidate historical screening artifacts, not yet accepted EXP01-03
provenance documents.

| Dataset | Available model/screen evidence | Compatibility decision |
|---|---|---|
| ACR | The available local model pair matches the recorded workspace hashes, but the model manifest says this does not establish the exact pair used in every final historical run. | Do not accept screening until the historical model identity and run manifest are verified. |
| BPIC_2012 | The documented model hashes match the EXP04 model pair. The candidate screen is an independent-validation T20/K3 package; its settings omit the simulator version and start time, and raw simulation artifacts are not bundled in the analysis package. | Model identity is promising, but settings/provenance are insufficient for exact compatibility. |
| BPIC_2017 | The available local pair matches workspace hashes, but the manifest does not prove the historical final-run identity. Its provenance also warns that some copied Morris/ranking summaries are pre-final-calendar outputs and must not be used as corrected screening results. | Do not use the packaged aggregate screening output until corrected per-profile results and historical identity are verified. |
| Sepsis | The candidate model hashes match the EXP04 model pair; the available package identifies the historical model files and uses the corrected model-specific calendar implementation. Simulator version and start time are still absent from the settings. | Candidate for recovery of a complete run manifest; not yet accepted by the exact-settings gate. |

The EXP04 CLI requires `--cases`; without explicit replication arguments it
uses K1 and simulation seed 1000, with calendar seed 100. The current
scientific case count and replication/seed campaign have not been frozen.
The T1 engineering pilot's 100 cases therefore cannot reuse 3,000-case
screening simulations. The current EXP04 model start is
`2023-01-01T00:00:00+02:00`, and its pinned Prosimos version is 2.0.6; the
candidate screening settings do not record either value. EXP04 also fixes the
Configuration G resource-allocation seed to 7, whereas the candidate packages
list six allocation profiles; the provenance does not identify a single
profile as the exact counterpart. Morris T20 is not by itself disqualifying
for selecting groups, but the available screen's Morris seed 100 can only
support the EXP04 sampling-seed-100 comparison. Screening results cannot be
treated as exact-compatible until model hashes, case count, start time,
simulator/version, Configuration G/allocation profile, and screening/sample
seed provenance are resolved. The analyzer currently checks model hash, case
count, start, simulator/version, Configuration G, and Morris seed; it does
not require screening simulation seeds or replication count to equal the
individual reference. A screening manifest must record those values so their
role is explicit rather than assumed.

### Proposed Step 6B packaging and server validation

1. Freeze a checksummed campaign manifest with the scientific case count,
   replication seeds, sampling seeds and T sizes, calendar/allocation seeds,
   start timestamp, simulator version, model fingerprints, Configuration G
   settings, worker/batch limits, and storage budget.
2. Obtain or reconstruct source run manifests for any EXP01-03 screening
   results, then run the exact compatibility checks for all four datasets.
   Keep unresolved datasets marked pending; do not synthesize missing
   provenance or substitute the BPIC_2017 stale aggregate outputs.
3. Package only the approved EXP04 source, pinned lock file, model
   fingerprints, no-simulation tests, and checksummed configuration. On the
   server, verify Python/dependency versions, writable storage, worker limits,
   source/model hashes, and the configured no-simulation guard before any
   run.
4. Perform an offline preflight that reconstructs expected designs and job
   identities, checks bounded batch sizes and output paths, and verifies that
   report v2 metadata round-trips. Only after a separate run authorization
   should the engineering smoke test be repeated on the server; verify
   completion/recovery diagnostics and storage before seeking approval for
   scientific campaigns.
5. Preserve screening provenance and each dataset's outputs separately.
   Enable hierarchical evaluation only for datasets/settings with verified
   screening manifests. Do not start the full campaign while the scientific
   case/replication settings or screening provenance remain unresolved.

## Step 5 pilot history

The authorized BPIC_2012 engineering pilot was completed before this Step 6A
audit: 100 cases, K1, sampling seed 100, calendar seed 100, and simulation
seed 1000. It covered the five Morris groups and paired RN interventions,
with 304 configuration assignments, 302 unique configurations/results, and
one compatible shared-baseline reuse. The pilot is engineering validation
only; it does not establish scientific sensitivity or convergence. The
proposed T16 extension was not run and requires separate authorization.

## Step 6C EXP03 screening import

EXP01 stores preflight run manifests, plans and individual recovery records;
EXP02 wraps those jobs in paired gateway-included and gateway-excluded
variants. EXP03 stores hashed job manifests, preflight configuration and
design hashes, execution status and individual recovery records. Its
`compare_jobs.py` reconstructs Morris mu-star or Sobol total-order indices
and their bootstrap confidence half-widths from completed records. A source
package manifest alone does not establish that a completed run or its index
output is compatible. Previously packaged historical BPIC_2012 summaries omit
raw simulation artifacts and do not establish all required run-level settings.

The implemented EXP03 adapter revalidates completed source-format records and
reconstructs Morris mu-star or Sobol total-order indices, rankings and
bootstrap confidence half-widths. An isolated worker asserts that the
no-simulation guard is active and checks source hashes before and after the
read. The student guide explains the descriptor and command. Conditional
five-group evaluation marks GW as not screened, and top-k selection is
unresolved when an exact tie crosses the cutoff. Exact cross-experiment cost
overlap remains unverified. Representative synthetic source-format fixtures
do not establish compatibility of any real campaign; scientific integration
remains pending validation of completed runs.

The importer preserves the declared virtual-environment Python symlink rather
than resolving it to a base interpreter; the guarded reconstruction worker
verifies simulator dependencies at runtime. The package and source-manifest
paths remain resolved and their existing integrity checks are unchanged.
POSIX server validation and integration of real campaign results remain
pending. The separately prepared paired execution-equivalence validation is
described in `../EXP04_paired_validation.md`; no paired simulations have
been run by this correction.
