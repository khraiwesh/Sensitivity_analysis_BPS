# EXP04 server handover -- preparation only

## Status and scope

No new simulations or scientific campaign are authorized by this package.
Obtain the supervisor's separate approval before executing any simulation.
Loran completed a Linux pilot using published commit `c936d30`; this corrected
revision has not yet been validated on Linux. Confirm permission to copy
the models to the intended server; their presence here does not establish
redistribution rights. Do not copy this package into an EXP01--03 installation.

For this correction, keep the published `c936d30` package and its outputs
unchanged. Copy the complete corrected `EXP04_Standalone` into a separate
directory, then perform the guarded checks below against that directory.
Keep the corrected pilot reanalysis and other results outside the package.
Record the corrected manifest hash and dependency check; do not start a new
simulation merely to update reports. After offline checks, validate the
POSIX symlink test and EXP03 import on Linux, and request approval for the
bounded paired comparison. Report any failure before proceeding to T16.

EXP04 varies individual TRD, RC, GW, AD and AC parameters in separate,
conditional Morris designs, with all other groups at baseline. Positive fixed
TRD durations are eligible; zero fixed durations remain at baseline. RN is a
separate paired resource-capacity intervention and must not be mixed into a
Morris mu-star ranking. See `experiments/EXP04_individual_parameters/protocol.md`
for the design and definitions.

## Install and offline preflight on Linux

Run from the package directory, with a Python 3.11 environment **outside** the
package. The pinned Windows-tested lock has not yet been verified on Linux;
do not silently change versions to fix installation. Stop and report failures.
The standalone lock matches the verified EXP04 development environment; its
docutils, idna, lazy-object-proxy and SQLAlchemy pins differ from the earlier
development lock. This does not change EXP01--03 environments.

```bash
export EXP04_PACKAGE="$HOME/EXP04_Standalone"
python3.11 -m venv "$HOME/venvs/exp04"
export EXP04_PYTHON="$HOME/venvs/exp04/bin/python"
"$EXP04_PYTHON" -m pip install -r "$EXP04_PACKAGE/backend/requirements-lock.txt"
"$EXP04_PYTHON" -m pip check
cd "$EXP04_PACKAGE"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$EXP04_PACKAGE/scripts/no_simulation_guard:$EXP04_PACKAGE/backend"
export SIMULATION_GUARD_MARKER="$HOME/exp04_preflight_simulation_attempt.txt"
test ! -e "$SIMULATION_GUARD_MARKER" || { echo "Existing marker: investigate"; exit 1; }
"$EXP04_PYTHON" -B scripts/verify_package.py --check-dependencies
"$EXP04_PYTHON" -B experiments/EXP04_individual_parameters/validate_generation.py > "$HOME/exp04-generation-preflight.json"
"$EXP04_PYTHON" -B -m unittest discover -s backend/tests -p 'test_exp04*.py'
"$EXP04_PYTHON" -B -m unittest discover -s backend/tests -p 'test_completion_diagnostics.py'
test ! -e "$SIMULATION_GUARD_MARKER" || { echo "Simulator attempted: STOP"; exit 1; }
```

Keep the marker absent, record output and fingerprints, and stop if any check
fails. `verify_package.py` rejects unexpected files; keep environments,
outputs and generated files outside the package. Model fingerprints are also
checked by `load_dataset` during generation. The `model_manifest.json` lists
CallCenter, but that model is intentionally not included or supported here.
Without `EXP03_SOURCE_PACKAGE`, the EXP03 source-format integration test is
explicitly skipped; the remaining offline tests still run. To include it, set
`EXP03_SOURCE_PACKAGE` to the root of an available, unmodified compatible EXP03
source package before running the first unittest command. The fixture copies
source files into a temporary directory and does not require campaign results.
Check the unittest summary for unexpected skips and record them.

## Bounded proposed server pilot

Only after explicit approval, unset the guard and run:

```bash
unset SIMULATION_GUARD_MARKER PYTHONPATH
export EXP04_STORE="$HOME/exp04-results/bpic2012-server-pilot"
bash scripts/server_pilot.sh --execute-approved
```

T1/K1, 100 cases, sampling/calendar/simulation seeds 100, workers 2, batch
size 2. Expected assignments: TRD 192, RC 48, GW 12, AD 2, AC 2, RN 48,
total 304; RN includes 47 interventions and one shared baseline. Assignments
are not unique executions. Record completed, reused and unique simulation
counts from logs and recovery records. The earlier Windows pilot had 302
unique runs at simulation seed 1000, not this server seed.

For SLURM, copy `scripts/server_pilot.slurm` outside the package and adapt its
resource limits to local policy. With supervisor approval set `EXP04_PACKAGE`,
`EXP04_PYTHON`, `EXP04_STORE` and `EXP04_APPROVED=yes`, then submit with
`sbatch`. Its 8 GB/4 hour limits are placeholders, not measurements.

