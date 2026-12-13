# Sepsis model investigation (2026-12-13)

Mandate (Samira, email 2026-12-13): investigate option B first — can a valid Sepsis simulation model be obtained by rediscovery? Do NOT simply replace inclusive gateways by exclusive ones. First determine whether the issue comes from (H1) the discovered model, (H2) its gateway configuration, or (H3) the simulator's handling of inclusive gateways. If rediscovered, validate against the original event log (case completion, activity coverage, routing behaviour, cycle-time distributions). Keep time and effort limited; otherwise exclude Sepsis and explain why in the paper. **All Sepsis experiments are suspended.**

Effort: about 3.5 h. Two independent audits (2026-12-13); their corrections are applied below. Scripts: `validate_model.py` and SIMOD run scripts; they are kept outside this branch.

## Data
- Original log: Mannhardt (2016), 4TU.ResearchData, doi 10.4121/uuid:915d2bfb-7e84-49ad-a286-dc35f063a460 (`Sepsis Cases - Event Log.xes.gz`, sha256 709c5234…).
  - 1,050 cases, 15,214 events, 16 activities.
  - Only the `complete` lifecycle, so no start timestamps.
  - Resource attribute `org:group`: 26 values, one of them "?" (missing). Group B has 8,111 events (53.3%).
  - Timestamps are randomized per case; durations within a case are preserved.
- Cycle time (first to last event): p25 15.4 h, median 128.2 h, p75 431.9 h, p90 2,225.6 h, mean 683.3 h. Mean inter-arrival time 10.89 h.

## Step 1 — diagnosis of the bundled model (Prosimos 2.0.6)
- Structure:
  - Gateways: 7 inclusive joins, 4 parallel splits and 22 XOR gateways; 82 arcs.
  - The single end event is preceded by an OR-join (node21) with 10 incoming flows.
- Prosimos OR-join rule (`prosimos/control_flow_manager.py`): an OR-join fires when all incoming arcs hold a token. It also fires when at least one incoming arc holds a token and no token sits on any arc of its static backward closure.
  - node21 waits on 71 of the 82 arcs.
  - node14 and node37 lie on cycles and block each other, which deadlocks the case.
- H2, gateway probabilities. Setup: 300 cases, seed 100, the original probabilities plus 5 random re-draws of all branching probabilities.
  - Between 1 and 88 of the 300 cases complete. The exact counts differ between runs (2/1/73/42/15/6 and 1/2/88/54/15/4).
  - So probabilities change how often the deadlock occurs but never remove it.
- Split Miner, which SIMOD uses for discovery, is described by its authors as producing deadlock-free models (Augusto et al., KAIS 2019, doi 10.1007/s10115-018-1214-x) under its own OR-join semantics.
- Conclusion of step 1: the cause is the model structure (OR-joins inside cycles, H1) combined with Prosimos' OR-join semantics (H3). The gateway configuration (H2) only changes how often it happens.
- Bundled model resources: 25 resources (the organisational groups), each with amount 1, in 7 roles.

## Step 2 — rediscovery with the pipeline's own method
Setup: SIMOD 5.1.6, the repo's `backend/src/simod/config.yml`, Split Miner v1.

**Tool issue: one SIMOD setting has no effect.** SIMOD 5.1.6 turns `replace_or_joins: false` into the string "False". The code then only checks whether the value is set (`control_flow/optimizer.py` around line 302, `control_flow/discovery.py` line 199), and a non-empty string always counts as "true".
- As a result, `--replaceIORs` is always passed to Split Miner, and the repo search space `[true, false]` effectively means always true.
- So the bundled Sepsis model, which has 7 OR-joins, was not produced by this exact pipeline call.
- For the "OR-joins allowed" run below, a wrapper converts the string back to a true/false value. Its log contains no `--replaceIORs`.

All runs use the repo settings except this flag. ε and η are optimised with 30 iterations × 5 evaluations, the resource model with 40 × 5. Each run takes 6–7 min. Every model is validated against the full log with about 1,050 simulated cases per seed, for seeds 100, 7 and 2024.

