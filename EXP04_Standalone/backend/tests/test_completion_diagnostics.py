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


def _parallel_log_info(missing_branch_arc=False, omit_join=False):
    class ExecutionStats:
        def __init__(self):
            join_executions = {} if omit_join else {0: {"executions": 1, "arcs": {"f5": {"executions": 1}}}}
            split_arcs = {"f1": {"executions": 1}}
            if not missing_branch_arc:
                split_arcs["f2"] = {"executions": 1}
            self.data = {
                "start": {"case_executions": {0: {"executions": 1, "arcs": {"f0": {"executions": 1}}}}},
                "split": {"case_executions": {0: {"executions": 1, "arcs": split_arcs}}},
                "join": {"case_executions": join_executions},
                "end": {"case_executions": {0: {"executions": 1, "arcs": {}}}},
            }

        def get_element_executions(self, case_id, element_id):
            return self.data.get(element_id, {}).get("case_executions", {}).get(
                case_id, {}
            ).get("executions", 0)

        def find_issues(self):
            return []

    nodes = {
        "start": SimpleNamespace(
            type=BPMN.START_EVENT, incoming_flows=[], outgoing_flows=["f0"]
        ),
        "split": SimpleNamespace(
            type=BPMN.PARALLEL_GATEWAY,
            incoming_flows=["f0"],
            outgoing_flows=["f1", "f2"],
        ),
        "task-a": SimpleNamespace(
            type=BPMN.TASK, incoming_flows=["f1"], outgoing_flows=["f3"]
        ),
        "task-b": SimpleNamespace(
            type=BPMN.TASK, incoming_flows=["f2"], outgoing_flows=["f4"]
        ),
        "join": SimpleNamespace(
            type=BPMN.PARALLEL_GATEWAY,
            incoming_flows=["f3", "f4"],
            outgoing_flows=["f5"],
        ),
        "end": SimpleNamespace(
            type=BPMN.END_EVENT, incoming_flows=["f5"], outgoing_flows=[]
        ),
    }
    graph = SimpleNamespace(
        element_info=nodes,
        flow_arcs={
            "f0": ["start", "split"],
            "f1": ["split", "task-a"],
            "f2": ["split", "task-b"],
            "f3": ["task-a", "join"],
            "f4": ["task-b", "join"],
            "f5": ["join", "end"],
        },
        starting_event="start",
        simulation_execution_stats=ExecutionStats(),
    )
    trace = SimpleNamespace(p_case=0)

    def compute(trace, kpi, model_type):
        for field in ("cycle_time", "processing_time", "waiting_time"):
            getattr(kpi, field).add_value(1)

    log_info = SimpleNamespace(
        sim_setup=SimpleNamespace(bpmn_graph=graph, model_type="CRISP"),
        trace_list=[trace],
        compute_execution_times=compute,
    )
    aggregate = SimpleNamespace(
        **{
            field: SimpleNamespace(count=1)
            for field in ("cycle_time", "processing_time", "waiting_time")
        }
    )
    return log_info, aggregate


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
        self.assertEqual(
            result["parallel_join_diagnostics"]["status"], "not_applicable"
        )

    def test_parallel_join_and_split_arcs_are_verified_per_case(self):
        log_info, aggregate = _parallel_log_info()
        result = adapter._completion_summary(log_info, aggregate, 1, [])
        self.assertEqual(
            result["parallel_join_diagnostics"]["status"], "verified"
        )
        self.assertEqual(
            result["parallel_join_diagnostics"]["checked_end_events"], ["end"]
        )
        self.assertEqual(result["parallel_join_diagnostics"]["checked_cases"], 1)
        self.assertFalse(result["parallel_join_diagnostics"]["residual_tokens_checked"])
        self.assertFalse(result["parallel_branch_completion_verified"])

    def test_end_reach_does_not_hide_missing_join_or_branch(self):
        for kwargs, expected_issue in (
            ({"omit_join": True}, "missing_join_id"),
            ({"missing_branch_arc": True}, "missing_flow_id"),
        ):
            with self.subTest(kwargs=kwargs):
                log_info, aggregate = _parallel_log_info(**kwargs)
                result = adapter._completion_summary(log_info, aggregate, 1, [])
                diagnostics = result["parallel_join_diagnostics"]
                self.assertEqual(diagnostics["status"], "incomplete")
                self.assertTrue(
                    any(expected_issue in issue for issue in diagnostics["failed_cases"])
                )
                self.assertEqual(result["cases_reaching_end"], 1)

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
