import sys
import json
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prosimos.control_flow_manager import BPMN
from prosimos.warning_logger import warning_logger
from src.simulation_pipeline.simulation import prosimos_simulator as adapter
from src.simulation_pipeline.simulation import simulate_samples as simulation_module


class CompletionDiagnosticsTests(unittest.TestCase):
    def test_multiple_end_events_and_zero_cases(self):
        counts = {"a": {0: 1, 1: 1}, "b": {1: 1}}
        execution = SimpleNamespace(
            get_element_executions=lambda case, event: counts[event].get(case, 0),
            find_issues=lambda: ["unvisited flow"],
        )
        graph = SimpleNamespace(
            element_info={"a": SimpleNamespace(type=BPMN.END_EVENT),
                          "b": SimpleNamespace(type=BPMN.END_EVENT)},
            simulation_execution_stats=execution,
        )
        traces = [SimpleNamespace(p_case=i) for i in range(3)]
        values = [(0, 0, 0), (1, 1, 0), (0, 0, 0)]

        def compute(trace, kpi, model_type):
            for name, value in zip(("cycle_time", "processing_time", "waiting_time"), values[trace.p_case]):
                getattr(kpi, name).add_value(value)

        info = SimpleNamespace(sim_setup=SimpleNamespace(bpmn_graph=graph, model_type="CRISP"),
                               trace_list=traces, compute_execution_times=compute)
        aggregate = SimpleNamespace(**{name: SimpleNamespace(count=3)
                                      for name in ("cycle_time", "processing_time", "waiting_time")})
        result = adapter._completion_summary(info, aggregate, 3, ["Infinite loop case 2"])
        self.assertEqual(result["cases_reaching_end"], 2)
        self.assertEqual(result["cases_not_reaching_end"], 1)
        self.assertEqual(result["end_event_executions"], {"a": 2, "b": 1})
        self.assertEqual(result["zero_kpis"]["cycle_time"]["reached_end"], 1)
        self.assertEqual(result["zero_kpis"]["cycle_time"]["not_reached_end"], 1)
        self.assertEqual(result["loop_warnings"], ["Infinite loop case 2"])
        self.assertEqual(result["execution_issues"], ["unvisited flow"])
        self.assertFalse(result["parallel_branch_completion_verified"])

    def test_warning_isolation_even_on_error(self):
        simulator = adapter.ProsimosSimulator()
        warning_logger.add_warning("stale")

        def fail(**kwargs):
            warning_logger.add_warning("current")
            raise RuntimeError("mock failure")

        with patch.object(adapter, "_prosimos_run", fail):
            result = simulator.simulate("model.bpmn", "model.json", 1, "2023-01-01",
                                        capture_completion_summary=True)
        self.assertEqual(result["simulation_warnings"], ["current"])
        self.assertEqual(warning_logger.get_all_warnings(), [])

    def test_summaries_persist_separately_per_replication(self):
        class FakeSimulator:
            name = "mock"

            def simulate(self, **kwargs):
                return {"process_rows": [{"metric": "cycle_time", "count": 1}],
                        "task_rows": [], "resource_rows": [], "case_rows": [],
                        "completion_summary": {"requested_cases": 1,
                                               "warnings": [str(kwargs["seed"])]},
                        "error": None}

        class Sequential:
            def __init__(self, **kwargs):
                pass

            def __call__(self, tasks):
                return [fn(*args, **kwargs) for fn, args, kwargs in tasks]

        def delayed(fn):
            return lambda *args, **kwargs: (fn, args, kwargs)

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            chunk = root / "samples.json"
            chunk.write_text(json.dumps({"0": {}}), encoding="utf-8")
            with patch.object(simulation_module, "Parallel", Sequential), \
                 patch.object(simulation_module, "delayed", delayed), \
                 patch.object(simulation_module, "joblib_tqdm", lambda **kwargs: nullcontext()):
                simulation_module.simulate_all_samples(
                    total_cases=1, bpmn_path="unused.bpmn", start_iso="2023-01-01",
                    base_out_dir=root / "results", problem={"num_vars": 1, "names": ["x"]},
                    chunk_files=[chunk], replication_runs=2, disk_format="csv",
                    simulator=FakeSimulator(), simulation_seed=100, completion_diagnostics=True)
            for replication in (1, 2):
                path = root / "results" / "sim_results_1_cases" / f"run_{replication}" / "completion_chunk_00001.json"
                row = json.loads(path.read_text(encoding="utf-8"))[0]
                self.assertEqual(row["replication"], replication)
                self.assertEqual(row["warnings"], [str(99 + replication)])


if __name__ == "__main__":
    unittest.main()
