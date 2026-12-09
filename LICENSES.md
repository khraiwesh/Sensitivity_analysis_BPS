# Licensing and sharing

The Configuration G source and the synthetic example have no assigned
license in the reference repository. Do not assume permission for public or
private redistribution; obtain authorization from the rights holder. This
package does not assign a license.

No event logs are bundled. The five experiment BPMN/parameter model pairs
(ACR, BPIC_2017, BPIC_2012, Sepsis, CallCenter) are bundled under `models/`;
see `models/model_manifest.json` for hashes. Their redistribution rights are
not established: the ACR, BPIC and Sepsis models derive from public event
logs and SIMOD/DAS-RP model files whose terms were not verified here. The
CallCenter model derives from Zenodo 10.5281/zenodo.12126071 (declared
Apache-2.0); its `LICENSE` and `NOTICE.md` are preserved. Confirm each model's
terms and the authors' permission before publishing. The synthetic example is
retained for tests, but its redistribution permission also requires
confirmation.

Python dependencies are installed separately. The previously inspected
Prosimos 2.0.6 distribution did not declare a license or include license
text; confirm its use and redistribution terms with its maintainers. Other
dependencies have their own terms. Review them before sharing the tool or
redistributing any dependency. No third-party binaries are bundled.
