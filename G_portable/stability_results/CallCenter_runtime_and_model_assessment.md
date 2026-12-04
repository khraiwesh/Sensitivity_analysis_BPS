# Real-Life BPS Models: Configuration G Extension Assessment

## Status and decision

This is a separate assessment of the files in `BPS-models (2)/real-life`, verified against the published Zenodo archive (local ZIP MD5 `b9076dbcafb2cce12262d9c210d3bb10`). The approved legacy-to-current adapter has been implemented in a separate module, and converted model files and a hash manifest are stored under `BPS-models (2)/converted-prosimos-2.0.6`; the downloaded models remain unchanged. Configuration G was not modified. A narrow, 1-microsecond KPI interval-rounding correction was made in the existing Prosimos compatibility helper after the first smoke run exposed timestamp-rounding reversals. The approved 50-case baselines and one-trajectory pilots ran, followed by CallCenter runtime benchmarks at 500, 1,000, and 3,000 cases and the approved full T20/K3 sensitivity campaign.

**Decision:** all four Prosimos BPMN/JSON pairs convert to the current parser schema without changing the mathematical distribution laws, and all 54,505 converted distributions parse. However, the pilot found that Prosimos 2.0.6 corrupts post-simulation event records for models with intermediate timer events. ACT counts are consequently incomplete for BPIC 2012, BPIC 2017, and AcademicCredentials, so their ACT sensitivity campaigns must wait for a separately validated simulator/KPI fix. CallCenter has no intermediate timer events; its 21 benchmark pairs and approved T20/K3 campaign completed with complete KPI counts and no timestamp-order violations. The full campaign ran 1,920 unique configuration–seed pairs in 7,522.922 seconds on two workers; its zero-inflated AWT response and conditional ranking/precision results are documented in Section 7.5 and the Configuration G technical report. AcademicCredentials remains an alternative model of ACR; LoanApp and Procure2Pay remain complete BIMP/QBP models outside the current Prosimos-JSON Configuration G path.

## 1. Inventory and provenance

The recursive inventory found ten files in the requested folder and no deeper subfolders. The four complete pairs contain all six JSON parameter groups (TRD, AD, AC, RC, GW, RN). Presence of a group does not establish that its values are valid for the active Prosimos parser or Configuration G.

| Dataset / classification | Files | BPMN structure | Resources and calendars | Task-resource duration families and counts | Arrival / other timing |
|---|---|---|---|---|---|
| AcademicCredentials — alternative ACR BPS model | `AcademicCredentials_SIMOD.bpmn`; `AcademicCredentials_SIMOD_parameters.json` | 16 tasks; 19 exclusive gateways; 64 sequence flows; 15 intermediate catch events | 266 resources; 1 profile; 1 resource calendar with 1 period; 1 arrival-calendar period | 4,256 rows: fix 1,064 (all zero), `default` 266, lognorm 532, gamma 2,128, norm 266 | Gamma arrival distribution; 15 event distributions |
| BPIC 2012 — alternative BPS model | `BPIC_2012_SIMOD.bpmn`; `BPIC_2012_SIMOD_parameters.json` | 6 tasks; 4 exclusive gateways; 20 sequence flows; 6 intermediate catch events | 46 resources; 1 profile; 1 resource calendar with 1 period; 1 arrival-calendar period | 276 rows: lognorm 230, expon 46 | Lognorm arrival distribution; 6 event distributions |
| BPIC 2017 — alternative BPS model | `BPIC_2017_SIMOD.bpmn`; `BPIC_2017_SIMOD_parameters.json` | 7 tasks; 9 exclusive gateways; 29 sequence flows; 7 intermediate catch events | 102 resources/profiles/calendars; 711 resource-calendar periods; 8 arrival-calendar periods | 408 rows: fix 42, gamma 114, lognorm 128, expon 80, `default` 12, norm 15, uniform 17 | Lognorm arrival distribution; 7 event distributions |
| CallCenter — new complete BPS model | `CallCenter_SIMOD.bpmn`; `CallCenter_SIMOD_parameters.json` | 19 tasks; 30 exclusive gateways; 94 sequence flows | 2,607 resources; 1 profile; 1 resource calendar with 9 periods; 9 arrival-calendar periods | 49,533 rows: lognorm 15,642, gamma 31,284, fix 2,607 | Fixed arrival distribution |
| LoanApp — complete BIMP/QBP model; incompatible with current G input path | `LoanApp_original.bpmn` (parameters embedded in BPMN) | 12 tasks; 4 exclusive and 2 parallel gateways; 33 sequence flows | Six resources and four timetables are embedded; arrival and 12 duration distributions are embedded | BIMP/QBP-native; no separate Prosimos parameter JSON | Arrival distribution is embedded in BPMN |
| Procure2Pay — complete BIMP/QBP model; incompatible with current G input path | `Procure2Pay_original.bpmn` (parameters embedded in BPMN) | 13 tasks; 8 exclusive gateways; 75 sequence flows | Five resources and four timetables are embedded; arrival and 51 duration distributions are embedded | BIMP/QBP-native; no separate Prosimos parameter JSON | Arrival distribution is embedded in BPMN |

The published archive places the LoanApp/Procure2Pay variants under `synthetic/`; the local copies are in the requested `real-life` folder. This folder-placement mismatch does not change their BIMP format or completeness.

`event_distribution` is an additional model field, not one of Configuration G's six groups. It is present for the three paired models with intermediate catch events and is not perturbed by the six-group design; if included in a future simulation campaign, those event delays remain at their supplied baseline values.

The paired filenames contain `SIMOD`, and their BPMNs identify ProM 6.3 as exporter. This suggests a SIMOD-based discovery/export path, but the Zenodo record and model files do not identify the exact SIMOD or Prosimos release/commit used to produce them. Their parameter vectors do identify the legacy schema family, consistent with Prosimos 1.2.5-era semantics (see Section 3); this is not sufficient to assign an exact producer version. The LoanApp and Procure2Pay BPMNs identify Signavio Process Editor 8.5.0 and contain QBP simulation extensions. The archive README explicitly distinguishes these embedded-parameter BIMP models from the SIMOD Prosimos BPMN/JSON pairs. No raw event logs were supplied in the local model folder, so event-log timestamp availability and discovery quality were not assessed and are not used to exclude a model.

### File hashes

SHA-256 was computed over every supplied file. These hashes identify the reviewed inputs and should be pinned in any later plan.

