# Sepsis — results NOT valid (experiments suspended)

`runs/fixes_sepsis_n16` (fixes branch a0d0259, N16, both variants) ran without errors, but only 761 of 384,000
(with gateways) and 687 of 336,000 (without) simulated cases reach the process end event (0.2%). The unchanged
Sepsis model shows the same (about 1 of 500 cases), while ACR, BPIC 2012 and BPIC 2017 complete every case.
Cause: the Sepsis model contains inclusive (OR) joins inside cycles, and Prosimos fires an OR-join only when no
token remains anywhere structurally upstream of it, so cases deadlock; the activities "ER Triage" and "IV Liquid"
never occur. The indices in `exports/` therefore describe a simulation artefact and must not be interpreted.
All Sepsis experiments are suspended while the model is investigated
(evidence: `../reports/EXP03_batch4_part1_results_2026-12-12.md`; investigation and recommendation: `../reports/Sepsis_investigation_2026-12-13.md`). The fixes themselves do not change simulation results
(`../BPIC_2012/runs/fixes_regression_bpic2012_n16`: identical to stage2).
