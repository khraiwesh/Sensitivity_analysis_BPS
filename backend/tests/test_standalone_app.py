import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import app


class StandaloneAppTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.tempdir = tempfile.TemporaryDirectory()
        self.output_root = Path(self.tempdir.name) / "outputs"
        self.model_paths = (
            Path(self.tempdir.name) / "model.bpmn",
            Path(self.tempdir.name) / "model.json",
        )
        self.patches = [
            patch("app.OUTPUT_ROOT", self.output_root),
            patch("app.extract_uploaded_files", return_value=self.model_paths),
            patch("app.cleanup_files"),
            patch("app.run_simulation_pipeline"),
        ]
        self.output_mock, self.upload_mock, self.cleanup_mock, self.pipeline_mock = [
            patcher.start() for patcher in self.patches
        ]
        self.addCleanup(self.stop_patches)

    def stop_patches(self):
        for patcher in reversed(self.patches):
            patcher.stop()
        self.tempdir.cleanup()

    def post_simulation(self, **overrides):
        form = {
            "bpmn": (bytes("model", "utf-8"), "model.bpmn"),
            "json": (bytes("{}", "utf-8"), "model.json"),
            "method": "morris",
            "n_trajectories": "1",
            "num_levels": "4",
            "cases_list": "[10]",
            "replication_runs": "1",
            "seed": "100",
            "simulation_seed": "100",
            "resource_allocation_seeds": "[1,7]",
            "configuration_g": json.dumps(
                {
                    "trd_f": 0.2,
                    "ad_f": 0.2,
                    "rc_f": 0.2,
                    "ac_f": 0.2,
                    "gateway_aitchison_step": 0.23,
                    "resource_quantity_f": 0.2,
                }
            ),
            "simulation_results_folder": "app_test",
        }
        form.update(overrides)
        return self.client.post("/simulate", data=form, content_type="multipart/form-data")

    def test_simulation_runs_once_per_unique_allocation_seed(self):
        response = self.post_simulation()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["allocation_seeds"], [1, 7])
        self.assertEqual(self.pipeline_mock.call_count, 2)
        self.assertEqual(
            [
                call.kwargs["configuration_g"]["resource_allocation_seed"]
                for call in self.pipeline_mock.call_args_list
            ],
            [1, 7],
        )
        self.assertTrue(
            all(call.kwargs["configuration_mode"] == "G" for call in self.pipeline_mock.call_args_list)
        )

    def test_duplicate_allocation_seeds_are_rejected(self):
        response = self.post_simulation(resource_allocation_seeds="[7,7]")
        self.assertEqual(response.status_code, 400)
        self.assertIn("must not contain duplicates", response.get_json()["error"])
        self.pipeline_mock.assert_not_called()

    def test_sobol_requires_reference_morris_delta(self):
        response = self.post_simulation(method="sobol", n_samples="16")
        self.assertEqual(response.status_code, 400)
        self.assertIn("requires gateway_reference_morris_delta", response.get_json()["error"])
        self.pipeline_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
