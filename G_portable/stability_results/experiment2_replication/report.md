# Experiment 2: Replication Requirements for Configuration G

**Status:** completed using existing corrected simulation outputs only. No
simulations were launched, and Configuration G was not modified.

**Top-three calculation correction:** A defect in the earlier top-three helper
counted only groups tied at rank 3, instead of all groups ranked 1–3. The
helper was corrected and the saved offline summaries and this report were
regenerated. The prior top-three percentages and conclusions are superseded;
leader agreement, full-ranking agreement, KPI precision, and `mu*` values were
not affected.

**Scope of the correction:** A workspace search found this helper and all its
callers only in the Experiment 2 offline analysis script
([`analyze_replication_subset_stability.py`](./analyze_replication_subset_stability.py)).
No earlier Experiment 1, allocation, case-count, Morris-seed robustness,
trajectory, range, or Sobol result used this helper, so the specific defect
did not propagate to those stored results and they were not recalculated.
Some earlier scripts use independent fixed-three overlap calculations such as
`order[:3]` (for example, `analyze_configuration_g_case_count.py` and
`analyze_configuration_g_morris_seed_robustness.py`, which are not included
in this standalone package).
Those calculations have different tie semantics; this correction does not
reclassify them under Experiment 2's tie-aware definition.

## Executive findings

- More simulation seeds usually reduced the discrepancy in configuration-level
  KPI responses and Morris index magnitudes, but the improvement was not
  uniformly monotonic or equivalent across datasets and KPIs.
- The leading group was highly persistent in most comparisons: the median
  leading-group agreement across profiles was 100% for every dataset/KPI except
  Sepsis ACT/AWT at K1 (90%). However, the minimum profile-level Sepsis
  agreement was 80% for ACT/AWT at K1 and 70% for APT at K2.
- A stable leader did not establish a stable full ranking, but top-three
  membership gives a more decision-relevant distinction. Sepsis APT's median
  full-ranking agreement was 0%, 15%, and 20% at K1/K2/K3, with median
  top-three agreement of only 40%/45%/55%. BPIC 2017 APT had only 9% median
  full-ranking agreement at K3/K5, but 100% median top-three agreement; all
  56 subsets at each of those K values retained the same top-three set.
- CallCenter AWT is a special case: its full ranking is not comparable because
  Gateways, Tasks and Resources Distributions, and Resource Numbers have
  exactly zero effects. The leading positive groups can be compared, but no
  strict ordering among those three zero-effect groups is justified.
- These results do not support a universal replication count. They support
  objective-specific guidance: check KPI precision, leading-group agreement,
  top-three membership, full ordering, and index magnitudes separately.

## Scope, data, and comparison method

Each included run simulated 3,000 cases for one of 140 Morris configurations.
The analysis used the same six fixed allocation profiles, 20 Morris
trajectories, four Morris levels, and six Configuration G groups as the saved
campaigns. Allocation profiles were analyzed separately; allocation changes
were not counted as simulation replications.

The inputs were the corrected saved results. ACR and BPIC 2017 use the
final-calendar corrected offline reconstructions. BPIC 2012, Sepsis, and
CallCenter use their corrected saved process KPI outputs. The input mapping
file records each dataset, allocation, sample, simulation seed, configuration
hash, source, pair path, and available pair/process hashes.

| Dataset | Available seed coverage across the six profiles | Non-reference comparisons | Maximum available K that is reference-only |
|---|---|---|---|
| ACR | Seeds 100–102 in five profiles; 100–107 in allocation 13 | K1/K2 in six profiles; K3/K5 in allocation 13 only (56 subsets each) | K8 in allocation 13; K3 is also reference-only in the other five profiles |
| BPIC 2017 | Seeds 100–102 in five profiles; 100–107 in allocation 13 | K1/K2 in six profiles; K3/K5 in allocation 13 only (56 subsets each) | K8 in allocation 13; K3 is also reference-only in the other five profiles |
| BPIC 2012 | Seeds 100–104 in all six profiles | K1/K2/K3 in six profiles | K5 in all six profiles |
| Sepsis | Seeds 100–104 in all six profiles | K1/K2/K3 in six profiles | K5 in all six profiles |
| CallCenter | Seeds 100–102 in all six profiles | K1/K2 in six profiles | K3 in all six profiles |

The following are the number of **non-reference** seed subsets per KPI after
excluding profiles where K equals the entire available seed set:

| Dataset | K1 | K2 | K3 | K5 | K8 |
|---|---:|---:|---:|---:|---:|
| ACR | 23 | 43 | 56 | 56 | — |
| BPIC 2017 | 23 | 43 | 56 | 56 | — |
| BPIC 2012 | 30 | 60 | 60 | — | — |
| Sepsis | 30 | 60 | 60 | — | — |
| CallCenter | 18 | 18 | — | — | — |

