# BPS model inputs

The runtime accepts a Prosimos-compatible model pair:

1. A BPMN 2.0 process file (`.bpmn`).
2. A Prosimos simulation-configuration JSON file (`.json`).

Keep the process topology and simulation configuration paired. Configuration G
extracts the six parameter groups from the JSON and the BPMN process model;
calendar resolution is inferred from the model's original calendar boundaries.
Use `prosimos==2.0.6`, matching the tested runtime.

## Included model

`CallCenter/` contains the exact converted Prosimos 2.0.6 CallCenter pair used
for the final CallCenter T20/K3 study. Zenodo record 10.5281/zenodo.12126071
declares Apache-2.0. Checksums and attribution are in the adjacent
[`CallCenter/NOTICE.md`](CallCenter/NOTICE.md). Do not replace these files with
the similarly named pre-conversion model and assume the historical artifacts
are identical.

## Historical models not bundled

The exact model files for ACR (`ConsultaDataMining201618`), BPIC 2017, BPIC
2012, Sepsis, BPIC 2013, and Production are not included because redistribution
rights for those exact pairs could not be established. Their names, recorded
SHA-256 values, source provenance, and retrieval guidance are in
[`model_manifest.json`](model_manifest.json). For historical reproduction,
obtain the exact files from the study authors/artifact custodian or the cited
source repository, then verify every checksum before running.

`AcademicCredentials` is a distinct alternative model and was not the ACR
model evaluated in the final results. It must not be used as a substitute.

## Bring your own model

Use a private working copy of the BPMN/JSON files, check that the JSON follows
the Prosimos 2.0.6 schema, and point `bpmn_path` and `json_path` in a run
configuration to that pair. The standalone tool does not discover, download,
or modify user models automatically.
