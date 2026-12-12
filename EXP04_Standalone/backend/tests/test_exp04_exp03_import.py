import csv
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import venv
from unittest.mock import patch

from src.simulation_pipeline.exp03_screening_import import (
    _source_python_path, import_exp03,
)
from src.simulation_pipeline.individual_parameter_reporting import (
    analyze_exp04_store, read_exp04_json_report,
)
import test_exp04_reporting as fixtures


ROOT = Path(__file__).resolve().parents[2]
SOURCE = os.environ.get("EXP03_SOURCE_PACKAGE")


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Exp03InterpreterPathTests(unittest.TestCase):
    def test_interpreter_path_keeps_relative_venv_location(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            self.assertEqual(
                _source_python_path(base, str(Path("venv") / "bin" / "python")),
                (base / "venv" / "bin" / "python").absolute(),
            )
            with self.assertRaisesRegex(ValueError, "missing Python interpreter"):
                _source_python_path(base, "")

    def test_import_passes_venv_path_instead_of_resolved_base_interpreter(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            interpreter = base / "venv" / "bin" / "python"
            descriptor = base / "screening.json"
            descriptor.write_text(json.dumps({
                "schema_version": 1, "format": "exp03_recovery_job",
                "source_package": str(base / "package"),
                "source_python": str(interpreter),
                "jobs_manifest": str(base / "jobs.json"), "job_id": "job",
            }), encoding="utf-8")
            original_resolve = Path.resolve

            def simulated_symlink_resolution(path, *args, **kwargs):
                if path == interpreter:
                    return base / "base-python"
                return original_resolve(path, *args, **kwargs)

            failed = subprocess.CompletedProcess([], 1, stdout="", stderr="sentinel")
            with patch.object(Path, "resolve", autospec=True,
                              side_effect=simulated_symlink_resolution), \
                 patch("src.simulation_pipeline.exp03_screening_import._verify_source_before_execution"), \
                 patch("src.simulation_pipeline.exp03_screening_import.subprocess.run",
                       return_value=failed) as run:
                with self.assertRaisesRegex(ValueError, "sentinel"):
                    import_exp03(descriptor)
            self.assertEqual(run.call_args.args[0][0], str(interpreter))

    @unittest.skipUnless(os.name == "posix", "Requires a POSIX symlinked venv.")
    def test_symlinked_venv_interpreter_runs_in_its_own_environment(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            environment = base / "venv"
            venv.EnvBuilder(symlinks=True, with_pip=False).create(environment)
            executable = environment / "bin" / "python"
            self.assertTrue(executable.is_symlink())
            selected = _source_python_path(base, str(executable.relative_to(base)))
            self.assertNotEqual(selected, selected.resolve())
            process = subprocess.run(
                [str(selected), "-c", "import sys; print(sys.prefix)"],
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(Path(process.stdout.strip()).resolve(), environment.resolve())


@unittest.skipUnless(SOURCE, "Set EXP03_SOURCE_PACKAGE to the original EXP03 source package.")
class Exp03ImportIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="exp04-exp03-fixture-")
        cls.root = Path(cls.temporary.name)
        cls.package = cls.root / "source-package"
        source = Path(SOURCE)
        ignored = shutil.ignore_patterns(".venv", "__pycache__", "*.pyc", "outputs", ".git")
        shutil.copytree(source / "backend", cls.package / "backend", ignore=ignored)
        for name in ("EXP01_independent_seeds", "EXP03_morris_vs_sobol"):
            shutil.copytree(source / "experiments" / name,
                            cls.package / "experiments" / name, ignore=ignored)
        original_adapter = os.environ.get("EXP03_ADAPTER_FIXTURE")
        if original_adapter:
            target = cls.package / "backend" / "src" / "simulation_pipeline" / "simulation" / "prosimos_simulator.py"
            target.write_bytes(Path(original_adapter).read_bytes())
        files = []
        for path in sorted(cls.package.rglob("*")):
            if path.is_file():
                files.append({"path": path.relative_to(cls.package).as_posix(),
                              "size_bytes": path.stat().st_size, "sha256": _sha(path)})
        (cls.package / "package_manifest.json").write_text(
            json.dumps({"schema_version": 1, "files": files}), encoding="utf-8"
        )

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def _fixture(self, method, variant):
        destination = self.root / f"{method}-{variant}"
        destination.mkdir()
        env = os.environ.copy()
        env["PYTHONPATH"] = str(ROOT / "scripts" / "no_simulation_guard")
        process = subprocess.run(
            [sys.executable, "-B", str(ROOT / "backend" / "tests" / "exp03_fixture_builder.py"),
             str(self.package), str(destination), method, variant],
            env=env, capture_output=True, text=True, check=False,
        )
        self.assertEqual(process.returncode, 0, process.stderr)
        data = json.loads(process.stdout.splitlines()[-1])
        descriptor = destination / "screening.json"
        descriptor.write_text(json.dumps({
            "schema_version": 1, "format": "exp03_recovery_job",
            "source_package": str(self.package), "source_python": sys.executable,
            "jobs_manifest": data["manifest"], "job_id": data["job_id"],
        }), encoding="utf-8")
        return descriptor, data, destination / "run"

    def test_completed_morris_and_sobol_jobs_import_and_drive_hierarchy(self):
        for method, variant in (("morris", "with_gateway"), ("sobol", "with_gateway"),
                                ("morris", "without_gateway")):
            with self.subTest(method=method, variant=variant):
                descriptor, source, run = self._fixture(method, variant)
                before = {path.relative_to(run): _sha(path) for path in run.rglob("*") if path.is_file()}
                extra = self.package / "backend" / "unaudited.py"
                extra.write_text("", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "importable source inventory"):
                    import_exp03(descriptor)
                extra.unlink()
                document = import_exp03(descriptor)
                self.assertEqual(document["screening_metric"], "mu_star" if method == "morris" else "ST")
                group_count = 6 if variant == "with_gateway" else 5
                self.assertTrue(all(
                    len(record["group_rankings"]) == group_count
                    and all("confidence_half_width" in row for row in record["group_rankings"])
                    for record in document["records"]
                ))
                fingerprint = {f"{kind}_sha256": source["model"][f"{kind}_sha256"]
                               for kind in ("bpmn", "json")}
                store = self.root / f"{method}-{variant}-store"
                with patch.object(fixtures, "_MODEL_FINGERPRINT", fingerprint), \
                     patch.object(fixtures, "_SIMULATOR_VERSION", importlib.metadata.version("prosimos")):
                    for group in ("TRD", "RC", "GW", "AD", "AC"):
                        fixtures._write_morris_view(store, group)
                    fixtures._write_rn_view(store)
                output = self.root / f"{method}-{variant}-reports"
                summary = analyze_exp04_store(
                    store_dir=store, output_dir=output, screening_results=descriptor,
                    bootstrap_resamples=200,
                    impact_thresholds={"ACT": 0.05, "APT": 0.05, "AWT": 0.05},
                )
                self.assertEqual(summary["screening_provenance"][0]["screening_method"], method)
                comparisons = read_exp04_json_report(output / "hierarchical_comparison.json")
                self.assertEqual({row["top_k"] for row in comparisons}, {1, 2, 3, 4})
                self.assertTrue(all(len(row["screening_group_rankings"]) == group_count for row in comparisons))
                by_kpi = {record["kpi"]: record["group_rankings"] for record in document["records"]}
                self.assertTrue(all(row["screening_group_rankings"] == by_kpi[row["kpi"]]
                                    for row in comparisons))
                with (output / "hierarchical_comparison.csv").open(encoding="utf-8", newline="") as stream:
                    csv_rows = list(csv.DictReader(stream))
                self.assertEqual(json.loads(csv_rows[0]["screening_group_rankings"]),
                                 by_kpi[csv_rows[0]["kpi"]])
                if variant == "without_gateway":
                    self.assertTrue(all(row["screening_scope"] == "conditional_without_gateway"
                                        and row["not_screened_groups"] == ["GW"]
                                        for row in comparisons))
                savings = read_exp04_json_report(output / "computational_savings.json")
                self.assertTrue(all(row["cross_experiment_overlap_status"] == "not_verified"
                                    and row["hierarchical_total_simulation_count"] is None
                                    for row in savings))
                if method == "morris" and variant == "with_gateway":
                    cli_output = self.root / "cli-reports"
                    cli = [sys.executable, "-B",
                           str(ROOT / "experiments" / "EXP04_individual_parameters" / "analyze_exp04.py"),
                           "--store", str(store), "--output", str(cli_output),
                           "--bootstrap-resamples", "200", "--screening-results", str(descriptor)]
                    process = subprocess.run(cli, capture_output=True, text=True, check=False)
                    self.assertEqual(process.returncode, 0, process.stderr)
                    self.assertTrue(read_exp04_json_report(cli_output / "hierarchical_comparison.json"))
                after = {path.relative_to(run): _sha(path) for path in run.rglob("*") if path.is_file()}
                self.assertEqual(before, after)
                record = run / "recovery_records" / "replication_1" / "sample_0.json"
                content = json.loads(record.read_text(encoding="utf-8"))
                content["payload"]["runtime_seconds"] += 1
                record.write_text(json.dumps(content), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "source validation failed"):
                    import_exp03(descriptor)
                if method == "morris" and variant == "with_gateway":
                    rejected = subprocess.run(cli, capture_output=True, text=True, check=False)
                    self.assertNotEqual(rejected.returncode, 0)


if __name__ == "__main__":
    unittest.main()
