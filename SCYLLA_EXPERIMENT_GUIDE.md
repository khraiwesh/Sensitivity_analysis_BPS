# Complete Setup & Execution Guide for All Scylla Experiments

## Overview
- **Total Experiments**: 40 (5 seeds × 4 sample sizes × 2 analysis types)
- **Estimated Duration**: 52-57 hours
- **Best to run**: Overnight or over a weekend

## Pre-flight Checklist ✓

### 1. Install Scylla
```powershell
cd "c:\Users\Samira\OneDrive - GJU\Desktop\PhD Progress -Submissions\Sensitivity Analysis\bps_sensitivity_analysis"
.\venv\Scripts\activate
pip install git+https://github.com/bptlab/scylla.git
python -c "import scylla; print('✓ Scylla ready')"
```

### 2. Verify Backend URL
The script uses `http://localhost:5000` by default. If you use a different port/host, modify the script.

### 3. Check Input Files Exist
```powershell
dir example_sensitivity_analysis_inputs\BPIC_2012\
# Should show:
#   BPIC_2012_train.bpmn
#   BPIC_2012_train.json
```

---

## Execution Instructions

### Terminal 1: Start Flask Backend
```powershell
cd backend
python app.py

# Wait for message:
# * Running on http://127.0.0.1:5000
# Press Ctrl+C to stop later
```

### Terminal 2: Run All Experiments
```powershell
cd "c:\Users\Samira\OneDrive - GJU\Desktop\PhD Progress -Submissions\Sensitivity Analysis\bps_sensitivity_analysis"

# Run the automated script
.\run_all_scylla_experiments.ps1

# Or with custom parameters:
.\run_all_scylla_experiments.ps1 -BackendUrl "http://localhost:5000" -BpicDataset "BPIC_2012"
```

---

## What the Script Does

**Automatically runs in this order:**

### Phase 1: MORRIS Analysis (5 seeds × 4 sample sizes = 20 experiments)
```
Morris_Seed42_Samples128    → ~1.0 hour
Morris_Seed42_Samples256    → ~1.5 hours
Morris_Seed42_Samples512    → ~3.0 hours
Morris_Seed42_Samples1024   → ~6.0 hours
Morris_Seed123_Samples128   → ~1.0 hour
... (20 total)
```

### Phase 2: SOBOL Analysis (5 seeds × 4 sample sizes = 20 experiments)
```
Sobol_Seed42_Samples128     → ~1.0 hour
Sobol_Seed42_Samples256     → ~1.5 hours
Sobol_Seed42_Samples512     → ~3.0 hours
Sobol_Seed42_Samples1024    → ~6.0 hours
Sobol_Seed123_Samples128    → ~1.0 hour
... (20 total)
```

---

## Monitoring Progress

### Real-time Console Output
```
[1/40] 2026-08-05 14:30:00 - Morris_Seed42_Samples128
✓ COMPLETED - Morris_Seed42_Samples128

[2/40] 2026-08-05 15:35:00 - Morris_Seed42_Samples256
✓ COMPLETED - Morris_Seed42_Samples256
...
```

### Log File
The script creates: `scylla_experiments_log.txt`
```powershell
# Watch the log in real-time
Get-Content -Path scylla_experiments_log.txt -Tail 50 -Wait
```

---

## Results Location

After all experiments complete:
```
docker_build/output/simulation_and_sensitivity_analysis_outputs/
├── Simulation and Sensitivity Analysis Results 20260805_143000/
├── Simulation and Sensitivity Analysis Results 20260805_153500/
├── Simulation and Sensitivity Analysis Results 20260805_163000/
├── ... (40 folders total)
└── ...
```

Each folder contains:
- `user_config.json` - Experiment parameters (seed, samples, etc.)
- `samples/` - Sampled configurations
- `simulation_results/` - Raw simulation data
- `sensitivity_analysis_outputs/` - Analysis results (Morris indices, Sobol indices)

---

## Expected Timeline

```
Day 1:
  14:00 - Start script
  14:30-22:00 - Phase 1: MORRIS (8.5 hours for ~20 experiments)

Day 2:
  22:00-06:00 (next day) - Phase 2: SOBOL (8 hours for ~20 experiments)
  06:00 - All experiments complete! ✓
```

---

## Important Notes

⚠️ **Do NOT close the backend terminal** while experiments are running
⚠️ **Do NOT interrupt the script** - let it run to completion
⚠️ **Requires stable internet** (if Scylla needs to fetch resources)
✅ **You can monitor from a separate terminal** (use `Get-Content` on the log file)

---

## After Experiments Complete

### Analysis Script (Coming Next)
I can create a script to:
1. Aggregate all 40 results
2. Compare Morris vs Sobol across all seeds
3. Analyze impact of sample size on convergence
4. Generate visualizations and summary statistics

---

## Troubleshooting

**Q: Script stops after a few experiments?**
A: Check the log file for errors. Backend might have crashed.

**Q: Experiments running very slowly?**
A: Scylla or system overloaded. Stop other applications. Consider running with fewer samples.

**Q: Want to stop early?**
A: Press Ctrl+C in Terminal 2. Completed experiments are saved.

---

## Ready to Start?

✅ Run **Terminal 1**: `python app.py` (backend)
✅ Run **Terminal 2**: `.\run_all_scylla_experiments.ps1` (automation)
✅ Grab coffee/tea - it'll be running for ~52 hours!

After completion, I can help you analyze the results and compare with Prosimos.
