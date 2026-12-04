import json
from pathlib import Path

HERE = Path(__file__).parent


def main():
    diff = json.loads((HERE / "audit_t40_callcenter_diff_result.json").read_text(encoding="utf-8"))
    shape = json.loads((HERE / "audit_t40_callcenter_gateway_shape_result.json").read_text(encoding="utf-8"))
    prefix = json.loads((HERE / "audit_t40_prefixes_result.json").read_text(encoding="utf-8"))
    if diff["status"] != "passed" or len(diff["mismatches"]) != 168:
        raise RuntimeError("The complete field-by-field audit has not passed.")
    if shape["original_vs_full_differing_values"] != 0:
        raise RuntimeError("Full gateway conversion differs from the original profile.")
    if prefix["datasets"]["CallCenter"]["configurations_checked"] != 840:
        raise RuntimeError("The earlier full prefix audit is incomplete.")
    if prefix["datasets"]["CallCenter"]["hash_mismatches"] != 168:
        raise RuntimeError("The earlier prefix mismatch count differs.")
    grouped = []
    gateway_indices = {}
    for index, key in enumerate(shape["gateway_keys"]):
        gid = key["gateway_id"]
        if gid not in gateway_indices:
            gateway_indices[gid] = len(grouped)
            grouped.append([])
        grouped[gateway_indices[gid]].append(index)
    positions = {}
    for gateway_number, indices in enumerate(grouped):
        for branch_number, index in enumerate(indices):
            positions[f"/gateway_branching_probabilities/{gateway_number}/probabilities/{branch_number}/value"] = index
    expected_samples = set(shape["full_vs_batch_differing_rows"])
    covered = set()
    checked_fields = 0
    for item in diff["mismatches"]:
        allocation, sample = item["allocation"], item["sample"]
        if (allocation, sample) in covered:
            raise RuntimeError("Duplicate configuration comparison.")
        covered.add((allocation, sample))
        full = shape["full_probabilities"][sample]
        batch = shape["five_row_probabilities"][sample]
        expected = {path: (full[index], batch[index])
                    for path, index in positions.items() if full[index] != batch[index]}
        actual = {}
        for detail in item["differences"]:
            if detail["path"] not in positions or detail["kind"] != "value":
                raise RuntimeError(f"Unexpected field difference: {detail['path']}")
            actual[detail["path"]] = (detail["original"], detail["regenerated"])
        if expected != actual:
            raise RuntimeError(f"Gateway differences do not match shape effect: {allocation}/{sample}")
        checked_fields += len(actual)
    expected_coverage = {(allocation, sample) for allocation in (1, 7, 13, 29, 53, 97)
                         for sample in expected_samples}
    if covered != expected_coverage:
        raise RuntimeError("Mismatching configuration coverage differs.")
    result = {
        "status": "passed",
        "field_comparisons_reconciled": len(covered),
        "gateway_differences_reconciled": checked_fields,
        "other_672_original_configurations_have_exact_five_row_hashes": True,
        "interpretation": "Every field difference is exactly the change caused by gateway conversion shape. Full-shape gateway output and five-row output for all other fields reproduce the saved values; only two combined configurations were directly rehashed.",
    }
    path = HERE / "audit_t40_callcenter_reconcile_result.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