Every available seed combination was enumerated within its fixed profile.
Thus, for example, the eight-seed allocation-13 profiles contribute
8/28/56/56/1 subsets at K1/K2/K3/K5/K8. The K8 row is the full-seed reference
itself, not an independent comparison. Similarly, K5 for BPIC 2012 and Sepsis,
and K3 for CallCenter, are maximum-seed references. Their errors against
themselves are zero by construction and are not evidence that the maximum K
has converged.

For each dataset, profile, and KPI, the reference response is the
configuration-wise mean over all available seeds in that profile. A K-seed
response is the configuration-wise mean over that seed subset. KPI error is
the RMSE over the 140 configurations divided by the mean absolute reference
response. The report tables show the median across profiles of the subset
median NRMSE and, after the slash, the median across profiles of each profile's
90th-percentile NRMSE. Absolute MAE is also retained in the machine-readable
results so zero or near-zero responses need not be interpreted by relative
error alone.

Morris indices are recomputed from each subset mean response using the same
design, with SALib's 95% trajectory-bootstrap half-width. Seed-subset
variation and Morris trajectory-bootstrap uncertainty are distinct quantities.
The all-available-seed mean is a finite reference that includes the evaluated
subsets; overlapping subsets and the reference are dependent. Accordingly,
these are descriptive finite-seed comparisons, not independent validation or
confidence intervals for a population of simulation seeds.

Leading-group and top-three agreement compare sets, so exact ties are handled
without imposing an arbitrary order. A strict full-ranking match is reported
only where both rankings are tie-free. This is why CallCenter AWT's full-rank
match is not available even though its tie pattern and positive-effect order
can be compared.

## Results

### KPI response precision

Cells are **median profile NRMSE / median profile P90 NRMSE**, in percent.
“Reference only” means that K equals the maximum available seed count for
those profiles; an em dash means that K was unavailable. K3/K5 values for ACR
and BPIC 2017 represent allocation 13 only.

| Dataset | KPI | K1 | K2 | K3 | K5 |
|---|---|---:|---:|---:|---:|
| ACR | ACT | 1.84 / 1.88 | 0.92 / 0.94 | 1.07 / 1.14 | 0.64 / 0.68 |
| ACR | APT | 1.44 / 1.50 | 0.72 / 0.75 | 0.80 / 0.87 | 0.48 / 0.52 |
| ACR | AWT | 1.94 / 1.99 | 0.97 / 0.99 | 1.13 / 1.20 | 0.68 / 0.72 |
| BPIC 2012 | ACT | 4.00 / 4.17 | 2.20 / 2.55 | 1.46 / 1.70 | Reference only |
| BPIC 2012 | APT | 1.96 / 2.10 | 1.19 / 1.26 | 0.79 / 0.84 | Reference only |
| BPIC 2012 | AWT | 6.22 / 7.19 | 3.73 / 4.20 | 2.49 / 2.80 | Reference only |
| BPIC 2017 | ACT | 2.97 / 3.10 | 1.51 / 1.56 | 1.35 / 1.71 | 0.81 / 1.02 |
| BPIC 2017 | APT | 2.19 / 2.27 | 1.10 / 1.14 | 1.13 / 1.21 | 0.68 / 0.73 |
| BPIC 2017 | AWT | 4.14 / 4.33 | 2.12 / 2.17 | 1.91 / 2.42 | 1.15 / 1.45 |
| CallCenter | ACT | 1.09 / 1.11 | 0.55 / 0.55 | Reference only | — |
| CallCenter | APT | 1.61 / 1.63 | 0.80 / 0.81 | Reference only | — |
| CallCenter | AWT | 0.00 / 0.00 | 0.00 / 0.00 | Reference only | — |
| Sepsis | ACT | 2.46 / 2.72 | 1.35 / 1.85 | 0.90 / 1.23 | Reference only |
| Sepsis | APT | 1.38 / 1.83 | 0.93 / 1.06 | 0.62 / 0.71 | Reference only |
| Sepsis | AWT | 2.46 / 2.72 | 1.36 / 1.85 | 0.90 / 1.23 | Reference only |

Response precision generally improved with K, but the rate and degree of
improvement varied. Examples include BPIC 2012 AWT (6.22% median NRMSE at K1
to 2.49% at K3), Sepsis ACT/AWT (about 2.46% to 0.90%), and CallCenter APT
(1.61% to 0.80%). These are finite seed-subset discrepancies, not a general
claim that the underlying KPI estimates have those error bounds. The
CallCenter AWT zero discrepancy means its saved configuration responses were
identical across these seeds for this comparison; it does not resolve its
full-ranking tie.

The existing empirical standard-error analysis provides complementary,
within-run evidence for K3/K5. The median K5/K3 standard-error ratios for
BPIC 2012 ACT/APT/AWT were 0.751/0.753/0.805, while the corresponding mean
ratios were 1.116/1.060/1.097. For Sepsis they were 0.964/0.763/0.964
(median) and 1.429/1.123/1.412 (mean). Thus, median precision improved in
these rows, but mean precision worsened because some configurations had
larger errors. These standard errors are not the same statistic as the
seed-subset NRMSE above and do not establish ranking convergence.

