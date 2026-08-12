# SIMOD-Scylla Integration Implementation Guide

This guide explains the new SIMOD-Scylla integration features added to your sensitivity analysis tool, based on SimuBridge's architecture pattern.

---

## 📋 Overview

Your tool now supports a **3-layer architecture** for integrating SIMOD (process mining) and Scylla (simulation):

```
Layer 1: External Services (SIMOD HTTP API, Scylla JAR/HTTP)
    ↓
Layer 2: HTTP Clients & Adapters (simod_http_client, simod_adapter)
    ↓
Layer 3: Unified Data Format (SimulationConfig)
    ↓
Your Sensitivity Analysis Pipeline
```

### What Changed?
- **New:** SIMOD HTTP client for on-demand process discovery
- **New:** Unified configuration format (language/simulator-agnostic)
- **Improved:** Better separation of concerns (3-layer pattern)
- **Improved:** Easier to switch between Scylla JAR and HTTP API
- **Backward compatible:** Your existing Scylla JAR setup still works

---

## 🚀 Quick Start

### 1. Start SIMOD HTTP Server

```bash
# Option A: Docker (recommended)
docker run -p 8880:80 simod-http-cors:1.0.0

# Option B: From SimuBridge directory
cd C:\Users\Samira\Desktop\SimuBridge
docker-compose up simod
```

### 2. Run Example

```bash
cd backend
python examples/simod_scylla_example.py
```

This will:
- ✓ Check SIMOD connection
- ✓ Optionally run process discovery
- ✓ Convert output to unified format
- ✓ Show how to use with Scylla

### 3. Use in Your Code

```python
from src.integrations.simod_http_client import SimodHttpClient
from src.simulation_pipeline.adapters.simod_adapter import SimodAdapter

# Discover from event log
client = SimodHttpClient("http://localhost:8880")
json_path, bpmn_path = client.discover_from_log("my_event_log.xes")

# Convert to unified format
config = SimodAdapter.from_simod_json_file(json_path)

# Now use with your simulation pipeline
print(f"Process: {config.process_name}")
print(f"Cases: {config.num_cases}")
```

---

## 📁 File Structure

### New Files Created

```
backend/
├── src/
│   ├── integrations/
│   │   ├── __init__.py                    # Module exports
│   │   └── simod_http_client.py           # ✨ NEW: SIMOD HTTP client
│   │
│   └── simulation_pipeline/
│       └── adapters/
│           ├── __init__.py                # Module exports
│           └── simod_adapter.py           # ✨ NEW: Format converter
│
└── examples/
    └── simod_scylla_example.py            # ✨ NEW: Usage examples

SIMOD_SCYLLA_INTEGRATION_GUIDE.md          # ✨ NEW: Architecture reference
```

### Key New Modules

#### `backend/src/integrations/simod_http_client.py`
HTTP client to connect to SIMOD process mining service.

**Classes:**
- `SimodHttpClient` - Main client

**Methods:**
- `health_check()` - Check if SIMOD is available
- `discover_from_log(event_log_path)` - Run discovery
- `get_miner_status()` - Get current status

**Example:**
```python
from src.integrations.simod_http_client import SimodHttpClient

client = SimodHttpClient("http://localhost:8880")

if client.health_check():
    json_path, bpmn_path = client.discover_from_log("event_log.xes")
```

#### `backend/src/simulation_pipeline/adapters/simod_adapter.py`
Convert between different simulation formats.

**Classes:**
- `SimulationConfig` - Unified configuration dataclass
- `SimodAdapter` - SIMOD JSON → Unified Config converter

**Functions:**
- `unified_to_prosimos_json()` - Convert to Prosimos format
- `unified_to_scylla_config()` - Convert to Scylla format

**Example:**
```python
from src.simulation_pipeline.adapters.simod_adapter import (
    SimodAdapter,
    unified_to_scylla_config
)

# Load SIMOD JSON
config = SimodAdapter.from_simod_json_file("simod_output.json")

# Convert to Scylla
scylla_config = unified_to_scylla_config(config)
```

---

## 🔄 Integration Patterns

### Pattern 1: SIMOD Discovery → Simulation

