# EXP04 paired adapter validation harness

This add-on is isolated from EXP01–03 code. It prepares
deterministic test configurations offline and, only after explicit authorization,
runs each input once through the published EXP03 Configuration G Prosimos adapter
and once through the EXP04 adapter in separate Python processes.

## What is compared

The EXP03 worker calls its real `simulate_sample`; the EXP04 worker calls
`_default_simulation_executor`, which calls its `simulate_sample`. Both use
their real `ProsimosSimulator.simulate`. They receive the same BPMN bytes,
configuration data, requested case count, seed, start, Python executable,
installed packages, working directory, locale/environment and temporary-output
directory. The harness verifies that the wrappers write byte-identical actual
configuration files before comparing results. The intentional differences are
the selected package's `backend` import path and its per-sample entry point.
Each worker verifies adapter provenance and input hashes before execution;
the parent verifies the same hashes afterwards.

The result JSON retains raw process rows, case rows, completion summaries,
warnings and errors from both adapters. It compares process-level ACT (average
cycle time), APT (average processing time), and AWT (average waiting time), plus
fields common to both completion summaries. The check enables the existing
per-case diagnostic capture on both adapters and compares ACT, APT and AWT
for every case, in addition to case identifiers and timestamps. Diagnostic
files and their checksums are retained outside the package. Diagnostic capture
occurs after the simulator run and does not add simulation invocations.
Residual-token state is not measured
or verified; the EXP04 parallel-join diagnostic's `residual_tokens_checked:
false` is not evidence that no residual tokens exist. Missing or invalid
per-case diagnostic data causes the comparison to fail rather than pass.

## Offline deterministic preparation

Run from the standalone package root using an environment that satisfies its
lockfile. Outputs must be outside this package:

```powershell
$pkg = (Get-Location).Path
python .\scripts\exp04_paired_validation.py prepare `
  --package-root $pkg `
  --output 'C:\validation\EXP04\prepared' `
  --dataset ACR --cases 100 `
  --simulation-seed 100 --sampling-seed 100 --calendar-seed 100 `
  --start '2023-01-01T00:00:00+02:00'
```

On Linux, using the verified EXP04 environment:

```bash
export EXP04_PACKAGE="$HOME/EXP04_Standalone"
export EXP04_PYTHON="$HOME/venvs/exp04/bin/python"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$EXP04_PACKAGE/scripts/no_simulation_guard:$EXP04_PACKAGE/backend"
export SIMULATION_GUARD_MARKER="$HOME/exp04-paired-prepare.marker"
test ! -e "$SIMULATION_GUARD_MARKER" || { echo "Existing marker: STOP"; exit 1; }
"$EXP04_PYTHON" -B "$EXP04_PACKAGE/scripts/exp04_paired_validation.py" prepare \
  --package-root "$EXP04_PACKAGE" --output "$HOME/exp04-paired/prepared" \
  --dataset ACR --cases 100 --simulation-seed 100 --sampling-seed 100 \
  --calendar-seed 100 --start '2023-01-01T00:00:00+02:00'
test ! -e "$SIMULATION_GUARD_MARKER" || { echo "Simulation attempted: STOP"; exit 1; }
```

Preparation uses the committed EXP04 model loader, parameter extractor,
`build_individual_morris_design` and
`generate_individual_morris_configuration` APIs for TRD, AD, RC, AC and GW,
and `iter_resource_number_intervention_configurations` for RN. It does not
reimplement or alter the Configuration G transformations. It creates seven
configurations: the exact source baseline JSON and one deterministic changed
representative for each of TRD, AD, RC, AC, GW and RN. The selected GW config
must actually perturb a gateway with at least three positive-probability
branches. ACR is used because BPIC_2012 has only two-branch gateways.
The T=1 Morris row is only a deterministic configuration-construction device,
not a scientific Morris design. The common BPMN bytes and baseline JSON bytes
are copied unchanged into the external preparation directory. A manifest hashes
all model/config inputs and records counts, seeds, calendar seed and start.

The requested pilot scope is one dataset, seven configurations, one simulation
seed (100), one call per adapter/configuration, and 100 requested cases per call.
That is 7 paired comparisons, 14 simulation invocations, and 1,400 requested
case executions total. Preparation alone executes zero simulations. To change
cases or seeds, prepare a new, empty output directory; do not overwrite evidence.

## Source, package and dependency policy

The harness pins the EXP03 source to commit
`9ec6516930eef2eb96448707a7721d325afa8e15` and the EXP04 package provenance to
`c936d30624ecb8a660dc8da05d56faf021b7453a`. EXP03's checked adapter, base
adapter and compatibility modules must match their published SHA-256 values.
The corrected EXP04 package inventory and all fingerprints are checked, and
the required unchanged generator, analysis, execution, adapter, model-manifest
and lockfile hashes are checked against the published base. The updated package
manifest hash is recorded separately from the published base hash. Source
package paths are read-only; modified pinned files fail preflight.

