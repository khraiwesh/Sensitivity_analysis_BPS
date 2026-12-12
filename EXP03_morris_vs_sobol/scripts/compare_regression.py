"""Compare two EXP03 job output directories record by record (regression check).

Read-only. Exit code 0 only if both jobs contain exactly the same samples and, for every
sample, the same configuration hash, simulation seed and identical persisted result
(KPI rows and completion summary). Runtime and code provenance are expected to differ.

Usage: python compare_regression.py REFERENCE_JOB_DIR CANDIDATE_JOB_DIR [--out summary.json]
"""

import argparse
import json
import sys
from pathlib import Path


def load_records(job_dir):
    records = {}
    for path in sorted(Path(job_dir, "recovery_records").glob("replication_*/sample_*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("status") != "completed":
            raise ValueError(f"{path}: status {record.get('status')} (references are not compared)")
        payload = record["payload"]
        identity = payload["identity"]
        key = (identity["replication"], identity["sample_id"])
        records[key] = {
            "configuration_sha256": identity["configuration_sha256"],
            "simulation_seed": identity["simulation_seed"],
            "result": payload["result"],
        }
    return records


def config_hashes(job_dir):
    preflight = json.loads(Path(job_dir, "preflight.json").read_text(encoding="utf-8"))
    return preflight.get("configuration_hashes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference")
    parser.add_argument("candidate")
    parser.add_argument("--out")
    args = parser.parse_args()
    ref, cand = load_records(args.reference), load_records(args.candidate)
    mismatches = []
    # completeness: every scheduled sample has a record of status "completed" (executed by this job itself;
    # load_records rejects "referenced" records from extensions) on both sides, so the comparison is not vacuous
    for side, recs in (("reference", ref), ("candidate", cand)):
        execution = json.loads(Path(getattr(args, side), "execution.json").read_text(encoding="utf-8"))
        if not recs or len(recs) != execution["scheduled"] or execution["status"] != "finished":
            mismatches.append({"kind": "incomplete", "side": side, "records": len(recs),
                               "scheduled": execution["scheduled"], "status": execution["status"]})

    if set(ref) != set(cand):
        mismatches.append({"kind": "sample_set", "only_reference": len(set(ref) - set(cand)),
                           "only_candidate": len(set(cand) - set(ref))})
    for key in sorted(set(ref) & set(cand)):
        for field in ("configuration_sha256", "simulation_seed", "result"):
            if ref[key][field] != cand[key][field]:
                mismatches.append({"kind": field, "replication": key[0], "sample_id": key[1]})
    hashes_equal = config_hashes(args.reference) == config_hashes(args.candidate)
    if not hashes_equal:
        mismatches.append({"kind": "preflight_configuration_hashes"})
    summary = {
        "reference": str(Path(args.reference).name), "candidate": str(Path(args.candidate).name),
        "samples_reference": len(ref), "samples_candidate": len(cand),
        "samples_compared": len(set(ref) & set(cand)),
        "preflight_configuration_hashes_identical": hashes_equal,
        "identical": not mismatches, "mismatch_count": len(mismatches), "first_mismatches": mismatches[:10],
    }
    text = json.dumps(summary, indent=2)
    print(text)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    sys.exit(0 if not mismatches else 1)


if __name__ == "__main__":
    main()
