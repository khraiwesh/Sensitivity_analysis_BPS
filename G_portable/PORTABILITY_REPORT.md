# Standalone portability and testing report

## Status and scope

The package was prepared for review, not published. No scientific
perturbation definitions, experiment settings, historical result values or
original caches were changed. Adaptive stopping is not enabled. The compact
T40/K3 results for BPIC 2012, Sepsis and CallCenter are complete; the larger
original models and caches are not bundled.

The test environment was a new local Git clone and fresh virtual environment
on the same Windows computer, using Python 3.11.0, Node 24.18.1 and npm
11.16.0. Python user-site imports and `PYTHONPATH` were disabled; the
application, Prosimos and pix-framework resolved to the clone or its
environment. The process could still access the original filesystem:
**this was not a security-isolated machine or container**. Docker was
installed but its service was unavailable. A test on another computer or a
container without the original workspace remains required.

## Results

| Check | Result and scope |
|---|---|
| Fresh Python and frontend install | Direct pinned Python requirements and `npm ci` installed; `pip check` passed. The full Python lockfile and other Python/Node versions were not tested. |
| Local Git clone | Artifact verification passed after disabling Git text conversion using `.gitattributes`. The initial clone exposed two links to omitted workspace scripts; the portable report now identifies those scripts as external, and the verifier rejects links outside the package. |
| Backend tests | 68 passed, including calendar, interval-union, sampling, seed, checkpoint and distribution tests. |
| Frontend | Lint and production build passed. Vite reported a bundle-size advisory. |
| Synthetic Morris | T2, 14 generated configurations, 10 cases each, K1; three KPI analyses completed. Calendar/quantity resolution warnings are expected for this fixture. |
| Browser workflow | Synthetic BPMN/JSON upload, T2/K1 simulation, cycle-time Morris analysis and ZIP export passed. A chart emitted a responsive-size console warning. |
| Stochastic execution | A test-only copy of the synthetic model used uniform task and arrival distributions. Generated configurations retained both families; a 30-case Prosimos run showed different durations for repeated executions of the same task/resource. This does not test all model/family combinations. |
| KPI corrections | Packaged simulator installs calendar intersection and interval-union corrections inside `simulate`, including workers. Focused regression tests passed; the two correction files match the current project runtime. |
| Sobol smoke | A tiny synthetic first/total-order run used a reference Morris step, base sample 8, 64 configurations, 10 cases and K1; all three KPI analyses completed. This is a wiring test, not a stability or convergence validation; second order was not exercised end to end. |
| CallCenter | The bundled baseline model completed three cases with finite ACT, APT and AWT. Configuration G generation and a full CallCenter sensitivity run were not retested here. |
| T40 compact analysis | The offline independent auditor reconstructed 648 indices and checked 54 comparisons; it does not reverify absent original raw caches. |

Model discovery through SIMOD, every supported model,
the complete historical campaigns and cross-platform behavior were not
retested. Test results are not scientific evidence of converged indices.

## Historical data and privacy

The original historical records include absolute machine-specific paths.
The portable distribution must not expose those paths. Where redacted
derivatives are provided, they preserve numerical results but are not
byte-identical to their authenticated original provenance; their redaction
manifest identifies original and derivative file digests. The unmodified
originals remain with the study custodian. Replaying historical recovery
scripts can require the original workspace, recovery scripts and archives;
they are provenance/audit materials, not portable runtime dependencies.
The portable copy records the affected files and both hashes in
`PROVENANCE_REDACTION.json`; the separate original package keeps the
unmodified records. Path references in those derivative files are identifiers,
not usable locations. The input pair-mapping CSV is likewise redacted; its
original mapping is required to locate archived pairs. A historical report's
two links to omitted workspace scripts were changed to plain filenames,
without changing its findings.
Verification compared original and derivative checksums and confirmed every
non-path value was retained; 20,068 path occurrences were replaced across six
JSON records and one CSV. A targeted scan found no known local-path or
credential markers in the portable files and included ZIP/XLSX members;
this is not a comprehensive privacy or secret audit.

The original historical caches and most exact model pairs are not bundled;
there is currently no public archive URI. Obtain them from the study
custodian and verify hashes listed in
[`stability_results/archive_manifest.json`](stability_results/archive_manifest.json)
and [`models/model_manifest.json`](models/model_manifest.json). The
CallCenter pair and synthetic example are included.

A subsequent offline audit also found a mismatch between historical ACR and
BPIC 2017 development trajectory `corrected_avg` values and final-calendar
replication values. ACT and APT can change; AWT did not in the checked
artifacts. For example, BPIC 2017 APT at T20 and design seed 100 changes from
TRD/RC/AC to TRD/GW/RN under the final-calendar definition. That later
reconciliation is included as a previously completed retrospective
[report](stability_results/reconciliation/development_final_calendar/retrospective_report.pdf),
alongside its corrected response and index tables and recorded provenance.
The evaluation is exploratory research, not an enabled automatic-stopping
feature. Only selected evidence is bundled, so full reproduction of the
retrospective evaluation still requires the separate original analysis and
its input archives. Historical tables here are preserved; do not combine the
two series without the reconciliation.

## Licensing and dependency review

The CallCenter source Zenodo record declares Apache-2.0, and a license and
notice accompany the converted model. The Configuration G source has no
assigned license; ownership/permission and a license decision are needed
before publication. The installed Prosimos 2.0.6 package supplied neither a
license declaration nor a license file in the inspected distribution;
confirm its terms with its maintainers. PIX and SIMOD package license texts
state Apache-2.0. Review all other transitive dependency licenses before
redistributing bundled binaries. See [`LICENSES.md`](LICENSES.md).

The original frontend lockfile produced six npm advisories (five high and
one critical). Vite was updated from 7.1.7 to 7.3.8 and compatible transitive
dependencies refreshed; the updated frontend passed lint, build and
`npm audit` with zero reported vulnerabilities at verification time. An
audit is time-dependent and is not a security certification.

## Remaining work before sharing

- Obtain appropriate rights/license decisions for the source and Prosimos;
  review all third-party terms and the converted model notice.
- Verify the final distribution contains no private paths, credentials,
  generated environments or outputs. Authenticated original provenance is
  retained separately, not silently replaced.
- Run the checklist on an independent machine without access to the original
  workspace. A local clone and fresh venv do not enforce filesystem isolation.
- Obtain missing exact historical models, raw caches and the remaining
  retrospective inputs if full historical reproduction is required.
- Run a real Sobol study separately if its scientific stability is to be
  established; the tiny test above establishes only pipeline wiring.
