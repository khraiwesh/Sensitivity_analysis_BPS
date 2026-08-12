"""Diagnostic: does the 24h-vs-2h resource-calendar effect on cycle time hold up
(and how does its relative magnitude change) as process_instances grows from a
tiny synthetic count (2) up toward realistic production case counts (20-100)?

This reuses the real generator + real XESParser KPI extraction (0.7/0.3 split)
so the numbers are directly comparable to what the production pipeline computes.
"""
import copy
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from simulation_pipeline.simulation.scylla_model_generator_v2 import ScyllaModelGeneratorV2  # noqa: E402
from simulation_pipeline.simulation.xes_parser import XESParser  # noqa: E402

BPIC_JSON = ROOT.parent / "example_sensitivity_analysis_inputs" / "BPIC_2012" / "BPIC_2012_train.json"
BPIC_BPMN = BPIC_JSON.with_suffix(".bpmn")
SCYLLA_JAR = Path(r"C:\Users\Samira\Downloads\scylla\scylla.jar")
JAVA = Path(r"C:\Java11\jdk-11.0.20+8-jre\bin\java.exe")


def run_scylla(json_path: Path, work_dir: Path, num_cases: int) -> Path:
    work_dir.mkdir(parents=True)
    global_xml = work_dir / "global.xml"
    simulation_xml = work_dir / "simulation.xml"
    ScyllaModelGeneratorV2.json_to_global_xml(str(json_path), str(global_xml), seed=100)
    ScyllaModelGeneratorV2.json_to_scylla_xml(
        str(json_path), str(simulation_xml), str(BPIC_BPMN), num_cases, seed=100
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
        timeout=300,
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    xes_files = list(work_dir.glob("output_*/*.xes"))
    if not xes_files:
        raise AssertionError("Scylla did not create an XES log.")
    return xes_files[0]


def avg_cycle_time_minutes(xes_path: Path, num_cases: int) -> float:
    parser = XESParser()
    events_df = parser.parse_xes_file(str(xes_path))
    kpis_df = parser.extract_kpis(events_df, num_cases=num_cases)
    if kpis_df.empty:
        return float("nan")
    return float(kpis_df["cycle_time"].mean())


def build_variants(config):
    full_availability = copy.deepcopy(config)
    limited_availability = copy.deepcopy(config)
    for calendar in full_availability["resource_calendars"]:
        calendar["time_periods"] = [{
            "from": "MONDAY", "to": "SUNDAY",
            "beginTime": "00:00:00", "endTime": "23:59:59",
        }]
    for calendar in limited_availability["resource_calendars"]:
        calendar["time_periods"] = [{
            "from": "MONDAY", "to": "SUNDAY",
            "beginTime": "12:00:00", "endTime": "14:00:00",
        }]
    return full_availability, limited_availability


def main():
    config = json.loads(BPIC_JSON.read_text(encoding="utf-8"))
    full_availability, limited_availability = build_variants(config)

    with tempfile.TemporaryDirectory() as base:
        base = Path(base)
        full_json = base / "full.json"
        limited_json = base / "limited.json"
        full_json.write_text(json.dumps(full_availability), encoding="utf-8")
        limited_json.write_text(json.dumps(limited_availability), encoding="utf-8")

        for num_cases in (2, 20, 50, 100):
            full_dir = base / f"full_{num_cases}"
            limited_dir = base / f"limited_{num_cases}"
            full_xes = run_scylla(full_json, full_dir, num_cases)
            limited_xes = run_scylla(limited_json, limited_dir, num_cases)
            full_avg = avg_cycle_time_minutes(full_xes, num_cases)
            limited_avg = avg_cycle_time_minutes(limited_xes, num_cases)
            diff = limited_avg - full_avg
            pct = (diff / full_avg * 100.0) if full_avg else float("nan")
            print(
                f"cases={num_cases:>4}  full_avg={full_avg:10.2f}min  "
                f"limited_avg={limited_avg:10.2f}min  diff={diff:10.2f}min  ({pct:6.2f}%)"
            )


if __name__ == "__main__":
    main()
