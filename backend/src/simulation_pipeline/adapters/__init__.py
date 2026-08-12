"""
Simulation adapters for converting between different tool formats.

This package provides adapters to convert between:
- SIMOD JSON format (from process mining discovery)
- Prosimos JSON format (simulator input)
- Scylla XML format (simulator input)
- Unified internal format (intermediate representation)

Usage:
    from src.simulation_pipeline.adapters.simod_adapter import SimodAdapter
    config = SimodAdapter.from_simod_json_file("simod_output.json")
    prosimos_json = unified_to_prosimos_json(config)
"""

from .simod_adapter import (
    SimulationConfig,
    SimodAdapter,
    unified_to_prosimos_json,
    unified_to_scylla_config,
)

__all__ = [
    "SimulationConfig",
    "SimodAdapter",
    "unified_to_prosimos_json",
    "unified_to_scylla_config",
]
