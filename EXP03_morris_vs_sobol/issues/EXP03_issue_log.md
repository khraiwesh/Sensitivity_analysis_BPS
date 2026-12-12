# EXP03 Sobol – server validation issue log

Package: `khraiwesh/Sensitivity_analysis_BPS`, branch `configuration-g-standalone-v1.1`, commit `9ec6516`
Server: LRZ VM `<host>` (Ubuntu 22.04, 4 CPUs, 17 GiB RAM, CPython 3.11.18)
Prepared by: Loran Pllana, 11 December 2026

No package file was modified on the server. ISSUE-1 and ISSUE-2 were handled without changing the code under test; ISSUE-3 needs a code change.

## ISSUE-1: Intermittent failure of one backend test (timing race in the test)

**Test:** `backend/tests/test_prosimos_calendar_compat.py::test_guard_is_installed_in_loky_workers_before_simulation`
**Observed:** failed once on the server (`AssertionError: 1 != 2`, line 281); the other 101 of 102 backend tests passed.

**Cause:** the test submits 2 short tasks to a 2-worker loky pool and first asserts that they ran in 2 different worker processes. Whether the second worker receives a task depends on timing; one worker can finish both tasks before the second has started. When that happens, the test stops at this assertion and never reaches the checks it is meant to perform (calendar guard installed in the worker, correct intervals, sentinel error).

**Evidence that the guarded behaviour itself works:**
- Reproduced on a separate Linux machine: 1 failure in 5 reruns of the unchanged test.
- On the server: 5 of 5 reruns passed.
- Direct check on the server with 8 tasks on 2 loky workers: 2 worker PIDs, every task ran outside the parent process, guard installed in every worker, intervals correct, sentinel error seen, no simulation-guard marker.
- Log: `stage1_bpic2012_n4/logs/05_flaky_test_diagnosis.txt`

**Suggested fix (in the patch):** remove the requirement of two distinct worker PIDs. The loop that follows already asserts, for every result, that it ran outside the parent process and that the guard was installed. With the patch, the test passed 20 of 20 runs.

## ISSUE-2: EXP03 launcher has Windows line endings and cannot run on Linux

**File:** `experiments/EXP03_morris_vs_sobol/lrz_job.sh`
**Observed:** bash stopped immediately with `$'\r': command not found` and `set: pipefail: invalid option name`. No simulation started and no execution record was written. Log: `stage1_bpic2012_n4/logs/07_simulate_with_attempt1_crlf_failed.txt`

**Cause:** the file is committed with CRLF line endings (`git ls-files --eol`: `i/crlf`). The launchers of EXP01, EXP02 and `scripts/` are LF and are not affected. `.gitattributes` sets `* -text`, so git keeps the bytes exactly as committed. Python files also use CRLF but Python tolerates it; bash does not.

**Workaround used:** an LF copy outside the package (`tr -d '\r'`), otherwise byte-identical in content. SHA-256 of the original and the copy are in `logs/09_launcher_lf_copy.txt` (original `b378299c46b85310bde14b655741400acbfee3bc8805cd8a9a144c8e18bcaa28`, LF copy `601897085720f20c10aecef0bb8d61017e4a965c3afc57f4a3c73657205d7315`). Editing the file inside the package was avoided because it is listed in `package_manifest.json`; changing it would fail the package check and invalidate the preflights.

**Suggested fix (in the patch):** commit the launcher with LF line endings and update its size and hash in `package_manifest.json`.

## ISSUE-3: Sepsis cannot be run at commit 9ec6516

**Observed (found 11 December 2026 while preparing the approved Sepsis N16 run):** `prepare_jobs.py` stops with `KeyError: 'Sepsis'` for any plan that includes Sepsis, including the package's own `sobol_four_datasets_n32.template.json`.

**Cause:** `load_models()` in `experiments/EXP01_independent_seeds/experiment_common.py` accepts only datasets listed in `experiments/EXP01_independent_seeds/model_fingerprints.json`. That file lists ACR, BPIC_2017 and BPIC_2012, but not Sepsis (the models README describes Sepsis as "Configuration G validation, not part of the EXP01 fingerprint set"). The Sepsis model files themselves are present, and their hashes are recorded in `models/model_manifest.json`.

**Impact:** ACR, BPIC 2012 and BPIC 2017 are unaffected. Sepsis can only be run after a code change, which means a new commit.

**Suggested fix (in the patch):** add a Sepsis entry to `model_fingerprints.json`, using the hashes already in `models/model_manifest.json` (BPMN `96a30c79…`, JSON `24b3a29d…`), and update that file's entry in `package_manifest.json`. With the patch, the Sepsis N16 jobs pass preparation, both preflights and the matched-pair check (128 / 112 / 112, gateway baseline exact), and the four-dataset N32 template prepares all 24 jobs.

## ISSUE-4 (EXP04 package, Linux): EXP03-screening import runs the wrong Python

**Package:** `configuration-g-exp04-standalone` @ `c936d30`, `backend/src/simulation_pipeline/exp03_screening_import.py`
**Observed:** with `EXP03_SOURCE_PACKAGE` set, `test_exp04_exp03_import` fails 3 subtests with `EXP03 source validation failed: ... ModuleNotFoundError: No module named 'prosimos'`.

**Cause:** `_source_path()` calls `Path.resolve()` on `source_python`. On Linux, a virtual environment's `bin/python` is a symlink to the base interpreter, so `resolve()` returns the base interpreter outside the environment, which does not have the pinned packages. Windows venvs contain a real `python.exe`, so the problem does not appear there.

**Evidence:** after replacing the venv's `python3.11` symlink with a real copy of the interpreter, the integration test passes (1 test, 204 s, no simulation attempted).

**Workaround without code change:** set `source_python` to a small wrapper script (`#!/bin/sh` and `exec /path/to/venv/bin/python "$@"`). `resolve()` keeps the wrapper, and it runs the environment's Python (verified).

**Suggested fix:** do not resolve symlinks for the interpreter path (use `Path.absolute()`), and check the interpreter by running it instead.

**Impact:** only the later hierarchical evaluation (importing EXP03 screening results). The EXP04 pilot and EXP04 runs are unaffected. On the server the integration test was skipped, as the guide allows when no EXP03 source is set.

## About the patch (`EXP03_suggested_fixes.patch`)

- Fixes all three issues. Changes 4 files: the test, the launcher, `model_fingerprints.json`, and the three matching entries in `package_manifest.json` (all other manifest entries and the file formatting are unchanged).
- Applies cleanly to commit `9ec6516` (`git apply --check`). After applying it, the package check passes with the new manifest hash `ebdb75b976f692888575e17311cabf4eb9b8564dfc4b30a9e495103203ea1e05`. Guarded offline tests: EXP01 OK, EXP02 OK, EXP03 OK (5 skipped), backend OK.
- None of the changes touches simulation, transformation or sensitivity-analysis code.

**When to apply it:** applying the patch changes the package fingerprint. Sample-size extensions and the Morris–Sobol comparison require the same code version across all linked jobs (`prepare_extension.py` rejects a source, environment or worker-count difference). Because Sepsis requires a code change anyway, the cleanest option is to release one new commit with all three fixes now and use it for the whole remaining EXP03 campaign (Sobol and Morris). The completed BPIC 2012 runs take about 10 minutes to repeat under the new commit, and repeating them gives a direct check that the KPI outputs are identical.
