import re


CLAIM_REQUIRED_FIELDS = ["Incident Date", "Claimed Repair Cost", "Currency", "Deductible"]


def missing_claim_required_fields(document):
    fields = document.get("fields", {}) if document else {}
    return [field for field in CLAIM_REQUIRED_FIELDS if not fields.get(field)]


def claim_document_checker(document):
    missing = missing_claim_required_fields(document)
    return {
        "status": "complete" if not missing else "missing_required_information",
        "missing_fields": missing,
        "checks": ["required_claim_fields"],
    }


def number(value):
    if value is None:
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", str(value).replace(",", ""))
    return float(match.group()) if match else None


def deductible_calculator(document):
    fields = document.get("fields", {}) if document else {}
    repair_cost = number(fields.get("Claimed Repair Cost"))
    deductible = number(fields.get("Deductible"))
    if repair_cost is None or deductible is None:
        return {"status": "missing_inputs", "payable_estimate": None}
    payable = max(0.0, repair_cost - deductible)
    return {
        "status": "calculated",
        "repair_cost": repair_cost,
        "deductible": deductible,
        "payable_estimate": payable,
        "formula": "max(0, repair cost - deductible)",
    }


def underwriting_referral_checker(document):
    data = document.get("content", {}) if document else {}
    referrals = []
    if number(data.get("age")) is not None and number(data.get("age")) >= 65:
        referrals.append("age_65_or_over")
    if number(data.get("coverage_requested")) is not None and number(data.get("coverage_requested")) >= 500000:
        referrals.append("high_coverage")
    if number(data.get("prior_claims")) is not None and number(data.get("prior_claims")) >= 2:
        referrals.append("prior_claims")
    if data.get("medical_exam_completed") is False:
        referrals.append("medical_exam_not_completed")
    return {
        "status": "refer" if referrals else "standard_review",
        "referral_reasons": referrals,
        "customer_facing_language_required": True,
    }
