# SIMOD-to-Scylla Integration Guide
## How to Connect Your Sensitivity Analysis Tool to SIMOD + Scylla (SimuBridge Pattern)

---

## Current Architecture vs. SimuBridge Pattern

### Your Current System
```
Flask Backend
  ↓
[Sensitivity Analysis Pipeline]
  ├─ Sample parameters (Sobol/Morris)
  ├─ Convert to Scylla XML (from JSON)
  └─ Run LOCAL Scylla JAR via subprocess
      ├─ java -jar scylla.jar --headless
      └─ Parse XES output
```

**Issues:**
- ❌ No SIMOD integration (uses pre-existing .yml files as fallback)
- ❌ Requires local JAR installation + Java
- ❌ Blocking subprocess calls (synchronous)
- ❌ Not scalable (single machine only)

---

### SimuBridge Pattern (Better for Integration)
```
Web Frontend (React)
  ↓
Backend API
  ├─ SIMOD HTTP Client
  │  ├─ POST /simulate → SIMOD HTTP API (port 8880)
  │  └─ Receives: JSON config + BPMN model
  │
  └─ Scylla HTTP Client
     ├─ POST /simulate → Scylla HTTP API (port 8080)
     └─ Receives: XES event log
```

**Benefits:**
- ✅ Decoupled services (can run on different machines)
- ✅ HTTP-based (REST API easier to manage)
- ✅ Reusable components (SIMOD for discovery, Scylla for simulation)
- ✅ Container-ready (Docker deployment)

---

## 3-Layer Integration Architecture

### Layer 1: Data Model (Unified Format)
Create a unified internal format that both SIMOD and Scylla can convert to/from:

```python
# backend/src/common/models.py
from dataclasses import dataclass
from typing import List, Dict, Any

@dataclass
class SimulationConfig:
    """Unified simulation configuration (language-agnostic)"""
    process_name: str
    start_time: str
    end_time: str
    num_cases: int
    
    # Parameters
    gateway_probabilities: Dict[str, List[float]]  # gateway_id → probabilities
    task_resources: Dict[str, List[str]]           # task_id → resource_ids
    resource_profiles: Dict[str, Dict[str, Any]]   # resource_id → profile
    arrival_distribution: Dict[str, Any]
    
    @classmethod
    def from_simod_json(cls, simod_json: Dict) -> "SimulationConfig":
        """Convert SIMOD JSON format to unified config"""
        return cls(
            process_name=simod_json.get("process_name", "Process"),
            start_time=simod_json.get("start_time", "2020-01-01"),
            end_time=simod_json.get("end_time", "2020-12-31"),
            num_cases=simod_json.get("num_cases", 1000),
            gateway_probabilities=simod_json.get("gateway_probabilities", {}),
            task_resources=simod_json.get("task_resources", {}),
            resource_profiles=simod_json.get("resource_profiles", {}),
            arrival_distribution=simod_json.get("arrival_distribution", {}),
        )
    
    def to_scylla_config(self) -> Dict[str, Any]:
        """Convert unified config to Scylla XML format"""
        return {
            "simulation": {
                "seed": 100,
                "start_time": self.start_time,
                "end_time": self.end_time,
                "num_cases": self.num_cases,
            },
            "parameters": {
                "gateways": self.gateway_probabilities,
                "resources": self.resource_profiles,
                "arrivals": self.arrival_distribution,
            }
        }
```

---

### Layer 2: External Service Clients

#### Option A: SIMOD HTTP Integration (Recommended)
```python
# backend/src/integrations/simod_client.py
import requests
from typing import Tuple
from pathlib import Path

class SimodClient:
    """HTTP client for SIMOD process mining service"""
    
    def __init__(self, simod_url: str = "http://localhost:8880"):
        self.simod_url = simod_url
        self.timeout = 600  # 10 minutes for mining
    
    def discover_model(self, event_log_path: str) -> Tuple[str, str]:
        """
        Run SIMOD process mining on event log.
        
        Parameters
        ----------
        event_log_path : str
            Path to event log file (.xes, .csv, etc.)
        
        Returns
        -------
        Tuple[str, str]
            (json_config_path, bpmn_model_path) - paths to generated files
        """
        try:
            # Upload event log to SIMOD
            with open(event_log_path, 'rb') as f:
                files = {'log': f}
                response = requests.post(
                    f"{self.simod_url}/discovery",
                    files=files,
                    timeout=self.timeout
                )
            
            if response.status_code != 200:
                raise RuntimeError(f"SIMOD discovery failed: {response.text}")
            
            result = response.json()
            json_config = result.get('json_config')
            bpmn_model = result.get('bpmn_model')
            
            print(f"✓ SIMOD discovery complete")
            print(f"  JSON: {json_config}")
            print(f"  BPMN: {bpmn_model}")
            
            return json_config, bpmn_model
        
        except requests.ConnectionError:
            print(f"✗ Cannot connect to SIMOD at {self.simod_url}")
            print(f"  Start SIMOD: docker-compose up simod")
            raise
```

