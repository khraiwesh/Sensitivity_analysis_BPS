import random
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from src.simulation_pipeline.simulation.prosimos_simulator import ProsimosSimulator
from src.simulation_pipeline.simulation import simulate_samples as simulate_samples_module
from src.simulation_pipeline.simulation.simulate_samples import simulate_sample


class SimulationSeedTests(unittest.TestCase):
    def test_prosimos_resets_numpy_and_python_rngs_before_each_run(self):
        observed = []

        def capture_random_values(**_kwargs):
            observed.append((float(np.random.random()), random.random()))
            raise RuntimeError("seed probe")

        simulator = ProsimosSimulator()
        with patch(
            "src.simulation_pipeline.simulation.prosimos_simulator._prosimos_run",
            side_effect=capture_random_values,
        ):
            for _ in range(2):
                result = simulator.simulate(
                    bpmn_path="unused.bpmn",
                    json_path="unused.json",
                    total_cases=1,
                    starting_at="2023-01-01T00:00:00+02:00",
                    seed=100,
                )
                self.assertIn("seed probe", result["error"])

        self.assertEqual(observed[0], observed[1])

    def test_simulation_seed_is_forwarded_to_simulator(self):
        simulator = ProsimosSimulator()
        simulation_result = {
            "process_rows": [],
            "task_rows": [],
            "resource_rows": [],
            "case_rows": [],
            "error": None,
        }
        with patch.object(
            simulator,
            "simulate",
            return_value=simulation_result,
        ) as simulate_mock:
            output = simulate_sample(
                sample_id=0,
                sample_data={"config": "value"},
                bpmn_path="unused.bpmn",
                total_cases=1,
                start_iso="2023-01-01T00:00:00+02:00",
                simulator=simulator,
                simulation_seed=102,
            )
        self.assertIsNone(output["error"])
        self.assertEqual(simulate_mock.call_args.kwargs["seed"], 102)

    def test_replications_share_seed_and_increment_it(self):
        class ImmediateParallel:
            def __init__(self, **_kwargs):
                pass

            def __call__(self, calls):
                return [function(*args, **kwargs) for function, args, kwargs in calls]

        observed = []

        def fake_simulate_sample(**kwargs):
            observed.append((kwargs["sample_id"], kwargs["simulation_seed"]))
            return {
                "sample_id": kwargs["sample_id"],
                "process_rows": [{"sample_id": kwargs["sample_id"]}],
                "task_rows": [],
                "resource_rows": [],
                "case_rows": [],
                "error": None,
            }

        with tempfile.TemporaryDirectory() as temp_dir:
            chunk_file = Path(temp_dir) / "samples.json"
            chunk_file.write_text(
                json.dumps({"0": {"x": 0}, "1": {"x": 1}}),
                encoding="utf-8",
            )
            with (
                patch.object(simulate_samples_module, "Parallel", ImmediateParallel),
                patch.object(
                    simulate_samples_module,
                    "simulate_sample",
                    fake_simulate_sample,
                ),
            ):
                simulate_samples_module.simulate_all_samples(
                    total_cases=10,
                    bpmn_path="unused.bpmn",
                    start_iso="2023-01-01T00:00:00+02:00",
                    base_out_dir=Path(temp_dir) / "results",
                    problem={"names": ["x"]},
                    chunk_files=[chunk_file],
                    replication_runs=3,
                    simulation_seed=100,
                )

        self.assertEqual(
            observed,
            [(0, 100), (1, 100), (0, 101), (1, 101), (0, 102), (1, 102)],
        )

    def test_seed_schedule_rejects_invalid_replication_ranges(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            for replication_runs, simulation_seed in [
                (0, 100),
                (3, 2**32 - 2),
            ]:
                with self.subTest(
                    replication_runs=replication_runs,
                    simulation_seed=simulation_seed,
                ):
                    with self.assertRaises(ValueError):
                        simulate_samples_module.simulate_all_samples(
                            total_cases=10,
                            bpmn_path="unused.bpmn",
                            start_iso="2023-01-01T00:00:00+02:00",
                            base_out_dir=Path(temp_dir) / "results",
                            problem={"names": ["x"]},
                            chunk_files=[],
                            replication_runs=replication_runs,
                            simulation_seed=simulation_seed,
                        )


if __name__ == "__main__":
    unittest.main()
