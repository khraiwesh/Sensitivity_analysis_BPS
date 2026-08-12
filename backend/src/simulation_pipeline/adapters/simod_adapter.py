"""
Adapter to convert SIMOD JSON format to unified simulation configuration.

This is the key adapter that bridges SIMOD output to your sensitivity analysis pipeline.

SIMOD produces a specific JSON format with parameters like:
- Gateway branching probabilities
- Task-resource distributions  
- Resource profiles
- Arrival distributions
- Calendar information

This adapter extracts those and converts to a normalized format
that can be passed to Scylla or Prosimos.
"""

import json
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict


@dataclass
class SimulationConfig:
    """Unified simulation configuration (language/simulator-agnostic)"""
    
    process_name: str
    start_time: str
    end_time: str
    num_cases: int
    seed: int
    
    # Core simulation parameters
    gateway_probabilities: Dict[str, List[float]]      # gateway_id → [prob1, prob2, ...]
    task_resources: Dict[str, List[str]]               # task_id → [resource1, resource2, ...]
    resource_profiles: Dict[str, Dict[str, Any]]       # resource_id → {availability, cost, ...}
    arrival_distribution: Dict[str, Any]               # {type, params}
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary (JSON-serializable)"""
        return asdict(self)
    
    def to_json(self, output_path: str):
        """Save to JSON file"""
        with open(output_path, 'w') as f:
            json.dump(self.to_dict(), f, indent=2)
        print(f"✓ Config saved: {output_path}")


class SimodAdapter:
    """Convert SIMOD JSON output to unified configuration"""
    
    @staticmethod
    def from_simod_json_file(json_path: str) -> SimulationConfig:
        """
        Load SIMOD JSON file and convert to unified config.
        
        Parameters
        ----------
        json_path : str
            Path to SIMOD output JSON file
        
        Returns
        -------
        SimulationConfig
            Normalized configuration
        """
        with open(json_path, 'r', encoding='utf-8') as f:
            simod_json = json.load(f)
        
        return SimodAdapter.from_simod_dict(simod_json)
    
    @staticmethod
    def from_simod_dict(simod_json: Dict[str, Any]) -> SimulationConfig:
        """
        Convert SIMOD JSON dict to unified config.
        
        Parameters
        ----------
        simod_json : Dict[str, Any]
            SIMOD JSON output as dictionary
        
        Returns
        -------
        SimulationConfig
            Normalized configuration
        """
        
        print("[ADAPTER] Converting SIMOD JSON to unified format...")
        
        # Extract process metadata
        process_name = simod_json.get('process_name', 'DiscoveredProcess')
        start_time = simod_json.get('start_time', '2020-01-01T00:00:00')
        end_time = simod_json.get('end_time', '2020-12-31T23:59:59')
        num_cases = simod_json.get('num_cases', 1000)
        seed = simod_json.get('seed', 100)
        
        print(f"  Process: {process_name}")
        print(f"  Cases: {num_cases}")
        print(f"  Period: {start_time} → {end_time}")
        
        # --- Extract Gateway Probabilities ---
        gateway_probs = SimodAdapter._extract_gateways(simod_json)
        print(f"  Gateways: {len(gateway_probs)} found")
        
        # --- Extract Task-Resource Associations ---
        task_resources = SimodAdapter._extract_task_resources(simod_json)
        print(f"  Tasks: {len(task_resources)} with resource assignments")
        
        # --- Extract Resource Profiles ---
        resource_profiles = SimodAdapter._extract_resource_profiles(simod_json)
        print(f"  Resources: {len(resource_profiles)} found")
        
        # --- Extract Arrival Distribution ---
        arrival_dist = SimodAdapter._extract_arrival_distribution(simod_json)
        print(f"  Arrival: {arrival_dist.get('type', 'unknown')}")
        
        config = SimulationConfig(
            process_name=process_name,
            start_time=start_time,
            end_time=end_time,
            num_cases=num_cases,
            seed=seed,
            gateway_probabilities=gateway_probs,
            task_resources=task_resources,
            resource_profiles=resource_profiles,
            arrival_distribution=arrival_dist,
        )
        
        print(f"✓ Conversion complete\n")
        return config
    
    @staticmethod
    def _extract_gateways(simod_json: Dict) -> Dict[str, List[float]]:
        """
        Extract gateway branching probabilities.
        
        SIMOD format example:
        {
          "gateway_branching_probabilities": [
            {
              "gateway_id": "Gateway_1",
              "probabilities": [
                {"path_id": "path_1", "value": 0.6},
                {"path_id": "path_2", "value": 0.4}
              ]
            },
            ...
          ]
        }
        """
        gateways = {}
        
        for gw in simod_json.get('gateway_branching_probabilities', []):
            gateway_id = gw.get('gateway_id')
            if not gateway_id:
                continue
            
            # Extract probabilities in order
            probs = []
            for path in gw.get('probabilities', []):
                value = path.get('value', 0.0)
                probs.append(float(value))
            
            if probs:
                gateways[gateway_id] = probs
        
        return gateways
    
    @staticmethod
    def _extract_task_resources(simod_json: Dict) -> Dict[str, List[str]]:
        """
        Extract task-resource associations.
        
        SIMOD format example:
        {
          "task_resource_distribution": [
            {
              "task_id": "Task_1",
              "resources": ["Resource_1", "Resource_2"]
            },
            ...
          ]
        }
        """
        task_resources = {}
        
        for task in simod_json.get('task_resource_distribution', []):
            task_id = task.get('task_id')
            if not task_id:
                continue
            
            resources = task.get('resources', [])
            if resources:
                task_resources[task_id] = resources
        
        return task_resources
    
    @staticmethod
    def _extract_resource_profiles(simod_json: Dict) -> Dict[str, Dict[str, Any]]:
        """
        Extract resource profiles (availability, costs, etc.).
        
        SIMOD format example:
        {
          "resource_profiles": {
            "Resource_1": {
              "availability": 1.0,
              "hourly_cost": 50,
              "role": "Manager"
            },
            ...
          }
        }
        """
        return simod_json.get('resource_profiles', {})
    
    @staticmethod
    def _extract_arrival_distribution(simod_json: Dict) -> Dict[str, Any]:
        """
        Extract arrival distribution parameters.
        
        SIMOD format example:
        {
          "arrival_distribution": {
            "type": "exponential",
            "mean": 5.0,
            "calendar": "CALENDAR_1"
          }
        }
        """
        arrival_dist = simod_json.get('arrival_distribution', {})
        
        if not arrival_dist:
            # Default if not specified
            arrival_dist = {
                'type': 'exponential',
                'mean': 5.0,
                'unit': 'hours'
            }
        
        return arrival_dist


# Conversion functions for outputting to different formats

def unified_to_prosimos_json(config: SimulationConfig) -> Dict[str, Any]:
    """
    Convert unified config to Prosimos JSON format.
    
    Prosimos expects:
    - gateway_branching_probabilities
    - task_resource_distribution
    - resource_profiles
    - arrival_distribution
    """
    
    prosimos_json = {
        "process_name": config.process_name,
        "start_time": config.start_time,
        "end_time": config.end_time,
        "num_cases": config.num_cases,
        "seed": config.seed,
        
        "gateway_branching_probabilities": [
            {
                "gateway_id": gw_id,
                "probabilities": [
                    {"path_id": f"path_{i}", "value": prob}
                    for i, prob in enumerate(probs)
                ]
            }
            for gw_id, probs in config.gateway_probabilities.items()
        ],
        
        "task_resource_distribution": [
            {
                "task_id": task_id,
                "resources": resources
            }
            for task_id, resources in config.task_resources.items()
        ],
        
        "resource_profiles": config.resource_profiles,
        "arrival_distribution": config.arrival_distribution,
    }
    
    return prosimos_json


def unified_to_scylla_config(config: SimulationConfig) -> Dict[str, Any]:
    """
    Convert unified config to Scylla configuration format.
    
    Scylla expects XML but we provide the structure here,
    which can be converted to XML by scylla_config_converter.
    """
    
    scylla_config = {
        "simulation": {
            "start_time": config.start_time,
            "end_time": config.end_time,
            "seed": config.seed,
            "num_cases": config.num_cases,
        },
        "parameters": {
            "gateways": config.gateway_probabilities,
            "tasks": config.task_resources,
            "resources": config.resource_profiles,
            "arrivals": config.arrival_distribution,
        }
    }
    
    return scylla_config


# Example/test
if __name__ == "__main__":
    # Test with a sample SIMOD JSON file
    sample_json = Path("example_sensitivity_analysis_inputs/BPIC_2012/BPIC_2012_train.json")
    
    if sample_json.exists():
        print(f"Testing SimodAdapter with: {sample_json}\n")
        
        try:
            config = SimodAdapter.from_simod_json_file(str(sample_json))
            
            print("\n=== Unified Configuration ===")
            print(f"Process: {config.process_name}")
            print(f"Cases: {config.num_cases}")
            print(f"Gateways: {list(config.gateway_probabilities.keys())[:3]}...")
            print(f"Tasks: {list(config.task_resources.keys())[:3]}...")
            print(f"Resources: {len(config.resource_profiles)}")
            
            # Test conversion to other formats
            prosimos = unified_to_prosimos_json(config)
            print(f"\n✓ Converted to Prosimos format ({len(prosimos)} keys)")
            
            scylla = unified_to_scylla_config(config)
            print(f"✓ Converted to Scylla format ({len(scylla)} sections)")
        
        except Exception as e:
            print(f"✗ Error: {e}")
            import traceback
            traceback.print_exc()
    else:
        print(f"Sample file not found: {sample_json}")
        print("Run from project root to test")
