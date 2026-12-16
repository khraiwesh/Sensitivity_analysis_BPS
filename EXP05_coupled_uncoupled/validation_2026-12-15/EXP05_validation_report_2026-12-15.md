# Offline Linux validation report — EXP05

- Package name and archive SHA-256: `EXP05_Linux_Validation.zip` (277,586 bytes) from branch `exp07-coma-validation`, commit 6dc7527e67f45bd789f82867e2af80feb13aba9a; SHA-256 `67aed3d9cae62c9592364d5a281c5a308af86d8ea189d7cb73a2ca39ec6d72bf`. No separate reference hash was supplied with the email, so this hash is of the file on GitHub; please confirm it is the intended archive.
- Validator and date: Loran Pllana, 2026-12-15 (run 22:14:36–22:15:59 UTC; a first attempt at 22:05 stopped before any check because `unzip` is missing, see deviation 2).
- Host, operating system, CPU architecture and Python version: LRZ VM `<host>`, Ubuntu 22.04, Linux 5.15.0-25-generic, x86_64, 4 vCPUs (Intel Xeon Silver 4316 @ 2.30 GHz), 17,994 MB RAM; Python 3.11.18 (uv-managed CPython, the same build used for EXP03/EXP04).
- Scheduler job ID and allocated CPU/memory: none — the LRZ VM has no scheduler. The whole validation ran as one process tree at the lowest CPU priority (`nice 19`), because the EXP04 full run (2 workers) was running at the same time (load average ≈ 2 on 4 vCPUs).
- Target filesystem type and scratch location: ext4 (`/dev/vda1`, 194 GB, 49% used), scratch in the home directory (`~/exp05-validation/scratch`), i.e. the filesystem used for our EXP03/EXP04 records.
- Evidence directory: `exp-validation.ZV3b0DtX` (attached as `exp05_validation_evidence.tar.gz` without the 905 MB virtual environment; console and timing in `exp05_validation_logs.tar.gz`).

| Check | PASS / FAIL / NOT RUN | Evidence or explanation |
|---|---|---|
| Archive SHA-256 and package `SHA256SUMS` | PASS | Archive hash as above; `checksums.log`: 93 of 93 files OK. |
| Pinned installation and `pip check` | PASS | All eight direct pins installed from PyPI (`install.log`); `pip check`: "No broken requirements found." |
| Dependency inventory retained | PASS | `dependencies.txt` (`pip freeze`, 50 packages). |
| No-simulation guard active; marker absent | PASS | Guard import check passed inside the script; `simulation-attempted.txt` absent after all checks. |
| Model fingerprints and parser preflight | PASS | `preflight.json`: status `OFFLINE_ONLY_NOT_CAMPAIGN_READY`; ACR inventory 1,422 raw / 452 eligible TRD, 17 source calendars. |
| Full offline test suite, including skips | PASS | `tests.log`: 65 tests, OK, 1 skipped. |
| Mock interruption, locking and resume tests | PASS | Among the 64 passing tests: two processes cannot execute the same identity concurrently; killed worker leaves an uncertain attempt blocked; interruption/corruption never rerun; record-publication interruption blocks retry; two-process workers deduplicate and resume. |

- Test totals and each skip reason: 65 run, 64 OK, 1 skipped — `test_exp06_morris_uses_replication_means`: "Morris is an EXP06 method".
- Warnings, errors or deviations:
  1. **The shipped `run_offline_validation.sh` (and the other text files) have Windows CRLF line endings.** On Linux, `bash run_offline_validation.sh` stops immediately ("set: pipefail: invalid option name"). We ran the unchanged script as `bash -c "$(tr -d '\r' < run_offline_validation.sh)"` from the package directory; no package file was modified (checksums verified first). Suggest converting the scripts to LF line endings.
  2. `unzip` is not installed on the VM; the archive was extracted with Python's `zipfile` module (identical content verified locally).
  3. No scheduler on the VM: wall time and peak memory measured with GNU `time -v` instead of Slurm accounting.
  4. The test log contains informational lines "[tasks_resources] Fixed/Unsupported distributions found BEFORE filtering:" (printed by the code during the two-worker test, followed by the test passing); no Python warnings or errors.
- Job elapsed time and peak RSS, with measurement method: 1:22.5 min wall, maximum resident set size of the largest process 415,316 KB (GNU `time -v` around the whole validation script, including the virtual-environment installation); test suite alone 36.1 s.
- Evidence files and checksums: `exp05_validation_evidence.tar.gz` SHA-256 54b6c795…6ee04421; `exp05_validation_logs.tar.gz` SHA-256 dc0ba2e8…6725cf4.
- Outstanding questions or blockers: (1) confirm the archive hash; (2) the pilot commands are disabled in this validation copy, so a separate execution package is needed for any pilot; (3) where EXP05 pilots should run (LRZ VM is fully used by EXP04 at the moment; COMA access is available).
- Recommendation: pass for researcher review.

This report does not authorize or certify a simulation or scientific campaign.