### Corrected top-three agreement, strict rankings, and index magnitudes

Each cell is **leader match / top-three set match / strict full-ranking match /
relative L1 `mu*` error**, in percent. Match and error values are medians
across eligible profiles; “NA” means strict rankings are not comparable
because of ties. An em dash or “Reference only” has the meaning defined above.

| Dataset | KPI | K1 | K2 | K3 | K5 |
|---|---|---:|---:|---:|---:|
| ACR | ACT | 100 / 88 / 23 / 12 | 100 / 100 / 33 / 5 | 100 / 80 / 21 / 5 | 100 / 95 / 61 / 3 |
| ACR | APT | 100 / 88 / 6 / 15 | 100 / 100 / 33 / 5 | 100 / 95 / 16 / 7 | 100 / 100 / 16 / 4 |
| ACR | AWT | 100 / 94 / 33 / 12 | 100 / 100 / 80 / 6 | 100 / 100 / 100 / 5 | 100 / 100 / 100 / 3 |
| BPIC 2012 | ACT | 100 / 100 / 60 / 6 | 100 / 100 / 75 / 3 | 100 / 100 / 90 / 2 | Reference only |
| BPIC 2012 | APT | 100 / 60 / 10 / 13 | 100 / 60 / 15 / 6 | 100 / 85 / 25 / 4 | Reference only |
| BPIC 2012 | AWT | 100 / 100 / 40 / 8 | 100 / 100 / 45 / 4 | 100 / 100 / 70 / 2 | Reference only |
| BPIC 2017 | ACT | 100 / 100 / 100 / 5 | 100 / 100 / 100 / 3 | 100 / 100 / 100 / 2 | 100 / 100 / 100 / 1 |
| BPIC 2017 | APT | 100 / 100 / 17 / 15 | 100 / 100 / 67 / 5 | 100 / 100 / 9 / 6 | 100 / 100 / 9 / 3 |
| BPIC 2017 | AWT | 100 / 100 / 65 / 6 | 100 / 100 / 67 / 3 | 100 / 100 / 77 / 3 | 100 / 100 / 91 / 2 |
| CallCenter | ACT | 100 / 100 / 100 / 1 | 100 / 100 / 100 / 0 | Reference only | — |
| CallCenter | APT | 100 / 100 / 33 / 18 | 100 / 100 / 33 / 4 | Reference only | — |
| CallCenter | AWT | 100 / 100 / NA / 0 | 100 / 100 / NA / 0 | Reference only | — |
| Sepsis | ACT | 90 / 80 / 50 / 5 | 100 / 100 / 70 / 3 | 100 / 100 / 85 / 2 | Reference only |
| Sepsis | APT | 100 / 40 / 0 / 12 | 100 / 45 / 15 / 6 | 100 / 55 / 20 / 3 | Reference only |
| Sepsis | AWT | 90 / 80 / 50 / 5 | 100 / 100 / 75 / 3 | 100 / 100 / 85 / 2 | Reference only |

Leader stability was the strongest result. The median leader match was 100%
for all rows other than Sepsis ACT/AWT at K1. The minimum profile-level
agreement exposes additional variation hidden by the median: Sepsis ACT/AWT
matched at only 80% in the least stable K1 profile, and Sepsis APT at K2
matched at 70% in its least stable profile. At K3, the leading group matched
in every evaluated Sepsis profile. These are descriptive results for the
available seeds, not a universal K3 guarantee.

Top-three and full-order stability are materially weaker and KPI-dependent.
BPIC 2012 APT's median full-ranking match was only 10%, 15%, and 25% at
K1/K2/K3, while Sepsis APT's top-three agreement remained 40%/45%/55%.
Conversely, BPIC 2017 APT's median top-three set match was 100% at K1–K5 even
though its median full-ranking match was 9% at K3/K5 (the latter comparisons
cover allocation 13 only). The rank changes at K3/K5 therefore do not change
which three groups are selected in the available subsets, although they can
change the order within that set and among lower-ranked groups. CallCenter
APT's corrected median top-three agreement is also 100% at K1/K2. These
contrasts show why strict full order, top-three membership, and leader
agreement must be reported separately.

The relative L1 `mu*` error generally fell with K, but it did not do so
uniformly. Median profile-level errors at K1 were 6–15% for many dataset/KPI
rows, with CallCenter APT at 18%; they were often lower by K2/K3. The ACR
ACT/AWT K3 median errors, however, are slightly higher than K2, and ACR/BPIC
2017 K3/K5 results cover only allocation 13. These design and coverage
differences preclude interpreting every K step as a controlled monotonic
trend. The leading-group result and the index-magnitude result should be
reported separately.

