# EXP01 protocol

## Purpose and design

Vary the Morris sampling and calendar-selection seeds independently. The ACR
pilot uses the exact fingerprinted `ConsultaDataMining201618` model, medium
Configuration G perturbations, all six groups, four Morris levels, four
trajectories, 100 cases, one replication, allocation seed 7 and simulation
seed 100. Seed pairs A=(100,100), B=(200,100), C=(100,200), D=(200,200)
give 4 x 4 x (6+1) x 1 = 112 simulations. Use at most two workers.

## Before simulation

Verify the package inventory, embedded v1.0 manifest and, when available, the
actual frozen baseline. Verify Python and pinned direct dependencies with
`pip check`, save the complete installed environment, and verify both model
fingerprints. Generate the 28-row grouped Morris designs per run without
simulations, verify their grid and steps, and compare designs at fixed Morris
seeds. At common observed perturbation levels compare calendar masks for
fixed calendar seeds, calendar slot counts across seeds, and resource profiles
at fixed allocation seed. Common sampled levels, rather than all theoretically
possible levels, are reported; seed tests separately cover nesting. Preflight
uses fresh paths, records fingerprints and sets cache resume false.

## After simulation

For each replication, count failed, complete and incomplete samples; require
100 counted traces and finite ACT/APT/AWT records for each successful sample.
This does not independently establish that every trace reached a BPMN end event.
Compare generated configurations and diagnostics to preflight, validate
recorded settings and seeds, and compare averaged KPIs against the raw rows.
Recompute grouped Morris mu, mu-star and sigma using the existing corrected
helper. For multi-coordinate gateway groups mu and sigma must be undefined.
Record exact-tie rankings, confidence values, execution logs and runtimes.
Retain all failure and warning logs. This is a technical pilot, not an
inferential comparison of sensitivity rankings.

## Full template

Two models x three Morris seeds x three calendar seeds x 40 trajectories x
seven configurations x three replications = 15,120 simulations and 45,360,000
requested cases. It is an editable planning template and must not be executed
without approval. Pilot runtimes at 100 cases are insufficient to establish
reliable full-campaign runtimes; startup, parallel overhead and model complexity
may not scale linearly.
