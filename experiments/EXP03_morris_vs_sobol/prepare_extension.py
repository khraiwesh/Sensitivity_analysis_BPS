"""Verify two EXP03 designs and create references to compatible recovery records."""

import argparse
import copy
import inspect
from contextlib import ExitStack
from pathlib import Path

from run_job import (
    backend_simulate_samples, load_job, recovery_context, verify_preflight,
)
from experiment_common import load_samples, read_json, sha256
from prepare_jobs import require_local
from src.simulation_pipeline.simulation.recovery_records import (
    atomic_json, exclusive_lock, read_record, sample_identity, write_reference,
)


def _check_design_prefix(source, target):
    a, b = copy.deepcopy(source["problem"]), copy.deepcopy(target["problem"])
    ap, bp = a.pop("gateway_projection", None), b.pop("gateway_projection", None)
    if a != b or (ap is None) != (bp is None):
        raise ValueError("Sampling problem or group ordering differs.")
    if ap is not None:
        for key in ("source_sample_ids", "gateway_steps"):
            left, right = ap.pop(key, None), bp.pop(key, None)
            if (left is None) != (right is None) or (left is not None and left != right[:len(left)]):
                raise ValueError("Gateway projection ordering differs.")
        if ap != bp:
            raise ValueError("Gateway projection metadata differs.")
    if not source["samples"] or source["samples"] != target["samples"][:len(source["samples"])]:
        raise ValueError("Sampling coordinates are not an exact prefix.")


