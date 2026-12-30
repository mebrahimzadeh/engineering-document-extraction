from app.services.routing import overall_confidence, route
from tests.conftest import fv, valid_contract_fields, valid_tech_fields


def test_auto_approve_happy_path():
    f = valid_contract_fields()
    status, reasons = route("contract", f, [])
    assert status == "auto_approved" and reasons == []
    assert overall_confidence("contract", f) >= 0.90


def test_low_required_field_confidence_goes_to_review():
    f = valid_contract_fields()
    f["total_amount_toman"] = fv(1000000, "toman", conf=0.84)  # below 0.85
    status, reasons = route("contract", f, [])
    assert status == "needs_review" and "low_confidence" in reasons


def test_boundary_confidences():
    f = valid_tech_fields()
    for row in f["spec_rows"]:
        row["confidence"] = 0.85
    f["equipment_name"] = fv("Pump", conf=0.85)
    f["model_code"] = fv("SYN-1", conf=0.85)
    # overall 0.85 < 0.90 -> review despite each required field at threshold
    status, reasons = route("technical_spec", f, [])
    assert status == "needs_review" and "low_confidence" in reasons


def test_validation_error_blocks_auto_approve():
    f = valid_contract_fields()
    errors = [{"code": "installments_not_100", "field": "payment_terms",
               "message_fa": "جمع اقساط ۹۰٪ است", "severity": "error"}]
    status, reasons = route("contract", f, errors)
    assert status == "needs_review" and "validation_failed" in reasons


def test_warning_does_not_block():
    f = valid_tech_fields()
    errors = [{"code": "duplicate_parameter", "field": "spec_rows[2]",
               "message_fa": "تکراری", "severity": "warning"}]
    status, _ = route("technical_spec", f, errors)
    assert status == "auto_approved"


def test_missing_source_blocks():
    f = valid_contract_fields()
    f["party_b_name"] = fv("Beta Demo Co.", page=None, evidence="")
    status, reasons = route("contract", f, [])
    assert status == "needs_review" and "missing_source" in reasons


def test_unknown_doc_type():
    status, reasons = route("unknown", {}, [])
    assert status == "needs_review" and reasons == ["unknown_doc_type"]
