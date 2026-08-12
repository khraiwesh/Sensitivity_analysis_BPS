# Simulation Run Configurations - 20260802T130551Z-1-001

This document summarizes the configurations used in the simulation runs from:  
`C:\Users\Samira\Desktop\Sensitivity analysis results\SIMU Runs-20260802T130551Z-1-001\SIMU Runs`

---

## Summary Overview

**Timestamp:** 2026-08-02 13:05:51 UTC  
**Two Main Datasets:** BPIC_2012 and BPIC_2017  
**Analysis Method:** Sobol Sensitivity Analysis  
**Seed:** 100

---

## Configuration 1: BPIC_2012 (5 Replications, 10 Different Cases)

### Sensitivity Analysis Settings (`user_config.json`)
```json
{
  "is_sobol": true,
  "is_groups": true,
  "is_gateway": true,
  "is_arrival_distribution": true,
  "is_arrival_calendar": true,
  "is_tasks_resources": true,
  "is_resource_calendars": true,
  "is_resource_numbers": true,
  "n_samples": 32,
  "calc_second_order": false,
  "replication_runs": 5,
  "cases_list": [50, 100, 200, 300, 500, 1000, 2000, 3000, 4000, 5000],
  "simulation_results_folder": "output/simulation_and_sensitivity_analysis_outputs/BPIC_2012_5_replications_10_different_cases",
  "seed": 100
}
```

### Sobol Analysis Settings (`sa_config.json`)
- **Method:** Sobol (Global Sensitivity Analysis)
- **Number of Variables:** 27
- **Groups Analysis:** Enabled
- **Second Order:** Disabled
- **Groups Analyzed:**
  - Gateways (22 variables: Gateway_1 through Gateway_22)
  - Tasks and Resources Distributions
  - Arrival Calendar
  - Resource Calendars
  - Arrival Distribution
  - Resource Numbers

- **Parameter Bounds:** All parameters bounded [0.05, 0.95]
- **Sample Scaling:** Enabled

### Test Cases
- **Number of Different Cases:** 10
- **Case Sizes:** 50, 100, 200, 300, 500, 1000, 2000, 3000, 4000, 5000 cases
- **Replications per Case:** 5

### Results Location
- Sensitivity Analysis Inputs: `sensitivity_analysis_inputs/run_avg_*_cases/`
- Simulation Results: `simulation_results/`

---

## Configuration 2: BPIC_2017 (5 Replications, 12 Different Cases)

### Sensitivity Analysis Settings (`user_config.json`)
```json
{
  "is_sobol": true,
  "is_groups": true,
  "is_gateway": true,
  "is_arrival_distribution": true,
  "is_arrival_calendar": true,
  "is_tasks_resources": true,
  "is_resource_calendars": true,
  "is_resource_numbers": true,
  "n_samples": 32,
  "calc_second_order": false,
  "replication_runs": 5,
  "cases_list": [50, 100, 200, 300, 500, 1000, 2000, 3000, 4000, 5000, 6000, 7000],
  "simulation_results_folder": "output/simulation_and_sensitivity_analysis_outputs/BPIC_2017_5_replications_12_different_cases",
  "seed": 100
}
```

### Test Cases
- **Number of Different Cases:** 12
- **Case Sizes:** 50, 100, 200, 300, 500, 1000, 2000, 3000, 4000, 5000, 6000, 7000 cases
- **Replications per Case:** 5

---

## Experiment Structure

The results are organized in these folders:

### 1. **Cases and Replications**
   - `BPIC_2012_5_replications_10_different_cases/`
     - Contains sensitivity analysis inputs for each case size
     - Contains simulation results
   - `BPIC_2017_5_replications_12_different_cases/`

### 2. **Final Results** (Step-by-step breakdown)
   - **Step 1-2:**
     - `with gateways/` - Sobol analysis with gateway parameters included
     - `without gateways/` - Sobol analysis without gateway parameters
   - **Step 3:** (Additional analysis)
   - **Step 4:** (Continued analysis)

### 3. **Parameter Groupings**
   - **Bloat/** - Analysis focusing on bloat metrics
   - **Dummy/** - Dummy parameter analysis
   - **Parameter Label Shift/** - Parameter sensitivity with label shifts
   - **Uncoupled/** - Uncoupled analysis
   - **Proving that no randomness except gateways/** - Validation experiments

---

## Key Parameters to Replicate

To repeat these experiments, use these settings:

1. **Sobol Sampling:**
   - `n_samples: 32`
   - `seed: 100`
   - `calc_second_order: false`

2. **Analysis Groups:**
   - Gateway probabilities (22 gateways)
   - Arrival distribution
   - Arrival calendar
   - Tasks and resources distributions
   - Resource calendars
   - Resource numbers

3. **Case Configurations:**
   - **BPIC_2012:** 10 different case sizes (50-5000)
   - **BPIC_2017:** 12 different case sizes (50-7000)

4. **Replication Strategy:**
   - 5 replications per case size
   - Random seed: 100

---

## Generated Outputs

For each configuration (BPIC_2012 and BPIC_2017), the following outputs were generated:

1. **Sensitivity Analysis Indices:** Sobol S1 (first-order) and ST (total-order) indices
2. **Grouped Analysis:** Aggregated sensitivities by parameter group
3. **Step-by-Step Results:** Progressive analysis removing/adding parameters
4. **Figures and Summaries:** Excel files with visualizations and results

### Output Files Generated:
- `figures_step_1-2.xlsx` - Step 1-2 figures
- `figures_step_3.xlsx` - Step 3 figures
- `figures_step_4.xlsx` - Step 4 figures
- `figures_step_5.xlsx` - Step 5 figures
- `figures_validity.xlsx` - Validity check figures
- `all figures.docx` - Compiled report
- `sobol_final_summary.csv` - Final Sobol indices summary

---

## How to Repeat These Experiments

1. **Prepare Input Files:**
   - Ensure BPIC_2012 and BPIC_2017 training data are available

2. **Run Sensitivity Analysis with these parameters:**
   ```python
   config = {
       "is_sobol": True,
       "is_groups": True,
       "n_samples": 32,
       "seed": 100,
       "calc_second_order": False,
       "replication_runs": 5,
       "cases_list": [50, 100, 200, 300, 500, 1000, 2000, 3000, 4000, 5000]  # for BPIC_2012
       # OR: [50, 100, 200, 300, 500, 1000, 2000, 3000, 4000, 5000, 6000, 7000]  # for BPIC_2017
   }
   ```

3. **Execute the Pipeline:**
   - Run `run_sensitivity_analysis.py` with the configurations above
   - Process results through the step-by-step analysis scripts

---

## Notes
- All parameter ranges are normalized to [0.05, 0.95]
- Group-based analysis is enabled for easier interpretation
- Gateway sensitivity is separately analyzed to show its importance