### Pairwise reversals, tolerance-aware agreement, and decision relevance

Every pair among the six groups was compared between each non-reference
subset and its all-available-seed reference. A strict reversal requires both
endpoints to have a non-tied pair and the pair order to change. Relative
separation is `abs(mu*_a - mu*_b) / max(abs(mu*_a), abs(mu*_b))`, with zero
when both indices are zero. A reversal is called near-equivalent at threshold
`t` only when the relative separation is at most `t` in both the reference
and subset; otherwise it is material at that threshold. Tolerance-aware
agreement is one minus material reversals divided by pair comparisons that
are strictly ordered at both endpoints. Exact ties at either endpoint are
excluded from that denominator. These are descriptive threshold checks, not
statistical significance tests or established universal tolerances.

Three outcomes are kept distinct throughout: **strict ranking stability**
(whether every pair preserves its order), **numerical index stability**
(whether `mu*` magnitudes remain close), and **practical decision stability**
(whether a choice such as the leading group, top-three set, or priority tier
changes). A single outcome does not establish the others.

Across all non-reference comparisons, APT had 1,092 strict pair reversals in
10,380 strictly ordered pair comparisons (10.52%); ACT had 236/10,380
(2.27%); AWT had 193/10,272 (1.88%). AWT has fewer eligible comparisons
because CallCenter contributes exact zero-effect ties. The table reports
pooled pair-event agreement by K and tolerance; overlapping seed subsets are
dependent. K5 is available as a non-reference comparison only for ACR and
BPIC 2017, and only at allocation 13.

| KPI | K | Strict reversals / eligible pairs | 1% | 5% | 10% | 20% |
|---|---:|---:|---:|---:|---:|---:|
| APT | 1 | 215 / 1,860 | 88.5 | 88.9 | 90.5 | 94.1 |
| APT | 2 | 327 / 3,360 | 90.4 | 91.2 | 93.3 | 97.1 |
| APT | 3 | 354 / 3,480 | 89.9 | 91.5 | 93.9 | 98.0 |
| APT | 5 | 196 / 1,680 | 88.7 | 91.4 | 94.4 | 98.3 |
| ACT | 1 | 59 / 1,860 | 96.8 | 97.5 | 98.2 | 99.4 |
| ACT | 2 | 76 / 3,360 | 97.9 | 98.3 | 98.6 | 99.5 |
| ACT | 3 | 76 / 3,480 | 98.0 | 98.2 | 98.4 | 99.7 |
| ACT | 5 | 25 / 1,680 | 98.5 | 98.5 | 98.5 | 99.9 |
| AWT | 1 | 68 / 1,806 | 96.3 | 96.9 | 97.8 | 98.6 |
| AWT | 2 | 73 / 3,306 | 98.0 | 98.4 | 98.7 | 99.2 |
| AWT | 3 | 47 / 3,480 | 98.9 | 99.1 | 99.3 | 99.5 |
| AWT | 5 | 5 / 1,680 | 99.7 | 99.7 | 99.7 | 99.7 |

Percentages are pairwise order agreement after permitting reversals that meet
the stated two-endpoint threshold. For APT, the number of near-equivalent
reversals rises from 13 at 1% to 149, 384, and 790 at 5%, 10%, and 20%;
302 of the 1,092 reversals still fail the 20% criterion. Thus the conclusion
depends on the chosen tolerance, and a permissive threshold does not make all
changes negligible. For all reversals, the larger of the two affected
indices was below 10% of the leading `mu*` at both endpoints in 36.0% of APT,
9.3% of ACT, and 60.6% of AWT events. The median affected-pair maximum was,
respectively, 11.9%/16.6%, 12.7%/15.2%, and 4.5%/6.1% of the leader in the
reference/subset. Hence many APT/ACT reversals, and a substantial minority of
AWT reversals, involve groups that are not negligible relative to the leader.

The following table enumerates the reversal counts for all 15 group pairs,
pooled over datasets and non-reference K. Full dataset/K-specific counts are
in the linked machine-readable output.

| Group pair | APT | ACT | AWT |
|---|---:|---:|---:|
| Arrival Calendar – Arrival Distribution | 233 | 0 | 0 |
| Arrival Calendar – Gateways | 0 | 32 | 5 |
| Arrival Calendar – Resource Calendars | 299 | 0 | 0 |
| Arrival Calendar – Resource Numbers | 47 | 2 | 0 |
| Arrival Calendar – Tasks and Resources Distributions | 0 | 0 | 0 |
| Arrival Distribution – Gateways | 18 | 1 | 2 |
| Arrival Distribution – Resource Calendars | 301 | 0 | 0 |
| Arrival Distribution – Resource Numbers | 65 | 11 | 13 |
| Arrival Distribution – Tasks and Resources Distributions | 0 | 106 | 1 |
| Gateways – Resource Calendars | 0 | 0 | 0 |
| Gateways – Resource Numbers | 51 | 8 | 20 |
| Gateways – Tasks and Resources Distributions | 6 | 34 | 104 |
| Resource Calendars – Resource Numbers | 72 | 4 | 3 |
| Resource Calendars – Tasks and Resources Distributions | 0 | 1 | 1 |
| Resource Numbers – Tasks and Resources Distributions | 0 | 37 | 44 |

