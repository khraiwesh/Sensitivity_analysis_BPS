# DAS-RP Real-Life BPS Models: Configuration G Assessment

## Status and decision

The downloaded DAS-RP repository contains three pre-discovered real-life Prosimos model pairs: BPIC 2019, Sepsis, and Road Traffic Fines (folder name `Trafic`). The repository uses the supplied BPMN and JSON as the traditional model; its runner copies the JSON unchanged to a `TRAD` output and adds discovered attributes and branch rules only to a separate `COND` copy.

The upstream repository is [orlenyslp/DAS-RP](https://github.com/orlenyslp/DAS-RP). The exact source commit used for the checks was not recorded in the historical notes; the model SHA-256 values in [`../models/model_manifest.json`](../models/model_manifest.json) are therefore required when retrieving those files.

All three BPMN/JSON pairs passed parser-only checks with the project's installed Prosimos 2.0.6. The approved calendar-resolution and complete-peeling correction is now implemented without changing the source models or Configuration G equations. Generation-only preflights reconstructed all three original calendars at 100% retention; all 1,120 generated JSON configurations passed Prosimos 2.0.6's JSON parser. No simulation was run.

**At the time of this static assessment, Sepsis had passed the generation-only calendar and six-group preflight but had not yet been cleared for simulation.** Subsequent approved Sepsis execution and sensitivity results are documented in Sections 12–14 of the [technical report](Configuration_G_technical_report.md). At 20-minute resolution its 25 resource calendars are nonempty and all meet the existing calendar-feasibility screen. BPIC 2019 and Road Traffic Fines also reconstruct without empty calendars at 12- and 30-minute resolution, respectively, but their declared fixed-zero arrival distributions leave AD structurally unchanged. Road Traffic Fines additionally has 29 coarse resource calendars under the unchanged medium G range.

The hourly-grid defect was an implementation choice, not a requirement of Configuration G's relative-calendar principle. The approved correction derives a model-specific grid from source calendar boundaries and peels until every slot is ordered; it rejects a residual unpeelable core rather than silently dropping slots. It preserves the 60-minute grid for ACR, BPIC 2012, BPIC 2013, BPIC 2017, and Production. The fixed-zero AD issue is separate: it is present in the supplied BPIC 2019 and Road Traffic Fines JSONs and is not changed by calendar resolution.

**Recommendation:** Sepsis is the strongest candidate for the next evaluation because its stochastic gamma arrival distribution remains perturbable and its generation preflight found all six groups variable. Keep BPIC 2019 and Road Traffic Fines separate as static compatibility checks unless a future study explicitly accepts their frozen AD and, for Road Traffic Fines, coarse RC effects. The staged Sepsis plan is in Section 8.8; no simulation is authorized or launched by this report.

## 1. Scope and model identification

The recursive inventory found three real-life BPMN/JSON pairs under `assets`, each with a matching ZIP event log. The repository README describes these as already-discovered BPMN/configuration models produced with SIMOD. In `src/scripts/runners/run_life.py`, the original configuration is copied to `*_TRAD.json`; a second copy receives discovered attributes and branch rules and is written as `*_COND.json`. The files reviewed here are the traditional base models, not the data-aware copies.

The other BPMN files in `assets` are the synthetic basic XOR/OR and data-attribute examples; they are not additional real-life BPS datasets. No other real-life model pair was found.

| Dataset | Traditional BPMN | Traditional simulation JSON | Event log |
|---|---|---|---|
| BPIC 2019 | `DAS-RP/assets/BPIC2019/BPIC2019.bpmn` | `DAS-RP/assets/BPIC2019/BPIC2019.json` | `DAS-RP/assets/BPIC2019/BPIC2019.zip` |
| Sepsis | `DAS-RP/assets/Sepsis/Sepsis.bpmn` | `DAS-RP/assets/Sepsis/Sepsis.json` | `DAS-RP/assets/Sepsis/Sepsis.zip` |
| Road Traffic Fines (`Trafic`) | `DAS-RP/assets/Trafic/Trafic.bpmn` | `DAS-RP/assets/Trafic/Trafic.json` | `DAS-RP/assets/Trafic/Trafic.zip` |

These are new datasets relative to the proposed ACR, BPIC 2012, BPIC 2017, and CallCenter set. The repository's JSON `process_model` field contains a producer-machine absolute path. The DAS-RP runner instead passes the local BPMN path explicitly; future Configuration G runs must likewise provide the local BPMN path and not rely on that embedded path.

## 2. Model characteristics and parameter coverage

Gateway counts below are BPMN node counts by type. The JSON contains probability tables for split gateways only; all listed probabilities are positive and each gateway's branch probabilities sum to one.

| Dataset | Activities | BPMN gateways (XOR / parallel / inclusive) | Intermediate timer events | Resources / profiles | Resource calendar definitions / periods | Arrival calendar periods | Task-resource duration rows and families | Arrival distribution | JSON event distributions |
|---|---:|---:|---:|---:|---:|---:|---|---|---|
| BPIC 2019 | 37 | 67 / 19 / 22 (108 total) | 0 | 311 / 12 | 5 / 78 | 15 | 5,482: gamma 3,119; fixed 1,825; lognormal 268; exponential 269; uniform 1 | Fixed at 0 | 32: gamma 26; normal 1; exponential 2; lognormal 2; uniform 1 |
| Sepsis | 16 | 22 / 4 / 7 (33 total) | 0 | 25 / 7 | 4 / 53 | 24 | 56: gamma 26; lognormal 21; exponential 5; uniform 3; fixed 1 | Gamma | 16: gamma 8; lognormal 5; exponential 1; normal 1; uniform 1 |
| Road Traffic Fines | 11 | 12 / 4 / 4 (20 total) | 0 | 29 / 2 | 2 / 14 | 7 | 121: gamma 83; lognormal 20; fixed 18 | Fixed at 0 | 10: gamma 6; lognormal 1; exponential 2; normal 1 |

The `resource_profiles` entries expand to 311, 25, and 29 distinct resource IDs, respectively. All have baseline amount 1, so RN has nonzero integer quantities to allocate. The task-resource rows cover every BPMN task in each model. Their stochastic families are supported by the current parser; fixed rows are point masses, not stochastic distributions.

### Six Configuration G groups

| Group | BPIC 2019 | Sepsis | Road Traffic Fines |
|---|---|---|---|
| **TRD** | Present. 3,657 stochastic rows; 348 nonzero fixed rows; 1,477 fixed-zero rows. The zeros cannot produce a duration effect. | Present. 55 stochastic rows and 1 fixed-zero row. | Present. 103 stochastic rows and 18 fixed-zero rows. |
| **AD** | Present as `fix [0]`; no effective perturbation is possible. | Present as gamma; meaningfully perturbable. | Present as `fix [0]`; no effective perturbation is possible. |
| **AC** | Present; Configuration G maps the schedule to 144 hourly slots. | Present; maps to 76 hourly slots. | Present but coarse; maps to 7 hourly slots, one per weekday. |
| **RC** | Present, but 9/311 resource schedules map to zero hourly slots; see Section 3. | Present, but 1/25 maps to zero hourly slots; see Section 3. | Not meaningfully represented: all 29/29 resource schedules map to zero hourly slots. |
| **GW** | 41 probability-bearing exclusive gateways, 127 paths, 86 positive-support ILR balances. | 12 probability-bearing exclusive gateways, 36 paths, 24 balances. | 9 probability-bearing exclusive gateways, 22 paths, 13 balances. |
| **RN** | Present for 311 resources, each baseline amount 1. | Present for 25 resources, each baseline amount 1. | Present for 29 resources, each baseline amount 1. |

The GW balance counts are based on positive-probability branches (`K - 1` balances per gateway). No zero-probability branch occurs in the supplied probability tables, and their path probabilities sum to one. The GW tables cover fewer nodes than the BPMN gateway totals because join gateways and other non-choice nodes do not have a probability row.

The row counts above are Configuration G parameter members, not independent Morris dimensions: Configuration G groups members by parameter group. The fixed-zero TRD/AD members can appear in the extracted tables but still have no output effect under multiplicative scaling.

## 3. Configuration G calendar compatibility

This section records the pre-correction compatibility diagnosis. The approved model-specific calendar-resolution and complete-peeling correction, and its verified outcome, are documented in Section 8.7. Before that correction, the G extractor built a weekly base calendar of 168 one-hour slots. It included a slot only when the entire slot lay within an original calendar period and did not use each model's `granule_size` to refine the grid. The DAS-RP models declare granules of 36 minutes (BPIC 2019), 40 minutes (Sepsis), and 30 minutes (Road Traffic Fines), and several resource schedules are composed only of sub-hour intervals.

The pre-correction `extract_parameters` path was run in memory with all six groups enabled. It produced these resource-calendar slot counts:

| Dataset | G resource-calendar rows (one per resource) | Resources with zero mapped slots | Mapped weekly hours per resource |
|---|---:|---:|---|
| BPIC 2019 | 311 | 9 | 268 at 93 h; 33 at 102 h; 1 at 15 h; 9 at 0 h |
| Sepsis | 25 | 1 | 17 at 38 h; 6 at 46 h; 1 at 12 h; 1 at 0 h |
| Road Traffic Fines | 29 | 29 | All at 0 h |

The empty-calendar consequence was verified in the writer: an empty slot list became `time_periods: []`, and G wrote a per-resource calendar and assigned it to that resource. Thus, enabling RC would erase the represented availability of the zero-slot resources in a generated model. For Road Traffic Fines, this applied to every resource. This was a Configuration G representation limitation, not evidence that the original Prosimos calendars were invalid.

Before the correction, AC did not have the same total failure: the weekly hourly extraction found 144, 76, and 7 slots. Those counts and the statement that exact Morris-level diagnostics had not yet been generated are historical; the model-specific AC results are now reported in Section 8.7.

This pre-correction diagnosis motivated the approved model-specific resolution approach. Do not silently round source schedules to hours or replace the original models; the correction now preserves the source calendars while retaining the unchanged relative-retention method.

The original resolution analysis and fixed-zero arrival/event-distribution findings are documented in this section. The approved implementation and its implications for earlier datasets are reported in Section 8.7.

## 4. Prosimos compatibility and timer-event issue

### Parser and distribution schema

The installed Prosimos version is 2.0.6. For each dataset, both `parse_json_sim_parameters` and `parse_simulation_model` completed successfully. The JSON parser expanded all resource pools, calendars, task-resource distributions, gateway choices, arrival calendars, and event-distribution records without a schema exception.

All three files use current-schema families (`fix`, `gamma`, `lognorm`, `expon`, `uniform`, and `norm`) with the parameter forms consumed by Prosimos 2.0.6. No `default` family or legacy SciPy-style parameter vector was found, so the previously implemented legacy adapter is not required. This is parser-level compatibility evidence; it does not replace a baseline or G simulation pilot.

The downloaded DAS-RP folder has no `.git` metadata. Its `pyproject.toml` refers to Prosimos by the Git revision name `update_rules`, rather than a fixed commit or release. Therefore the exact Prosimos commit used for the DAS-RP paper cannot be established from this local copy. The current 2.0.6 parser acceptance is verified independently of that historical version.

### Timer-event defect and dangling event distributions

All three BPMNs have zero `intermediateCatchEvent` elements, zero timer definitions, and zero event-based gateways. Therefore the previously observed Prosimos 2.0.6 mutable `TaskEvent` timer-event bug is not expected to affect these BPMN structures: the timer-event execution path is absent.

There is a separate model-consistency warning: the JSONs contain 32, 16, and 10 `event_distribution` records, respectively, but **none of their `event_id` values matches any BPMN element ID**. Prosimos accepts these records into its event-distribution map, but the supplied BPMNs have no event-based/timer nodes referencing them. They appear unconnected and should not be treated as active event-duration parameters without further provenance. This does not trigger the known timer-event bug, but should be documented and checked before any claim about their intended semantics.

## 5. Computational complexity and comparison

The prior CallCenter model has 19 activities, 30 exclusive gateways, 2,607 resources, and 49,533 task-resource rows. In its earlier 50-case smoke pilot, a seven-configuration G run took about 50.77 seconds of simulation time; that pilot is not a full sensitivity evaluation.

| Dataset | Relative model-size proxy vs CallCenter | Likely campaign cost (unmeasured) |
|---|---|---|
| BPIC 2019 | 37 activities and 108 total gateways, but about 12% of CallCenter's resources and 11% of its task-resource rows. | Less resource/distribution payload than CallCenter, but substantially more activities and control-flow nodes. Do not infer runtime from row counts alone. |
| Sepsis | 16 activities, 33 total gateways, 25 resources, and 56 task-resource rows. | Strong candidate for a lower-cost evaluation; generation-only calendar and group preflights now pass, but simulation runtime and KPI behavior remain unmeasured. |
| Road Traffic Fines | 11 activities, 20 total gateways, 29 resources, and 121 task-resource rows. | Small model payload, but AD is structurally frozen and all 29 resource calendars are coarse under the unchanged medium G range. It no longer loses the calendars after the correction; low cost does not remove the remaining limitations. |

No DAS-RP simulations were run, so no runtime estimate is claimed. Runtime depends on control flow, event counts, resource scheduling, and case volume as well as model size. The prior CallCenter smoke runtime is only a comparison point, not a basis for a precise scaling estimate.

## 6. Dataset recommendation and next steps

1. **Sepsis - prioritize for the proposed campaign, subject to approval.** It is a new healthcare process with 16 activities, 25 resources, a stochastic gamma arrival distribution, full-support gateway probabilities, and relatively small task-resource payload. Its original calendars and all six parameter groups pass generation-only checks at 20-minute resolution. Simulation and KPI extraction have not been tested; use the staged plan in Section 8.8.
2. **BPIC 2019 - retain as a static compatibility model unless limitations are explicitly accepted.** It adds a large procurement process and rich gateway structure. Its calendars are now preserved at 12-minute resolution, but AD remains fixed at zero and four resource calendars are coarse under the unchanged medium G range.
3. **Road Traffic Fines - do not use as a main six-group replacement without an explicit limitation decision.** Its calendars are now preserved at 30-minute resolution, but fixed-zero AD is inert and all 29 RC calendars are coarse. It remains computationally attractive, but low cost does not remove these methodological limits.

**Decision for the proposed main evaluation:** Sepsis is the best candidate to replace Production, but only after approval of the staged campaign; it has passed generation-only checks, not simulation. BPIC 2019 and Road Traffic Fines should remain separate or be analyzed with their fixed-zero AD and coarse RC limitations stated explicitly. The calendar issues are implementation corrections, not changes to the perturbation principle.

## 7. Integrity and evidence trail

The original files were read only. SHA-256 fingerprints of the reviewed BPMN and JSON files:

| File | SHA-256 |
|---|---|
| `assets/BPIC2019/BPIC2019.bpmn` | `c3171740a2b0c0670acfacac982bacf1ae2d3185c58ad3310458bfcd62bc4903` |
| `assets/BPIC2019/BPIC2019.json` | `e5aba3cfbbc9975349904d408a39112302b44a2b5e41a8acd787f08da1b896fb` |
| `assets/Sepsis/Sepsis.bpmn` | `96a30c79d00012fe0af00215838c0dfafd11c2e44b519f7155617692200e52b2` |
| `assets/Sepsis/Sepsis.json` | `24b3a29d3b544bf0c93f2d1e9fd6eabefd0e92e8c569b4c41e4848ff60e17529` |
| `assets/Trafic/Trafic.bpmn` | `d5908c02a21ac5961f372a9fadb7e9843f8759b5c4dd8deea570d4fba49656d6` |
| `assets/Trafic/Trafic.json` | `6e4a25b1a7795945cfc327b2bae03391f7aaf14b4982b83b65946460728e1ec2` |

Evidence sources inspected:

- DAS-RP `README.md`: identifies BPIC 2019, Sepsis, and Trafic as the real-life examples and describes the supplied BPMN/configuration as already discovered with SIMOD.
- DAS-RP `src/scripts/runners/run_life.py`: loads the base JSON twice, leaves the `TRAD` copy untouched, and adds attributes/branch rules to the `COND` copy.
- DAS-RP `pyproject.toml`: points at Prosimos Git revision `update_rules`.
- Current G extraction and conversion: `backend/src/simulation_pipeline/extract_parameters/build_base_calendar.py`, `extract_arrival_calendar.py`, `extract_resource_calendars.py`, and `extract_parameters.py`.
- Current G model writer: `backend/src/simulation_pipeline/convert_samples/write_converted_samples.py`, including `slots_to_periods` and per-resource calendar reconstruction.
- Current Prosimos parser and event path: `backend/.venv/Lib/site-packages/prosimos/simulation_properties_parser.py` and `control_flow_manager.py`.

For the original inventory and root-cause checks, all checks were static/parser or in-memory extraction checks; no original model was modified and no simulations were launched. The subsequently approved calendar-code correction and generation-only checks are reported in Sections 8.7–8.8.

## 8. Calendar resolution, zero inter-arrivals, and event-distribution references

This section records the original calendar diagnosis and source-model behavior. Its pre-correction implementation findings are superseded by Sections 8.7–8.8, which document the approved correction and generation-only evidence. No simulation results are reported.

### 8.1 Why the original extractor used hourly slots

Before the approved correction, `build_base_calendar()` created 168 weekly slots of one hour each. Both calendar extractors selected only slots wholly contained in an input period; they did not use the model's declared `granule_size`. The implementation history shows the hourly grid was introduced in commit `976fb8c` on 2025-11-13 and the daily coverage was expanded in `8c3d16f` on 2025-11-27. No methodological justification for one-hour slots is recorded in those changes or in the Configuration G retention equation. The hour was therefore an implementation resolution, not a mathematical requirement of the relative-calendar perturbation method.

For Configuration G, a calendar with `H` baseline slots and maximum reduction `f` targets retained fraction `r = 1 - f + f z`, where `z = (u - 0.05)/0.90`. It then retains an integer number of slots, using ceiling rounding and at least one slot for any nonempty baseline. Changing the slot duration while retaining this formula, the same `f`, and the same slot-selection principle preserves the perturbation principle. It does not preserve the *realized* perturbations when the number and duration of slots change.

### 8.2 Exact schedule resolutions and consequences

The table gives the greatest common time quantum that aligns the source arrival- and resource-calendar period boundaries for each model. The end-of-day sentinel `23:59:59.999000` is treated as 24:00. These quanta and maximum period lengths were calculated from the supplied JSON boundaries; the old-dataset row reflects the prior audit of the exact five Configuration G inputs.

| Model(s) | Exact boundary quantum | Weekly slots at that quantum | Longest daily contiguous interval in slots | Resource calendars mapped to zero by the pre-correction 60-minute grid |
|---|---:|---:|---:|---:|
| ACR, BPIC 2012, BPIC 2013, BPIC 2017, Production | 60 minutes | 168 | At most 24 in the inspected daily calendars | 0 in the prior audit |
| BPIC 2019 | 12 minutes | 840 | 120 | 9/311 |
| Sepsis | 20 minutes | 504 | 68 | 1/25 |
| Road Traffic Fines | 30 minutes | 336 | 2 | 29/29 |

Consequently, 15 minutes is not an exact common choice: it fails to align BPIC 2019's 12-minute and Sepsis's 20-minute boundaries. Five minutes aligns Sepsis and Road Traffic Fines but not BPIC 2019. The coarsest uniform quantum that aligns all eight datasets is 2 minutes (5,040 slots per week); a one-minute grid also works but is finer than necessary for the inspected boundaries.

An exact grid was necessary but **not sufficient before the peeling correction**. The pre-correction `_peel_categories_24()` performed exactly 12 rounds (24 phases), after which any remaining 2-core was omitted from the peel order. The base neighbor graph is a sequence of adjacent slots within each day: the 12-round limit could peel a 24-slot daily path, but not a longer fine-grid path. A direct, simulation-free check of that implementation peeled all 24 nodes of a 24-slot path, only 24 of 25 nodes in a 25-slot path, and only 24 of a 120-slot path. BPIC 2019 has source periods of up to 120 slots at 12-minute resolution; Sepsis has periods of up to 68 slots at 20-minute resolution. Road Traffic Fines' longest source period is only two 30-minute slots, so this particular depth limit did not affect its periods. Section 8.7 verifies complete peel orders under the corrected routine.

The pre-correction arrival-calendar peel order did not append omitted 2-core slots. Resource-calendar ordering had a special append for missing slots that overlap the arrival peel order, but its non-overlapping slots still used the fixed-depth peel. A 100%-retention setting (`u = 0.95`, hence `r = 1`) can reproduce every original active slot and its boundaries only with a complete order. The corrected routine now verifies completeness and the 100%-retention tests compare generated weekly intervals to source calendars; results are in Section 8.7. The G minimum-one-slot rule alone does not repair slots omitted from an incomplete peel order.

Under the old hourly mapping, the Sepsis resource most affected was resource `B`, in `Role 5_profile`, assigned to `node1`, `node19`, and `node3`. Its original `Role 5_profile_calendar` consists of:

| Day | Original interval |
|---|---|
| Monday | 08:00-08:40 |
| Tuesday | 08:00-08:40 |
| Wednesday | 08:40-09:00 |
| Thursday | 08:00-08:40 |
| Friday | 08:00-08:40 |
| Saturday | 08:00-08:40 |
| Sunday | 08:00-08:40 |

That is 260 minutes (4 hours 20 minutes) per week, but no interval contains a complete one-hour slot, so the pre-correction extractor gave this resource zero slots. At the corrected 20-minute resolution, it is represented; the source JSON was not invalid.

### 8.3 Implementation correction versus methodology change

**A schedule-aligned grid and a complete peel order are implementation corrections** if they change only calendar representation and ensure every baseline slot participates in the existing ordering/selection process, while keeping Configuration G's retained-fraction equation, perturbation range, integer rounding rule, and ordered slot-selection principle unchanged. Together, they can preserve source calendars and eliminate the empty calendars caused by the present coarse grid. They would not make calendar perturbations physically identical to duration, gateway, or resource-number changes; realized retained time and its rounding must still be reported.

There are two defensible ways to choose the grid, with different consequences:

1. **Per-model exact grid:** use 60 minutes for the five previously evaluated datasets, then 12 minutes for BPIC 2019, 20 minutes for Sepsis, and 30 minutes for Road Traffic Fines. The peel depth must be sufficient for the longest contiguous slot component (or otherwise guarantee a complete order). This preserves the old datasets' current grid and their prior generated calendar perturbations, subject to a generated-configuration regression check. It avoids rerunning the old five datasets, but calendar quantization is not uniform across datasets and should be disclosed.
2. **One common 2-minute grid:** gives every inspected dataset the same calendar time quantum and exactly represents all source boundaries. It also requires a complete peel order over the longer daily components. It changes the number of available slots and the rounding/peel outcomes for the five old datasets. Their existing sensitivity results would remain valid for the old 60-minute method, but cannot be treated as results from the common-grid method; reruns would be needed for a strictly uniform-resolution comparison.

Applying a finer grid globally would affect previous AC/RC perturbations and could change KPI values and rankings. The approved per-model correction keeps the old five at 60 minutes, and exact extraction and generated-JSON comparisons verify their previous calendar inputs and results remain reusable (Section 8.7). A common 2-minute grid remains an alternative only if a future scientific claim requires uniform time resolution; that choice would change the old five datasets' realized calendar perturbations and require a separately approved regeneration and rerun.

### 8.4 Fixed-zero arrival distributions: declared value and execution meaning

The original BPIC 2019 and Road Traffic Fines JSONs both declare `arrival_time_distribution` as `fix` with value `0.0`. This is not a value introduced by Configuration G or by the DAS-RP `TRAD`/`COND` split: `run_life.py` loads the supplied JSON separately for both copies, writes the traditional copy without changing it, and applies discovered attributes/branch rules only to the conditional copy. Under G's positive multiplicative scaling, zero remains zero, so these models' AD group has no effective perturbation.

Prosimos execution makes the consequence more specific than “the arrival calendar schedules one case per opening.” In Prosimos 2.0.6, `SimDiffSetup.next_arrival_time()` samples the inter-arrival duration and adds the wait returned by `arrival_calendar.next_available_time()`. `RCalendar.next_available_time()` returns zero when the requested time is already within an open interval. `SimulationEngine.generate_all_arrival_events()` repeatedly adds this result to the next case's arrival time. Therefore, with a zero inter-arrival and an open arrival calendar, consecutive cases can be scheduled at the same timestamp; if the current time is outside the calendar, the first case waits until the next opening, after which zero gaps can again place subsequent cases at that same time. The calendar is an eligibility window, not a rule that spreads zero-gap cases across successive days.

The event-log check below uses the first `Start_Time` per case as a *case-start proxy*, not a directly observed case-arrival timestamp. It retains equal timestamps rather than deduplicating them:

| Model | Cases | Distinct first-event start timestamps | Cases in tied timestamps | Zero adjacent gaps | Positive-gap median | Additional observation |
|---|---:|---:|---:|---:|---:|---|
| BPIC 2019 | 60,740 | 13,892 | 54,012 | 46,848 | 120 seconds | Positive gaps also occur; minimum positive gap is 60 seconds. |
| Road Traffic Fines | 36,883 | 1,586 | 36,834 | 35,297 | 24 hours | Every case's first `Start_Time` is 23:00; positive gaps range from 1 to 4 days. |

These ties are consistent with substantial simultaneous starts in the logs, and Road Traffic Fines' all-23:00 starts match its daily 23:00-24:00 arrival window. They do **not** establish that the fixed-zero parameter was selected intentionally or that the resulting simulator schedule reproduces the observed distribution of distinct dates. In particular, the positive gaps show timing variation that a point mass at zero does not represent. The correct provenance conclusion is bounded: the supplied models explicitly encode zero inter-arrival time, but the DAS-RP copy does not contain the exact SIMOD version, discovery configuration, or run log needed to determine why that output was selected. The JSON's embedded output paths include a `20240524` run directory, while the repository's `pyproject.toml` names Prosimos by the mutable branch `update_rules`, not a pinned commit. The current branch tip resolves to Prosimos commit `3bfc460` (2024-08-10), which postdates that output-directory date; it verifies the present branch behavior, not necessarily the exact historical producer revision.

Accordingly, do not call the zero arrivals a Configuration G transformation bug, but do not assume the baseline arrival process is adequate either. Before using BPIC 2019 or Road Traffic Fines for a six-group evaluation, obtain the original discovery settings/model provenance if available and validate the baseline arrival behavior. Do not replace `fix [0]` with a fitted distribution without establishing the original semantics and receiving approval. Sepsis has a stochastic gamma arrival distribution and does not have this specific AD limitation.

### 8.5 Unmatched event-distribution IDs

The supplied JSONs contain 32 BPIC 2019, 16 Sepsis, and 10 Road Traffic Fines event-distribution records, and none of their `event_id` values matches a BPMN element ID. The three BPMNs have no intermediate timer events, timer definitions, or event-based gateways. Prosimos parses event distributions into an ID-keyed map, but the event-duration lookup is used by event-based routing; there are no corresponding nodes or references in these BPMNs. These records are therefore not active event-duration parameters for the inspected models and do not invoke the previously identified timer-event execution path. Their provenance remains unknown, and they should not be added to Configuration G parameter coverage. This finding is separate from the calendar problem and from fixed-zero arrivals.

### 8.6 Next steps and remaining limitations

The approved correction and generation-only checks are complete; the evidence is summarized in Section 8.7. The extension uses model-specific grid resolutions, so the five earlier datasets remain on their historical 60-minute grid. The original source calendars and G retention equation are unchanged.

For BPIC 2019 and Road Traffic Fines, treat AD as structurally frozen and require a separate baseline-arrival suitability decision. Do not replace `fix [0]` with a fitted distribution without establishing the original semantics and receiving approval. Sepsis has a stochastic gamma arrival distribution and does not have this specific AD limitation.

### 8.7 Implemented correction and verification

The consolidated Configuration G methodology, backward-compatibility evidence, and staged Sepsis plan are also in the [technical report's Section 12](Configuration_G_technical_report.md#12-approved-model-specific-calendar-resolution-and-sepsis-preflight).

The boundary quantum is the greatest common divisor of source calendar boundary offsets and 60 minutes; the 60-minute anchor prevents a coarser-than-historical grid. The end-of-day sentinel `23:59:59.999000` is normalized to 24:00 for this calculation. The resulting grids are 60 minutes for ACR, BPIC 2012, BPIC 2013, BPIC 2017, and Production; 12 minutes for BPIC 2019; 20 minutes for Sepsis; and 30 minutes for Road Traffic Fines. Sepsis's declared `granule_size` is 40 minutes, but its actual calendar boundaries have a 20-minute common quantum, so the calendar boundaries—not that field—determine the grid.

The calendar peel routine now continues degree-0/degree-1 removal until the induced calendar graph is empty and explicitly fails if a residual 2-core remains. For old hourly calendars, the same seeded order is retained. The change is limited to calendar representation and peel completeness; the relative-retention equation, perturbation magnitudes, ceiling rounding, minimum-one-slot rule, ordered selection, resource allocation, and source JSONs were not changed.

**Backward compatibility was checked against the exact five prior model inputs.** All five inferred 60-minute grids reproduce the pre-change extraction payloads exactly: base slots, arrival/resource slot sets, and peel orders. A generation-only comparison at Morris seed 100, one trajectory, medium G, and allocation seeds `1, 7, 13, 29, 53, 97` produced 210 sample JSON configurations (5 datasets × 6 allocations × 7 configurations); all 210 were byte-identical before and after the correction. This directly compares representative generated JSONs rather than regenerating every historical T20 file. Since full calendar extraction tables and seeded peel orders are identical and no other conversion was changed, the prior T20 configurations retain the same calendar intervals, realized calendar perturbations, and resource allocations and remain reusable. No simulation was run.

| Model | Resolution | Weekly slots | Baseline arrival slots | Resource entries | Empty baseline resource calendars | T20 generation-only configurations | JSON parser accepted |
|---|---:|---:|---:|---:|---:|---:|---:|
| Sepsis | 20 min | 504 | 228 | 25 | 0 | 840 across six allocations | 840/840 |
| BPIC 2019 | 12 min | 840 | 720 | 311 | 0 | 140 | 140/140 |
| Road Traffic Fines | 30 min | 336 | 14 | 29 | 0 | 140 | 140/140 |

For each model, the 100%-retention conversion reproduced the source arrival and all assigned resource-calendar intervals exactly when compared as weekly interval sets. Every generated resource calendar remained nonempty; all arrival and resource peel orders contained every baseline slot. The parser is the installed Prosimos 2.0.6 parser; this does not verify simulation execution or KPI extraction.

Sepsis's preflight used the unchanged medium-G settings, T20, Morris seed 100, and allocation seeds `1, 7, 13, 29, 53, 97`. All six groups produced changing configurations. For its 228-slot arrival calendar, realized slot counts were `183, 198, 213, 228`; against intended retention fractions `0.8000, 0.8667, 0.9333, 1.0000`, realized fractions were `0.8026, 0.8684, 0.9342, 1.0000`. Across 25 resource calendars with 13–159 baseline slots, 21,000 generated resource-calendar comparisons stayed at or above the intended fraction under ceiling rounding; mean absolute deviation was 0.0060 and maximum deviation was 0.0667. All 25 calendars met the existing “adequate” screen (at least two distinct reduced levels); none was frozen or coarse.

For RN, Sepsis has 25 baseline resource instances, a maximum increase of five under `resource_quantity_f=0.20`, and four realized totals (`25, 27, 28, 30`) across the T20 designs and allocation seeds; all six allocation diagnostics passed the existing integer-level screen. TRD and AD changed across the design while retaining the source distribution families; GW probabilities changed under the existing ILR transformation. These are parameter-generation results, not estimates of KPI sensitivity.

BPIC 2019 and Road Traffic Fines were statically generated at T20 using allocation seed 13. The original `fix [0]` arrival distribution was unchanged in all 140 configurations for each model, so AD remains structurally frozen. BPIC 2019 had four coarse resource calendars; Road Traffic Fines had all 29 coarse. Neither model produced an empty calendar, but these limitations remain relevant to any scientific ranking.

### 8.8 Staged Sepsis sensitivity-analysis plan

The plan keeps the existing medium G ranges unchanged (`trd_f=ad_f=rc_f=ac_f=resource_quantity_f=0.20`, gateway Aitchison step `0.23`), four Morris levels `[0.05, 0.35, 0.65, 0.95]`, and the six fixed allocation seeds above. A T20 trajectory has seven configurations; T40 is a verified nested extension adding 20 trajectories. One slot is a configuration–simulation-seed pair, before exact deduplication. No stage below has been run as a simulation.

| Stage | Design and purpose | Simulation seeds / replications | Allocation seeds | Raw slots | Expected unique pairs and serial-equivalent runtime |
|---|---|---|---|---:|---|
| 0 — smoke gate, only after approval | Morris seed 100; baseline plus one T1 G trajectory (seven configurations); 50 cases/configuration; validate ACT/APT/AWT and runtime, not rankings | `100–102` / K3 | Baseline plus allocation seed `13` for G | Up to 24 | Up to 24 unique pairs; roughly 8–20 seconds of simulation time by existing 50-case BPIC 2012/BPIC 2017 pilot rates, plus setup. Not a Sepsis runtime measurement. |
| 1 — primary | Morris seed 100, T20, 3,000 cases; report ACT/APT/AWT, conditional and allocation-aware indices, intervals, all allocation comparisons, and realized perturbations | `100–102` / K3 | `1, 7, 13, 29, 53, 97` | 2,520 | Planning proxy: 1,710–2,115 unique pairs and about 9.9–29.7 serial hours after deduplication; raw, before deduplication, about 14.6–35.4 hours. |
| 2 — replication comparison, conditional on Stage 1 screens and separate approval | Reuse the exact T20 configurations; extend K3 to K5 and compare rankings and response uncertainty | Add `103–104` / K5 total | Same six | 1,680 additional | Planning proxy: 1,140–1,410 unique pairs and about 6.6–19.8 serial hours after deduplication; raw about 9.7–23.6 hours. |
| 3 — Morris-seed check, only if design uncertainty remains decision-relevant | Independent Morris seed 200, T20 at the selected replication count (K5 if Stage 2 is run) | K5: `100–104` | Same six | Up to 4,200 | Up to 4,200 unique pairs without demonstrated reuse; if prior allocation deduplication recurs, roughly 2,850–3,525 pairs, 16.5–49.5 serial hours. |
| 4 — trajectory extension, only if the existing precision screen is flagged and strict ranking is needed | Nested T20-to-T40 extension of Morris seed 100 at K5; verify the T20 prefix before reuse | K5: `100–104` | Same six | 4,200 additional | Up to 4,200 unique pairs; planning proxy 2,850–3,525 after allocation deduplication, about 16.5–49.5 serial hours. |
| Optional — replication extension | Add K5-to-K8 at T20 only if K3/K5 comparisons remain unstable and the result is needed | Add `105–107` / K8 total | Same six | 2,520 additional | Planning proxy 1,710–2,115 unique pairs; about 9.9–29.7 serial hours after deduplication. Requires separate approval. |

The unique-pair ranges are not Sepsis measurements: they use the observed 1,710–2,115 unique-pair range from earlier six-allocation T20/K3 validation datasets. Runtime is extrapolated from 50-case simulation times of 2.43 seconds for seven BPIC 2017 configurations and 5.90 seconds for seven BPIC 2012 configurations, assuming linear scaling to 3,000 cases. Sepsis has not been benchmarked; fixed overhead, event counts, execution parallelism, and actual deduplication may change these estimates. Create and validate a canonical JSON/seed manifest before simulation and replace the proxy with measured Sepsis smoke runtime after approval.

Analyze K3 versus K5 with the unchanged screens in the Configuration G technical report: compare every allocation-specific and allocation-aware ranking; flag changed leaders, top-three overlap below 3/3, POA below 13/15, or a relevant top-three effect changing by more than 20% under the existing 10%-of-largest floor. Report per-replication results separately. Apply the existing trajectory-precision rule (95% bootstrap half-width over 25% of positive `mu*`, or the top-two gap no larger than the sum of half-widths) before considering T40. Report all 15 allocation pairs; if allocation dependence persists, report it rather than implying more replications or trajectories will remove it. Exact ties remain ties. Passing a screen is not proof of convergence or allocation invariance.

The first approved simulation should be Stage 0. Stages 1–4 and optional K8 are not automatically authorized; their continuation should be decided from observed evidence and cost. No BPS source files, Configuration G settings, or evaluation thresholds were changed for this assessment.