| Model | Gateways | Completion | Activities | 2-gram distance | Largest gaps in share of cases with an activity (log → sim, seed 100, %) | Cycle time median / p90 (h) |
|---|---|---|---|---|---|---|
| Log | – | 100% | 16/16 | – | – | 128 / 2,226 |
| Bundled | 7 OR, 4 AND, 22 XOR | 0.19% | 14/16 (ER Triage, IV Liquid never) | 0.668 | ER Triage 100 → 0 | 23,642 / 38,624 |
| SIMOD with OR replacement (ε 0.164, η 0.288) | 0 OR, 31 AND, 44 XOR | 6.0–9.2% | 16/16 | 0.310–0.317 | confounded by non-completion | 12,328–14,808 / 22,570–25,321 |
| SIMOD with OR replacement (ε 0.056, η 0.228; run intended without replacement, flag had no effect) | 0 OR, 0 AND, 38 XOR | 100% | 16/16 | 0.415–0.423 | ER Sepsis Triage 99.9 → 44.6; IV Antibiotics 78.4 → 40.0; IV Liquid 71.7 → 34.5; CRP 95.9 → 63.8 | 10,708–12,044 / 31,030–34,639 |
| SIMOD with OR-joins allowed (flag fixed; ε 0.203, η 0.310) | 3 OR, 2 AND, 31 XOR | 95.5–96.4% | 16/16 | 0.414–0.426 | LacticAcid 81.9 → 14.5; IV Antibiotics 78.4 → 11.6; Admission NC 76.2 → 17.6; IV Liquid 71.7 → 14.7; ER Sepsis Triage 99.9 → 54.0 | 12,563–13,610 / 26,453–27,978 |

In the model with 31 AND gateways, every leftover token in all 981 unfinished cases (seed 100) sits on a partially filled AND-join input.

### Findings
1. **Control flow (H1 × H3).** No Split Miner model from SIMOD is both deadlock-free and faithful to the log.
   - With OR-join replacement, the joins become AND-joins that wait for branches that were never activated; only 6–9% of cases complete.
   - With OR-joins allowed, 3.6–4.5% of cases still deadlock.
   - The only model where every case completes has no concurrency. It forces the log's interleaved behaviour into exclusive choices. Example: ER Sepsis Triage occurs in 45% of simulated cases instead of 99.9%.
2. **Resources, calendars and cycle time.**
   - Simulated median cycle times are 84–116 times the log's (185 times for the bundled model).
   - Mechanism:
     - The log records organisational groups, not individual resources, so SIMOD models each group as one resource (amount 1).
     - SIMOD also discovers calendars for these groups. Group B gets 23 h/week, mostly 05–08 h, although 5,800 of B's 8,111 events in the log fall outside 05–08 h.
     - So B is overloaded: mean waiting time is about 3,000–3,300 h per event against about 0.72 h of processing.
   - Diagnostics, which are tests and not repairs (seed 100, end-to-end cycle time):
     - Amount 1 with 24/7 calendars, model without concurrency: all cases complete; median 17.1 h (p90 61.2 h) against 128.2 h (p90 2,225.6 h) in the log. Cycle times are now far too short.
     - The same test on the 31-AND model gives a median of 11.0 h, but only 6% of its cases complete, so that value mostly reflects cases that stopped early.
   - Realistic cycle times would therefore need capacities and calendars calibrated to the log. The log cannot determine them, because it has no individual resources and no start times.
   - The arrival rate is not the cause: SIMOD's mean inter-arrival time is 10.89 h, the same as the log's.
3. **No start timestamps.** All processing times are estimated by SIMOD's start-time estimator.

## Conclusion / recommendation
Within the limited effort, rediscovery with the pipeline's own method did not produce a valid Sepsis model:
- Every variant either deadlocks (0.2–96% completion) or loses the concurrent routing.
- Every variant misrepresents cycle times by one to two orders of magnitude, because capacities and calendars cannot be derived from a log that has only organisational groups and completion timestamps.

**Recommendation: exclude Sepsis**, stating two reasons:
- (a) Inclusive joins inside loops deadlock under Prosimos' OR-join semantics, and the deadlock-free alternative that discovery produces does not reproduce the routing.
- (b) The log has no start timestamps and no individual resources, so resource capacities and availability, which the resource parameter groups (RC, AC) vary, cannot be derived from the data.

Alternative (beyond the limited effort): build a sound block-structured model with concurrency, discover its parameters with SIMOD, then calibrate capacities and calendars to the observed cycle-time distribution.
- A quick Inductive Miner test with noise 0.2 gives token-based fitness 0.987 and precision 0.452, but drops Admission IC (10.5% of cases), Release B and Release E.
- This adds modelling assumptions that were not used for the other datasets. Estimated 1–2 days plus validation.

Side finding: the SIMOD 5.1.6 `replace_or_joins: false` issue described in Step 2 is relevant to documenting how the models were discovered.
