import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from run_configuration_g import PACKAGE_ROOT, _analyze_results, _load_config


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

    def test_output_must_remain_inside_standalone_package(self):
        with self.assertRaisesRegex(ValueError, "inside this standalone package"):
            self.load_config(output_dir="../../outside")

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
