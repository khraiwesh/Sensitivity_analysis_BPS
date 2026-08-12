# Visual Architecture Guide: SIMOD-Scylla Integration

## 🏗️ System Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                        YOUR APPLICATION                         │
│                                                                 │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │                     Sensitivity Analysis                  │ │
│  │  - Sobol / Morris Sampling                               │ │
│  │  - Parameter Extraction                                  │ │
│  │  - Configuration Generation                             │ │
│  └────────────┬──────────────────────────────────────────────┘ │
│               │                                                 │
│  ┌────────────▼──────────────────────────────────────────────┐ │
│  │           Simulation Pipeline (Core)                      │ │
│  │  - Run samples with chosen simulator                     │ │
│  │  - Prosimos OR Scylla                                   │ │
│  │  - Extract KPIs from outputs                            │ │
│  └────────────┬──────────────────────────────────────────────┘ │
└───────────────┼──────────────────────────────────────────────────┘
                │
     ┌──────────▼────────────┐
     │  Choose Simulator     │
     └──────────┬────────────┘
          ┌─────┴─────┐
          │           │
    ┌─────▼────┐ ┌───▼────────┐
    │ Prosimos │ │   Scylla   │
    │(In-proc) │ │(JAR/HTTP)  │
    └──────────┘ └────────────┘
```

---

## 🔗 3-Layer Integration Architecture

### Layer 3: Your Code (Uses These)
```
Your Simulation Pipeline
      ▲
      │ Use unified config
      │
┌─────┴──────────────────────────────────────────────┐
│       3. Application Layer                         │
│  - run_simulation_pipeline()                       │
│  - simulate_samples()                              │
│  - Extract KPIs                                    │
└──────────────────────────────────────────────────────┘
```

### Layer 2: Adapters & Converters (NEW!)
```
┌─────────────────────────────────────────────────────┐
│   2. Conversion Layer (NEW)                         │
├─────────────────────────────────────────────────────┤
│ ┌────────────────┐         ┌────────────────┐     │
│ │ SIMOD Adapter  │         │ Format Converters │   │
│ │                │         │                    │   │
│ │• Parse SIMOD   │────────►│• To Prosimos      │  │
│ │  JSON          │         │• To Scylla        │  │
│ │• Extract       │         │• To Unified       │  │
│ │  gateways,     │         │                    │  │
│ │  resources     │         │                    │  │
│ │• Build         │         │                    │  │
│ │  SimConfig     │         │                    │  │
│ └────────────────┘         └────────────────────┘ │
└─────────────────────────────────────────────────────┘
      ▲                           ▲
      │                           │
      │                    Uses unified
      │                    SimulationConfig
      │
```

### Layer 1: External Services (NEW!)
```
┌──────────────────────────────────────────────────────┐
│   1. External Services Layer (NEW)                   │
├────────────────────────────────────────────────────────┤
│                                                        │
│  ┌────────────────────┐    ┌──────────────────────┐  │
│  │ SIMOD HTTP API     │    │  Scylla              │  │
│  │ (port 8880)        │    │  JAR (local)         │  │
│  │                    │    │  OR HTTP (port 8080) │  │
│  │ • Health check     │    │                      │  │
│  │ • Discover         │    │ • Run simulation     │  │
│  │ • Get status       │    │ • Parse XES          │  │
│  │ • Download results │    │ • Extract KPIs       │  │
│  └────────────────────┘    └──────────────────────┘  │
│                                                        │
└──────────────────────────────────────────────────────┘
```

---

## 📊 Data Flow Diagram

### Current Flow (JAR-only)
```
┌──────────────────┐
│  Input Files     │
├──────────────────┤
│ • BPMN model     │
│ • JSON config    │
│ • Cases list     │
│ • Seed           │
└────────┬─────────┘
         │
         ▼
┌──────────────────────────────────────────┐
│  Sampling (Sobol/Morris)                 │
│  Generates sample parameter sets         │
└────────┬─────────────────────────────────┘
         │
         ▼
┌──────────────────────────────────────────┐
│  For Each Sample:                        │
│  1. Convert to Scylla XML config        │
│  2. Run: java -jar scylla.jar            │
│  3. Parse XES output                    │
└────────┬─────────────────────────────────┘
         │
         ▼