Record wall time from SLURM and each `.time.log`, and storage with
`du -sb "$EXP04_STORE"`. `/usr/bin/time -v` max RSS is not the simultaneous
combined process-tree peak. On SLURM obtain job and step peak memory with
`sacct -j "$SLURM_JOB_ID" --format=JobID,Elapsed,MaxRSS,MaxVMSize`; ask the
administrator whether this accounts for all workers. Prefer a site-approved
cgroup peak or process-tree sampling; report unavailable metrics honestly.

Before acceptance inspect every completed record under `records`: checksums,
requested/generated/end-reaching cases (100), zero cases not reaching end,
ACT/APT/AWT and KPI case counts, warnings, and `parallel_join_diagnostics`.
For BPIC_2012 require status `verified` and `checked_cases=100`; stop on
missing, incomplete or unsupported diagnostics. This checks recorded required
joins and split arcs for end-reaching cases, **not** absence of residual tokens,
correct loop multiplicity or all semantics of unsupported graph structures.
The earlier Windows v1 pilot records do not contain this diagnostic; Loran's
published-version Linux pilot does. Record all gateway and
frequency warnings; compare loop counts against the original event logs and
model before treating repetitions as failures.

Rerun the exact pilot command once after completion to test recovery: all
compatible records should be reused, no new simulations should be needed.
Each attempt has a separate log/report directory. Do not delete records, view
manifests, SQLite sample maps or attempts. Stop on errors, unexpected execution,
corruption, case loss, missing diagnostics, or a resource overrun.

## Proposed scientific configuration -- not authorized

`configs/scientific_proposal.json` documents 3,000 cases, initial T16,
candidate T32/T64/T128, sampling seeds 100/200/300, calendar seed 100, medium
Configuration G, allocation seed 7, and initially simulation seed 100 (K1).
K3 uses seeds 100, 101, 102. ACT/APT/AWT are retained. The start timestamp is
`2023-01-01T00:00:00+02:00`. These align with the cited EXP01--03 *templates*
where specified; actual completed-run settings still require verification.
EXP01 templates also explore calendar seeds 200/300, whereas this proposal
fixes 100. A screening run with a different calendar seed can change calendar
masks and is not interchangeable. Pilot 100 cases and seed 1000 differ from
the proposed 3,000-case campaign and cannot provide scientific screening.

After authorization, invoke `run_exp04.py morris` separately for each
dataset/group/sampling seed, passing `--cases 3000 --trajectories 16
--sampling-seed SEED --calendar-seed 100 --replications 1 --simulation-seed 100
--workers 2 --batch-size 2 --store STORE`. Invoke `run_exp04.py rn` once per
dataset and simulation-seed set, not once per Morris sampling seed. The JSON
templates document settings; the CLI does not consume them automatically.

To resume, repeat the exact command and store. For K3 use the same store and
`--replications 3 --simulation-seed 100`; preserve 100/101/102. For a Morris
T extension specify the prior returned `analysis_view` path with
`--extend-from VIEW` and the new `--trajectories`; the implementation checks
the actual design/configuration prefix and refuses incompatible extensions.
Do not assume arbitrary T values or different seeds form a valid prefix.
Keep old views and records. Run `analyze_exp04.py --store STORE --output
NEW_REPORT_DIRECTORY` offline for reports; repeated analysis must not simulate.
Exhaustive individual Morris and RN analysis does not require
`--screening-results`; without compatible screening, hierarchical evaluation
is reported as pending.

The corrected offline analysis uses the SALib unit-interval elementary-effect
denominator: the actual sampled percentile step is 0.6, but the signed
analysis denominator is `0.6 / (0.95 - 0.05) = 2/3`. Earlier `c936d30`
reports used 0.6 and reported effects and Morris indices 10/9 as large.
Rerun analysis into a **new** report directory; never overwrite the original
reports. No simulations are needed for reanalysis. The reports retain
`input_delta`, add `normalized_input_delta`, and record reporting method
`exp04-reporting-v2-normalized-morris`. Relative rankings are unchanged by
uniform rescaling, although a fixed absolute near-tie tolerance can produce
different classifications.

The correction changes analysis output and the package fingerprint, not the
execution or design identity. Published v2 pilot records were successfully
reanalyzed offline; keep the original records and reports and verify recovery
on the server before resuming. Do not mix the corrected and old reports
without recording their analysis versions.

The standalone execution identity is `exp04-bounded-execution-v2-join-diagnostics`.
It intentionally does not reuse older v1 EXP04 recovery records, including the
Windows pilot. Keep those records with their original development environment.
The isolated adapter and its identity do not alter EXP01--03 installations.
The development workspace also contains an EXP04-modified adapter: do not run
EXP01--03 from that workspace or replace files in existing student packages.

## Importing EXP03 screening

