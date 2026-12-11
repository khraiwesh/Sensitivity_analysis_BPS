import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from src.simulation_pipeline.individual_parameter_reporting import analyze_exp04_store


ROOT = Path(__file__).resolve().parents[2]


class HandoverTests(unittest.TestCase):
    def test_python_api_rejects_unverified_screening_before_analysis(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "unverified.json"
            path.write_text('{"schema_version": 1}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Only EXP03 recovery-job"):
                analyze_exp04_store(
                    store_dir="nonexistent-store",
                    output_dir="nonexistent-output",
                    screening_results=path,
                )

    def test_unverified_screening_is_rejected_before_analysis(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "unverified.json"
            path.write_text('{"schema_version": 1}', encoding="utf-8")
            command = [
                sys.executable, "-B",
                str(ROOT / "experiments" / "EXP04_individual_parameters" / "analyze_exp04.py"),
                "--store", "nonexistent-store", "--output", "nonexistent-output",
                "--screening-results", str(path),
            ]
            result = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Only EXP03 recovery-job", result.stderr)


if __name__ == "__main__":
    unittest.main()
