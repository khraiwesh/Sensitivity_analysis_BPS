"""Prevent Prosimos simulations during offline test runs."""

import os
from pathlib import Path

import prosimos.simulation_engine


def _forbid_simulation(*args, **kwargs):
    with Path(os.environ["SIMULATION_GUARD_MARKER"]).open("a", encoding="utf-8") as file:
        file.write("Prosimos simulation attempted\n")
    raise RuntimeError("Prosimos simulation is forbidden during offline validation")


prosimos.simulation_engine.run_simulation = _forbid_simulation