Only completed EXP03 recovery jobs using the audited source version are
supported; EXP01, EXP02 and historical summary-only exports are not. Keep the
original EXP03 package, its recorded `package_manifest.json`, environment,
job manifest, preflight, execution and recovery records together and unchanged.
Import only after the source job has stopped and no process is modifying it;
the read-only importer does not lock the source.
The source Python must contain the versions recorded by the job and be able to
run the EXP04 no-simulation guard. Do not copy EXP04 files into the source
package or edit its manifest to force acceptance.
Specify the virtual environment's interpreter path itself, for example
`/path/to/exp03-venv/bin/python`, even when it is a symlink. Do not replace it
with its resolved base-interpreter path. The corrected importer preserves this
path and checks it by executing the guarded worker. Its POSIX symlink
regression and actual EXP03 import must still be validated on Loran's server.

Copy `configs/exp03_screening_import.example.json` outside the source package
and replace all placeholders with the actual absolute paths and job ID. Then:

```bash
"$EXP04_PYTHON" -B experiments/EXP04_individual_parameters/analyze_exp04.py \
  --store /path/to/exp04-store --output /path/to/new-reports \
  --screening-results /path/to/exp03-import.json
```

The importer revalidates the completed run and reconstructs Morris mu-star or
Sobol total-order indices and bootstrap confidence half-widths offline; it
does not execute simulations. Inspect `missing_incompatible_results` and
screening provenance in the reports. A source may validate yet have no
compatible EXP04 reference view; no hierarchy is produced in that case.
Only one EXP03 job is imported per invocation; use separate report directories
for different jobs. Existing rankings are recomputed from verified indices,
not copied from an unverified ranking file.

Dataset, model hashes, case count, simulator/version, start time, Configuration
G (including allocation seed), calendar seed and screening/individual
sampling seed must match. Scientific transformation source files must match.
The simulator adapter must match or be the audited original/EXP04 pair,
which differs by added completion diagnostics. The source validator version
must be audited. The screening method, number of trajectories, simulation seeds and
replication count may differ and are recorded; review their consequences
before comparing results. KPI names and completion diagnostics must satisfy
the importer contract. A five-group run is explicitly conditional on excluding
GW; exact ties across a top-k boundary are unresolved. RN coverage is
separate. Screening costs are counted once across KPIs, but overlap with EXP04
executions is unverified, so exact combined savings remain undefined.

No historical result has yet been established compatible end-to-end. Validate
real completed campaign results and obtain scientific approval before using
hierarchical results for claims.

## Paired execution-equivalence validation

The separately documented paired check in
`experiments/EXP04_paired_validation.md`
is preparation only. Run it only after explicit approval and only with a
verified original Configuration G package and a single identical dependency
environment. Record its full output before deciding whether EXP04 is ready for
T16. It does not modify EXP01--03 or establish equivalence until executed.

## Corrected computational budget and report storage

There are 1,937 Morris dimensions (TRD 1,130; RC 734; GW 65; AD 4; AC 4),
20 designs, and therefore 1,957 assignments per trajectory per sampling seed.
RN has 738 interventions plus four baselines per simulation seed.

| T | Morris assignments, 3 sampling seeds | RN, K1 | Total K1 | Total K3 |
|---:|---:|---:|---:|---:|
| 16 | 93,936 | 742 | 94,678 | 284,034 |
| 32 | 187,872 | 742 | 188,614 | 565,842 |
| 64 | 375,744 | 742 | 376,486 | 1,129,458 |
| 128 | 751,488 | 742 | 752,230 | 2,256,690 |

These are cumulative assignment/replication counts before compatible
deduplication and recovery reuse, not measured unique simulation counts.
They exclude group-level screening and any extra designs. Never multiply RN by
the number of Morris sampling seeds unless separate RN seed sets are used.

Measured BPIC_2012 T1/K1 reports: 46,974,001 original bytes and 6,498,750
optimized bytes including sidecars. Projected optimized CSV+JSON for the four
datasets, three Morris seeds and one RN seed: T16 883.2 MB, T32 1,668.3 MB,
T64 3,238.3 MB, T128 6,378.5 MB (decimal MB). Approximation: signed effects
2,119,290 bytes times T, plus indices 2,397,545 and rankings 1,530,707, all
scaled by `1937/251` and three Morris seeds; RN 410,752 bytes scaled by
`738/47` only once; approximate other overhead 40,456 bytes times 20.
One-Morris-seed projections are 298.8, 560.4, 1,083.8 and 2,130.5 MB with
overhead times eight. This is a rough T1 extrapolation, not a measured campaign.
It excludes K3, recovery records, model differences, screening/hierarchical
reports, ranking comparisons and larger metadata. Do not use it as a storage
quota; measure the server pilot and reserve substantial headroom.

## When to stop

Stop and contact the supervisor if preflight, hashes, dependency installation,
design-prefix checks, case completion, parallel-join diagnostics, recovery,
storage or memory checks fail; if warnings change unexpectedly; or if evidence
for screening compatibility is incomplete. Do not improvise model changes,
dependency upgrades, new simulations, campaign extensions or publication claims.