| File | Bytes | SHA-256 |
|---|---:|---|
| `AcademicCredentials_SIMOD.bpmn` | 45,141 | `3b0b3e2a779cd73151910177dab662aace564f0eba0d9cc4a55096faca4ab472` |
| `AcademicCredentials_SIMOD_parameters.json` | 961,018 | `6a6812216cd269ecf84db8c81c341612227de513efb93d441444d5107fd6f7ff` |
| `BPIC_2012_SIMOD.bpmn` | 14,441 | `d0cf9b73a5b4dd7bc7bc0400cb1547c1cf755af15285b282e575473129df50e5` |
| `BPIC_2012_SIMOD_parameters.json` | 75,117 | `d968a73ac2f5a671b2a87a1ced6f70076f5fe2779f5d8fdb74a3b5d00af90769` |
| `BPIC_2017_SIMOD.bpmn` | 20,966 | `8d0fb10c6389996a2ccfeaf9086093063645b7bd86422f5e8bbe5db2c17651b4` |
| `BPIC_2017_SIMOD_parameters.json` | 179,949 | `27dd4ca2b22040f363a857fdac6a149800495b861abbee74e553c3d541ebe8c1` |
| `CallCenter_SIMOD.bpmn` | 73,817 | `9ee925f8c39c6ad5d41e3721faff2884c45ded8be88fc868d012b485ee3e6be7` |
| `CallCenter_SIMOD_parameters.json` | 11,918,670 | `55f0b80969f348deace613294d3dfbe6ed39039f355765990e69e32e81e3ea3f` |
| `LoanApp_original.bpmn` | 35,827 | `99cc89efd0f8b2e3dbe4f15388d1480ba346ed39641e884bb98ca255b317dcc1` |
| `Procure2Pay_original.bpmn` | 52,048 | `191cb78499f2762aeba8a5111388cc398c471c7172c1784067fb91c6fa0f9d8a` |

## 2. Comparison with previously evaluated models

No supplied file is byte-identical to a previously evaluated model. AcademicCredentials, BPIC 2012, and BPIC 2017 are **alternative models**, not replacements that can be treated as the same simulation model; CallCenter is a new dataset/model pair. The downloaded folder contains no BPIC 2013 or Production model.

| Previously evaluated dataset | Exact prior model reference | Result |
|---|---|---|
| ACR | `example_sensitivity_analysis_inputs/ConsultaDataMining201618/ConsultaDataMining201618_train.bpmn` SHA-256 `c0916a00cf8c7cb5c48180907152d6d9aeef9403f02fa58f974e0f477894b7f3`; paired JSON SHA-256 `806f11d2185de9e442ed7beec150fef2c9c3a9d838cb968aa69c28a6033d0477` | AcademicCredentials is an alternative ACR BPS model; it is not byte- or semantically identical |
| BPIC 2012 | Approved BPMN in sibling `Sources/SIMU Runs-20260805T132913Z-1-001/SIMU Runs/Proving that no randomness except gateways/BPIC_2012/BPIC_2012_train.bpmn`, SHA-256 `1af19d118f3b175abc4c4329b6df318bc5bc2ce8c7ca6701b1b1550c43b008b0`; selected JSON in `example_sensitivity_analysis_inputs/BPIC_2012/BPIC_2012_train.json`, SHA-256 `53600ee6f88b1eb7965920ac65eb013d65beb8afefa8f672e6a1c3582e9dcc5b` | Alternative; not identical |
| BPIC 2017 | Experiment metadata pins `example_sensitivity_analysis_inputs/BPIC_2017/BPIC_2017_train.bpmn`; BPMN SHA-256 `603623db4d5c45c7c5decd8781d1c2c5fefd168c5962880c3974a7ce4f185b60`; paired JSON SHA-256 `95c246bd5d8ee908f211a0716bd9f6a51d6c35bc2c1286857017aa4f703f946f` | Alternative; not identical |

**BPIC 2012 differences.** Both BPMNs have the same six activity labels, but their control-flow graphs are not isomorphic. The prior BPMN has 22 exclusive and 2 parallel gateways and 43 sequence flows; the download has 4 exclusive gateways and 20 flows, plus six intermediate catch events. The prior JSON has 47 resource entries, 47 profiles, 3 resource calendars/23 periods, 7 arrival-calendar periods, and 11 gateway rows/22 paths. The download has 46 resources, one profile/calendar/period, one arrival-calendar period, and 2 gateway rows/5 paths. The arrival family changes from gamma to lognorm. The number of task-resource rows changes from 191 to 276: 190 keys overlap, one is prior-only, and 86 are download-only; none of the 190 shared rows has identical family and parameters (114 family changes; all 190 parameter vectors differ).

**BPIC 2017 differences.** The same seven activity labels occur, but the BPMNs are not isomorphic. The prior BPMN has 22 exclusive gateways and 42 flows; the download has 9 exclusive gateways, 29 flows, and seven intermediate catch events. The prior JSON has 105 resources/profiles, 6 resource calendars/47 periods, 7 arrival-calendar periods, and 11 gateway rows/23 paths. The download has 102 resources/profiles/calendars, 711 calendar periods, 8 arrival-calendar periods, and 4 gateway rows/9 paths. The arrival family changes from gamma to lognorm. Task-resource rows change from 433 to 408: 408 keys overlap, 25 are prior-only, and none are download-only; only one shared row matches fully, 218 shared rows change family and 405 change parameters.

**AcademicCredentials versus prior ACR.** All 16 substantive activity labels in the new BPMN match the prior ACR model, but the models are not equivalent. The new BPMN has 16 tasks, 19 exclusive gateways and 64 sequence flows, plus 15 timer/catch events; the prior BPMN has 18 task elements (including `Start` and `End`), 35 exclusive gateways and 72 flows. The new JSON has 266 resources in one profile, one one-period resource calendar, one arrival-calendar period, seven gateway rows/20 paths and 4,256 task-resource rows; the prior JSON has 561 resources/profiles, 17 resource calendars/124 periods, 16 arrival-calendar periods, 17 gateway rows/35 paths and 1,422 task-resource rows. The new model adds 15 `event_distribution` entries. TRD compositions also differ: new model has 1,064 fixed-zero, 266 `default`, 2,128 gamma, 532 lognormal and 266 normal rows; prior ACR has 1,127 fixed, 105 gamma, 54 lognormal, 58 uniform, 43 exponential and 35 normal rows. These differences support classifying AcademicCredentials as an alternative model of the previously evaluated ACR process, while not asserting identical event-log provenance without a direct source-log match.

