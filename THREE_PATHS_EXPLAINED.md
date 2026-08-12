# 🎯 Three Ways to Use the New Code

Pick the path that works for you:

---

## 🟢 Path 1: Do Nothing (Recommended Now)

**Time Required:** 0 minutes
**Docker Required:** No
**Risk:** None (no changes)

```bash
# Just keep doing what you're doing
python backend/app.py
```

### What Stays The Same
- ✓ Your Scylla JAR works
- ✓ Your Python code works
- ✓ All outputs work
- ✓ No Docker needed
- ✓ No changes anywhere

### When To Choose This
- You're happy with current setup
- Not interested in refactoring
- Want minimal risk
- Don't need process discovery

### Status
**✅ Recommended for this week**

---

## 🟡 Path 2: Better Code Organization (No Docker)

**Time Required:** 30 minutes
**Docker Required:** No
**Risk:** Low (backward compatible)

```bash
# Test the new code
python backend/examples/simod_scylla_example_no_docker.py

# Then optionally update your pipeline to use SimulationConfig
# from src.simulation_pipeline.adapters.simod_adapter import SimulationConfig
```

### What Changes
- ✓ Import `SimulationConfig` class
- ✓ Use unified format (type-safe)
- ✓ Better code organization
- ✓ Easier to extend for future
- ✓ Still works with Scylla JAR

### What Stays The Same
- ✓ Your Scylla JAR works
- ✓ Output format unchanged
- ✓ All existing scripts work
- ✓ No Docker needed
- ✓ Fully backward compatible

### Code Example
```python
from src.simulation_pipeline.adapters.simod_adapter import (
    SimulationConfig,
    unified_to_scylla_config
)

# Create config
config = SimulationConfig(
    process_name="BPIC_2012",
    start_time="2020-01-01",
    end_time="2020-12-31",
    num_cases=1000,
    seed=100,
    gateway_probabilities={},
    task_resources={},
    resource_profiles={},
    arrival_distribution={"type": "exponential"}
)

# Convert to Scylla format
scylla_config = unified_to_scylla_config(config)

# Use existing simulator
# simulator.simulate(bpmn_path, json_path, ...)
```

### When To Choose This
- Want better code organization
- Like type safety
- Planning to extend later
- Don't need Docker now

### Status
**✅ Ready to try - runs successfully**

---

## 🔴 Path 3: Full Integration (With Docker)

**Time Required:** 2 hours
**Docker Required:** Yes
**Risk:** Medium (requires Docker setup)

```bash
# Install Docker Desktop (if not already)
# https://www.docker.com/products/docker-desktop/

# Start SIMOD HTTP (runs in container)
docker run -p 8880:80 simod-http-cors:1.0.0

# Test full integration
python backend/examples/simod_scylla_example.py

# Use full SIMOD integration
from src.integrations.simod_http_client import SimodHttpClient

client = SimodHttpClient(simod_url="http://localhost:8880")
config = client.discover_from_log("event_log.csv")
```

### What Changes
- ✓ Install Docker Desktop
- ✓ SIMOD HTTP container running
- ✓ Automatic process discovery
- ✓ Full integration pipeline
- ✓ End-to-end automation

### New Features
- ✓ Discover BPMN from event logs
- ✓ Discover parameters automatically
- ✓ No manual configuration needed
- ✓ Containerized reproducibility
- ✓ Export-ready pipeline

### Code Example
```python
from src.integrations.simod_http_client import SimodHttpClient

client = SimodHttpClient()

# Check connection
health = client.health_check()
print(f"SIMOD status: {health}")

# Discover from event log
event_log_path = "BPIC_2012_train.csv"
config = client.discover_from_log(event_log_path)

# Now use the discovered config
from src.simulation_pipeline.adapters.simod_adapter import unified_to_scylla_config

scylla_config = unified_to_scylla_config(config)

# Run sensitivity analysis with discovered parameters
from src.sensitivity_analysis.run_sensitivity_analysis import run_sensitivity_analysis

result = run_sensitivity_analysis(
    config=scylla_config,
    is_sobol=True,
    n_samples=32
)
```

### When To Choose This
- Need automatic process discovery
- Have event logs to mine
- Want end-to-end automation
- Have Docker Desktop available
- Planning production use

### Status
**⏸️ For future - requires Docker setup**

---

## Quick Decision Matrix

| Need | Path 1 | Path 2 | Path 3 |
|------|--------|--------|--------|
| **Working pipeline now** | ✅ Yes | ✅ Yes | ✅ Yes |
| **Docker required** | No | No | **Yes** |
| **Time to implement** | 0 min | 30 min | 2 hours |
| **Code organization** | Current | Better | Best |
| **Process discovery** | Manual | Manual | Auto |
| **Type safety** | No | Yes | Yes |
| **Backward compat** | N/A | ✅ Yes | ✅ Yes |

---

## Recommended Timeline

### This Week
- Choose Path 1 or 2
- Path 1: Keep current setup ✅
- Path 2: Try example without Docker ✅

### Next Week (Optional)
- If Path 2: Start refactoring to use SimulationConfig
- If Path 1: Stay as-is

### Next Month (Optional)
- Consider Path 3 if you have event logs
- Install Docker Desktop
- Try SIMOD HTTP integration

### Never (If You Don't Want)
- Path 3 is completely optional
- You can use Path 1 forever
- Everything works perfectly

---

## How To Switch Paths

### From Path 1 → Path 2
1. Run: `python backend/examples/simod_scylla_example_no_docker.py`
2. See it works
3. Gradually refactor your code
4. Test backwards compatibility

### From Path 1/2 → Path 3
1. Install Docker Desktop
2. Run: `docker run -p 8880:80 simod-http-cors:1.0.0`
3. Run: `python backend/examples/simod_scylla_example.py`
4. Update your pipeline

### Back Down A Path
- All paths are backward compatible
- Can always go back to earlier path
- No data loss
- No permanent changes

---

## Your Current Status

```
📍 You are here: Path 1 (Current Setup)

✅ Scylla JAR: Working
✅ Sensitivity Analysis: Working
✅ Prosimos: Available
✅ All Existing Code: Works

Available Upgrades:
   🟡 Path 2: Code organization (optional)
   🔴 Path 3: Process discovery (optional)
```

---

## Bottom Line

**Pick what works for you:**

1. **Happy with current setup?** → Stay on Path 1 ✅
2. **Want better code?** → Try Path 2 (no Docker) ✅
3. **Want automation?** → Eventually Path 3 (Docker) ⏸️

**No Docker errors. No breaking changes. You're safe either way.**

---

## Questions?

- **Why Docker error?** → SIMOD is optional (Path 3), not needed for Path 1/2
- **Do I need to change anything?** → No, unless you want to
- **Can I use Path 2 now?** → Yes! Run the no-Docker example
- **When should I use Path 3?** → When you have event logs and want automation

See the other guide files for more details! 📚
