import json
import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from src.simulation_pipeline.simulation import simulate_samples as simulation_module


class _SequentialParallel:
    def __init__(self, **kwargs):
        pass

    def __call__(self, tasks):
        return [function(*args, **kwargs) for function, args, kwargs in tasks]


class _SuccessfulSimulator:
    name = "test-simulator"

    def __init__(self):
        self.calls = 0

    def simulate(self, **kwargs):
        self.calls += 1
        metrics = (
            "cycle_time",
            "processing_time",
            "waiting_time",
            "idle_cycle_time",
            "idle_processing_time",
            "idle_time",
        )
        return {
            "process_rows": [{"metric": metric, "avg": 1.0} for metric in metrics],
            "task_rows": [],
            "resource_rows": [],
            "case_rows": [],
            "error": None,
        }


class _ErrorSimulator:
    def simulate(self, **kwargs):
        return {
            "process_rows": [],
            "task_rows": [],
            "resource_rows": [],
            "case_rows": [],
            "error": "simulation failed",
            "traceback": "full exception traceback",
        }


def _sequential_delayed(function):
    def wrap(*args, **kwargs):
        return function, args, kwargs

    return wrap


class SimulationCheckpointTests(unittest.TestCase):
    def test_completed_chunk_is_skipped_and_changed_config_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            chunk = root / "samples_morris_00000_00000.json"
            bpmn = root / "model.bpmn"
            bpmn.write_text("<definitions/>", encoding="utf-8")
            chunk.write_text(json.dumps({"0": {"configuration": "baseline"}}))
            simulator = _SuccessfulSimulator()
            patches = (
                patch.object(simulation_module, "Parallel", _SequentialParallel),
                patch.object(simulation_module, "delayed", _sequential_delayed),
                patch.object(
                    simulation_module, "joblib_tqdm", lambda **kwargs: nullcontext()
                ),
            )
            for patcher in patches:
                patcher.start()
            try:
                simulation_module.simulate_all_samples(
                    total_cases=3,
                    bpmn_path=bpmn,
                    start_iso="2023-01-01T00:00:00+02:00",
                    base_out_dir=root / "results",
                    problem={"num_vars": 1, "names": ["x"]},
                    chunk_files=[chunk],
                    replication_runs=1,
                    disk_format="csv",
                    simulator=simulator,
                    simulation_seed=100,
                    resume_completed_chunks=True,
                )
                self.assertEqual(simulator.calls, 1)

                simulation_module.simulate_all_samples(
                    total_cases=3,
                    bpmn_path=bpmn,
                    start_iso="2023-01-01T00:00:00+02:00",
                    base_out_dir=root / "results",
                    problem={"num_vars": 1, "names": ["x"]},
                    chunk_files=[chunk],
                    replication_runs=1,
                    disk_format="csv",
                    simulator=simulator,
                    simulation_seed=100,
                    resume_completed_chunks=True,
                )
                self.assertEqual(simulator.calls, 1)

                chunk.write_text(json.dumps({"0": {"configuration": "changed"}}))
                with self.assertRaisesRegex(RuntimeError, "does not match"):
                    simulation_module.simulate_all_samples(
                        total_cases=3,
                        bpmn_path=bpmn,
                        start_iso="2023-01-01T00:00:00+02:00",
                        base_out_dir=root / "results",
                        problem={"num_vars": 1, "names": ["x"]},
                        chunk_files=[chunk],
                        replication_runs=1,
                        disk_format="csv",
                        simulator=simulator,
                        simulation_seed=100,
                        resume_completed_chunks=True,
                    )
                self.assertEqual(simulator.calls, 1)
            finally:
                for patcher in reversed(patches):
                    patcher.stop()

    def test_simulation_error_keeps_exception_traceback(self):
        result = simulation_module.simulate_sample(
            sample_id=4,
            sample_data={},
            bpmn_path="model.bpmn",
            total_cases=3,
            start_iso="2023-01-01T00:00:00+02:00",
            simulator=_ErrorSimulator(),
            simulation_seed=100,
        )

        self.assertEqual(result["error"], "simulation failed")
        self.assertEqual(result["traceback"], "full exception traceback")


if __name__ == "__main__":
    unittest.main()
