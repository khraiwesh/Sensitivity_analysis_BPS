import json
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

import numpy as np

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PACKAGE_ROOT / "backend"))

from run_configuration_g import _load_config, run
from src.simulation_pipeline.run_simulation_pipeline import run_simulation_pipeline
from src.simulation_pipeline.extract_parameters.build_base_calendar import (
    build_calendar_with_neighbors,
    infer_calendar_resolution_minutes,
)


class IndependentCalendarSeedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.addClassCleanup(cls.temp.cleanup)
        template = json.loads(
            (PACKAGE_ROOT / "configs" / "quick_smoke.json").read_text(encoding="utf-8")
        )
        template["bpmn_path"] = str(
            PACKAGE_ROOT / "examples" / "minimal_process" / "minimal_process.bpmn"
        )
        template["json_path"] = str(
            PACKAGE_ROOT / "examples" / "minimal_process" / "minimal_process.json"
        )
        template["n_trajectories"] = 6
        cls.model = json.loads(Path(template["json_path"]).read_text(encoding="utf-8"))
        cls.base = build_calendar_with_neighbors(infer_calendar_resolution_minutes(cls.model))
        cls.runs = {}
        settings = (
            ("m100_c200", 100, 200),
            ("m200_c200", 200, 200),
            ("m100_c300", 100, 300),
            ("m100_c100", 100, 100),
            ("legacy", 100, None),
        )
        for name, sampling_seed, calendar_seed in settings:
            config = dict(template, seed=sampling_seed, output_dir=str(cls.root / name))
            if calendar_seed is not None:
                config["calendar_seed"] = calendar_seed
            config_path = cls.root / (name + ".json")
            config_path.write_text(json.dumps(config), encoding="utf-8")
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                with patch(
                    "src.simulation_pipeline.run_simulation_pipeline.simulate_samples",
                    side_effect=AssertionError("Simulation must not be executed"),
                ):
                    run(config_path, generate_only=True)
            directory = cls.root / name / "allocation_seed_7"
            design = json.loads(
                (directory / "sensitivity_analysis_inputs" / "sa_config.json").read_text()
            )
            samples = {}
            for path in sorted((directory / "samples").glob("*.json")):
                samples.update(json.loads(path.read_text(encoding="utf-8")))
            cls.runs[name] = {
                "design": design,
                "samples": samples,
                "user_config": json.loads((directory / "user_config.json").read_text()),
            }

    def _slots(self, periods):
        days = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]
        slots = set()
        for period in periods:
            start = days.index(period["from"].upper())
            stop = days.index(period["to"].upper())
            selected = []
            while True:
                selected.append(days[start])
                if start == stop:
                    break
                start = (start + 1) % 7
            mask = (
                self.base["day"].isin(selected)
                & (self.base["beginTime"] >= period["beginTime"])
                & (self.base["endTime"] <= period["endTime"])
            )
            slots.update(self.base.loc[mask, "slot_id"].tolist())
        return frozenset(slots)

    def _mappings(self, run_name):
        data = self.runs[run_name]
        groups = data["design"]["problem"]["groups"]
        indices = {
            "arrival": groups.index("Arrival Calendar"),
            "resource": groups.index("Resource Calendars"),
            "quantity": groups.index("Resource Numbers"),
        }
        mappings = {name: {} for name in indices}
        for index, row in enumerate(data["design"]["samples"]):
            config = data["samples"][str(index)]
            values = {
                "arrival": self._slots(config["arrival_time_calendar"]),
                "resource": {
                    item["id"]: self._slots(item["time_periods"])
                    for item in config["resource_calendars"]
                },
                "quantity": config["resource_profiles"],
            }
            for name, column in indices.items():
                level = round(row[column], 8)
                if level in mappings[name]:
                    self.assertEqual(mappings[name][level], values[name])
                mappings[name][level] = values[name]
        return mappings

    def test_sampling_seed_changes_design_not_calendar_or_resource_mappings(self):
        a = self.runs["m100_c200"]["design"]
        b = self.runs["m200_c200"]["design"]
        self.assertFalse(np.array_equal(a["samples"], b["samples"]))
        one, two = self._mappings("m100_c200"), self._mappings("m200_c200")
        for group in ("arrival", "resource", "quantity"):
            self.assertEqual(set(one[group]), {0.05, 0.35, 0.65, 0.95})
            self.assertEqual(one[group], two[group])

    def test_calendar_seed_changes_masks_not_design_or_magnitudes(self):
        a, b = self.runs["m100_c200"], self.runs["m100_c300"]
        self.assertEqual(a["design"], b["design"])
        one, two = self._mappings("m100_c200"), self._mappings("m100_c300")
        self.assertEqual(one["quantity"], two["quantity"])
        self.assertTrue(any(one["arrival"][level] != two["arrival"][level] for level in one["arrival"]))
        self.assertTrue(any(one["resource"][level] != two["resource"][level] for level in one["resource"]))
        for level in one["arrival"]:
            self.assertEqual(len(one["arrival"][level]), len(two["arrival"][level]))
        for level in one["resource"]:
            self.assertEqual(
                {key: len(slots) for key, slots in one["resource"][level].items()},
                {key: len(slots) for key, slots in two["resource"][level].items()},
            )

    def test_masks_are_nested_for_each_calendar_seed(self):
        for name in ("m100_c200", "m100_c300"):
            mapping = self._mappings(name)
            for group in ("arrival", "resource"):
                levels = sorted(mapping[group])
                self.assertEqual(levels, [0.05, 0.35, 0.65, 0.95])
                for low, high in zip(levels, levels[1:]):
                    if group == "arrival":
                        self.assertTrue(mapping[group][low] <= mapping[group][high])
                    else:
                        for calendar in mapping[group][low]:
                            self.assertTrue(
                                mapping[group][low][calendar] <= mapping[group][high][calendar]
                            )

    def test_omitted_calendar_seed_matches_explicit_sampling_seed(self):
        legacy, explicit = self.runs["legacy"], self.runs["m100_c100"]
        self.assertEqual(legacy["design"], explicit["design"])
        self.assertEqual(legacy["samples"], explicit["samples"])
        self.assertIsNone(legacy["user_config"]["calendar_seed"])
        self.assertEqual(legacy["user_config"]["effective_calendar_seed"], 100)

    def test_recorded_simulation_and_allocation_seeds_are_unchanged(self):
        for data in self.runs.values():
            self.assertEqual(data["user_config"]["simulation_seed"], 100)
            self.assertEqual(data["user_config"]["configuration_g"]["resource_allocation_seed"], 7)
        self.assertEqual(self.runs["m100_c200"]["user_config"]["calendar_seed"], 200)
        self.assertEqual(self.runs["m100_c200"]["user_config"]["effective_calendar_seed"], 200)

    def test_calendar_seed_validation(self):
        base = json.loads((PACKAGE_ROOT / "configs" / "quick_smoke.json").read_text())
        base["bpmn_path"] = str(PACKAGE_ROOT / "examples" / "minimal_process" / "minimal_process.bpmn")
        base["json_path"] = str(PACKAGE_ROOT / "examples" / "minimal_process" / "minimal_process.json")
        path = self.root / "invalid.json"
        for value in (-1, True, 1.5, "200"):
            with self.subTest(value=value):
                path.write_text(json.dumps(dict(base, calendar_seed=value)), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "calendar_seed"):
                    _load_config(path)
        path.write_text(json.dumps(dict(base, calendar_seed=0)), encoding="utf-8")
        self.assertEqual(_load_config(path)["calendar_seed"], 0)
        path.write_text(json.dumps(dict(base, calendar_seed=None)), encoding="utf-8")
        self.assertIsNone(_load_config(path)["calendar_seed"])

    def test_pipeline_rejects_invalid_calendar_seed_before_io(self):
        for value in (-1, True, 1.5, "200"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "calendar_seed"):
                run_simulation_pipeline(
                    bpmn_path="unused.bpmn",
                    json_path="unused.json",
                    is_sobol=False,
                    is_groups=True,
                    is_gateway=True,
                    is_arrival_distribution=True,
                    is_arrival_calendar=True,
                    is_tasks_resources=True,
                    is_resource_calendars=True,
                    is_resource_numbers=True,
                    replication_runs=1,
                    cases_list=[10],
                    simulation_results_folder=str(self.root / "invalid-output"),
                    calendar_seed=value,
                )


if __name__ == "__main__":
    unittest.main()
