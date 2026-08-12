"""
Quick-start example: How to use SIMOD + Scylla integration.

This file shows practical examples of how to:
1. Connect to SIMOD HTTP API
2. Run process discovery
3. Convert results to simulation config
4. Run simulation with Scylla

Run this file from project root:
    python backend/examples/simod_scylla_example.py
"""

from pathlib import Path
import sys

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent))


def example_1_check_simod_connection():
    """Example 1: Check if SIMOD is available"""
    print("\n" + "="*60)
    print("EXAMPLE 1: Check SIMOD Connection")
    print("="*60)
    
    from src.integrations.simod_http_client import SimodHttpClient
    
    client = SimodHttpClient("http://localhost:8880")
    
    if client.health_check():
        print("✓ SIMOD is available and ready")
        return True
    else:
        print("✗ SIMOD is not available")
        print("\nTo start SIMOD, run one of:")
        print("  Option A: docker run -p 8880:80 simod-http-cors:1.0.0")
        print("  Option B: cd SimuBridge && docker-compose up simod")
        return False


def example_2_discover_process_model():
    """Example 2: Run process discovery on event log"""
    print("\n" + "="*60)
    print("EXAMPLE 2: Discover Process Model from Event Log")
    print("="*60)
    
    from src.integrations.simod_http_client import SimodHttpClient
    from pathlib import Path
    
    client = SimodHttpClient("http://localhost:8880")
    
    # Use sample event log
    sample_log = Path("example_data/event_logs/PurchasingExample.xes")
    
    if not sample_log.exists():
        print(f"✗ Sample log not found: {sample_log}")
        return None, None
    
    print(f"Using event log: {sample_log.name}")
    
    try:
        json_path, bpmn_path = client.discover_from_log(str(sample_log))
        print(f"\n✓ Discovery successful!")
        print(f"  JSON config: {json_path}")
        print(f"  BPMN model: {bpmn_path}")
        return json_path, bpmn_path
    
    except Exception as e:
        print(f"✗ Discovery failed: {e}")
        return None, None


def example_3_convert_to_unified_format():
    """Example 3: Convert SIMOD JSON to unified configuration"""
    print("\n" + "="*60)
    print("EXAMPLE 3: Convert SIMOD Output to Unified Format")
    print("="*60)
    
    from src.simulation_pipeline.adapters.simod_adapter import SimodAdapter
    from pathlib import Path
    
    # Use sample SIMOD JSON (from discovery or pre-existing)
    sample_json = Path("example_sensitivity_analysis_inputs/BPIC_2012/BPIC_2012_train.json")
    
    if not sample_json.exists():
        print(f"✗ Sample JSON not found: {sample_json}")
        return None
    
    print(f"Loading: {sample_json.name}")
    
    try:
        config = SimodAdapter.from_simod_json_file(str(sample_json))
        
        print(f"\n✓ Conversion successful!")
        print(f"  Process: {config.process_name}")
        print(f"  Cases: {config.num_cases}")
        print(f"  Gateways: {len(config.gateway_probabilities)}")
        print(f"  Tasks: {len(config.task_resources)}")
        print(f"  Resources: {len(config.resource_profiles)}")
        
        return config
    
    except Exception as e:
        print(f"✗ Conversion failed: {e}")
        import traceback
        traceback.print_exc()
        return None


def example_4_convert_to_scylla_format():
    """Example 4: Convert unified config to Scylla format"""
    print("\n" + "="*60)
    print("EXAMPLE 4: Convert to Scylla Configuration")
    print("="*60)
    
    from src.simulation_pipeline.adapters.simod_adapter import (
        SimodAdapter,
        unified_to_scylla_config
    )
    from pathlib import Path
    
    sample_json = Path("example_sensitivity_analysis_inputs/BPIC_2012/BPIC_2012_train.json")
    
    if not sample_json.exists():
        print(f"✗ Sample JSON not found: {sample_json}")
        return None
    
    try:
        # Step 1: Load and convert
        config = SimodAdapter.from_simod_json_file(str(sample_json))
        
        # Step 2: Convert to Scylla format
        scylla_config = unified_to_scylla_config(config)
        
        print(f"✓ Scylla conversion successful!")
        print(f"  Simulation parameters: {scylla_config['simulation']}")
        print(f"  Parameter groups: {list(scylla_config['parameters'].keys())}")
        
        return scylla_config
    
    except Exception as e:
        print(f"✗ Conversion failed: {e}")
        return None


def example_5_end_to_end_workflow():
    """Example 5: Complete workflow from discovery to simulation"""
    print("\n" + "="*60)
    print("EXAMPLE 5: End-to-End Workflow")
    print("="*60)
    print("""
This workflow shows how to:
1. Discover model from event log via SIMOD HTTP
2. Convert SIMOD output to unified format
3. Pass to Scylla simulator
4. Extract results

Current flow (using local JAR):
  Event Log → SIMOD HTTP → JSON Config → Scylla JAR → XES Log → KPIs
  
Future flow (fully HTTP-based):
  Event Log → SIMOD HTTP → JSON → Scylla HTTP → Results
    """)
    
    print("\nSteps:")
    print("1. Start SIMOD: docker run -p 8880:80 simod-http-cors:1.0.0")
    print("2. Run this script")
    print("3. Results will be available in simod_outputs/ directory")


def main():
    """Run all examples"""
    print("\n" + "="*60)
    print("SIMOD + Scylla Integration Examples")
    print("="*60)
    
    # Example 1: Check connection
    simod_available = example_1_check_simod_connection()
    
    # Example 2: Discover (only if SIMOD is available)
    if simod_available:
        json_path, bpmn_path = example_2_discover_process_model()
    else:
        json_path, bpmn_path = None, None
    
    # Example 3: Convert SIMOD output
    config = example_3_convert_to_unified_format()
    
    # Example 4: Convert to Scylla format
    if config:
        scylla_config = example_4_convert_to_scylla_format()
    
    # Example 5: Explain workflow
    example_5_end_to_end_workflow()
    
    # Summary
    print("\n" + "="*60)
    print("Summary")
    print("="*60)
    print("""
✓ You now have the building blocks for SIMOD + Scylla integration:

1. SIMOD HTTP Client
   - Location: backend/src/integrations/simod_http_client.py
   - Use: Discover models from event logs

2. SIMOD Adapter
   - Location: backend/src/simulation_pipeline/adapters/simod_adapter.py
   - Use: Convert SIMOD output to unified format

3. Integration Guide
   - Location: SIMOD_SCYLLA_INTEGRATION_GUIDE.md
   - Use: Reference architecture and patterns

Next steps:
- Replace .yml fallback in scylla_simulator.py with SIMOD HTTP discovery
- Add SIMOD discovery to your Flask /simulate endpoint
- (Optional) Add Scylla HTTP API support for full containerization
    """)


if __name__ == "__main__":
    main()
