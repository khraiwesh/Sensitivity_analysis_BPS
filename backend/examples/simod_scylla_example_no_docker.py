"""
SIMOD-Scylla Integration Examples (No Docker Required).

This file shows how to use the new adapter code WITHOUT needing
Docker or SIMOD HTTP running. Just pure Python code organization.

Run this to see the code working:
    python backend/examples/simod_scylla_example_no_docker.py
"""

from pathlib import Path
import sys

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent))


def example_1_create_unified_config():
    """Example 1: Create a unified configuration from scratch"""
    print("\n" + "="*60)
    print("EXAMPLE 1: Create Unified Configuration")
    print("="*60)
    
    from src.simulation_pipeline.adapters.simod_adapter import SimulationConfig
    
    # Create a configuration without SIMOD discovery
    # (This is what you'd get from SIMOD in the future, but we'll create manually)
    
    config = SimulationConfig(
        process_name="BPIC_2012",
        start_time="2020-01-01T00:00:00",
        end_time="2020-12-31T23:59:59",
        num_cases=1000,
        seed=100,
        
        # Gateway probabilities (example: 2 paths, 60/40 split)
        gateway_probabilities={
            "Gateway_1": [0.6, 0.4],
            "Gateway_2": [0.7, 0.3],
        },
        
        # Task-resource mappings
        task_resources={
            "Task_1": ["Resource_1"],
            "Task_2": ["Resource_1", "Resource_2"],
        },
        
        # Resource availability and costs
        resource_profiles={
            "Resource_1": {"availability": 1.0, "hourly_cost": 50},
            "Resource_2": {"availability": 0.8, "hourly_cost": 75},
        },
        
        # Arrival distribution
        arrival_distribution={
            "type": "exponential",
            "mean": 5.0,  # hours
            "unit": "hours"
        }
    )
    
    print(f"✓ Configuration created!")
    print(f"  Process: {config.process_name}")
    print(f"  Cases: {config.num_cases}")
    print(f"  Gateways: {len(config.gateway_probabilities)}")
    print(f"  Tasks: {len(config.task_resources)}")
    print(f"  Resources: {len(config.resource_profiles)}")
    
    return config


def example_2_load_from_existing_json():
    """Example 2: Load unified config from existing JSON file"""
    print("\n" + "="*60)
    print("EXAMPLE 2: Load Configuration from Existing JSON")
    print("="*60)
    
    from src.simulation_pipeline.adapters.simod_adapter import SimodAdapter
    from pathlib import Path
    
    # Use your existing JSON file
    json_file = Path("example_sensitivity_analysis_inputs/BPIC_2012/BPIC_2012_train.json")
    
    if not json_file.exists():
        print(f"✗ JSON file not found: {json_file}")
        print("  (This is OK - you can use your own JSON files)")
        return None
    
    try:
        print(f"Loading: {json_file}")
        config = SimodAdapter.from_simod_json_file(str(json_file))
        
        print(f"✓ Loaded from JSON!")
        print(f"  Process: {config.process_name}")
        print(f"  Cases: {config.num_cases}")
        print(f"  Gateways: {len(config.gateway_probabilities)}")
        
        return config
    
    except Exception as e:
        print(f"✗ Could not load: {e}")
        return None


def example_3_convert_to_scylla_format():
    """Example 3: Convert unified config to Scylla format"""
    print("\n" + "="*60)
    print("EXAMPLE 3: Convert to Scylla Configuration")
    print("="*60)
    
    from src.simulation_pipeline.adapters.simod_adapter import (
        unified_to_scylla_config
    )
    
    # Get a config
    config = example_1_create_unified_config()
    
    # Convert to Scylla format
    scylla_config = unified_to_scylla_config(config)
    
    print(f"✓ Converted to Scylla format!")
    print(f"  Simulation settings: {scylla_config['simulation']}")
    print(f"  Parameter sections: {list(scylla_config['parameters'].keys())}")
    
    return scylla_config


def example_4_convert_to_prosimos_format():
    """Example 4: Convert unified config to Prosimos format"""
    print("\n" + "="*60)
    print("EXAMPLE 4: Convert to Prosimos Configuration")
    print("="*60)
    
    from src.simulation_pipeline.adapters.simod_adapter import (
        unified_to_prosimos_json
    )
    
    # Get a config
    config = example_1_create_unified_config()
    
    # Convert to Prosimos format
    prosimos_json = unified_to_prosimos_json(config)
    
    print(f"✓ Converted to Prosimos format!")
    print(f"  Process name: {prosimos_json['process_name']}")
    print(f"  Number of gateways: {len(prosimos_json['gateway_branching_probabilities'])}")
    print(f"  Number of tasks: {len(prosimos_json['task_resource_distribution'])}")
    
    return prosimos_json