```python
# Step 1: Discover model from event log
client = SimodHttpClient("http://localhost:8880")
json_path, bpmn_path = client.discover_from_log("event_log.xes")

# Step 2: Convert to unified format
config = SimodAdapter.from_simod_json_file(json_path)

# Step 3: Run sensitivity analysis
result = run_sensitivity_analysis(
    bpmn_path=bpmn_path,
    config=config,
    simulator="scylla"
)
```

### Pattern 2: Local SIMOD Files (Current)

```python
# Still works! Just load local .yml or JSON files
# No SIMOD HTTP needed
yml_path = "example_simod_inputs/BPIC_2012/2012_diff.yml"
json_path = "example_sensitivity_analysis_inputs/BPIC_2012/BPIC_2012_train.json"

config = SimodAdapter.from_simod_json_file(json_path)
# ... continue as normal
```

### Pattern 3: Future - Scylla HTTP API (Optional)

```python
# When ready to switch from JAR to HTTP API
from src.integrations.scylla_http_client import ScyllaClient

client = ScyllaClient("http://localhost:8080")
xes_output = client.simulate(
    bpmn_path="model.bpmn",
    config_xml=config_xml,
    num_cases=1000
)
```

---

## 🛠️ Using SIMOD HTTP in Your Pipeline

### Option A: Replace .yml Fallback (Recommended)

In `scylla_simulator.py`, instead of:
```python
# OLD: Fall back to .yml files
yml_files = list(simod_dir.glob("*.yml"))
if yml_files:
    sim_model_path = str(yml_files[0])
```

Use:
```python
# NEW: Discover via SIMOD HTTP
from src.integrations.simod_http_client import SimodHttpClient

try:
    client = SimodHttpClient("http://localhost:8880")
    json_path, _ = client.discover_from_log(event_log_path)
    config = SimodAdapter.from_simod_json_file(json_path)
    # ... use config for simulation
except:
    # Fall back to .yml if SIMOD not available
    yml_files = list(simod_dir.glob("*.yml"))
```

### Option B: Add to Flask Endpoint

In `app.py`:
```python
@app.route("/simulate", methods=["POST"])
def simulate():
    use_simod_discovery = request.form.get("use_simod_discovery", "false") == "true"
    
    if use_simod_discovery:
        # NEW: SIMOD discovery flow
        event_log = request.files['event_log']
        
        client = SimodHttpClient("http://localhost:8880")
        json_path = client.discover_from_log(...)
        config = SimodAdapter.from_simod_json_file(json_path)
        
        return run_simulation_pipeline(config=config)
    else:
        # Existing flow
        return run_simulation_pipeline(...)
```

---

## 📊 Architecture Comparison

### Current System (JAR-based)
```
Frontend
  ↓
Flask Backend
  ↓
[Sampling & Conversion]
  ↓
Scylla JAR subprocess
  ├─ java -jar scylla.jar --headless
  ├─ Generate XML config
  └─ Parse XES output
```

**Pros:** Simple, no external services needed
**Cons:** Not scalable, requires Java, blocking calls

### Improved System (With SIMOD HTTP)
```
Frontend
  ↓
Flask Backend
  ├─ SIMOD HTTP Client
  │  └─ POST /discover → SIMOD (port 8880)
  │     └─ Returns: JSON config + BPMN
  │
  ├─ [Sampling & Conversion]
  │  └─ Using unified format
  │
  └─ Scylla (JAR or future HTTP)
     └─ Run simulation
```

**Pros:** Decoupled, extensible, can be containerized
**Cons:** Requires SIMOD service running

### Full HTTP-based (Future - Optional)
```
Frontend
  ↓
Flask Backend
  ├─ SIMOD HTTP Client (port 8880)
  └─ Scylla HTTP Client (port 8080)
     └─ Both services can run elsewhere
```

**Pros:** Fully distributed, scalable, cloud-ready
**Cons:** More complex, requires multiple containers

---

## ✅ Deployment Options

### Option 1: Local JAR (Current - No Changes)
```bash
# Terminal 1: Start your Flask backend
python backend/app.py

# Terminal 2: Frontend (if needed)
npm run dev
```
✓ Scylla JAR still works as-is
✓ No SIMOD integration yet
✓ Good for local development

