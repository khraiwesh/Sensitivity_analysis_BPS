# Independent testing checklist

Use the instructions in [`README.md`](README.md). Run these checks on a
fresh clone on a machine that does not contain the original research
workspace. The historical tests in [`PORTABILITY_REPORT.md`](PORTABILITY_REPORT.md)
do not replace this independent check.

1. Confirm Python 3.11 and a supported Node version. Create a new virtual
   environment, install `backend/requirements.txt`, run `npm ci` and
   `npm run build` in `frontend/`.
2. From the package root run `python -m pip check`,
   `python -m unittest discover -s backend\tests`, and
   `python scripts\verify_stability_artifacts.py`.
3. Run the synthetic CLI example. Confirm 14 sampled configurations,
   10 cases per configuration, and Morris output for cycle, processing and
   waiting time. The example is a wiring check, not a stability study.
4. Start `python backend\app.py`; open the local page. Upload the synthetic
   BPMN/JSON pair with T2, four levels, 10 cases and K1. Analyze the
   resulting allocation folder for a KPI and download its export.
5. Examine warnings and `configuration_g_diagnostics.json`; in this tiny
   fixture, some parameters cannot realize all requested levels.
6. To test your own model, use a unique output folder, generate configurations
   only, inspect them and their warnings, then run a small case count before
   selecting a research budget. Do not overwrite another experiment.
7. For Sobol, first obtain `gateway_scale_calibration.reference_morris_delta`
   from the reference Morris diagnostics. Run a small non-scientific smoke
   and confirm the three desired KPI analyses before attempting a study.
8. For CallCenter, first verify the model hashes against the model manifest.
   The provided T20/K3 template is a large experiment, not a smoke test.
9. Record OS, Python/Node versions, dependency versions, command output,
   warnings, missing inputs and any failure. Do not claim a historical result
   was independently reproduced without the original authenticated inputs
   and archives.