┌──────────────────┐
│  KPI Results     │
│  (cycle time,    │
│   resource util, │
│   waiting time)  │
└──────────────────┘
```

### Enhanced Flow (With SIMOD HTTP)
```
┌──────────────────────┐        ┌──────────────────┐
│  Event Log (XES)     │        │  Input Files     │
├──────────────────────┤        ├──────────────────┤
│ Optional input for   │        │ • BPMN model     │
│ process discovery    │        │ • JSON config    │
│                      │        │ • Cases list     │
│                      │        │ • Seed           │
└────────┬─────────────┘        └────────┬─────────┘
         │                               │
         │  (NEW!)                       │
         ▼                               │
┌──────────────────────────────────────────┐
│  SIMOD HTTP API                          │
│  (port 8880 - Optional)                  │
│                                          │
│  1. Upload event log                    │
│  2. Poll for completion                 │
│  3. Download JSON + BPMN                │
└────────┬───────────────────────────────┘
         │  json_config + bpmn_model
         │  (or use uploaded)
         ▼
┌──────────────────────────────────────────┐
│  SIMOD Adapter (NEW!)                    │
│  Convert JSON → Unified SimulationConfig │
└────────┬────────────────────────────────┘
         │  SimulationConfig
         │  {gateways, resources, ...}
         ▼
┌──────────────────────────────────────────┐
│  Sampling (Sobol/Morris)                 │
│  Generates sample parameter sets         │
└────────┬─────────────────────────────────┘
         │
         ▼
┌──────────────────────────────────────────┐
│  For Each Sample:                        │
│  1. Convert config using unified format │
│  2. Run: java -jar scylla.jar (or HTTP) │
│  3. Parse XES output                    │
└────────┬─────────────────────────────────┘
         │
         ▼
┌──────────────────────┐
│  KPI Results         │
│  (cycle time,        │
│   resource util,     │
│   waiting time)      │
└──────────────────────┘
```

---

## 🔄 Component Interactions

```
┌─────────────────────────────────────────────────────────┐
│                  Backend (Flask)                        │
│                                                          │
│  /simulate endpoint                                    │
│      │                                                 │
│      ├─► [NEW] SimodHttpClient                        │
│      │         ├─ health_check()                      │
│      │         ├─ discover_from_log()                 │
│      │         └─ get_miner_status()                  │
│      │             │                                  │
│      │             ▼                                  │
│      │         SIMOD HTTP API (port 8880)            │
│      │         ├─ Process mining                     │
│      │         └─ Returns: JSON + BPMN              │
│      │                                               │
│      ├─► [NEW] SimodAdapter                          │
│      │         ├─ from_simod_json_file()             │
│      │         ├─ unified_to_scylla_config()         │
│      │         └─ unified_to_prosimos_json()         │
│      │                                               │
│      ├─► Run Sensitivity Analysis                    │
│      │   └─ Sampling + Parameter Conversion          │
│      │                                               │
│      └─► Simulator Selection                         │
│          ├─ Prosimos (in-process)                    │
│          └─ Scylla (JAR or HTTP)                     │
│              ├─ Java subprocess or                   │
│              └─ HTTP request (future)                │
│                  │                                   │
│                  ▼                                   │
│              Scylla Service                          │
│              ├─ JAR: C:\Users\...\scylla.jar         │
│              └─ HTTP: http://localhost:8080 (future) │
│                  │                                   │
│                  ▼                                   │
│              Output                                  │
│              ├─ XES event log                        │
│              └─ Simulation results                   │
└─────────────────────────────────────────────────────────┘
```

---

## 📦 Module Dependency Map

### Before (Your Current System)
```
app.py
  │
  └─► run_simulation_pipeline()
       │
       ├─► extract_parameters()
       ├─► run_sampling()
       ├─► convert_samples()
       │
       └─► simulate_samples()
            │
            └─► ScyllaSimulator (or ProsimosSimulator)
                 │
                 └─► subprocess.run(["java", "-jar", ...])
```

### After (With New Code)
```
app.py
  │
  ├─► [NEW] SimodHttpClient
  │    └─► SIMOD HTTP API
  │
  ├─► [NEW] SimodAdapter
  │    └─► Unified SimulationConfig
  │
  └─► run_simulation_pipeline()
       │
       ├─► extract_parameters()
       ├─► run_sampling()
       ├─► convert_samples()
       │
       └─► simulate_samples()
            │
            └─► ScyllaSimulator (or ProsimosSimulator)
                 │
                 ├─► subprocess.run(["java", "-jar", ...])
                 └─► [FUTURE] ScyllaHttpClient (port 8080)
```

---

## 🚀 Deployment Architecture

### Local Development (No Changes)
```
Your Machine
  │
  ├─ Flask Backend (port 5000)
  │   └─ Scylla JAR (subprocess)
  │
  └─ Frontend (port 3000)
