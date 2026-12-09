# Bundled models

`models.json` is a ready model registry for the EXP01/EXP02 runners; its paths
are relative to this folder. `model_manifest.json` records the SHA-256 and size of
every file. The runners refuse a model whose hash differs from the pinned value.

| Key | Used in | Notes |
| --- | --- | --- |
| `ACR` | EXP01 | `ConsultaDataMining201618` SIMOD model. |
| `BPIC_2017` | EXP01 | BPIC 2017 SIMOD model. |
| `BPIC_2012` | EXP01, EXP02 | The verified paper-matching BPMN. A different, modified BPMN with the same file name exists in the development repository and must not be used. |
| `Sepsis` | Configuration G validation | Not part of the EXP01 fingerprint set. |
| `CallCenter` | Configuration G validation | Converted Prosimos 2.0.6 pair; see `CallCenter/NOTICE.md` and `CallCenter/LICENSE`. Its parameter file is 23 MB. Not part of the EXP01 fingerprint set. |

Example (EXP01 pilot): `--models <package>/models/models.json`.

Redistribution rights for the ACR, BPIC and Sepsis models are not established
here; see `../LICENSES.md` before sharing.
