import json
from pathlib import Path


def retrieve_policy_evidence(policy_number=None, records_path=None):
    if not records_path:
        records_path = Path(__file__).resolve().parent / "examples" / "policy_records.json"
    records = json.loads(Path(records_path).read_text(encoding="utf-8"))
    evidence = []
    for record in records:
        if record.get("record_type") == "general":
            evidence.append(record)
        elif policy_number and record.get("policy_number") == policy_number:
            evidence.append(record)
    return evidence
