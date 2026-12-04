import gc
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "backend"))
import recover_configuration_g_acr_seed200_t80 as recovery
import recover_configuration_g_range as range_recovery
import run_configuration_g_independent_validation as campaign
from audit_t40_prefixes import ORIGINAL, EXPECTED_PLAN_SHA, build_config
from audit_t40_callcenter_diff import differences
from prepare_t40_recovery import (
    create_baseline_validator, validate_configuration, convert_samples,
    extract_parameters, gateway_probabilities_from_ilr, run_sampling,
)
from t40_occurrences import load_verified_configuration

HERE = Path(__file__).parent
RESULT = HERE / "test_t40_recovery_validation_result.json"


class RecoveryValidationTests(unittest.TestCase):
    def test_direct_and_shared_t40_configurations(self):
        plan = campaign.read(ORIGINAL / "plan.json")
        self.assertEqual(recovery._file_sha256(ORIGINAL / "plan.json"), EXPECTED_PLAN_SHA)
        representatives = campaign.read(HERE / "test_t40_occurrences_result.json")["checks"]
        results = []
        with tempfile.TemporaryDirectory(prefix="t40_recovery_test_") as temporary:
            parser_input = Path(temporary) / "config.json"
            for dataset, data in plan["datasets"].items():
                base = campaign.read(data["baseline_json_path"])
                tables, task_warning, arrival_warning = extract_parameters(
                    base, bpmn_path=data["bpmn_path"], seed=100,
                    include_fixed_task_distributions=True,
                    include_fixed_arrival_distribution=True, **campaign.FLAGS,
                )
                self.assertFalse(task_warning["distributions"] or arrival_warning)
                merged, problem, raw, expanded = run_sampling(
                    tables, is_sobol=False, is_groups=True, n_trajectories=40,
                    num_levels=4, seed=100, configuration_mode="G",
                    configuration_g={**campaign.MEDIUM, "resource_allocation_seed": 13},
                    **campaign.FLAGS,
                )
                gateways = gateway_probabilities_from_ilr(
                    samples=expanded[140:280], merged_parameters=merged,
                    gateways=tables["gateways"],
                    aitchison_step=campaign.MEDIUM["gateway_aitchison_step"], morris_delta=.6,
                )
                baseline, gateway_baselines, indices = create_baseline_validator(base, problem)
                cache = {}
                cases = [row for row in representatives if row["dataset"] == dataset and row["design"] == "T40"]
                self.assertEqual({row["kind"] for row in cases}, {"direct", "deduplicated"})
                for case in cases:
                    allocation, sample = case["allocation"], case["sample_id"]
                    digest, item, _, original = load_verified_configuration(
                        data, plan["files"], allocation, sample
                    )
                    start = 140 + ((sample - 140) // 5) * 5
                    if dataset == "Sepsis":
                        start = 140
                        stop = 280
                    else:
                        stop = start + 5
                    converted = convert_samples(
                        samples=expanded[start:stop], merged_parameters=merged, parameter_tables=tables,
                        configuration_mode="G",
                        configuration_g={**campaign.MEDIUM, "resource_allocation_seed": allocation},
                        morris_delta=.6, calendar_rescaling_mode="corrected",
                        calendar_rounding_mode="ceiling", **campaign.FLAGS,
                    )
                    local = sample - start
                    rows = converted["gateways"]["sample"] == local
                    converted["gateways"].loc[rows, "probability"] = gateways[sample - 140]
                    generated = build_config(base, tables, converted, local)
                    actual_digest = recovery._canonical_sha256(generated)
                    if dataset != "Sepsis":
                        self.assertEqual(actual_digest, digest)
                        self.assertEqual(
                            range_recovery._ordered_hash(generated), item["ordered_sha256"]
                        )
                    else:
                        changes = list(differences(original, generated))
                        self.assertTrue(changes)
                        self.assertTrue(all(path[0] in ("arrival_time_calendar", "resource_calendars")
                                            for path, _, _, _ in changes))
                    validate_configuration(generated, base, raw[sample], baseline,
                                           gateway_baselines, indices, cache, parser_input)
                    results.append({"dataset": dataset, "allocation": allocation,
                                    "sample_id": sample, "kind": case["kind"],
                                    "original_configuration_sha256": digest,
                                    "generated_configuration_sha256": actual_digest,
                                    "source_sample_id": item["sample_id"], "parser_passed": True})
                    del original, generated, converted
                    gc.collect()
                del tables, expanded, baseline, cache
                gc.collect()
        recovery._atomic_json(RESULT, {"status": "passed", "checks": results})


if __name__ == "__main__":
    unittest.main(verbosity=2)
