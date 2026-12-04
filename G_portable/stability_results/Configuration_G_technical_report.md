# Configuration G: Parameter Perturbation Methodology, Calibration, and Robustness Evaluation

**Evidence status:** the originally reported development scores in Sections 6 and 8 use an earlier calendar guard that left a separate iterator defect. The final correction and complete offline reassessment are in Sections 9.4–9.6; their results supersede the numerical findings in those sections. All four T80 designs and the range and allocation/replication campaigns were reassessed using saved event traces, not new simulations. The failed BPIC 2012 smoke was authenticated and reconstructed offline under both KPI corrections. The approved independent T20/K3 validation and its subsequently approved K3-to-K5 extension are complete; the initial results are in Section 9.7 and the direct K3/K5 analysis is in Section 9.9. That K5 extension completed 3,910 new pairs with zero failures; at that earlier checkpoint no T40/T80 extension had been approved or launched. Sections 9.8–9.10 analyze saved results only. The approved model-specific calendar-resolution correction, Sepsis Stage 0, and Sepsis Stage 1 T20/K3 and K3-to-K5 results are documented in Sections 12–14. Sepsis Stage 1 completed 1,890 unique pairs, and its K5 extension added 1,260 pairs for seeds 103 and 104 with zero failures; the combined K5 dataset contains 3,150 unique pairs. Section 18 records an offline audit finding that 80 corrected trajectory-comparison fields in a packaged combined table do not reproduce from the corrected Morris indices; the source table is preserved, and a reconciled copy is provided. The subsequently approved T40/K3 extension for BPIC 2012, Sepsis, and CallCenter is complete and verified in Section 20; no further Morris-seed or T80 extension was launched. Counts describe configuration–simulation-seed pairs, not individual cases, unless stated otherwise.

## Executive summary

* **Reviewer concern:** The concern arose from the original percentile-based implementation: it applied an inverse CDF and wrote a fixed duration for selected parameters, removing that distribution's per-execution variability. Configuration G instead scales the supported distribution parameters and retains their stochastic family; other factors and remaining sources of randomness are treated separately.
* **Methodological improvements:** Configuration G provides six explicit parameter groups, baseline-relative duration and calendar/capacity changes, ILR-based gateway perturbations, and a consistent grouped Morris design. Calendar resolution and KPI accounting corrections addressed implementation defects without changing the perturbation equations. The transformations are verified, but their effects are not physically identical across factor types.
* **Recommended settings:** Use the common completed **T20/K3** design for direct comparison of the five selected datasets: medium G, four levels, Morris seed 100, 3,000 cases, simulation seeds 100–102, and six allocation seeds (`1, 7, 13, 29, 53, 97`). For separately approved new evaluations, **K5** (seeds 100–104) is a practical option when affordable: leaders persisted in the completed BPIC 2012 and Sepsis K3/K5 comparisons, but K5 is not a proven optimum or stability guarantee.
* **Five-dataset findings:** In the common T20/K3 comparison, TRD leads APT in ACR, BPIC 2017, BPIC 2012, and CallCenter; GW leads Sepsis APT. RC leads ACT/AWT in ACR, BPIC 2017, and Sepsis, while AC leads them in BPIC 2012 and CallCenter. At T40, CallCenter ACT/AWT instead have RC ahead of AC, with overlapping bootstrap intervals; both groups remain in the top three. Leaders are often more stable than complete rankings; CallCenter AWT has an exact three-group zero-effect tie.
* **Limitations:** Allocation and seed dependence remain, Morris bootstrap precision is flagged, and full-rank stability is not guaranteed. Two Morris designs and T80 were evaluated only for ACR and BPIC 2017; the other three have one design at T20 and T40 across six allocations. CallCenter has no K5 result, and ACR/BPIC 2017 K5/K8 comparisons cover only one allocation. Findings do not establish population-level stability or generalize automatically to other models or simulators.
* **Scientifically supportable conclusion:** The revised paper can claim that Configuration G preserves supported stochastic distributions and gives transparent, model-conditional estimates of influential parameter groups under the tested ranges, allocations, designs, and seeds. It should not claim universal rankings, equal physical perturbation across groups, optimal experimental settings, or convergence of every sensitivity index. Final corrected results and verified artifact locations are retained in Sections 16 and 17; this summary changes documentation only.

## 1. Research problem and conclusions

The original ICPM implementation transforms a sampled percentile through a duration or inter-arrival distribution's inverse CDF and writes the result as a `fix` distribution. Thus, for those selected parameters, repeated executions use a point mass rather than the original stochastic distribution. Other sources of simulation randomness can remain. The criticism that the original method removes duration-distribution variability is technically well founded; it does not mean the whole simulation becomes deterministic. See the legacy branches in [task conversion](../backend/src/simulation_pipeline/convert_samples/convert_tasks_resources.py), [arrival conversion](../backend/src/simulation_pipeline/convert_samples/convert_arrival_distribution.py), and the [configuration writer](../backend/src/simulation_pipeline/convert_samples/write_converted_samples.py).

The original ranges are also heterogeneous: a percentile-based duration change, a calendar reduction, a probability-vector change, and an integer resource change do not have a common physical unit. Original calendar conversion additionally normalizes using the observed sample-column extremes, and the legacy resource-number mapping uses a fixed integer range rather than the original capacity. Equal input coordinates therefore did not establish equal operational perturbations.

Configuration G addresses these issues by preserving each supported duration-distribution family, defining explicit baseline-relative ranges for duration, calendar and capacity factors, and using log-ratio geometry for branching probabilities. Its six grouped factors are **TRD** (task–resource distributions), **AD** (inter-arrival distribution), **RC** (resource calendars), **AC** (arrival calendar), **GW** (gateways), and **RN** (resource numbers). It makes perturbations *transparent and more comparable by defined measures*, not physically identical or universally equivalent.

**Final corrected findings.** Medium G gives transparent, plausible scalar-group perturbations but is not an empirically optimal universal setting. The final calendar correction materially changes ACT/APT scores and some leaders, particularly BPIC 2017 APT; AWT is unchanged in the audited sequential development traces. Range, design and allocation can change rankings. Resource Numbers retains substantial allocation dependence, so its mean conditional `mu*` across six allocations must be reported with allocation-specific values. The development K3/K5/K8 comparison retains each leader in its investigated seed-13 design, but does not prove three replications universally sufficient. In independent validation, K5 retained all nine allocation-aware leaders but did not uniformly improve replication-ranking agreement; all nine K5 trajectory-precision screens remain flagged, and BPIC 2013 AWT's near-zero groups remain tied for interpretation. The dataset-by-KPI classifications and recommendations are in Section 9.10; see also Sections 9.5, 9.7 and 9.9.

## 2. Transformation specification

### 2.1 Design coordinates and controls

The implementation extracts the discovered simulation JSON and BPMN, creates a grouped Morris design in `[0.05, 0.95]`, broadcasts a common group coordinate to non-gateway entries, converts values, and writes a complete simulator JSON for each design row. For each of six groups, one step is taken per trajectory, giving `7T` configurations. Gateway uses multiple isometric log-ratio (ILR) coordinates, jointly grouped. ACR's design has 23 columns and BPIC 2017's 17, but both have six factors. The four-level grid is `0.05, 0.35, 0.65, 0.95`; a grouped coordinate step is 0.60, corresponding to `2/3` of the full 0.90 interval.

Define `z = (u - 0.05)/0.90`. For a Morris step, `|Δz| = 2/3`. The physical transformation uses actual `u` or `z` as specified below. The sampled values are design coordinates, **not** per-execution duration draws. Entry points are [sampling](../backend/src/simulation_pipeline/sampling/morris_sampling.py), [group definitions](../backend/src/simulation_pipeline/sampling/merge_parameter_tables.py), [pipeline](../backend/src/simulation_pipeline/run_simulation_pipeline.py), and [conversion dispatcher](../backend/src/simulation_pipeline/convert_samples/convert_samples.py).

```text
Discovered BPMN + JSON -> extract six factor tables -> persisted grouped Morris design
                       -> G conversions -> one complete simulator JSON per design row
                       -> Prosimos replications -> corrected case/event/process KPIs
                       -> mean KPI by configuration -> grouped Morris -> ranks and intervals
                                            /-> separate per-replication Morris analyses
```

| Group | Low | Medium | High | Interpretation |
|---|---:|---:|---:|---|
| TRD `f` | 0.10 | 0.20 | 0.30 | Total width of multiplicative distribution-scale interval |
| AD `f` | 0.10 | 0.20 | 0.30 | Same, for inter-arrivals |
| RC `f` | 0.10 | 0.20 | 0.30 | Maximum nominal fractional reduction of availability |
| AC `f` | 0.10 | 0.20 | 0.30 | Same, for arrival availability |
| GW `rho` | 0.115 | 0.230 | 0.460 | Aitchison distance per grouped Morris step, per perturbable gateway |
| RN `f` | 0.10 | 0.20 | 0.30 | Maximum total resource-instance increase, subject to integer flooring |

These are study settings, not hardcoded mathematical optima. Allocation seed is **13** in the reference and range studies. G validates finite magnitude bounds, positive baseline resource amounts, positive gateway support where applicable, and complete grouped-factor selection; see [configuration_g.py](../backend/src/simulation_pipeline/configuration_g.py) and [resource conversion](../backend/src/simulation_pipeline/convert_samples/convert_resource_numbers_g.py).

### 2.2 TRD and AD: distribution-preserving scaling

For either group, with its own `f`,

`theta(u) = 1 - f/2 + f z`, and the configured distribution is that of `Y = theta X`.

All entries in the group receive the same multiplicative factor for a given configuration. The extractor reads each task/resource distribution from `task_resource_distribution` and the inter-arrival distribution from `arrival_time_distribution`; G explicitly includes original `fix` distributions. The writer emits the same supported family with scaled parameters, not a sampled fixed quantile. Prosimos uses the resulting distribution during simulation; originally fixed distributions remain fixed. Unsupported families are reported by extraction and should not be silently claimed to be covered. See [task extraction](../backend/src/simulation_pipeline/extract_parameters/extract_tasks_resources.py), [arrival extraction](../backend/src/simulation_pipeline/extract_parameters/extract_arrival_distribution.py), [scaling helper](../backend/src/simulation_pipeline/convert_samples/restriction_utils.py), and [writer](../backend/src/simulation_pipeline/convert_samples/write_converted_samples.py).

| Family and stored parameters | G output |
|---|---|
| `fix [value]` | `[theta value]` |
| `uniform [min, max]` | `[theta min, theta max]` |
| `expon [mean, min, max]` | All three multiplied by `theta` |
| `norm [mean, std, min, max]` | All four multiplied by `theta` |
| `gamma`, `lognorm [mean, variance, min, max]` | Mean and bounds multiplied by `theta`; variance by `theta²` |

For positive `theta`, scale-family shape and coefficient of variation are preserved; standard deviation scales by `theta` and variance by `theta²`. Example: a gamma with stored mean 100, variance 400 and bounds [20, 200] at medium `u=0.95` has `theta=1.1`, producing mean 110, variance 484 and bounds [22, 220]. At `u=0.05`, `theta=0.9`. The theoretical elementary-step scale change is `(2/3)f`, or 6.67%, 13.33%, 20.00% of baseline at low, medium, high. This is a relative scale change, not the percentage change in each random duration draw.

An original point mass of 10 becomes 11 at `theta=1.1`; an original zero remains zero. Audited ACR contains 1,127 fixed task–resource entries (970 zero, 157 positive); BPIC 2017 has 43 (one zero, 42 positive). No task–resource entries were reported unsupported in the audited configurations. These counts do not imply that every executed activity is fixed.

### 2.3 RC and AC: bounded, discretized availability

For baseline count `H` of available discretization slots and group-specific `f`, the nominal retained fraction is

`r(u) = 1 - f + f z`; `H'(u) = min(H, max(1, ceil(H r(u) - 1e-9)))`.

The saved peel order selects the final `H'` baseline slots; removed slots are not moved to new times. RC applies the shared group coordinate to each resource calendar; AC applies it to the arrival calendar. The ceiling protects the nominal retained-fraction floor but makes small changes coarse or impossible. The parameter called `working_hours` counts discretized slots; actual weekly hours are computed from slot durations and should not automatically be equated to slot count. See [resource calendars](../backend/src/simulation_pipeline/convert_samples/convert_resource_calendars.py), [arrival calendar](../backend/src/simulation_pipeline/convert_samples/convert_arrival_calendar.py), and [calendar diagnostics](../backend/src/simulation_pipeline/configuration_g.py).

Example: with 10 equal one-hour baseline slots and `f=0.20`, the endpoints retain 8 and 10 slots. With only 2 slots the minimum is `ceil(1.6)=2`, so no reduction is possible. A calendar is **frozen** when the saved design realizes no reduced level, **coarse** when it realizes only one distinct reduced level, and **adequate** when it realizes at least two; “insufficient” is frozen plus coarse. This is a resolution diagnostic, not a measure of economic importance or a claim that the full resource factor is frozen.

### 2.4 GW: positive-support ILR perturbation

For each gateway, take its positive baseline probabilities `p⁰`, with `K` positive branches, `d=K-1`, and an orthonormal Helmert basis `B` with `K` rows and `d` columns. For gateway-balance vector `u_g`:

```
v⁰ = Bᵀ log(p⁰)
v(u) = v⁰ + [rho / (delta_u sqrt(d))] (u_g - 0.5)
p(u) = softmax(B v(u))
```

Here `delta_u=0.60` for the recorded four-level design. When all `d` coordinates change jointly by magnitude `delta_u`, their Euclidean ILR displacement is exactly `rho`; this is the Aitchison distance on the positive support. Structural-zero branches remain zero, probabilities on the positive support stay positive and sum to one, and a single-positive-branch gateway remains fixed. Numerical underflow is rejected rather than silently changing support. See [gateway implementation](../backend/src/simulation_pipeline/configuration_g.py) and [gateway dispatcher](../backend/src/simulation_pipeline/convert_samples/convert_gateways.py).

The transformation is **affine in ILR coordinates followed by softmax**, not an inverse-normal CDF. For a binary baseline `(0.8, 0.2)`, medium `rho=0.23` gives approximately `(0.7581, 0.2419)` at `u=0.05`, the baseline at `u=0.5`, and `(0.8362, 0.1638)` at `u=0.95`. The endpoint-to-endpoint Aitchison distance is `0.23 × 0.90/0.60 = 0.345`; a Morris step is 0.23. The midpoint is a mathematical baseline reference, not one of the recorded four grid levels.

Equal Aitchison steps do **not** imply equal percentage-point, total-variation, case-flow, or KPI effects: those depend on the baseline composition and model. All gateway balances are perturbed together in the GW factor; the output is a grouped effect, not independent attribution to individual gateways.

### 2.5 RN: baseline-aware integer capacity

Let baseline amounts be positive integers `n_i`, with total `C=sum(n_i)`. For maximum fractional increase `f`, the code sets

`Kmax = floor(f C)` and `K(u) = floor(Kmax z + 0.5)`, clipped to `[0,Kmax]`.

A seeded permutation of `C` baseline-capacity slots is generated once. Resource `i` occurs `n_i` times; the first `K(u)` slots receive one additional instance each. Thus the exact total is `C+K(u)`, final amounts remain positive integers, allocations are nested, and across random seed choices expected slot selection is proportional to baseline amount. For a fixed seed the allocation is deterministic and may affect calendar-weighted capacity differently from another seed.

Example: for ten amount-one resources, `f=0.20`, `Kmax=2`; `u=0.05`, `0.5`, `0.95` produce 0, 1, 2 additions. Which resources receive them depends on the fixed seed. The design is **one-sided**: baseline capacity is not decreased. ACR has 561 and BPIC 2017 105 amount-one baseline resource entries. Small totals can make `Kmax=0` or collapse several levels. Diagnostics record amounts, changed entries, and scheduled resource-hours; integer counts alone do not measure effective service capacity. See [resource-number conversion](../backend/src/simulation_pipeline/convert_samples/convert_resource_numbers_g.py).

### 2.6 Morris estimand and comparison

For trajectory `t` and group `g`, the project validates SALib's absolute grouped effect as `|Y_after-Y_before| / delta`, with normalized Morris `delta=4/(2(4-1))=2/3`. The physical coordinate difference is 0.60 because the common bounds span 0.90. Scalar-group signed effects align the sign with the coordinate direction; `mu*` is the mean absolute effect, `mu` its signed mean, and `sigma` its sample standard deviation. For the multi-coordinate GW group, classical `mu` and `sigma` are undefined in this reporting; `mu*` is retained. The reported `mu*` is in KPI units per normalized design step, **not** a derivative per hour, resource, or probability point. Do not multiply it again by a physical range as an assumed correction. See [morris_analysis.py](../backend/src/sensitivity_analysis/morris_analysis.py).

For each configuration `i` and fixed allocation `a`, the primary response is the mean over simulation replications, `Ȳ_(a,i) = (1/R) sum_r Y_(a,i,r)`; the completed allocation study uses simulation seeds 100–102. Morris is applied to this mean response separately for each allocation. The allocation-aware extension in Section 8.5 then averages those conditional `mu*` values, not the individual-replication `mu*` values. Separately analyzing each replication and averaging its `mu*` gives a different estimand: averaging occurs after the absolute value. It is not a pooled confidence interval. CIs below are reported 95% SALib confidence intervals `mu* ± mu_star_conf`; overlap or non-overlap is descriptive and is not a formal test of ranking differences.

Pairwise ordering agreement is the proportion of the 15 group pairs with the same ordering; Spearman compares six ranks; top-one asks whether the leader matches; top-three overlap counts shared members out of three. These summaries do not establish causal equivalence.

## 3. Development and calibration

The following are historical development alternatives; their simulations and original analyses predate the final KPI correction and are **not corrected evidence for the final method**.

| Alternative | Investigated distinction | Limitation relevant to G |
|---|---|---|
| A | Original percentile/inverse-CDF-to-fixed mapping; original calendar rescaling | Removes within-distribution stochasticity; heterogeneous, sample-dependent physical ranges |
| B | Corrected calendar normalization | Still broad and distribution-to-fixed |
| C / C-fixed | Restricted duration and calendar ranges; C-fixed applies ceiling calendar rounding | Calendar rounding/frozen levels; restricted fixed durations do not preserve distributions |
| D | Restricted gateway deviations, retaining valid probability sums | Absolute probability changes and exact-zero outcomes make log-ratio comparison difficult; some gateway steps unchanged |
| E | Scale distributions rather than write point masses | Preserves stochasticity; additional cross-group range and gateway design still needed |
| F | Controlled fixed value `theta × baseline mean` | Controls the mapping but intentionally discards within-distribution variability |
| G | Distribution scaling, corrected ceiling calendars, positive-support ILR, baseline-aware seeded capacity | Explicitly comparable measures with remaining dimensional, discrete and allocation limitations |

Historical A/E/F comparisons should not be described as proving that stochasticity never affects sensitivity: results are specific to their design and are pre-correction. The earlier five-group ACR pilot and deterministic ILR calibration artifacts are development precursors, not six-group robustness results. The exploratory ILR convention based on log-scale bounds yielded approximately 0.0363/0.0745/0.1149 for `f=0.1/0.2/0.3`; the subsequently tested gateway sweep deliberately used `0.115/0.230/0.460`, not those earlier three values. The recorded sweep tests a halving and doubling of the selected 0.230 reference. Neither rule equates the operational effect of a gateway with a duration or calendar change.

The full range campaign uses 12 profiles per dataset: `TRD_low/high`, `AD_low/high`, `RC_low/high`, `AC_low/high`, `GW_low/high`, `RN_low/high`. Each changes only the named factor while the other five stay medium. With the common medium reference, these comparisons assess **one-factor-at-a-time range robustness in the surrounding medium background**, not all combinations of low and high ranges. The design was specified before examining favorable corrected results.

## 4. Experimental inventory and provenance

All full Configuration G campaigns below use Prosimos, ACR and BPIC 2017 only, 3,000 cases per configuration/replication, and the documented start time `2023-01-01T00:00:00+02:00`. Replications use simulation seeds 100–102 unless otherwise stated. The original discovered models and original campaign results are preserved.

| Campaign | Original planned slots / executions | Current evidence status |
|---|---|---|
| A–F exploratory ACR pilots, including C-fixed | Seven five-group variants × 120 × 3 = 2,520 stored result rows; A results reused in the A/E/F comparison; historical pilot files are not bundled and are indexed as external artifacts in [`archive_manifest.json`](archive_manifest.json) | Historical, pre-correction; actual execution attempts and unique executions across all campaigns are not established by row counts |
| Six-group medium pilot | 2 datasets × 140 × 3 = 840 slots | Original 840 pre-correction outputs; corrected T20 reference is the verified seed-100/T80 prefix |
| Low/high range | 24 profiles × 140 × 3 = 10,080 slots; medium reference is separate | Corrected and analyzed; reuse accounting below |
| Allocation seed | 2 datasets × 5 alternatives × 140 × 3 = 4,200 slots; seed 13 reference separate | Corrected and analyzed: 3,135 new unique pairs and 1,065 reused slots |
| Morris trajectory/design | 2 datasets × 2 designs × 560 × 3 = 6,720 slots; original seed-100 T20 prefix reused | All four T80 profiles recovered; T20/T40 are verified nested prefixes, not separate independent runs |
| Extra replications | 2 datasets × 140 × 5 seeds 103–107 = 1,400 slots, plus corrected reference seeds 100–102 | Corrected and analyzed for nested 3/5/8 replications |
| Deterministic grouped Sobol integration | N=64 and 128 generated/validated for each development dataset | Engineering preflight only. Separate 512-sample, 100-case smoke per dataset tested IDs/analysis path; **not** a full Sobol or scientific Sobol result |

The original follow-up runner recorded **11,480 new executions**: 4,200 allocation, 5,880 T80 after 840 original medium-prefix reuse, and 1,400 extra-replication runs. These are historical attempts/results, not corrected KPI evidence. See follow-up runner (historical source script not bundled) and `G/alloc`, `G/morris`, `G/reps`.

The four T80 corrected profiles have **6,720 accepted pair artifacts**. The corrected range campaign adds **8,706 new unique pairs** (4,401 ACR; 4,305 BPIC 2017), and allocation/replication recovery adds **4,535**, giving **19,961 accepted corrected pairs** across these explicitly listed campaigns. The latter count includes the two successful follow-up smoke pairs and excludes reused slots, historical attempts and any other unlisted runs. This is not a count of all simulator attempts: failed diagnostic writes, control replays and earlier pilots are separate. Range accounting is:

| Range coverage | Slots or pairs |
|---|---:|
| Low/high original profile slots | 10,080 |
| Low/high slots reusing corrected medium | 1,182 |
| Remaining low/high slots | 8,898 |
| Duplicate slots within remaining low/high | 192 |
| New unique low/high recovered pairs | 8,706 |
| Including 840 medium slots: total slots / unique verified pairs | 10,920 / 9,546 |

The distinction between 1,182 reused **slots** and unique source artifacts matters. For every recovered pair, provenance records the full configuration digest, seed, original sample mapping and sidecar hashes. Full analyses and verification summaries are in the local unsynchronized recovery root:

`REC/perturbation_range_t20/analysis`

The historical range README and pre-correction final report are not bundled. Their artifact identifiers and status are represented in [`archive_manifest.json`](archive_manifest.json). Corrected T80 seed-100 artifacts are indexed under `REC/ACR/seed100_t80` and `REC/BPIC_2017/seed100_t80`; BPIC seed 200 is under `REC/BPIC_2017/seed200_t80`, while ACR seed 200 is under `WORK/G/REC/ACR/seed200_t80`. A prior artifact-validation interruption is not itself a Prosimos simulation failure.

## 5. Realized perturbation comparability

The following are mean absolute group Morris steps as a percentage of the original baseline for scalar quantities, and Aitchison distances for GW. They describe the saved corrected range analysis and do not claim a common physical metric. Calendar results use actual scheduled weekly hours; RN uses total instance count here, not calendar-weighted added hours.

| Dataset | Group | Low | Medium | High |
|---|---|---:|---:|---:|
| ACR | TRD / AD | 6.67% | 13.33% | 20.00% |
| ACR | RC | 6.52% | 15.23% | 21.78% |
| ACR | AC | 6.42% | 13.28% | 19.61% |
| ACR | RN | 6.60% | 13.37% | 19.96% |
| BPIC 2017 | TRD / AD | 6.67% | 13.33% | 20.00% |
| BPIC 2017 | RC | 7.21% | 14.07% | 21.28% |
| BPIC 2017 | AC | 6.57% | 13.25% | 19.28% |
| BPIC 2017 | RN | 6.67% | 13.33% | 20.00% |
| Both | GW, Aitchison | 0.115 | 0.230 | 0.460 |

The calendar averages can differ from theoretical `(2/3)f` because each calendar is rounded and actual selected slot durations differ. RN allocation also affects scheduled working hours: the original medium diagnostic reported mean baseline-relative RN resource-hour steps of approximately 12.09% for ACR and 11.93% for BPIC 2017. This is a different quantity from the instance-count percentages in the table.

| Resource-calendar resolution | Low frozen / coarse | Medium frozen / coarse | High frozen / coarse | Total calendars |
|---|---:|---:|---:|---:|
| ACR | 11 / 4 | 4 / 7 | 3 / 4 | 561 |
| BPIC 2017 | 0 / 2 | 0 / 0 | 0 / 0 | 105 |

In ACR medium, 11/561 individual resource calendars have fewer than two reduced levels. A frozen calendar does not respond to RC changes; a coarse calendar responds at limited resolution. This can attenuate or distort the realized collective perturbation compared with a smooth nominal range. It does not show that the entire RC effect is unreliable, nor does the count alone quantify KPI bias. The same medium ACR counts occur in both Morris designs, so the counts alone do not explain their differences.

## 6. Historical stability results before the final calendar correction

The numerical results in this section use the earlier calendar guard and are retained for provenance. They are superseded by Sections 9.4–9.5 wherever they concern KPI scores or rankings; perturbation magnitudes are unaffected by KPI accounting.

### 6.1 Simulation-seed stability

Each cell summarizes the three pairwise comparisons of per-replication rankings for one corrected T80 design. `POA` and `rho` are means; leader is agreement out of three pairwise comparisons; top-three is the minimum shared count. These are replication-level results, not Morris analysis of a pooled mean.

| Dataset | Morris seed | KPI | Mean POA | Mean rho | Same leader | Min top-three |
|---|---:|---|---:|---:|---:|---:|
| ACR | 100 | ACT | 0.956 | 0.962 | 3/3 | 2/3 |
| ACR | 100 | APT | 0.911 | 0.905 | 3/3 | 3/3 |
| ACR | 100 | AWT | 0.956 | 0.962 | 3/3 | 2/3 |
| ACR | 200 | ACT | 0.956 | 0.962 | 3/3 | 2/3 |
| ACR | 200 | APT | 0.956 | 0.962 | 3/3 | 3/3 |
| ACR | 200 | AWT | 1.000 | 1.000 | 3/3 | 3/3 |
| BPIC 2017 | 100 | ACT | 1.000 | 1.000 | 3/3 | 3/3 |
| BPIC 2017 | 100 | APT | 0.911 | 0.924 | 3/3 | 3/3 |
| BPIC 2017 | 100 | AWT | 0.911 | 0.924 | 3/3 | 2/3 |
| BPIC 2017 | 200 | ACT | 1.000 | 1.000 | 3/3 | 3/3 |
| BPIC 2017 | 200 | APT | 0.911 | 0.924 | 1/3 | 2/3 |
| BPIC 2017 | 200 | AWT | 0.956 | 0.962 | 3/3 | 3/3 |

These T80 profiles evaluated only three simulation seeds; their agreement does not establish that three replications are sufficient, and BPIC 2017 seed-200 APT has a clear leader instability. The separate T20 eight-seed study is in Section 8.

### 6.2 Independent Morris designs and T80 sensitivity

Primary analysis below uses the mean of three corrected KPIs before computing Morris. The comparison uses only two independently seeded designs.

| Dataset | KPI | POA | Spearman | Same leader | Top-three overlap |
|---|---|---:|---:|---|---:|
| ACR | ACT, APT, AWT | 1.000 | 1.000 | Yes | 3/3 |
| BPIC 2017 | ACT | 1.000 | 1.000 | Yes | 3/3 |
| BPIC 2017 | APT | 0.800 | 0.771 | No | 2/3 |
| BPIC 2017 | AWT | 0.933 | 0.943 | No | 3/3 |

For BPIC 2017, the complete mean-KPI T80 `mu*` and 95% intervals (seconds per normalized Morris unit) are:

| KPI | Group | Seed 100 | Seed 200 |
|---|---|---:|---:|
| APT | RC | 766.56 [663.83, 869.28] | 661.63 [566.88, 756.38] |
| APT | TRD | 716.77 [677.27, 756.26] | 703.34 [671.99, 734.68] |
| APT | AC | 695.14 [615.17, 775.11] | 417.58 [371.74, 463.43] |
| APT | GW | 419.69 [352.20, 487.18] | 385.17 [318.63, 451.72] |
| APT | RN | 411.78 [343.76, 479.79] | 419.74 [348.87, 490.61] |
| APT | AD | 266.45 [228.12, 304.78] | 216.02 [183.64, 248.40] |
| AWT | RC | 2,373.97 [1,960.56, 2,787.39] | 1,448.93 [1,119.19, 1,778.67] |
| AWT | AC | 2,266.31 [1,876.34, 2,656.28] | 1,736.46 [1,424.29, 2,048.64] |
| AWT | AD | 826.27 [788.03, 864.51] | 739.23 [707.46, 770.99] |
| AWT | RN | 619.29 [505.00, 733.57] | 596.02 [501.23, 690.80] |
| AWT | GW | 63.87 [51.59, 76.15] | 68.88 [57.31, 80.45] |
| AWT | TRD | 58.63 [48.20, 69.06] | 57.37 [45.88, 68.87] |

APT swaps RC and TRD as leaders; AC changes materially and falls out of the top three. AWT swaps RC and AC as leaders while the top-three set is unchanged. Overlapping intervals for the APT leaders do not establish equivalence; the substantially different AC intervals warrant investigation rather than selective reporting.

For completeness, the remaining corrected mean-KPI T80 values are:

| Dataset | KPI | Group | Seed 100 | Seed 200 |
|---|---|---|---:|---:|
| ACR | ACT | RC | 10,524.70 [10,093.51, 10,955.90] | 10,085.15 [9,337.25, 10,833.05] |
| ACR | ACT | RN | 4,731.70 [4,394.72, 5,068.67] | 4,783.16 [4,418.90, 5,147.43] |
| ACR | ACT | AC | 3,344.46 [2,961.45, 3,727.46] | 3,788.25 [3,435.76, 4,140.75] |
| ACR | ACT | GW | 3,318.81 [2,909.54, 3,728.08] | 3,443.30 [3,044.12, 3,842.48] |
| ACR | ACT | AD | 1,256.05 [1,020.02, 1,492.09] | 1,045.08 [866.42, 1,223.74] |
| ACR | ACT | TRD | 917.86 [769.30, 1,066.42] | 1,009.52 [890.84, 1,128.20] |
| ACR | APT | TRD | 731.43 [710.85, 752.02] | 738.98 [717.96, 760.01] |
| ACR | APT | GW | 600.10 [537.86, 662.34] | 612.61 [551.11, 674.11] |
| ACR | APT | RN | 104.86 [90.71, 119.02] | 107.24 [90.78, 123.71] |
| ACR | APT | RC | 92.51 [78.34, 106.68] | 87.94 [74.60, 101.27] |
| ACR | APT | AD | 67.20 [56.40, 77.99] | 75.95 [64.93, 86.97] |
| ACR | APT | AC | 63.92 [53.58, 74.25] | 61.59 [51.13, 72.05] |
| ACR | AWT | RC | 10,465.42 [10,027.44, 10,903.40] | 10,023.15 [9,267.91, 10,778.40] |
| ACR | AWT | RN | 4,645.83 [4,303.45, 4,988.21] | 4,689.21 [4,318.90, 5,059.52] |
| ACR | AWT | AC | 3,370.69 [2,989.55, 3,751.83] | 3,809.11 [3,453.80, 4,164.42] |
| ACR | AWT | GW | 2,730.57 [2,375.92, 3,085.22] | 2,840.52 [2,488.36, 3,192.68] |
| ACR | AWT | AD | 1,259.41 [1,023.08, 1,495.73] | 1,023.32 [841.65, 1,204.98] |
| ACR | AWT | TRD | 625.67 [527.80, 723.54] | 559.54 [483.82, 635.27] |
| BPIC 2017 | ACT | RC | 2,997.72 [2,720.27, 3,275.17] | 2,063.25 [1,823.58, 2,302.92] |
| BPIC 2017 | ACT | AC | 2,619.45 [2,347.84, 2,891.07] | 1,840.79 [1,626.41, 2,055.18] |
| BPIC 2017 | ACT | AD | 1,075.41 [1,009.75, 1,141.06] | 877.59 [818.22, 936.97] |
| BPIC 2017 | ACT | RN | 746.44 [697.48, 795.41] | 765.56 [722.48, 808.64] |
| BPIC 2017 | ACT | TRD | 718.43 [676.83, 760.03] | 697.69 [660.39, 734.98] |
| BPIC 2017 | ACT | GW | 451.02 [378.29, 523.76] | 408.97 [336.47, 481.47] |

### 6.3 Nested trajectory convergence

The first 20 and 40 complete trajectories of each persisted T80 matrix were validated as prefixes, so these are **dependent nested** analyses using existing corrected simulations. T80 is a comparison reference, not truth.

| Dataset | KPI | Cross-design POA T20 / T40 / T80 | Mean absolute relative `mu*` difference from own T80: T20 / T40 |
|---|---|---|---|
| ACR | ACT | 0.933 / 0.867 / 1.000 | 8.30% / 4.10% |
| ACR | APT | 0.867 / 1.000 / 1.000 | 7.63% / 5.06% |
| ACR | AWT | 1.000 / 1.000 / 1.000 | 9.59% / 4.23% |
| BPIC 2017 | ACT | 1.000 / 1.000 / 1.000 | 5.55% / 5.99% |
| BPIC 2017 | APT | 0.800 / 0.867 / 0.800 | 6.15% / 6.27% |
| BPIC 2017 | AWT | 0.867 / 0.867 / 0.933 | 11.38% / 10.89% |

The `mu*` comparison averages six group-relative differences over two designs. CI widths generally narrow: mean T20/T80 ratios are about 1.83–2.02, and T40/T80 about 1.38–1.44. More trajectories improve precision in these comparisons but do not guarantee monotonically closer rankings or estimates. Cross-design POA for BPIC 2017 APT returns to 0.800 at T80; its top-three overlap is 2/3 at all three counts. For AWT the top-three set matches at all three counts, although the leader differs throughout.

Raw tables and structural checks are in `REC/seed100_vs_seed200_t80_analysis/trajectory_convergence`. Full T80 group values for both datasets, per-replication rankings, and independent-design comparisons are in the parent folder.

### 6.4 Corrected low/high range robustness

Each summary aggregates 12 low/high-versus-medium comparisons per dataset and KPI; top-three is the mean number of common groups out of three. These comparisons share the same T20 design and are not independent replications.

| Dataset | KPI | Mean POA [min, max] | Mean Spearman | Same leader | Mean top-three |
|---|---|---|---:|---:|---:|
| ACR | ACT | 0.928 [0.800, 1.000] | 0.929 | 11/12 | 2.50/3 |
| ACR | APT | 0.856 [0.800, 0.933] | 0.824 | 10/12 | 2.67/3 |
| ACR | AWT | 0.961 [0.867, 1.000] | 0.957 | 11/12 | 2.75/3 |
| BPIC 2017 | ACT | 0.933 [0.800, 1.000] | 0.919 | 11/12 | 2.75/3 |
| BPIC 2017 | APT | 0.817 [0.667, 0.933] | 0.729 | 5/12 | 2.58/3 |
| BPIC 2017 | AWT | 0.939 [0.733, 1.000] | 0.943 | 11/12 | 2.92/3 |

There are 13 leader changes in 72 comparisons: four ACR and nine BPIC 2017. BPIC 2017 APT is the least stable. In the two BPIC 2017 AD low/high comparisons, neither preserves the medium APT leader; AC, GW, RC, RN and TRD each preserve it in only one of two. Group effects and ranking changes can be mediated by the changed background and are not isolated causal effects on other factors.

The group-specific results below show mean POA across the two comparisons (low versus medium and high versus medium); parentheses give the number, out of two, retaining the medium leader.

| Dataset | Changed group | ACT | APT | AWT |
|---|---|---:|---:|---:|
| ACR | TRD | 1.000 (2) | 0.800 (1) | 1.000 (2) |
| ACR | AD | 0.900 (2) | 0.900 (2) | 1.000 (2) |
| ACR | RC | 0.933 (1) | 0.867 (2) | 0.967 (1) |
| ACR | AC | 0.900 (2) | 0.833 (2) | 0.933 (2) |
| ACR | GW | 0.933 (2) | 0.867 (1) | 0.933 (2) |
| ACR | RN | 0.900 (2) | 0.867 (2) | 0.933 (2) |
| BPIC 2017 | TRD | 0.900 (2) | 0.833 (1) | 0.967 (2) |
| BPIC 2017 | AD | 0.900 (2) | 0.867 (0) | 0.933 (2) |
| BPIC 2017 | RC | 0.967 (1) | 0.800 (1) | 0.833 (1) |
| BPIC 2017 | AC | 1.000 (2) | 0.733 (1) | 1.000 (2) |
| BPIC 2017 | GW | 0.900 (2) | 0.800 (1) | 0.933 (2) |
| BPIC 2017 | RN | 0.933 (2) | 0.867 (1) | 0.967 (2) |

Examples of **changed-group** `mu*` (95% confidence half-width), low / medium / high:

| Dataset | Group / KPI | Low | Medium | High |
|---|---|---:|---:|---:|
| ACR | TRD / APT | 411 ± 59 | 752 ± 39 | 1,088 ± 52 |
| ACR | RC / APT | 128 ± 34 | 64 ± 21 | 115 ± 35 |
| ACR | RN / ACT | 1,598 ± 452 | 4,408 ± 611 | 3,864 ± 655 |
| BPIC 2017 | AC / ACT | 1,061 ± 253 | 2,618 ± 529 | 1,999 ± 708 |
| BPIC 2017 | AC / APT | 170 ± 67 | 641 ± 168 | 991 ± 250 |
| BPIC 2017 | RN / APT | 87 ± 31 | 400 ± 125 | 614 ± 70 |

Non-monotonicity is not necessarily a failure: changing the transformation range changes the finite effect being measured. Complete 36-row changed-group low/medium/high tables with confidence half-widths, all-group comparisons, replication stability and realized steps are in `perturbation_range_t20/analysis/report.md` and the companion CSVs.

## 7. Calendar KPI issue, correction, and recovery

The discovered defect was in post-simulation calendar-based KPI calculation, not in the G perturbation equations. In the installed pix-framework/Prosimos path, the calendar iterator could attempt an absent weekday interval or produce invalid clipped intervals when an event begins outside a scheduled work interval. Zero-duration events could also trigger iteration unnecessarily. Invalid processing-time values could be dropped from KPI accumulation; ACR seed-200 sample 524, simulation seed 101 originally had 2,999 processing observations despite 3,000 simulated cases.

The historical project-owned wrapper returned no work interval for zero-duration events and otherwise advanced an off-schedule start before delegating to the upstream iterator. Following the additional defect described in Section 9.4, the [compatibility wrapper](../backend/src/simulation_pipeline/simulation/prosimos_calendar_compat.py) now intersects each activity interval with the actual scheduled periods instead of delegating. It is installed in [ProsimosSimulator](../backend/src/simulation_pipeline/simulation/prosimos_simulator.py) at simulation time, including worker processes; installed package files were not edited. The correction changes post-simulation accounting, not saved parameters, random seeds or scheduling. Boundary, worker, diagnostics and grouped-Morris tests are recorded in [backend/tests](../backend/tests/).

Recovery retains original JSON, BPMN, case count, seed, simulator and start time. Each corrected pair stores process KPIs plus event and case Parquet sidecars and a hash manifest. Validation checks original controls and file hashes, 3,000 unique cases, six finite nonnegative per-case metrics, complete process KPI counts and consistency with aggregates. The detailed analysis preserves both original and corrected KPI changes, `mu*`, confidence intervals and rankings; it does not impute missing cases. The uncorrected 2,999-observation value has a different denominator and must not be interpreted as a like-for-like average.

| T80 corrected profile | Pairs with any aggregate change | Corrected pairs / all counts 3,000 | Original count 2,999 |
|---|---:|---:|---:|
| ACR seed 100 | 1,680 / 1,680 | 1,680 / yes | 0 |
| ACR seed 200 | 1,680 / 1,680 | 1,680 / yes | 1 |
| BPIC 2017 seed 100 | 25 / 1,680 | 1,680 / yes | 0 |
| BPIC 2017 seed 200 | 30 / 1,680 | 1,680 / yes | 0 |

For ACR seed 200, median absolute changes in cycle, processing and idle averages were approximately 29.44 seconds; waiting and two other idle aggregates were unchanged. BPIC 2017 seed 200 had only 11 changed averages per cycle/processing/idle metric, with maximum average shift about 1.2 seconds; some affected pairs differed only in totals. Mean-KPI T80 rankings remained unchanged by the correction in both seed-200 profiles; ACR had a per-replication APT rank swap. Maximum absolute mean-KPI `mu*` changes were about 4.735 for ACR and 0.0225 for BPIC 2017. These facts do not justify assuming every unrecovered profile is unaffected.

The original T20 range report gave ACR APT mean POA 0.922; the corrected value is 0.856. In the corrected medium ACR APT reference, AC `mu*=64.17 [47.88,80.46]` and RC `63.84 [42.61,85.06]` are nearly tied, so a small ordering swap influences rank agreement. Again, CI overlap does not establish equivalence.

An early ACR recovery had 21 diagnostic-writer failures caused by serializing event enum values; corrected replays of the same configurations/seeds succeeded and the failure log remains in the external artifact archive. BPIC seed-200 recovery had an interrupted artifact-validation attempt; 80 pairs were validated and reused, and the completed recovery recorded no simulator failures. The range recovery recorded no failures; its full attempt for 8,704 pairs took 24,257 seconds (6 h 44 min), excluding earlier preflight and final analysis.

## 8. Historical allocation and replication robustness before the final calendar correction

The numerical results in this section use the earlier calendar guard. The allocation-aware estimands and experimental designs remain applicable, but use the recalculated results in Section 9.5 rather than these historical scores and rankings.

### 8.1 Design, reuse and completion

The original allocation experiment has five alternative seeds `1, 7, 29, 53, 97` against corrected reference seed 13, using the same T20 design and simulation seeds. Extra replications use the same reference configurations with seeds 103–107. Existing original outputs cannot be treated as corrected even where their counts appear complete.

Every saved ACR/BPIC allocation and extra-replication configuration was canonical-hashed and compared with corrected reference configurations, with JSON ordering also checked for reuse. The completed workflow checked original controls and hashes and validated reused manifests, Parquet data, case/event diagnostics and source-to-destination mappings. All 840 seed-13 reference pairs were revalidated, and the final analysis verified each of the 5,375 unique input pairs. Per-pair process counts are 3,000 and case-level metrics are validated against the diagnostics and aggregates. The immutable plan and output hashes are recorded in the local recovery root below.

| Dataset | Study | Original slots | Corrected reused slots | New unique pairs |
|---|---|---:|---:|---:|
| ACR | Five allocation seeds | 2,100 | 450 | 1,650 |
| BPIC 2017 | Five allocation seeds | 2,100 | 615 | 1,485 |
| ACR | Extra five replications | 700 | 0 | 700 |
| BPIC 2017 | Extra five replications | 700 | 0 | 700 |
| **Both** | **Total** | **5,600** | **1,065** | **4,535** |

Each ACR allocation profile has 30 matching configurations × three seeds = 90 reused slots; each BPIC profile has 41 × three = 123. These repeat the **same 90 ACR and 123 BPIC corrected source pairs** across the five profiles, hence 213 distinct source pairs support 1,065 slots. All 140 extra-replication configurations match the corrected reference configurations, but **not their simulation seeds**, so none of those 1,400 extra-seed pairs was reusable. The completed workload is 4,535 new pairs / 13,605,000 simulated cases: 2,350 ACR and 2,185 BPIC 2017.

The 840 corrected medium T20 slots from the two seed-100 T80 prefixes provide seed-13 allocation baselines and the first three replications for 3/5/8 comparisons; they are not extra runs. The provenance table contains 6,440 slots: 840 reference, 4,200 alternative allocation and 1,400 extra replication slots, mapping to 5,375 unique verified pairs. Original artifacts remain separate from the local output.

The two smoke pairs took 15.656 seconds. The subsequent attempt recovered 4,533 pairs and revalidated both smoke pairs in 22,519.656 seconds (6 h 15 min 20 s); neither attempt recorded failures. This excludes separate planning and final analysis. The completed recovery directory occupied 7,942,755,657 bytes (about 7.94 GB or 7.40 GiB), including analysis and metadata, not just new pair sidecars. Runtime and storage are observations, not guarantees for future work.

### 8.2 Allocation-seed ranking stability

All allocation results use T20, the same persisted Morris design, simulation seeds 100–102 and 3,000 cases, with seed 13 as a reference. `mu*` is computed on the mean KPI, not the average of three `mu*` values. The six seeds are not a representative random sample large enough for a population-level uncertainty estimate. POA is the proportion of the 15 group pairs ordered identically; rho is Spearman correlation. Each row summarizes the five alternatives against 13; bracketed values are minima.

| Dataset | KPI | Mean POA [min] | Mean rho [min] | Same leader | Mean top-three / 3 |
|---|---|---:|---:|---:|---:|
| ACR | ACT | 0.733 [0.667] | 0.577 [0.371] | 5/5 | 2.0 |
| ACR | APT | 0.867 [0.800] | 0.840 [0.771] | 5/5 | 3.0 |
| ACR | AWT | 0.827 [0.800] | 0.726 [0.657] | 5/5 | 2.0 |
| BPIC 2017 | ACT | 0.920 [0.867] | 0.909 [0.829] | 5/5 | 2.8 |
| BPIC 2017 | APT | 0.933 [0.867] | 0.943 [0.886] | 4/5 | 3.0 |
| BPIC 2017 | AWT | 0.920 [0.867] | 0.920 [0.829] | 5/5 | 2.6 |

Across all 15 pairwise seed comparisons, mean POA is 0.822/0.920/0.916 for ACR ACT/APT/AWT and 0.902/0.916/0.902 for BPIC 2017. Leader agreement is 15/15 except BPIC 2017 APT, 10/15: resource calendars lead for seed 7, TRD for the other five. Mean top-three overlap ranges from 2.467/3 for BPIC 2017 AWT to 3/3 for both APT results. Complete comparisons, all-group indices and rankings are in `analysis/ranking_comparisons.csv` and `analysis/morris_statistics.csv`.

Resource Numbers `mu* ±` 95% bootstrap confidence half-width, in seconds per normalized Morris-coordinate change:

| Dataset | Allocation seed | ACT | APT | AWT |
|---|---:|---:|---:|---:|
| ACR | 13 | 4,407.7 ± 611.1 | 97.8 ± 30.5 | 4,324.7 ± 625.0 |
| ACR | 1 | 2,215.3 ± 634.0 | 234.1 ± 50.9 | 2,039.7 ± 573.5 |
| ACR | 7 | 627.5 ± 242.9 | 151.7 ± 45.1 | 679.5 ± 231.3 |
| ACR | 29 | 1,520.6 ± 431.0 | 101.2 ± 22.9 | 1,447.1 ± 409.3 |
| ACR | 53 | 2,204.3 ± 395.5 | 140.4 ± 33.4 | 2,070.4 ± 391.7 |
| ACR | 97 | 990.9 ± 313.3 | 116.2 ± 34.2 | 907.1 ± 296.6 |
| BPIC 2017 | 13 | 800.5 ± 86.9 | 399.6 ± 124.9 | 592.4 ± 206.2 |
| BPIC 2017 | 1 | 873.1 ± 95.3 | 125.3 ± 44.0 | 965.5 ± 76.0 |
| BPIC 2017 | 7 | 235.3 ± 80.6 | 258.4 ± 92.3 | 78.5 ± 21.3 |
| BPIC 2017 | 29 | 1,886.7 ± 302.6 | 386.5 ± 68.3 | 1,500.3 ± 273.6 |
| BPIC 2017 | 53 | 470.4 ± 151.8 | 154.4 ± 40.0 | 519.5 ± 195.8 |
| BPIC 2017 | 97 | 676.0 ± 158.5 | 268.9 ± 58.3 | 637.7 ± 226.4 |

ACR RN ranks second for ACT/AWT with seed 13, but fourth to sixth for ACT and fourth or fifth for AWT with the alternatives. Its ACT `mu*` for seed 7 is 85.8% below seed 13. BPIC 2017 RN ACT ranges from 235.3 to 1,886.7 across the six seeds and its AWT rank ranges from third to fifth. These are conditional effects under particular allocations, not evidence that the underlying resource quantity is inherently irrelevant. CIs within a seed quantify the Morris bootstrap for that design and do not capture variation across allocation seeds; overlapping intervals are not an equivalence test.

The allocation diagnostics confirm that each seed has the same total number of instances at each sample but distributes them differently. Among samples with additions (110/140 ACR; 99/140 BPIC 2017), the mean half-L1 reallocation relative to seed 13 ranges 59.3–66.2 ACR and 10.3–12.6 BPIC 2017 instances. Half-L1 measures the number of allocation units moved between resource entries, not necessarily distinct recipients. Mean absolute differences in **added scheduled hours**, relative to the reference added hours, range 2.1–4.3% for ACR and 0.4–7.1% for BPIC 2017 (individual samples reach approximately 5.4% and 11.0%, respectively). Zero-addition samples are excluded from these relative ratios. Even similar totals or scheduled hours do not ensure similar assignment to tasks or bottlenecks, and these observations do not isolate a causal mechanism.

### 8.3 Replication-count robustness

The nested K3, K5 and K8 sets use simulation seeds 100–102, 100–104 and 100–107 respectively, the same T20 design and allocation seed 13. Each comparison is paired and overlapping, not an independent experiment. All six KPI leaders agree across K3/K5/K8. The table shows POA/rho/top-three overlap for each comparison; all top-one agreements are yes.

| Dataset | KPI | K5 vs K3 | K8 vs K3 | K8 vs K5 |
|---|---|---|---|---|
| ACR | ACT | 0.867 / 0.886 / 2 | 0.867 / 0.886 / 2 | 1.000 / 1.000 / 3 |
| ACR | APT | 0.867 / 0.829 / 3 | 0.867 / 0.829 / 3 | 1.000 / 1.000 / 3 |
| ACR | AWT | 1.000 / 1.000 / 3 | 1.000 / 1.000 / 3 | 1.000 / 1.000 / 3 |
| BPIC 2017 | ACT | 1.000 / 1.000 / 3 | 1.000 / 1.000 / 3 | 1.000 / 1.000 / 3 |
| BPIC 2017 | APT | 1.000 / 1.000 / 3 | 0.933 / 0.943 / 3 | 0.933 / 0.943 / 3 |
| BPIC 2017 | AWT | 0.933 / 0.943 / 3 | 1.000 / 1.000 / 3 | 0.933 / 0.943 / 3 |

Full group `mu* ±` 95% confidence half-width, primary mean-KPI analysis:

| Dataset | KPI | Group | K3 | K5 | K8 |
|---|---|---|---:|---:|---:|
| ACR | ACT | RC | 10,807.2 ± 1,206.5 | 10,732.2 ± 1,263.4 | 10,763.7 ± 1,236.8 |
| ACR | ACT | RN | 4,407.7 ± 611.1 | 4,542.3 ± 621.4 | 4,759.9 ± 566.6 |
| ACR | ACT | AC | 2,802.9 ± 610.7 | 3,379.3 ± 446.9 | 3,414.0 ± 488.3 |
| ACR | ACT | GW | 3,111.9 ± 911.8 | 3,101.2 ± 797.8 | 3,130.5 ± 864.0 |
| ACR | ACT | AD | 1,478.5 ± 316.8 | 951.0 ± 265.2 | 809.6 ± 272.5 |
| ACR | ACT | TRD | 971.0 ± 215.5 | 1,101.8 ± 151.3 | 1,132.8 ± 185.1 |
| ACR | APT | RC | 63.8 ± 21.2 | 78.1 ± 20.4 | 73.1 ± 23.9 |
| ACR | APT | RN | 97.8 ± 30.5 | 103.6 ± 19.6 | 98.4 ± 19.6 |
| ACR | APT | AC | 64.2 ± 16.3 | 49.1 ± 19.3 | 44.2 ± 16.7 |
| ACR | APT | GW | 598.6 ± 115.5 | 593.7 ± 120.6 | 590.4 ± 117.9 |
| ACR | APT | AD | 52.7 ± 20.8 | 54.9 ± 14.8 | 51.1 ± 14.8 |
| ACR | APT | TRD | 752.3 ± 39.3 | 756.1 ± 28.4 | 749.2 ± 25.7 |
| ACR | AWT | RC | 10,763.6 ± 1,223.1 | 10,683.0 ± 1,286.3 | 10,710.6 ± 1,262.5 |
| ACR | AWT | RN | 4,324.7 ± 625.0 | 4,458.1 ± 631.8 | 4,669.8 ± 571.6 |
| ACR | AWT | AC | 2,838.1 ± 612.4 | 3,394.0 ± 448.4 | 3,430.0 ± 488.3 |
| ACR | AWT | GW | 2,540.0 ± 796.5 | 2,536.2 ± 677.0 | 2,568.9 ± 744.9 |
| ACR | AWT | AD | 1,453.3 ± 310.0 | 927.8 ± 255.4 | 805.2 ± 268.8 |
| ACR | AWT | TRD | 514.3 ± 148.9 | 438.3 ± 120.6 | 468.4 ± 126.5 |
| BPIC 2017 | ACT | RC | 3,326.9 ± 564.5 | 3,290.9 ± 584.5 | 3,237.9 ± 570.0 |
| BPIC 2017 | ACT | RN | 800.5 ± 86.9 | 761.8 ± 71.7 | 763.3 ± 60.5 |
| BPIC 2017 | ACT | AC | 2,617.9 ± 529.1 | 2,584.7 ± 529.0 | 2,576.0 ± 498.4 |
| BPIC 2017 | ACT | GW | 470.0 ± 135.5 | 477.0 ± 123.2 | 475.2 ± 115.3 |
| BPIC 2017 | ACT | AD | 1,072.3 ± 123.0 | 1,042.5 ± 128.6 | 1,023.4 ± 124.0 |
| BPIC 2017 | ACT | TRD | 705.2 ± 70.4 | 699.7 ± 67.0 | 696.3 ± 49.6 |
| BPIC 2017 | APT | RC | 649.5 ± 228.2 | 646.3 ± 219.3 | 603.4 ± 217.5 |
| BPIC 2017 | APT | RN | 399.6 ± 124.9 | 406.5 ± 134.8 | 425.3 ± 123.1 |
| BPIC 2017 | APT | AC | 640.6 ± 168.4 | 627.1 ± 153.0 | 626.1 ± 176.0 |
| BPIC 2017 | APT | GW | 432.3 ± 128.8 | 448.0 ± 116.4 | 454.4 ± 110.3 |
| BPIC 2017 | APT | AD | 257.8 ± 64.4 | 218.1 ± 57.3 | 206.1 ± 65.1 |
| BPIC 2017 | APT | TRD | 697.1 ± 61.9 | 715.7 ± 54.4 | 714.2 ± 43.7 |
| BPIC 2017 | AWT | RC | 2,790.9 ± 823.9 | 2,784.8 ± 849.6 | 2,740.8 ± 821.2 |
| BPIC 2017 | AWT | RN | 592.4 ± 206.2 | 552.2 ± 208.1 | 553.5 ± 213.7 |
| BPIC 2017 | AWT | AC | 2,204.1 ± 737.0 | 2,221.8 ± 743.9 | 2,157.8 ± 704.5 |
| BPIC 2017 | AWT | GW | 47.3 ± 17.8 | 49.8 ± 15.6 | 33.4 ± 15.3 |
| BPIC 2017 | AWT | AD | 837.8 ± 69.7 | 854.0 ± 66.5 | 828.7 ± 72.6 |
| BPIC 2017 | AWT | TRD | 62.4 ± 20.4 | 49.7 ± 17.0 | 44.8 ± 15.1 |

Examples show why stable leaders do not imply converged magnitudes: ACR ACT AD falls 45.2% from K3 to K8 and 14.9% from K5 to K8; BPIC 2017 APT AD falls 20.1% from K3 to K8. For BPIC 2017 AWT, GW falls 32.9% from K5 to K8, although both values are small relative to leading groups. Confidence half-widths are bootstrap variability over trajectories conditional on the mean response, not an independent simulation-replication interval, and need not decrease monotonically with K.

For the eight individual simulation-seed analyses there are 28 seed pairs per dataset/KPI. Mean pairwise POA is ACR 0.955/0.829/0.983 and BPIC 2017 0.971/0.869/0.964 for ACT/APT/AWT, respectively. All 28 pairs share the leader except BPIC 2017 APT (11/28): TRD leads five individual runs, AC two, RC one. This per-replication stability is distinct from the rankings of mean responses. For example, ACR K8 ACT AD has `mu* = 809.6 ± 272.5` for the mean KPI, but the arithmetic mean of the eight individually calculated `mu*` values is 1,930.6; there is no pooled CI implied by the latter. The complete separate estimands and individual rankings are preserved in `analysis/mean_kpi_vs_mean_replication.csv` and `analysis/morris_statistics.csv`.

### 8.4 Recommended settings and consolidated interpretation

Retain the medium transformations, four levels, 3,000 cases and the saved design; they are transparent reference settings, not proof of equal physical or operational impact. For reproducibility, use allocation seed 13 as an **anchor**, not as a verified representative or optimal allocation. Report the six already evaluated allocation seeds separately for development T20 analyses, including RN magnitudes and ranking spread. Any future seed-13-only result must be labeled conditional on that allocation; choosing a single seed cannot support allocation-invariance claims. Reporting a cross-seed summary does not replace the primary mean-KPI Morris analysis within each allocation, and the six seeds do not establish a population distribution.

Eight simulation replications are a conservative option when affordable; five is a lower-cost validation target with an explicit K3/K5 comparison, and three is appropriate only for preliminary screening, not demonstrated sufficient for stable indices. This is a practical choice, not a proven optimum: the only K3/K5/K8 test uses T20, one Morris design and seed 13; its nested samples cannot establish convergence on other designs, allocations or datasets. Existing T80 results remain three-replication results. The staged independent-validation proposal in Section 9 starts at T20 and extends only when warranted rather than making T80 with eight replications mandatory.

Together, the corrected trajectory/design, range, allocation and replication studies support **conditional robustness**, particularly of many leaders, but not universal rank stability or equivalent finite perturbations. BPIC 2017 APT remains sensitive to near-ties and settings; ACR calendar discretization and strong RN allocation dependence limit broad comparability claims. T80 allocation sensitivity and 8-replication results on independent designs or reserved datasets remain untested. No additional runs are implied or authorized by these recommendations.

### 8.5 Allocation-aware estimands and corrected findings

The six matched allocation profiles have identical T20 trajectory coordinates and three simulation seeds, but different deterministic RN allocations. Let `a=1,...,A` index allocations, `r=1,...,R` simulation seeds, `t=1,...,T` trajectories, `g` a group, and `Y_(a,i,r)` the KPI for configuration `i`. For each allocation and configuration first calculate

`Ȳ_(a,i) = (1/R) sum_r Y_(a,i,r)`.

For the before/after configurations of the matched trajectory step define `EE_(a,t,g) = (Ȳ_(a,after) - Ȳ_(a,before)) / d_(t,g)`, with the usual direction-aware normalized scalar step `d = ±2/3`. For a multi-coordinate grouped step such as GW use a consistent before/after orientation and `d=2/3`; only its absolute grouped effect is interpreted. The **conditional mean-KPI Morris** index and the agreed equally weighted **mean conditional sensitivity** are

`mu*_(a,g) = (1/T) sum_t |EE_(a,t,g)|`

`C_g = (1/A) sum_a mu*_(a,g) = (1/(AT)) sum_a sum_t |EE_(a,t,g)|`.

Report `C_g` for **all groups**, together with all allocation-specific values, their observed range and rankings, and top-one/top-three frequencies. Ranking `C_g` is a ranking of average conditional magnitudes, not necessarily the ranking of any particular allocation. The allocation-specific 95% trajectory-bootstrap intervals remain conditional on that allocation; neither their average nor the range of six estimates is an allocation-population confidence interval. The equal weights represent precisely the six tested seeds, not a proven probability distribution over real-world staffing policies.

An alternative, useful but distinct secondary estimand averages the six allocation-specific mean responses *before* Morris:

`Ȳ_(mix,i) = (1/A) sum_a Ȳ_(a,i)`, and `M_g = (1/T) sum_t |(1/A) sum_a EE_(a,t,g)|`.

For matched trajectories, `M_g <= C_g` by the triangle inequality. `M_g` describes the response of the equally weighted mixture of these allocations, where positive and negative effects may cancel; it must not replace `C_g` when the question is how large conditional effects typically are. Neither quantity is the arithmetic mean of per-simulation-replication `mu*`. Rank frequencies describe only the six tested allocations, and are not estimates of general probabilities without a justified sampling design.

Using the corrected data, the numbers below are in seconds per normalized Morris unit; ranges and top-three counts are across allocations, not confidence intervals. The pooled-response values are recalculated from the corrected pair-level outputs and are not averages of the allocation-specific `mu*` values.

| Dataset | KPI | Mean conditional RN `C` | Median conditional RN | Conditional RN range | RN in top three | Pooled-response RN `M` |
|---|---|---:|---:|---:|---:|---:|
| ACR | ACT | 1,994.4 | 1,862.5 | 627.5–4,407.7 | 1/6 | 592.5 |
| ACR | APT | 140.2 | 128.3 | 97.8–234.1 | 6/6 | 73.1 |
| ACR | AWT | 1,911.4 | 1,743.4 | 679.5–4,324.7 | 1/6 | 556.6 |
| BPIC 2017 | ACT | 823.7 | 738.2 | 235.3–1,886.7 | 1/6 | 803.5 |
| BPIC 2017 | APT | 265.5 | 263.6 | 125.3–399.6 | 0/6 | 156.3 |
| BPIC 2017 | AWT | 715.7 | 615.1 | 78.5–1,500.3 | 2/6 | 674.8 |

For ACR ACT, RN is second under seed 13, fourth when groups are ranked by `C_g`, and sixth when ranked by `M_g`. For each of its 20 matched RN trajectory steps, the six estimated elementary effects include both signs; `M_g` is 70.3% below `C_g`. The corresponding reductions are 47.9% ACR APT, 70.9% ACR AWT, and 2.4%, 41.1%, 5.7% for BPIC 2017 ACT/APT/AWT. These are descriptive cancellation measurements, not causal attribution: each allocation has only three simulation replications, and simulation noise may contribute. Reusing the same simulation seed across configurations helps pairing but does not guarantee identical random streams or eliminate simulation noise.

The analysis mapped all 5,040 allocation/reference slots to 3,975 unique corrected process files through `analysis/provenance.csv`, used the persisted 140-row design from `plan.json`, and checked the three KPI counts and finite values. For each dataset/KPI, recalculation of seed-13 mean-response `mu*` matched the saved `morris_statistics.csv` to within `1e-8`; averaged-response indices were calculated in memory with the same Morris analyzer. `analysis/summary.json` records the corrected input-analysis output hashes. This calculation did not run simulations or alter original results.

**Methodological decision:** retain all Configuration G transformations and seeded allocation policy unchanged. Extend analysis and reporting to compare multiple allocations and calculate `C_g`; this is an analysis/experimental-protocol extension, not a change to the G perturbation equations. Six fixed, previously examined seeds support a finite-set assessment, not distribution-free allocation invariance. A future population claim requires a prospective, justified sampling distribution and enough independent allocations; it cannot be inferred merely from bootstrapping these six hand-selected seeds.

## 9. Independent dataset validation

**Status:** the approved initial T20/K3 validation is complete and reported in Section 9.7. Model provenance and four-level feasibility checks are recorded in Section 9.2; those checks alone are not simulation results. The first BPIC 2012 smoke test failed and was recovered offline; see Section 9.3. K5 and all further stages require separate approval. The purpose is independent validation of G on models not used in its development, not a repeat of low/high calibration or a claim that the datasets were unused in the original ICPM paper. Retain the finalized medium G transformations, four levels, 3,000 cases, corrected KPI workflow, and fixed allocation seeds `1, 7, 13, 29, 53, 97`. Use the same persisted Morris matrix and simulation seed IDs across all six allocations for a given dataset; seed 13 is an anchor, not an optimal seed. The seed list is fixed independently of future validation results, not claimed to be a random population sample.

Before any simulation, and only after approval, audit each discovered BPMN/JSON for supported distributions, positive gateway support, baseline validity, simulator compatibility, and calendar/RN resolution. Identify absent, frozen or coarse factors and infeasible models explicitly; do not silently change G, omit a failed dataset, or assert equal physical impact. Report theoretical and realized TRD/AD scaling, actual calendar-hour reductions, RN instance and added scheduled-hour changes across allocations, GW Aitchison steps and support preservation. Retain finite/constraint checks, per-case/event diagnostics and source hashes. A lower-dimensional or infeasible model requires a separate decision; the counts below assume all six groups are usable.

**Essential staged validation, proposed for all three datasets:**

1. Generate and persist a complete T80 Morris design once per dataset, then validate that the first 20 and 40 *complete grouped trajectories* are valid nested prefixes. Run only the T20 prefix with all six allocations and simulation seeds 100–102: **7,560 planned slots** across three datasets. Compute the mean-KPI Morris results for every allocation, `C_g`, ranges, rankings, all 15 pairwise POA/Spearman/top-one/top-three comparisons, and per-replication rankings. Evaluate realized perturbations and constraints, including GW and calendar limitations.
2. **Not yet approved:** add simulation seeds 103–104 to the same T20 configurations: **5,040 additional planned slots**, or **12,600 cumulative** across three datasets. Recompute mean-KPI Morris at K3 and K5 separately and apply the replication criteria below. This nested comparison does not imply five replications are sufficient, and K3/K5 share three seeds. No seed selection or dataset exclusion may be based on favorable rankings.

**Prospective decision rules** below are transparent, practical screening thresholds proposed before seeing the reserved results, not established statistical equivalence tests or guarantees of convergence. Apply them separately per dataset and KPI; because one run produces all KPIs, extend at the dataset level and retain all six allocations. Record every criterion and unfavorable result before deciding any optional extension. Exact ties, all-zero effects, missing factors or undefined correlations must be reported as unresolved; do not break ties arbitrarily to manufacture a pass. Existing corrected comparison code explicitly requires tie handling.

* **Replication check:** compare K3 and K5 mean-KPI rankings for each allocation and the rankings of `C_g`. Flag a dataset if, for any KPI/allocation or the `C_g` comparison, the leader changes, top-three overlap is less than 3/3, POA is below `13/15` (0.867), or a group in either top three changes its index by more than 20% relative to its K3 value. For the last comparison, consider only groups whose K3 or K5 index is at least 10% of the largest K3 index in that ranking; divide by the larger of the group's K3 value and 10% of that largest value. Use conditional `mu*` for an allocation-specific comparison and `C_g` for its aggregate comparison. This floor avoids an unbounded percentage for near-zero effects. Also report per-replication rankings; differing individual leaders or POA below `12/15` flag instability, although three replications cannot identify its cause. If flagged, consider adding seeds 105–107 for **K8** and report K3/K5/K8; persistent disagreement at K8 is unresolved, not a reason to cherry-pick a seed.
* **Trajectory precision/convergence:** at K5, flag a dataset if any allocation/KPI's leading or top-three group with positive `mu*` has a 95% conditional Morris bootstrap half-width exceeding 25% of its `mu*`, or the two leading groups' `mu*` values differ by no more than the sum of their reported half-widths. These are screening rules, not a formal test and not allocation or simulation uncertainty intervals. For a flagged dataset consider extending all six allocations from T20 to **T40**, maintaining the current replications. Compare nested T20/T40 for each allocation and for the `C_g` ranking: flag further if the leader changes, top-three overlap is less than 3/3, POA is below `13/15`, or a relevant top-three index changes by more than 20%, using the same 10%-of-largest baseline floor as above, with T20 as the reference. If flagged or precision remains inadequate, a T80 extension is optional; report unresolved uncertainty if not run. Passing these checks does not prove convergence.
* **Allocation-aware ranking:** for each KPI report all 15 allocation pairs. Flag descriptive allocation dependence if fewer than 12/15 pairs share the leader, fewer than 12/15 share at least two of the top three, or mean POA is below `13/15`. Always report the full range of conditional indices and RN's rank frequencies even if the thresholds pass. If replication or trajectory uncertainty is also flagged, an appropriate extension can clarify the result; if rankings remain different after those checks, report **observed allocation-dependent rankings**, rather than assuming more repetitions or trajectories will remove the differences or claiming a proven causal mechanism. These thresholds do not establish allocation-invariance or infer a population frequency.

**Optional, not part of essential validation:** K8 for replication instability; T40 and then T80 for inadequate trajectory precision or changing rankings; and a second independent Morris design for stronger design-seed evidence when important conclusions remain uncertain. Other allocations sampled under a prospectively specified probability policy are a separate optional study if a population-level allocation claim is required. None is automatically authorized by a flag; review cost and approve the next stage first.

### 9.1 Planned slots, reuse and costs

The table gives **maximum new unique simulations before exact deduplication**, not observed runtime or a guarantee of workload. It assumes three feasible datasets, six factors, six allocation profiles, identical controls, and a validated prefix. For a given dataset with `A=6` allocations, `R` simulation seeds and `T` trajectories, the undeduplicated count is `A × R × 7T`. For selected datasets multiply only by the number selected.

| Stage | Per dataset additional slots | Three datasets additional | Cumulative if all take this path |
|---|---:|---:|---:|
| Essential: T20, K3 | 2,520 | 7,560 | 7,560 |
| Proposed, approval required: T20, add K3→K5 | 1,680 | 5,040 | 12,600 |
| Optional: T20→T40 at K5 | 4,200 | 12,600 | 25,200 |
| Optional: add K5→K8 at T40 | 5,040 | 15,120 | 40,320 |
| Optional: T40→T80 at K8 | 13,440 | 40,320 | 80,640 |

The order of optional steps can be reversed, with counts recalculated: for example K5→K8 at T20 adds `6 × 3 × 140 = 2,520` slots per dataset, and T20→T40 at K8 then adds `6 × 8 × 140 = 6,720` per dataset. Extension to T80 on all allocations is **not** essential. An independent second T20/K5 design costs up to another 4,200 per selected dataset before reuse; different designs are not assumed to be nested or reusable.

Stage extensions reuse the exact same configuration–simulation-seed pairs already accepted: K3→K5 adds only two seeds, and T20→T40 adds only 20 trajectories at the selected replication count. Generate the larger matrix once, verify the prefix and preserve exact converted configuration ordering, simulator inputs, model/BPMN hashes, simulator version, start time, case counts, seed and corrected diagnostic hashes before reuse. An identical configuration with the same simulation seed can also be reused across allocation profiles, including zero-addition configurations, but not across datasets or across differing controls merely because totals match. Retain source-to-slot provenance and revalidate all reused artifacts.

The prepared T20/K3 manifest contains **5,865 unique configuration–seed pairs** for 7,560 slots: BPIC 2012 has 1,710 unique pairs and 810 duplicate slots; BPIC 2013 has 2,040 and 480; Production has 2,115 and 405. These were the planned workloads; Section 9.7 gives actual execution and reuse counts. A canonical duplicate is reused only when its ordered JSON also matches; each simulation seed remains a distinct pair. The planned K3→K5 extension requires 3,910 additional pairs if the same configurations and controls are retained and no other eligible prior pairs are found, but is not approved. Prefix reuse is reflected in the **additional** slots above and must not be subtracted a second time.

Passing the staged thresholds supports only the stated dataset-, design-, range- and allocation-conditional conclusions. It does not establish universal perturbation comparability, stable rankings across all allocation policies, or independence of the finite effects. If accuracy thresholds fail and extensions are not approved, mark those conclusions inconclusive rather than presenting the screen as conclusive validation.

### 9.2 Approved baseline provenance and four-level preflight

The following paths and SHA-256 digests were checked on 2026-11-27 before execution. Each file matches the ICPM supplementary repository snapshot at commit `44d1ef95a496e4a3588bd7af1e16da06ca97cde7`. The paper identifies that repository as supplying its experimental models; historical experiment records support their use, but do not establish the exact file identity for every individual published run.

| Dataset | Approved input | SHA-256 |
|---|---|---|
| BPIC 2012 | [Paper-matching BPMN; not bundled](../models/model_manifest.json) | `1af19d118f3b175abc4c4329b6df318bc5bc2ce8c7ca6701b1b1550c43b008b0` |
| BPIC 2012 | [Simulation parameters; not bundled](../models/model_manifest.json) | `53600ee6f88b1eb7965920ac65eb013d65beb8afefa8f672e6a1c3582e9dcc5b` |
| BPIC 2013 | [BPMN; supplementary, not bundled](../models/model_manifest.json) | `666631b07588a76fa303ed4ab08e3effc813caa93b92a1f5d4ca75e67c5a9665` |
| BPIC 2013 | [Simulation parameters; supplementary, not bundled](../models/model_manifest.json) | `b19706f7763f01b2f7126f63609163f0aba34ec5c243a6a2d072ab6b649febc0` |
| Production | [BPMN; supplementary, not bundled](../models/model_manifest.json) | `d027812d841f226fff7f72cb12e7e8fd6a0ce2503bba8e39363c2f3edb2aff00` |
| Production | [Simulation parameters; supplementary, not bundled](../models/model_manifest.json) | `196610cf164039b36b19b595a4f2d8759bfc54d6c2d2cd681bb6bf4c4fee5223` |

The current working-tree BPIC 2012 BPMN is modified and is not the selected paper-identical file. The JSON next to the selected archived BPMN is a special fixed-distribution experiment and must not be used. The separate BPIC 2013 incidents model is a different discovered model, not the paper-supplied pair. The diagnostic BPIC 2013 JSON omits two zero-duration weekend rules for BIMP and is not the selected input; the selected original passed the Prosimos parser. The Production discovery-output BPMN is a different serialization with a gateway attribute difference; the selected version is the paper-supplied one.

For each dataset, all six groups were extracted and Configuration G was applied in memory over the complete four-point grid `[0.05, 0.35, 0.65, 0.95]` for each allocation seed `1, 7, 13, 29, 53, 97`, using the medium settings and normalized Morris step `0.6`. The four-point probe is a feasibility check, not a Morris trajectory experiment. Counts below are per-resource entries; calendars shared by several resources are represented more than once.

| Dataset | Arrival-calendar realized slots | Resource entries | Frozen | Coarse | Total resource instances at four points |
|---|---|---:|---:|---:|---|
| BPIC 2012 | 60, 65, 70, 75 | 47 | 0 | 1 | 47, 50, 53, 56 |
| BPIC 2013 | 88, 95, 102, 109 | 1,081 | 0 | 0 | 1,081, 1,153, 1,225, 1,297 |
| Production | 46, 50, 54, 57 | 48 | 4 | 1 | 48, 51, 54, 57 |

Calendar counts and resource totals were identical across allocation seeds, while their resource allocations differed. Frozen means no reduced integer slot count; coarse means only one distinct reduced count. BPIC 2013 has 573 zero-valued fixed activity-resource distributions, which remain zero when scaled. These restrictions limit comparability and must be retained in interpretation. Prosimos parsed the baselines and two jointly perturbed endpoint configurations, but neither this parser check nor the grid probe guarantees successful simulation or robust rankings.

### 9.3 Independent-validation smoke failure and interval-union defect

The prepared plan and full mathematical audit passed for 2,520 allocation-profile configurations. The first BPIC 2012 smoke attempt, simulation seed 100, generated 3,000 cases and 21,220 event records but failed diagnostic validation: cases 408, 455 and 827 have no recorded cycle-time observation. The attempt lasted approximately 11.6 seconds; **zero** configuration–seed pairs were accepted, and neither the other dataset smoke tests nor the full campaign started. The plan, failed attempt, case/event sidecars and diagnostic summary remain under the local `REC/independent_validation_t20_k3` directory. The 5,865 unique simulations above remain a planned count, not results.

The installed Prosimos `sum_interval_union` can overcount nested and overlapping intervals. For example, intervals `[0,10]`, `[1,2]`, `[3,4]` have a true union of 10 seconds, but the installed function returns 11. Prosimos uses this function for elapsed activity intervals, working intervals and waiting intervals; it calculates `idle_time = union(elapsed activity intervals) - union(working intervals)` and `cycle_time = elapsed case time - idle_time`. It discards negative KPI observations rather than recording them. This is separate from the calendar-iteration defect corrected in the earlier recovery.

For the retained BPIC 2012 smoke, an independent merge of event start/end intervals found elapsed-activity-union overcounts in 1,069 of 3,000 cases (mean overcount 112.748 seconds, maximum 140,514.280 seconds). In 970 cases the reported union exceeded the whole elapsed case duration, whereas the independently merged intervals were within their case bounds. For cases 408, 455 and 827, replacing only the elapsed-activity union in the diagnostic calculation would make the cycle-time expression positive; this confirms the union defect can explain the observed missing observations. These illustrative calculations do not correct the working-interval union and are not accepted KPIs.

Do not silently clamp negative values, drop cases, mix KPI implementations, overwrite the failed evidence, or alter the source-hash-pinned plan. Configuration G itself was not changed.

Following approval, a separate [interval-union compatibility correction](../backend/src/simulation_pipeline/simulation/prosimos_stats_compat.py) was added to the Prosimos adapter and installed in each worker. The installed Prosimos package and Configuration G were not modified. The new implementation sorts intervals and merges overlapping spans, retaining the existing six-decimal rounding and KPI equations. Focused tests cover overlap, nesting, adjacency, zero duration, invalid intervals, process KPI integration and worker installation. In the installed Prosimos call path, the simulation completes before `compute_process_kpi` calls the union routine; the fix changes statistics, not event scheduling or simulated traces.

The CRISP event sidecars contain event timestamps and calendar IDs, but not the actual working intervals (`worked_intervals_json` is empty in the examined examples). With the corresponding authenticated configuration calendars and prior calendar guard, offline reconstruction (historical source script not bundled) reproduced all six previous per-case KPIs for the ACR and BPIC 2017 seed-100 reference examples and the failed BPIC 2012 smoke, including its three previously discarded negative cycle values. The corrected algorithm left all six metrics unchanged in each development example. For the BPIC 2012 smoke, the corrected ACT/APT/AWT means are respectively 10,679.668, 3,969.253 and 6,825.335 seconds; the former ACT mean of 10,651.558 seconds included only 2,997 cases. These are diagnostic reconstructions of one failed attempt, **not** accepted validation results. Reconstructed case comparisons and source hashes are preserved separately under local `REC/interval_union_impact_audit/reconstructed_examples`.

The completed trace audit (historical source script not bundled) authenticated all **19,961 unique** calendar-corrected development pairs, including 59,883,000 case records and 432,345,185 events. It checked case/event coverage, process/case totals, original artifact hashes and within-case timestamp ordering. Every event was sequential: each was enabled at or after completion of the preceding event in its case. A separate calendar audit (historical source script not bundled) authenticated all 6,187 executed configurations and checked the 103 distinct CRISP resource-calendar schedules for ordered, nonnegative, within-day, nonoverlapping periods.

| Dataset | Unique pairs | Cases | Events | Nonsequential events |
|---|---:|---:|---:|---:|
| ACR | 10,111 | 30,333,000 | 220,737,567 | 0 |
| BPIC 2017 | 9,850 | 29,550,000 | 211,607,618 | 0 |

With the documented calendar guard active, each calendar-work interval is bounded by its event and the work periods are disjoint. The elapsed, waiting and work intervals are consequently disjoint or adjacent for every audited case. The old and new union algorithms then add the same durations in the same order, including at adjacent boundaries. **Conditional on that guard having been active**, the predicted difference is zero for all six case KPIs and all 19,961 process outputs. Thus the 3,780 saved T80, range and allocation/replication Morris-statistic rows have zero predicted `mu*` change and no predicted rank changes; the same identity applies to the nested trajectory and allocation-aware analyses. This is a mathematical invariance certificate, **not** a fresh recomputation of all scores or bootstrap intervals. The separate `morris_union_invariance.csv` records the affected rows and that qualification.

The range and follow-up plans pin the prior adapter and calendar-guard source hashes. The four historical T80 pair manifests do not pin the exact runtime code or prove installation of the guard inside every worker. Subsequent offline reconstruction now reproduces all six saved KPIs exactly for all four T80 designs (Section 9.4). This verifies equality of those observed results with the guarded calculation; it does not independently prove which code actually ran or resolve the separate calendar-iterator defect. Earlier pre-calendar-correction pilot results without event sidecars are outside this certificate.

Under the stated condition, those substantive conclusions were unchanged **with respect to the interval-union correction alone**. They have not thereby been validated against the separate calendar-iterator defect: Section 9.4 demonstrates material score and ranking changes under a diagnostic calendar-intersection alternative. The previously saved confidence intervals are historical intervals.

The original development outputs and failed smoke remain unchanged. The earlier validation plan pins the pre-fix adapter and must not be resumed under the new source. At this stage, a blocked versioned plan and authenticated corrected smoke reconstruction existed (Section 9.4); the KPI-correction approval alone did not authorize validation continuation. The user subsequently authorized the separate initial stage reported in Section 9.7.

### 9.4 Additional calendar-iterator defect and offline verification

The previous wrapper addressed zero-duration and off-schedule starts but did **not** fully correct the upstream `CalendarIterator`. When iteration begins in the first work interval of a day, its initial index can cause that interval to be emitted again after it ends, shifting subsequent intervals. For a Monday calendar of 09:00–10:00 and an event from 09:30–12:00, the historical guarded iterator reports 09:30–10:00 and 10:00–11:00 (5,400 seconds), although the actual scheduled intersection is only 1,800 seconds. This is a separate defect from interval union and from the guard's previously corrected edge cases. Following approval, the project-owned adapter guard was corrected; installed package files and Configuration G remain unchanged.

The corrected guard intersects each event with each applicable daily work period; zero-duration events produce no intervals, and reversed intervals raise an error. It is installed in each Prosimos worker. Focused tests cover the duplicated-first-shift example, split shifts, off-shift starts, multiweek windows, microsecond boundaries, invalid intervals, worker installation and interval union. An independent comparison verified the production guard against vectorized intersection on four authenticated sequential development pairs and against general union reconstruction on the concurrent BPIC 2012 smoke. Historical source snapshots and both KPI implementations' hashes are preserved in local recovery artifacts.

The corrected-union certificate in Section 9.3 remains a statement about the **historical guarded iterator**, not proof that its intervals represent actual scheduled working time. Exploratory offline reconstructions of four authenticated T80 pairs reproduced all six saved per-case KPIs and the direct guarded Prosimos calculation exactly in those examples. Using calendar intersection, initially as a diagnostic and subsequently approved as the corrected KPI, the number of cases with different processing time was 415/3,000 for ACR seed-100 sample 0, 450/3,000 for ACR seed-200 sample 524, 93/3,000 for BPIC 2017 seed-100 sample 0 and 140/3,000 for BPIC 2017 seed-200 sample 0. The respective differences in mean processing time, corrected minus saved, were -562.483, -622.113, -1,031.882 and -1,588.984 seconds. These are selected examples, not campaign-wide estimates. The offline vector reconstruction is checked against the historical guard and the corrected production guard, but its assumptions are limited to the audited sequential CRISP development traces and fixed +02:00 timestamps. BPIC 2012 has concurrent events and requires a general interval-union reconstruction instead.

The offline reconstruction (historical source script not bundled), pilot verification (historical source script not bundled), and resumable development audit (historical source script not bundled) retain the historical calculation and the calendar-intersection calculation separately. The initially diagnostic intersection has now been approved as the corrected KPI methodology and checked against the corrected production guard. Do not assert that all previously reported rankings or robustness findings remain valid. Waiting-time outputs and perturbation feasibility are conceptually separate. The earlier findings remain historical results; the corrected T80 comparisons are recorded below.

A completed diagnostic reanalysis of **ACR, Morris seed 200, T20**, averaging simulation seeds 100–102 before Morris analysis, compares 420 authenticated saved pairs with the calendar-intersection alternative. All six per-case historical metrics matched reconstruction on these pairs. The APT ranking changes: Arrival Distribution and Resource Calendars swap fourth and fifth places. APT `mu*` for Tasks and Resources Distributions changes from 746.247 to 571.188 seconds; for Resource Calendars it changes from 92.036 to 44.574 seconds. ACT's group ordering is unchanged in this example, while AWT scores and ordering are unchanged. This establishes that at least one ranking is not invariant to the alternative; it does not establish campaign-wide effects. The pilot analysis (historical source script not bundled) saves its scores, source design hash and checkpoint hashes in local `REC/working_time_offline_audit/acr_seed200_t20_pilot.json`.

The historical reconstruction completed **all 6,720 T80 pairs** across both datasets and Morris seeds (20,160,000 case records): all six saved per-case KPIs match the guarded reconstruction exactly. The diagnostic intersection changes ACT and APT in 1,945,477 case records spanning all 6,720 pairs; AWT is unchanged. In ACR seed-200 alone, 701,258 case records change. This resolves the T80 output-equivalence question, but range and allocation/replication campaigns still require separate assessment under any new KPI semantics.

For that full T80 design, reanalysis of the three-seed mean likewise swaps APT ranks four and five: Resource Calendars moves from fourth (`mu*` 87.935 seconds) to fifth (46.786), and Arrival Distribution from fifth (75.951) to fourth (48.222). ACT and AWT group ordering is unchanged for T80 in this comparison. The leading APT group remains Tasks and Resources Distributions. Nested T10/T20/T40 results show additional rank changes, so trajectory-stability claims also need reassessment under the chosen semantics. Per-seed and nested comparisons with bootstrap intervals are in local `REC/working_time_offline_audit/t80_analysis_ACR_200`, generated by the T80 comparison script (historical source script not bundled).

For **BPIC 2017 seed-200 T80**, all six saved historical KPIs also match exactly over 1,680 pairs and 5,040,000 case records. The corrected intersection changes ACT/APT for 277,368 case records, with AWT unchanged. At T80 with three-seed averaging, the ACT top group changes from Resource Calendars to Arrival Calendar (Spearman rank correlation 0.943); the APT top group remains Tasks and Resources Distributions, but three ranks change (Spearman 0.600), including Resource Calendars moving from second to fifth with `mu*` decreasing from 661.627 to 93.317 seconds. At T20 the APT top group changes from Resource Calendars to Tasks and Resources Distributions and the ranking correlation is 0.086. The corresponding complete seed-200 comparisons are in local `REC/working_time_offline_audit/t80_analysis_BPIC_2017_200`. These results demonstrate that the historical calendar defect materially affected leading conclusions.

For **ACR seed-100 T80**, all six historical KPIs likewise match exactly over 1,680 pairs. The diagnostic alternative changes ACT/APT in 702,403 case records and leaves AWT unchanged. In the three-seed-mean T80 analysis, APT has three rank changes and Spearman correlation 0.829; ACT and AWT ordering is unchanged. The comparison is stored in local `REC/working_time_offline_audit/t80_analysis_ACR_100`.

For **BPIC 2017 seed-100 T80**, all six historical KPIs match exactly over 1,680 pairs; the diagnostic alternative changes ACT/APT in 264,448 case records and leaves AWT unchanged. With three-seed averaging, APT's leading group changes from Resource Calendars to Tasks and Resources Distributions and all six ranks change (Spearman -0.029). ACT and AWT ordering is unchanged. The full four-design T10/T20/T40/T80, per-replication and replication-mean comparisons and their input hashes are under local `REC/working_time_offline_audit/t80_analysis`.

The following table compares the historical and corrected **T80, three-replication-mean** rankings:

| Dataset | Morris seed | KPI | Spearman | Historical top group | Diagnostic top group |
|---|---:|---|---:|---|---|
| ACR | 100 | ACT | 1.000 | Resource Calendars | Resource Calendars |
| ACR | 100 | APT | 0.829 | Tasks and Resources Distributions | Tasks and Resources Distributions |
| ACR | 100 | AWT | 1.000 | Resource Calendars | Resource Calendars |
| ACR | 200 | ACT | 1.000 | Resource Calendars | Resource Calendars |
| ACR | 200 | APT | 0.943 | Tasks and Resources Distributions | Tasks and Resources Distributions |
| ACR | 200 | AWT | 1.000 | Resource Calendars | Resource Calendars |
| BPIC 2017 | 100 | ACT | 1.000 | Resource Calendars | Resource Calendars |
| BPIC 2017 | 100 | APT | -0.029 | Resource Calendars | Tasks and Resources Distributions |
| BPIC 2017 | 100 | AWT | 1.000 | Resource Calendars | Resource Calendars |
| BPIC 2017 | 200 | ACT | 0.943 | Resource Calendars | Arrival Calendar |
| BPIC 2017 | 200 | APT | 0.600 | Tasks and Resources Distributions | Tasks and Resources Distributions |
| BPIC 2017 | 200 | AWT | 1.000 | Arrival Calendar | Arrival Calendar |

The broader offline audit and corrected range and follow-up reassessment have now completed; see Section 9.5. Configuration G transformations and saved simulation event traces have not been modified.

The failed BPIC 2012 smoke's original summary and case/event sidecar hashes were authenticated against its failure record and pinned input configuration. A separate first offline recovery (historical source script not bundled) reconstructed all six metrics for all 3,000 cases using the interval-union correction and historical guarded calendar semantics, with ACT/APT/AWT 10,679.668/3,969.253/6,825.335 seconds. That first candidate remains on hold and is not the final corrected version.

For the same smoke, a separate general interval-intersection diagnostic (historical source script not bundled) accounts for concurrent activities and uses the corrected interval union. Corrected ACT/APT/AWT are 8,818.034/2,107.619/6,825.335 seconds. ACT and APT each differ in 157 cases; AWT is unchanged. The corrected offline recovery (historical source script not bundled) independently recomputed these KPIs with the production guard, authenticated the original input and sidecars, and passed pair-structure validation. The corrected pair is eligible for reuse after plan revalidation; it is not evidence about validation rankings.

The non-executable `REC/independent_validation_t20_k3_v3/plan_v3_draft.json` preserves the approved medium G settings, T20 prefix and persisted T80 designs, four levels, allocation seeds, three simulation seeds, model paths, configuration mappings and deduplication. It pins the corrected adapter, calendar and union guards and the verified smoke manifest; the original and v2 plans remain untouched. At the end of the offline reassessment, one of 5,865 unique pairs had been recovered, leaving **5,864 new unique simulations** subject to final input revalidation and separate approval. The original draft remains blocked and unchanged; following explicit approval, a separate executable plan was prepared and completed as described in Section 9.7.

### 9.5 Completed final-calendar offline reassessment

The resumable audit (historical source script not bundled) completed all **19,961 unique development pairs**: 10,111 ACR and 9,850 BPIC 2017, representing 59,883,000 case records. Across all six case KPIs, the historical reconstruction reproduced the saved values exactly; the maximum absolute difference was zero. Comparing the final calendar intersection with saved values using a 1.1 microsecond threshold, ACT and APT changed in 4,235,095 ACR and 1,523,015 BPIC 2017 case records, with at least one changed case in every pair. AWT, elapsed cycle, elapsed processing and waiting metrics were unchanged; idle time changed in the same case records as ACT/APT. The development event traces were audited as sequential; do not generalize this invariance to concurrent models.

The corrected robustness analysis (historical source script not bundled) independently reproduced **3,420 historical Morris rows**, including `mu*`, bootstrap confidence half-widths and ranks, before recalculating the final-calendar values. These form 570 profile/KPI/result comparisons; individual simulation replications and three-seed or K-seed means are separate comparisons, not independent datasets. The table counts a comparison once if any of its six ranks changed.

| Dataset | KPI | Comparisons | Any rank changed | Leader changed | Minimum historical-to-corrected Spearman |
|---|---|---:|---:|---:|---:|
| ACR | ACT | 95 | 8 | 0 | 0.943 |
| ACR | APT | 95 | 71 | 0 | 0.600 |
| ACR | AWT | 95 | 0 | 0 | 1.000 |
| BPIC 2017 | ACT | 95 | 37 | 3 | 0.657 |
| BPIC 2017 | APT | 95 | 95 | 43 | -0.543 |
| BPIC 2017 | AWT | 95 | 0 | 0 | 1.000 |

These are the range and follow-up comparisons, not the separate T80 comparisons in Section 9.4. They establish that **not all previous scores, rankings or conclusions remain valid**. In particular, the earlier attribution of BPIC 2017 APT sensitivity to the calendar groups is materially affected. Historical output equality with the old guard is evidence of reproducibility, not evidence that the old guard measured the intended calendar intersection.

**Trajectory and independent-design checks.** Using three-seed KPI means, five of the six KPI leaders persist from the nested T20 to T80 prefix within each Morris design (10/12 comparisons overall). BPIC 2017 APT changes leader in both designs. The minimum T20-to-T80 Spearman is 0.829 for ACR and 0.771 for BPIC 2017. At T80, all three ACR rankings and BPIC 2017 ACT agree across the two Morris designs (Spearman 1.000); BPIC 2017 APT has different leaders (POA 0.800, Spearman 0.771), and BPIC 2017 AWT has different leaders (POA 0.933, Spearman 0.943). The BPIC 2017 APT leaders are TRD for seed 100 and Resource Calendars for seed 200; for AWT they are Resource Calendars and Arrival Calendar, respectively. Nested prefixes are correlated and only two designs are available; these findings are not a convergence guarantee.

**Perturbation-range robustness.** The next table gives the minimum corrected Spearman across low–medium, high–medium and high–low comparisons for each single-group range intervention; each uses the original T20 design and three-seed KPI mean. A lower value means stronger rank disagreement, not necessarily poor perturbation comparability.

| Dataset | Varied range | ACT minimum rho | APT minimum rho | AWT minimum rho |
|---|---|---:|---:|---:|
| ACR | TRD | 0.943 | 0.714 | 1.000 |
| ACR | AD | 0.943 | 0.771 | 1.000 |
| ACR | RC | 0.886 | 0.771 | 0.943 |
| ACR | AC | 0.771 | 0.771 | 0.829 |
| ACR | GW | 0.829 | 0.714 | 0.829 |
| ACR | RN | 0.829 | 0.829 | 0.829 |
| BPIC 2017 | TRD | 0.829 | 0.600 | 0.943 |
| BPIC 2017 | AD | 0.943 | 0.829 | 0.886 |
| BPIC 2017 | RC | 0.829 | 0.714 | 0.714 |
| BPIC 2017 | AC | 1.000 | 0.714 | 1.000 |
| BPIC 2017 | GW | 0.943 | 0.771 | 0.943 |
| BPIC 2017 | RN | 1.000 | 0.543 | 0.943 |

In both datasets, low RC changes ACT/AWT leadership relative to medium: ACR changes from Resource Calendars to Resource Numbers and BPIC 2017 from Resource Calendars to Arrival Distribution. Low TRD or high GW changes APT leadership from Tasks and Resources Distributions to Gateways. The minimum pairwise ordering agreement across all 18 range comparisons per KPI is 0.800/0.733/0.867 for ACR ACT/APT/AWT and 0.867/0.667/0.733 for BPIC 2017 ACT/APT/AWT; minimum top-three overlap is two groups except ACR APT, where it is three. Thus the medium setting remains a transparent central default, not a range-invariant or proven optimal setting.

**Allocation-aware results.** For each allocation, KPI responses are averaged over seeds 100–102 before computing conditional `mu*`; the mean below averages those six conditional indices. Seconds are the Morris sensitivity units. The min–max interval is allocation variability, not a confidence interval.

| Dataset | KPI | RN mean conditional `mu*` | RN allocation min–max | RN rank by mean | Leader by mean |
|---|---|---:|---:|---:|---|
| ACR | ACT | 1,973.604 | 629.728–4,379.871 | 4 | Resource Calendars |
| ACR | APT | 105.830 | 58.520–188.996 | 3 | Tasks and Resources Distributions |
| ACR | AWT | 1,911.436 | 679.545–4,324.723 | 4 | Resource Calendars |
| BPIC 2017 | ACT | 768.820 | 124.847–1,719.257 | 4 | Resource Calendars |
| BPIC 2017 | APT | 147.780 | 50.428–229.886 | 3 | Tasks and Resources Distributions |
| BPIC 2017 | AWT | 715.657 | 78.524–1,500.253 | 4 | Resource Calendars |

All 15 allocation-pair comparisons retain the same leader for each dataset/KPI, but lower ranks vary. Minimum allocation-pair Spearman is 0.371/0.771/0.657 for ACR ACT/APT/AWT and 0.657/0.486/0.829 for BPIC 2017. The corrected BPIC 2017 APT mean conditional ordering is TRD, GW, RN, AC, AD, RC; historically RC ranked second and RN fifth, whereas corrected they rank sixth and third. Allocation dependence remains substantial, so no single seed should be treated as representative. Six prespecified allocations are a finite design, not a probability sample supporting universal allocation inference.

**Final current-implementation reconciliation (offline; no new simulations).** The final-calendar reconstruction and current-implementation outputs agree exactly for all case-level ACT, APT, and AWT values in the 840 shared ACR/BPIC 2017 T20, allocation-seed-1, three-simulation-seed, 3,000-case pairs (1,260,000 case values per KPI and dataset). For the corresponding 144 Morris `mu*` comparisons, corrected offline and current indices have identical ranks; the largest absolute magnitude residual is below `5.4e-11`. All six three-seed-mean leaders remain unchanged. One of the nine BPIC 2017 individual seed/KPI leaders changes: APT at simulation seed 101 moves from Arrival Calendar historically to Tasks and Resources Distributions after correction. The full pair- and index-level reconciliation is in the [offline reconciliation report](reconciliation/experiment1_current_3000/report.md).

The standalone package preserves the copied development per-profile `morris_statistics.csv`, `mu_star_comparisons.csv`, and `ranking_comparisons.csv` files for the allocation/replication and perturbation-range campaigns as historical artifacts; those files were verified against the offline audit's historical values, not its corrected values. Across the 3,420 ACR/BPIC 2017 score rows in those two campaigns, 2,280 `mu*` magnitudes and 754 rank entries change under correction; AWT `mu*` values do not change. Other copied KPI-derived comparison files in these campaign folders are not substitutes for the corrected audit and should not be treated as corrected unless an equivalent corrected output is explicitly identified. The corrected historical-versus-corrected score and rank rows are separately retained in [`corrected_development_morris_score_comparison.csv`](selected/corrected_development_morris_score_comparison.csv); no historical file was overwritten. Corrected aggregate findings and the report-level conclusions remain separately available.

**Replication counts.** The following comparisons use one allocation (seed 13), the same T20 design, and nested simulation seeds; K3, K5 and K8 are therefore not independent experiments. All KPI leaders agree in all three K-pair comparisons.

| Dataset | KPI | K3–K5 rho / ordering agreement / top-three overlap | K3–K8 rho / ordering agreement / top-three overlap |
|---|---|---|---|
| ACR | ACT | 0.943 / 0.933 / 2 | 0.886 / 0.867 / 2 |
| ACR | APT | 0.943 / 0.933 / 3 | 0.943 / 0.933 / 3 |
| ACR | AWT | 1.000 / 1.000 / 3 | 1.000 / 1.000 / 3 |
| BPIC 2017 | ACT | 1.000 / 1.000 / 3 | 1.000 / 1.000 / 3 |
| BPIC 2017 | APT | 1.000 / 1.000 / 3 | 0.771 / 0.800 / 3 |
| BPIC 2017 | AWT | 0.943 / 0.933 / 3 | 1.000 / 1.000 / 3 |

Retain the approved T20/K3/six-allocation initial validation as a resource-conscious starting point, not as a universally sufficient final sample size; evaluate extension prospectively and do not start K5 automatically. The complete numerical tables, individual allocation results, historical/corrected comparisons and provenance hashes are in local `REC/working_time_offline_audit/corrected_robustness_analysis`; the audit summary and checkpoint hashes are in `REC/working_time_offline_audit/summary.json`. Checkpoints store historical and corrected **mean KPIs and changed-case counts**, not full corrected case tables for every pair; original authenticated case/event sidecars and configurations permit reconstruction. The T80 outputs and source hashes are separately retained in `t80_analysis`. The production guard matched independent calculations for four development pairs and the concurrent smoke; 26 focused calendar, union and reconstruction tests passed.

The v3 plan was revalidated against all six baseline hashes, dependency versions, 237 pinned input hashes and the corrected smoke manifest. Its settings and dataset mappings exactly match the original plan; recomputing the deduplication from profile mappings gives 1,710 BPIC 2012, 2,040 BPIC 2013 and 2,115 Production unique pairs. The authenticated smoke supplies one BPIC 2012 pair, leaving **5,864 new simulations**. The plan remains deliberately non-executable: revalidate inputs again, implement a separately approved continuation runner, and obtain explicit approval before starting validation.

### 9.6 Before-and-after methodological reassessment

#### Scope of the two corrections

For the installed Prosimos/pix-framework versions and the CRISP execution path used here, both fixes affect **process KPI accounting**, not the event scheduling algorithm, sampling, routing, resource selection or generated event times. The adapter installs the [calendar intersection guard](../backend/src/simulation_pipeline/simulation/prosimos_calendar_compat.py) and [interval-union guard](../backend/src/simulation_pipeline/simulation/prosimos_stats_compat.py) before calling Prosimos. In the installed simulator, `run_simpy_simulation` first calls `execute_full_process`, and only afterward calls `compute_process_kpi` or writes joint statistics. `LogInfo.compute_execution_times` calls the patched `remove_idle_times` and `sum_interval_union` when calculating process KPIs. Searching installed Python call sites found no scheduling calls to either method. The adapter also invokes `compute_execution_times` for per-case diagnostics after the simulator returns.

This conclusion follows the inspected execution path; it is **not** a new paired, bit-for-bit simulation replay under both implementations. Statistical results and diagnostic acceptance/failure can change, and a KPI exception can affect whether an already-executed run is accepted. FUZZY calendars take a different branch and are outside this empirical CRISP audit. The 19,961 reconstructions reuse authenticated saved events and configurations; they cannot independently prove invariance for every possible Prosimos configuration. Both corrections are needed for overlapping/concurrent intervals, as shown by the BPIC 2012 smoke; the development audit's unchanged waiting time is specific to its sequential traces.

#### Comparison definitions and complete evidence

The following tables show **historical / final-calendar** results from the same saved simulations. Each cell has `mean POA / mean rho / top-1 agreements / mean top-3 overlap`, where top-1 is a count of comparisons sharing a unique leader and top-3 overlap is a count out of three. POA compares the ordering of the 15 pairs of six groups; rho is Spearman correlation. There were no tied group pairs or undefined measures in the **624 individual comparisons**. Averages summarize dependent comparisons and do not provide confidence intervals or independent evidence counts.

The complete [comparison table](selected/morris_kpi_robustness_comparisons.csv) contains each comparison and both versions of all four metrics, the two leaders, and tie counts: 108 range, 90 allocation, 18 replication-count, 24 Morris-design, 72 trajectory-count, 144 T80-design simulation-seed, and 168 K8 simulation-seed comparisons. It includes T10/T20/T40/T80 and low–high comparisons in addition to the summaries below. The original offline comparison script and its raw inputs are not bundled; their recorded source hashes and external archive identifiers are listed in [`archive_manifest.json`](archive_manifest.json). The table output was previously reproduced byte-for-byte with SHA-256 `2f31858b40dd3766381e2f6eeea9ca5a6e2747e55bfa30ada4543a5612131a9f`. Historical means and bootstrap confidence intervals were verified against the earlier saved analyses, as detailed in Section 9.5. Earlier pilots lacking suitable authenticated event sidecars are outside this reassessment.

#### Perturbation ranges, allocation and replication counts

For ranges, each entry summarizes the **12 low/high versus medium** comparisons across six group interventions, using the same T20 design and mean of simulation seeds 100–102. Allocation summarizes all **15 pairs of six allocation seeds** with the same T20 design and three-seed mean. Replications summarizes the **three pairs of K3/K5/K8**, using allocation seed 13 and nested simulation seeds.

| Study | Dataset | KPI | Historical | Final-calendar |
|---|---|---|---|---|
| Range | ACR | ACT | 0.928 / 0.929 / 11/12 / 2.50 | 0.928 / 0.929 / 11/12 / 2.33 |
| Range | ACR | APT | 0.856 / 0.824 / 10/12 / 2.67 | 0.850 / 0.833 / 10/12 / 3.00 |
| Range | ACR | AWT | 0.961 / 0.957 / 11/12 / 2.75 | 0.961 / 0.957 / 11/12 / 2.75 |
| Range | BPIC 2017 | ACT | 0.933 / 0.919 / 11/12 / 2.75 | 0.967 / 0.967 / 11/12 / 2.92 |
| Range | BPIC 2017 | APT | 0.817 / 0.729 / 5/12 / 2.58 | 0.850 / 0.833 / 10/12 / 2.92 |
| Range | BPIC 2017 | AWT | 0.939 / 0.943 / 11/12 / 2.92 | 0.939 / 0.943 / 11/12 / 2.92 |
| Allocation | ACR | ACT | 0.822 / 0.764 / 15/15 / 2.67 | 0.822 / 0.764 / 15/15 / 2.67 |
| Allocation | ACR | APT | 0.920 / 0.912 / 15/15 / 3.00 | 0.902 / 0.890 / 15/15 / 3.00 |
| Allocation | ACR | AWT | 0.916 / 0.886 / 15/15 / 2.67 | 0.916 / 0.886 / 15/15 / 2.67 |
| Allocation | BPIC 2017 | ACT | 0.902 / 0.874 / 15/15 / 2.67 | 0.920 / 0.897 / 15/15 / 2.47 |
| Allocation | BPIC 2017 | APT | 0.916 / 0.924 / 10/15 / 3.00 | 0.822 / 0.752 / 15/15 / 2.67 |
| Allocation | BPIC 2017 | AWT | 0.902 / 0.897 / 15/15 / 2.47 | 0.902 / 0.897 / 15/15 / 2.47 |
| Replications | ACR | ACT | 0.911 / 0.924 / 3/3 / 2.33 | 0.911 / 0.924 / 3/3 / 2.33 |
| Replications | ACR | APT | 0.911 / 0.886 / 3/3 / 3.00 | 0.956 / 0.962 / 3/3 / 3.00 |
| Replications | ACR | AWT | 1.000 / 1.000 / 3/3 / 3.00 | 1.000 / 1.000 / 3/3 / 3.00 |
| Replications | BPIC 2017 | ACT | 1.000 / 1.000 / 3/3 / 3.00 | 1.000 / 1.000 / 3/3 / 3.00 |
| Replications | BPIC 2017 | APT | 0.956 / 0.962 / 3/3 / 3.00 | 0.867 / 0.848 / 3/3 / 3.00 |
| Replications | BPIC 2017 | AWT | 0.956 / 0.962 / 3/3 / 3.00 | 0.956 / 0.962 / 3/3 / 3.00 |

The final-calendar BPIC 2017 APT range result is **more** stable by these summaries than the historical result, but 2/12 comparisons still change leader and the low–high RN comparison has rho 0.543. Its allocation leader becomes stable across all six allocations, while mean rank agreement decreases from 0.924 to 0.752 and the top-three set changes in some allocation pairs. A stable leader is not full ranking or magnitude stability.

#### Morris sampling seeds and trajectory counts

The design comparison is seed 100 versus 200 at T80, each using its three-seed mean KPI. The trajectory entry averages the two within-design T20-versus-T80 comparisons; T20 is a nested prefix of T80. The full table also includes T10 and T40 and all trajectory pairs.

| Study | Dataset | KPI | Historical | Final-calendar |
|---|---|---|---|---|
| Morris seed | ACR | ACT | 1.000 / 1.000 / 1/1 / 3.00 | 1.000 / 1.000 / 1/1 / 3.00 |
| Morris seed | ACR | APT | 1.000 / 1.000 / 1/1 / 3.00 | 1.000 / 1.000 / 1/1 / 3.00 |
| Morris seed | ACR | AWT | 1.000 / 1.000 / 1/1 / 3.00 | 1.000 / 1.000 / 1/1 / 3.00 |
| Morris seed | BPIC 2017 | ACT | 1.000 / 1.000 / 1/1 / 3.00 | 1.000 / 1.000 / 1/1 / 3.00 |
| Morris seed | BPIC 2017 | APT | 0.800 / 0.771 / 0/1 / 2.00 | 0.800 / 0.771 / 0/1 / 2.00 |
| Morris seed | BPIC 2017 | AWT | 0.933 / 0.943 / 0/1 / 3.00 | 0.933 / 0.943 / 0/1 / 3.00 |
| T20–T80 | ACR | ACT | 0.967 / 0.971 / 2/2 / 2.50 | 0.967 / 0.971 / 2/2 / 2.50 |
| T20–T80 | ACR | APT | 0.933 / 0.914 / 2/2 / 3.00 | 0.933 / 0.914 / 2/2 / 3.00 |
| T20–T80 | ACR | AWT | 1.000 / 1.000 / 2/2 / 3.00 | 1.000 / 1.000 / 2/2 / 3.00 |
| T20–T80 | BPIC 2017 | ACT | 1.000 / 1.000 / 2/2 / 3.00 | 1.000 / 1.000 / 2/2 / 3.00 |
| T20–T80 | BPIC 2017 | APT | 0.867 / 0.857 / 0/2 / 2.50 | 0.867 / 0.857 / 0/2 / 2.50 |
| T20–T80 | BPIC 2017 | AWT | 0.967 / 0.971 / 2/2 / 3.00 | 0.967 / 0.971 / 2/2 / 3.00 |

At T80, the BPIC 2017 ACT leader agrees across designs, while APT and AWT leaders differ. Within each design, five of six leaders persist from T20 to T80; BPIC 2017 APT changes leader in both designs. These finite comparisons do not establish convergence.

#### Simulation-seed stability

The T80 rows pool six pairwise comparisons of individual simulations: three seed pairs separately within each of two Morris designs. K8 rows compare all 28 pairs among simulation seeds 100–107 for one T20 design and allocation seed 13. These are rankings of individual-replication Morris indices, not rankings based on a mean response.

| Study | Dataset | KPI | Historical | Final-calendar |
|---|---|---|---|---|
| T80 seeds | ACR | ACT | 0.956 / 0.962 / 6/6 / 2.33 | 0.956 / 0.962 / 6/6 / 2.33 |
| T80 seeds | ACR | APT | 0.933 / 0.933 / 6/6 / 3.00 | 0.867 / 0.848 / 6/6 / 3.00 |
| T80 seeds | ACR | AWT | 0.978 / 0.981 / 6/6 / 2.67 | 0.978 / 0.981 / 6/6 / 2.67 |
| T80 seeds | BPIC 2017 | ACT | 1.000 / 1.000 / 6/6 / 3.00 | 0.978 / 0.981 / 4/6 / 3.00 |
| T80 seeds | BPIC 2017 | APT | 0.911 / 0.924 / 4/6 / 2.67 | 0.911 / 0.914 / 6/6 / 3.00 |
| T80 seeds | BPIC 2017 | AWT | 0.933 / 0.943 / 6/6 / 2.67 | 0.933 / 0.943 / 6/6 / 2.67 |
| K8 seeds | ACR | ACT | 0.955 / 0.961 / 28/28 / 2.57 | 0.955 / 0.961 / 28/28 / 2.57 |
| K8 seeds | ACR | APT | 0.829 / 0.761 / 28/28 / 2.54 | 0.843 / 0.792 / 28/28 / 2.54 |
| K8 seeds | ACR | AWT | 0.983 / 0.986 / 28/28 / 2.75 | 0.983 / 0.986 / 28/28 / 2.75 |
| K8 seeds | BPIC 2017 | ACT | 0.971 / 0.976 / 28/28 / 3.00 | 1.000 / 1.000 / 28/28 / 3.00 |
| K8 seeds | BPIC 2017 | APT | 0.869 / 0.863 / 11/28 / 3.00 | 0.869 / 0.847 / 28/28 / 3.00 |
| K8 seeds | BPIC 2017 | AWT | 0.964 / 0.969 / 28/28 / 3.00 | 0.964 / 0.969 / 28/28 / 3.00 |

The earlier BPIC 2017 APT K8 claim of unstable leaders across individual simulation seeds must be revised: all eight corrected individual analyses have TRD as leader, although their mean rho is 0.847 and lower ranks vary. Conversely, corrected BPIC 2017 ACT leaders disagree in two of the six T80 seed-pair comparisons.

#### Decisions and limitations after correction

| Decision or conclusion | Assessment |
|---|---|
| Medium G | Retain unchanged as a transparent, preselected central range. Observed range effects and discretization prevent claiming universal rank invariance, equal operational effects or proven optimality. KPI fixes do not alter the realized input perturbations. |
| Allocation-aware analysis | Retain mean conditional `mu*` across the six prespecified allocations, alongside all individual sensitivities, rankings and spread. The broad RN sensitivity range persists; equal weights describe the six selected allocations, not a population distribution. |
| Morris design and trajectory count | Four levels and T20 remain practical initial settings, with T80 persisted for an extensible design. Two development sampling seeds and nested prefixes do not establish convergence on new models; assess stability before making stronger claims. |
| Simulation replications and cases | K3 and 3,000 cases remain initial validation settings. K3/K5/K8 retained leaders in one development allocation and design, but lower rankings change, notably BPIC 2017 APT; this does not prove K3 or 3,000 cases sufficient for all datasets. Consider K5 only after inspecting initial results and obtaining approval. |
| Independent validation | At reassessment, the design and deduplication remained coherent and the recovered smoke was eligible after input/hash checks; the proposal was not yet independent evidence or executable authorization. The subsequently approved initial results are in Section 9.7. |

**Recommendation at the time of reassessment:** retain Configuration G unchanged and proceed with the previously specified independent-validation design only after explicit approval, renewed hash/diagnostic checks, and preparation of a runner that honors the blocked v3 plan and corrected cache. Approval was subsequently given and the initial stage completed; see Section 9.7. Do not claim universal robustness or automatically extend to K5.

### 9.7 Completed independent T20/K3 validation

#### Execution, checks and preserved evidence

The three models and hashes in Section 9.2 were verified again before execution. The pinned v3 plan preserves the original sampled T80 matrices and uses their first 20 complete trajectories, Morris seed 100, four levels, the unchanged medium G, allocation seeds `1, 7, 13, 29, 53, 97`, simulation seeds `100, 101, 102`, 3,000 cases and the corrected calendar and interval-union KPI guards. No new discovery, recalibration or additional experimental stage was performed. All 2,520 allocation-profile configurations were checked against their approved mappings and parsed; the mathematical audit checked both distribution transformations and gateway steps. The persisted calendar and quantity diagnostics identify discretization limitations below. The mathematical audit does not by itself prove ranking robustness or identical operational changes.

| Dataset | Profile slots | Unique pairs | Duplicate slots | New pairs | Prior corrected pair |
|---|---:|---:|---:|---:|---:|
| BPIC 2012 | 2,520 | 1,710 | 810 | 1,709 | 1 |
| BPIC 2013 | 2,520 | 2,040 | 480 | 2,040 | 0 |
| Production | 2,520 | 2,115 | 405 | 2,115 | 0 |
| **Total** | **7,560** | **5,865** | **1,695** | **5,864** | **1** |

The one reused pair is the authenticated, offline-corrected BPIC 2012 smoke from Section 9.3. Three of the new pairs were first run as one approved smoke per dataset; the main run verified those three plus the recovered pair and executed the remaining **5,861**. All three new smokes and the main run recorded zero failures. This does not erase the earlier, separately documented failed smoke. The two-worker main run took **8 h 40 min 41 s** wall time, excluding preparation, the three new smoke runs and analysis; it is not a universal runtime estimate.

The analyzer reverified all 5,865 pair manifests, file hashes, input identities, event sidecars, and 3,000 unique finite, nonnegative case-KPI records per pair, then validated all 7,560 source-to-slot mappings. The v3 plan, configurations, event and case Parquet sidecars, process KPIs, diagnostics, manifests, attempts and full analysis are indexed under `REC/independent_validation_t20_k3_v3`; original profile configurations and T80 designs remain in the source paths recorded in that plan. The v3 plan SHA-256 is `76a48e14269099d8cf3bec1f973124b70a11445fe31708f7d2cdae65cd6c34f1`; `analysis/summary.json` records hashes for every output. Historical runner and analysis scripts were not copied into this standalone package; the source fingerprints and archived artifact identifiers are recorded in the archive manifest. The smoke runner SHA-256 is `1c68a66f5673cc0f960fe08a585df472db7a63d10fe0b1f099306577d4b9d73c`; it uses the pinned plan and same checkpointed campaign runner. The screen summary SHA-256 is `0ce4db92a2d5f9d4a9f4aaa1546e30d58011cb97aa0390c54c0a6f9a7c5ac215`. The additional summary script verifies the input analysis hashes and refuses to overwrite an existing summary.

#### Realized perturbations and comparability

The observed distribution scale endpoints are `0.9` and `1.1`, and the audited elementary-step scale change is 13.33% of baseline. Each perturbable gateway's grouped step has Aitchison distance `0.23`; across the respective datasets, 1,320, 480 and 3,120 gateway steps were checked, with maximum numerical errors below `2e-15`. An additional check of 9,240, 3,360 and 21,840 gateway vectors respectively found finite nonnegative normalized probabilities and unchanged support; these three baseline models have no structural-zero gateway branches. The value 0.23 is not a common percentage-point or operational-effect change.

| Dataset | AC baseline slots -> minimum; reduction | RC baseline scheduled hours/week -> minimum; reduction | RC frozen / coarse entries | RN total baseline -> maximum; increase | RN added scheduled-hours increase at maximum quantity |
|---|---|---|---:|---|---|
| BPIC 2012 | 75 -> 60; 20.00% | 3,543 -> 2,862; 19.22% | 0 / 1 of 47 | 47 -> 56; 19.15% | 17.75%–19.81% |
| BPIC 2013 | 109 -> 88; 19.27% | 54,050 -> 43,240; 20.00% | 0 / 0 of 1,081 | 1,081 -> 1,297; 19.98% | 19.98% |
| Production | 57 -> 46; 19.30% | 3,527 -> 2,842; 19.42% | 4 / 1 of 48 | 48 -> 57; 18.75% | 13.55%–22.14% |

RC hours in the table use baseline resource amounts at the sampled calendars and therefore exclude RN additions. The RN final column measures hours added by RN relative to the hours of those sampled calendars, across the six allocations and sampled RC levels at the maximum RN count; it is not the combined change from the original baseline. The baseline values 3,527 and 2,842 for Production are rounded. AC values are discretized slots, not necessarily hours. The full four-level counts appear in Section 9.2. BPIC 2013 also has 573 originally fixed zero-duration task–resource distributions, which remain zero under scaling. These observations support comparability by the specified relative-scale, availability, count and log-ratio measures, not equal realized service capacity, equal probability-point changes or equal effects on KPIs.

#### Allocation-aware sensitivity

For each fixed allocation, Morris was applied to the mean of the three corrected process-KPI responses at every configuration. The table reports `C_g`, the equal-weight mean of the six resulting conditional `mu*` values, in seconds per normalized Morris unit. It is not the Morris index of a response averaged across allocations, nor an allocation-population estimate.

| Dataset | KPI | TRD | AD | RC | AC | GW | RN |
|---|---|---:|---:|---:|---:|---:|---:|
| BPIC 2012 | ACT | 388.5 | 575.2 | 1,435.5 | 2,935.7 | 359.1 | 730.1 |
| BPIC 2012 | APT | 395.1 | 81.4 | 94.8 | 99.3 | 324.4 | 87.8 |
| BPIC 2012 | AWT | 133.5 | 477.6 | 1,620.3 | 3,047.5 | 140.7 | 745.6 |
| BPIC 2013 | ACT | 6,757.1 | 6,311.0 | 1,326.3 | 9,338.0 | 4,287.8 | 5,766.3 |
| BPIC 2013 | APT | 6,757.1 | 3,882.2 | 4,341.4 | 3,956.5 | 4,287.8 | 5,766.3 |
| BPIC 2013 | AWT | 0.0 | 9,090.6 | 4,434.6 | 11,702.1 | 0.0 | 0.0 |
| Production | ACT | 62,148.5 | 10,881.3 | 56,950.2 | 16,498.1 | 88,404.0 | 13,247.5 |
| Production | APT | 31,743.9 | 3,274.9 | 3,777.5 | 4,722.8 | 29,430.7 | 6,055.4 |
| Production | AWT | 33,254.9 | 8,660.7 | 60,961.3 | 13,989.3 | 58,834.9 | 13,656.8 |

These are descriptive point estimates for one design and six fixed allocations. Every group, allocation-specific index, rank and conditional trajectory-bootstrap half-width is retained in `analysis/morris_statistics.csv`; `analysis/allocation_aware_indices.csv` gives the mean, median and range across allocations for all 54 dataset/KPI/group combinations. In particular:

| Dataset | KPI | RN conditional `mu*` range | RN ranks across six allocations, sorted |
|---|---|---:|---|
| BPIC 2012 | ACT | 117.1–2,137.7 | 2, 3, 4, 6, 6, 6 |
| BPIC 2012 | APT | 54.0–163.2 | 3, 3, 6, 6, 6, 6 |
| BPIC 2012 | AWT | 99.1–2,089.5 | 2, 3, 3, 4, 6, 6 |
| BPIC 2013 | ACT | 4,919.4–6,699.5 | 2, 3, 4, 4, 4, 4 |
| BPIC 2013 | APT | 4,919.4–6,699.5 | 1, 2, 2, 2, 2, 2 |
| BPIC 2013 | AWT | 0–0 | tied 4th in all six |
| Production | ACT | 10,619.5–15,691.9 | 4, 5, 5, 5, 5, 5 |
| Production | APT | 3,270.1–9,995.1 | 3, 3, 3, 4, 4, 5 |
| Production | AWT | 9,681.6–16,338.9 | 3, 4, 4, 4, 4, 5 |

The ranges and ranks are observed finite-set variability, not confidence intervals. Especially for BPIC 2012 ACT/AWT, a single allocation can give a materially different RN result. They do not prove a causal mechanism or establish behavior under other staffing policies.

#### Ranking robustness and provisional precision

The first table compares all 15 pairs of allocation-specific mean-KPI rankings for each dataset/KPI. POA is agreement over the 15 group pairs; rho is Spearman correlation. `Top3 >=2` counts allocation pairs sharing at least two groups. The allocation flag applies the prospective thresholds in Section 9: leader agreement at least 12/15, `Top3 >=2` at least 12/15 and mean POA at least 13/15. `Unresolved` is not a pass.

| Dataset | KPI | Mean POA [min] | Mean rho [min] | Same leader | Top3 >=2 | Mean top3 overlap / 3 | Allocation screen |
|---|---|---|---|---:|---:|---:|---|
| BPIC 2012 | ACT | 0.840 [0.667] | 0.745 [0.371] | 15/15 | 15/15 | 2.467 | Flag |
| BPIC 2012 | APT | 0.858 [0.733] | 0.787 [0.600] | 15/15 | 15/15 | 2.200 | Flag |
| BPIC 2012 | AWT | 0.831 [0.667] | 0.752 [0.371] | 15/15 | 15/15 | 2.400 | Flag |
| BPIC 2013 | ACT | 0.942 [0.867] | 0.935 [0.829] | 15/15 | 15/15 | 2.467 | Pass descriptive screen |
| BPIC 2013 | APT | 0.827 [0.667] | 0.764 [0.486] | 10/15 | 15/15 | 2.467 | Flag |
| BPIC 2013 | AWT | unresolved | unresolved | unresolved | unresolved | unresolved | Unresolved ties |
| Production | ACT | 0.844 [0.733] | 0.832 [0.714] | 15/15 | 15/15 | 3.000 | Flag |
| Production | APT | 0.871 [0.733] | 0.863 [0.600] | 10/15 | 15/15 | 2.267 | Flag |
| Production | AWT | 0.880 [0.800] | 0.882 [0.771] | 7/15 | 15/15 | 2.667 | Flag |

The second table compares individual simulation-seed rankings within each allocation: six allocations times three seed pairs, or 18 comparisons. A differing leader or POA below 12/15 is a provisional replication-instability flag, not a K3/K5 test.

| Dataset | KPI | Mean POA [min] | Mean rho [min] | Same leader | Mean top3 overlap / 3 | POA < 12/15 | Individual-seed screen |
|---|---|---|---|---:|---:|---:|---|
| BPIC 2012 | ACT | 0.956 [0.867] | 0.962 [0.886] | 18/18 | 2.889 | 0 | No flag |
| BPIC 2012 | APT | 0.837 [0.667] | 0.790 [0.486] | 18/18 | 2.389 | 3 | Flag |
| BPIC 2012 | AWT | 0.941 [0.800] | 0.937 [0.771] | 18/18 | 3.000 | 0 | No flag |
| BPIC 2013 | ACT | 0.889 [0.733] | 0.867 [0.600] | 16/18 | 2.444 | 1 | Flag |
| BPIC 2013 | APT | 0.770 [0.600] | 0.670 [0.371] | 14/18 | 2.056 | 9 | Flag |
| BPIC 2013 | AWT | unresolved | unresolved | unresolved | unresolved | unresolved | Unresolved ties |
| Production | ACT | 0.844 [0.733] | 0.829 [0.657] | 12/18 | 2.889 | 4 | Flag |
| Production | APT | 0.859 [0.800] | 0.835 [0.714] | 12/18 | 2.667 | 0 | Flag |
| Production | AWT | 0.837 [0.667] | 0.810 [0.429] | 9/18 | 2.778 | 3 | Flag |

All comparisons, including each seed pair and ranking, are in `analysis/ranking_comparisons.csv`. The six allocation comparisons are not independent designs: they share Morris trajectories and seed IDs. Individual seed rankings are descriptive and their differences do not isolate simulation noise from interactions.

K3 conditional bootstrap precision was provisional. At K3, the numbers of allocations with at least one positive top-three group's 95% trajectory-bootstrap half-width above 25% of its `mu*` are, for ACT/APT/AWT respectively: BPIC 2012 **6/6/6**, BPIC 2013 **4/2/0**, Production **6/5/6**. The leading two estimates differ by no more than the sum of their half-widths in **6/6/6**, **0/3/6**, and **6/6/6** allocations, respectively. The completed K5 screen is reported in Section 9.9; it continues to flag Morris-index precision in all nine dataset/KPI combinations. These are descriptive bootstrap diagnostics, not formal significance tests or allocation uncertainty intervals.

#### BPIC 2013 AWT ties and interpretation

All six allocations have the same K3 conditional AWT indices: AC 11,702.1, AD 9,090.6, RC 4,434.6 and exact zeros for TRD, GW and RN. Thus the positive top three and their order are identifiable and identical across these allocations, but the three remaining groups tie. The predeclared full-ranking comparisons conservatively mark all 15 allocation and 18 replication comparisons unresolved; no arbitrary order is assigned and no POA/rho pass is claimed. The individual replications also have the same identifiable AC/AD/RC order across the six allocations, with varying magnitudes; this does not resolve the zero-effect ties.

An event-level spot check of allocation 13, simulation seed 100, and the first four trajectory configurations confirms the saved result: the TRD, RN and GW steps change ACT and APT but each has mean AWT `42,228.264775784` seconds. In those four saved traces, all 1,668 nonzero event waiting intervals occur at the first event of their case, although the total numbers of events and route assignments change. This is a limited descriptive check, not a proof of the underlying cause across the entire campaign or evidence that these factors cannot affect waiting in other models. The exact zeros and the 573 baseline zero distributions are model- and design-specific limitations; neither should be generalized.

#### Decisions and further stages

* **BPIC 2012:** The K5 allocation-aware leaders remain AC for ACT/AWT and TRD for APT. K5/K3 pairwise replication-ranking agreement is mixed (ACT improves slightly; APT/AWT decline slightly), and all three K5 trajectory screens flag broad top-three uncertainty. No further replication is justified automatically; T40 is the more direct follow-up if strict rankings are required.
* **BPIC 2013:** The allocation-aware leaders remain AC for ACT/AWT and TRD for APT. APT replication-pair agreement improves, ACT declines, and AWT retains the AC/AD/RC positive ordering with TRD/GW/RN still effectively zero. Do not rank the floating-point residuals for the three near-zero K5 groups.
* **Production:** Allocation-aware leaders remain GW for ACT, TRD for APT and RC for AWT. Individual-replication ranking agreement is mixed, and Production APT changes its allocation-specific leader once between K3 and K5. All three K5 trajectory screens flag uncertainty; T40 is a plausible targeted follow-up for strict ordering, not an automatic experiment. The frozen/coarse RC entries remain a comparability limitation regardless of replication count.

The approved K3-to-K5 extension added simulation seeds 103 and 104 for the same configurations, without changing G, the T20 design, allocations or other controls. It completed **3,910 new unique pairs** (1,140 BPIC 2012, 1,360 BPIC 2013, 1,410 Production), with **zero failures**, after re-verifying all **5,865 K3 pairs**; total combined unique pairs are **9,775** for **12,600 profile slots**. Recorded execution time was **27,811 seconds (7 h 43 min 31 s)**. The K5 output and analysis artifacts are indexed under `REC/independent_validation_t20_k5_v4`; the analysis manifest and per-output hashes are in its `analysis/summary.json`. The plan SHA-256 is `0cd0baf0deffb8bc3dc841e383fe28572a6774efe03942638e5fab51c0b05a2f`; the analysis-summary SHA-256 is `70fca75634f78885fa7573b40c8dee280a9ee0f48b7456168878d7d9bf432d40`. K8, T40/T80, another Morris seed and further allocation studies remain unapproved.

The K3 results initially supported retaining G as a transparent, model-conditional perturbation method and allocation-aware reporting. The completed K5 comparison strengthens the evidence for the allocation-aware leaders but does **not** establish universally stable full rankings or sufficient Morris precision. Medium G remains the preselected development-based default, not an independently optimized range. No range was recalibrated from these validation outcomes.

### 9.8 Offline five-dataset ranking stability and source attribution

This section preserves the earlier five-model comparison: corrected development results for ACR and BPIC 2017 plus T20/K3 validation for BPIC 2012, BPIC 2013 and Production. BPIC 2013 and Production are now supplementary to the selected five-model set; the current main-set consolidation is in Section 17. No simulations were launched and Configuration G was not changed. The validation tables here are K3 baselines; the completed K3-to-K5 comparison is in Section 9.9.

The earlier five-model comparison is preserved as a 5,886-row legacy table at [`previous_five_dataset_indices.csv`](supplementary/superseded/previous_five_dataset_indices.csv). That historical comparison contains ACR, BPIC 2012, BPIC 2013, BPIC 2017, and Production; it is **not** the current selected-five table. The current table at [`five_dataset_indices.csv`](selected/five_dataset_indices.csv) contains the allocation-aware T20/K3 results for ACR, BPIC 2017, BPIC 2012, Sepsis, and CallCenter (90 rows: five datasets × three KPIs × six parameter groups). Its `mean_conditional_mu_star` is the equal-weight mean of the six allocation-conditional indices; minimum and maximum are the observed allocation range, **not** a confidence interval. Per-allocation, per-seed indices and Morris intervals are retained in the dataset-specific analysis files listed in Section 16.2. The historical allocation-rank diagnostic is retained separately at [`previous_allocation_ranking_diagnostics.csv`](supplementary/superseded/previous_allocation_ranking_diagnostics.csv); it does not cover Sepsis or CallCenter. Resource task and capacity diagnostics for BPIC 2012, BPIC 2013, and Production are in [`supplementary/resource_task_allocation_diagnostics.csv`](supplementary/resource_task_allocation_diagnostics.csv) and [`supplementary/resource_capacity_allocation_summary.csv`](supplementary/resource_capacity_allocation_summary.csv). The corrected Morris-seed/trajectory comparison is retained in [`morris_kpi_robustness_comparisons.csv`](selected/morris_kpi_robustness_comparisons.csv), for ACR and BPIC 2017 where those comparisons were evaluated.

#### Allocation-aware rankings in the earlier five-model comparison

The following are allocation-aware point estimates, ordered by the mean conditional `mu*` across the six prespecified resource allocations. Values are seconds per normalized Morris-coordinate change. Allocation minima and maxima, per-allocation ranks, and Morris intervals for this legacy five-model comparison are in [`previous_five_dataset_indices.csv`](supplementary/superseded/previous_five_dataset_indices.csv). The current selected-five allocation-averaged indices are in [`five_dataset_indices.csv`](selected/five_dataset_indices.csv); detailed current K3/K5 results are listed by dataset in Section 16.2.

| Dataset | KPI | Ordered groups with mean conditional `mu*` |
|---|---|---|
| ACR | ACT | RC 10,804.0 > AC 2,992.8 > GW 2,839.1 > RN 1,973.6 > AD 1,244.2 > TRD 864.2 |
| ACR | APT | TRD 553.5 > GW 470.2 > RN 105.8 > AD 49.0 > AC 45.0 > RC 43.2 |
| ACR | AWT | RC 10,819.5 > AC 3,010.1 > GW 2,378.9 > RN 1,911.4 > AD 1,243.9 > TRD 564.8 |
| BPIC 2012 | ACT | AC 2,935.7 > RC 1,435.5 > RN 730.1 > AD 575.2 > TRD 388.5 > GW 359.1 |
| BPIC 2012 | APT | TRD 395.1 > GW 324.4 > AC 99.3 > RC 94.8 > RN 87.8 > AD 81.4 |
| BPIC 2012 | AWT | AC 3,047.5 > RC 1,620.3 > RN 745.6 > AD 477.6 > GW 140.7 > TRD 133.5 |
| BPIC 2013 | ACT | AC 9,338.0 > TRD 6,757.1 > AD 6,311.0 > RN 5,766.3 > GW 4,287.8 > RC 1,326.3 |
| BPIC 2013 | APT | TRD 6,757.1 > RN 5,766.3 > RC 4,341.4 > GW 4,287.8 > AC 3,956.5 > AD 3,882.2 |
| BPIC 2013 | AWT | AC 11,702.1 > AD 9,090.6 > RC 4,434.6 > GW = RN = TRD = 0 |
| BPIC 2017 | ACT | RC 2,689.4 > AC 2,145.1 > AD 881.6 > RN 768.8 > TRD 445.1 > GW 297.0 |
| BPIC 2017 | APT | TRD 428.4 > GW 259.9 > RN 147.8 > AC 87.7 > AD 84.2 > RC 82.3 |
| BPIC 2017 | AWT | RC 2,759.3 > AC 2,209.2 > AD 808.5 > RN 715.7 > GW 63.3 > TRD 58.1 |
| Production | ACT | GW 88,404.0 > TRD 62,148.5 > RC 56,950.2 > AC 16,498.1 > RN 13,247.5 > AD 10,881.3 |
| Production | APT | TRD 31,743.9 > GW 29,430.7 > RN 6,055.4 > AC 4,722.8 > RC 3,777.5 > AD 3,274.9 |
| Production | AWT | RC 60,961.3 > GW 58,834.9 > TRD 33,254.9 > AC 13,989.3 > RN 13,656.8 > AD 8,660.7 |

APT has the same allocation-aware leader, TRD, in all five models in this earlier comparison. This is not the selected-five result: Sepsis has GW as its APT leader, as summarized in Section 17. ACT and AWT leaders differ across models. Several leading pairs are close: the top-two `C_g` gap is 14.7% for BPIC 2013 APT, 7.3% for Production APT, and 3.5% for Production AWT. These are point-estimate gaps, not tests of equality. In BPIC 2013 AWT the three exact zero indices remain tied and are not given an artificial order.

#### Allocation ranking agreement and RN diagnostic

The pairwise comparison is across all 15 pairs of allocation seeds for each dataset/KPI, not a population-level uncertainty estimate. For validation, all 15 BPIC 2013 AWT pairs remain unresolved because of exact ties; they are excluded from mean POA, Spearman and top-one calculations. “Top3” is the mean number of shared groups in the two top-three sets.

| Evidence set | Group set | Usable allocation pairs | Mean POA | Mean Spearman | Same leader | Mean top-three overlap | Pairs sharing at least 2 of 3 |
|---|---|---:|---:|---:|---:|---:|---:|
| Development (ACR, BPIC 2017) | All six | 90/90 | 0.881 | 0.848 | 90/90 | 2.656 | 90/90 |
| Development (ACR, BPIC 2017) | Without RN | 90/90 | 0.923 | 0.904 | 90/90 | 2.778 | 90/90 |
| Independent validation (three datasets) | All six | 120/135 | 0.862 | 0.820 | 102/120 | 2.492 | 120/120 |
| Independent validation (three datasets) | Without RN | 120/135 | 0.913 | 0.893 | 107/120 | 2.783 | 118/120 |

Removing RN improves the mean agreement in these diagnostics, so RN is an important—but not exclusive—source of ranking changes. It does **not** establish that RN is the cause of the remaining changes: excluding a factor changes the ranking universe and the top-three set. In particular, BPIC 2013 APT POA/rho decrease from 0.827/0.764 to 0.773/0.620 after exclusion, while its top leader agreement changes from 10/15 to 15/15; Production AWT leader agreement stays at 7/15 with or without RN. At K5, BPIC 2013 APT remains 10/15 and Production AWT remains 7/15 for allocation-pair leader agreement. These cases show why the diagnostic cannot replace the original six-group analysis and why extra simulation replications do not eliminate genuine allocation dependence.

Across allocation comparisons, 161 of 1,350 comparable group-pair orders reverse in development (11.9%); 249 of 1,800 comparable group-pair orders reverse in validation (13.8%). Of those reversals, both groups' 95% Morris intervals overlap in both compared allocation profiles for 69/161 (43%) and 157/249 (63%), respectively. About 50% of development reversals and 68% of validation reversals involve at least one group that is in a top-three position in one of the two rankings. Therefore most leaders are stable, but the changes are not confined to the bottom of the ranking. Overlapping bootstrap intervals are descriptive uncertainty, not a formal test of rank equality; the intervals condition on each Morris design and do not include allocation-seed uncertainty.

For example, BPIC 2013 APT ranks TRD above RN for five allocations, but RN leads at allocation 97: `mu* = 6,699.5 ± 639.9` for RN and `6,555.2 ± 703.5` for TRD. Their bootstrap intervals overlap. Production AWT switches between RC and GW at allocations 7 and 97; their conditional intervals are broad and overlap. The full CSV retains the exact ranking and interval for every allocation and scenario rather than using these examples to impose a strict order.

#### Direct evidence about what the allocation seeds change

The Configuration G converter adds the same bounded number of integer resource instances at a given RN coordinate, but allocates those additions to resource entries using a seeded permutation of baseline capacity slots ([RN conversion](../backend/src/simulation_pipeline/convert_samples/convert_resource_numbers_g.py#L45); extracted resource entries retain their task assignments [here](../backend/src/simulation_pipeline/extract_parameters/extract_resource_numbers.py#L5)). The six seeds do not change the total RN quantity for the same Morris sample. They can and do change which resources, and hence which tasks' eligible resource pools, receive those instances.

The offline reconstruction reapplied the exact converter to the saved Morris inputs and baseline models and verified every resulting total against the saved `resource_realizations.csv`. At the same sample, the table reports the range of added scheduled hours across allocations divided by their six-allocation mean; zero-addition samples are excluded. “Task cells” are sample-by-task combinations.

| Dataset | Resource entries / tasks | Samples with RN additions / 140 | Task cells with allocation-dependent added capacity | Mean / maximum added-hours range across allocations |
|---|---:|---:|---:|---:|
| BPIC 2012 | 47 / 6 | 86 | 462/840 (55.0%) | 9.3% / 16.3% |
| BPIC 2013 | 1,081 / 3 | 108 | 324/420 (77.1%) | 0.0% / 0.0% |
| Production | 48 / 26 | 113 | 2,085/3,640 (57.3%) | 95.6% / 162.5% |

The zero BPIC 2013 added-hours range is expected because all its resource entries use the same generic schedule: allocations still shift added counts among resource/task pools, but do not change the sum of scheduled resource-hours. In Production, resource schedules differ, so an identical number of added instances can correspond to very different scheduled hours. These are realized capacity and static task-coverage differences, not direct proof of which tasks become simulation bottlenecks. The saved event traces include event-level task, resource and timing fields, but this analysis did not estimate a causal utilization/bottleneck model; bottleneck attribution remains a hypothesis.

#### Distinguishing the other sources of instability

| Potential source | Evidence in the corrected saved results | Assessment |
|---|---|---|
| Simulation randomness / replication count | The K3 validation seed comparisons flag BPIC 2012 APT, BPIC 2013 ACT/APT, and all three Production KPIs; BPIC 2013 AWT remains tied. Section 9.9 reports the completed K5 comparison: replication-pair ranking agreement improves for four of eight untied dataset/KPI rows and declines for four; typical empirical response SE decreases, but not for every configuration. | Confirmed contributor for some KPIs; K5 does not eliminate all instability or justify a universal replication count. |
| Morris sampling randomness / trajectory count | The two corrected development designs (Morris seeds 100 and 200) at T20 agree on the leader for 4/6 dataset/KPI rows (mean POA/rho 0.911/0.905). T20 versus T80 across both seeds has mean POA/rho 0.956/0.952 and 10/12 leader matches. The mean directional relative `mu*` error is 8.1% at T20 and 6.1% at T40. The reported 26.3% and 24.8% are averages of per-design maxima for the worst dataset/KPI row, not maximum individual differences; the largest individual differences are 31.0% at T20 and 28.1% at T40. The mean T20/T80 CI-width ratio is 1.94. T40 versus T80 has 11/12 leader matches. At T80 the two seeds still match leaders in only 4/6 rows. | More trajectories reduce index uncertainty on these development designs, but do not eliminate design-seed differences. Validation has one Morris design and cannot independently quantify this source yet. |
| Perturbation range | Across 108 corrected low/medium/high pair comparisons for one changed factor at a time, mean POA/rho and top-one agreement are ACT 0.937/0.933/88.9%, APT 0.841/0.817/77.8%, AWT 0.941/0.938/88.9%. | Confirmed, strongest for APT. Medium remains a transparent central setting, not a rank-invariant or validation-optimized range. |
| RN allocation policy | The RN-excluded diagnostic improves the average POA/rho but task-level allocations and scheduled hours differ substantially; some leader changes remain without RN. | Confirmed important mechanism; does not justify removing RN or changing G without a separately designed study. |
| Discretization / rounding | Four grid levels do not imply four distinct operational levels for every parameter. At the medium range, RC frozen/coarse entries are ACR 4/7 of 561, BPIC 2017 0/0 of 105, BPIC 2012 0/1 of 47, BPIC 2013 0/0 of 1,081, and Production 4/1 of 48. Resource counts are integer-rounded. BPIC 2013 also has 573 originally fixed zero-duration task-resource distributions that remain zero under scaling. | Confirmed constraint on realized perturbation comparability; more simulation replications cannot repair frozen/coarse input dimensions. |
| KPI or Morris calculation defect | The final calendar and interval-union corrections are post-simulation KPI corrections. They do not alter generated events or the G perturbations, but the corrected KPI values do change some sensitivity results, notably BPIC 2017 APT. All results summarized here use the corrected outputs; historical tables in Sections 6 and 8 are superseded. | The known defects are corrected and their effects reassessed. No evidence in this analysis establishes a further calculation defect. |

The comparisons above are descriptive and conditional: bootstrap intervals quantify Morris-design uncertainty, individual seed comparisons describe finite simulation replications, and the six allocation seeds are a fixed prespecified set—not a random sample from a population of staffing policies. Range and alternative-trajectory comparisons remain development evidence; independent validation uses only the medium range and one T20 Morris design, with both K3 and K5 replication means now available. All five-dataset simulation evidence discussed here is Prosimos evidence. It does not demonstrate equivalent BIMP behavior.

#### Assessment and recommendations

Configuration G remains methodologically defensible as a transparent, conditional perturbation method, and the corrected five-dataset findings do not warrant changing its transformations or recalibrating its ranges. The evidence does not justify treating all six heterogeneous factors as equal physical perturbations or interpreting a strict total ordering as universally stable. Allocation-aware reporting is warranted: show `C_g`, all allocation-specific values/ranks and finite-set variability; retain exact ties and report close leading groups together or as an unresolved ordering, without claiming that overlapping intervals prove equivalence.

| Recommendation | Scientific reason and expected benefit | Approximate cost / status |
|---|---|---|
| Keep Configuration G and the medium range unchanged. | Avoids post-hoc tuning on the independent datasets; the method's defined transforms remain comparable by their stated mathematical measures, while realized effects remain model-specific. | No simulation cost. |
| Retain the completed K5 validation; do not extend replications automatically. | K5 lowers median empirical response SE for every dataset/KPI but does not improve replication-pair ranking agreement uniformly; it does not remove allocation dependence or ties. | Completed: 3,910 new unique pairs, 0 failures, 7 h 43 min 31 s. No further replication stage is approved. |
| Report influential sets and uncertainty alongside exact indices; do not force a strict order for close groups or exact ties. | Many reversals involve top-three groups, while close leaders' conditional intervals often overlap; BPIC 2013 AWT has an exact three-way zero tie. This improves interpretability without changing the estimand. | No additional simulations. |
| Do not increase T automatically; consider a targeted T40 extension if strict validation rankings are required. | All nine K5 dataset/KPI trajectory screens remain flagged; 48/54 allocation profiles have at least one top-three half-width above 25% of `mu*`. T40 targets Morris uncertainty, unlike more simulation seeds, but cannot resolve allocation dependence or structural ties. | A T20-to-T40 extension at K5 across all datasets/allocations/seeds would add 12,600 profile slots and an estimated 9,780 unique pairs at the observed 77.6% deduplication ratio. At K5's observed throughput, roughly 19.3 wall hours; estimate only, separate approval required. |
| Retain the six-allocation mean conditional estimand; do not revise the allocation rule based on ranking metrics alone. | The allocations preserve total quantity but alter task-pool and, for Production, scheduled-hour capacity. This is a real conditional-management effect; changing the rule would answer a different scientific question. | No additional runs for current reporting. If population-level allocation inference becomes a separate objective, one additional T20 allocation at K5 is roughly 2,100 slots and up to about 1,535 new pairs after reuse, approximately 2.3 hours at observed throughput; this is optional and requires approval. |

**Conclusion:** the instability limits interpretation of a single strict ranking; it does not invalidate Configuration G. The primary evidence supports keeping G unchanged and reporting allocation-aware conditional sensitivity and uncertainty. K5 is complete and adequate for the approved replication stage; the remaining precision flags point to Morris trajectories as the relevant optional follow-up if stricter rankings are needed. No additional experiment has been started or is authorized here.

### 9.9 Completed T20/K5 replication extension and direct comparison

The approved extension added only simulation seeds 103 and 104 to the existing medium-G, four-level, T20 design, retaining the six allocation seeds, 3,000 cases and corrected KPI implementation. It completed **3,910 new unique pairs** (1,140 BPIC 2012, 1,360 BPIC 2013, 1,410 Production) with **zero failures**. All **5,865 existing K3 pairs** were reverified; the combined evidence contains **9,775 unique pairs** across **12,600 profile slots** after deduplication. The recorded extension runtime was **27,811 seconds (7 h 43 min 31 s)**. The offline analyzer reverified the K3 and K5 manifests and case counts and generated 12,600 configuration/seed provenance rows. No further simulation was launched.

The event records, case KPIs, simulation configurations, manifests and analysis outputs are indexed under `REC/independent_validation_t20_k5_v4`. The pinned plan SHA-256 is `0cd0baf0deffb8bc3dc841e383fe28572a6774efe03942638e5fab51c0b05a2f`; `analysis/summary.json` records each output's row count and SHA-256, and its own SHA-256 is `70fca75634f78885fa7573b40c8dee280a9ee0f48b7456168878d7d9bf432d40`. Key outputs include `k3_k5_index_comparison.csv` (378 rows), `k3_k5_ranking_comparisons.csv` (63), `replication_pairwise_stability.csv` (702), `response_mean_precision.csv` (9), `k5_trajectory_precision_summary.csv` (9), and `provenance.csv` (12,600).

For the offline analysis invocation only, the imported campaign module's missing `CASES` attribute was bound in memory to the already pinned `recovery.CASES` value (3,000) before calling the analysis-only runner. The analyzer and plan files were restored/verified against their pinned SHA-256 values; this compatibility alias changed neither saved simulation data nor experiment settings.

#### Allocation-aware scores and full rankings

The following values are `C_g`, the equal-weight mean of the six allocation-conditional `mu*` indices after averaging each configuration's KPI over K3 or K5 simulation seeds. They are seconds per normalized Morris-coordinate change. Full values are shown so rank changes are not hidden by reporting only leaders.

| Dataset | KPI | K3 ordered groups (`C_g`) | K5 ordered groups (`C_g`) |
|---|---|---|---|
| BPIC 2012 | ACT | AC 2,935.7 > RC 1,435.5 > RN 730.1 > AD 575.2 > TRD 388.5 > GW 359.1 | AC 2,902.4 > RC 1,418.6 > RN 722.1 > AD 510.0 > TRD 387.2 > GW 351.4 |
| BPIC 2012 | APT | TRD 395.1 > GW 324.4 > AC 99.3 > RC 94.8 > RN 87.8 > AD 81.4 | TRD 387.3 > GW 324.9 > RC 87.0 > RN 85.2 > AD 84.9 > AC 84.8 |
| BPIC 2012 | AWT | AC 3,047.5 > RC 1,620.3 > RN 745.6 > AD 477.6 > GW 140.7 > TRD 133.5 | AC 2,994.7 > RC 1,609.5 > RN 733.6 > AD 402.6 > TRD 123.4 > GW 120.8 |
| BPIC 2013 | ACT | AC 9,338.0 > TRD 6,757.1 > AD 6,311.0 > RN 5,766.3 > GW 4,287.8 > RC 1,326.3 | AC 8,117.3 > TRD 6,624.4 > RN 5,718.8 > AD 5,508.3 > GW 4,333.8 > RC 1,012.2 |
| BPIC 2013 | APT | TRD 6,757.1 > RN 5,766.3 > RC 4,341.4 > GW 4,287.8 > AC 3,956.5 > AD 3,882.2 | TRD 6,624.4 > RN 5,718.8 > RC 4,333.9 > GW 4,333.8 > AD 4,055.6 > AC 3,647.2 |
| BPIC 2013 | AWT | AC 11,702.1 > AD 9,090.6 > RC 4,434.6 > TRD = GW = RN = 0 | AC 9,914.3 > AD 7,841.4 > RC 4,428.3 > TRD ≈ GW ≈ RN ≈ 0 |
| Production | ACT | GW 88,404.0 > TRD 62,148.5 > RC 56,950.2 > AC 16,498.1 > RN 13,247.5 > AD 10,881.3 | GW 87,749.3 > TRD 64,112.9 > RC 56,369.7 > AC 15,290.6 > RN 12,441.2 > AD 9,296.2 |
| Production | APT | TRD 31,743.9 > GW 29,430.7 > RN 6,055.4 > AC 4,722.8 > RC 3,777.5 > AD 3,274.9 | TRD 32,427.6 > GW 29,317.8 > RN 5,524.8 > AC 4,204.3 > AD 2,897.7 > RC 2,858.5 |
| Production | AWT | RC 60,961.3 > GW 58,834.9 > TRD 33,254.9 > AC 13,989.3 > RN 13,656.8 > AD 8,660.7 | RC 60,349.6 > GW 58,386.6 > TRD 34,058.8 > RN 13,768.1 > AC 13,016.4 > AD 7,257.3 |

Across the nine dataset/KPI combinations, the allocation-aware leader is unchanged from K3 to K5 in **9/9** cases. The leading three retain at least two groups in every case; the exact top-three set is unchanged in **7/9** cases. Among the eight cases without a structural tie, allocation-aware POA/Spearman average **0.933/0.921**, but the complete strict group order is identical in only **2/8** cases. Most changes concern lower or closely valued groups. For example, BPIC 2012 APT's K5 AC/AD/RC/RN values are close, BPIC 2013 APT's K5 RC and GW differ by only 0.1, and Production APT's AD and RC switch positions with a small gap.

For BPIC 2013 AWT, the K3 TRD/GW/RN values are exact zeros. K5 yields only floating-point residuals for those groups (each allocation-aware mean is below `3.1e-11`, versus `4,428.3` for RC), so the apparent order of those residuals is not scientifically meaningful. They remain tied at zero for interpretation; no strict ranking or nonzero effect is claimed.

#### Ranking agreement across allocations and replications

| Dataset | KPI | Allocation-aware K3→K5 POA / rho | Same leader; top-three overlap | Across-allocation POA / rho (K3→K5); same leader among 15 pairs |
|---|---|---|---|---|
| BPIC 2012 | ACT | 1.000 / 1.000 | Yes; 3/3 | 0.840 / 0.745 → 0.836 / 0.722; 15/15 → 15/15 |
| BPIC 2012 | APT | 0.800 / 0.657 | Yes; 2/3 | 0.858 / 0.787 → 0.782 / 0.691; 15/15 → 15/15 |
| BPIC 2012 | AWT | 0.933 / 0.943 | Yes; 3/3 | 0.831 / 0.752 → 0.827 / 0.749; 15/15 → 15/15 |
| BPIC 2013 | ACT | 0.933 / 0.943 | Yes; 2/3 | 0.942 / 0.935 → 0.938 / 0.935; 15/15 → 15/15 |
| BPIC 2013 | APT | 0.933 / 0.943 | Yes; 3/3 | 0.827 / 0.764 → 0.858 / 0.821; 10/15 → 10/15 |
| BPIC 2013 | AWT | Unresolved tie | AC leader; positive top-three 3/3 | Unresolved ties at both K3 and K5 |
| Production | ACT | 1.000 / 1.000 | Yes; 3/3 | 0.844 / 0.832 → 0.902 / 0.909; 15/15 → 15/15 |
| Production | APT | 0.933 / 0.943 | Yes; 3/3 | 0.871 / 0.863 → 0.929 / 0.939; 10/15 → 15/15 |
| Production | AWT | 0.933 / 0.943 | Yes; 3/3 | 0.880 / 0.882 → 0.898 / 0.905; 7/15 → 7/15 |

POA and Spearman in the second part of the final column compare all 15 pairs of allocation-specific rankings at each replication level. K5 improves some allocation-pair averages, lowers others and leaves the BPIC 2013 APT and Production AWT leader agreement unchanged; allocation dependence therefore persists. Comparing K3 versus K5 within each allocation, the leader is unchanged in **47/48** untied cases, mean POA/rho is **0.957/0.957**, all **48/48** pairs retain at least two of the top three, and **39/48** retain the exact top-three set. Three allocation profiles have a greater-than-20% relative change in a top-three index (two Production APT and one Production AWT). The one allocation-specific leader switch is Production APT at allocation seed 1 (GW at K3, TRD at K5). These comparisons share the same Morris design and are descriptive, not independent samples.

The separate within-allocation simulation-seed comparison does **not** show uniform improvement:

| Dataset | KPI | Mean pairwise POA K3→K5 | Mean Spearman rho K3→K5 | Same leader among seed pairs K3→K5 |
|---|---|---|---|---|
| BPIC 2012 | ACT | 0.956 → 0.962 | 0.962 → 0.967 | 18/18 → 60/60 |
| BPIC 2012 | APT | 0.837 → 0.833 | 0.790 → 0.774 | 18/18 → 60/60 |
| BPIC 2012 | AWT | 0.941 → 0.931 | 0.937 → 0.928 | 18/18 → 60/60 |
| BPIC 2013 | ACT | 0.889 → 0.876 | 0.867 → 0.842 | 16/18 → 48/60 |
| BPIC 2013 | APT | 0.770 → 0.811 | 0.670 → 0.749 | 14/18 → 48/60 |
| BPIC 2013 | AWT | Unresolved tie | Unresolved tie | Unresolved |
| Production | ACT | 0.844 → 0.856 | 0.829 → 0.843 | 12/18 → 36/60 |
| Production | APT | 0.859 → 0.849 | 0.835 → 0.823 | 12/18 → 36/60 |
| Production | AWT | 0.837 → 0.853 | 0.810 → 0.832 | 9/18 → 29/60 |

Across the eight untied rows, mean pairwise POA and rho improve in four and decline in four. K5 creates more seed pairs (60 rather than 18 per row), so raw counts are not directly comparable; the changes show that adding two replications reveals both consistent and discordant seed pairs, not that every ranking becomes more stable.

#### Precision and decision implications

The median empirical standard error of the configuration-level mean KPI response is lower at K5 for **all nine** dataset/KPI combinations: the K5/K3 median ratio ranges from **0.733 to 0.805**, and the empirical SE is lower for **66.8%–76.8%** of configurations in each row. However, the mean SE ratio exceeds 1 in seven of nine rows, indicating that occasional large changes remain; the improvement is typical, not universal.

The mean Morris `mu*` confidence half-width, averaged over the six allocations and six groups, decreases in **7/9** dataset/KPI rows, with K5/K3 ratios from **0.881 to 1.026**; BPIC 2013 ACT and AWT widen slightly. More importantly for trajectory count, **all nine** K5 precision screens are flagged under the existing screen (a positive top-three half-width above 25% of `mu*`, or the top-two gap no greater than the sum of their half-widths). At K5, **48/54** allocation profiles have at least one positive top-three group's 95% half-width above 25% of its `mu*`, and in **50/54** profiles the top-two gap is no greater than the sum of their half-widths. These are descriptive bootstrap precision screens, not rank-equality tests. The result supports considering a T40 extension if the research claim requires more decisive full rankings; it does not imply T40 will resolve allocation effects or exact ties.

The approved K5 stage supports retaining Configuration G unchanged for this independent validation and shows that the allocation-aware APT/TRD and process-specific ACT/AWT leaders persist when two additional simulation seeds are included. It does not rule out sensitivity to other seeds or Morris designs. It is **not** sufficient to claim precise strict ordering for all six groups: full orders change, some seed-level agreement remains modest, and all nine trajectory screens flag uncertainty. Do not add K8 or another Morris design automatically. If tighter validation rankings are needed, a nested T20-to-T40 extension using existing model/configuration mappings would add 12,600 gross slots; at the observed 77.6% deduplication ratio this is approximately 9,780 unique pairs and about 19.3 hours at the K5 observed throughput. This is a planning estimate only; T40 requires separate approval. No such extension has been started.

### 9.10 Dataset-by-dataset consolidated assessment

This is an offline assessment of the corrected evidence in Sections 9.5–9.9. Its legacy validation set includes BPIC 2012, BPIC 2013 and Production; BPIC 2013 and Production remain supplementary in the current selected set, whose consolidation is Section 17. It adds no simulations, changes no thresholds, and leaves Configuration G and the approved designs unchanged. A **successful** transformation check means the mathematical transformation and finite constraints were verified; it does not mean all groups have equal physical effects. **Partial** means the estimate or interpretation has a documented uncertainty or comparability limitation. **Problematic** is reserved for a requested strict ranking that is unidentified or fails a prespecified screen. **Not evaluated** means the required design comparison does not exist.

The complete rankings and all six `mu*` scores remain in Sections 9.8–9.9. The 95% interval envelopes below summarize the six allocation-conditional Morris intervals for each leading group: the envelope runs from the smallest lower endpoint to the largest upper endpoint among those six intervals. It is **not** a confidence interval for the allocation-averaged `C_g`. The finite allocation range is also not a confidence interval. Exact conditional interval endpoints for each dataset's packaged K3 results are in its `analysis/*/morris_statistics.csv`; K5 interval and precision outputs are in the BPIC 2012 and Sepsis dataset-specific analysis folders. The 90-row consolidated table contains allocation-averaged scores, not per-allocation confidence endpoints.

#### Leading effects and Morris intervals

Each entry gives `C_g (min–max across allocations); envelope of the six conditional 95% Morris intervals`. Values are in seconds per normalized Morris-coordinate change. K3 development data are for ACR and BPIC 2017; K3 and K5 independent-validation data use the six approved allocations.

| Dataset | KPI | K3 allocation-aware leading groups |
|---|---|---|
| ACR | ACT | RC 10,804 (10,699–10,988); CI envelope 9,505–12,373. AC 2,993 (2,723–3,180); 2,188–3,802. GW 2,839 (2,465–3,077); 1,753–3,902. |
| ACR | APT | TRD 554 (533–581); 507–609. GW 470 (451–496); 357–588. RN 106 (59–189); 35–228. |
| ACR | AWT | RC 10,820 (10,708–11,022); 9,519–12,398. AC 3,010 (2,734–3,207); 2,191–3,823. GW 2,379 (2,016–2,594); 1,398–3,337. |
| BPIC 2017 | ACT | RC 2,689 (2,655–2,721); 1,819–3,561. AC 2,145 (2,107–2,187); 1,393–2,922. AD 882 (767–938); 696–1,016. |
| BPIC 2017 | APT | TRD 428 (404–449); 363–485. GW 260 (230–280); 152–364. RN 148 (50–230); 27–308. |
| BPIC 2017 | AWT | RC 2,759 (2,738–2,791); 1,878–3,620. AC 2,209 (2,170–2,283); 1,439–3,026. AD 809 (720–857); 658–948. |
| BPIC 2012 | ACT | AC 2,936 (2,879–2,968); 2,076–3,820. RC 1,436 (1,387–1,557); 531–2,403. RN 730 (117–2,138); 75–2,283. |
| BPIC 2012 | APT | TRD 395 (374–417); 338–449. GW 324 (313–340); 220–442. AC 99 (95–107); 71–135. |
| BPIC 2012 | AWT | AC 3,048 (2,984–3,086); 2,128–3,981. RC 1,620 (1,560–1,758); 686–2,625. RN 746 (99–2,090); 69–2,244. |
| BPIC 2013 | ACT | AC 9,338 (9,105–9,634); 7,699–10,958. TRD 6,757 (6,555–6,981); 5,852–7,649. AD 6,311 (6,108–6,603); 2,816–9,973. |
| BPIC 2013 | APT | TRD 6,757 (6,555–6,981); 5,852–7,649. RN 5,766 (4,919–6,700); 4,414–7,339. RC 4,341 (4,015–4,806); 3,216–5,456. |
| BPIC 2013 | AWT | AC 11,702 (11,702–11,702); 10,188–13,216. AD 9,091 (9,091–9,091); 7,109–11,072. RC 4,435 (4,435–4,435); 4,182–4,687. TRD, GW and RN are tied at zero. |
| Production | ACT | GW 88,404 (64,675–127,499); 43,869–199,451. TRD 62,149 (36,667–92,015); 29,530–141,492. RC 56,950 (49,810–66,900); 41,428–92,372. |
| Production | APT | TRD 31,744 (30,460–32,837); 27,922–35,258. GW 29,431 (26,691–32,375); 19,591–40,145. RN 6,055 (3,270–9,995); 2,038–12,163. |
| Production | AWT | RC 60,961 (53,506–72,425); 47,630–96,917. GW 58,835 (32,907–96,912); 17,919–164,848. TRD 33,255 (9,104–62,609); 3,622–110,718. |

The K5 leading-group comparison is:

| Dataset | KPI | K5 allocation-aware leading groups |
|---|---|---|
| BPIC 2012 | ACT | AC 2,902 (2,855–2,934); CI envelope 2,082–3,726. RC 1,419 (1,382–1,537); 551–2,356. RN 722 (88–2,130); 61–2,240. |
| BPIC 2012 | APT | TRD 387 (371–407); 347–434. GW 325 (312–340); 219–442. RC 87 (75–96); 55–119. |
| BPIC 2012 | AWT | AC 2,995 (2,942–3,023); 2,130–3,864. RC 1,610 (1,531–1,744); 676–2,584. RN 734 (51–2,083); 31–2,204. |
| BPIC 2013 | ACT | AC 8,117 (7,882–8,325); 6,288–9,774. TRD 6,624 (6,336–6,961); 5,786–7,448. RN 5,719 (5,038–6,640); 4,600–7,262. |
| BPIC 2013 | APT | TRD 6,624 (6,336–6,961); 5,786–7,448. RN 5,719 (5,038–6,640); 4,600–7,262. RC 4,334 (3,990–4,702); 3,488–5,222. |
| BPIC 2013 | AWT | AC 9,914 (9,914–9,914); 8,403–11,426. AD 7,841 (7,841–7,841); 5,742–9,941. RC 4,428 (4,428–4,428); 4,193–4,663. TRD, GW and RN remain numerical zero for interpretation. |
| Production | ACT | GW 87,749 (65,250–117,145); 41,886–177,605. TRD 64,113 (38,453–88,228); 32,823–132,237. RC 56,370 (48,913–61,073); 43,181–75,813. |
| Production | APT | TRD 32,428 (31,904–32,925); 29,902–35,028. GW 29,318 (27,654–30,682); 20,809–38,805. RN 5,525 (3,081–10,060); 1,955–11,489. |
| Production | AWT | RC 60,350 (52,774–65,262); 47,825–80,563. GW 58,387 (35,184–87,480); 16,213–144,004. TRD 34,059 (9,192–58,180); 4,649–101,126. |

The CI envelopes show why a close `C_g` ordering is not equivalent to a resolved rank. Production's ACT top three, Production AWT's RC/GW pair, BPIC 2012 ACT/AWT's RC/RN contrasts, and BPIC 2013 ACT's AD effect have broad conditional intervals. Conversely, an allocation range can be much wider than its within-allocation Morris interval, as with RN for BPIC 2012 ACT/AWT; these are distinct uncertainty sources.

#### Allocation stability, including top-two agreement

Top-two agreement below is the mean number of shared groups in the two top-two sets, out of two; it is descriptive and has no separate pass threshold. For the existing allocation screen, the unchanged requirements are leader agreement at least 12/15, at least 12/15 pairs sharing two or more top-three groups, and mean POA at least 13/15 (0.867). The same numeric screen is shown for development as a retrospective diagnostic; the development results were not an independent-validation acceptance test.

| Dataset | KPI | K3 mean POA / rho | Same leader | Mean top-two / top-three overlap | Pairs with top-three overlap >=2 | Screen |
|---|---|---:|---:|---:|---:|---|
| ACR | ACT | 0.822 / 0.764 | 15/15 | 1.40/2; 2.67/3 | 15/15 | Flag: POA |
| ACR | APT | 0.902 / 0.890 | 15/15 | 2.00/2; 3.00/3 | 15/15 | Pass diagnostic |
| ACR | AWT | 0.916 / 0.886 | 15/15 | 1.67/2; 2.67/3 | 15/15 | Pass diagnostic |
| BPIC 2017 | ACT | 0.920 / 0.897 | 15/15 | 2.00/2; 2.47/3 | 15/15 | Pass diagnostic |
| BPIC 2017 | APT | 0.822 / 0.752 | 15/15 | 2.00/2; 2.67/3 | 15/15 | Flag: POA |
| BPIC 2017 | AWT | 0.902 / 0.897 | 15/15 | 2.00/2; 2.47/3 | 15/15 | Pass diagnostic |
| BPIC 2012 | ACT | 0.840 / 0.745 | 15/15 | 1.67/2; 2.47/3 | 15/15 | Flag: POA |
| BPIC 2012 | APT | 0.858 / 0.787 | 15/15 | 2.00/2; 2.20/3 | 15/15 | Flag: POA |
| BPIC 2012 | AWT | 0.831 / 0.752 | 15/15 | 1.67/2; 2.40/3 | 15/15 | Flag: POA |
| BPIC 2013 | ACT | 0.942 / 0.935 | 15/15 | 1.67/2; 2.47/3 | 15/15 | Pass |
| BPIC 2013 | APT | 0.827 / 0.764 | 10/15 | 2.00/2; 2.47/3 | 15/15 | Flag: leader, POA |
| BPIC 2013 | AWT | Unresolved | Unresolved | Positive top-two and top-three order retained; three zeros tied | Unresolved | Strict six-group ranking not evaluable |
| Production | ACT | 0.844 / 0.832 | 15/15 | 1.40/2; 3.00/3 | 15/15 | Flag: POA |
| Production | APT | 0.871 / 0.863 | 10/15 | 2.00/2; 2.27/3 | 15/15 | Flag: leader |
| Production | AWT | 0.880 / 0.882 | 7/15 | 2.00/2; 2.67/3 | 15/15 | Flag: leader |

At K5, allocation-pair POA/rho are respectively 0.836/0.722, 0.782/0.691 and 0.827/0.749 for BPIC 2012 ACT/APT/AWT; 0.938/0.935 and 0.858/0.821 for BPIC 2013 ACT/APT; and 0.902/0.909, 0.929/0.939 and 0.898/0.905 for Production ACT/APT/AWT. The matching top-two shared-group means are 1.67, 2.00, 1.67; 1.67, 2.00; and 1.40, 2.00, 2.00, respectively. Leader agreements are 15/15, 15/15, 15/15; 15/15, 10/15; and 15/15, 15/15, 7/15. BPIC 2013 AWT remains tied and is not assigned a strict POA or Spearman value. K5 improves some allocation summaries and worsens others; it does not remove allocation dependence.

For the direct K3-to-K5 comparison, the allocation-aware leader remains unchanged in all nine dataset/KPI rows. The top-two set is unchanged in all eight untied rows; exact top-three membership is unchanged in seven of nine. Within the six matched allocation profiles, K3/K5 leader agreement is 47/48 untied comparisons, mean POA/rho is 0.957/0.957, and all 48 retain at least two of the top three; only 39/48 retain the exact top three. Production APT has the one allocation-specific leader switch; two Production APT and one Production AWT profile also exceed the existing 20% top-three-index-change screen. These findings are consistent with allocation dependence, not a defect in the parameter converter.

#### Simulation-replication stability

For independent validation, the replication comparison uses the pairwise rankings of individual simulation-seed Morris indices within each allocation: 18 pairs at K3 and 60 at K5. The existing screen flags a changed leader or any POA below 12/15 (0.8). Mean top-two and top-three are shared-group counts, not pass thresholds.

| Dataset | KPI | K3: POA / rho; leader; top-two; top-three | K5: POA / rho; leader; top-two; top-three | Screen interpretation |
|---|---|---|---|---|
| BPIC 2012 | ACT | 0.956 / 0.962; 18/18; 2.00; 2.89 | 0.962 / 0.967; 60/60; 2.00; 2.87 | No flag at either K |
| BPIC 2012 | APT | 0.837 / 0.790; 18/18; 2.00; 2.39 | 0.833 / 0.774; 60/60; 2.00; 2.40 | Flag persists |
| BPIC 2012 | AWT | 0.941 / 0.937; 18/18; 2.00; 3.00 | 0.931 / 0.928; 60/60; 2.00; 2.93 | No flag at either K |
| BPIC 2013 | ACT | 0.889 / 0.867; 16/18; 1.22; 2.44 | 0.876 / 0.842; 48/60; 1.23; 2.52 | Flag persists; K5 does not improve the mean agreement |
| BPIC 2013 | APT | 0.770 / 0.670; 14/18; 1.89; 2.06 | 0.811 / 0.749; 48/60; 1.82; 2.27 | Flag persists; modest mean improvement |
| BPIC 2013 | AWT | Unresolved three-way zero tie | Unresolved three-way zero tie | Do not rank the zero groups |
| Production | ACT | 0.844 / 0.829; 12/18; 1.28; 2.89 | 0.856 / 0.843; 36/60; 1.18; 2.93 | Flag persists |
| Production | APT | 0.859 / 0.835; 12/18; 1.33; 2.67 | 0.849 / 0.823; 36/60; 1.20; 2.73 | Flag persists; mean agreement declines |
| Production | AWT | 0.837 / 0.810; 9/18; 0.83; 2.78 | 0.853 / 0.832; 29/60; 0.78; 2.80 | Flag persists despite modest mean improvement |

K5 reduces the median empirical standard error of the configuration-level mean KPI for every validation KPI (K5/K3 ratios 0.733–0.805), but mean standard error increases in seven of nine rows. Thus extra replications improve typical response precision; they do not uniformly stabilize group ordering. For the K3/K5 allocation-aware rankings, POA/rho and full rankings remain as shown in Section 9.9.

#### Morris trajectory stability and precision

Development has two Morris designs and nested T20/T40/T80 prefixes; validation has one T20 Morris design, so validation design-seed and trajectory-count convergence are **not evaluated**. In the development T20-to-T80 comparisons, the two within-design comparisons per dataset/KPI have:

| Dataset | KPI | Mean POA / rho | Same leader | Mean top-two overlap | Mean top-three overlap |
|---|---|---:|---:|---:|---:|
| ACR | ACT | 0.967 / 0.971 | 2/2 | 2.00/2 | 2.50/3 |
| ACR | APT | 0.933 / 0.914 | 2/2 | 2.00/2 | 3.00/3 |
| ACR | AWT | 1.000 / 1.000 | 2/2 | 2.00/2 | 3.00/3 |
| BPIC 2017 | ACT | 1.000 / 1.000 | 2/2 | 2.00/2 | 3.00/3 |
| BPIC 2017 | APT | 0.867 / 0.857 | 0/2 | 2.00/2 | 2.50/3 |
| BPIC 2017 | AWT | 0.967 / 0.971 | 2/2 | 2.00/2 | 3.00/3 |

The existing K5 trajectory screen is unchanged: flag if any positive top-three group's 95% Morris half-width exceeds 25% of `mu*`, or if the top-two gap is no larger than the sum of those two half-widths. The per-row observations are:

| Dataset | KPI | Profiles with top-three half-width >25% | Profiles with top-two gap <= summed half-widths | Result |
|---|---|---:|---:|---|
| BPIC 2012 | ACT | 6/6 | 6/6 | Flag |
| BPIC 2012 | APT | 6/6 | 6/6 | Flag |
| BPIC 2012 | AWT | 6/6 | 6/6 | Flag |
| BPIC 2013 | ACT | 3/6 | 6/6 | Flag |
| BPIC 2013 | APT | 3/6 | 2/6 | Flag |
| BPIC 2013 | AWT | 6/6 | 6/6 | Flag |
| Production | ACT | 6/6 | 6/6 | Flag |
| Production | APT | 6/6 | 6/6 | Flag |
| Production | AWT | 6/6 | 6/6 | Flag |

All nine rows remain flagged. This is evidence of Morris-index precision limits under the approved T20 design, not proof that the top groups are equal or that Configuration G is invalid. The K3/K5 interval-width ratio is 0.881–1.026 across rows, so K5 did not monotonically shrink the Morris-index intervals. A T40 extension is a targeted option only when narrower Morris uncertainty is needed for a claimed strict ranking; it cannot remove allocation dependence or structural zeros.

The development Morris-seed comparisons at T20 and T80 retain the same top-two set in all six dataset/KPI rows at each trajectory count. This is a set-overlap result; BPIC 2017 APT and AWT still have leader changes between designs, so top-two membership should not be read as full-order convergence.

#### Consolidated classification and dataset-specific recommendations

| Dataset | KPI | Perturbation validity / realized comparability | Allocation assessment | Replication assessment | Morris assessment | Evidence and recommendation |
|---|---|---|---|---|---|---|
| ACR | ACT | Valid; partially comparable (medium RC 4 frozen / 7 coarse of 561) | Partial; POA 0.822, leader 15/15 | Partial; K3/K5 leader retained, top-three overlap 2/3 | Partial; T20/T80 POA 0.967, but only 2/2 leader matches | RC is a clear leader; lower ordering and its RC interval remain uncertain. No more replications indicated for the broad conclusion; T40 only if exact lower ranks matter. |
| ACR | APT | Valid; partial calendar resolution | Pass on retrospective allocation screen (POA 0.902; leader 15/15) | Broad TRD/GW top two persist at K3/K5/K8; lower ranks change | Partial; T20/T80 POA 0.933 and top-three 3/3, but TRD/GW intervals overlap | TRD/GW are the influential set; avoid overstating strict separation. No extra replications needed for the broad result; T40 only for sharper TRD-versus-GW ordering. |
| ACR | AWT | Valid; partial calendar resolution | Pass on retrospective screen (POA 0.916; leader 15/15) | RC leader and top three persist | Strongest development result (T20/T80 POA 1.000; leader 2/2) | RC's leading influence is convincing for this model and range. Additional simulations are not scientifically necessary for the broad conclusion. |
| BPIC 2017 | ACT | Valid; medium RC 0/0 frozen/coarse of 105 | Pass diagnostic (POA 0.920; leader 15/15) | RC/AC leaders persist through K3/K5/K8 | Stable T20/T80 (POA 1.000; leader 2/2) | Evidence is sufficient for the leading groups, not every lower rank. No additional replications or trajectories needed for the broad conclusion. |
| BPIC 2017 | APT | Valid; partial comparability due integer RN and factor-specific scales | Partial; POA 0.822 despite leader 15/15 | TRD leader persists through K3/K5/K8; lower positions vary | Problematic for a strict rank: T20 design-seed POA 0.800, rho 0.771, leader differs | TRD is robustly influential; strict lower ordering is not. More trajectories, rather than replications, are the relevant optional follow-up. |
| BPIC 2017 | AWT | Valid; calendar discretization absent at medium | Pass diagnostic (POA 0.902; leader 15/15) | RC/AC leading set persists; small lower-order changes | Partial: high T20/T80 agreement, but the Morris-seed leader differs | Broad top-three evidence is strong; keep RC/AC as leading set and avoid a universal strict order. Additional runs are optional only for lower ranks. |
| BPIC 2012 | ACT | Valid; AC/RC/RN actual reductions are 20.00%, 19.22%, and 19.15%; one coarse RC entry | Partial; POA 0.840, leader 15/15 | No replication flag at K3 or K5 | Not evaluated across T; K5 precision flag 6/6 and top-two CI proximity 6/6 | AC is a robust leader; RN allocation spread is wide. More replications are not indicated for AC; consider T40 only for strict lower ordering. |
| BPIC 2012 | APT | Valid; partial calendar and integer-capacity effects | Partial; POA 0.858, leader 15/15 | Replication screen flags at K3 and K5 | Not evaluated across T; K5 precision flag 6/6 | TRD/GW are the leading set, but their conditional intervals overlap and lower ranks are unstable. Do not claim a precise full order; T40 is more directly relevant than automatically adding replications. |
| BPIC 2012 | AWT | Valid; partial calendar and integer-capacity effects | Partial; POA 0.831, leader 15/15 | No replication flag at K3 or K5 | Not evaluated across T; K5 precision flag 6/6 | AC is a stable broad leader; exact lower ordering remains uncertain. No automatic replication extension; T40 only if strict ranking is required. |
| BPIC 2013 | ACT | Valid; RC fully resolves; 573 fixed-zero duration entries remain unchanged | Pass K3 screen (POA 0.942; leader 15/15) | Replication flag persists; 16/18 K3 and 48/60 K5 leader matches | Not evaluated across T; K5 precision flag 6/6 for top-two interval proximity | AC leads K3/K5, but broad intervals and seed-level changes limit strict lower ranks. Additional replication is not a guaranteed remedy; T40 is optional for Morris precision. |
| BPIC 2013 | APT | Valid; 573 fixed-zero duration entries remain unchanged | Flag; leader 10/15 and POA 0.827 | Flag at K3/K5; mean POA improves 0.770 to 0.811, but 48/60 K5 leaders agree | Not evaluated across T; K5 precision flag (3/6 wide top-three; 2/6 top-two CI proximity) | TRD leads the allocation mean, but RN leads in one of six allocations. Interpret the leading set conditionally; neither more replications nor T40 removes allocation dependence. |
| BPIC 2013 | AWT | Valid transform; outcome is structurally degenerate for three groups | Strict six-group ranking not evaluable; AC > AD > RC, with TRD = GW = RN = 0 | Three zero groups remain tied; no strict ranking | Not evaluated across T; K5 precision screen flags the positive top-three estimates 6/6 | Positive top-three order is clear; the three zero effects are a model/design limitation, not a transformation failure. Do not force a ranking or run more replications to order exact zeros. |
| Production | ACT | Valid; RC has 4 frozen / 1 coarse of 48; RN added hours vary 13.55%–22.14% at maximum count | Partial; POA 0.844, leader 15/15 | Flag at K3/K5 despite stable K3/K5 allocation-aware leader | Not evaluated across T; K5 precision screen flags 6/6 | GW leads the allocation mean, but TRD/RC are close relative to broad CIs and allocation variability. Do not add replications automatically; T40 targets Morris uncertainty only. |
| Production | APT | Valid; RC 4/1 frozen/coarse and substantial allocation variation | Flag; leader 10/15 at K3 (15/15 at K5) | Flag persists; one matched allocation changes leader K3 to K5 | Not evaluated across T; K5 precision screen flags 6/6 | TRD/GW form a close leading set (7.3% `C_g` gap). Keep allocation-specific results; more trajectories may refine conditional effects but will not resolve allocation differences. |
| Production | AWT | Valid; RC 4/1 frozen/coarse; added scheduled-hour allocation spread is large | Flag; leader 7/15 at K3 and K5 | Flag persists; K5 leader agreement 29/60 | Not evaluated across T; K5 precision screen flags 6/6 | RC/GW are a close leading set (3.5% gap) with genuine allocation dependence. Report the set, not a strict winner; a T40 may refine Morris uncertainty but cannot remove allocation sensitivity. |

Across the earlier five-model comparison, the transformations pass their mathematical and feasibility checks, but realized comparability remains partial because calendar rounding, integer resource quantities, heterogeneous task coverage and gateway geometry are not a common physical scale. The development range/trajectory campaigns exist only for ACR and BPIC 2017; the independent models have not been used to recalibrate ranges. The legacy validation allocation screen passes only BPIC 2013 ACT among the untied K3 rows; this limits strict ranking claims, not the validity of the transformations. For the legacy validation KPIs, K5 did not clear the replication screen in several rows and all nine Morris precision screens remain flagged. These are estimator-uncertainty and process/allocation-conditional limitations, not evidence that the stochastic parameter transformations malfunction.

**Final assessment:** Configuration G is methodologically sound for the stated perturbations and the original fixed-value criticism does not describe G's supported nonfixed duration/inter-arrival transformations. The reviewer concern is addressed as to preservation of stochastic distributions, but not as a guarantee of comparable operational effects or invariant rankings. The strongest supported conclusions are influential groups or close leading sets conditional on the specified model, range, allocation and design. No additional replication or trajectory campaign is necessary to defend the methodological contribution; T40 is a separate, optional experiment if the paper requires more decisive strict ranks, and it must not be launched without approval.

## 10. Scientific Findings, Methodological Implications, and Reviewer Concern Resolution

This section interprets the earlier corrected comparison as research findings: two development models (ACR and BPIC 2017) and three validation models (BPIC 2012, BPIC 2013 and Production). BPIC 2013 and Production are supplementary to the current selected five; Section 17 gives the current main-set comparison. Unless stated otherwise, the rankings below are allocation-aware means of conditional Morris `mu*` values across the six prespecified resource allocations, calculated from the mean KPI response within each allocation. They are model- and design-conditional summaries, not universal parameter rankings. The validation interpretation incorporates the completed K3-to-K5 comparison in Section 9.9; no additional replications or trajectories have been run.

### Findings that recur and findings that depend on the process

Across the earlier five-model comparison, TRD is the allocation-aware leading group for APT. In the current selected five, this holds for four models; Sepsis is led by GW. This is a repeated but not universal signal, and it is not an invariant leader in every allocation: RN leads BPIC 2013 APT at allocation seed 97. ACT and AWT do not share one universal leader; their leading group varies with the process model.

| Dataset and evidence role | ACT leading group | APT leading group | AWT leading group | Process-specific qualification |
|---|---|---|---|---|
| ACR — development | RC | TRD | RC | RC leads ACT/AWT allocation-aware means by large margins; APT's TRD/GW ordering is closer. |
| BPIC 2012 — independent validation | AC | TRD | AC | The mean leaders are stable across allocations, but lower-order ranking and some individual-replication comparisons vary. |
| BPIC 2013 — independent validation | AC | TRD | AC | AWT has exact K3 zeros and only floating-point residuals for TRD, GW and RN at K5; those groups remain tied for interpretation. RN leads APT in one of six allocation-specific analyses. |
| BPIC 2017 — development | RC | TRD | RC | The allocation-aware leading groups recur across its three KPIs, but this does not establish that the same pattern holds in other processes. |
| Production — independent validation | GW | TRD | RC | ACT's leading GW/TRD/RC effects are substantial, while APT's TRD/GW and AWT's RC/GW leading pairs are close and allocation-sensitive. |

These are not interchangeable process effects. For example, the allocation-aware top-two gap is 72.3% for ACR ACT, 51.1% for BPIC 2012 ACT, 14.7% for BPIC 2013 APT, 7.3% for Production APT and 3.5% for Production AWT. The contrast between large and small gaps is one reason to avoid treating every numeric rank difference as equally meaningful. The exact K3 allocation-aware values are in Section 9.8; the direct K3/K5 scores and rankings are in Section 9.9.

### What the observed ranking instability represents

The evidence supports distinguishing four phenomena rather than treating every rank change as one generic failure:

1. **Limits of perturbation comparability.** G defines transparent, normalized transformations, but a common Morris coordinate does not imply a common physical or economic change. Distribution scaling, calendar availability, gateway probabilities and integer resource counts have different geometries. Calendar discretization can collapse levels; RN is one-sided and integer-valued. Range experiments on the development models show that rankings can depend on the selected range: across 108 corrected low/medium/high pair comparisons, mean POA/rho/top-one agreement were 0.937/0.933/88.9% for ACT, 0.841/0.817/77.8% for APT, and 0.941/0.938/88.9% for AWT. This is a limitation on interpreting a ranking as range-independent, not evidence that the specified transformations were applied incorrectly.

2. **Finite simulation randomness.** The K3-to-K5 comparison does not show uniform ranking improvement: across the eight untied dataset/KPI rows, within-allocation seed-pair POA and Spearman improve in four rows and decline in four. For Production AWT, same-leader comparisons rise from 9/18 at K3 to 29/60 at K5, while its allocation-pair leader agreement remains 7/15 at both replication levels. The median empirical response standard error falls for all nine dataset/KPI combinations, but mean standard error rises in seven because some configurations remain highly variable. Thus K5 improves typical response precision without making strict rankings uniformly more stable.

3. **Morris sampling uncertainty.** In the two development designs, T20 and T80 rankings have mean POA/rho 0.956/0.952, but only 10 of 12 comparisons retain the leader. The mean directional relative `mu*` error is 8.1% at T20 and 6.1% at T40. The corresponding 26.3% and 24.8% values are averages of per-design maxima for the worst dataset/KPI row, not maximum individual group differences; the largest individual differences are 31.0% at T20 and 28.1% at T40. T40 versus T80 retains 11 of 12 leaders, while the two T80 Morris seeds still agree on the leader in only 4 of 6 dataset/KPI rows. The validation K5 analysis still flags all nine dataset/KPI trajectory-precision screens: 48/54 allocation profiles have at least one wide positive top-three interval, and 50/54 have leader gaps no larger than the sum of their bootstrap half-widths. Validation still has only one Morris design, so it cannot independently measure design-seed variability; a nested T40 would target this residual uncertainty if strict ranks are required.

4. **Resource allocation dependence.** For a fixed Morris sample, all six allocation seeds yield the same total added resource count, but may place additions in different resource entries. Those entries have different task assignments and, in BPIC 2012 and Production, different schedules. Thus the resulting conditional sensitivity differences are not merely simulation noise: they reflect different specified resource allocations. They are not, however, evidence that one allocation is universally preferable or that a particular operational bottleneck has been causally identified.

The allocation comparison quantifies the role of RN without changing the original six-group analysis. Across development allocation pairs, mean POA/Spearman are 0.881/0.848 with all six groups and 0.923/0.904 when RN is excluded diagnostically. Across validation pairs, the corresponding values are 0.862/0.820 and 0.913/0.893; 15 BPIC 2013 AWT pairs are unresolved exact ties and excluded from these means. Excluding RN changes the ranking universe, so the improvement does not prove RN is the only cause. BPIC 2013 APT's POA/rho actually decline from 0.827/0.764 to 0.773/0.620 after exclusion; Production AWT's leader agreement remains 7/15 with or without RN.

### Scientific implications of resource allocation

The allocation-aware results show why a total resource count alone is not always an adequate description of effective capacity. At a given Morris sample, the number of additions is fixed across allocation seeds, but added capacity differs across sample/task cells in 55.0% of BPIC 2012, 77.1% of BPIC 2013 and 57.3% of Production cells. The mean-to-maximum range of added scheduled hours across allocations is 9.3%/16.3% in BPIC 2012, 0.0%/0.0% in BPIC 2013 and 95.6%/162.5% in Production. The zero BPIC 2013 hours range reflects a shared generic schedule: assignments still move among task resource pools, but scheduled hours do not change. Production's heterogeneous calendars make the same number of extra instances correspond to markedly different scheduled hours.

Scientifically, an increase of a fixed total number of resources can therefore have different consequences depending on which tasks those resources serve and when they are available. This supports reporting the mean conditional sensitivity across the six allocations **alongside** allocation-specific indices, ranks and variability. The six seeds are a prespecified finite set, not a random sample from a population of staffing strategies. The observed task-capacity and scheduled-hours differences establish plausible mechanisms for allocation dependence; they do not prove which task becomes the simulation bottleneck or establish a causal operational effect.

### What Configuration G resolves—and what remains

The original parameter transformation method selected a percentile, applied an inverse CDF to a duration or inter-arrival distribution, and wrote the result as a fixed value. The reviewer concern is technically correct for that method: for those transformed entries, within-distribution event-level variation is removed, so the sensitivity effect is not the same as perturbing a stochastic distribution while preserving its variability.

Configuration G addresses that specific transformation problem for supported nonfixed duration and inter-arrival distributions by changing distribution parameters while retaining the distribution family and stochastic simulation behavior. It also makes the chosen parameter ranges explicit and uses transformations appropriate to different parameter types, including log-ratio geometry for gateways. This resolves the claim that Configuration G replaces those supported distributions with point values; it does not make the entire simulation deterministic or make heterogeneous factors physically equivalent.

The reviewer’s broader caution about rankings remains relevant. The corrected K3 validation results have mean allocation-pair POA/Spearman of 0.862/0.820 across the six-group rankings; only 102 of 120 comparable pairs retain the leader, and Production AWT retains its leader in 7/15 allocation pairs. At K5, allocation-aware leaders remain unchanged in all nine dataset/KPI combinations, but the full order is unchanged in only two of eight untied cases; allocation-specific leaders agree in 47/48 untied K3/K5 comparisons. Excluding RN improves some aggregate diagnostics but leaves process/KPI-specific changes and unresolved ties. These results do not show that rankings are invalid; they show that rankings must be interpreted as conditional on the specified perturbation range, Morris design, simulation replications and resource allocation.

**Extent of resolution:** the original criticism is addressed at the level of distribution transformation in Configuration G: supported nonfixed stochastic families are preserved rather than replaced by fixed values. It is only partially addressed at the level of ranking interpretation: the sensitivity estimates are based on the stochastic model, but finite replication, Morris sampling, range choices and resource allocation produce observable uncertainty and conditional ranking changes. Therefore, the paper should not claim a universal or allocation-invariant ranking.

### Interpretation strategy for practitioners

Practitioners should present sensitivity as a set of conditional effects and uncertainty, rather than as an unconditional league table:

* **Clearly influential groups:** identify groups whose `mu*` is large relative to alternatives, whose leading position persists across the prespecified allocations and replications, and whose uncertainty does not make the ordering ambiguous. For example, RC leads ACR ACT/AWT and AC leads BPIC 2012 ACT/AWT in the allocation-aware means with substantial gaps. These remain model-specific findings, not universal rules.
* **Closely ranked groups:** show the values and intervals together, and describe them as a close leading set rather than emphasizing an unstable ordinal position. Production APT (TRD versus GW, 7.3% mean gap) and Production AWT (RC versus GW, 3.5% gap) are examples. Overlapping bootstrap intervals are not an equivalence test and should not be used to claim identical effects.
* **Allocation-sensitive groups:** report `C_g`, its finite range across allocations, and all allocation-specific values/ranks. RN is the principal example; collapsing its effects to one arbitrary allocation would conceal observed dependence.
* **Exact ties or unresolved comparisons:** preserve equality and state that a strict order is unidentified. BPIC 2013 AWT's TRD, GW and RN effects are exactly zero at K3 and at most `3.1e-11` at K5, versus a positive leading-group effect of thousands of seconds; treat the K5 residuals as numerical zero, not an artificial ranking.

For each KPI, report the transformation/range definition, allocation-aware mean conditional indices, allocation-specific results, Morris confidence intervals, simulation-seed comparison and the tie/uncertainty policy. Keep interval uncertainty, between-allocation spread and between-replication variability distinct; they answer different questions.

### Development evidence versus independent validation

The development datasets support the observed range and trajectory comparisons, the corrected K3/K5/K8 replication comparisons, and the development-specific allocation findings. Across ACR and BPIC 2017, all six allocation-aware leaders and all six seed-13 K3/K5/K8 leaders are retained in their respective comparisons, but lower ranks vary and that result does not establish universal replication sufficiency.

The earlier independent-validation set supports TRD as the allocation-aware APT leader at both K3 and K5 for BPIC 2012, BPIC 2013 and Production; BPIC 2013 and Production remain supplementary, while Sepsis adds a GW-led APT result. ACT/AWT leaders remain process-specific. The earlier validation models also show that allocation-specific and seed-level ranking stability varies by KPI, especially in Production, and preserve the BPIC 2013 AWT tie. They do **not** independently validate low/high range robustness or trajectory-count convergence: validation used one T20 Morris design, and all nine K5 trajectory screens remain flagged. K5 is complete and its direct comparison is in Section 9.9. The evidence supports concluding the approved methodological evaluation with Configuration G unchanged, but not claiming precise strict ranks for all groups. Any T40, K8, new Morris seed or allocation expansion requires separate approval; none has been launched.

## 11. Reproducibility and supported claims

1. Preserve and hash the discovered model JSON, BPMN, persisted Morris problem/matrix, settings, dependency versions and source code; verify the exact matrix rather than regenerating from a seed alone.
2. Check saved G diagnostics for supported distributions, structural zeros, calendar levels and RN allocations; retain the sampling seed, allocation seed, simulation seed, start time and case count.
3. Run only a separately approved experiment or recovery into a new local unsynchronized output. Never overwrite original outputs. Reuse an existing pair only after exact configuration *including ordering*, simulation controls and artifact hashes/contents are validated.
4. Persist per-event and per-case sidecars, process metrics, pair manifests, failed attempts, runtime, provenance and source-to-destination mappings. Require 3,000 unique cases and six valid corrected observations per pair.
5. Average KPI responses over the specified simulation seeds **before** the primary Morris analysis within each allocation; independently compute per-replication analyses and compare ranks and intervals. For allocation-aware reporting, separately average the conditional `mu*` values across the prespecified allocations and report their spread; do not substitute the Morris index of the allocation-averaged response. Keep all estimands separate and report all groups and unfavorable results.
6. For final-calendar scores, use the completed offline audit and corrected robustness analyzer (historical source script not bundled), and the T80 comparison (historical source script not bundled). Existing outputs are intentionally protected against overwrite; preserve their hashes and direct any authorized repeat to a new versioned location.
7. Original range and allocation/replication inputs and historical analyses remain in their local recovery directories for provenance. Verify hashes and controls; never overwrite existing evidence or inadvertently start simulations.

**Supported with the Sections 9.3–10 qualifications:** G preserves supported nonfixed duration families and its stated per-group transformations and finite constraints are explicit. The final-calendar reassessment and independent K3/K5 validation show substantial allocation-dependent RN effects and ranking changes across some ranges, Morris designs or simulation seeds. The interval-union audit alone was conditional on the historical calendar implementation; Section 9.5 supplies the separate final-calendar correction. The workflow retains original case-level and event-level traceability.

**Not established:** universal equal operational perturbation, independence of the six physical effects, stable rankings for every KPI or range, allocation-seed invariance (the observed RN effects contradict it), optimal T or replication count, robust Sobol estimates, or generalization beyond the tested models, designs and finite allocation set. The BPIC 2012, BPIC 2013 and Production results provide independent model-specific evidence with the limitations in Sections 9.7 and 9.9, not universal confirmation. Medium settings are a transparent central default, not a universally optimal calibration.

### Evidence map

| Evidence | Primary location |
|---|---|
| Six transformation equations and validation | [configuration_g.py](../backend/src/simulation_pipeline/configuration_g.py), [conversion dispatcher](../backend/src/simulation_pipeline/convert_samples/convert_samples.py), [restriction helpers](../backend/src/simulation_pipeline/convert_samples/restriction_utils.py), [RN converter](../backend/src/simulation_pipeline/convert_samples/convert_resource_numbers_g.py) |
| Grouped design, writer, and mean-KPI statistics | [Morris sampler](../backend/src/simulation_pipeline/sampling/morris_sampling.py), [writer](../backend/src/simulation_pipeline/convert_samples/write_converted_samples.py), [Morris analysis](../backend/src/sensitivity_analysis/morris_analysis.py) |
| KPI correction and diagnostics | [compatibility wrapper](../backend/src/simulation_pipeline/simulation/prosimos_calendar_compat.py), [Prosimos adapter](../backend/src/simulation_pipeline/simulation/prosimos_simulator.py), T80 recovery runner (historical source script not bundled) |
| Original and corrected range inventory | Historical range README not bundled; external analysis identifiers and correction status are in [`archive_manifest.json`](archive_manifest.json). |
| Final-calendar T80, seeds and convergence | `REC/working_time_offline_audit/t80_analysis`; T80 comparison (historical source script not bundled) |
| Follow-up original controls | follow-up runner (historical source script not bundled), follow-up analyzer (historical source script not bundled), `G/alloc`, `G/reps` |
| Final-calendar range and allocation/replication results | offline robustness analyzer (historical source script not bundled), local `REC/working_time_offline_audit/corrected_robustness_analysis` |
| Independent validation and K3/K5 replication comparison | Historical v3 runner and analysis scripts are not bundled; archived pair-analysis identifiers and checksums are catalogued in [`archive_manifest.json`](archive_manifest.json). |
| Historical pilot | Original six-group pilot report not bundled; it is pre-correction and is not evidence for final KPI conclusions. |

## 12. Approved model-specific calendar resolution and Sepsis Stage 0

This section documents the approved calendar extraction correction, generation-only feasibility assessment for the DAS-RP models, and the subsequently approved Sepsis Stage 0 simulation smoke test. It does not revise Configuration G's perturbation method, ranges, rounding, evaluation thresholds, or prior five-dataset sensitivity results.

The model inventory, source-model compatibility, and remaining DAS-RP suitability limitations are detailed in the separate [DAS-RP model assessment](DAS_RP_BPS_models_assessment.md).

### 12.1 Implementation correction

Calendar resolution is inferred from source calendar boundaries as their greatest common divisor in minutes, bounded above by the historical 60-minute interval. The `23:59:59.999000` end-of-day sentinel is treated as 24:00. This yields 60-minute slots for ACR, BPIC 2012, BPIC 2013, BPIC 2017, and Production; 12-minute slots for BPIC 2019; 20-minute slots for Sepsis; and 30-minute slots for Road Traffic Fines. Sepsis's metadata declares `granule_size=40`, but the original calendar boundaries have a 20-minute common quantum; the source boundaries determine the calendar grid.

The calendar-peeling routine now removes degree-zero and degree-one nodes until every input slot has an order. It raises an explicit error if a residual unpeelable 2-core remains. For hourly calendars whose peeling completed within the historical 12 rounds, the seeded order remains unchanged. The retained-fraction equation, perturbation ranges, ceiling rounding, minimum-one-slot rule, ordered slot selection, RN conversion, and original model files are unchanged. Implementation details are in [calendar construction](../backend/src/simulation_pipeline/extract_parameters/build_base_calendar.py), [complete arrival peeling](../backend/src/simulation_pipeline/extract_parameters/extract_arrival_calendar.py), and [resource-calendar extraction](../backend/src/simulation_pipeline/extract_parameters/extract_resource_calendars.py).

### 12.2 Backward compatibility with the five evaluated datasets

The five prior models all infer 60-minute resolution and retain 168 weekly slots. Their before/after base calendars, arrival/resource slot sets, and seeded peel orders are identical. A representative generation-only comparison at Morris seed 100, one trajectory, medium G, and allocation seeds `1, 7, 13, 29, 53, 97` compared 210 generated sample JSONs (five datasets × six allocations × seven configurations); **all 210 were byte-identical**. The pre/post check covers generated JSONs directly, not every saved historical T20 file. The exact extraction/peel payloads and unchanged converters establish that the previously generated configurations have identical calendar intervals, realized calendar perturbations, and resource allocations; existing results remain reusable.

This change consequently does not introduce a new calendar-resolution comparison into the five-dataset evidence. It corrects the implementation for models whose original boundaries require finer resolution while retaining the historical representation for the evaluated datasets. Focused regression tests are in [test_configuration_g.py](../backend/tests/test_configuration_g.py); the focused test command is `backend/.venv/Scripts/python.exe -m unittest discover -s backend/tests -p test_configuration_g.py` (15 tests passed).

### 12.3 DAS-RP generation-only results

All source calendars were compared as weekly interval sets. At 100% retention, each generated arrival calendar and every assigned resource calendar exactly reconstructs its supplied interval set. Every baseline and generated resource calendar is nonempty, and each arrival/resource peel order contains every baseline slot. The installed Prosimos 2.0.6 JSON parser accepted all generated configurations. Sepsis subsequently passed simulation and KPI-extraction checks in Section 12.4; BPIC 2019 and Road Traffic Fines remain parser-only and have not been simulated.

| Model | Grid / weekly slots | Baseline arrival slots | Resource entries | Generated configurations | Prosimos 2.0.6 JSON parser |
|---|---:|---:|---:|---:|---:|
| Sepsis | 20 min / 504 | 228 | 25 | 840 (T20 × six allocation seeds) | 840/840 accepted |
| BPIC 2019 | 12 min / 840 | 720 | 311 | 140 (T20, allocation seed 13) | 140/140 accepted |
| Road Traffic Fines | 30 min / 336 | 14 | 29 | 140 (T20, allocation seed 13) | 140/140 accepted |

Sepsis used Morris seed 100, T20, the unchanged medium G, and allocation seeds `1, 7, 13, 29, 53, 97`. All six groups produced changing configurations. For AC, the baseline has 228 slots and the realized counts were 183, 198, 213, and 228 at intended retained fractions 0.8000, 0.8667, 0.9333, and 1.0000. Actual retention was 0.8026, 0.8684, 0.9342, and 1.0000; the maximum deviation from intent was 0.0027.

For RC, the 25 resource calendars contain 13–159 baseline slots. Across 21,000 comparisons (25 calendars × 140 design configurations × six allocations), actual retention never fell below its intended value. The mean absolute deviation from intent was 0.0060, and the maximum was 0.0667, arising from ceiling quantization on a small calendar. All 25 calendars were classified as adequate (at least two distinct reduced levels); none was frozen or coarse. RN started at 25 resource instances; its bounded increase is at most five, and four realized totals were 25, 27, 28, and 30. All six allocation diagnostics passed the existing integer-level screen. TRD and AD retained their source distribution families while changing parameters; GW probabilities changed under the existing ILR transformation. These are configuration-level feasibility findings, not KPI sensitivity findings.

BPIC 2019 and Road Traffic Fines passed static generation and parser checks without altering their supplied `fix [0]` arrival distributions. AD is therefore structurally frozen in all 140 generated configurations per model. The BPIC 2019 design has four coarse resource calendars; Road Traffic Fines has 29/29 coarse resource calendars. Neither has empty calendars, but their frozen AD and coarse RC dimensions constrain interpretation. They are not recommended as full six-group evaluation models without an explicit decision to retain those limitations.

### 12.4 Approved Sepsis Stage 0: simulation execution and KPI extraction

Stage 0 was run after approval using the original Sepsis BPMN and JSON without modification (SHA-256 values are recorded in the generation and execution manifests). The seven generated T1 configurations used Morris seed 100, one trajectory, four levels, the existing medium G settings, and allocation seed 13. The original model and each T1 configuration were each simulated for 50 cases with simulation seeds 100, 101, and 102. This produced 24 unique configuration–seed pairs: three baseline pairs and 21 T1 pairs. An already-run baseline seed-100 pair was repeated once as a QA replay after an offline timestamp-check script had misparsed mixed-precision ISO strings; the replay's case and event tables matched the original run exactly. The replay is not an additional unique pair.

Simulation execution used the existing [`simulate_sample`](../backend/src/simulation_pipeline/simulation/simulate_samples.py#L575) helper and [`ProsimosSimulator.simulate`](../backend/src/simulation_pipeline/simulation/prosimos_simulator.py#L252), with per-pair diagnostic output. Results:

| Validation | Stage 0 result |
|---|---|
| Simulation completion | 24/24 unique pairs completed; 1,200/1,200 unique run-case records and 50/50 unique case rows per pair; no simulation errors or diagnostic validation errors. |
| Event output | 15,304 event rows across the 24 pairs; 597–675 events per pair. |
| Timestamps and event order | Every case and event timestamp parsed using per-value ISO parsing; no invalid case intervals or event order violations (`enabled_at <= started_at <= completed_at`). |
| KPI extraction | ACT, APT, and AWT each had 50 per-case values per pair; all were finite and nonnegative. Process-level KPI means agreed with the means of the corresponding per-case values. |
| Effective execution | Every pair had 50 distinct case-start timestamps; 13 distinct tasks were executed and 23–27 resource IDs were used across the T1 and baseline runs. |
| Timed batch | 11.05 seconds across the 24 recorded pairs (mean 0.461 seconds per 50-case pair; median 0.461 seconds; range 0.142–1.106 seconds). The earlier baseline run and setup/generation time are not included in this timed total. |

Baseline process-mean KPIs (seconds) show why these short runs must not be used to claim ranking stability:

| Simulation seed | Events | ACT mean | APT mean | AWT mean |
|---:|---:|---:|---:|---:|
| 100 | 630 | 2,789,405 | 878,896 | 2,266,412 |
| 101 | 600 | 2,257,626 | 720,333 | 1,906,641 |
| 102 | 645 | 2,292,974 | 874,359 | 1,761,767 |

Across these three baseline seeds, the 50-case means ranged from 2,257,626–2,789,405 seconds for ACT, 720,333–878,896 seconds for APT, and 1,761,767–2,266,412 seconds for AWT. These are descriptive replicate ranges, not confidence intervals or a ranking-stability assessment. The initial false timestamp warning came from pandas vectorized parsing of mixed-precision ISO timestamps; per-value parsing and the exact seed-100 replay confirmed that it was a check-script issue, not a simulator timestamp defect.

The T1 trajectory also verified that each of the six parameter groups made an actual configuration change. The magnitudes below compare the adjacent samples on the T1 path; they are not sensitivity scores.

| Group | T1 edge and realized change |
|---|---|
| RN | Sample 0→1, coordinate 0.05→0.65: total resource instances 25→28, adding one each to M, F, and K. The seven-point T1 design realized only two total-resource levels (25 and 28). |
| GW | Sample 1→2, coordinate 0.95→0.35: all 36 branch probabilities changed; mean absolute branch change 0.0296, maximum 0.0807; mean gateway L1 change 0.0887, maximum 0.1615. |
| TRD | Sample 2→3, coordinate 0.95→0.35: 55/56 task-resource entries changed. For the changed entries, the first serialized distribution parameter ratio was 0.8788 (−12.12%); the unchanged `node3`/`B` entry is the original fixed-zero `fix [0]` duration. Changed families were gamma (26), exponential (5), lognormal (21), and uniform (3). |
| RC | Sample 3→4, coordinate 0.05→0.65: all 25 resource calendars changed; total retained slots 2,849→3,325, with per-calendar slot-count ratios of 1.1641–1.1818 (mean 1.1677). |
| AC | Sample 4→5, coordinate 0.05→0.65: retained arrival slots 183→213 of 228 baseline slots; realized retention was 0.8026→0.9342. |
| AD | Sample 5→6, coordinate 0.35→0.95: the gamma parameter vector changed from `[37537.2064, 1990368366.6727, 0, 318584.3333]` to `[42714.7522, 2577302201.3158, 0, 362527.0000]`; the first serialized parameter increased by 13.79%. |

The arrival and calendar groups therefore provide effective variation in the generated and simulated T1 configurations: the original inter-arrival family is gamma, all 50 case starts were distinct in every run, and the baseline seed-100 inter-arrival gaps ranged from 36.98 seconds to 241,778.06 seconds (median 21,774.04 seconds). The Sepsis model has 25 resource calendars with 13–159 source slots at the 20-minute resolution. All 25 changed on the T1 RC edge, and the separate full T20 generation-only preflight found all 25 calendars adequate, with at least two distinct reduced levels and no empty calendars.

The one-trajectory smoke design itself is intentionally too small to test full-design feasibility: its diagnostics flagged Resource Calendar 23 as coarse and found only two distinct RN totals. Those T1 warnings do not override the T20 generation-only results, where all six parameter groups varied and all calendars passed the existing adequacy screen. No sensitivity indices, rankings, confidence intervals, or ranking-precision thresholds were evaluated at Stage 0. Configuration generation and simulation execution have passed; sensitivity-ranking validation remains outstanding.

### 12.5 Proposed staged Sepsis campaign (later stages not authorized)

The proposal retains medium G (`trd_f=ad_f=rc_f=ac_f=resource_quantity_f=0.20`, gateway Aitchison step `0.23`), four levels `[0.05, 0.35, 0.65, 0.95]`, and the six allocation seeds above. A T20 trajectory has seven configurations; T40 is a nested extension adding 20 trajectories. One raw slot is a configuration–simulation-seed pair before exact deduplication.

| Stage | Design | Simulation seeds / replications | Allocation seeds | Raw slots | Expected unique pairs and serial runtime estimate |
|---|---|---|---|---:|---|
| 0 — smoke gate, completed | Morris seed 100, baseline plus one T1 G trajectory; 50 cases/configuration; pipeline check for ACT, APT, AWT and runtime | `100–102` / K3 | Baseline plus G allocation seed `13` | 24 | 24 unique pairs; 11.05 seconds measured for the 24 recorded pairs, excluding setup/generation and one earlier baseline run. One same-pair baseline replay was exact. |
| 1 — primary | Morris seed 100, T20, 3,000 cases; all three KPIs, allocation-conditional and allocation-aware indices, intervals, and perturbation audit | `100–102` / K3 | `1, 7, 13, 29, 53, 97` | 2,520 | Planning proxy 1,710–2,115 unique pairs: 13.1–16.2 serial hours; raw 2,520-pair estimate: 19.3 hours. |
| 2 — replication comparison, conditional on Stage 1 | Reuse exact configurations and extend K3 to K5 | Add `103–104` / K5 total | Same six | 1,680 additional | Proxy 1,140–1,410 unique pairs: 8.8–10.8 serial hours; raw estimate: 12.9 hours. |
| 3 — Morris-seed check, only if still needed | Independent Morris seed 200 at T20 and K5 | `100–104` / K5 | Same six | Up to 4,200 | Up to 4,200 unique pairs: 32.2 serial hours; if prior deduplication recurs, 2,850–3,525 pairs: 21.9–27.1 hours. |
| 4 — trajectory extension, only if precision screens block a needed strict ranking | Nested T20-to-T40 extension of Morris seed 100 at K5; verify T20-prefix identity | `100–104` / K5 | Same six | 4,200 additional | Up to 4,200 unique pairs: 32.2 serial hours; proxy 2,850–3,525 after deduplication: 21.9–27.1 hours. |
| Optional — replication extension | Add K5-to-K8 at T20 only if K3/K5 instability is decision-relevant | Add `105–107` / K8 total | Same six | 2,520 additional | Proxy 1,710–2,115 unique pairs: 13.1–16.2 serial hours; raw estimate: 19.3 hours. Separate approval required. |

The unique-pair ranges extrapolate the observed prior six-allocation T20/K3 range of 1,710–2,115 unique pairs from 2,520 raw slots. Runtime now uses the Sepsis Stage 0 timed mean of 0.4605 seconds per 50-case pair, scaled linearly to 3,000 cases (27.63 seconds per pair) and multiplied by those unique-pair proxies. These are serial estimates, not guarantees: model event volume, fixed setup costs, output handling, parallel execution, and actual deduplication can change runtime. Stage 0 measured a small sample and did not time the initial baseline run or generation/setup; the estimates exclude full-campaign generation and analysis.

Prior experience argues against treating either K5 or a larger T as an automatic cure: the completed K3-to-K5 work lowered median empirical response standard error for all nine validation dataset/KPI rows but did not uniformly improve ranking agreement; development T20/T40/T80 comparisons showed narrower index uncertainty at larger T but did not eliminate Morris-seed leader differences. For Sepsis, compare K3 and K5 directly before considering a larger design. Keep all existing screens unchanged: flag changed leaders, top-three overlap below 3/3, POA below 13/15, or a relevant top-three `mu*` change above 20% using the established 10%-of-largest floor; separately report replication-level leaders and POA below 12/15. For allocation dependence, report all 15 pairs and apply the existing screen (at least 12/15 leader matches, at least 12/15 sharing at least two top-three groups, and mean POA at least 13/15). Consider T40 only if the existing precision rule is flagged and strict ordering is scientifically required: a positive top-three 95% trajectory-bootstrap half-width above 25% of `mu*`, or a top-two gap no larger than the sum of those half-widths. Additional trajectories will not resolve allocation dependence or structural ties.

Stage 0 passed its simulation-execution and KPI-extraction checks. The separately approved Stage 1 (T20/K3) is complete and analyzed in Section 13. Its conclusions are conditional on the specified Morris design, simulation seeds, allocation seeds, and model; it does not establish Morris-seed or trajectory-count stability. K5, T40, another Morris seed, and optional K8 remain unauthorized. No source BPS models were modified, and no Configuration G ranges or evaluation thresholds were changed.

The Stage 1 row above records the pre-execution planning estimate. The completed run's observed unique-pair count and elapsed runtime supersede that estimate; see Section 13.

## 13. Sepsis Stage 1 results: T20/K3

This section reports the approved Sepsis Stage 1 campaign. Configuration G, its medium perturbation magnitudes, the 20-minute calendar grid, the source BPS model, and the existing evaluation thresholds were unchanged. The design used Morris seed 100, 20 trajectories, four levels, and 140 configurations per resource-allocation seed; simulation seeds were 100, 101, and 102, with 3,000 cases per configuration–seed pair. The six allocation seeds were 1, 7, 13, 29, 53, and 97.

### 13.1 Execution and output validation

The generation/preflight checks accepted all 840 allocation-configuration slots with Prosimos 2.0.6, and the mathematical audit passed. Exact configuration deduplication reduced 840 slots to 630 unique configurations and 2,520 raw configuration–seed slots to 1,890 unique simulation pairs. The run therefore simulated 5,670,000 cases in total. The checkpoint records `simulations_complete`, all 1,890 pairs completed, and zero failures. Wall-clock elapsed time was 16,653.844 seconds (4 h 37 min 34 s) using two workers.

The existing pair verifier checked all 1,890 cached pairs, including input and artifact hashes, the 3,000 unique case rows per pair, finite nonnegative process KPI values, and complete process metrics. All three requested outputs (ACT, APT, AWT) were present for every sample and seed; the analyzer verified 2,520 allocation/sample/seed provenance slots and produced 432 Morris-statistic rows. Thus, the campaign and KPI extraction completed without missing cases or KPI rows. The pair validator does not independently re-parse event timestamps, so this result should not be read as a new exhaustive timestamp audit.

### 13.2 Realized perturbations

Stage 1 used the same realized-perturbation evidence established by the full T20 generation-only audit in Section 12.3. All six groups changed across the design. TRD and AD retained their original distribution families; the medium `f=0.20` scaling range is 0.90–1.10, corresponding to a nominal 13.33% baseline-relative change for an elementary Morris step of 0.60 over the 0.90 percentile span. One fixed-zero task-resource duration remained zero. The arrival and resource-calendar findings include the 20-minute model-specific resolution and the existing ceiling and nonempty-calendar rules.

| Group | Intended perturbation | Realized Sepsis evidence |
|---|---|---|
| TRD | Preserve distribution family; scale nonzero parameters over 0.90–1.10 | 55 of 56 task-resource entries change on the reported T1 edge; the one fixed-zero duration is unchanged. Across T20, the generated families remain gamma (26), exponential (5), lognormal (21), uniform (3), and fixed-zero (1). |
| AD | Preserve the gamma inter-arrival family; scale over 0.90–1.10 | Gamma parameters change across the T20 design; the original family is retained. |
| AC | Retain 0.80–1.00 of baseline slots | The 228-slot baseline realizes 183, 198, 213, and 228 slots (retention 0.8026, 0.8684, 0.9342, and 1.0000). |
| RC | Retain 0.80–1.00 of each resource calendar's baseline slots | Across 21,000 calendar comparisons, retention never fell below its target; mean absolute deviation was 0.0060 and maximum deviation 0.0667. All 25 calendars were adequate; none was frozen or coarse. |
| GW | Aitchison step 0.23 | The 1,440 audited gateway steps had maximum step error `9.44e-16`. |
| RN | Increase total quantity by at most 20%, using seeded proportional allocation | From 25 baseline instances, realized totals were 25, 27, 28, and 30 for each allocation seed. At the maximum total, added scheduled hours were 20.88%–21.83% of the hours available at those sampled calendars, reflecting allocation to resources with different schedules. |

These are input-realization checks, not evidence that the six groups have equal physical effects. The calendar and resource-number rounding/assignment limitations remain model-specific.

### 13.3 Sensitivity indices and confidence intervals

`C_g` below is the mean of the K3 mean-KPI Morris `mu*` estimates over the six allocation seeds. The bracketed interval is the **envelope** from the smallest lower to largest upper endpoint among the six allocation-conditional 95% Morris intervals. It is descriptive of the conditional intervals, not a confidence interval for the allocation-averaged `C_g`. Scores are seconds per normalized Morris-coordinate change; scientific notation is used.

| KPI | Group | `C_g` | Envelope of six conditional 95% intervals |
|---|---|---:|---:|
| ACT | RC | 6.615e7 | [6.035e7, 7.126e7] |
| ACT | TRD | 5.989e7 | [5.458e7, 6.528e7] |
| ACT | RN | 5.648e7 | [3.505e7, 6.677e7] |
| ACT | GW | 5.605e7 | [5.095e7, 6.188e7] |
| ACT | AD | 1.533e7 | [1.197e7, 1.881e7] |
| ACT | AC | 5.367e6 | [2.674e6, 7.252e6] |
| APT | GW | 1.915e5 | [1.750e5, 2.073e5] |
| APT | TRD | 1.820e5 | [1.711e5, 1.921e5] |
| APT | RN | 1.646e4 | [8.329e3, 2.866e4] |
| APT | RC | 1.390e4 | [8.509e3, 2.041e4] |
| APT | AC | 1.289e4 | [7.077e3, 1.909e4] |
| APT | AD | 1.282e4 | [6.802e3, 2.017e4] |
| AWT | RC | 6.627e7 | [6.049e7, 7.139e7] |
| AWT | TRD | 5.984e7 | [5.452e7, 6.523e7] |
| AWT | RN | 5.649e7 | [3.507e7, 6.677e7] |
| AWT | GW | 5.589e7 | [5.078e7, 6.173e7] |
| AWT | AD | 1.534e7 | [1.198e7, 1.882e7] |
| AWT | AC | 5.365e6 | [2.680e6, 7.249e6] |

Allocation-aware rankings are **RC > TRD > RN > GW > AD > AC** for ACT, **GW > TRD > RN > RC > AC > AD** for APT, and **RC > TRD > RN > GW > AD > AC** for AWT. The confidence envelopes overlap for the leading groups: ACT/AWT RC and TRD are not cleanly separated by these intervals, and the APT GW/TRD intervals overlap. Therefore, the allocation-averaged strict order should not be presented as precise merely because the same leading group appears repeatedly.

### 13.4 Stability across allocations and simulation seeds

The unchanged allocation screen requires at least 12/15 pairs with the same leader, at least 12/15 pairs sharing two or more top-three groups, and mean pairwise ordering agreement (POA) of at least 13/15 (0.867). The replication screen flags any changed leader or POA below 12/15 (0.800).

| KPI | Allocation: mean POA / Spearman | Same leader | Pairs sharing >=2 top-three groups | Allocation screen | Replication: mean POA / Spearman | Same leader comparisons | Pairs sharing >=2 top-three groups | Replication screen |
|---|---:|---:|---:|---|---:|---:|---:|---|
| ACT | 0.942 / 0.943 | 15/15 | 15/15 | Pass | 0.933 / 0.927 | 18/18 | 18/18 | Pass |
| APT | 0.836 / 0.752 | 15/15 | 15/15 | Flag: POA | 0.778 / 0.686 | 14/18 | 18/18 | Flag: changed leaders and POA |
| AWT | 0.942 / 0.943 | 15/15 | 15/15 | Pass | 0.933 / 0.927 | 18/18 | 18/18 | Pass |

RC led every allocation-aware ACT and AWT comparison (15/15) and remained the leader in all 18 individual seed-by-allocation rankings for each KPI. Their lower-order top-three positions vary, but the broad leading set is consistently RC/TRD/RN/GW. For APT, GW led the allocation-aware ranking in all six allocations; at the individual simulation-seed level, GW led 16 of 18 rankings and TRD led the other two. Allocation POA fails its screen despite stable leader and top-three membership, because ordering among lower groups changes. The APT simulation-seed comparison also fails: 14/18 pairwise leader matches and mean POA 0.778. This is the clearest observed replication-sensitive ranking in Stage 1.

### 13.5 Morris precision and scope of evidence

The existing precision screen flags a KPI if a positive top-three group's 95% Morris half-width exceeds 25% of its `mu*`, or if the top-two `mu*` gap is no larger than the sum of their half-widths.

| KPI | Profiles with any top-three half-width >25% | Profiles where top-two gap <= summed half-widths | Result |
|---|---:|---:|---|
| ACT | 0/6 | 6/6 | Flag: top-two intervals |
| APT | 6/6 | 6/6 | Flag: both checks |
| AWT | 0/6 | 6/6 | Flag: top-two intervals |

Thus, each KPI's strict top-two ordering remains unresolved at T20 even though ACT and AWT have stable leaders and pass the allocation and replication screens. APT additionally has broader top-three uncertainty and replication-sensitive ordering. Only one Morris seed and T20 were run; Morris-seed and trajectory-count stability were **not evaluated**. The subsequently approved K3-to-K5 extension is reported in Section 14; no T40 or alternate Morris-seed simulations were launched.

**Assessment and recommendation.** Stage 1 verifies the complete Sepsis generation-to-simulation-to-KPI pipeline and supports RC as the leading group for ACT/AWT and GW as the allocation-aware APT leader, conditional on this model and design. The APT replication and allocation screens, together with all three top-two precision flags, preclude a strong claim of a fully resolved ranking; the ACT/AWT leader evidence is stronger than their lower-order rankings. Stage 1 therefore supports using Configuration G for this model with uncertainty disclosed, but it does not demonstrate ranking invariance. The approved K5 comparison and its limits are in Section 14; no T40 extension or independent Morris-seed check was started.

## 14. Sepsis K3-to-K5 extension

This section reports only the approved addition of simulation seeds 103 and 104. Configuration G, the T20 Morris design (seed 100, 20 trajectories, four levels), 3,000 cases per pair, the six resource-allocation seeds, the 20-minute calendar resolution, and the source model were unchanged. The K3 simulations for seeds 100–102 were reused from the verified Stage 1 cache; they were not rerun.

### 14.1 Execution and validation

The extension plan has SHA-256 `0ee8682d3131c7a2531543490cb6d4bac88e2adee23803fde373284166f92419` and references the same T20 design as the K3 plan. It added 1,260 unique configuration–seed pairs (630 unique configurations × two new seeds), representing 3,780,000 new cases. All 1,260 pairs completed with zero failures in 6,726.563 seconds (1 h 52 min 6.6 s) using two workers. Together with the preserved K3 results, K5 comprises 3,150 unique pairs and 9,450,000 simulated cases.

The K5 runner validated every new pair before caching it. The combined analysis then loaded the 1,890 verified K3 pairs and 1,260 new K5 pairs, checked all 3,150 process-KPI files, and verified 3,000-case counts for all six exported process metrics on every allocation/sample/seed slot. The combined five-seed analysis covers 4,200 allocation/sample/seed slots. The analysis outputs and hashes are indexed under `REC/sepsis_stage1_t20_k5_extension_20261130/analysis_k3_k5`; the runner output is under `REC/sepsis_stage1_t20_k5_extension_20261130`. No new timestamp audit beyond the runner's diagnostic validation was performed.

The intended perturbations and their realized values did not change: the same T20 transformations, bounds, calendar rules, and allocation-specific resource-number values from Section 13.2 apply to K5. No configuration was regenerated for this extension.

### 14.2 K5 sensitivity indices and allocation-aware rankings

`C_g` is the mean of the K5 conditional mean-KPI Morris `mu*` estimates over the six allocation seeds. The interval column is the envelope of the six allocation-conditional 95% Morris intervals; it is descriptive, not a confidence interval for the allocation-averaged `C_g`. Scores are seconds per normalized Morris-coordinate change.

| KPI | Rank | Group | K5 `C_g` | Envelope of six conditional 95% intervals |
|---|---:|---|---:|---:|
| ACT | 1 | RC | 6.565e7 | [5.999e7, 7.099e7] |
| ACT | 2 | TRD | 6.040e7 | [5.508e7, 6.589e7] |
| ACT | 3 | RN | 5.707e7 | [3.535e7, 6.657e7] |
| ACT | 4 | GW | 5.623e7 | [5.114e7, 6.265e7] |
| ACT | 5 | AD | 1.405e7 | [1.078e7, 1.699e7] |
| ACT | 6 | AC | 3.845e6 | [1.760e6, 5.524e6] |
| APT | 1 | GW | 1.926e5 | [1.786e5, 2.059e5] |
| APT | 2 | TRD | 1.833e5 | [1.724e5, 1.930e5] |
| APT | 3 | RN | 1.511e4 | [7.979e3, 3.066e4] |
| APT | 4 | RC | 1.126e4 | [6.493e3, 1.691e4] |
| APT | 5 | AD | 1.080e4 | [5.284e3, 1.625e4] |
| APT | 6 | AC | 9.577e3 | [4.882e3, 1.481e4] |
| AWT | 1 | RC | 6.578e7 | [6.013e7, 7.112e7] |
| AWT | 2 | TRD | 6.034e7 | [5.502e7, 6.583e7] |
| AWT | 3 | RN | 5.708e7 | [3.537e7, 6.657e7] |
| AWT | 4 | GW | 5.606e7 | [5.096e7, 6.249e7] |
| AWT | 5 | AD | 1.406e7 | [1.079e7, 1.700e7] |
| AWT | 6 | AC | 3.842e6 | [1.752e6, 5.521e6] |

The allocation-aware leading groups and top-three sets are unchanged from K3: RC/TRD/RN for ACT and AWT, and GW/TRD/RN for APT. The full APT order changes only in its two least influential groups (AD and AC).

### 14.3 Stability across allocations, replications, and K3-to-K5

The allocation screen is unchanged: at least 12/15 pairs with the same leader, at least 12/15 pairs sharing two or more top-three groups, and mean POA at least 13/15. The replication screen flags any changed leader or POA below 12/15.

| KPI | K3 allocation: POA/Spearman; leader; pairs sharing >=2 top-three | K5 allocation: POA/Spearman; leader; pairs sharing >=2 top-three | K5 allocation screen | K3 replication: POA/Spearman; same leader | K5 replication: POA/Spearman; same leader; pairs sharing >=2 top-three | K5 replication screen |
|---|---|---|---|---|---|---|
| ACT | 0.942/0.943; 15/15; 15/15 | 0.924/0.912; 15/15; 15/15 | Pass | 0.933/0.927; 18/18 | 0.920/0.907; 48/60; 60/60 | Flag: changed leaders |
| APT | 0.836/0.752; 15/15; 15/15 | 0.849/0.806; 15/15; 15/15 | Flag: POA | 0.778/0.686; 14/18 | 0.818/0.750; 52/60; 60/60 | Flag: changed leaders |
| AWT | 0.942/0.943; 15/15; 15/15 | 0.924/0.912; 15/15; 15/15 | Pass | 0.933/0.927; 18/18 | 0.920/0.907; 48/60; 60/60 | Flag: changed leaders |

For the matched K3/K5 allocation-specific mean-KPI rankings, all six profiles retain the same leader for every KPI. Exact top-three membership is retained in 6/6 profiles for ACT, 4/6 for APT, and 6/6 for AWT; every profile retains at least two of the top three. Mean POA/Spearman is 0.978/0.981 for ACT and AWT and 0.922/0.924 for APT. The `C_g` leader and exact top-three set are unchanged for all three KPIs; K3/K5 `C_g` POA/Spearman is 1.000/1.000 for ACT, 0.933/0.943 for APT, and 1.000/1.000 for AWT.

Using the existing K3/K5 index-change screen, no top-three `C_g` index changes by more than 20%. Two allocation-specific APT comparisons are flagged: RN changes by 22.2% and 21.9% at allocation seeds 53 and 97, respectively, after applying the existing 10%-of-largest-K3-index floor. No other relevant top-three allocation-specific index exceeds the 20% screen.

### 14.4 Morris precision and simulation uncertainty

| KPI | K3 profiles with top-three half-width >25% | K5 profiles with top-three half-width >25% | K3 profiles with top-two intervals overlapping by the screen | K5 profiles with top-two intervals overlapping by the screen |
|---|---:|---:|---:|---:|
| ACT | 0/6 | 0/6 | 6/6 | 6/6 |
| APT | 6/6 | 4/6 | 6/6 | 6/6 |
| AWT | 0/6 | 0/6 | 6/6 | 6/6 |

K5 reduces the mean 95% Morris half-width for the leading ACT/AWT calendar group by about 4.5% and for the APT gateway group by about 13.9%. It does not reduce every leading-group half-width: the ACT/AWT TRD and RN widths increase by about 4.7% and 4.6%, and the APT TRD width increases by about 8.4%. The top-two intervals still overlap in all six allocations for all KPIs, so strict top-two ordering remains unresolved.

Empirical response standard errors were calculated across simulation seeds for each of the 840 allocation/sample configurations; the ratio is K5 SE divided by K3 SE.

| KPI | Median SE ratio | Mean SE ratio | Configurations with lower K5 SE |
|---|---:|---:|---:|
| ACT | 0.964 | 1.429 | 52.9% |
| APT | 0.763 | 1.123 | 71.0% |
| AWT | 0.964 | 1.412 | 52.9% |

The median response SE falls modestly for ACT/AWT and more for APT, but the mean SE rises for every KPI because a subset of configurations has much larger K5 variability. Thus the extra replications improve typical response precision unevenly and do not produce uniform ranking stability.

### 14.5 Assessment and scope

K5 retains the allocation-aware leading groups and top-three sets for ACT, APT, and AWT. ACT/AWT pass the allocation screen, while APT remains below the allocation-POA threshold. The seed-level leader changes at K5 for all three KPIs, and the two APT allocation-specific RN index changes exceed the established 20% screen. Morris top-two precision remains flagged in every allocation, despite fewer APT top-three half-width flags. These results support reporting the leading groups as design-conditional findings, not as fully resolved or universally stable rankings.

No T40/T80 run, additional Morris seed, or further replication was launched. The evidence supports stopping at the approved K5 extension and reporting the remaining allocation, replication, and Morris-precision limitations transparently.

## 15. CallCenter Stage 1 results: T20/K3

This section reports the approved CallCenter Configuration G evaluation. The source BPS model, medium perturbations, Morris design, and evaluation criteria were unchanged. The design used Morris seed 100, 20 trajectories, four levels (`0.05, 0.35, 0.65, 0.95`), 3,000 cases per configuration–simulation-seed pair, simulation seeds 100–102, and allocation seeds 1, 7, 13, 29, 53, and 97.

### 15.1 Execution, validation, and realized perturbations

All 840 allocation/configuration slots passed Prosimos 2.0.6 parser validation and the mathematical audit. Exact hashing reduced them to 640 unique configurations; the 2,520 allocation/sample/seed slots reduced to 1,920 unique configuration–seed pairs. All 1,920 pairs completed with zero simulation failures, representing 5,760,000 simulated cases. The two-worker run took 7,522.922 seconds (2 h 5 min 22.922 s). The preparation and final audit used plan SHA-256 `b9613fd9f83d078d733e5af96683fb9fe36a9f1ebc958841baeb5e9296c33d52`. The 25.08-GB (23.36-GiB) generated configuration set left 84.59 GiB free before simulation; 82.71 GiB remained after analysis.

The final timestamp audit parsed all 11,520,000 case timestamp values and 27,226,542 event timestamp values across the unique pair caches. No timestamp was missing or invalid; no case ended before it started; no event violated enabled/start/completion ordering; and ISO timestamps agreed with simulator-relative event times within 1 ms. The audit found no duplicate case IDs or event-to-case mismatches. Every pair had 3,000 case rows and complete ACT, APT, and AWT process KPI counts. These checks establish valid outputs for this campaign, not ranking stability.

| Group | Intended transformation | Realized CallCenter perturbations |
|---|---|---|
| TRD | Preserve distribution families and scale duration parameters over 0.90–1.10 | All 49,533 task-resource rows per configuration were supported; families remained `fix` (2,607), `gamma` (31,284), and `lognorm` (15,642). The 2,607 fixed positive entries were scaled; no fixed-zero or unsupported duration entries were present. |
| AD | Scale the existing inter-arrival parameter over 0.90–1.10 | The original distribution is `fix` with a 4.0-second interval; the full design spans 3.6–4.4 seconds. This is deterministic inter-arrival spacing, not stochastic arrival-time sampling. |
| AC | Retain 0.80–1.00 of baseline hourly slots | The 155-slot arrival calendar realized 124, 135, 145, and 155 slots (retention 0.800, 0.871, 0.935, and 1.000). |
| RC | Retain 0.80–1.00 of each resource calendar's baseline hourly slots | All 2,607 resource calendars were perturbable; none was empty, frozen, insufficient, or coarse. Each passed the adequacy screen with at least two distinct reduced levels. |
| GW | Aitchison step 0.23 | The 1,080 audited gateway transitions had a maximum step error of `7.77e-16`. |
| RN | Increase total quantity by at most 20%, using seeded proportional allocation | Total resource instances were 2,607, 2,781, 2,954, or 3,128. Added capacity ranged from 0 to 521 instances (maximum realized increase 19.98%); the median addition was 347. |

These are input-realization checks. They do not imply equal physical magnitudes across groups. The AD fixed interval and the 60-minute calendar grid are important model-specific qualifications.

### 15.2 Sensitivity indices and confidence intervals

`C_g` is the mean of the K3 mean-KPI Morris `mu*` estimates over the six allocation seeds. The interval shown is the allocation-conditional 95% Morris interval; for each KPI/group it was identical across all six allocations. It is not a confidence interval for the allocation-averaged `C_g`. Scores are seconds per normalized Morris-coordinate change.

| KPI | Rank | Group | `C_g` | Conditional 95% Morris interval |
|---|---:|---|---:|---:|
| ACT | 1 | AC | 543.278 | [390.282, 696.273] |
| ACT | 2 | RC | 452.000 | [265.736, 638.264] |
| ACT | 3 | TRD | 66.025 | [62.509, 69.542] |
| ACT | 4 | AD | 20.649 | [6.080, 35.218] |
| ACT | 5 | GW | 8.487 | [6.091, 10.884] |
| ACT | 6 | RN | 0.000 | [0.000, 0.000] |
| APT | 1 | TRD | 66.025 | [62.509, 69.542] |
| APT | 2 | GW | 8.487 | [6.091, 10.884] |
| APT | 3 | AD | 5.940 | [4.544, 7.335] |
| APT | 4 | AC | 3.288 | [1.373, 5.204] |
| APT | 5 | RC | 2.891 | [1.213, 4.569] |
| APT | 6 | RN | 0.000 | [0.000, 0.000] |
| AWT | 1 | AC | 542.492 | [389.526, 695.457] |
| AWT | 2 | RC | 451.674 | [265.875, 637.472] |
| AWT | 3 | AD | 16.691 | [0.018, 33.364] |
| AWT | 4–6 | GW, TRD, RN | 0.000 each | [0.000, 0.000] each |

The allocation-aware rankings are **AC > RC > TRD > AD > GW > RN** for ACT, **TRD > GW > AD > AC > RC > RN** for APT, and **AC > RC > AD**, followed by the exact-zero tie **GW = TRD = RN**, for AWT. The AWT zero tie does not support a strict ranking among those final three groups.

### 15.3 Allocation and simulation-seed stability

| KPI | Allocation comparisons | Simulation-seed comparisons |
|---|---|---|
| ACT | All 15/15 pairs had the same leader and shared at least two top-three groups; mean POA/Spearman were 1.000/1.000. | All 18/18 pairs had the same leader and shared at least two top-three groups; mean POA/Spearman were 1.000/1.000. |
| APT | All 15/15 pairs had the same leader and shared at least two top-three groups; mean POA/Spearman were 1.000/1.000. | All 18/18 pairs retained the leader and shared at least two top-three groups; mean POA/Spearman were 0.911/0.924 (minimum POA 0.867). The lower-order order is not fully stable. |
| AWT | All 15 comparisons were unresolved by the strict-ranking analyzer because GW, TRD, and RN tie exactly at zero. The positive-effect order AC > RC > AD was identical across allocations. | All 18 comparisons were unresolved for the same exact tie. The positive-effect order AC > RC > AD was identical across simulation seeds. |

The identical allocation-aware indices do not establish allocation invariance beyond these six prespecified resource allocations. For ACT/APT, all full rankings happened to match across allocations; APT shows some replication-level reordering below its stable TRD leader. For AWT, unresolved full-ranking comparisons are ties, not ranking failures.

### 15.4 AWT zero observations and Morris precision

At case level, 5,250,435 of 5,760,000 cases (91.15%) had zero waiting time. The process-level mean AWT was exactly zero in 1,368/1,920 unique pair outputs and 1,818/2,520 design slots. Across the 140 Morris sample IDs, 101 had zero mean AWT in every one of their 18 allocation/replication slots; the other 39 had positive mean AWT in all 18. Thus the zero/nonzero pattern was not caused by a particular simulation seed or allocation.

The 360 paired elementary-effect comparisons per group (20 trajectories × six allocations × three simulation seeds) localize the AWT response:

| Group | Exact-zero effects | Zero-to-positive or positive-to-zero AWT transitions | Positive-to-positive changes |
|---|---:|---:|---:|
| TRD | 360/360 | 0/360 | 0/360 |
| GW | 360/360 | 0/360 | 0/360 |
| RN | 360/360 | 0/360 | 0/360 |
| AC | 126/360 (both endpoints zero) | 234/360 | 0/360 |
| RC | 162/360 (both endpoints zero) | 198/360 | 0/360 |
| AD | 306/360 (both endpoints zero) | 0/360 | 54/360 |

Consequently, the large AC/RC AWT effects primarily measure changes between no observed mean waiting and positive mean waiting under the calendar perturbations; the AD effect comes from a smaller number of positive-to-positive changes. TRD, GW, and RN were genuinely perturbed, yet had exactly zero AWT effects in this design. Treat AWT as a zero-inflated response with a partial ranking, not as evidence that those three input groups were unmodified.

| KPI | Positive top-three group intervals with half-width >25% of `mu*` | Profiles with overlapping top-two intervals | Precision interpretation |
|---|---:|---:|---|
| ACT | 12/18 | 6/6 | AC and RC intervals overlap; strict top-two order is not resolved. |
| APT | 6/18 | 0/6 | TRD and GW intervals are separated; the existing screen still flags the wide GW interval. |
| AWT | 18/18 | 6/6 | All three positive-group intervals are wide; exact-zero lower-group ties remain. |

### 15.5 Assessment and scope

The full CallCenter run validates configuration generation, Prosimos execution, complete KPI extraction, and timestamp integrity. It identifies AC/RC as the leading ACT and AWT groups and TRD as the APT leader for this specified model and design. APT retains some replication-level lower-rank variability; AWT has exact zero ties and substantial Morris uncertainty. These results support conditional parameter-group findings, not universal rankings or perfect ranking stability. No K5 extension, T40 run, alternate Morris seed, additional dataset, or further Sepsis experiment was run.

## 16. Experimental Results and Artifact Locations

This index covers the experiments conducted for Configuration G, including retained historical artifacts and completed corrected analyses. It distinguishes experiment inputs, case/event-level simulation diagnostics, processed process-KPI data, and analysis products. All paths are portable archive-relative identifiers: `WORK/` is the historical workspace namespace and `REC/` is the recovery-artifact namespace. Neither archive root is included in this standalone package; see [`archive_manifest.json`](archive_manifest.json) for the documented external-archive status and required checksum verification before materializing these identifiers as filesystem paths.

For the recovery campaigns, each accepted pair cache is under the listed `cache` directory and is named by configuration digest and simulation seed. A pair contains `manifest.json`, `process.parquet`, and `diagnostics/cases.parquet`, `diagnostics/events.parquet`, and `diagnostics/diagnostics_summary.json`; these retain the processed KPI and the case/event-level validation data. The listed cache roots were checked for these files. For campaign roots that retain only a generation plan, diagnostics, hashes, and pair caches, no separate expanded JSON archive is implied.

| Dataset and experiment purpose | Settings and status | Generated configurations / design | Raw simulation results | Processed KPI results | Sensitivity analysis, reports, tables, and figures |
|---|---|---|---|---|---|
| Early development pilots: ACR-alt, BPIC12, BPIC17; initial six-group and five-group G development | Small 50-case pipeline/pilot work and early Morris comparisons; historical and superseded by corrected analyses. | `WORK/pilot/ACR-alt/G/samples`, `WORK/pilot/BPIC12/G/samples`, `WORK/pilot/BPIC17/G/samples`; early ACR Morris variants under `WORK/ICPM_SA_robustness/ACR_morris_pilot/config_*`. | Per pilot, `WORK/pilot/<model>/G/simulation_results/sim_results_50_cases/run_1`. | Per pilot, `WORK/pilot/<model>/G/sensitivity_analysis_inputs/run_avg_50_cases/process_kpis_50_cases.parquet` where present. | Historical report and tables: `WORK/ICPM_SA_robustness/config_G_initial_pilot_final_report.md` and the CSV files directly under `WORK/ICPM_SA_robustness`. Use these only as development history, not as final corrected evidence. |
| Development evaluation: ACR and BPIC 2017; corrected T20/K3 results, nested trajectory checks, and independent Morris-design checks | Medium G, four levels, T80 design artifacts with T20/T40/T80 prefixes; simulation seeds 100–102; Morris seeds 100 and 200 where recorded. Corrected results are retained; earlier pre-calendar-correction numerical findings in Sections 6 and 8 are superseded. | Seed 100: `WORK/G/morris/ACR/seed100_t80/samples` and `WORK/G/morris/BPIC_2017/seed100_t80/samples`. Seed 200: corresponding `seed200_t80/samples` folders. | Seed 100: corresponding `WORK/G/morris/<dataset>/seed100_t80/simulation_results/sim_results_3000_cases` and `REC/<dataset>/seed100_t80/simulation_results`. Seed 200: `WORK/G/morris/<dataset>/seed200_t80/simulation_results` and recovery caches under `REC/ACR/seed200_t80/cache` and `REC/BPIC_2017/seed200_t80/cache`. | Pair-level processed KPI caches: `REC/ACR/seed100_t80/cache`, `REC/BPIC_2017/seed100_t80/cache`, `REC/ACR/seed200_t80/cache`, and `REC/BPIC_2017/seed200_t80/cache`. | Seed-100/200 corrected analyses are in each corresponding `analysis` directory under the same recovery roots. Compact consolidated tables included here are in `selected/`. Figure: `WORK/ranking_stability_validation_ACR.png`. Interpret the consolidated findings with Sections 9.4–9.10 of this report. |
| Low/high perturbation-range robustness: ACR and BPIC 2017 | Corrected 12 one-factor low/high profiles per dataset plus the medium reference; medium perturbation settings otherwise unchanged. Completed and analyzed; historical pre-correction results are superseded. | Generation plans and provenance: `REC/perturbation_range_t20/plan.json` and `REC/perturbation_range_t20/README.md`. The root contains `ACR` and `BPIC_2017` pair-cache/staging directories; a separate expanded JSON archive is not retained there. | `REC/perturbation_range_t20/ACR/cache` and `REC/perturbation_range_t20/BPIC_2017/cache`, including per-pair case/event diagnostics. | The corresponding `cache` directories; each accepted pair has `process.parquet`. | Analysis CSVs and report: `REC/perturbation_range_t20/analysis` (including `morris_statistics.csv`, `ranking_comparisons.csv`, `realized_perturbations.csv`, and `report.md`). The older `WORK/ICPM_SA_robustness/perturbation_range_robustness/final_report.md` is explicitly pre-correction. |
| Allocation and replication robustness: ACR and BPIC 2017 | Corrected allocation-seed and nested replication comparisons; completed and analyzed. | Plan/provenance: `REC/allocation_replication_t20/plan.json` and `REC/allocation_replication_t20/README.md`; no separate expanded JSON archive is retained in this campaign root. | `REC/allocation_replication_t20/ACR/cache` and `REC/allocation_replication_t20/BPIC_2017/cache`, with case/event diagnostics per accepted pair. | The corresponding pair-cache `process.parquet` files. | Analysis products: `REC/allocation_replication_t20/analysis` (allocation realization, Morris statistics, ranking comparisons, replication stability, and summary CSV/JSON files). See Sections 8–11 of this report for corrected interpretation. |
| Offline calendar-correction reassessment: ACR, BPIC 2012, BPIC 2013, BPIC 2017, and Production | Reanalysis of preserved traces and configurations after the calendar iterator correction; no new process simulations. Completed; corrected evidence supersedes affected historical tables. | No new generated configurations. Input configuration/design provenance is in the existing campaign plans and the source manifests under the recovery roots above. | No new raw simulation run; reused previously accepted case/event traces. | No new simulator KPI extraction; KPI corrections and comparisons are recorded in the offline analysis. | `REC/working_time_offline_audit/corrected_robustness_analysis` contains corrected allocation, range, replication, ranking-impact, and Morris-score comparisons; `REC/working_time_offline_audit/t80_analysis*` and `chunks` contain supporting reassessment data. See Sections 9.4–9.6. |
| Independent validation: BPIC 2012 (selected main set), BPIC 2013 and Production (supplementary), T20/K3 | Medium G, 20 trajectories, four levels, Morris seed 100, simulation seeds 100–102, 3,000 cases, and six allocation seeds `1, 7, 13, 29, 53, 97`. Completed; findings are dataset/design conditional and retain the reported stability limitations. | T80 source designs and generated profiles are under `REC/independent_validation_t20_k3/<dataset>/design_t80.json` and `.../profiles/seed_<allocation>` for each of the three datasets. | `REC/independent_validation_t20_k3_v3/<dataset>/cache` for `BPIC_2012`, `BPIC_2013`, and `Production`. | The same per-pair cache directories, in `process.parquet`. | `REC/independent_validation_t20_k3_v3/analysis` contains `morris_statistics.csv`, `allocation_aware_indices.csv`, `ranking_comparisons.csv`, `resource_realizations.csv`, and provenance. Consolidated summary: `WORK/G/configuration_g_independent_validation_summary.csv`. See Section 9.7. |
| Independent validation K3-to-K5 extension: BPIC 2012 (selected main set), BPIC 2013 and Production (supplementary) | Reused the exact K3 configurations and seeds 100–102; added seeds 103 and 104. Completed; no T40/T80 extension was launched. | Reuses the T20 profiles listed in the K3 row; no configurations were regenerated. | New seeds 103–104 are under `REC/independent_validation_t20_k5_v4/<dataset>/cache`; K3 data remain under the K3 root. | `process.parquet` in the K5 cache for the new pairs; K3 source files remain in the K3 cache. | `REC/independent_validation_t20_k5_v4/analysis` contains K5 indices, K3/K5 ranking and index comparisons, replication stability, precision diagnostics, and provenance. See Sections 9.9–9.10. |
| Sepsis Stage 0: baseline and seven representative configurations | 50 cases/configuration, simulation seeds 100–102; execution/KPI pipeline validation only, not a ranking study. Completed. | The generated Stage 0 configuration bundle is not present in the persistent workspace/recovery artifact roots inspected for this index. | The Stage 0 raw case/event files and pair cache are not present in the persistent roots inspected; no exact retained output path is available. | Stage 0 per-case and process KPI artifacts are not retained as separate files in the checked roots. | Results, counts, timestamp/KPI checks, runtime, and realized changes are documented in Section 12.4. Missing raw/config/KPI artifacts are disclosed rather than reconstructed or rerun. |
| Sepsis Stage 1 T20/K3 and K3-to-K5 extension | T20, four levels, Morris seed 100, 3,000 cases, six allocation seeds; seeds 100–102 for K3, then 103–104 added for K5. Completed. Remaining allocation, replication, and Morris-precision limitations are reported in Sections 13–14. | T20 generated profiles and design: `REC/sepsis_stage1_t20_k3_20261129/Sepsis/design_t20.json` and `.../profiles/seed_<allocation>`. K5 reused these exact configurations. | K3 pairs: `REC/sepsis_stage1_t20_k3_20261129/Sepsis/cache`. Added K5 pairs: `REC/sepsis_stage1_t20_k5_extension_20261130/Sepsis/cache`. | `process.parquet` in each pair cache above. | K3 analysis: `REC/sepsis_stage1_t20_k3_20261129/analysis`. Combined K3/K5 results: `REC/sepsis_stage1_t20_k5_extension_20261130/analysis_k3_k5` (indices, ranking/stability comparisons, confidence/precision and simulation-uncertainty outputs). See Sections 13–14. |
| CallCenter runtime benchmark and six-group pilot | Seven configurations, simulation seed 100, 500/1,000/3,000 cases; benchmark completed, with zero AWT observations in the reported zero region. It is preparation evidence, not a full sensitivity ranking. | Pilot samples and diagnostics: `WORK/pilot/CallCenter/G/samples` and `WORK/pilot/CallCenter/G/configuration_g_diagnostics.json`. | Retained case/event diagnostics for all 21 pairs under `REC/callcenter_runtime_benchmarks_20261130/cases_500`, `.../cases_1000`, and `.../cases_3000`; each has `sample_00` through `sample_06`, `seed_100`, and `diagnostics`. | Pair-level `process.parquet` files in those same 21 pair directories; batch summaries are `REC/callcenter_runtime_benchmarks_20261130/summary.json` and `benchmark_pairs.json`. | Runtime, validation, and zero-AWT interpretation are in the [CallCenter runtime and model assessment](CallCenter_runtime_and_model_assessment.md), Section 7.5. No separate figure was retained. |
| CallCenter full T20/K3 evaluation | Medium G, T20/four levels, Morris seed 100, 3,000 cases, simulation seeds 100–102, allocation seeds 1, 7, 13, 29, 53, 97. **Completed; 640 unique configurations, 1,920 unique pairs, zero failures.** | Exact plan: `REC/callcenter_configuration_g_t20_k3_20261130/plan.json`; preflight and execution records: `.../mathematical_audit.json` and `.../progress.json`. Generated JSON chunks are under `REC/callcenter_configuration_g_t20_k3_20261130/CallCenter/profiles/seed_1/samples`, `seed_7/samples`, `seed_13/samples`, `seed_29/samples`, `seed_53/samples`, and `seed_97/samples` (seven `samples_morris_*.json` chunks per profile); generated files occupy 25.08 GB (23.36 GiB). | `REC/callcenter_configuration_g_t20_k3_20261130/CallCenter/cache`; 1,920 pair directories each contain a manifest and `diagnostics/cases.parquet`/`events.parquet`. All timestamp and case/event integrity checks passed. | `process.parquet` in each pair directory under the same `cache` root; 5,760,000 cases and complete ACT/APT/AWT outputs. | `REC/callcenter_configuration_g_t20_k3_20261130/analysis`: `morris_statistics.csv`, `allocation_aware_indices.csv`, `ranking_comparisons.csv`, `resource_realizations.csv`, `provenance.csv`, and `summary.json`. Results and AWT-zero analysis: Section 15 here and Section 7.5 of `WORK/G/Real_life_BPS_models_extension_assessment.md`. No separate CallCenter figure was retained. |

### 16.1 Other generation-only checks and artifact gaps

The DAS-RP calendar-resolution/static compatibility checks for Sepsis, BPIC 2019, and Road Traffic Fines did not run simulations. Their model inventory, parser results, generation-only findings, and limitations are documented in the [DAS-RP model assessment](DAS_RP_BPS_models_assessment.md); consequently, there are no raw simulation or processed KPI result paths for those checks. The original source models remain outside this package and were not modified.

The 46 concrete `WORK`/`REC` paths in this index were rechecked in the source environment; eight parameterized path templates are intentionally not literal filesystem paths. The CallCenter audit also verified all 42 generated JSON chunks, all 1,920 pair directories and their required artifacts, and the six analysis outputs. Stage 0 Sepsis raw/configuration/KPI files are the material artifact gap; they are marked missing, and this documentation work does not recreate them. Older pre-correction results remain available for provenance but are not the corrected evidence to cite.

### 16.2 Portable artifacts included in this standalone package

The paths below are relative to the `Configuration_G` package root and were checked during package assembly. These are compact analysis artifacts, not raw model configurations, case/event traces, or complete pair caches. The external `WORK/` and `REC/` identifiers above are archive-relative source references; they cannot be resolved from this package until the separate archive is provisioned. The old 5,886-row index and allocation-rank diagnostics remain under `supplementary/superseded/` and must not be used as the current five-dataset table.

| Dataset / experiment | Settings and status | Packaged settings and final analysis artifacts | Raw simulation/configuration/KPI artifacts |
|---|---|---|---|
| ACR (`ConsultaDataMining201618`) | Corrected development; common T20/K3 plus allocation/replication, range, K8-at-allocation-13, and Morris seed/trajectory checks. | `selected/ACR_ConsultaDataMining201618/experiment_settings.json`; `allocation_aware_indices.csv`; `analysis/allocation_replication_t20/`, `analysis/perturbation_range_t20/`, and `analysis/morris_seed_trajectory/`; shared corrected/historical allocation summary: `selected/corrected_development_allocation_mean_conditional.csv`. | Not bundled; external roots and cache contents are identified in Section 16 and `archive_manifest.json`. |
| BPIC 2017 | Corrected development; same additional checks as ACR. | `selected/BPIC_2017/experiment_settings.json`; `allocation_aware_indices.csv`; `analysis/allocation_replication_t20/`, `analysis/perturbation_range_t20/`, and `analysis/morris_seed_trajectory/`; shared corrected/historical allocation summary: `selected/corrected_development_allocation_mean_conditional.csv`. | Not bundled; see external archive references and model retrieval details. |
| BPIC 2012 | Independent T20/K3 validation and approved K5 extension. | `selected/BPIC_2012/experiment_settings.json`; `allocation_aware_indices.csv`; `analysis/T20_K3/`; `analysis/T20_K5/` (K3/K5 index and ranking comparisons, allocation-aware K5 indices, precision/replication outputs). | Not bundled; pair caches and exact model hashes are identified externally. |
| Sepsis | Stage 1 T20/K3 plus approved K5 extension; 20-minute calendar resolution. Stage 0 raw artifacts are unavailable. | `selected/Sepsis/experiment_settings.json`; `allocation_aware_indices.csv`; `analysis/T20_K3/`; `analysis/T20_K3_K5/` (K3/K5 indices, confidence/precision and simulation-uncertainty outputs). | Stage 1 raw/cache artifacts are external. Stage 0 configuration, raw simulation and processed KPI files were not present in the persistent roots inspected. |
| CallCenter | Runtime benchmark plus completed T20/K3 evaluation. | `selected/CallCenter/experiment_settings.json`; `allocation_aware_indices.csv`; `analysis/T20_K3/`; `runtime_benchmarks/summary.json`. | Not bundled; campaign cache and generated profile chunks are external; the package includes the licensed baseline model pair. |
| BPIC 2013 (supplementary) | T20/K3 and approved K5 extension; not part of the selected five. | `supplementary/BPIC_2013/experiment_settings.json`; `allocation_aware_indices.csv`; `analysis/T20_K3/`; `analysis/T20_K5/`. | Not bundled; external archive references and exact model hashes are recorded. |
| Production (supplementary) | T20/K3 and approved K5 extension; not part of the selected five. | `supplementary/Production/experiment_settings.json`; `allocation_aware_indices.csv`; `analysis/T20_K3/`; `analysis/T20_K5/`. | Not bundled; external archive references and exact model hashes are recorded. |

The current consolidated selected table is `selected/five_dataset_indices.csv` (90 rows); the supplementary table is `supplementary/supplementary_final_indices.csv` (36 rows). Rebuild both from the packaged per-dataset `allocation_aware_indices.csv` inputs with `../scripts/build_stability_indexes.py`. The full report is `Configuration_G_technical_report.md`; the DAS-RP assessment is `DAS_RP_BPS_models_assessment.md`. `../scripts/verify_stability_artifacts.py` validates table shape, bundled model checksums, local Markdown links, and machine-specific path leakage.

## 17. Consolidated assessment of the five selected datasets

This section consolidates the current main evaluation set: **ACR, BPIC 2017, BPIC 2012, Sepsis, and CallCenter**. BPIC 2013 and Production remain useful supplementary validation evidence in Sections 9.7–9.10 and are not deleted or recast as members of the selected five. The five selected models share a corrected medium-G T20/K3 baseline, so the cross-dataset ranking comparison below uses that common baseline. K5, additional Morris designs, range checks, and supplementary models are reported only where they were actually evaluated. No simulations were launched and Configuration G was not modified for this consolidation.

### 17.1 Experimental settings and coverage

The common baseline used four levels (`0.05, 0.35, 0.65, 0.95`), Morris seed 100, 20 trajectories, 3,000 cases per configuration–simulation-seed pair, simulation seeds 100–102 (K3), and the six fixed resource-allocation seeds `1, 7, 13, 29, 53, 97`. All five used medium G with the existing perturbation magnitudes. Calendar resolution follows the verified model-specific implementation; it does not change the calendar perturbation equation.

| Dataset | Role | Common baseline and additional completed checks |
|---|---|---|
| ACR | Selected; development evidence | Common T20/K3 across six allocations. Also corrected low/high range comparisons, K3/K5/K8 replication comparisons at allocation seed 13, and two Morris designs (seeds 100 and 200) with nested T20/T40/T80 trajectory prefixes. |
| BPIC 2017 | Selected; development evidence | Same coverage as ACR: common T20/K3 across six allocations, corrected low/high range comparisons, K3/K5/K8 at allocation seed 13, and two Morris designs with nested T20/T40/T80 prefixes. |
| BPIC 2012 | Selected; independent validation | Common T20/K3 and approved K3-to-K5 extension across the same six allocations; K5 added simulation seeds 103 and 104. One Morris seed and T20 only. |
| Sepsis | Selected; independent validation | Common T20/K3 and approved K3-to-K5 extension across the same six allocations; K5 added seeds 103 and 104. One Morris seed and T20 only. |
| CallCenter | Selected; independent validation | Common T20/K3 across the same six allocations. K5, another Morris seed, and another trajectory count were not evaluated. |

Thus, **K3 is the experimentally uniform basis for comparing all five selected datasets**. K5 evidence is valuable but is not uniform across the five: BPIC 2012 and Sepsis have K5 across six allocations; ACR and BPIC 2017 have K5/K8 evidence at allocation seed 13; CallCenter has K3 only. Do not mix these extensions as if all five had the same K5 design.

### 17.2 Allocation-aware leading groups and complete K3 rankings

The following are allocation-aware rankings: equal-weight means of the six allocation-conditional K3 `mu*` indices. They describe the specified model, parameter ranges, Morris design, simulation seeds, and finite allocation set. The ranking strings preserve exact ties; they are not cross-dataset comparisons of effect magnitude.

| Dataset | KPI | K3 allocation-aware order |
|---|---|---|
| ACR | ACT | RC > AC > GW > RN > AD > TRD |
| ACR | APT | TRD > GW > RN > AD > AC > RC |
| ACR | AWT | RC > AC > GW > RN > AD > TRD |
| BPIC 2017 | ACT | RC > AC > AD > RN > TRD > GW |
| BPIC 2017 | APT | TRD > GW > RN > AC > AD > RC |
| BPIC 2017 | AWT | RC > AC > AD > RN > GW > TRD |
| BPIC 2012 | ACT | AC > RC > RN > AD > TRD > GW |
| BPIC 2012 | APT | TRD > GW > AC > RC > RN > AD |
| BPIC 2012 | AWT | AC > RC > RN > AD > GW > TRD |
| Sepsis | ACT | RC > TRD > RN > GW > AD > AC |
| Sepsis | APT | GW > TRD > RN > RC > AD > AC |
| Sepsis | AWT | RC > TRD > RN > GW > AD > AC |
| CallCenter | ACT | AC > RC > TRD > AD > GW > RN |
| CallCenter | APT | TRD > GW > AD > AC > RC > RN |
| CallCenter | AWT | AC > RC > AD > (GW = TRD = RN = 0) |

TRD is the allocation-aware APT leader in **four of the five** selected models; Sepsis is led by GW. ACT and AWT do not have a common leader: RC leads both for ACR, BPIC 2017, and Sepsis; AC leads both for BPIC 2012 and CallCenter. These repeated patterns support identifying influential groups conditional on the evaluated models; they do not establish universal process-independent rankings. CallCenter AWT has an exact three-way zero-effect tie after the positive AC/RC/AD groups, so no strict order is justified for the tied groups.

### 17.3 Allocation stability in the common K3 baseline

Each allocation comparison below covers all 15 pairs of the six prespecified resource allocations. POA is pairwise ordering agreement; Spearman rho compares the full six-group ranks. The `same leader` and top-three figures are counts across those 15 pairs. The screen is descriptive and uses the thresholds documented in Section 9; a stable leader does not imply a stable full order.

| Dataset | KPI | Mean POA / rho | Same leader | Pairs sharing at least 2 top-three groups | Interpretation |
|---|---|---:|---:|---:|---|
| ACR | ACT | 0.822 / 0.764 | 15/15 | 15/15 | POA screen flag; leader stable |
| ACR | APT | 0.902 / 0.890 | 15/15 | 15/15 | Passes descriptive allocation screen |
| ACR | AWT | 0.916 / 0.886 | 15/15 | 15/15 | Passes descriptive allocation screen |
| BPIC 2017 | ACT | 0.920 / 0.897 | 15/15 | 15/15 | Passes descriptive allocation screen |
| BPIC 2017 | APT | 0.822 / 0.752 | 15/15 | 15/15 | POA screen flag; leader stable |
| BPIC 2017 | AWT | 0.902 / 0.897 | 15/15 | 15/15 | Passes descriptive allocation screen |
| BPIC 2012 | ACT | 0.840 / 0.745 | 15/15 | 15/15 | POA screen flag; leader stable |
| BPIC 2012 | APT | 0.858 / 0.787 | 15/15 | 15/15 | POA screen flag; leader stable |
| BPIC 2012 | AWT | 0.831 / 0.752 | 15/15 | 15/15 | POA screen flag; leader stable |
| Sepsis | ACT | 0.942 / 0.943 | 15/15 | 15/15 | Passes descriptive allocation screen |
| Sepsis | APT | 0.836 / 0.752 | 15/15 | 15/15 | POA screen flag; leader stable |
| Sepsis | AWT | 0.942 / 0.943 | 15/15 | 15/15 | Passes descriptive allocation screen |
| CallCenter | ACT | 1.000 / 1.000 | 15/15 | 15/15 | Identical rankings in this finite allocation set |
| CallCenter | APT | 1.000 / 1.000 | 15/15 | 15/15 | Identical rankings in this finite allocation set |
| CallCenter | AWT | Unresolved | Unresolved | Unresolved | Exact zero-effect tie; positive order AC > RC > AD is unchanged |

For ACR, BPIC 2017, BPIC 2012, and Sepsis, every allocation pair shares at least two of the top three groups, even where mean POA is below the screen. This supports stable leading sets more strongly than precise lower-order ranks. The six allocations are prespecified alternatives, not a random sample of all possible staffing policies; these metrics do not estimate allocation-population uncertainty.

### 17.4 Simulation-seed and replication-count evidence

The common K3 seed comparison contains 18 pairs per KPI (three pairs within each of six allocations). ACR and BPIC 2017 per-seed indices are retained in their `analysis/allocation_replication_t20/morris_statistics.csv` files; the package's consolidated [five-dataset index table](selected/five_dataset_indices.csv) is allocation-averaged and does not contain individual-seed rows. The K8 values are the distinct final-calendar reassessment at T20, Morris seed 100, allocation seed 13 in Section 9.5, not a six-allocation K8 study.

| Dataset | KPI | Common K3 seed pairs across six allocations (POA / rho; same leader) | K8 final-calendar pairs at allocation 13 (POA / rho; same leader) | Replication-count evidence |
|---|---|---|---|---|
| ACR | ACT | 0.904 / 0.895; 18/18 | 0.955 / 0.961; 28/28 | At allocation 13, aggregate mean-KPI leader persists through K3/K5/K8; not tested across all allocations. |
| ACR | APT | 0.859 / 0.816; 18/18 | 0.843 / 0.792; 28/28 | At allocation 13, aggregate mean-KPI leader persists through K3/K5/K8; not tested across all allocations. |
| ACR | AWT | 0.926 / 0.924; 18/18 | 0.983 / 0.986; 28/28 | At allocation 13, aggregate mean-KPI leader persists through K3/K5/K8; not tested across all allocations. |
| BPIC 2017 | ACT | 0.993 / 0.994; 18/18 | 1.000 / 1.000; 28/28 | At allocation 13, aggregate mean-KPI leader persists through K3/K5/K8; not tested across all allocations. |
| BPIC 2017 | APT | 0.874 / 0.835; 18/18 | 0.869 / 0.847; 28/28 | At allocation 13, aggregate mean-KPI leader persists through K3/K5/K8. The final-calendar K8 per-seed result is 28/28, not the superseded 11/28. |
| BPIC 2017 | AWT | 0.926 / 0.930; 18/18 | 0.964 / 0.969; 28/28 | At allocation 13, aggregate mean-KPI leader persists through K3/K5/K8; not tested across all allocations. |
| BPIC 2012 | ACT | 0.956 / 0.962; 18/18 | Not tested | K3-to-K5 allocation-aware leader and exact top-three set persist; K5 individual-seed leaders agree in 60/60 comparisons. |
| BPIC 2012 | APT | 0.837 / 0.790; 18/18 | Not tested | K3-to-K5 allocation-aware leader persists, but the exact top-three set changes; K5 individual-seed leaders agree in 60/60 comparisons. |
| BPIC 2012 | AWT | 0.941 / 0.937; 18/18 | Not tested | K3-to-K5 allocation-aware leader and exact top-three set persist; K5 individual-seed leaders agree in 60/60 comparisons. |
| Sepsis | ACT | 0.933 / 0.927; 18/18 | Not tested | K3-to-K5 allocation-aware leader and top-three set persist; K5 individual-seed leaders agree in 48/60 comparisons. |
| Sepsis | APT | 0.778 / 0.686; 14/18 | Not tested | K3-to-K5 allocation-aware leader and top-three set persist; K5 individual-seed leaders agree in 52/60 comparisons. |
| Sepsis | AWT | 0.933 / 0.927; 18/18 | Not tested | K3-to-K5 allocation-aware leader and top-three set persist; K5 individual-seed leaders agree in 48/60 comparisons. |
| CallCenter | ACT | 1.000 / 1.000; 18/18 | Not tested | K5 was not run. |
| CallCenter | APT | 0.911 / 0.924; 18/18 | Not tested | K5 was not run. |
| CallCenter | AWT | Unresolved exact tie | Not tested | K5 was not run; the strict ranking is unresolved because GW, TRD, and RN have exact zero effects. |

The earlier 11/28 value for BPIC 2017 APT is from the historical, pre-final-calendar individual-seed comparison. Section 9.5's authenticated reassessment of the saved traces gives 28/28 final-calendar agreement, with mean POA/rho 0.869/0.847. The two results are not competing estimates of the same corrected data: the former is superseded. Also distinguish per-seed rankings from aggregate mean-response rankings: persistence of the latter across K3/K5/K8 does not establish per-seed agreement or six-allocation K5/K8 stability.

K5 reduces the median empirical standard error of configuration-level mean KPI responses for all nine KPI rows in the earlier BPIC 2012/BPIC 2013/Production validation set, but the mean standard error rises in seven of nine rows. For Sepsis, the K5/K3 median SE ratios are 0.964 for ACT, 0.763 for APT, and 0.964 for AWT; the mean rises in all three because of a subset of high-variability configurations. These are response-precision findings, not proof that the rankings become uniformly more stable. In the BPIC 2012/Sepsis K3-to-K5 comparison, the allocation-aware leading groups persist, but full orders and seed-pair agreement do not uniformly improve.

The dedicated [Experiment 2 replication report](experiment2_replication/report.md) extends this evidence by enumerating every available seed subset within each fixed allocation profile. It reports corrected K1/K2/K3/K5 comparisons, treats K5/K8 maximum-seed means as references rather than convergence evidence, and separates simulation-seed variation from Morris trajectory-bootstrap uncertainty. Its profile coverage, tie-aware ranking results, and machine-readable provenance should be used when deriving replication-count guidance; the pairwise findings above remain complementary evidence.

### 17.5 Morris-design, trajectory, range, and interval evidence

* **Morris seeds and trajectory counts:** Only ACR and BPIC 2017 have two Morris designs (seeds 100 and 200) and nested T20/T40/T80 comparisons. At T80, leaders agree across designs for all three ACR KPIs and BPIC 2017 ACT, but not BPIC 2017 APT/AWT. Within each design, five of six KPI leaders persist from T20 to T80; BPIC 2017 APT changes leader in both designs. The mean directional relative `mu*` difference from T80 is 8.1% at T20 and 6.1% at T40. The 26.3%/24.8% figures reported elsewhere are averages of per-design maxima for the worst dataset/KPI row; the largest individual differences are 31.0%/28.1%. Section 18.3 distinguishes these statistics from the median/P90 symmetric relative changes. BPIC 2012, Sepsis, and CallCenter now also have T20/T40 comparisons at six allocations with one design seed: see Section 20. Their cross-design stability remains untested. None of these finite comparisons establishes universal convergence.
* **Morris confidence and precision:** The final corrected T20/K3 indices show at least one positive top-three group's 95% trajectory-bootstrap half-width above 25% of its `mu*` in 4/6 allocations for each ACR KPI and 6/6 for each BPIC 2017 KPI. The top-two interval-gap check is unresolved in 6/6 ACR APT and in 6/6 BPIC 2017 ACT/AWT allocations. Thus none of these six development KPI rows clears the precision screen. For BPIC 2012 the top-three-width screen is flagged in all six allocations for all KPIs; Sepsis flags all three K5 KPIs, with APT additionally having a wide top-three interval in four of six allocations. For CallCenter K3, top-two intervals overlap in all six profiles for ACT and AWT; positive top-three interval checks are wide in 12/18 ACT and 18/18 AWT comparisons. APT has 6/18 wide checks and no top-two overlap. These are conditional Morris bootstrap diagnostics, not simulation-replication or allocation uncertainty intervals; see the corrected index table and Sections 9.8–9.10, 13–15.
* **Perturbation-range robustness:** Corrected low/high range comparisons exist only for ACR and BPIC 2017. Across 108 low/medium pair comparisons, top-one agreement is 88.9% for ACT, 77.8% for APT, and 88.9% for AWT. Range robustness for BPIC 2012, Sepsis, CallCenter, BPIC 2013, and Production is **untested**; the development range findings should not be generalized to them.
* **Structural and discretization limits:** Calendar rounding and integer RN changes produce discrete realized effects rather than a common continuous physical scale. CallCenter AWT has exact zero effects for GW, TRD, and RN despite those groups being perturbed; 91.15% of its case observations have zero waiting time. BPIC 2013 AWT has a separate three-group zero tie and remains supplementary. These are response/model limitations, not missing KPI values or evidence that the factors were not changed.

#### Final per-dataset/KPI stability summary

The table is the historical common corrected T20/K3 allocation and seed summary, with extensions available at that checkpoint; it does not substitute T40 leaders for its T20 leaders. The later verified T40 findings for the last three datasets supersede the table's “not tested” trajectory entries and are reported by KPI in Section 20. Allocation screens use the predeclared thresholds: at least 12/15 pairs with the same leader, at least 12/15 sharing two or more top-three groups, and mean POA at least 13/15 (0.867). The individual-seed screen flags a KPI if leaders differ or mean POA is below 0.8. “Wide” counts allocations where a positive top-three group's 95% Morris-bootstrap half-width exceeds 25% of its `mu*`; the top-two gap count is the number of allocations where the top-two difference is no larger than the sum of their half-widths. These are descriptive precision screens, not formal tests. K3-to-K5 entries report leader/top-three continuity only; they do not imply that every part of the full replication screen (including POA and relative index changes) passed. The additional development Morris-seed/trajectory results are the final-calendar values in Section 9.5; the K8 figures are T20, Morris seed 100, allocation seed 13 only.

| Dataset / KPI | Allocation: POA/rho; same leader; top-three >=2 | K3 seed pairs: POA/rho; same leader | K3-to-K5 / K8 evidence | Morris seed / trajectory evidence | Leading group and robustness / precision and screen result |
|---|---|---|---|---|---|
| ACR / ACT | 0.822 / 0.764; 15/15; 15/15 | 0.904 / 0.895; 18/18 | Mean-response leader persists K3/K5/K8 at allocation 13 only; K8 0.955/0.961, 28/28 | T80 design leaders 1/1; T20-to-T80 leaders 2/2 | RC, stable across allocations; allocation flag (POA); seed pass; precision flag (wide 4/6; top-two gap 0/6). |
| ACR / APT | 0.902 / 0.890; 15/15; 15/15 | 0.859 / 0.816; 18/18 | Mean-response leader persists K3/K5/K8 at allocation 13 only; K8 0.843/0.792, 28/28 | T80 design leaders 1/1; T20-to-T80 leaders 2/2 | TRD, stable across allocations; allocation and seed pass; precision flag (wide 4/6; top-two gap 6/6). |
| ACR / AWT | 0.916 / 0.886; 15/15; 15/15 | 0.926 / 0.924; 18/18 | Mean-response leader persists K3/K5/K8 at allocation 13 only; K8 0.983/0.986, 28/28 | T80 design leaders 1/1; T20-to-T80 leaders 2/2 | RC, stable across allocations; allocation and seed pass; precision flag (wide 4/6; top-two gap 0/6). |
| BPIC 2017 / ACT | 0.920 / 0.897; 15/15; 15/15 | 0.993 / 0.994; 18/18 | Mean-response leader persists K3/K5/K8 at allocation 13 only; K8 1.000/1.000, 28/28 | T80 design leaders 1/1; T20-to-T80 leaders 2/2 | RC, stable across allocations; allocation and seed pass; precision flag (wide 6/6; top-two gap 6/6). |
| BPIC 2017 / APT | 0.822 / 0.752; 15/15; 15/15 | 0.874 / 0.835; 18/18 | Mean-response leader persists K3/K5/K8 at allocation 13 only; final K8 0.869/0.847, 28/28 | T80 design leaders 0/1; T20-to-T80 leaders 0/2 | TRD, stable across allocations; allocation flag (POA); seed pass; precision flag (wide 6/6; top-two gap 1/6). |
| BPIC 2017 / AWT | 0.902 / 0.897; 15/15; 15/15 | 0.926 / 0.930; 18/18 | Mean-response leader persists K3/K5/K8 at allocation 13 only; K8 0.964/0.969, 28/28 | T80 design leaders 0/1; T20-to-T80 leaders 2/2 | RC, stable across allocations; allocation and seed pass, but Morris-seed leader differs; precision flag (wide 6/6; top-two gap 6/6). |
| BPIC 2012 / ACT | 0.840 / 0.745; 15/15; 15/15 | 0.956 / 0.962; 18/18 | Allocation-aware (`C_g`) K3-to-K5 leader and exact top-three set persist; K5 individual-seed leaders 60/60 | Not tested (one Morris seed, T20) | AC, stable across allocations; allocation flag (POA); seed pass; K3/K5 Morris precision flag (wide top-three CI 6/6). |
| BPIC 2012 / APT | 0.858 / 0.787; 15/15; 15/15 | 0.837 / 0.790; 18/18 | Allocation-aware (`C_g`) leader persists, exact top-three set changes; K5 individual-seed leaders 60/60 | Not tested (one Morris seed, T20) | TRD, stable across allocations; allocation flag (POA); seed pass; K3/K5 precision flag (wide top-three CI 6/6). |
| BPIC 2012 / AWT | 0.831 / 0.752; 15/15; 15/15 | 0.941 / 0.937; 18/18 | Allocation-aware (`C_g`) K3-to-K5 leader and exact top-three set persist; K5 individual-seed leaders 60/60 | Not tested (one Morris seed, T20) | AC, stable across allocations; allocation flag (POA); seed pass; K3/K5 precision flag (wide top-three CI 6/6). |
| Sepsis / ACT | 0.942 / 0.943; 15/15; 15/15 | 0.933 / 0.927; 18/18 | Allocation-aware (`C_g`) K3-to-K5 leader and exact top-three set persist; K5 individual-seed leaders 48/60 | Not tested (one Morris seed, T20) | RC, stable across allocations; allocation and seed pass; K5 precision flag (top-two CI gap persists across six allocations). Allocation-specific exact top-three sets persist in 6/6 profiles. |
| Sepsis / APT | 0.836 / 0.752; 15/15; 15/15 | 0.778 / 0.686; 14/18 | Allocation-aware (`C_g`) K3-to-K5 leader and exact top-three set persist; K5 individual-seed leaders 52/60 | Not tested (one Morris seed, T20) | GW, allocation leader stable but POA screen flagged; seed screen flagged; K5 precision flag (top-two CI gap 6/6; wide top-three CI 4/6). Allocation-specific exact top-three sets persist in 4/6 profiles. |
| Sepsis / AWT | 0.942 / 0.943; 15/15; 15/15 | 0.933 / 0.927; 18/18 | Allocation-aware (`C_g`) K3-to-K5 leader and exact top-three set persist; K5 individual-seed leaders 48/60 | Not tested (one Morris seed, T20) | RC, stable across allocations; allocation and seed pass; K5 precision flag (top-two CI gap persists across six allocations). Allocation-specific exact top-three sets persist in 6/6 profiles. |
| CallCenter / ACT | 1.000 / 1.000; 15/15; 15/15 | 1.000 / 1.000; 18/18 | K5 not tested | Not tested (one Morris seed, T20) | AC, stable in tested allocations and seeds; allocation and seed pass; precision flag (wide top-three CI 12/18; top-two gap 6/6). |
| CallCenter / APT | 1.000 / 1.000; 15/15; 15/15 | 0.911 / 0.924; 18/18 | K5 not tested | Not tested (one Morris seed, T20) | TRD, stable in tested allocations and seeds; allocation and seed pass; precision flag (wide top-three CI 6/18; top-two gap 0/6). |
| CallCenter / AWT | Unresolved exact tie | Unresolved exact tie | K5 not tested | Not tested (one Morris seed, T20) | AC > RC > AD are the positive groups; GW = TRD = RN = 0. Full-rank stability and criteria are unresolved; wide top-three CI 18/18 and top-two gap 6/6. |

The corrected common-K3 seed comparisons for ACR/BPIC 2017 are supported by the per-seed rows in the dataset-specific allocation/replication analyses; validation-dataset comparisons come from each dataset's `analysis/*/ranking_comparisons.csv` and, for K5, its K3/K5 extension files. The corrected K8/Morris-seed/trajectory summaries are in [the final-calendar comparison table](selected/morris_kpi_robustness_comparisons.csv). Allocation and K3-seed screens do not jointly establish ranking convergence. No dataset/KPI clears every concern in this table: broad leaders are often stable, but allocation/seed flags, unresolved precision, untested design dimensions, and exact ties must remain explicit.

### 17.6 Measured computational cost

| Dataset / campaign | Completed workload | Recorded elapsed time | Attribution caveat |
|---|---|---:|---|
| ACR + BPIC 2017 | 4,535 new pairs, 13.605 million cases (2,350 ACR and 2,185 BPIC 2017); 4,533 were recovered in the timed invocation and two were smoke pairs | 22,519.656 s (about 6 h 15 min 20 s) | Combined time only; separate per-dataset wall times were not retained. |
| BPIC 2012 K3 | 1,710 verified unique pairs | Included in the 31,241.015 s (8 h 40 min 41 s) shared K3 campaign | Shared with BPIC 2013 and Production; do not attribute the full time to BPIC 2012. |
| BPIC 2012 K5 extension | 1,140 added pairs | Included in the 27,811 s (7 h 43 min 31 s) shared K5 extension | Shared with BPIC 2013 and Production; do not attribute the full time to BPIC 2012. |
| Sepsis K3 | 1,890 pairs; 5.67 million cases | 16,653.844 s (about 4 h 37 min 34 s) | Recorded campaign time. |
| Sepsis K5 extension | 1,260 added pairs; 3.78 million cases | 6,726.563 s (about 1 h 52 min 7 s) | Reused K3 outputs; only seeds 103 and 104 were added. |
| CallCenter K3 | 1,920 pairs; 5.76 million cases; zero failures | 7,522.922 s (about 2 h 5 min 23 s) | Two-worker campaign; includes full validation and KPI extraction. |

These are measured campaign times, not interchangeable per-dataset benchmarks: pair counts, deduplication, process complexity, worker utilization, and whether results were reused differ. The shared BPIC 2012/BPIC 2013/Production runtimes must remain shared totals. No full-campaign runtime is inferred for CallCenter K5 or a common K5×six-allocation design.

### 17.7 Demonstrated findings, limits, and implications

**Demonstrated by the completed runs**

1. All five selected models have a corrected common T20/K3 baseline with the same G settings, Morris seed, levels, case count, simulation seeds, and six allocation seeds. The table in Section 17.2 is therefore the appropriate directly comparable five-model ranking summary.
2. The leading groups are model- and KPI-dependent. TRD leads APT in four selected models, while GW leads Sepsis APT. RC, AC, and TRD appear among ACT/AWT leading sets depending on the process. A broad leading group is more repeatable than a complete strict ranking.
3. Allocation sensitivity exists even when the leader is unchanged. Several allocation screens fail POA/rho thresholds; stable top-one counts alone should not be presented as stable full rankings.
4. K5 helps characterize simulation response uncertainty and preserves BPIC 2012 and Sepsis allocation-aware leaders, but does not uniformly improve pairwise ranks or resolve Morris confidence/precision limitations. The CallCenter AWT tie is exact and should remain a tie.
5. Corrected medium G is a transparent study setting, not a universally optimal perturbation range. The realized scale, calendar, gateway, and resource-count changes are not physically interchangeable.

**Not demonstrated / not to be claimed**

* Morris-seed or trajectory-count convergence for BPIC 2012, Sepsis, or CallCenter; K5 for CallCenter; or K5/K8 across all six allocations for ACR/BPIC 2017.
* Range robustness outside ACR and BPIC 2017, rankings under other resource-allocation seeds or staffing strategies, or population-level allocation uncertainty.
* A universally optimal replication count, trajectory count, perturbation range, or invariant six-factor ordering. K5 precision screens remain flagged, and agreement under a finite set of seeds does not establish a general guarantee.
* Generalization from Prosimos to BIMP or from these five models to other business processes. No additional cross-simulator or dataset experiment is included here.

These qualifications limit the strength and scope of ranking claims; they do not invalidate Configuration G's verified transformations or the observed conditional effects. For the paper, report the common K3 evidence across all five, distinguish the K5 robustness results, give leading groups or close leading sets when full orders are uncertain, and retain exact ties rather than sorting residuals.

### 17.8 Recommended common settings for subsequent experiments

For **cross-dataset synthesis of the five completed evaluations**, use the shared T20/K3 baseline only; do not silently substitute K5 results for selected datasets that lack that extension. For **new, separately approved simulation evaluations**, adopt the following practical default when compute permits:

* Configuration G unchanged, medium perturbations, four levels, T20, Morris seed 100.
* 3,000 cases per configuration and simulation seed.
* K5 with simulation seeds 100–104.
* The same six prespecified allocation seeds: `1, 7, 13, 29, 53, 97`.
* Report all allocation-specific estimates, their equal-weight conditional-`mu*` mean and finite range, simulation-seed agreement, Morris intervals, and exact ties. Keep the primary emphasis on influential groups or leading sets rather than promising a stable strict order.

This recommendation uses K5 as a practical precision compromise: K3-to-K5 allocation-aware leaders persist in the completed BPIC 2012 and Sepsis comparisons, and typical response SE generally falls. It is **not** an empirically optimal setting or a stability guarantee. Full rankings, individual seed-pair agreement, and Morris precision remain imperfect; CallCenter and allocation-wide K5 for ACR/BPIC 2017 are not established. Section 20 shows that T40 can also change the apparent leader, not merely sharpen strict ranks; its value depends on the decision and uncertainty, and it cannot resolve allocation dependence or structural-zero ties. This recommendation introduces no campaign and does not authorize or start additional simulations.

### 17.9 Verified artifact locations for the selected and supplementary models

`WORK` and `REC` are defined in Section 16. The exact design/configuration, simulation/cache, processed KPI, and analysis roots below were checked to exist during this consolidation. For recovery pair caches, raw case/event diagnostics are `diagnostics/cases.parquet` and `diagnostics/events.parquet`; the processed process-KPI result is `process.parquet`. Dataset report sections and shared report/tables are identified in the final column. The full earlier inventory, including historical/superseded experiments and the Sepsis Stage 0 artifact gap, remains in Section 16.

| Dataset | Generated configurations / design | Raw simulation and processed KPI results | Sensitivity analysis, reports, tables, figures, and status |
|---|---|---|---|
| ACR | `WORK/G/morris/ACR/seed100_t80/samples`; `WORK/G/morris/ACR/seed200_t80/samples`; corrected allocation/replication plan `REC/allocation_replication_t20/plan.json` | `REC/ACR/seed100_t80/cache`; `REC/ACR/seed200_t80/cache`; `REC/allocation_replication_t20/ACR/cache` | `REC/ACR/seed100_t80/analysis`; `REC/allocation_replication_t20/analysis`; `REC/seed100_vs_seed200_t80_analysis`; `REC/perturbation_range_t20/analysis`; included compact tables in `selected/`; `WORK/ranking_stability_validation_ACR.png`; this report, Sections 9.8–10. Corrected evidence retained; pre-calendar-correction scores are historical/superseded. |
| BPIC 2017 | `WORK/G/morris/BPIC_2017/seed100_t80/samples`; `WORK/G/morris/BPIC_2017/seed200_t80/samples`; corrected allocation/replication plan `REC/allocation_replication_t20/plan.json` | `REC/BPIC_2017/seed100_t80/cache`; `REC/BPIC_2017/seed200_t80/cache`; `REC/allocation_replication_t20/BPIC_2017/cache` | `REC/BPIC_2017/seed100_t80/analysis`; `REC/seed100_vs_seed200_t80_analysis`; `REC/allocation_replication_t20/analysis`; `REC/perturbation_range_t20/analysis`; shared corrected tables and figure listed in the ACR row; this report, Sections 9.8–10. Corrected evidence retained; pre-calendar-correction scores are historical/superseded. |
| BPIC 2012 | `REC/independent_validation_t20_k3/BPIC_2012/design_t80.json`; `REC/independent_validation_t20_k3/BPIC_2012/profiles` | K3: `REC/independent_validation_t20_k3_v3/BPIC_2012/cache`; added K5 seeds: `REC/independent_validation_t20_k5_v4/BPIC_2012/cache` | K3 seed comparisons: `REC/independent_validation_t20_k3_v3/analysis/ranking_comparisons.csv`; K5/K3 comparison and precision: `REC/independent_validation_t20_k5_v4/analysis`; included supplementary summary in `supplementary/independent_validation_summary.csv`; this report, Sections 9.7, 9.9–10, and 17. Completed corrected K3/K5 evidence. |
| Sepsis | `REC/sepsis_stage1_t20_k3_20261129/Sepsis/design_t20.json`; `REC/sepsis_stage1_t20_k3_20261129/Sepsis/profiles` | K3: `REC/sepsis_stage1_t20_k3_20261129/Sepsis/cache`; added K5 seeds: `REC/sepsis_stage1_t20_k5_extension_20261130/Sepsis/cache` | K3 seed comparisons: `REC/sepsis_stage1_t20_k3_20261129/analysis/ranking_comparisons.csv`; combined K3/K5 analysis: `REC/sepsis_stage1_t20_k5_extension_20261130/analysis_k3_k5`; this report, Sections 13–14 and 17. Completed corrected K3/K5 evidence. |
| CallCenter | `REC/callcenter_configuration_g_t20_k3_20261130/plan.json`; generated JSON chunks under `REC/callcenter_configuration_g_t20_k3_20261130/CallCenter/profiles/seed_1/samples`, `seed_7/samples`, `seed_13/samples`, `seed_29/samples`, `seed_53/samples`, and `seed_97/samples` | `REC/callcenter_configuration_g_t20_k3_20261130/CallCenter/cache` | K3 seed comparisons: `REC/callcenter_configuration_g_t20_k3_20261130/analysis/ranking_comparisons.csv`; this report, Section 15 and 17; supplementary benchmark in the [CallCenter runtime and model assessment](CallCenter_runtime_and_model_assessment.md), Section 7.5. Completed T20/K3; K5 and alternate Morris designs untested. |
| BPIC 2013 and Production | Legacy validation profiles/designs: `REC/independent_validation_t20_k3/BPIC_2013` and `REC/independent_validation_t20_k3/Production` | K3: `REC/independent_validation_t20_k3_v3/BPIC_2013/cache`, `REC/independent_validation_t20_k3_v3/Production/cache`; K5: `REC/independent_validation_t20_k5_v4/BPIC_2013/cache`, `REC/independent_validation_t20_k5_v4/Production/cache` | Shared K3 analysis: `REC/independent_validation_t20_k3_v3/analysis`; K5 comparison: `REC/independent_validation_t20_k5_v4/analysis`; shared report/table paths in Section 16; this report, Sections 9.7–10. Retained as **supplementary**, not part of the selected-five ranking table. |

No artifact was regenerated to create this index. The development, independent-validation, Sepsis, CallCenter, and supplementary cache/analysis roots named above exist. Section 16 remains the detailed campaign inventory and records the known missing Sepsis Stage 0 configuration/raw/KPI artifacts; those files were not recreated or used as ranking evidence.

### 17.10 Final conclusion

The final corrected artifacts support using Configuration G's verified transformations and the observed, model-conditional effects. The main correction for this consistency review is to use the final-calendar results throughout: BPIC 2017 APT K8 individual-seed leader agreement is **28/28**, and its common K3 seed comparisons also retain the leader in **18/18** pairs across the six tested allocations. The historical 11/28 result remains only as a clearly superseded comparison; it is not evidence against the final corrected result.

Across the selected five datasets, allocation-aware leaders and leading sets are often more stable than complete six-factor orders, but allocation dependence remains for several KPIs. Simulation-seed stability is generally favorable in the common K3 runs, except for Sepsis APT and exact-zero ties; this finite evidence does not establish universal stability. Morris bootstrap precision remains a concern. Alternative Morris seeds were tested only for ACR and BPIC 2017; the other three now also have verified T20/T40 evidence in Section 20. K5 was not run for CallCenter, and allocation-wide K5/K8 was not run for ACR/BPIC 2017.

No unresolved implementation defect was identified in the final corrected sensitivity indices that would invalidate the retained results. However, the offline KPI correction reassessed authenticated saved traces rather than replaying every simulation under both KPI implementations; exact simulator-run invariance is therefore not claimed. The demonstrated conclusion is that Configuration G yields interpretable influential-group evidence under the stated models, ranges, allocations, designs, and seeds—not that it guarantees stable complete rankings, precise indices, or universal settings. Retain the corrected results, keep BPIC 2013 and Production as supplementary evidence, and report these limits explicitly. The Section 17 consolidation changed report text only; no simulations or Configuration G changes were made in that consolidation.

## 18. Offline reconciliation of Morris trajectory summaries

This audit resolves an inconsistency between the packaged combined Morris
comparison table and the saved corrected trajectory indices. It is
reproducible from the corrected KPI traces and saved designs for ACR and
BPIC 2017, Morris seeds 100 and 200, and trajectory counts T10/T20/T40/T80.
No simulations were launched and Configuration G was not modified.

### 18.1 Accounting and reconstruction

The primary estimand is the Morris analysis of each configuration's mean KPI
across simulation seeds 100, 101, and 102. For every design row, the corrected
`corrected_avg` KPI values were averaged across these simulation seeds before
Morris analysis. This is not the arithmetic mean of separate per-seed Morris
indices. The saved T80 designs are nested: T10, T20, and T40 use their first
70, 140, and 280 rows (7 rows per trajectory), while T80 uses all 560 rows.
T10 statistics were reconstructed from corrected traces because no separate
T10 statistics file was retained.

The 216 saved T20/T40/T80 mean-KPI group-index rows reproduce from the traces;
maximum absolute differences were `5.46e-12` for `mu*` and `1.25e-12` for its
uncertainty half-width, with matching ranks. The alternative calculation
that averages per-replication Morris statistics also reproduces its 216 saved
index rows, but it does not explain the inconsistent combined comparison
fields.

### 18.2 Combined-table discrepancy and correction

The packaged
[`selected/morris_kpi_robustness_comparisons.csv`](selected/morris_kpi_robustness_comparisons.csv)
contains 624 rows, including 72 trajectory-comparison rows. Of those rows,
80 corrected comparison fields disagree with comparisons reconstructed from
the corrected mean-KPI indices: 42 fields occur in comparisons including T10,
and 38 occur in T20/T40/T80-only comparisons. The mismatches affect pairwise
ordering agreement (20 fields), Spearman correlation (20), top-three overlap
(6), left/right leader fields (13/14), and top-one agreement (7). Comparable
pair counts have no mismatches.

The original packaged table was left unchanged. The
[`reconciliation copy`](reconciliation/trajectory_summary_reconciliation/morris_kpi_robustness_comparisons_reconciled.csv)
reconciles only those corrected trajectory-comparison fields; all historical
fields and non-trajectory rows are preserved. The saved
`convergence_against_T80.csv`, `trajectory_convergence_summary.csv`,
`cross_design_ranking_by_trajectory_count.csv`, and
`cross_design_agreement_summary.csv` each validate with zero mismatches for
the mean-KPI estimand. Corrected allocation, perturbation-range, and
replication summaries also validate with zero mismatches (90, 108, and 18
rows). The current-implementation 3,000-case summaries validate across 1,440
group-index and 240 ranking rows, with maximum absolute score difference
`7.45e-9` and no rank differences.

The demonstrated root cause is an artifact-level inconsistency in the
packaged combined comparison table, not a mismatch in the reconstructed
corrected indices or the four saved convergence summaries. The exact
table-producing code and T10 statistics were not retained, so the specific
join, stale-input, or coding mechanism cannot be established. The tested
per-replication-index averaging alternative also fails to reproduce the
packaged comparison fields. These are limits on attributing the reporting
error, not evidence that the underlying simulations or corrected indices are
wrong.

### 18.3 Interpretation of trajectory stability

Against the finite T80 reference, T10/T20/T40 leader matches are 10/12,
10/12, and 11/12; exact top-three matches are 10/12 at each count; exact
full-ranking matches are 8/12, 7/12, and 7/12. Median relative `mu*` changes
are 11.8%, 6.5%, and 3.0%, respectively, while P90 changes are 23.9%, 16.0%,
and 14.2%. The corresponding strict pairwise order agreements are 96.1%,
95.6%, and 95.6%. At T80 the comparison is self-referential, so its 100%
agreement is not independent evidence of convergence. The reconciliation
report provides a consolidated per-count table with the four retained
tolerance-aware agreements and leading-tier Jaccard values as a descriptive
decision-stability measure, alongside numerical change, leader, top-three,
and full-ranking agreement.

Changing the Morris design seed is a distinct source of variation from
increasing trajectory count. At T80, the two designs have median/P90 relative
index differences of 7.8%/26.6%; leaders match in 4/6 dataset-KPI comparisons,
exact top-three sets in 5/6, and full rankings in 4/6. Detailed thresholds,
importance tiers, dataset/KPI rows, and hashes are in the linked offline audit
report and its CSV/JSON outputs. Evidence covers ACR and BPIC 2017 only and
does not establish convergence beyond T80 or generalize to other datasets.

The relative-change summaries above use the symmetric normalization
`|mu*_T - mu*_T80| / max(|mu*_T|, |mu*_T80|)` and pool the 72 group/design
comparisons at each trajectory count. Their medians/P90s are therefore
different estimands from the directional relative-error mean used in
Sections 9.6 and 17.5. With directional error
`|mu*_T - mu*_T80| / |mu*_T80|`, the mean across all 72 comparisons is 8.1%
at T20 and 6.1% at T40. The maximum individual directional errors are 31.0%
at T20 (ACR APT, seed 100, Resource Calendars) and 28.1% at T40 (BPIC 2017
AWT, seed 200, Resource Calendars). The 26.3% and 24.8% figures are instead
the largest dataset/KPI averages of the two seed-specific maxima across the
six groups; they are averages of per-design maxima, not maxima over
individual comparisons.

### 18.4 Reproducibility limitations

The original 624-row combined comparison table is preserved unchanged; use
the reconciled copy for corrected trajectory comparisons. The historical
producer code for the inconsistent comparison fields was not retained, so
the exact cause cannot be attributed. T10 statistics were reconstructed from
corrected traces and nested T80 designs because no separate T10 statistics
file was retained. The corrected trajectory evidence covers only ACR and
BPIC 2017, two Morris seeds, and prefixes through T80; it does not establish
convergence beyond those designs or generalize to other datasets.

Raw simulation outputs and generated configurations are external to this
package. In particular, Sepsis Stage 0 configuration, raw case/event, and
separate KPI artifacts were not found in the inspected roots; its documented
execution and baseline figures cannot be independently recomputed from this
package. These limitations do not affect the reconstructed T20/T40/T80
trajectory indices and comparisons listed above. No simulations were
launched and Configuration G was not modified for this reconciliation or
report correction.

## 19. T40 extension preparation error and recovery

**Status: the requested recovery audit is complete, but subsequent T40
preflight stopped on a validation-script error; simulations remain paused
and the extension has not been completed or analyzed.** The approved
T20-to-T40 extension for BPIC 2012, Sepsis and CallCenter used medium G,
four Morris levels, Morris seed 100, simulation seeds 100–102, 3,000 cases
and six allocation profiles. Earlier statements in this report that no
such extension had been launched describe the status at their original dates.

### 19.1 Preparation error

During preparation, the four archived BPIC 2012 parameter-extraction modules
were inadvertently placed first on the import path for **all** datasets.
The archived calendar builder uses hourly slots, whereas Sepsis requires
20-minute slots under the corrected model-specific extraction. The first
ten Sepsis simulation attempts failed during simulator initialization
because a generated resource calendar was empty. No Sepsis extension pair
completed, and the original runner did not reach CallCenter. BPIC 2012
produced 1,905 cached extension pairs. Their verification is reported below;
they are not yet sensitivity-analysis results.

Using the current extractor, all 840 saved Sepsis T20 configurations across
the six allocation profiles reproduced their canonical and ordered hashes,
and their Morris design matched the saved 140 rows. For the failed Sepsis
T40 sample, the current extractor produced a nonempty calendar; this
configuration has not yet been simulated.

### 19.2 CallCenter prefix comparison

The saved T20 Morris design matched all 140 regenerated design rows. All
840 saved profile configurations passed their source-plan hash checks. A
regeneration using five-row batches reproduced both hashes for 672 of them;
the remaining 168 were the last row in each five-row batch, across all six
allocation profiles. A recursive field-by-field comparison of **every**
one of these 168 configurations found:

- 1,764 changed fields, all gateway branch probabilities; no structural,
  ordering, type, or other parameter differences.
- Maximum absolute probability difference `1.1102230246251565e-16`.
- 28 distinct branches at two gateways: `node_d5645e73-5b34-4e8c-a1db-e699aabfad0f`
  (18 branches, 1,404 field changes) and
  `node_5174c718-6853-4b79-b7bc-7535d3cb0565` (10 branches, 360 field changes).
  The [complete comparison](reconciliation/t40_recovery_audit/audit_t40_callcenter_diff_result.json)
  identifies every affected path and its original and regenerated value.
- All 3,024 gateway vectors in the original and regenerated mismatched
  configurations had finite probabilities in `[0, 1]` and sums within
  `1e-12` of one. The largest observed absolute sum error was
  `2.220446049250313e-16`.

The original preparation converted 140 rows together. In a separate
gateway-only test, 140-row conversion exactly reproduced all 53 gateway
probabilities for all 140 saved rows of allocation 1; five-row conversion
produced 294 differing values over 28 rows. ILR inputs were identical, but
the ILR-to-CLR matrix multiplication produced different floating-point
results for those rows; the largest intermediate difference was
`6.661338147750939e-16`. The result depends on the array shape used by
the numerical operation, not on a different Morris sample. The specific
low-level numerical-library kernel was not identified.

All 1,764 differences across the six profiles were reconciled exactly
with the full-versus-five-row gateway calculation. Combining the 140-row
gateway values with bounded conversion of other groups reproduced the
complete canonical and ordered hashes for two formerly mismatched
configurations (allocation 1/sample 4 and allocation 97/sample 139).
The field-level reconciliation establishes how the saved values can be
reproduced for the other mismatches, but complete combined configurations
were not independently rehashed for all 168. Exact floating-point
reproduction across different numerical environments is not guaranteed.

### 19.3 BPIC 2012 cached extension pairs

All **1,905 of 1,905** planned pairs passed manifest/input and stored-file
checks, including configuration and BPMN identities. Independent
reconstruction from saved events and resource calendars covered
5,715,000 cases and 44,728,923 event rows. The six reconstructed case KPIs
matched the saved case values exactly. Recomputed process averages, totals,
minima and maxima passed the existing numerical checks; the largest
absolute average difference was `6.548361852765083e-11` seconds.

The audit resumed from the preserved 1,480-pair checkpoint and checked the
remaining 425 pairs in immutable plan order. The earlier checkpoint
records aggregate counts and errors, not an individual list of all 1,480
pairs; the combined coverage therefore relies on that recorded checkpoint
and the unchanged ordered plan. The
[checkpoint](reconciliation/t40_recovery_audit/audit_t40_bpic2012_result.json)
and [completed result](reconciliation/t40_recovery_audit/audit_t40_bpic2012_resumed_result.json)
are preserved separately.

### 19.4 Reuse recommendation and remaining conditions

The original authenticated T20 configurations and their matching cached
results are preferable to substituting regenerated configurations:
the earlier audit checked all 5,520 unique T20 cache pairs and reconciled
their stored KPI aggregates, and the CallCenter discrepancy is a verified
regeneration artifact. The 1,905 BPIC 2012 T40 pairs are suitable candidates
for reuse under their **original exact configuration hashes**, supported by
the completed cache and independent KPI checks. A tiny probability change
does not justify relabelling a cache entry with a different hash or claiming
bit-for-bit identical simulated paths; in principle, a random draw near a
branch boundary could produce a different trajectory.

This audit does **not** by itself establish readiness to resume simulations.
Before seeking approval to proceed, validate every retained or regenerated
T40 configuration against the intended design and dataset-appropriate
extractor, including all BPIC 2012 configurations affected by the archived
extractor; preserve original cache identities and failed-attempt evidence;
recheck resources and disk space; and complete separately authorized Sepsis
and CallCenter smoke tests. The saved source plans, generated configurations,
and raw simulation traces remain external to the package. The
[audit evidence and scripts](reconciliation/t40_recovery_audit/) require
those original inputs and the historical repository environment for
re-execution. No new simulations were launched during this audit, and no
sensitivity result from the unfinished extension is claimed.

### 19.5 Recovery preflight stopped on a deduplicated configuration

On 3 December, a new preflight confirmed the approved settings and all
280 Morris design rows for each of the three datasets; each saved T20
prefix matched its first 140 rows. It authenticated all 840 original T20
configuration occurrences per dataset against their source plans. Using
the original 140-row gateway conversion, BPIC 2012 and CallCenter sample
140 and sample 144 reproduced their saved T40 canonical and ordered
hashes. The corresponding Sepsis samples differed in arrival and resource
calendars, consistent with the previously identified extractor problem;
those historical configurations have not been accepted for simulation.
The [pilot record](reconciliation/t40_recovery_audit/preflight_t40_recovery_pilot_result.json)
contains the sample-level comparisons.

The full T40 validation then stopped after 154 BPIC 2012 occurrences:
all 140 in allocation profile 1 and samples 140–153 in profile 7. For
profile 7/sample 154, the validation script incorrectly attempted to read
the occurrence directly from that profile's chunk and raised `KeyError`.
The original plan deduplicates configurations between profiles, so that
occurrence refers to profile 1/sample 154 instead. The referenced source
chunk and its configuration passed the plan's chunk, canonical and ordered
hash checks. This is a validation-script lookup error, not evidence that
the saved configuration or cache is corrupt.

At that checkpoint, the remaining T40 configurations had not been validated;
no new simulation or smoke test had been started. The recovery was stopped.
A subsequent attempt had to resolve each occurrence through the plan's
configuration-hash-to-source mapping and verify both hashes, without
changing the original chunks or cache identities. The
[preflight record](reconciliation/t40_recovery_audit/preflight_20261203.json)
preserves the counts and failure details.

### 19.6 Deduplicated-reference correction and audit

The recovery scripts now resolve an occurrence through its allocation and
sample reference, canonical configuration hash, and recorded source chunk
and sample ID. The source configuration must match both its canonical and
ordered hashes. Cache verification uses the recorded source sample ID;
analysis then relabels the verified process frame to the occurrence sample
ID. This matters when deduplication shares a configuration across profiles
or sample IDs.

The complete [reference audit](reconciliation/t40_recovery_audit/audit_t40_occurrences_result.json)
passed for all 5,040 original occurrences: 840 in each T20 and T40
dataset/design combination. All recorded unique sources and source chunks
were authenticated. Cross-profile references numbered 270 and 205 for
BPIC 2012, 210 and 150 for Sepsis, and 200 and 180 for CallCenter, for T20
and T40 respectively. No historical reference used a different source
sample ID, although a synthetic test exercised that case.

Representative tests covered direct and deduplicated T40 configurations
in all three datasets, including the BPIC 2012 occurrence that stopped the
earlier preflight. BPIC 2012 and CallCenter regenerated canonical and
ordered hashes matched the original records; the two Sepsis examples
changed only in arrival or resource calendars and passed the simulator
parameter parser. Eight existing T20 or BPIC 2012 T40 cache references
passed source-identity and process-frame checks. The final-verification
helper was also tested against those caches and rejected a deliberately
incorrect KPI aggregate. The [validation results](reconciliation/t40_recovery_audit/test_t40_recovery_validation_result.json),
[cache-reference results](reconciliation/t40_recovery_audit/test_t40_cache_references_result.json),
and [scripts](reconciliation/t40_recovery_audit/) preserve the evidence.

These are preflight checks, not completed T40 simulation results. They do
not replace full configuration validation, the separate smoke tests, or
verification of the completed campaign. Re-execution still requires the
external original configurations, caches, plans, and historical environment.

### 19.7 Full recovery configuration preflight

The corrected [full preflight](reconciliation/t40_recovery_audit/preflight_v2_20261203.json)
subsequently passed all 840 T40 configuration occurrences for each dataset.
It rechecked the original T20 and T40 designs and their prefixes, preserved
the BPIC 2012 and CallCenter configuration identities, regenerated Sepsis
with its dataset-appropriate extractor, and validated the configurations
and simulator parser. The [recovery plan](reconciliation/t40_recovery_audit/recovery_plan_v2_20261203.json)
records 635 unique BPIC 2012, 690 Sepsis, and 660 CallCenter T40 suffix
configurations, requiring respectively 1,905, 2,070, and 1,980 simulation
pairs. The 1,905 independently audited BPIC 2012 pairs are to be reused.
No T40 outcome is claimed by this preflight; separate smoke tests and
verification of the remaining campaign are still required.

The separate [Sepsis](reconciliation/t40_recovery_audit/smoke_Sepsis.json)
and [CallCenter](reconciliation/t40_recovery_audit/smoke_CallCenter.json)
smoke tests then passed. Each completed 3,000 cases; independent
event-based reconstruction matched all six per-case KPIs exactly and
the process aggregates were checked. Their verified outputs are reused
by the approved campaign. The campaign was resumed after these tests;
at that checkpoint, completion and T40 sensitivity results remained
subject to verification. The subsequent completed results are in Section 20.

## 20. Completed Experiment 3: T20-to-T40 trajectory stability

### 20.1 Scope, recovery, and verification

The approved extension for BPIC 2012, Sepsis, and CallCenter is complete.
It retained medium Configuration G, four Morris levels, design seed 100,
3,000 cases, simulation seeds 100–102, and allocation seeds 1, 7, 13, 29,
53, and 97. T20 uses the original first 140 rows of the nested 280-row T40
design. No additional Morris design seed or T80 was run for these models.

The recovery reused the 1,905 authenticated BPIC 2012 suffix pairs and the
two separately verified Sepsis/CallCenter smoke pairs, and completed 4,048
additional pairs. Including the two smoke tests, 4,050 new suffix pairs
were produced: 2,070 for Sepsis and 1,980 for CallCenter. Original T20
configurations, hashes, design prefixes, and matching caches were preserved.

Final verification passed all 15,120 occurrence-seed slots: 5,040 per
dataset. Deduplication leaves 3,615 unique verified BPIC 2012 pairs, 3,960
Sepsis pairs, and 3,900 CallCenter pairs, or 11,475 unique pairs in total.
The verification checks cache identities and files, reconciles process
aggregates against the stored case values for all six KPIs, and verifies
the complete mean-response grids. It does not independently reconstruct
every case from events: that stronger reconstruction covered all 1,905
BPIC 2012 suffix pairs and the two smoke tests (Sections 19.3 and 19.7).
Source sample IDs are resolved before process frames are mapped to
occurrence IDs.

The Morris estimand is the index of the **per-configuration mean KPI**
across the three simulation seeds, not the mean of per-seed indices.
Analysis uses 100 trajectory-bootstrap resamples, 95% confidence, and
analysis seed 100. All 162 dataset/allocation/KPI/field T20 reconciliation
checks passed against the previously packaged corrected K3 results: maximum
absolute differences were `7.45e-9` for `mu*`, `4.66e-10` for its bootstrap
half-width, and zero for rank. A separate elementary-effect reconstruction
from the saved designs and mean responses reproduced all 648 T20/T40 `mu*`
values, with maximum absolute difference `3.73e-8`; an independent
ranking/tie check also passed all 54 comparisons.

The [verified compact evidence](reconciliation/t40_trajectory_verified/)
contains design matrices, response grids, all group indices and bootstrap
half-widths, comparisons, reversals, reconciliation and verification
metadata, and the independent offline audit. Run the latter with
`python audit_t40_analysis_independent.py` from that directory. The original
analysis script is retained for provenance but needs the external recovery
plans, caches, helper scripts, and historical environment to rerun; raw
traces and complete configurations are not included in this compact
evidence. The local package manifest hashes the included files.

### 20.2 Comparisons by dataset and KPI

For each row, counts are out of six allocation profiles. The leading-tier
proxy includes every group within 10% of the largest `mu*` at that endpoint;
its threshold is descriptive, not a significance test or a universal
decision cutoff. “Top three” includes exact ties at rank three. “Full”
requires the complete tie-aware ranking to match.

| Dataset / KPI | Same leader | Same top-three set | Same full rank | Same 10% leading tier | Median / P90 relative `mu*` change |
|---|---:|---:|---:|---:|---:|
| BPIC 2012 / ACT | 6/6 | 5/6 | 4/6 | 6/6 | 5.84% / 22.29% |
| BPIC 2012 / APT | 6/6 | 5/6 | 2/6 | 5/6 | 3.22% / 10.00% |
| BPIC 2012 / AWT | 6/6 | 6/6 | 4/6 | 6/6 | 10.69% / 20.32% |
| Sepsis / ACT | 6/6 | 6/6 | 3/6 | 1/6 | 2.61% / 9.01% |
| Sepsis / APT | 6/6 | 4/6 | 0/6 | 6/6 | 6.68% / 15.17% |
| Sepsis / AWT | 6/6 | 6/6 | 3/6 | 1/6 | 2.61% / 9.01% |
| CallCenter / ACT | 0/6 | 6/6 | 0/6 | 0/6 | 1.81% / 25.26% |
| CallCenter / APT | 6/6 | 6/6 | 0/6 | 6/6 | 13.82% / 28.53% |
| CallCenter / AWT | 0/6 | 6/6 | 0/6 | 0/6 | 23.55% / 25.81% |

Relative change is `abs(T40 - T20) / max(abs(T20), abs(T40))`, calculated
over positive-at-either-end group/profile values within each row; exact
zero-at-both-end values are excluded. P90 is the linearly interpolated
90th percentile. The six allocation profiles are conditional scenarios,
not independent Morris designs or a population sample. CallCenter's
reported indices are identical across the six profiles for the examples
below; six matching or changing observations there do not constitute six
independent replications of the trajectory experiment.

Across all 54 comparisons, the leader matches in 42, the top-three set in
50, and the full rank in 16. Of 792 strictly ordered pairs, 46 reverse; 19
of these are within 10% relative separation **at both** T20 and T40. Thus
27 are not near-equivalent by that particular rule. The 18 excluded
CallCenter AWT pairs are the three pairwise ties among GW, TRD, and RN
across six profiles; their effects are exactly zero, not arbitrary ranks.
Threshold choice matters: exact 10% leading tiers match in 31/54 comparisons,
versus 42/54, 41/54, and 49/54 at 1%, 5%, and 20%. Tiers identify
candidates for attention, not beneficial directions or feasible changes.

### 20.3 Numerical examples and uncertainty

The following are allocation seed 13 values in seconds, shown as `mu* ±`
the 95% conditional trajectory-bootstrap half-width. They are illustrative
of the actual indices, not pooled across allocations; all six group scores
for every profile are available in the evidence table.

| Dataset / KPI | T20 first and second | T40 first and second |
|---|---|---|
| BPIC 2012 / ACT | AC 2,961.13 ± 841.36; RC 1,556.85 ± 845.67 | AC 2,565.47 ± 643.60; RC 1,977.93 ± 608.75 |
| BPIC 2012 / APT | TRD 400.19 ± 33.36; GW 312.83 ± 92.82 | TRD 389.14 ± 19.15; GW 328.75 ± 69.56 |
| BPIC 2012 / AWT | AC 3,086.29 ± 881.48; RC 1,757.84 ± 866.77 | AC 2,680.26 ± 672.66; RC 2,179.90 ± 626.04 |
| Sepsis / ACT | RC 65,915,288.54 ± 4,707,671.65; TRD 59,819,774.81 ± 4,864,455.93 | RC 65,550,821.13 ± 3,366,020.33; RN 60,066,950.38 ± 3,523,170.10 |
| Sepsis / APT | GW 194,526.71 ± 12,772.33; TRD 182,821.20 ± 7,162.15 | GW 195,400.13 ± 8,542.01; TRD 180,168.29 ± 5,998.88 |
| Sepsis / AWT | RC 66,045,542.84 ± 4,709,061.76; TRD 59,769,202.21 ± 4,865,559.20 | RC 65,683,175.93 ± 3,366,434.61; RN 60,077,293.38 ± 3,523,769.74 |
| CallCenter / ACT | AC 543.28 ± 153.00; RC 452.00 ± 186.26 | RC 448.22 ± 136.78; AC 415.48 ± 125.62 |
| CallCenter / APT | TRD 66.03 ± 3.52; GW 8.49 ± 2.40 | TRD 66.29 ± 2.57; GW 8.33 ± 2.09 |
| CallCenter / AWT | AC 542.49 ± 152.97; RC 451.67 ± 185.80 | RC 446.96 ± 136.24; AC 414.72 ± 125.40 |

For CallCenter ACT, the AC–RC relative separation is 16.8% at T20 and
7.3% at T40; for AWT it is 16.7% and 7.2%. Therefore these are not
classified as near-equivalent by the 10%-at-both-endpoints rule, although
the T40 scores are close and their intervals overlap. It would be misleading
either to dismiss the T20 reversal as only an exact tie or to claim the T40
leader is decisively established. The unchanged top-three sets still
support examining both calendars.

Sepsis ACT/AWT retain their leader and top-three set, but the 10% tier
changes in five profiles: this illustrates that tier boundaries can move
even when the top three do not. Sepsis APT changes its third-ranked group
in profiles 13 and 29; BPIC 2012 ACT and APT each change top-three
membership in one profile. These changes do not all result from tiny gaps;
the complete pairwise separations are recorded in the reversal table.

Across positive T20 bootstrap half-widths, median T40/T20 ratios by
dataset/KPI range from 0.709 to 0.861; two of 294 comparable individual
half-widths increase, both for Sepsis APT. The T40 top-two interval-gap
screen remains unresolved in 6/6 BPIC 2012 profiles for each KPI; in
3/6, 4/6, and 3/6 Sepsis profiles for ACT, APT, and AWT; and in 6/6,
0/6, and 6/6 CallCenter profiles, respectively. A positive top-three
half-width exceeds 25% of `mu*` in 6/6, 0/6, 6/6 BPIC 2012 profiles;
0/6 for all Sepsis KPIs; and 6/6 for all CallCenter KPIs.
These are descriptive screens based on marginal conditional bootstrap
intervals with only 100 resamples, not tests of pairwise differences.
They exclude simulation-seed, allocation-population, and independent
Morris-design uncertainty.

### 20.4 Cost, interpretation, and five-dataset guidance

The resumed recovery campaign took 53,050.796 seconds (about 14 h 44 min),
including reuse/validation work and 4,048 new pairs, but excluding the
separate smoke tests and preflight. The smoke tests took 66.985 seconds
for Sepsis and 23.532 seconds for CallCenter. Final verification took
417.187 seconds; the full configuration preflight took 10,939.86 seconds
and the occurrence-reference audit 2,237.4 seconds. The earlier failed
extension invocation took 9,910.75 seconds, including BPIC work and
failed Sepsis attempts; its whole duration cannot be attributed to BPIC
2012. These are recovery-specific wall times with different scopes and
must not be treated as clean per-model benchmarks. The original 1,905
BPIC suffix pairs and original T20 work had already incurred simulation
cost; neither is free in a from-scratch comparison.

At K3, the nominal T20-to-T40 suffix adds 2,520 configuration-seed
occurrences per dataset before deduplication, the same nominal count as
the T20 prefix. Actual suffix unique-pair counts are 1,905, 2,070, and
1,980. Doubling T improves conditional precision in these observed runs
and can reveal a changed leader, but the resulting T40 estimates are
finite references, not proof of convergence or of the best downstream
intervention.

Together with Section 18's corrected ACR/BPIC 2017 analysis, the evidence
supports using leading groups or sets rather than demanding perfect
six-group ordering. In those two models, T20 versus T80 matched 10/12
leaders and 10/12 top-three sets across two design seeds; T40 versus T80
matched 11/12 leaders and 10/12 top-three sets. Their two-design, mainly
allocation-13 T80 coverage differs from the present three datasets' one
design and six allocations, so counts are not interchangeable. In
particular, BPIC 2017 shows design-seed-dependent leading groups, while
CallCenter shows the T20/T40 calendar reversal above.

For practical screening, T20/K3 remains a comparable starting point, not
an established optimum; inspect relative scores, uncertainty and ties
before assigning a single priority. T40 may be worthwhile when a leading
choice matters or indices remain uncertain, balanced against its extra
cost. K5 evidence is separately incomplete, and T40 cannot settle
allocation or design-seed dependence. No T80 or new seed is recommended
automatically. The approved retrospective adaptive T/K evaluation may
now be considered separately; it has not been conducted here, and no
additional simulation has been launched.
