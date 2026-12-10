# EXP03 design and current limitations

Variant A uses TRD, AD, RC, AC, RN and GW. Variant B uses the five shared
groups, preserves BPMN gateways and fixes their probabilities to the original
JSON values. Both methods retain Configuration G transformations, including
the four-level Morris gateway reference step of 0.6.

Morris uses a four-point grid; Sobol uses continuous uniformly distributed
latent coordinates within the same bounds. The resulting input distributions
are not identical. Calendar and resource-quantity discretization can map
different latent values to the same realized configuration.

For first/total-order Sobol, generate the six-group scrambled Saltelli
matrix; retain A, the shared group hybrids, and B from each block. Remove
gateway columns and the gateway hybrid row. The remaining block is the
standard five-group A, hybrids, B order. Because the retained coordinates
are a marginal projection of the scrambled base sequence, they retain the
uniform joint target; numerical quality and uncertainties still require
assessment. Second-order projection is not implemented.

Do not treat Sobol ST minus S1 as a pure pairwise interaction measure, and
do not treat Sobol indices as ground truth. Report statistical uncertainty,
ties, shared-group and all-active rankings, and independent scramble and
simulation-seed variability.

The BPIC 2012 technical pilot uses N4 Sobol designs, requiring 32 A and 28 B
new simulations at K1 if later approved. The previously validated 26 EXP02
T2 Morris outcomes remain in their original context for later offline
comparison; this step does not import recovery records or claim cross-version
reuse. The pilot has not been approved or run.

Full scientific plans include ACR, BPIC 2012, BPIC 2017 and Sepsis.
CallCenter is excluded for computational feasibility, not sensitivity
outcomes; general support remains. At T40/N32 with three sampling seeds and
one calendar seed, the gross cost is 12,000 simulations at K1 or 36,000 at K3.
Incremental savings
are conditional on exact compatibility and completed records; no historical
cross-version recovery import is implied. Larger sizes and K3 are not
automatically approved.

For four datasets, three sampling seeds and both variants, gross candidate
simulation counts are:

| Method and size | K1 | K3 |
|---|---:|---:|
| Morris T20 | 3,120 | 9,360 |
| Morris T40 | 6,240 | 18,720 |
| Morris T80 | 12,480 | 37,440 |
| Morris T160 | 24,960 | 74,880 |
| Sobol N16 | 2,880 | 8,640 |
| Sobol N32 | 5,760 | 17,280 |
| Sobol N64 | 11,520 | 34,560 |
| Sobol N128 | 23,040 | 69,120 |
| Sobol N256 | 46,080 | 138,240 |
| Sobol N512 | 92,160 | 276,480 |
| Sobol N1024 | 184,320 | 552,960 |
| Sobol N2048 | 368,640 | 1,105,920 |

These are cumulative gross requirements, not additive nested budgets or
verified reuse. The generic budget helper takes explicit dataset and seed
counts. Execution time, storage and memory must be checked separately.

The same four-dataset scope applies to the proposed EXP04 and EXP07 protocols.
EXP05 and EXP06 are optional; their scientific designs and executable
workflows are not defined and must not be inferred from the scope requirement.
