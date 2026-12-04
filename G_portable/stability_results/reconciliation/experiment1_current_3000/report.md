# Final offline reconciliation: prior Configuration G correction vs current 3,000-case outputs

## Result

All 840 matched ACR and BPIC 2017 simulation pairs agree exactly, case by case, between the prior final-calendar offline reconstruction and the current-implementation 3,000-case outputs for ACT, APT, and AWT. This is equality of the saved case-level float vectors, not only agreement of process means. There are 1,260,000 case values per KPI per dataset and zero differing values. No simulations were launched.

| Dataset | KPI | Matched pairs | Case values compared | Exact pair vectors | Values differing by >1.1e-6 s | Maximum absolute case difference (s) |
|---|---:|---:|---:|---:|---:|---:|
| ACR | ACT | 420 | 1,260,000 | 420 | 0 | 0 |
| ACR | APT | 420 | 1,260,000 | 420 | 0 | 0 |
| ACR | AWT | 420 | 1,260,000 | 420 | 0 | 0 |
| BPIC_2017 | ACT | 420 | 1,260,000 | 420 | 0 | 0 |
| BPIC_2017 | APT | 420 | 1,260,000 | 420 | 0 | 0 |
| BPIC_2017 | AWT | 420 | 1,260,000 | 420 | 0 | 0 |

## Method and validation

The 840 pairs comprise 140 configurations and simulation seeds 100, 101, and 102 per dataset, all at 3,000 cases. For each pair, the historical event and case sidecars were reprocessed using the same sequential calendar-intersection reconstruction code pinned by the completed offline-audit plan. The reconstruction reproduced the saved historical KPI sidecar exactly; the corrected case-level vectors then matched the current-run vectors exactly. Configuration hashes, seeds, case counts, pair manifests, event/case artifact hashes, event-trace identity, and case identity/order were checked. The reconstruction code SHA-256 is `ac245b546752010e8008c8acbdea88831466d16e4f27dd7bb8af0981df42d81a`.

| Dataset | KPI | Mean historical-to-corrected change across pairs (s) | Maximum historical reconstruction error (s) |
|---|---|---:|---:|
| ACR | ACT | -642.729580155 | 0 |
| ACR | APT | -642.729580155 | 0 |
| ACR | AWT | 0 | 0 |
| BPIC_2017 | ACT | -1623.131341655 | 0 |
| BPIC_2017 | APT | -1623.131341655 | 0 |
| BPIC_2017 | AWT | 0 | 0 |

The shifts are the previously documented KPI-accounting correction: ACT and APT changed together while AWT did not. This comparison confirms that the corrected, not historical, values are exactly those produced by the current implementation for this shared subset.

## Morris sensitivity-index check

For the shared `allocation:seed_1` T20/K3 profiles, corrected offline `mu*` values were compared with current Experiment 1 indices for all six groups, three KPIs, the three-seed mean, and each individual seed. All 144 comparisons have matching corrected/current ranks; maximum absolute `mu*` differences are floating-point noise. This confirms corrected-index agreement for this shared subset, not a fresh execution of every historical campaign.

| Dataset | Estimand | Index rows | Max abs corrected-current `mu*` difference | Rank mismatches | Historical magnitudes changed | Historical rank entries moved | Historical-to-corrected leader changes |
|---|---|---:|---:|---:|---:|---:|---:|
| ACR | Three-seed mean | 18 | 4.32e-11 | 0 | 12 | 2 | 0/3 KPI leaders |
| ACR | Individual seeds | 54 | 5.33e-11 | 0 | 36 | 9 | 0/9 seed-KPI leaders |
| BPIC_2017 | Three-seed mean | 18 | 4.69e-12 | 0 | 12 | 5 | 0/3 KPI leaders |
| BPIC_2017 | Individual seeds | 54 | 1.07e-11 | 0 | 36 | 13 | 1/9 seed-KPI leaders |

The one individual-seed leader change is BPIC 2017 APT at simulation seed 101: historical `Arrival Calendar`, corrected/current `Tasks and Resources Distributions`. All three mean-response leaders remain unchanged. Thus corrected/current agreement supports the corrected aggregate findings, but it does not mean every historical detailed score or ranking was unchanged.

## Historical files retained in the standalone package

The packaged ACR and BPIC 2017 per-profile `morris_statistics.csv` files for the allocation/replication and perturbation-range T20 campaigns were checked against the offline audit's historical side. The 1,548 allocation rows and 1,872 range rows match historical `mu*` values and ranks (maximum `mu*` residuals below 9e-11). The accompanying 3,240 `mu_star_comparisons.csv` rows reproduce comparisons from those historical scores within floating-point serialization precision, and all 540 `ranking_comparisons.csv` rows retain the historical full-ranking strings. These are preserved historical artifacts, not corrected per-profile results. In the audit's corrected values, 1,032/1,548 allocation `mu*` values and 1,248/1,872 range `mu*` values change; 322 and 432 rank entries, respectively, move. Across both campaigns, 2,280/3,420 `mu*` magnitudes and 754/3,420 rank entries change. AWT `mu*` values are unchanged. Other copied KPI-derived campaign outputs have not been replaced by corrected per-profile outputs; use them only when their historical status is appropriate. Corrected aggregates and report-level conclusions remain separately available.

## Implications and scope

For the matched ACR/BPIC 2017 T20, three-seed, 3,000-case configurations, the prior corrected KPI inputs and Morris indices agree with current-implementation values. The corrected report-level stability findings for this subset therefore need no revision. The offline audit remains the basis for corrected results outside this matched subset; this reconciliation does not rerun every allocation, replication, trajectory, or perturbation-range campaign. It confirms corrected KPI equivalence, not recovery of the unavailable historical source revision.

No Configuration G code or simulation outputs were modified. The source audit and current-run traces remain in their separately archived recovery roots; the summary tables in this folder are the derived comparison artifacts.