def prepare(source_manifest, source_id, target_manifest, target_id):
    for manifest_path, job_id in ((source_manifest, source_id), (target_manifest, target_id)):
        manifest_path = Path(manifest_path).resolve()
        require_local(manifest_path)
        entries = [item for item in read_json(manifest_path)["jobs"] if item["id"] == job_id]
        if len(entries) != 1:
            raise ValueError("Job ID is missing or duplicated.")
        require_local((manifest_path.parent / entries[0]["path"]).resolve())
    source, sh, smh = load_job(source_manifest, source_id)
    target, th, tmh = load_job(target_manifest, target_id)
    source_root = Path(source["output_dir"]).resolve()
    target_root = Path(target["output_dir"]).resolve()
    if (source_root == target_root or source_root.is_relative_to(target_root)
            or target_root.is_relative_to(source_root)):
        raise ValueError("Source and target jobs must have isolated output directories.")
    with ExitStack() as stack:
        for root in sorted((source_root, target_root), key=lambda path: str(path).lower()):
            if not (root / "preflight.json").is_file():
                raise ValueError("Both jobs require successful preflights.")
            stack.enter_context(exclusive_lock(root / ".recovery-job.lock"))
        ignored = {"id", "output_dir", "sample_size", "replications",
                   "expected_configurations", "expected_simulations"}
        if ({key: value for key, value in source.items() if key not in ignored} !=
                {key: value for key, value in target.items() if key not in ignored}):
            raise ValueError("Source and target job settings are incompatible.")
        if (source["sample_size"] >= target["sample_size"]
                or source["expected_configurations"] >= target["expected_configurations"]):
            raise ValueError("The target must have a larger sampling design.")
        for job, root in ((source, source_root), (target, target_root)):
            allocation = root / "preflight" / f"allocation_seed_{job['resource_allocation_seed']}"
            paths = [root / "preflight.json", root / "expected_design.json", root / "simulation_config.json",
                     allocation / "user_config.json", allocation / "configuration_g_diagnostics.json",
                     allocation / "sensitivity_analysis_inputs" / "sa_config.json"]
            paths.extend((allocation / "samples").glob("*.json"))
            design_path = allocation / "sensitivity_analysis_inputs" / "sampling_design.json"
            if design_path.exists():
                paths.append(design_path)
            for path in paths:
                require_local(path)
        ss = verify_preflight(source, sh, smh)
        ts = verify_preflight(target, th, tmh)
        if (ss["provenance"] != ts["provenance"] or ss["environment"] != ts["environment"]
                or ss["workers"] != ts["workers"]):
            raise ValueError("Source code, software environment or worker count differs.")
        source_design = read_json(source_root / "expected_design.json")
        target_design = read_json(target_root / "expected_design.json")
        if (len(source_design["samples"]) != source["expected_configurations"]
                or len(target_design["samples"]) != target["expected_configurations"]):
            raise ValueError("Design sample count differs from the job.")
        _check_design_prefix(source_design, target_design)
        sa = source_root / "preflight" / f"allocation_seed_{source['resource_allocation_seed']}"
        ta = target_root / "preflight" / f"allocation_seed_{target['resource_allocation_seed']}"
        source_configs, target_configs = load_samples(sa), load_samples(ta)
        for sample in range(source["expected_configurations"]):
            key = str(sample)
            if (key not in source_configs or key not in target_configs
                    or source_configs[key] != target_configs[key]
                    or ss["configuration_hashes"][key] != ts["configuration_hashes"][key]):
                raise ValueError(f"Generated configuration differs for sample {sample}.")
        require_local(source_root / "execution.json")
        original_execution = read_json(source_root / "execution.json")
        if not original_execution.get("individual_recovery") or original_execution.get("status") != "finished":
            raise ValueError("Source job must have a completed individual-recovery execution.")
        source_replications = original_execution["replications"]
        if (isinstance(source_replications, bool) or not isinstance(source_replications, int)
                or source_replications < 1):
            raise ValueError("Invalid source replication count.")
        previous_path = target_root / "execution.json"
        if previous_path.exists():
            require_local(previous_path)
        previous = read_json(previous_path) if previous_path.exists() else None
        if previous is not None and (not previous.get("individual_recovery")
                                     or previous.get("status") not in ("extension_preparing", "extension_prepared")):
            raise ValueError("Target has an existing execution and cannot adopt an extension.")
        if previous is None and any((target_root / name).exists() for name in
                                    ("simulation", "simulation.log", "recovery_records")):
            raise ValueError("Target has existing execution data or recovery records.")
        source_context = recovery_context(source, ss, sh, smh, None)
        target_context = recovery_context(target, ts, th, tmh, None)
        start = inspect.signature(backend_simulate_samples).parameters["start_iso"].default
        ledger = {
            "schema_version": 1, "kind": "exp03-sample-extension",
            "source_manifest": str(Path(source_manifest).resolve()), "source_job_id": source_id,
            "target_manifest": str(Path(target_manifest).resolve()), "target_job_id": target_id,
            "source_identity": source_context["identity"], "target_identity": target_context["identity"],
            "source_directory": source_context["directory"],
            "source_samples": source["expected_configurations"], "source_replications": source_replications,
            "cases": source["cases"], "starting_at": start,
            "verification": {"design_prefix": True, "full_configurations": True,
                             "models_and_seeds": True, "transformations": True,
                             "source_provenance_and_environment": True,
                             "record_integrity_and_diagnostics": True},
        }
        ledger_path = target_root / "extension_ledger.json"
        if ledger_path.exists():
            require_local(ledger_path)
        if ledger_path.exists() and read_json(ledger_path) != ledger:
            raise ValueError("Existing extension ledger differs.")
        references = []
        for replication in range(1, source_replications + 1):
            for sample in range(source["expected_configurations"]):
                identity = sample_identity(
                    source_context, sample, ss["configuration_hashes"][str(sample)], replication,
                    source["simulation_seed"] + replication - 1, source["cases"], start, True,
                )
                path = Path(source_context["directory"]) / f"replication_{replication}" / f"sample_{sample}.json"
                require_local(path)
                read_record(path, identity)
                references.append((replication, sample, sha256(path)))
        if not ledger_path.exists():
            atomic_json(ledger_path, ledger)
        execution = {"individual_recovery": True, "status": "extension_preparing",
                     "replications": target["replications"], "source_manifest": str(Path(source_manifest).resolve()),
                     "source_job_id": source_id, "extension_ledger_sha256": sha256(ledger_path)}
        atomic_json(previous_path, execution)
        for replication, sample, original_sha in references:
            identity = sample_identity(
                target_context, sample, ts["configuration_hashes"][str(sample)], replication,
                target["simulation_seed"] + replication - 1, target["cases"], start, True,
            )
            path = Path(target_context["directory"]) / f"replication_{replication}" / f"sample_{sample}.json"
            write_reference(path, identity, ledger_path, original_sha)
        execution.update(status="extension_prepared", referenced_records=len(references))
        atomic_json(previous_path, execution)
        return execution


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-manifest", type=Path, required=True)
    parser.add_argument("--source-job-id", required=True)
    parser.add_argument("--target-manifest", type=Path, required=True)
    parser.add_argument("--target-job-id", required=True)
    args = parser.parse_args()
    result = prepare(args.source_manifest, args.source_job_id, args.target_manifest, args.target_job_id)
    print(f"Prepared {result['referenced_records']} verified recovery references.")


if __name__ == "__main__":
    main()