### Option 2: Local JAR + SIMOD HTTP (Recommended)
```bash
# Terminal 1: Start SIMOD
docker run -p 8880:80 simod-http-cors:1.0.0

# Terminal 2: Start Flask
python backend/app.py

# Terminal 3: Start frontend
npm run dev
```
✓ Adds process mining capability
✓ Keep Scylla JAR (works great)
✓ Ready for next phase

### Option 3: Full Docker (Future)
```bash
docker-compose up
```
✓ All services in containers
✓ Easy deployment
✓ Production-ready

---

## 🧪 Testing

### Test SIMOD Connection
```bash
python -c "
from src.integrations.simod_http_client import SimodHttpClient
client = SimodHttpClient('http://localhost:8880')
print('✓ Connected!' if client.health_check() else '✗ Not available')
"
```

### Test Adapter
```bash
python backend/src/simulation_pipeline/adapters/simod_adapter.py
```

### Run Examples
```bash
python backend/examples/simod_scylla_example.py
```

---

## 🔧 Troubleshooting

### Q: "Cannot connect to SIMOD at http://localhost:8880"
**A:** Start SIMOD:
```bash
docker run -p 8880:80 simod-http-cors:1.0.0
```

### Q: "ModuleNotFoundError: No module named 'src'"
**A:** Run from project root:
```bash
cd c:\Users\Samira\OneDrive - GJU\Desktop\...\bps_sensitivity_analysis
python backend/examples/simod_scylla_example.py
```

### Q: "Scylla JAR not found at ..."
**A:** Update path in `scylla_simulator.py`:
```python
SCYLLA_JAR = r"C:\Users\Samira\Downloads\scylla\scylla.jar"
```

### Q: XES parsing fails with SIMOD output
**A:** Ensure the XML model generator is working:
```python
from src.simulation_pipeline.simulation.scylla_model_generator import ScyllaModelGenerator
# Check scylla_model_generator.py for issues
```

---

## 📚 References

### Created Files
1. **SIMOD_SCYLLA_INTEGRATION_GUIDE.md** - Complete architecture guide
2. **backend/src/integrations/simod_http_client.py** - SIMOD HTTP client
3. **backend/src/simulation_pipeline/adapters/simod_adapter.py** - Format converter
4. **backend/examples/simod_scylla_example.py** - Practical examples
5. **This README** - Getting started guide

### Related Files
- `backend/app.py` - Flask endpoint to update
- `backend/src/simulation_pipeline/simulation/scylla_simulator.py` - Can use new adapters
- `EXPERIMENT_CONFIGURATIONS_20260802.md` - Your experiment config reference

### External Resources
- **SIMOD:** https://github.com/AutomatedProcessImprovement/Simod
- **Scylla:** https://github.com/bptlab/scylla
- **SimuBridge:** https://github.com/INSM-TUM/SimuBridge

---

## 🚦 Recommended Implementation Order

1. **Week 1:** Set up SIMOD HTTP (Docker)
   - [ ] Install Docker
   - [ ] Start SIMOD container
   - [ ] Test simod_http_client.py

2. **Week 2:** Integrate SIMOD discovery
   - [ ] Add SIMOD HTTP client to pipeline
   - [ ] Replace .yml fallback with discovery
   - [ ] Test with sample event logs

3. **Week 3:** Improve error handling
   - [ ] Add logging for discovery process
   - [ ] Handle SIMOD timeouts
   - [ ] Add retry logic

4. **Week 4+:** Optional enhancements
   - [ ] Containerize your app
   - [ ] Add Scylla HTTP API support
   - [ ] Deploy to production

---

## ❓ Questions?

If you need help:
1. Check `SIMOD_SCYLLA_INTEGRATION_GUIDE.md` for architecture details
2. Check `backend/examples/simod_scylla_example.py` for code examples
3. Review docstrings in `simod_http_client.py` and `simod_adapter.py`
4. Check SimuBridge repository for reference implementation

---

**Happy integrating! 🎉**
