import copy
import json
import os
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from src.simulation_pipeline.simulation.scylla_model_generator_v2 import (
    SCYLLA_NAMESPACE,
    ScyllaModelGeneratorV2,
)


ROOT = Path(__file__).resolve().parent.parent
BPIC_JSON = ROOT / "example_sensitivity_analysis_inputs" / "BPIC_2012" / "BPIC_2012_train.json"
BPIC_BPMN = BPIC_JSON.with_suffix(".bpmn")
NAMESPACE = {"bsim": SCYLLA_NAMESPACE}
SCYLLA_JAR = Path(r"C:\Users\Samira\Downloads\scylla\scylla.jar")
JAVA = Path(r"C:\Java11\jdk-11.0.20+8-jre\bin\java.exe")


class ScyllaCalendarXmlTest(unittest.TestCase):
    def test_resource_timetables_and_arrival_availability_are_serialized(self):
        config = json.loads(BPIC_JSON.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            global_xml = directory / "global.xml"
            ScyllaModelGeneratorV2.json_to_global_xml(str(BPIC_JSON), str(global_xml))

            global_root = ET.parse(global_xml).getroot()
            timetable_ids = {
                timetable.get("id")
                for timetable in global_root.findall(".//bsim:timetable", NAMESPACE)
            }
            referenced_timetable_ids = {
                resource.get("defaultTimetableId")
                for resource in global_root.findall(".//bsim:dynamicResource", NAMESPACE)
                if resource.get("defaultTimetableId")
            }
            self.assertTrue(timetable_ids)
            self.assertTrue(referenced_timetable_ids)
            self.assertTrue(referenced_timetable_ids <= timetable_ids)

            full_availability = copy.deepcopy(config)
            full_availability["arrival_time_calendar"] = [{
                "from": "MONDAY",
                "to": "SUNDAY",
                "beginTime": "00:00:00",
                "endTime": "23:59:59",
            }]
            limited_availability = copy.deepcopy(full_availability)
            limited_availability["arrival_time_calendar"][0]["endTime"] = "02:00:00"

            full_json = directory / "full.json"
            limited_json = directory / "limited.json"
            full_json.write_text(json.dumps(full_availability), encoding="utf-8")
            limited_json.write_text(json.dumps(limited_availability), encoding="utf-8")
            full_xml = directory / "full.xml"
            limited_xml = directory / "limited.xml"
            ScyllaModelGeneratorV2.json_to_scylla_xml(
                str(full_json), str(full_xml), str(BPIC_BPMN), 5
            )
            ScyllaModelGeneratorV2.json_to_scylla_xml(
                str(limited_json), str(limited_xml), str(BPIC_BPMN), 5
            )

            full_mean = self._arrival_mean(full_xml)
            limited_mean = self._arrival_mean(limited_xml)
            self.assertGreater(limited_mean, full_mean)

    def test_two_hour_resource_availability_changes_scylla_cycle_time(self):
        config = json.loads(BPIC_JSON.read_text(encoding="utf-8"))
        full_availability = copy.deepcopy(config)
        limited_availability = copy.deepcopy(config)
        for calendar in full_availability["resource_calendars"]:
            calendar["time_periods"] = [{
                "from": "MONDAY",
                "to": "SUNDAY",
                "beginTime": "00:00:00",
                "endTime": "23:59:59",
            }]
        for calendar in limited_availability["resource_calendars"]:
            calendar["time_periods"] = [{
                "from": "MONDAY",
                "to": "SUNDAY",
                "beginTime": "12:00:00",
                "endTime": "14:00:00",
            }]

        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            full_json = directory / "resources-24-hour.json"
            limited_json = directory / "resources-2-hour.json"
            full_json.write_text(json.dumps(full_availability), encoding="utf-8")
            limited_json.write_text(json.dumps(limited_availability), encoding="utf-8")

            full_xes, full_global_xml = self._run_scylla(full_json, directory / "full")
            limited_xes, limited_global_xml = self._run_scylla(limited_json, directory / "limited")

            self.assertNotEqual(full_global_xml.read_bytes(), limited_global_xml.read_bytes())
            full_timestamps = self._event_timestamps(full_xes)
            limited_timestamps = self._event_timestamps(limited_xes)

        self.assertGreater(max(limited_timestamps), max(full_timestamps))

    @staticmethod
    def _run_scylla(json_path: Path, work_dir: Path) -> tuple[Path, Path]:
        work_dir.mkdir()
        global_xml = work_dir / "global.xml"
        simulation_xml = work_dir / "simulation.xml"
        ScyllaModelGeneratorV2.json_to_global_xml(str(json_path), str(global_xml), seed=100)
        ScyllaModelGeneratorV2.json_to_scylla_xml(
            str(json_path), str(simulation_xml), str(BPIC_BPMN), 2, seed=100
        )
        output_prefix = work_dir / "output"
        output_prefix.mkdir()
        result = subprocess.run(
            [
                str(JAVA), "-jar", str(SCYLLA_JAR), "--headless",
                f"--config={global_xml}", f"--bpmn={BPIC_BPMN}",
                f"--sim={simulation_xml}", "--enable-bps-logging",
                f"--output={output_prefix}{os.sep}",
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if result.returncode != 0:
            raise AssertionError(result.stderr)
        xes_files = list(work_dir.glob("output_*/*.xes"))
        if not xes_files:
            raise AssertionError("Scylla did not create an XES log.")
        return xes_files[0], global_xml

    @staticmethod
    def _event_timestamps(xes_path: Path) -> list[str]:
        root = ET.parse(xes_path).getroot()
        return [
            element.get("value")
            for element in root.iter()
            if element.tag.rsplit("}", 1)[-1] == "date"
            and element.get("key") == "time:timestamp"
            and element.get("value")
        ]

    @staticmethod
    def _arrival_mean(xml_path: Path) -> float:
        root = ET.parse(xml_path).getroot()
        value = next(iter(root.findall(".//bsim:arrivalRate/*/*", NAMESPACE))).text
        return float(value)


if __name__ == "__main__":
    unittest.main()