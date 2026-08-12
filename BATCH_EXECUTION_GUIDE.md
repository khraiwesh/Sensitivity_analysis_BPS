# Batch Execution Guide - All 5 Batches

## Overview

Your 320 experiments are divided into **5 manageable batches**, one per seed:
- Each batch: **64 experiments** (8 sample sizes × 4 case volumes × 2 analysis types)
- Each batch: **~40-50 hours** (2 days)
- Total: **5 batches × 2 days = 10 days**

---

## Batch Breakdown

| Batch | Seed | Experiments | Duration | Log File |
|-------|------|-------------|----------|----------|
| **1** | 100 | 64 | 40-50 hrs | `batch_1_seed100_log.txt` |
| **2** | 123 | 64 | 40-50 hrs | `batch_2_seed123_log.txt` |
| **3** | 456 | 64 | 40-50 hrs | `batch_3_seed456_log.txt` |
| **4** | 789 | 64 | 40-50 hrs | `batch_4_seed789_log.txt` |
| **5** | 999 | 64 | 40-50 hrs | `batch_5_seed999_log.txt` |

---

## Step-by-Step Execution

### **BEFORE YOU START: One-Time Setup**

```powershell
# 1. Install Scylla
cd "c:\Users\Samira\OneDrive - GJU\Desktop\PhD Progress -Submissions\Sensitivity Analysis\bps_sensitivity_analysis"
.\venv\Scripts\activate
pip install git+https://github.com/bptlab/scylla.git
python -c "import scylla; print('✓ Scylla ready')"

# 2. Disable sleep
powercfg /change monitor-timeout-ac 0
powercfg /change disk-timeout-ac 0
powercfg /change standby-timeout-ac 0

# 3. Verify input files exist
dir example_sensitivity_analysis_inputs\BPIC_2012\
```

---

## Batch 1: Seed 100

### **Start Backend (Keep Running)**
```powershell
# Terminal 1
cd backend
python app.py
# Output: * Running on http://127.0.0.1:5000
```

### **Run Batch 1**
```powershell
# Terminal 2
cd "c:\Users\Samira\OneDrive - GJU\Desktop\PhD Progress -Submissions\Sensitivity Analysis\bps_sensitivity_analysis"
.\run_batch_1_seed100.ps1
```

### **Monitor Progress**
```powershell
# Terminal 3 (optional)
Get-Content -Path batch_1_seed100_log.txt -Tail 50 -Wait
```

**Expected completion: ~2 days from start**

---

## Batch 2: Seed 123

Once Batch 1 completes:

```powershell
# Terminal 2 (same backend still running)
.\run_batch_2_seed123.ps1

# Monitor:
Get-Content -Path batch_2_seed123_log.txt -Tail 50 -Wait
```

**Expected completion: ~2 more days**

---

## Batch 3: Seed 456

Once Batch 2 completes:

```powershell
# Terminal 2
.\run_batch_3_seed456.ps1

# Monitor:
Get-Content -Path batch_3_seed456_log.txt -Tail 50 -Wait
```

**Expected completion: ~2 more days**

---

## Batch 4: Seed 789

Once Batch 3 completes:

```powershell
# Terminal 2
.\run_batch_4_seed789.ps1

# Monitor:
Get-Content -Path batch_4_seed789_log.txt -Tail 50 -Wait
```

**Expected completion: ~2 more days**

---

## Batch 5: Seed 999

Once Batch 4 completes:

```powershell
# Terminal 2
.\run_batch_5_seed999.ps1

# Monitor:
Get-Content -Path batch_5_seed999_log.txt -Tail 50 -Wait
```

**Expected completion: ~2 more days**

---

## ✅ Final Checklist per Batch

After each batch completes, check:

```powershell
# 1. Verify batch log shows "COMPLETE"
Get-Content -Path batch_X_seedYYY_log.txt | Select-Object -Last 10

# 2. Check new results folders created
Get-ChildItem -Path docker_build/output/simulation_and_sensitivity_analysis_outputs/ | Sort-Object -Property LastWriteTime -Descending | Select-Object -First 10

# 3. Count experiments (should have new folders)
(Get-ChildItem -Path docker_build/output/simulation_and_sensitivity_analysis_outputs/).Count
```

---

## 📅 Suggested Timeline

```
Week 1:
  Mon 14:00 - Fri 18:00  : Batch 1 (Seed 100) ✓

Week 2:
  Mon 14:00 - Fri 18:00  : Batch 2 (Seed 123) ✓

Week 3:
  Mon 14:00 - Fri 18:00  : Batch 3 (Seed 456) ✓

Week 4:
  Mon 14:00 - Fri 18:00  : Batch 4 (Seed 789) ✓

Week 5:
  Mon 14:00 - Fri 18:00  : Batch 5 (Seed 999) ✓

All 320 experiments complete in 5 weeks!
```

---

## If a Batch Fails

**Option 1: Restart the batch**
```powershell
# Just run the batch script again
.\run_batch_X_seedYYY.ps1
```

**Option 2: Check backend**
```powershell
# Backend might have crashed
Get-Process | Where-Object {$_.ProcessName -like "*python*"}
# If not running, restart it:
cd backend && python app.py
```

**Option 3: Check network**
```powershell
# Verify backend is still accessible
curl http://localhost:5000/
```

---

## Results Location

After all 5 batches complete:
```
docker_build/output/simulation_and_sensitivity_analysis_outputs/
├── Batch 1 results (64 folders)
├── Batch 2 results (64 folders)
├── Batch 3 results (64 folders)
├── Batch 4 results (64 folders)
└── Batch 5 results (64 folders)
Total: 320 folders with comprehensive Scylla results!
```

---

## Key Benefits of Batch Approach

✅ **Manageable chunks** - 2 days per batch vs 8-10 days continuous  
✅ **Better monitoring** - Can verify each batch  
✅ **Error recovery** - Restart only failing batch  
✅ **Flexibility** - Run on different schedules  
✅ **Computer friendly** - Can reboot between batches  

---

## Ready to Start?

1. Do the one-time setup above
2. Start **Terminal 1** with backend: `python app.py`
3. Start **Terminal 2** with Batch 1: `.\run_batch_1_seed100.ps1`
4. Come back in 2 days for Batch 2
5. Repeat for Batches 3-5

**Good luck with your 320 experiments!** 🚀