```

### With SIMOD (Recommended)
```
Your Machine
  │
  ├─ Flask Backend (port 5000)
  │   └─ Can call SIMOD HTTP
  │
  ├─ Docker SIMOD (port 8880)
  │   └─ Process mining service
  │
  └─ Frontend (port 3000)
```

### Production (Optional - Future)
```
Cloud / Server
  │
  ├─ Flask Backend Container (port 5000)
  ├─ SIMOD Container (port 8880)
  ├─ Scylla Container (port 8080)
  └─ Frontend Container (port 3000)
```

---

## 🔀 Message Flow: Discovery to Simulation

```
User Interface
    │ 1. Upload event log OR select existing
    │
    ▼
Flask /simulate Endpoint
    │
    ├─ 2. Check: use_simod_discovery=true?
    │
    ├─► YES: SIMOD Flow
    │   │
    │   ├─ 3. Call: SimodHttpClient.discover_from_log()
    │   │
    │   ├─ 4. POST /discover → SIMOD (port 8880)
    │   │
    │   ├─ 5. SIMOD processes and returns:
    │   │   ├─ JSON config (simulation parameters)
    │   │   └─ BPMN model
    │   │
    │   ├─ 6. Call: SimodAdapter.from_simod_json_file()
    │   │
    │   └─ 7. Get: SimulationConfig (unified format)
    │
    ├─► NO: Legacy Flow
    │   │
    │   └─ 7. Use provided JSON directly
    │
    ▼
Sampling (Sobol/Morris)
    │ 8. Generate parameter samples
    │
    ▼
For Each Sample:
    │
    ├─ 9. Convert to Scylla XML config
    │
    ├─ 10. Call ScyllaSimulator.simulate()
    │
    ├─ 11. Run: java -jar scylla.jar
    │      OR: POST → Scylla HTTP (future)
    │
    ├─ 12. Scylla generates XES log
    │
    ├─ 13. XESParser extracts KPIs
    │
    └─ 14. Store results
    
    ▼
Analysis
    │ 15. Merge KPIs
    │ 16. Compute Sobol/Morris indices
    │ 17. Generate visualizations
    │
    ▼
User Interface
    │ 18. Display results
    │
    └─ End
```

---

## 💾 File Organization

```
backend/
│
├─ app.py (MAIN ENTRY POINT)
│
├─ src/
│   │
│   ├─ integrations/ (NEW LAYER 1)
│   │  ├─ __init__.py
│   │  └─ simod_http_client.py ◄── SIMOD HTTP
│   │
│   └─ simulation_pipeline/
│      │
│      ├─ adapters/ (NEW LAYER 2)
│      │  ├─ __init__.py
│      │  └─ simod_adapter.py ◄── Format Conversion
│      │
│      ├─ extract_parameters/
│      ├─ sampling/
│      ├─ convert_samples/
│      │
│      └─ simulation/ (LAYER 3 - YOUR CODE)
│         ├─ simulate_samples.py
│         ├─ scylla_simulator.py
│         └─ prosimos_simulator.py
│
└─ examples/
   └─ simod_scylla_example.py (LEARN HERE)
```

---

## 🎯 Key Takeaways

### What Changed?
1. **Added HTTP client** to connect to SIMOD
2. **Added adapter layer** to convert formats
3. **Unified data model** for better integration

### What Stayed the Same?
- ✓ Scylla JAR still works
- ✓ Sensitivity analysis pipeline unchanged
- ✓ Your existing code fully compatible

### What You Can Do Now?
- Use SIMOD for process discovery (optional)
- Add more simulators easily (just write adapter)
- Move to containerized deployment (future)
- Scale horizontally with microservices (future)

---

## 📚 Quick Reference

| Component | Location | Purpose |
|-----------|----------|---------|
| SIMOD HTTP Client | `src/integrations/simod_http_client.py` | Connect to SIMOD service |
| SIMOD Adapter | `src/simulation_pipeline/adapters/simod_adapter.py` | Convert formats |
| Simulation Config | `adapters/simod_adapter.py:SimulationConfig` | Unified data format |
| Examples | `backend/examples/simod_scylla_example.py` | Learn how to use |
| Guide | `SIMOD_SCYLLA_INTEGRATION_GUIDE.md` | Architecture details |
| README | `SIMOD_SCYLLA_INTEGRATION_README.md` | Getting started |

---

**This architecture lets you easily integrate SIMOD discovery with Scylla simulation, following industry best practices! 🎉**