def example_5_use_with_your_pipeline():
    """Example 5: How to use unified config in your pipeline"""
    print("\n" + "="*60)
    print("EXAMPLE 5: Using in Your Pipeline")
    print("="*60)
    
    from src.simulation_pipeline.adapters.simod_adapter import (
        SimulationConfig,
        unified_to_scylla_config
    )
    
    print("""
Current Pipeline:
  JSON file → Scylla JAR → Results

Improved Pipeline:
  JSON file → Unified Config → Scylla JAR → Results
               (better organized, easier to extend)

Usage Example:
  
  # Step 1: Create/load config
  config = SimulationConfig(...)
  # OR
  config = SimodAdapter.from_simod_json_file("your_json.json")
  
  # Step 2: Convert to simulator format
  scylla_config = unified_to_scylla_config(config)
  
  # Step 3: Pass to your simulator
  from src.simulation_pipeline.simulation.scylla_simulator import ScyllaSimulator
  simulator = ScyllaSimulator()
  
  result = simulator.simulate(
      bpmn_path="model.bpmn",
      json_path="config.json",
      total_cases=config.num_cases,
      starting_at="2020-01-01T00:00:00",
      seed=config.seed
  )

Benefits:
  ✓ Better code organization
  ✓ Easier to add new simulators
  ✓ Type-safe (dataclass)
  ✓ Ready for SIMOD integration later
    """)


def example_6_save_and_load_config():
    """Example 6: Save/load configuration to/from JSON"""
    print("\n" + "="*60)
    print("EXAMPLE 6: Save/Load Configuration")
    print("="*60)
    
    from src.simulation_pipeline.adapters.simod_adapter import SimulationConfig
    import json
    from pathlib import Path
    
    # Create a config
    config = SimulationConfig(
        process_name="Test Process",
        start_time="2020-01-01",
        end_time="2020-12-31",
        num_cases=500,
        seed=42,
        gateway_probabilities={"GW1": [0.5, 0.5]},
        task_resources={"T1": ["R1"]},
        resource_profiles={},
        arrival_distribution={"type": "exponential", "mean": 4.0}
    )
    
    # Save to JSON
    output_file = Path("backend/examples/sample_config.json")
    config.to_json(str(output_file))
    
    print(f"✓ Saved config to: {output_file}")
    
    # Load it back
    with open(output_file, 'r') as f:
        loaded_dict = json.load(f)
    
    print(f"✓ Loaded from JSON:")
    print(f"  Process: {loaded_dict['process_name']}")
    print(f"  Cases: {loaded_dict['num_cases']}")
    print(f"  Seed: {loaded_dict['seed']}")
    
    # Clean up
    output_file.unlink()
    print(f"✓ Cleaned up")


def main():
    """Run all examples (no Docker required)"""
    print("\n" + "="*60)
    print("SIMOD-Scylla Integration Examples (No Docker)")
    print("="*60)
    
    # Run examples
    example_1_create_unified_config()
    example_2_load_from_existing_json()
    example_3_convert_to_scylla_format()
    example_4_convert_to_prosimos_format()
    example_5_use_with_your_pipeline()
    example_6_save_and_load_config()
    
    # Summary
    print("\n" + "="*60)
    print("Summary")
    print("="*60)
    print("""
✓ You can use the new adapter code TODAY:
  - No Docker needed
  - No SIMOD HTTP needed
  - Just Python

✓ Benefits:
  - Better code organization
  - Type-safe configurations
  - Easier to extend
  - Ready for SIMOD integration later

✓ Current status:
  - Your Scylla JAR works perfectly
  - Use new code to organize configs better
  - No breaking changes

Next Steps:
  1. Try importing SimulationConfig in your code
  2. Use unified format instead of raw JSON
  3. Later: Add SIMOD discovery when you're ready
  
For full SIMOD HTTP integration:
  - Install Docker Desktop
  - Start: docker run -p 8880:80 simod-http-cors:1.0.0
  - Run: python backend/examples/simod_scylla_example.py
  
But you can totally skip this and keep your current setup!
    """)


if __name__ == "__main__":
    main()
