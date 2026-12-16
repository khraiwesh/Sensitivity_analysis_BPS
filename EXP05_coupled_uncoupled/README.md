# EXP05 — coupled vs. uncoupled parameter perturbation (Loran Pllana)

Status 2026-12-16: offline Linux validation of the validation package passed; **no EXP05 simulation has been run**
(pilot not yet approved; the validation package has execution disabled).

## validation_2026-12-15/
- `EXP05_validation_report_2026-12-15.md`: completed validation report (template from the package).
- `evidence/exp-validation.ZV3b0DtX/`: evidence directory written by the package's `run_offline_validation.sh`
  (checksums, install log, dependency inventory, pip check, platform, filesystem, preflight, test log);
  the 905 MB virtual environment is not included.
- `logs/`: console and GNU time output of the run on the LRZ VM.
- `scripts/run_exp05_validation.sh`: wrapper used on the VM (archive hash check, extraction, CRLF workaround,
  timing at nice 19).

Package: `EXP05_Linux_Validation.zip`, branch `exp07-coma-validation` (commit 6dc7527), SHA-256
67aed3d9cae62c9592364d5a281c5a308af86d8ea189d7cb73a2ca39ec6d72bf (confirmed by Samira Khraiwesh, 2026-12-16).
The shipped `run_offline_validation.sh` had Windows (CRLF) line endings; a copy with Linux line endings (only that
script and its SHA256SUMS line changed) is on branch `exp05-linux-validation-lf`.
