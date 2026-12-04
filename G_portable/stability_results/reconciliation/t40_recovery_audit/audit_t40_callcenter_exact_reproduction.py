import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "backend"))
import recover_configuration_g_acr_seed200_t80 as recovery
import recover_configuration_g_range as range_recovery
import run_configuration_g_independent_validation as campaign
from audit_t40_prefixes import build_config
from src.simulation_pipeline.convert_samples.convert_samples import convert_samples
from src.simulation_pipeline.extract_parameters.extract_parameters import extract_parameters
from src.simulation_pipeline.sampling.run_sampling import run_sampling


def main():
    home = Path.home() / "AppData" / "Local" / "BPS_Sensitivity_Analysis" / "recovery"
    source = campaign.read(home / "callcenter_configuration_g_t20_k3_20261130" / "plan.json")
    data = source["datasets"]["CallCenter"]
    base = campaign.read(data["baseline_json_path"])
    tables, _, _ = extract_parameters(
        base, bpmn_path=data["bpmn_path"], seed=100,
        include_fixed_task_distributions=True,
        include_fixed_arrival_distribution=True, **campaign.FLAGS,
    )
    merged, _, _, expanded = run_sampling(
        tables, is_sobol=False, is_groups=True, n_trajectories=20,
        num_levels=4, seed=100, configuration_mode="G",
        configuration_g={**campaign.MEDIUM, "resource_allocation_seed": 13},
        **campaign.FLAGS,
    )
    shape = campaign.read(Path(__file__).with_name("audit_t40_callcenter_gateway_shape_result.json"))
    if shape["original_vs_full_differing_values"] != 0:
        raise RuntimeError("The original full gateway reproduction did not pass.")
    checks = []
    for allocation, sample in ((1, 4), (97, 139)):
        start = sample - 4
        converted = convert_samples(
            samples=expanded[start:start + 5], merged_parameters=merged,
            parameter_tables=tables, configuration_mode="G",
            configuration_g={**source["settings"]["configuration_g"],
                             "resource_allocation_seed": allocation},
            morris_delta=0.6, calendar_rescaling_mode="corrected",
            calendar_rounding_mode="ceiling", **campaign.FLAGS,
        )
        gateway_rows = converted["gateways"]["sample"] == 4
        if converted["gateways"].loc[gateway_rows, "name"].tolist() != tables["gateways"]["name"].tolist():
            raise RuntimeError("Gateway row ordering mismatch.")
        converted["gateways"].loc[gateway_rows, "probability"] = np.asarray(
            shape["full_probabilities"][sample], dtype=float
        )
        regenerated = build_config(base, tables, converted, 4)
        profile = data["profiles"][str(allocation)]
        chunk_start = (sample // 20) * 20
        chunk = Path(profile["folder"]) / "samples" / f"samples_morris_{chunk_start:05d}_{chunk_start + 19:05d}.json"
        if recovery._file_sha256(chunk) != source["files"][str(chunk)]:
            raise RuntimeError("Source chunk hash mismatch.")
        original = campaign.read(chunk)[str(sample)]
        expected = profile["occurrences"][str(sample)]
        if recovery._canonical_sha256(original) != expected:
            raise RuntimeError("Saved configuration hash mismatch.")
        canonical = recovery._canonical_sha256(regenerated)
        ordered = range_recovery._ordered_hash(regenerated)
        if canonical != expected or ordered != range_recovery._ordered_hash(original):
            raise RuntimeError(f"Exact full configuration reproduction failed: {allocation}/{sample}.")
        checks.append({"allocation": allocation, "sample": sample,
                       "canonical_sha256": canonical, "ordered_sha256": ordered})
    result = {"status": "passed", "checks": checks}
    recovery._atomic_json(Path(__file__).with_name("audit_t40_callcenter_exact_reproduction_result.json"), result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
