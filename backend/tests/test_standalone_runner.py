import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from run_configuration_g import PACKAGE_ROOT, _analyze_results, _load_config, run


class StandaloneRunnerConfigTests(unittest.TestCase):
    def setUp(self):
        self.config_dir = PACKAGE_ROOT / "configs"
        self.template_path = self.config_dir / "quick_smoke.json"
        self.template = json.loads(self.template_path.read_text(encoding="utf-8"))

    def load_config(self, **updates):
        config = {**self.template, **updates}
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            suffix=".json",
            dir=self.config_dir,
            delete=False,
        ) as file:
            json.dump(config, file)
            path = Path(file.name)
        try:
            return _load_config(path)
        finally:
            path.unlink()

    def test_quick_smoke_paths_resolve_inside_package(self):
        config = _load_config(self.template_path)
        self.assertTrue(config["bpmn_path"].is_file())
        self.assertTrue(config["json_path"].is_file())
        self.assertTrue(config["output_dir"].is_relative_to(PACKAGE_ROOT))

    def test_sobol_requires_positive_finite_reference_delta(self):
        base = {
            "method": "sobol",
            "n_samples": 16,
            "gateway_reference_morris_delta": 0.6,
        }
        self.assertEqual(self.load_config(**base)["gateway_reference_morris_delta"], 0.6)
        for invalid in (None, 0, -0.1, float("inf"), "0.6"):
            with self.subTest(delta=invalid):
                with self.assertRaises(ValueError):
                    self.load_config(
                        method="sobol",
                        n_samples=16,
                        gateway_reference_morris_delta=invalid,
                    )

    def test_output_can_be_outside_standalone_package(self):
        config = self.load_config(output_dir="../../outside")
        self.assertEqual(config["output_dir"], (self.config_dir / "../../outside").resolve())

    def test_n_jobs_must_be_a_positive_integer(self):
        self.assertEqual(self.load_config(n_jobs=2)["n_jobs"], 2)
        for value in (0, -1, True, 1.5):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "n_jobs"):
                self.load_config(n_jobs=value)

    def test_gateway_group_selection_defaults_and_validation(self):
        self.assertIn("GW", self.load_config()["parameter_groups"])
        shared = ["TRD", "AD", "RC", "AC", "RN"]
        self.assertEqual(self.load_config(parameter_groups=shared)["parameter_groups"], shared)
        for invalid in (["TRD"], shared + ["GW", "GW"], shared + ["unknown"]):
            with self.subTest(groups=invalid), self.assertRaisesRegex(ValueError, "parameter_groups"):
                self.load_config(parameter_groups=invalid)
        config = self.load_config(parameter_groups=shared, method="sobol", n_samples=16,
                                  gateway_reference_morris_delta=0.6)
        self.assertEqual(config["parameter_groups"], shared)
        with self.assertRaisesRegex(ValueError, "first/total"):
            self.load_config(parameter_groups=shared, method="sobol", n_samples=16,
                             calc_second_order=True, gateway_reference_morris_delta=0.6)
        with self.assertRaisesRegex(ValueError, "power of two"):
            self.load_config(parameter_groups=shared, method="sobol", n_samples=6,
                             gateway_reference_morris_delta=0.6)

    def test_calendar_seed_is_forwarded_without_changing_other_seeds(self):
        config = {**self.template, "calendar_seed": 200}
        with tempfile.TemporaryDirectory() as directory:
            config["bpmn_path"] = str(PACKAGE_ROOT / "examples" / "minimal_process" / "minimal_process.bpmn")
            config["json_path"] = str(PACKAGE_ROOT / "examples" / "minimal_process" / "minimal_process.json")
            config_path = Path(directory) / "config.json"
            config_path.write_text(json.dumps(config), encoding="utf-8")
            with patch("run_configuration_g.run_simulation_pipeline", return_value="done") as pipeline:
                run(config_path, generate_only=True, output_dir=Path(directory) / "output")
            kwargs = pipeline.call_args.kwargs
            self.assertEqual(kwargs["seed"], 100)
            self.assertEqual(kwargs["calendar_seed"], 200)
            self.assertEqual(kwargs["simulation_seed"], 100)
            self.assertEqual(kwargs["configuration_g"]["resource_allocation_seed"], 7)

    def test_run_forwards_external_output_and_workers(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "external"
            with patch("run_configuration_g.run_simulation_pipeline", return_value="done") as pipeline:
                run(self.template_path, generate_only=True, output_dir=output, n_jobs=2)
            self.assertEqual(
                pipeline.call_args.kwargs["simulation_results_folder"],
                str(output / "allocation_seed_7"),
            )
            self.assertEqual(pipeline.call_args.kwargs["n_jobs"], 2)
            self.assertTrue((output / "run_summary.json").is_file())

    def test_resource_allocation_seeds_must_be_unique(self):
        with self.assertRaisesRegex(ValueError, "must not contain duplicates"):
            self.load_config(resource_allocation_seeds=[7, 7])

    def test_analysis_finds_kpis_in_case_count_subdirectories(self):
        with tempfile.TemporaryDirectory() as directory:
            run_dir = Path(directory)
            input_dir = run_dir / "sensitivity_analysis_inputs"
            case_dir = input_dir / "run_avg_10_cases"
            case_dir.mkdir(parents=True)
            pd.DataFrame(
                [
                    {
                        "sample_id": 0,
                        "metric": "cycle_time",
                        "min": 12.0,
                        "max": 12.0,
                        "avg": 12.0,
                        "total": 120.0,
                        "count": 10.0,
                    }
                ]
            ).to_parquet(case_dir / "process_kpis_10_cases.parquet")
            (input_dir / "sa_config.json").write_text(
                json.dumps({"samples": []}), encoding="utf-8"
            )

            with (
                patch("run_configuration_g.PACKAGE_ROOT", run_dir),
                patch("run_configuration_g.run_sensitivity_analysis") as analyze,
            ):
                _analyze_results(
                    run_dir,
                    {"kpis": ["cycle_time"], "method": "morris"},
                )

            self.assertEqual(analyze.call_args.kwargs["kpi"], "cycle_time")
            self.assertEqual(
                len(analyze.call_args.kwargs["process_kpis"]),
                1,
            )
            self.assertEqual(
                analyze.call_args.kwargs["process_kpis"]["num_cases"].tolist(),
                [10],
            )


if __name__ == "__main__":
    unittest.main()
