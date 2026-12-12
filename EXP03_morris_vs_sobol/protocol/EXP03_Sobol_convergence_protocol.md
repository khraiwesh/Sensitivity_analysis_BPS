# EXP03 – Sobol sample-size convergence protocol

Agreed between Samira Khraiwesh and Loran Pllana on 11 December 2026 (email), before any sensitivity indices of the EXP03 Sobol runs were computed or inspected.

## 1. Scope

- Method: Sobol (first- and total-order indices, SALib), Configuration G transformations, Prosimos, 3,000 simulated cases, one replication (K1), calendar seed 100, resource-allocation seed 7, simulation base seed 100.
- Package: `khraiwesh/Sensitivity_analysis_BPS`, branch `configuration-g-standalone-v1.1`, commit `9ec6516`; executed on the LRZ VM `<host>` (4 CPUs, 17 GiB RAM), 2 workers per job.
- Datasets: BPIC 2012, ACR, BPIC 2017, Sepsis (Sepsis currently blocked, see Section 8).
- KPIs: average cycle time (ACT), average processing time (APT), average waiting time (AWT).
- Gateway variants: with gateway probabilities (six groups: TRD, AD, RC, AC, RN, GW) and without (five groups; gateway probabilities fixed to the discovered values).
- Unit of evaluation: every criterion is evaluated separately for each combination of dataset × KPI × gateway variant.

## 2. Sample-size ladder

- The Sobol base sample size N doubles at each step: 16, 32, 64, 128, 256, 512, 1024.
- Each step is a nested extension of the previous one (the package's `prepare_extension.py`): the larger design contains the smaller design as an exact prefix, previously completed simulations are reused, and only the new configurations are simulated. One step therefore costs 15·N_previous new simulations per dataset and seed (8N with gateways + 7N without, minus the reused prefix).
- The ladder is run with sampling seed 100.
- Maximum: N = 1024, subject to the measured computational and storage requirements. If the criteria are not satisfied by N = 1024, the result is reported as *convergence not achieved within the budget*.

## 3. Quantities

For each dataset × KPI × variant and each N:

- ST_i(N): Sobol total-order index of parameter group i (point estimate from SALib).
- CI_i(N): SALib bootstrap 95% confidence interval of ST_i. SALib reports the half-width `ST_conf`; the **full width** is w_i(N) = 2 · ST_conf_i(N).
- Top-3(N): the three groups with the largest ST point estimates at N, in descending order.

## 4. Convergence criteria

A criterion that compares sample sizes is assessed over **two consecutive doublings**, N/4 → N/2 → N.

**C1 – Ranking stability** (two parts, recorded separately)
- C1a, membership: the set of top-3 groups is identical at N/4, N/2 and N.
- C1b, order: the top-3 groups appear in the same order at N/4, N/2 and N.
- Ordering uncertainty: when the 95% CIs of two adjacent top-3 groups overlap, the order between them is reported as uncertain (with the overlapping pairs listed). Groups are **not** treated as equally influential because of an overlap; C1b is still evaluated on the point estimates.

**C2 – Index stability**
- max_i |ST_i(N) − ST_i(N/2)| ≤ 0.05 and max_i |ST_i(N/2) − ST_i(N/4)| ≤ 0.05, over all parameter groups i (absolute change).

**C3 – Precision of the estimates**
- Primary: w_i(N) ≤ 0.10 for each of the top-3 groups at N.
- Secondary (reported, not required): whether w_i(N) ≤ 0.05 for each top-3 group.

The use of confidence-interval width as a convergence measure for sensitivity indices, and the separate treatment of index, ranking and screening convergence, follow Sarrazin, Pianosi & Wagener (2016).

## 5. What is recorded

For each dataset × KPI × variant:

- The smallest N at which each criterion is satisfied, recorded **separately**: N(C1a), N(C1b), N(C2), N(C3, 0.10), N(C3, 0.05). This makes it possible to report, for example, that rankings stabilise earlier than the index values.
- If a criterion that was satisfied fails again at a larger N, this is reported, and the recorded N is the first N from which it holds at every larger tested N.
- The sufficient sample size N* = the smallest N at which C1a, C1b, C2 and the primary C3 all hold.
- The full table of ST_i, S1_i and CI widths at every N, so every decision can be traced.
- Runtime, storage and peak memory of every run.

Simulations for one dataset serve all three KPIs at once. The ladder for a dataset and variant therefore continues until N* is reached for all three KPIs or N = 1024, whichever comes first. The N at which each KPI met each criterion is still recorded individually.

## 6. Consistency across sampling seeds

Once N* has been identified with seed 100, the same N is run with sampling seeds 200 and 300 for that dataset and variant. Reported per KPI:

- top-3 membership and order agreement with seed 100;
- pairwise ordering agreement (POA) of the full rankings between seed pairs, as in the ICPM paper;
- maximum absolute difference in ST_i between seeds and whether the 95% CIs overlap.

Whether additional simulations are needed is then decided jointly.

## 7. Staging and approvals

1. BPIC 2012, seed 100: N16 → N32 → N64 → N128, then continue the ladder as needed.
2. N16 runs for ACR and BPIC 2017 (and Sepsis once unblocked), used first to measure computational requirements.
3. Larger runs across all datasets only after the measured requirements have been reviewed.

## 8. Deviations and known issues

- ISSUE-1 (test only): one backend test fails intermittently because of a timing race in the test itself. It is not used during simulation or analysis.
- ISSUE-2 (launcher only): the EXP03 job launcher `lrz_job.sh` has Windows line endings. An LF copy stored outside the package is used; apart from the carriage returns it is identical to the original (verified with `diff`). The launcher only passes arguments to `run_job.py` and does not affect computed results.
- ISSUE-3 (blocks Sepsis): at commit `9ec6516` the model loader accepts only datasets listed in `experiments/EXP01_independent_seeds/model_fingerprints.json`, which contains ACR, BPIC_2017 and BPIC_2012 but not Sepsis. Preparing Sepsis jobs fails (`KeyError: 'Sepsis'`). Running Sepsis requires a code change, i.e. a new commit.

## Reference

Sarrazin, F., Pianosi, F., & Wagener, T. (2016). Global Sensitivity Analysis of environmental models: Convergence and validation. *Environmental Modelling & Software*, 79, 135–152. https://doi.org/10.1016/j.envsoft.2016.02.005