#### APT: low full-ranking agreement does not imply the same decision impact

For BPIC 2017 APT at allocation 13, the all-eight-seed reference and the
selected K5 subset below have four strict pair reversals. The Gateway and
Resource Numbers indices exchange order with only 2.68% and 2.20% pair
separation, while both remain about 60% of the leading index. This can change
their order within the selected top-three set, but not which groups are in
that set. The other three reversals reorder lower groups, whose indices are
about 19–22% of the leader; two of those pair gaps expand to about 20–21% in
the subset. This is not a case where every reversal is negligible, but none
of these K5 subsets changes top-three membership.

| Group | K8 reference `mu*` (rank) | K5 subset `mu*` (rank) |
|---|---:|---:|
| Tasks and Resources Distributions | 427.240 (1) | 432.439 (1) |
| Gateways | 264.416 (2) | 253.534 (3) |
| Resource Numbers | 257.325 (3) | 259.228 (2) |
| Resource Calendars | 81.105 (4) | 75.757 (6) |
| Arrival Calendar | 80.833 (5) | 94.888 (5) |
| Arrival Distribution | 80.433 (6) | 96.373 (4) |

The K5 subset uses seeds 101/102/103/104/105; the reference uses seeds
100–107. The selected vector is the K5 subset with the most pair reversals
among the 56 allocation-13 subsets; its relative `mu*` L1 error is 4.48%.
Across all 56 K3 subsets and all 56 K5 subsets, top-three membership agrees
with the reference in every subset, while strict full-ranking agreement is
only 5/56 at each K (8.9%). Median relative `mu*` L1 errors are 5.75% at K3
and 3.47% at K5. The result therefore supports a stable top-three *set* in
this profile, not a stable order; index magnitudes are substantially more
stable than exact ordinal ranks but are not identical.

For Sepsis APT at K3, the leading group matched in all 60 subset comparisons,
but top-three membership matched in only 35/60 (58.3%) and a strict full
ranking in 15/60 (25.0%). The report's profile-median values are 55% and 20%,
respectively. Across the 25 subsets whose top-three set changed, the groups
entering/leaving that set were only 4.9–7.4% of the leader in the reference
and 6.1–8.9% in the subset. This identifies a stable leading tier but an
uncertain third-group cutoff. The median relative `mu*` L1 error across these
60 K3 comparisons is 2.92%, so small magnitude error does not guarantee a
stable ordering near a low-index cutoff. In the representative allocation-1 K3 subset
below, three strict reversals occur among lower-ranked groups; that subset's
top-three set itself is unchanged.

| Group | K5 reference `mu*` (rank) | K3 subset `mu*` (rank) |
|---|---:|---:|
| Gateways | 187,718.341 (1) | 184,858.449 (1) |
| Tasks and Resources Distributions | 182,264.247 (2) | 184,178.780 (2) |
| Resource Numbers | 16,137.780 (3) | 19,934.027 (3) |
| Arrival Distribution | 9,282.866 (4) | 10,231.563 (6) |
| Resource Calendars | 9,136.866 (5) | 12,381.647 (5) |
| Arrival Calendar | 8,365.604 (6) | 13,194.670 (4) |

This subset uses seeds 102/103/104 and has a 4.26% relative `mu*` L1 error.
The low-ranked arrivals/calendar groups are 4.5–7.1% of the leading index in
this example, while the two leading groups are about 97–100% of one another.
Accordingly, exact top-three selection is less defensible than reporting the
two dominant groups separately from a low-effect, uncertain third tier.

#### ACT and AWT: near-equal influential groups can change the top-three set

The Sepsis K3 comparison below shows the opposite practical case. In the
reference, Resource Calendars, Tasks and Resources Distributions, and Resource
Numbers occupy ranks 1–3. In the selected subset, Gateways enters the top
three and Tasks and Resources Distributions falls to rank 4. The three
reversed pairs have only about 1–3% separation at either endpoint, but the
affected groups remain about 85–89% of the leading index. A small pair gap
therefore does not necessarily mean a decision-irrelevant change: a hard
top-three cutoff can move among highly influential groups.

