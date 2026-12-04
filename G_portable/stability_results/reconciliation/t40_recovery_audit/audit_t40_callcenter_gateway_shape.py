import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "backend"))
import recover_configuration_g_acr_seed200_t80 as recovery
import run_configuration_g_independent_validation as campaign
from src.simulation_pipeline.configuration_g import (
    gateway_probabilities_from_ilr,
    helmert_ilr_basis,
)
from src.simulation_pipeline.extract_parameters.extract_parameters import extract_parameters
from src.simulation_pipeline.sampling.run_sampling import run_sampling

RESULT = Path(__file__).with_name("audit_t40_callcenter_gateway_shape_result.json")


def main():
    source_path = Path.home() / "AppData" / "Local" / "BPS_Sensitivity_Analysis" / "recovery" / "callcenter_configuration_g_t20_k3_20261130" / "plan.json"
    source = campaign.read(source_path)
    data = source["datasets"]["CallCenter"]
    base = campaign.read(data["baseline_json_path"])
    tables, _, _ = extract_parameters(
        base, bpmn_path=data["bpmn_path"], seed=100,
        include_fixed_task_distributions=True,
        include_fixed_arrival_distribution=True, **campaign.FLAGS,
    )
    merged, problem, raw, expanded = run_sampling(
        tables, is_sobol=False, is_groups=True, n_trajectories=20,
        num_levels=4, seed=100, configuration_mode="G",
        configuration_g={**campaign.MEDIUM, "resource_allocation_seed": 13},
        **campaign.FLAGS,
    )
    design = campaign.read(data["design_path"])
    if problem != design["problem"] or not np.array_equal(raw, np.asarray(design["samples"][:140])):
        raise RuntimeError("Morris design mismatch.")
    step = source["settings"]["configuration_g"]["gateway_aitchison_step"]
    kwargs = dict(merged_parameters=merged, gateways=tables["gateways"],
                  aitchison_step=step, morris_delta=0.6)
    full = gateway_probabilities_from_ilr(samples=expanded[:140], **kwargs)
    batch = np.concatenate([
        gateway_probabilities_from_ilr(samples=expanded[i:i + 5], **kwargs)
        for i in range(0, 140, 5)
    ])
    original_rows = []
    folder = Path(data["profiles"]["1"]["folder"]) / "samples"
    for path in sorted(folder.glob("samples_morris_*.json")):
        if recovery._file_sha256(path) != source["files"][str(path)]:
            raise RuntimeError(f"Original chunk changed: {path}")
        chunk = campaign.read(path)
        for sample in sorted(map(int, chunk)):
            by_key = {
                (node["gateway_id"], branch["path_id"]): branch["value"]
                for node in chunk[str(sample)]["gateway_branching_probabilities"]
                for branch in node["probabilities"]
            }
            original_rows.append([
                by_key[(row.gateway_id, row.path_id)]
                for row in tables["gateways"].itertuples()
            ])
        del chunk
    original = np.asarray(original_rows, dtype=float)
    if original.shape != full.shape:
        raise RuntimeError("Gateway table shape mismatch.")
    different_rows = np.flatnonzero(np.any(full != batch, axis=1))
    gateway_cols = np.flatnonzero(merged["type"].astype(str).eq("gateway").to_numpy())
    offset = 0
    matrix_differences = []
    for gateway_id, branches in tables["gateways"].groupby("gateway_id", sort=False, dropna=False):
        baseline = pd.to_numeric(branches["value"]).to_numpy(float)
        positive = baseline[baseline > 0]
        balances = len(positive) - 1
        if not balances:
            continue
        basis = helmert_ilr_basis(len(positive))
        baseline_ilr = basis.T @ np.log(positive)
        uniforms = expanded[:140, gateway_cols[offset:offset + balances]]
        ilr = baseline_ilr[np.newaxis, :] + (step / (0.6 * math.sqrt(balances))) * (uniforms - 0.5)
        batch_ilr = np.concatenate([
            baseline_ilr[np.newaxis, :] + (step / (0.6 * math.sqrt(balances))) * (uniforms[i:i + 5] - 0.5)
            for i in range(0, 140, 5)
        ])
        full_clr = ilr @ basis.T
        batch_clr = np.concatenate([batch_ilr[i:i + 5] @ basis.T for i in range(0, 140, 5)])
        matrix_differences.append({
            "gateway_id": gateway_id,
            "max_ilr_input_difference": float(np.max(np.abs(ilr - batch_ilr))),
            "different_rows": np.flatnonzero(np.any(full_clr != batch_clr, axis=1)).tolist(),
            "max_clr_difference": float(np.max(np.abs(full_clr - batch_clr))),
        })
        offset += balances
    result = {
        "status": "passed",
        "design_rows": len(raw), "gateway_values_per_row": full.shape[1],
        "original_vs_full_differing_values": int(np.count_nonzero(original != full)),
        "original_vs_full_differing_rows": np.flatnonzero(np.any(original != full, axis=1)).tolist(),
        "original_vs_batch_differing_values": int(np.count_nonzero(original != batch)),
        "original_vs_batch_differing_rows": np.flatnonzero(np.any(original != batch, axis=1)).tolist(),
        "full_vs_batch_differing_rows": different_rows.tolist(),
        "full_vs_batch_max_absolute_difference": float(np.max(np.abs(full - batch))),
        "gateway_keys": [
            {"gateway_id": row.gateway_id, "path_id": row.path_id, "name": row.name}
            for row in tables["gateways"].itertuples()
        ],
        "full_probabilities": full.tolist(),
        "five_row_probabilities": batch.tolist(),
        "matrix_multiplication_differences": matrix_differences,
        "numpy_version": np.__version__,
    }
    recovery._atomic_json(RESULT, result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