In both alternatives, gateway and path identifiers do not overlap with the prior model, so probability values cannot be paired meaningfully by ID. Within each downloaded model, gateway probabilities are positive, their branch probabilities sum to one, and their gateway/path references are present in the corresponding BPMN. This establishes internal consistency of the probability tables, not equivalence to the prior model.

## 3. Source schema, version evidence, and compatibility root cause

### 3.1 What can and cannot be established about versions

The [Zenodo record](https://zenodo.org/records/12126071) identifies the SIMOD files as Prosimos-format BPMN/JSON models and explicitly identifies LoanApp and Procure2Pay as BIMP-format BPMNs with embedded parameters. The current record (published 2024-06-19) and its earlier 2024-01-19 version do not pin a SIMOD release, Prosimos release, commit, or lockfile. The local ZIP is byte-for-byte the published archive by MD5, so the absence of version metadata is in the source artifact, not a local download discrepancy.

The parameter layout does fingerprint a **legacy SciPy-style Prosimos schema**. In [Prosimos 1.2.5 source](https://github.com/AutomatedProcessImprovement/Prosimos/blob/bf348e17b96a190cd2d8b8be54f9cce3824bd4d2/prosimos/probability_distributions.py), `best_fit_distribution` stores SciPy `fit()` parameters and appends observed `d_min,d_max`; the evaluator reads the final four values as `loc,scale,d_min,d_max`. That source explicitly samples `default` with `numpy.random.uniform(params[0], params[1])`, and `fix` uses the first parameter. Prosimos [1.2.6 release notes](https://github.com/AutomatedProcessImprovement/Prosimos/releases/tag/1.2.6) say distributions moved to `pix-framework` and input parameters changed to a more user-friendly form. The files are therefore consistent with the legacy interface (or a later writer preserving that interface), but this does **not** prove that the models were produced by exactly Prosimos 1.2.5 or any particular SIMOD version.

For comparison only, this repository pins `prosimos==2.0.6` and `simod==5.1.6` in `backend/requirements.txt`; the SIMOD 5.1.6 `pyproject.toml` declares Prosimos `^2.0.6` and `pix-framework ^0.13.17`. The cited SIMOD 5.1.6 commit is dated 2025-05-27, after the Zenodo model archive was published, so that specific tag cannot be attributed as the original producer from the available evidence. These are current project-stack facts, not provenance for the Zenodo models. Do not report SIMOD 5.1.6 / Prosimos 2.0.6 as the original producer versions without independent provenance.

### 3.2 Legacy-to-current parameter mapping

The installed Prosimos 2.0.6 parser delegates to `pix_framework.statistics.distribution.DurationDistribution.from_dict`. Its current inputs are `fix [value]`, `uniform [min,max]`, `expon [mean,min,max]`, `norm [mean,std,min,max]`, and `gamma`/`lognorm [mean,variance,min,max]`; `default` is not a current distribution type. Configuration G's scaler enforces those family lengths, but its extractor first retains at most four values. Thus, a legacy five-value vector becomes a four-value vector before scaling and can pass the Gamma/Lognormal length check with the wrong meanings and a lost upper bound. The Zenodo values use the old layout below.

| Family | Legacy values and meaning | Current values | Semantics-preserving translation for these files |
|---|---|---|---|
| `fix` | Four repeated values occur in TRD/arrival rows; legacy evaluator consumes only the first value | `[value]` | Keep the first value. All repeated vectors checked here have equal entries, so the point mass is unchanged. |
| `default` | `[low,high]`; legacy evaluator samples uniformly over the endpoints | No `default` family | Convert to `uniform [low,high]`. This preserves the distribution law; the family label is not supported by the current parser. |
| `norm` | `[loc,scale,d_min,d_max]` = normal mean, standard deviation, observed bounds | `[mean,std,min,max]` | Same four numeric meanings and order; copy unchanged. |
| `expon` | `[loc,scale,d_min,d_max]`; legacy samples SciPy exponential and rejects draws outside the bounds | `[mean,min,max]`; current sampler uses `scale = mean - min` and `loc = min` | Write `[d_min + scale,d_min,d_max]`. When `d_min >= loc`, the old exponential conditional on `[d_min,d_max]` has the same law as the current shifted exponential with lower endpoint `d_min` and the same scale. All supplied exponential rows have `loc=0` and nonnegative ordered bounds. |
| `uniform` | `[loc,scale,d_min,d_max]`; SciPy support is `[loc,loc+scale]` | `[min,max]` | Write `[d_min,d_max]` when the old support equals the saved bounds. All 17 supplied uniform rows satisfy `loc=d_min` and `loc+scale=d_max`. |
| `gamma` | `[a,loc,scale,d_min,d_max]` = SciPy shape, location, scale, and bounds | `[mean,variance,min,max]` | For `loc=0`, write `[a×scale,a×scale²,d_min,d_max]`. All supplied gamma rows have `loc=0`, positive shape/scale, and ordered nonnegative bounds. |
| `lognorm` | `[s,loc,scale,d_min,d_max]` = SciPy shape, location, scale, and bounds | `[mean,variance,min,max]` | For `loc=0`, write `[scale×exp(s²/2), scale²×exp(s²)×(exp(s²)-1), d_min,d_max]`. All supplied lognormal rows have `loc=0`, positive shape/scale, and ordered nonnegative bounds. |

The equivalence claim is about probability distributions after the legacy/current bound handling, not identical seeded random-number streams or bit-for-bit event traces. Nonzero gamma/lognormal `loc` is not representable by the current zero-location moment parameterization in general; that is a real conversion limitation for other models, but none of these downloaded gamma/lognormal rows has nonzero `loc`. The exponential translation likewise requires the saved lower bound not to be below the legacy location; the supplied rows satisfy this condition.

### 3.3 Why the earlier “zero variance/inverted bounds” finding was wrong

The legacy and current vectors have different field meanings and, for most families, different lengths. For example, the BPIC 2012 lognormal vector `[2.2523247,0,42.3924483,0.95,221386.709]` means SciPy shape `s=2.2523247`, `loc=0`, `scale=42.3924483`, with bounds `[0.95,221386.709]`. Reading its first four values as current `[mean,variance,min,max]` manufactures a zero variance and inverted bounds. The source vector is valid under the legacy interpretation; the earlier report's “invalid source model” conclusion was therefore unsupported.

An offline audit of **54,505** TRD, arrival, and timer-event distribution records across the four JSON files found zero violations of the observed legacy family layouts, finite-value checks, positive shape/scale or normal standard-deviation checks, ordered bounds, and the uniform-support/bounds equality. This confirms serialization/parameter validity under the legacy schema, not goodness of fit to source event logs, model quality, or operational validity of every zero duration. AcademicCredentials has 1,064 fixed-zero TRD entries; under the source semantics these are point masses at zero, not zero-variance Gamma/Lognormal distributions. They must be preserved unless independent event-log evidence justifies changing the discovered model.

Conversely, the current parser's result is genuinely incompatible if the arrays are passed through unchanged. Current parsing can misassign fields or reject `default`; G's extractor keeps only the first four parameter values (`extract_tasks_resources.py`, lines 109–112), while `scale_distribution_params` enforces exact counts on the extracted vectors (`restriction_utils.py`, lines 101–156). Five-value Gamma/Lognormal arrays therefore lose the final bound and are then treated as current moments; four-value `fix`, `expon`, and `uniform` vectors fail G's 1/3/2-value contracts; and `default` is unsupported. Four-value `norm` happens to have the same ordering and interpretation. The earlier generation-only errors were real **format/adapter incompatibilities**, not proof that the original distributions were invalid. No simulation was run at that earlier preflight stage.

The same legacy schema occurs in `arrival_time_distribution` and `event_distribution`. Although timer-event distributions are not one of G's six factors, Prosimos still needs to parse them; an adapter must convert them too. Do not drop timer events, clip bounds, or reinterpret values. The previous conclusion about zero variance and inverted bounds should be withdrawn in full.

### 3.4 LoanApp and Procure2Pay: complete BIMP models, not absent JSON

The published ZIP contains the LoanApp and Procure2Pay BPMN variants under `synthetic/` and no separate JSON files for them. The Zenodo README explains why: these are BIMP/QBP models whose structure and simulation parameters are embedded in BPMN. The supplied original BPMNs confirm QBP `processSimulationInfo`, arrival distributions, timetables, resources, and task-duration distributions (LoanApp: 6 resources and 12 duration distributions; Procure2Pay: 5 resources and 51 duration distributions). The previous “incomplete until matching JSON is found” statement is incorrect.

They are nevertheless incompatible with the current G input path. G extracts Prosimos-style JSON tables; this repository's `BimpSimulator.simulate` also expects a JSON path and calls `json_to_bimp_bpmn` to create a QBP-annotated BPMN copy (`bimp_simulator.py`, lines 119–155; `bimp_model_generator.py`). It does not directly consume/perturb these embedded BIMP parameters. Safest options are to evaluate them with a separate BIMP-native extraction/perturbation adapter that edits a copy of the QBP BPMN, or defer them from the Prosimos-only study. Do not invent Prosimos JSON or silently convert distributions/calendars between engines.

### 3.5 Corrected suitability classification

| Candidate | Correct classification | Safest next step |
|---|---|---|
| AcademicCredentials | Alternative ACR model; complete legacy Prosimos-format BPMN/JSON pair | Preserve originals; convert TRD, AD and event distributions using the verified legacy mapping; validate all non-distribution fields and references offline before any approved run. |
| BPIC 2012 | Alternative BPIC 2012 model; complete legacy Prosimos-format pair | Same legacy-to-current adapter; report as a distinct BPS model, not as replication of the prior model. |
| BPIC 2017 | Alternative BPIC 2017 model; complete legacy Prosimos-format pair | Same adapter and full calendar/resource validation; retain its heterogeneous resource calendars and assignments. |
| CallCenter | New dataset/model; complete legacy Prosimos-format pair | Convert fixed/gamma/lognormal TRD and fixed AD; preserve the fixed values and large resource model. |
| LoanApp | Complete BIMP/QBP model; not a Prosimos JSON pair | Use a separate BIMP-native adapter, or exclude from the current Prosimos Configuration G comparison. |
| Procure2Pay | Complete BIMP/QBP model; not a Prosimos JSON pair | Same as LoanApp; never classify the missing JSON as missing model content. |

No candidate is identical to a historical BPS model. AcademicCredentials, BPIC 2012, and BPIC 2017 are alternative models of previously evaluated processes; CallCenter is a new dataset/model. LoanApp and Procure2Pay are complete BIMP models but not suitable for the current Prosimos-JSON Configuration G pipeline without a separate adapter.

## 4. Recommended staged experiment plan

The study should use Prosimos, matching the prior independent-validation design. This plan keeps Configuration G and the evaluation thresholds unchanged. It does not treat the two BPIC alternatives as replications of the historical BPIC models; report their results as separate model versions. No exact prior simulation is reusable for these new model hashes.

### Stage 0 — offline compatibility gate; no process simulations

**Status: conversion and initial checks complete; the full T20 generation-only file export was not run.** The adapter, parser validation, one-trajectory generation-only preflights, and the 140-row-per-model T20 transformation audit across all six allocation seeds are complete. The T20 audit was in memory, not a simulator run. The subsequent approved pilot is reported in Section 7 and revealed the separate ACT blocker described above.

1. Preserve and re-hash all originals. Add a separate, deterministic offline adapter for the verified legacy schema; convert every TRD, AD, and `event_distribution` record to the Prosimos 2.0.6 contract using Section 3.2. Do not modify the downloaded BPMNs/JSONs or Configuration G.
2. Verify each conversion by comparing legacy/current CDFs or numerically checking distribution-law equivalence, including bound conditioning; preserve fixed-zero and other fixed values exactly. Fail on any unrecognized family, unsupported nonzero location, invalid bound, or non-finite value rather than coercing it.
3. Before any full campaign, export the complete four-level T20 design only (`generate_only=True`) with the six fixed allocation seeds, unchanged medium G, all six groups, and exact simulation model hashes. Parse every generated JSON with Prosimos; verify task/resource/gateway/calendar references and distributions, then compute realized AC/RC/RN levels over the whole exported design. The current in-memory audit supports feasibility but does not replace this file-level preflight.
4. Stop a model if faithful conversion cannot be demonstrated. Do not send LoanApp/Procure2Pay through this Prosimos adapter; assess them separately with a BIMP-native compatibility path if they are later approved.

### Proposed settings and workload

For every model that passes Stage 0:

- **G:** medium settings unchanged: `trd_f=ad_f=rc_f=ac_f=resource_quantity_f=0.20`; gateway Aitchison step `0.23`. The TRD/AD scale multiplier spans nominal `0.90–1.10` over percentile coordinates `[0.05, 0.95]`; fixed distributions remain fixed. Calendar retention is nominally `0.80–1.00` before integer ceiling/slot selection. RN is one-sided, adding up to `floor(0.20 × baseline total resources)`; do not interpret this as an equal effective-capacity change across models. GW uses the existing positive-support ILR transform.
- **Morris:** four levels, T20, seed 100, 140 configurations per allocation profile.
- **Replications:** K3 uses simulation seeds 100, 101, 102; K5 adds only 103 and 104.
- **Allocation:** six fixed seeds `1, 7, 13, 29, 53, 97`.
- **Cases:** 3,000 per configuration–seed run.
- **Simulation start:** `2023-01-01T00:00:00+02:00`, matching the prior independent-validation metadata.
- **Record and retain:** original and normalized model hashes, exact generated simulator JSONs, Morris design and seeds, allocation mapping, simulation seeds, attempts/retries, event records, case KPIs, process KPIs, realized perturbation diagnostics, and manifests. Deduplicate only byte/semantic-identical configurations with the same simulation seed and preserve source-to-result mappings.

| Stage | Trigger and settings | Raw slots per model | Cases per model | Expected unique pairs (per model) | Approx. runtime for four eligible models |
|---|---|---:|---:|---:|---:|
| 0: offline gate | Conversion/parser and one-trajectory generation checks complete; full T20 export still pending; no full T20 simulator run | 0 | 0 | 0 | No campaign runtime |
| 1: baseline | Only after ACT blocker is resolved and approval is granted; T20/K3; Morris seed 100; six allocations | 2,520 | 7.56 million | 1,710–2,115, using prior K3 deduplication as a planning range | Pilot-based raw linear estimate: about 381.6 serial-equivalent hours before deduplication; see Section 7 |
| 2: replication check | Only if the unchanged K3/K5 replication screen flags; add seeds 103–104 to the same T20 design and allocation seeds | 1,680 | 5.04 million | 1,140–1,410, using prior K3-to-K5 extensions as a planning range | About 254.4 serial-equivalent hours before deduplication under the same rough scaling |
| 3: Morris-seed check | If Morris design randomness must be quantified; second independent Morris seed 200 at the selected K, same levels/allocations/G | 2,520 at K3; 4,200 at K5 | 7.56 million at K3; 12.6 million at K5 | Assume no cross-design reuse: at K3 1,710–2,115; at K5 about 2,850–3,525 | About 381.6 hours at K3; 636 hours at K5, raw linear estimates |
| 4: trajectory extension | Only if precision screen flags and strict ranks are scientifically needed; extend nested T20 to T40 at the selected K, same Morris seed/allocations | 2,520 at K3; 4,200 at K5 | 7.56 million at K3; 12.6 million at K5 | At K5, about 2,850–3,525 using prior deduplication ratios; maximum 4,200 | About 381.6 hours at K3; 636 hours at K5, raw linear estimates |
| 5: optional T80 | Only after reviewing T40 and obtaining separate approval; nested T40-to-T80 | 5,040 at K3; 8,400 at K5 | 15.12 million at K3; 25.2 million at K5 | K3: 3,420–4,230 per model; K5: 5,700–7,050 per model (maximum 8,400 at K5) | About 763.1 hours at K3; 1,271.9 hours at K5, raw linear estimates |

Workload definition: one slot is one generated configuration paired with one simulation seed; each executed pair runs 3,000 cases. Raw slots are upper bounds before deduplication. No existing pair is assumed reusable across alternative/new models. The historical 5.3/7.1-second-per-pair estimates are superseded for these models by the pilot-based, highly uncertain projections in Section 7; do not use the older 10.1–16.7-hour Stage 1 estimate as a budget. If all four models pass the KPI gate, Stage 1's upper bound is 10,080 raw pairs / 30.24 million simulated cases; the previous deduplication range remains only a planning proxy. Reserve at least about 20 GB if sidecar storage is comparable to prior campaigns; larger event volumes may require more.

### Unchanged screens and stopping rules

Use the screens in the main Configuration G report without adjustment:

- **K3/K5 replication:** compare each allocation-specific and allocation-averaged ranking. Flag changed leaders, top-three overlap below 3/3, pairwise order agreement (POA) below 13/15, or a relevant top-three `mu*` changing by more than 20% using the established 10%-of-largest floor. Also report per-replication rankings; differing leaders or POA below 12/15 are provisional replication-instability flags.
- **Allocation dependence:** report all 15 allocation-seed pairs for every KPI. The descriptive screen requires at least 12/15 leader matches, at least 12/15 pairs sharing two or more top-three groups, and mean POA at least 13/15. Always report allocation-specific ranges; passing is not proof of allocation invariance.
- **Morris precision:** flag if a positive top-three group's 95% trajectory-bootstrap half-width exceeds 25% of its `mu*`, or the top-two gap is no larger than the sum of their half-widths. A T40 extension is an option only if this uncertainty blocks a needed strict-ranking claim; it cannot resolve allocation dependence or structural zeros.
- Report ACT, APT, and AWT separately. Preserve exact or near ties rather than forcing a total order. Interpret broad influential groups separately from uncertain lower ranks.

The estimated runtimes and deduplication counts are deliberately conditional. Stage 0's conversion gate is complete, but the pilot revealed a KPI correctness blocker for three models. Do not launch any full campaign stage automatically.

## 5. Reporting and remaining limitations

For each admitted model, report ACT/APT/AWT `mu*` and 95% Morris intervals, allocation-aware and allocation-specific rankings, pairwise POA/Spearman/top-one/top-two/top-three comparisons, K3/K5 and Morris-seed comparisons where run, trajectory precision, and realized perturbations for each group. Keep new datasets and alternative BPIC models separated. Discuss fixed-zero durations, frozen/coarse calendars, resource-signature homogeneity/heterogeneity, timer-event delays held fixed, and any rejected parameter conversion.

This assessment does not establish that the alternative ACR/BPIC models reproduce the prior BPS behavior; their structures and JSONs show otherwise. It also does not establish simulation results for BIMP: the proposed campaign remains Prosimos-only, matching the approved reference design. LoanApp and Procure2Pay are complete BIMP models, but any BIMP sensitivity results require a separate adapter and must not be silently pooled with Prosimos results.

## 6. Code and evidence trail

- Current project pins: `backend/requirements.txt` (Prosimos 2.0.6; SIMOD 5.1.6). These do not identify the model producers.
- Zenodo record/README for model provenance and BIMP-vs-Prosimos serialization: [record 12126071](https://zenodo.org/records/12126071); local archive MD5 `b9076dbcafb2cce12262d9c210d3bb10`.
- Legacy semantics/version boundary: [Prosimos 1.2.5 distribution code](https://github.com/AutomatedProcessImprovement/Prosimos/blob/bf348e17b96a190cd2d8b8be54f9cce3824bd4d2/prosimos/probability_distributions.py) and [Prosimos 1.2.6 release notes](https://github.com/AutomatedProcessImprovement/Prosimos/releases/tag/1.2.6). Model vectors are compatible with the legacy schema family; exact producer releases are not recorded.
- SIMOD 5.1.6 dependency metadata, for comparison only: [tagged `pyproject.toml`](https://github.com/AutomatedProcessImprovement/Simod/blob/56cd99f61f64e2b08656f88d617586eac2687416/pyproject.toml).
- G enables fixed TRD/AD extraction and dispatches distribution scaling: `backend/src/simulation_pipeline/run_simulation_pipeline.py` (around lines 327–330 and 508–519).
- Parameter extraction keeps at most the first four values and filters supported TRD families: `backend/src/simulation_pipeline/extract_parameters/extract_tasks_resources.py` (around lines 94–171).
- Arrival extraction also keeps at most the first four values: `backend/src/simulation_pipeline/extract_parameters/extract_arrival_distribution.py` (around lines 63–75).
- G's exact family parameter counts and fail-fast behavior: `backend/src/simulation_pipeline/convert_samples/restriction_utils.py` (around lines 101–160).
- G uses `scale` for task-resource and arrival distributions and the medium theta bounds: `backend/src/simulation_pipeline/convert_samples/convert_samples.py` (around lines 150–231); conversion functions are in `convert_tasks_resources.py` and `convert_arrival_distribution.py`.
- The writer rescales the stored parameter vectors and writes the resulting distribution parameters: `backend/src/simulation_pipeline/convert_samples/write_converted_samples.py` (around lines 678–719).
- `generate_only` exits after configuration files are written and before the simulator execution path: `backend/src/simulation_pipeline/run_simulation_pipeline.py` (around lines 518 onward; simulator call occurs later).
- Prosimos adapter and engine call: `backend/src/simulation_pipeline/simulation/prosimos_simulator.py` (lines 252 and 301 onward).
- BIMP adapter expects JSON and regenerates an annotated BPMN: `backend/src/simulation_pipeline/simulation/bimp_simulator.py` (lines 119–155) and `bimp_model_generator.py` (line 288 onward).
- Existing experimental settings, thresholds, deduplication observations, and runtime proxies: `G/Configuration_G_technical_report.md` (especially Sections 9.7–9.10).
- Dependency-level parser contract was verified in the active `.venv` via `pix_framework.statistics.distribution.DurationDistribution.from_dict` and `_generate_raw_sample`. Under unchanged input, the parser accepts the JSON structure for BPIC 2012 and CallCenter but interprets legacy vectors using current positions; it rejects `default` for AcademicCredentials and BPIC 2017. This parser check is distinct from the 54,505-record legacy-schema audit above.

## 7. Approved compatibility conversion, verification, and pilot

### 7.1 Adapter and generated-model integrity

The strict opt-in converter is `backend/src/simulation_pipeline/legacy_prosimos_compatibility.py`; it converts only the four approved Prosimos pairs and fails closed for unsupported/lossy cases. It converts task-resource, arrival, and timer-event distributions while preserving all other JSON fields. Converted JSON and copied BPMNs are separate from the source folder. The generated `BPS-models (2)/converted-prosimos-2.0.6/conversion_manifest.json` records source/output hashes and parser acceptance. Every copied BPMN hash equals its source hash, every converted JSON exactly matches the converter output, and all source files remained unchanged.

| Model | Current parser accepted | T20 variables | TRD rows | Gateway rows | Resource calendars | RN total levels in the 140-row design |
|---|---:|---:|---:|---:|---:|---|
| BPIC 2012 | 283 | 8 | 276 | 5 | 46 | 46, 49, 52, 55 (maximum increase 9) |
| BPIC 2017 | 416 | 10 | 408 | 9 | 102 | 102, 109, 115, 122 (maximum increase 20) |
| AcademicCredentials | 4,272 | 18 | 4,256 | 20 | 266 | 266, 284, 301, 319 (maximum increase 53) |
| CallCenter | 49,534 | 49 | 49,533 | 53 | 2,607 | 2,607, 2,781, 2,954, 3,128 (maximum increase 521) |

Across each model's 140-row T20 design and all six approved allocation seeds, all six groups generated. Calendar reductions retained at least two distinct integer levels, and four distinct total RN levels were realized for each model. The same RN totals occurred across allocation seeds, while resource identities/calendars and therefore scheduled capacity can still vary. These were in-memory transformation/feasibility checks, not 140-row simulations. Separate one-trajectory `generate_only=True` preflights wrote and parsed the seven configurations per model.

### 7.2 Distribution-law verification

The audit compared all **54,505** source records with the adapter output: 16,538 lognormal, 127 exponential, 33,546 gamma, 3,718 fixed, 278 `default`, 281 normal, and 17 uniform. There were zero mismatched converted records or bounds. The legacy and current conditional theoretical means, variances, and 5th/50th/95th percentiles matched for the restrictive test rows below; values are in the model's original time units.

| Family and restrictive row | Bounds | Conditional mean | Conditional variance | Conditional Q05 / Q50 / Q95 | 50,000-draw max empirical quantile gap (% of support) |
|---|---:|---:|---:|---:|---:|
| `fix` example 17 (fixed-zero rows also retained) | point 17 | 17 | 0 | 17 / 17 / 17 | Exact point mass |
| `default` BPIC 2017 | 2–166 | 84 | 2,241.333 | 10.200 / 84.000 / 157.800 | 0.109% |
| `norm` BPIC 2017 | 6,868–30,007 | 22,346.473 | 26,918,022.104 | 12,488.142 / 23,147.364 / 29,287.148 | 0.404% |
| `expon` BPIC 2017 User_83 | 891–1,256 | 1,063.178 | 11,038.203 | 906.584 / 1,058.061 / 1,234.481 | 0.302% |
| `uniform` BPIC 2017 | 34–613 | 323.500 | 27,936.750 | 62.950 / 323.500 / 584.050 | 0.109% |
| `gamma` BPIC 2017 User_143 | 12–155,775 | 12,578.074 | 661,837,823.173 | 19.945 / 1,297.091 / 71,765.353 | 1.473% |
| `lognorm` BPIC 2017 User_61 | 49–74 | 60.427 | 48.168 | 50.138 / 59.954 / 72.168 | 0.539% |

For these distribution families, the adapter preserves the conditional law, not the exact seeded draw sequence. Legacy Prosimos rejection-sampled without a retry limit. Current `pix-framework` samples in batches for at most 100 rounds and then fills any remainder using a fallback value. The most restrictive current raw acceptance probability across all converted records is 0.285463 (gamma); the corresponding per-draw probability of reaching the 100-round fallback is about `2.53e-15`. The most restrictive exponential example has old/current raw acceptance probabilities 0.125686/0.288236, respectively; the conditional distributions are mathematically identical by exponential memorylessness. The 50,000-draw comparisons are finite Monte Carlo checks, not claims of bitwise identity.

All **1,064** fixed-zero AcademicCredentials task-resource records remain `[0]` in the baseline and in every one of the seven G-pilot configurations. The other fixed values are also preserved. No duration distribution was replaced with a constant as a consequence of this adapter.

### 7.3 Baseline and one-trajectory G pilot

The approved smoke-test settings were 50 cases, one replication, simulation seed 100, allocation seed 13, one Morris trajectory (seven configurations), and the unchanged medium G settings. Here ACT/APT/AWT refer to Prosimos process-level `cycle_time`, `processing_time`, and `waiting_time`, respectively. Each model produced seven generated configurations and 42 process-KPI rows; no configuration had a recorded simulation failure. These small runs test execution and extraction only and provide no ranking or stability evidence. The one-trajectory design emitted coarse-calendar/RN warnings because T=1 cannot represent the complete four-level design; the separate T20 audit above is the relevant perturbation-feasibility check.

| Model | Baseline ACT / APT / AWT case counts (of 50) | G ACT count range (of 50) | G APT and AWT counts | Simulation failures | G simulation time / end-to-end pipeline time |
|---|---:|---:|---:|---:|---:|
| BPIC 2012 | 36 / 50 / 50 | 8–42 | 50 / 50 for every configuration | 0 | 5.90 s / 11.77 s |
| BPIC 2017 | 50 / 50 / 50 | 16–50 | 50 / 50 for every configuration | 0 | 2.43 s / 4.69 s |
| AcademicCredentials | 48 / 50 / 50 | 22–50 | 50 / 50 for every configuration | 0 | 4.49 s / 12.12 s |
| CallCenter | 50 / 50 / 50 | 50 | 50 / 50 for every configuration | 0 | 50.77 s / 130.44 s |

The ACT counts are a material failure, not harmless missing output: Prosimos' `KPIInfo.add_value` records a KPI only when its value is nonnegative. A case-level probe found negative ACT values in the three models with intermediate timer events, so the aggregate silently excludes those cases. A concrete BPIC 2012 case had an original timer completion at 2023-01-01 00:04:12 +02:00, but its event-list reference later showed 2023-02-10 06:00:34 +02:00. In the installed Prosimos 2.0.6 source, `TaskEvent.create_event_entity` assigns fields on the class and returns `cls` rather than a new event instance (`execution_info.py`, lines 77–95); `LogInfo.add_event_info` stores that reference in a trace's event list, and later KPI calculation reads its mutable fields (`simulation_stats_calculator.py`, lines 76–103). Runtime inspection found 136, 288, and 207 intermediate-event entries but only one distinct object identity in the 50-case BPIC 2012, BPIC 2017, and AcademicCredentials traces, respectively. Later timer events therefore overwrite the earlier event records, making timer intervals inconsistent with the trace completion times and corrupting the ACT calculation.

This issue is in the installed simulator's post-simulation event bookkeeping, not in the probability-law conversion or Configuration G. It prevents reliable ACT sensitivity estimates for the three timer-event models; changing the input timer distributions would conceal rather than solve it. The CallCenter model had no intermediate events and retained 50/50 ACT counts in every pilot configuration, but one trajectory cannot establish rankings. The optional event-level diagnostics exporter also failed to serialize the intermediate-event enum value for the three timer models; that is a separate diagnostics-output issue and did not cause the normal pilot runs to fail.

The one-microsecond compatibility correction in `backend/src/simulation_pipeline/simulation/prosimos_stats_compat.py` treats only a reversed interval of at most 1 μs as zero-length; larger reversals still raise. This addresses timestamp rounding seen in the initial smoke run and is covered by a focused test. It does not repair or mask the larger ACT defect above.

### 7.4 Updated computational estimate and recommendation

Measured simulation-only time for seven 50-case configurations was 5.90 s (BPIC 2012), 2.43 s (BPIC 2017), 4.49 s (AcademicCredentials), and 50.77 s (CallCenter). A simple linear extrapolation to 2,520 raw T20/K3 configuration–seed slots and 3,000 cases per slot gives approximately 35.4, 14.6, 26.9, and 304.6 serial-equivalent hours, respectively (about **381.6 hours total before deduplication**). This is a rough historical scaling proxy: it assumes case-count linearity, scales pilot per-configuration overhead, and does not model full-campaign chunk concurrency or deduplication; fixed overhead may therefore make it an overestimate. In particular, CallCenter's large model makes the previous historical 10–17-hour total estimate unsuitable as a budget. A K5 extension adds two thirds of the K3 slots (roughly 254.4 serial-equivalent hours under the same unverified scaling). **The CallCenter estimate in this preliminary total is superseded by the exact completed-run counts and measured runtime in Section 7.5; the remaining model projections are still planning estimates.**

**Recommendation:** retain the adapter, converted files, and Configuration G unchanged. Do not start the full campaign for BPIC 2012, BPIC 2017, or AcademicCredentials until a separate, narrowly scoped Prosimos event-record/KPI correction is reviewed and verified to preserve event timing and produce one valid ACT observation per simulated case. Do not treat their current ACT `mu*` or rankings as valid. CallCenter passed its preparation gates and the approved full evaluation is complete; its exact deduplication, observed runtime, timestamp audit, AWT zero analysis, and sensitivity results are in Section 7.5. No external Prosimos engine patch was applied; the only code adjustment was the documented 1-microsecond interval-rounding correction needed to complete the approved pilot.

### 7.5 CallCenter preparation and runtime benchmark

The T20 transformation audit described in Section 7.1 established that all six groups produce configurations across the 140-row design and six allocation seeds. It found four realized RN totals (2,607, 2,781, 2,954, and 3,128); the calendar audit established at least two realized integer levels, so calendar perturbations are non-frozen but discretized. The saved seven-configuration pilot provides direct checks of each group: all 49,533 task-resource rows change on the TRD edge without changing their distribution families; the 53 gateway branches change on the GW edge; the arrival and resource calendars change on their respective edges; and the RN group changes the resource profile. The AD distribution remains `fix` and its stored interval changes from 3.8667 to 4.4, so AD sensitivity here is deterministic arrival-spacing sensitivity, not stochastic inter-arrival variability. The converted model has 15,642 lognormal, 31,284 gamma, and 2,607 fixed task-resource rows; the baseline and pilot configurations have no fixed-zero task-resource rows.

The adjacent one-group pilot configurations change only their intended group at a tolerance of `1e-12`; the AD step has an incidental gateway field difference of only `5.55e-17`, which is floating-point roundoff. In the 500-, 1,000-, and 3,000-case benchmarks, all seven configurations produced zero AWT for samples 4–6 (the resource-calendar step and the subsequent arrival-calendar and arrival-distribution steps). These are valid zero values, not missing KPIs. This creates a structural-zero risk for AWT sensitivity interpretation; it does not by itself invalidate the parameter transformations or establish a full-design ranking.

The benchmark ran the seven saved one-group configurations (sample 0 plus one step for each of the six groups) with simulation seed 100, Prosimos 2.0.6, and two workers. All 21 pairs completed without simulation failures. Every pair had exactly the requested number of case rows; all six process KPI counts, including ACT/APT/AWT, equaled the case count. The diagnostic validator reported no errors, and all case start/end timestamps parsed and were ordered correctly. The first 500-case validation attempt used pandas' strict mixed-format inference and falsely rejected valid ISO timestamps with and without fractional seconds; all 500-case timestamps were then revalidated with `datetime.fromisoformat`. This was a validation-script issue, not a simulator or model error.

| Cases per benchmark simulation | Seven-pair batch wall time, 2 workers | Mean / median individual pair time | Pre-run T20/K3 projection using historical dedup proxy | With 25% planning margin |
|---:|---:|---:|---:|---:|
| 500 | 38.4 s | Not retained for the first batch | 2.61–3.22 h | 3.26–4.03 h |
| 1,000 | 38.1 s | 8.13 / 8.50 s | 2.59–3.20 h | 3.23–4.00 h |
| 3,000 | 46.3 s | 10.36 / 10.42 s | 3.14–3.89 h | 3.93–4.86 h |

These are preparation-stage projections and have been superseded by the exact completed-run counts and measured runtime below.

The approved full design used T20, four levels, Morris seed 100, 140 configurations per allocation, simulation seeds 100–102, 3,000 cases per pair, and allocation seeds 1, 7, 13, 29, 53, and 97. Configuration G's medium perturbations were unchanged. This gave 840 raw configuration/allocation slots and 2,520 raw simulation slots before exact deduplication (7.56 million raw cases). The earlier estimate used the unique-configuration range of 570–705 from prior T20 designs (BPIC 2012: 570; Sepsis: 630; BPIC 2013: 680; Production: 705), or 1,710–2,115 unique pairs; this was a planning proxy only and is superseded by the exact completed-run counts below.

The seven saved pilot configuration JSONs average about 29.8 MB each. The actual generated configuration chunks occupied 25.08 GB (23.36 GiB). Free space was 84.59 GiB after generation and 82.71 GiB after simulation and analysis.

An initial in-memory hash attempt stopped after allocation seed 1 and did not produce a deduplication result. Before the approved campaign was launched, the completed preparation used exact configuration hashes: 840 allocation/configuration slots reduced to 640 unique configurations, and 2,520 raw configuration–seed slots reduced to 1,920 unique simulation pairs. The run completed with zero failures and simulated 5,760,000 cases in 7,522.922 seconds (2 h 5 min 22.922 s) on two workers. The campaign and analysis artifacts are under `REC/callcenter_configuration_g_t20_k3_20261130`; the benchmark artifacts remain under `REC/callcenter_runtime_benchmarks_20261130`.

The full-design output audit parsed all 11,520,000 case timestamp fields and 27,226,542 event timestamp fields: none were missing or invalid; no case completed before it started; no event violated enabled/start/completion ordering; and the ISO timestamps agreed with the simulator-relative event times within 1 ms. The 1,920 unique pairs contained 9,075,514 event rows, all requested process KPI counts were complete, and no duplicate case IDs or event-to-case mismatches were found.

AWT is strongly zero-inflated in this design. Across the 5,760,000 cases, 5,250,435 (91.15%) had zero case waiting time. The process-level mean AWT was exactly zero in 1,368/1,920 unique pair outputs and in 1,818/2,520 design slots; 101 of the 140 Morris sample IDs had zero mean AWT across all 18 allocation/replication slots, while the other 39 were positive across all 18. Paired Morris comparisons show exact zero AWT effects for TRD, GW, and RN (all 360 comparisons per group). AC and RC effects occur only when the mean AWT changes between zero and positive (234/360 and 198/360 comparisons, respectively); AD changes the positive AWT magnitude in 54/360 comparisons without switching the zero/nonzero state. These are valid outcomes, not missing KPIs, but they make the AWT ranking a partial order with exact ties and make its positive-effect Morris intervals imprecise.

**Recommendation:** CallCenter completed the approved T20/K3 evaluation without changing Configuration G. Interpret AD as a deterministic interval parameter, and report the AWT zero region and exact ties transparently. The campaign supports conditional sensitivity findings but does not establish Morris-seed or trajectory-count stability; no K5, T40, alternate Morris seed, or additional CallCenter experiment was run. No external Prosimos engine patch was applied for this campaign.