| Group | ACT K5 reference (rank) | ACT K3 subset (rank) | AWT K5 reference (rank) | AWT K3 subset (rank) |
|---|---:|---:|---:|---:|
| Resource Calendars | 66,943,000 (1) | 67,526,790 (1) | 67,065,780 (1) | 67,645,800 (1) |
| Tasks and Resources Distributions | 59,661,880 (2) | 57,224,940 (4) | 59,595,360 (2) | 57,160,740 (4) |
| Resource Numbers | 59,046,010 (3) | 57,905,800 (3) | 59,052,420 (3) | 57,912,050 (3) |
| Gateways | 57,949,620 (4) | 58,477,560 (2) | 57,793,490 (4) | 58,316,170 (2) |
| Arrival Distribution | 12,816,480 (5) | 13,600,480 (5) | 12,823,040 (5) | 13,611,480 (5) |
| Arrival Calendar | 4,198,039 (6) | 4,141,550 (6) | 4,194,006 (6) | 4,140,225 (6) |

Both subsets use seeds 100/101/103 from allocation 7. The reversed pairs
are Gateway/Resource Numbers, Gateway/Tasks and Resources Distributions,
and Resource Numbers/Tasks and Resources Distributions. Their ACT gaps are
1.86→0.98%, 2.87→2.14%, and 1.03→1.18%; their AWT gaps are
2.13→0.69%, 3.02→1.98%, and 0.91→1.30%, respectively. The leading group
itself remains Resource Calendars. In the full Sepsis K3 set, this top-three
membership switch occurs in 1/60 ACT and 1/60 AWT comparisons, so it is an
observed possibility rather than a typical rate. The profile-median
top-three match is 100% for these KPIs, but the minimum profile value is 90%.

These examples show why a tolerance threshold and an influence cutoff answer
different questions. A 5% pair-gap tolerance may treat an order reversal as
near-equivalent, yet the same pair can straddle a strict top-three boundary
while both groups are highly influential. Conversely, BPIC 2017 APT has
many strict full-order changes without any K3/K5 top-three set changes. For
practical interpretation, report strict ranks, index magnitudes, separation
from the leading group, and top-tier membership together; when close groups
are decision-relevant, report them as a tier instead of forcing an unstable
ordinal ordering.

### Interpreting reversal types and importance tiers

The observed reversals fall into three decision-relevant patterns:

- **Potentially low-salience changes:** the larger index in the reversed pair
  is below 10% of the leading `mu*` at both endpoints. This descriptive screen
  applies to 36.0% of APT, 9.3% of ACT, and 60.6% of AWT reversal events. It
  does not prove that the groups are irrelevant; the 10% screen is not a
  universal cutoff.
- **Near-equivalent influential groups:** for BPIC 2017 APT, Gateway and
  Resource Numbers are each about 60% of the leader, yet their pair gap is
  only 2.68%/2.20% in the reference/subset. For Sepsis ACT/AWT, groups near
  85–89% of the leader exchange order with 0.7–3.0% gaps, and a top-three
  membership change is observed. These groups can reasonably form one
  priority tier even though their strict order differs.
- **A reversal with a materially widened gap:** in the selected BPIC 2017
  APT K5 vector, Arrival Distribution versus Resource Calendars changes from
  a 0.83% reference gap to a 21.39% subset gap. Both remain below the leading
  group (about 19–22% of its magnitude), but their order within this lower
  tier is not numerically stable. The full threshold counts show such cases
  are not all absorbed by a 20% tolerance.

An importance-tier analysis is therefore a useful complement to rankings:
identify groups whose magnitudes are practically similar, report their
membership and range, and separately identify groups far below the leading
tier. Define any decision-specific cutoff before interpreting the results;
retain all tested tolerance values and show sensitivity to them rather than
choosing one threshold after seeing the rankings.

All pair comparisons, all 1,521 strict reversal events, dataset/K/group-pair
counts, tolerance summaries, decision summaries, representative vectors, and
checksums are saved under [`data/rank_reversal/`](./data/rank_reversal/):
[`strict_pairwise_reversal_events.csv`](./data/rank_reversal/strict_pairwise_reversal_events.csv),
[`pair_reversal_counts_by_dataset_kpi_k.csv`](./data/rank_reversal/pair_reversal_counts_by_dataset_kpi_k.csv),
[`tolerance_aware_ranking_summary.csv`](./data/rank_reversal/tolerance_aware_ranking_summary.csv),
[`decision_impact_summary.csv`](./data/rank_reversal/decision_impact_summary.csv),
[`representative_mu_star_vectors.csv`](./data/rank_reversal/representative_mu_star_vectors.csv),
and [`provenance.json`](./data/rank_reversal/provenance.json). The reproducible
offline analysis is
[`analyze_rank_reversal_tolerance.py`](./analyze_rank_reversal_tolerance.py).
These outputs use the corrected base metrics and exclude maximum-seed
reference-only rows.

For additional uncertainty context, the median Morris 95% trajectory-bootstrap
half-width divided by the positive top-three index magnitude, followed by the
percentage of those subset/group observations exceeding 25%, was:

| Dataset | K1 | K2 | K3 | K5 |
|---|---:|---:|---:|---:|
| ACR | 21.0 / 34.3 | 17.3 / 17.1 | 15.1 / 10.2 | 13.4 / 4.2 |
| BPIC 2012 | 28.4 / 70.7 | 28.1 / 70.2 | 28.0 / 67.4 | Reference only |
| BPIC 2017 | 30.0 / 64.7 | 30.3 / 64.9 | 30.0 / 66.3 | 29.8 / 66.7 |
| CallCenter | 28.2 / 74.1 | 28.2 / 70.4 | Reference only | — |
| Sepsis | 9.0 / 7.8 | 7.9 / 9.6 | 7.6 / 9.4 | Reference only |

These are trajectory-bootstrap diagnostics conditional on each seed-subset
response and the fixed 20-trajectory Morris design; they are not uncertainty
intervals over simulation seeds. Their persistence, particularly for
BPIC 2012 and BPIC 2017, shows that seed averaging alone does not remove
Morris-design uncertainty. Existing Sepsis K3/K5 screens also found
top-two-interval overlap in all six profiles for ACT and AWT, despite the
more modest relative-width values above.

### Relation to Experiment 1 process characteristics

The characteristics below are descriptive context from the existing
3,000-case trace analysis. Recorded case starts per hour are an empirical
trace proxy, not the source arrival parameter. Resource utilization was not
estimated, and these five models do not support causal attribution.

| Dataset | Existing process/trace context | Replication result relevant to interpretation |
|---|---|---|
| ACR | 18 tasks, 35 exclusive gateways; Gamma arrivals; about 0.29 recorded starts/hour; large resource inventory | Leaders match at K1, but ACT/APT full rankings remain weak. Structural size does not predict rank stability. |
| BPIC 2012 | 6 tasks, 22 exclusive and 2 parallel gateways; Gamma arrivals; about 2.39 starts/hour; high within-run AWT CV | AWT has the largest K1 response NRMSE in this analysis (6.22%) and falls to 2.49% at K3. APT full-ranking agreement remains low. |
| BPIC 2017 | 7 tasks, 22 exclusive gateways; Gamma arrivals; about 4.04 starts/hour; mean AWT is zero in many outputs | ACT is unusually stable, while APT full rankings remain unstable despite its stable leader. KPI-specific behavior is important. |
| CallCenter | 19 tasks, 30 exclusive gateways; fixed 4-second inter-arrivals; about 931 recorded starts/hour; 303/420 outputs have zero mean AWT | AWT has zero seed-subset NRMSE and an exact three-way zero-effect tie; APT top-three membership is 100% across its K1/K2 subsets even though strict full-ranking agreement is 33%. |
| Sepsis | 16 tasks with mixed gateways; Gamma arrivals; about 0.08 starts/hour; the existing report flags extraordinarily large simulated ACT/AWT | K1 ACT/AWT leaders are less stable than elsewhere; K3 leader agreement reaches 100%, while full ranking and especially APT top-three agreement remain incomplete. |

Structural complexity alone does not explain the results: the six-task
BPIC 2012 model has KPI-specific instability, while the more structurally
complex ACR and CallCenter models have stable leaders but different
full-ranking limitations. Sepsis's unusual wait-time behavior is a model
plausibility concern from Experiment 1, not evidence that more simulation
seeds would correct the model. The observed associations do not establish
causation.

## Practical replication guidance

1. **For KPI estimation,** choose the replication count K separately by dataset
   and KPI. Predefine an acceptable absolute and/or normalized change, compare
   multiple seed subsets, and inspect tails as well as median error. The
   observed improvements do not establish a universal replication-count
   threshold.
2. **For identifying only the leading group,** K1/K2 was sufficient in most
   evaluated rows, but Sepsis K1/K2 shows that this cannot be presumed.
   Treat K3 as a useful starting checkpoint when ranking risk matters, not as
   a general stopping rule; test across seed subsets and allocation profiles.
3. **For practical decision stability,** define whether the decision depends
   on the leader, top-three set, or a broader priority tier. Do not infer this
   from strict full-ranking agreement alone. BPIC 2017 APT's strict full order
   is unstable even though its top-three set is stable at K3/K5; BPIC 2012
   and Sepsis APT show that top-three membership itself can remain unstable.
4. **For numerical index stability,** report group-wise and relative `mu*`
   changes as well as trajectory-bootstrap uncertainty. A stable leader or
   top-three set does not establish stable magnitudes.
5. **For tied or near-zero effects,** report tied groups as a tier and avoid
   interpreting arbitrary strict ranks. CallCenter AWT's zero-effect groups
   are not resolved by increasing K in the available evidence.
6. **For close but influential groups,** inspect the pairwise gap and each
   group's magnitude relative to the leader. Sepsis ACT/AWT shows that a
   1–3% pair gap can occur among groups at 85–89% of the leader and can change
   top-three membership. If such a cutoff affects decisions, report a tier or
   obtain more evidence rather than treating a tolerance label as proof of
   irrelevance.