#### Option B: Scylla HTTP Integration (Future Enhancement)
```python
# backend/src/integrations/scylla_client.py
import requests
from pathlib import Path

class ScyllaClient:
    """HTTP client for Scylla simulation service"""
    
    def __init__(self, scylla_url: str = "http://localhost:8080"):
        self.scylla_url = scylla_url
        self.timeout = 300  # 5 minutes per simulation
    
    def simulate(self, bpmn_path: str, config_xml: str, num_cases: int) -> str:
        """
        Run simulation on Scylla HTTP API.
        
        Parameters
        ----------
        bpmn_path : str
            Path to BPMN model
        config_xml : str
            XML configuration as string
        num_cases : int
            Number of cases to simulate
        
        Returns
        -------
        str
            XES event log output
        """
        try:
            files = {
                'bpmn': open(bpmn_path, 'rb'),
                'config': ('config.xml', config_xml)
            }
            data = {
                'num_cases': num_cases,
                'output_format': 'xes'
            }
            
            response = requests.post(
                f"{self.scylla_url}/simulate",
                files=files,
                data=data,
                timeout=self.timeout
            )
            
            if response.status_code != 200:
                raise RuntimeError(f"Scylla simulation failed: {response.text}")
            
            xes_output = response.content  # Binary XES file
            print(f"✓ Scylla simulation complete ({len(xes_output)} bytes)")
            return xes_output
        
        except requests.ConnectionError:
            print(f"✗ Cannot connect to Scylla at {self.scylla_url}")
            print(f"  Start Scylla: docker run -p 8080:8080 scylla-container")
            raise
```

---

### Layer 3: Adapter Classes (Convert Between Formats)

```python
# backend/src/simulation_pipeline/adapters/simod_adapter.py
import json
from src.common.models import SimulationConfig

class SimodAdapter:
    """Adapter: Convert SIMOD JSON → Unified Config"""
    
    @staticmethod
    def from_simod_json_file(json_path: str) -> SimulationConfig:
        """Load SIMOD JSON and convert to unified format"""
        with open(json_path, 'r') as f:
            simod_json = json.load(f)
        
        # Extract gateway probabilities (SIMOD format: gateway_branching_probabilities)
        gateways = {}
        for gw in simod_json.get('gateway_branching_probabilities', []):
            gw_id = gw['gateway_id']
            probs = [p['value'] for p in gw['probabilities']]
            gateways[gw_id] = probs
        
        # Extract task-resource associations
        task_resources = {}
        for task in simod_json.get('task_resource_distribution', []):
            task_id = task['task_id']
            resources = task.get('resources', [])
            task_resources[task_id] = resources
        
        return SimulationConfig(
            process_name=simod_json.get('process_name', 'Process'),
            start_time=simod_json.get('start_time', '2020-01-01'),
            end_time=simod_json.get('end_time', '2020-12-31'),
            num_cases=simod_json.get('num_cases', 1000),
            gateway_probabilities=gateways,
            task_resources=task_resources,
            resource_profiles=simod_json.get('resource_profiles', {}),
            arrival_distribution=simod_json.get('arrival_distribution', {}),
        )
```

---

## Improved Integration: Updated Scylla Simulator

```python
# backend/src/simulation_pipeline/simulation/scylla_simulator_v2.py
from src.common.models import SimulationConfig
from src.integrations.scylla_client import ScyllaClient
from src.simulation_pipeline.adapters.simod_adapter import SimodAdapter
import tempfile
from pathlib import Path

class ScyllaSimulatorV2:
    """Enhanced Scylla adapter using unified data model + HTTP API"""
    
    def __init__(self, use_http: bool = False, scylla_url: str = "http://localhost:8080"):
        self.use_http = use_http  # Toggle between HTTP (v2) and JAR (v1)
        self.scylla_client = ScyllaClient(scylla_url) if use_http else None
        self.scylla_jar = r"C:\Users\Samira\Downloads\scylla\scylla.jar"
    
    def simulate_with_simod_config(
        self,
        simod_json_path: str,
        bpmn_path: str,
        total_cases: int,
        seed: int = 100
    ) -> dict:
        """
        Simulate using SIMOD-discovered model.
        
        This is the key improvement: SIMOD output → Unified Config → Scylla
        """
        # Step 1: Convert SIMOD JSON to unified format
        config = SimodAdapter.from_simod_json_file(simod_json_path)
        config.num_cases = total_cases
        
        # Step 2: Convert unified config to Scylla format
        scylla_config = config.to_scylla_config()
        scylla_config['simulation']['seed'] = seed
        
        # Step 3: Run simulation (HTTP or JAR)
        if self.use_http:
            return self._simulate_http(bpmn_path, scylla_config)
        else:
            return self._simulate_jar(bpmn_path, scylla_config)
    
    def _simulate_http(self, bpmn_path: str, config: dict) -> dict:
        """Run Scylla via HTTP API"""
        import xml.etree.ElementTree as ET
        
        # Convert config to XML
        root = ET.Element('Configuration')
        for key, value in config.get('simulation', {}).items():
            elem = ET.SubElement(root, key.capitalize())
            elem.text = str(value)
        
        config_xml = ET.tostring(root, encoding='unicode')
        
        # Call Scylla HTTP API
        xes_output = self.scylla_client.simulate(
            bpmn_path,
            config_xml,
            config['simulation']['num_cases']
        )
        
        # Parse XES and extract KPIs
        from src.simulation_pipeline.simulation.xes_parser import XESParser
        parser = XESParser()
        
        with tempfile.NamedTemporaryFile(suffix='.xes', delete=False) as f:
            f.write(xes_output)
            xes_path = f.name
        
        process_rows = parser.xes_to_process_rows(xes_path, config['simulation']['num_cases'])
        
        return {
            "process_rows": process_rows,
            "task_rows": [],
            "resource_rows": [],
            "case_rows": [],
            "error": None,
        }
    
    def _simulate_jar(self, bpmn_path: str, config: dict) -> dict:
        """Run Scylla via local JAR (fallback)"""
        # Fall back to existing JAR implementation
        # ... (keep existing code)
        pass
```

