# EXP02 protocol

## Objective and design

Compare grouped Morris analyses with all six groups (A) and with gateway probabilities fixed to the exact input JSON values (B). The BPMN gateway elements remain in the process. Both variants use the same verified model, Morris seed, calendar seed, allocation seed, simulation seed schedule, magnitudes, shared transformations and KPI definitions.

B is constructed from A's six-group grouped Morris sample, not independently sampled. Remove the gateway columns and, for each seven-point trajectory, remove the point immediately after its gateway step. The two adjacent points on that step have identical shared coordinates, so the five remaining elementary steps retain their exact shared endpoints and direction. The projected six-point trajectory is on the same four-level `[0.05, 0.95]` grid with absolute step 0.6, changes exactly one shared group per step and visits each shared group once. B sample IDs are contiguous; `problem.gateway_projection.source_sample_ids` maps each B output ID to its corresponding A input ID. `gateway_steps` records the removed edge.

The matching controls the shared inputs, but the active gateway probabilities along A's trajectory generally differ from the baseline used throughout B. Thus shared effects can differ because of interactions with gateway probabilities as well as Morris sampling variability; matched designs do not prove a single causal mechanism. Excluding gateways cannot itself count as rank instability. Compare only the five common groups for rank agreement; report A's gateway score separately.

## Settings and workload

The completed Windows technical pilot used the verified historical BPIC 2012 pair, 100 cases, two trajectories, four levels, one replication, Morris/calendar seeds 100, allocation seed 7, simulation seed 100, all three KPIs, medium ranges, diagnostics, recovery and at most two workers. A had 14 configurations and B had 12: 26 simulations and 2,600 requested cases. Repeating the pilot requires separate approval.

The provisional full templates use three datasets, three Morris seeds and one calendar seed: nine matched dataset/seed pairs, 18 independent variant jobs, 40 trajectories and 3,000 cases. A has 2,520 configurations and B has 2,160, totaling 4,680. K1 requires 4,680 simulations and 14,040,000 requested cases; K3 requires 14,040 simulations and 42,120,000 requested cases. The full budget is not approved.

The historical BPIC 2012 hashes are BPMN `1af19d118f3b175abc4c4329b6df318bc5bc2ce8c7ca6701b1b1550c43b008b0` and JSON `53600ee6f88b1eb7965920ac65eb013d65beb8afefa8f672e6a1c3582e9dcc5b`. The runner verifies the registry against the established EXP01 model fingerprints; do not substitute a different BPMN. A different, modified BPIC 2012 BPMN with the same file name exists in the development repository; it is not used.

## Evidence and comparisons

Each job retains model/source/dependency fingerprints, settings, preflight and execution designs, generated model configurations, calendar and allocation diagnostics, raw replication KPIs, averaged KPIs, Morris statistics and exact-tie rankings, per-simulation runtimes, analysis wall time, completion summaries, warnings and individual recovery records. Gateway ILR calibration and generated probabilities are retained in A; B retains baseline probabilities unchanged. Preflight and execution configurations are separately retained.

Use paired preflight validation before simulation, individual validators after completion, then paired validation with `--complete`. Analyze per-KPI and per-dataset score and top-one through top-four agreement among common groups; examine seed-to-seed variation. Distinguish fewer configurations from any difference in per-simulation runtime. Report zero KPIs, end reachability and execution issues without dropping cases. Reaching an end event does not establish termination of every parallel branch. Do not draw scientific conclusions from preflight or a technical pilot.

Recovery identities include group selection, design, input configurations, model/source/dependency provenance, seed and replication. Extend K1 to K3 using the same output job and `--replications 3`; existing compatible records are reused. Do not move records between jobs or environments.