7. **For determining sufficiency,** predeclare objective-specific criteria,
   enumerate or otherwise vary seed subsets, compare successive K values, and
   extend only if the relevant KPI/ranking diagnostics remain unstable.
   When K is the largest available seed count, label it a reference and do
   not call it converged.

The existing K5 evidence is enough to show that one replication is not a
reliable universal recommendation for sensitivity rankings. It is not enough
to establish a universal replacement such as K3 or K5: K5 is only the
maximum-seed reference for BPIC 2012 and Sepsis, K8 is only a reference for
ACR/BPIC 2017 allocation 13, CallCenter has only three seeds, and some
K3/K5 rankings remain unstable.

## Principles for future Morris and Sobol convergence analyses

The following evaluation principles are carried forward to the planned Morris
trajectory-convergence study and, later, the Sobol analysis. This records the
methodological scope only; neither analysis has been started.

- Report **strict ranking stability**, **numerical index stability**, and
  **practical decision stability** as separate outcomes.
- Preserve strict rankings for transparency, but also report top-group and
  importance-tier membership, pairwise separations, and each group's
  magnitude relative to the leading index. Interpret near-equal influential
  groups as a tier when a forced order would overstate the evidence.
- Retain the full 1%/5%/10%/20% tolerance grid, label it as a sensitivity
  analysis rather than a universal standard, and show how conclusions change
  across thresholds.
- For Morris convergence, apply these measures across increasing trajectory
  counts and report trajectory-bootstrap uncertainty separately from
  simulation-replication variability.
- For Sobol, apply the same distinction to the relevant first-, total-, and
  (if used) second-order indices, including estimator uncertainty and whether
  the indices imply different practical priorities.
- State the decision objective first (leading group, selected top-k set,
  priority tier, or full ordering) and assess convergence against that
  objective rather than a single strict-rank statistic.

## Limitations and reproducibility

- The reference is the mean over the finite available seeds and shares seeds
  with each subset. All combinations are enumerated, but subsets overlap and
  are not independent replications; no seed-population confidence interval
  is claimed.
- Seed coverage is unbalanced across datasets and profiles. ACR/BPIC 2017
  K3/K5 results are from allocation 13 only; the maximum available K cannot
  be compared against a larger independent reference.
- Pairwise gap thresholds of 1%/5%/10%/20% are sensitivity checks, not
  validated inferential cutoffs. Pair events pool overlapping subsets, and
  the analysis does not construct confidence intervals for pairwise `mu*`
  differences; the Morris trajectory-bootstrap diagnostics above answer a
  different uncertainty question.
- The corrected top-three set uses every group with rank at most 3. Ties at
  the boundary are retained as a set, which can include more than three
  groups; the comparison is therefore set-based rather than an arbitrary
  tie-broken list.
- All simulation outputs have 3,000 cases. This analysis does not test case
  counts, a new simulation seed population, other Morris designs, or
  alternative allocations. It does not establish a universal recommendation.
- The Morris bootstrap interval measures variation over the fixed design's
  trajectories, not simulation seed uncertainty. Allocation-specific results
  should not be pooled as though allocations were replications.
- No additional simulation was performed and Configuration G was not changed.
  The analysis completed in 152.89 seconds, mapped 17,360 provenance slots to
  13,295 unique pair paths, and produced all expected tables. The run emitted
  two non-fatal NumPy `Mean of empty slice` warnings; output row counts and
  all recorded SHA-256 checksums were verified.

### Reproducible artifacts

- [Offline analysis script](analyze_replication_subset_stability.py)
- [Dataset-level summary](data/dataset_level_stability_summary.csv)
- [Profile-level summary](data/profile_level_stability_summary.csv)
- [All seed-subset KPI and ranking metrics](data/seed_subset_kpi_and_ranking_metrics.csv)
- [All seed-subset Morris indices and uncertainty](data/seed_subset_morris_indices.csv)
- [Full-available-seed reference indices](data/full_available_seed_reference_indices.csv)
- [Group-level index summary](data/group_level_index_summary.csv)
- [Input pair mapping](data/input_pair_mapping.csv)
- [Provenance and SHA-256 manifest](data/provenance.json)
- [Pairwise reversal analysis script](analyze_rank_reversal_tolerance.py)
- [All pair comparisons](data/rank_reversal/pairwise_group_comparisons.csv)
- [All strict pair reversals](data/rank_reversal/strict_pairwise_reversal_events.csv)
- [Dataset/K/group-pair reversal counts](data/rank_reversal/pair_reversal_counts_by_dataset_kpi_k.csv)
- [Tolerance-aware agreement](data/rank_reversal/tolerance_aware_ranking_summary.csv)
- [Decision-impact summaries](data/rank_reversal/decision_impact_summary.csv)
- [Representative six-group vectors](data/rank_reversal/representative_mu_star_vectors.csv)
- [Pairwise-analysis provenance](data/rank_reversal/provenance.json)