---

## Updated Flask Endpoint

```python
# backend/app.py - Updated /simulate endpoint
from flask import Flask, request, jsonify
from src.simulation_pipeline.simulation.scylla_simulator_v2 import ScyllaSimulatorV2

@app.route("/simulate", methods=["POST"])
def simulate():
    """
    Handle process simulation with optional SIMOD integration.
    
    New feature: Can accept either:
    1. SIMOD JSON + BPMN (from discovered model)
    2. Direct JSON config (legacy)
    """
    try:
        # Check if this is a SIMOD integration run
        use_simod = request.form.get("use_simod", "false").lower() == "true"
        use_http = request.form.get("use_http", "false").lower() == "true"
        
        if use_simod:
            # Flow: SIMOD JSON → Unified Config → Scylla
            # Expects: simod_json file upload + BPMN file
            
            print("[INFO] Using SIMOD discovery model")
            
            # Extract SIMOD JSON
            if 'simod_json' not in request.files:
                return jsonify({"error": "SIMOD JSON file required"}), 400
            
            simod_json_file = request.files['simod_json']
            bpmn_file = request.files['bpmn']
            
            # Save temporarily
            with tempfile.TemporaryDirectory() as tmpdir:
                simod_json_path = Path(tmpdir) / "simod_config.json"
                bpmn_path = Path(tmpdir) / "model.bpmn"
                
                simod_json_file.save(str(simod_json_path))
                bpmn_file.save(str(bpmn_path))
                
                # Run simulation with SIMOD config
                simulator = ScyllaSimulatorV2(use_http=use_http)
                
                total_cases = int(request.form.get("total_cases", 100))
                seed = int(request.form.get("seed", 100))
                
                result = simulator.simulate_with_simod_config(
                    str(simod_json_path),
                    str(bpmn_path),
                    total_cases,
                    seed=seed
                )
                
                return jsonify({
                    "status": "success",
                    "method": "simod_scylla_integration",
                    "result": result
                })
        
        else:
            # Legacy flow: Direct sensitivity analysis
            # (keep existing implementation)
            pass
    
    except Exception as e:
        return jsonify({"error": str(e)}), 500
```

---

## Deployment Options

### Option 1: Local (No Containers - Current)
```bash
# Terminal 1: Scylla JAR
java -jar C:\Users\Samira\Downloads\scylla\scylla.jar --gui

# Terminal 2: Your Flask backend
cd backend
python app.py

# Terminal 3: Frontend
cd frontend
npm run dev
```

### Option 2: With Docker (SimuBridge Pattern - Recommended)
```bash
# Uses docker-compose to start all services
docker-compose up

# Services:
# - SimuBridge main: http://localhost:3000
# - SIMOD HTTP: http://localhost:8880
# - Scylla HTTP: http://localhost:8080
```

---

## Key Improvements Summary

| Feature | Current | Improved (SimuBridge Pattern) |
|---------|---------|------|
| **SIMOD** | Pre-computed .yml files | On-demand HTTP discovery |
| **Scylla** | Local JAR subprocess | HTTP API (containerizable) |
| **Data Flow** | Direct JSON → XML | Unified model intermediary |
| **Scalability** | Single machine | Multi-machine via HTTP |
| **Deployment** | Manual setup | Docker-compose ready |
| **Debugging** | stdout/subprocess | HTTP request/response logs |
| **Error Handling** | JAR exceptions | HTTP status codes + messages |

---

## Next Steps

1. **Short-term**: Add SIMOD HTTP client to discover models dynamically
2. **Medium-term**: Containerize your app (Docker) + Scylla + SIMOD
3. **Long-term**: Replace JAR with Scylla HTTP API for full decoupling

Choose based on your current constraints and timeline! 🎯