Both workers use the same Python executable and actual runtime versions. Before
running, the harness checks every installed distribution against the published
EXP04 lock and additionally records Prosimos, NumPy and pandas in each worker
result. The
published lockfiles are not byte-identical: EXP03 pins docutils 0.23, idna 3.20,
lazy-object-proxy 1.13.0 and SQLAlchemy 2.1.9; EXP04 pins respectively 0.23.1,
3.21, 1.13.1 and 2.1.10. These exact four differences are disclosed and
allowlisted; any additional lock difference or runtime drift aborts preflight.
Both adapters still run in the same actual interpreter/environment, satisfying
the paired comparison's environment equality. If the reviewed allowlist changes,
update this harness only after a separate compatibility review.

## Live comparison (not authorized by this document)

Do **not** run this command without separate written approval from the
responsible researcher/supervisor. The approval reference is an audit label, not
an authorization check performed by this script. The command intentionally
requires both an opt-in and a reference:

```powershell
# Only after receiving written approval, use a fresh shell without the test guard.
Remove-Item Env:SIMULATION_GUARD_MARKER -ErrorAction SilentlyContinue
$env:PYTHONPATH = ''
$pkg = 'C:\path\to\EXP04_Standalone'
$exp03 = 'C:\read-only\published-EXP03-source-at-9ec6516'
python "$pkg\scripts\exp04_paired_validation.py" compare `
  --package-root $pkg --source-root $exp03 `
  --prepared 'C:\validation\EXP04\prepared' `
  --output 'C:\validation\EXP04\results' `
  --allow-simulation --approval-reference 'WRITTEN-APPROVAL-ID' `
  --accept-known-lock-difference
```

Linux equivalent, **only after written approval**, using a separate clean
checkout at the stated EXP03 commit:

```bash
unset SIMULATION_GUARD_MARKER PYTHONPATH
export EXP03_SOURCE="$HOME/published-exp03-9ec6516"
"$EXP04_PYTHON" -B "$EXP04_PACKAGE/scripts/exp04_paired_validation.py" compare \
  --package-root "$EXP04_PACKAGE" --source-root "$EXP03_SOURCE" \
  --prepared "$HOME/exp04-paired/prepared" \
  --output "$HOME/exp04-paired/results" \
  --allow-simulation --approval-reference 'WRITTEN-APPROVAL-ID' \
  --accept-known-lock-difference
```

The source must be a Git checkout at `9ec6516` with a clean `backend`; use a
separate checkout rather than switching or modifying an ongoing campaign.
Keep the source checkout read-only. The result directory is created outside the
package and will refuse overwrite. The harness does not install dependencies,
modify source files, generate simulator outputs in the package, or run when the
approval flags are absent.

## Acceptance criteria and limits

A pair is accepted only when inputs and run settings are hash-identical,
neither adapter errors, ACT/APT/AWT are present and numerically equal
(`rel_tol=1e-12`, `abs_tol=1e-9`), warnings match, common completion-summary
fields match, and both sides return the requested number of completed cases
with matching case IDs, timestamps and per-case ACT/APT/AWT. EXP04's parallel-join diagnostic
must be present and report either `not_applicable`, or `verified` with the
requested checked-case count; unsupported, incomplete or missing diagnostics
fail acceptance. Residual tokens remain outside the test's evidence.

This is a bounded adapter-parity check, not a scientific campaign, proof of
identical results for every seed/configuration, or validation of unsupported
per-case metrics. It does not repair failed simulations or compare ranks.
It exercises the per-sample execution wrappers and adapters, not the complete
EXP03 campaign scheduler or EXP04 recovery/parallel-dispatch machinery.
Those are addressed by separate guarded recovery tests and do not become
proven equivalent by this check.

## Guarded no-simulation tests

From the package root, use the project's no-simulation guard in `PYTHONPATH`
before the backend and set a fresh marker path outside the package. Run:

```powershell
$env:PYTHONPATH = "$((Get-Location).Path)\scripts\no_simulation_guard;$((Get-Location).Path)\backend"
$env:SIMULATION_GUARD_MARKER = 'C:\validation\EXP04\paired-no-simulation.marker'
$env:PYTHONNOUSERSITE = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
python -m unittest backend.tests.test_exp04_paired_validation -v
if (Test-Path $env:SIMULATION_GUARD_MARKER) { throw 'Simulation guard was triggered' }
```

No live simulations are executed by this test module.
