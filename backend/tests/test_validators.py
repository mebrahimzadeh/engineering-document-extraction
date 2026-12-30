from app.services.normalize import normalize_digits, normalize_unit, parse_jalali, parse_number
from app.services.validators import validate_contract, validate_technical_spec
from tests.conftest import fv, valid_contract_fields, valid_tech_fields


def codes(errors):
    return {e["code"] for e in errors if e["severity"] == "error"}


def test_valid_contract_passes():
    assert codes(validate_contract(valid_contract_fields(), page_count=3)) == set()


def test_installments_not_100_persian_message():
    f = valid_contract_fields()
    f["payment_terms"][1]["percent"] = 60
    errors = validate_contract(f, page_count=3)
    assert "installments_not_100" in codes(errors)
    assert any("۹۰" in e["message_fa"] or "90" in e["message_fa"] for e in errors)


def test_end_before_start():
    f = valid_contract_fields()
    f["end_date_jalali"] = fv("1403/01/01")
    assert "end_before_start" in codes(validate_contract(f, page_count=3))


def test_penalty_and_warranty_ranges():
    f = valid_contract_fields()
    f["late_penalty_percent_per_day"] = fv(7, "%/day")
    f["warranty_months"] = fv(-3, "months")
    assert {"penalty_out_of_range", "warranty_negative"} <= codes(validate_contract(f, page_count=3))


def test_missing_required_and_source():
    f = valid_contract_fields()
    f["party_a_name"] = fv(None)
    f["contract_number"] = fv("SYN-C-1", page=None, evidence="")
    assert {"missing_required", "missing_source"} <= codes(validate_contract(f, page_count=3))


def test_source_page_out_of_range():
    f = valid_contract_fields()
    f["contract_number"] = fv("SYN-C-1", page=99)
    assert "source_page_out_of_range" in codes(validate_contract(f, page_count=3))


def test_valid_tech_passes():
    assert codes(validate_technical_spec(valid_tech_fields(), page_count=2)) == set()


def test_wrong_unit_caught():
    f = valid_tech_fields()
    f["spec_rows"][1]["unit"] = "kg"
    errors = validate_technical_spec(f, page_count=2)
    assert "unit_not_allowed" in codes(errors)
    assert any("فشار کاری" in e["message_fa"] for e in errors)


def test_out_of_range_after_unit_conversion():
    f = valid_tech_fields()
    f["spec_rows"][1].update(value=200, unit="MPa")  # 2000 bar > 1000
    assert "value_out_of_range" in codes(validate_technical_spec(f, page_count=2))
    f["spec_rows"][1].update(value=1.6, unit="MPa")  # 16 bar, fine
    assert codes(validate_technical_spec(f, page_count=2)) == set()


def test_duplicate_parameter_warning():
    f = valid_tech_fields()
    f["spec_rows"].append(dict(f["spec_rows"][0]))
    errors = validate_technical_spec(f, page_count=2)
    assert any(e["code"] == "duplicate_parameter" and e["severity"] == "warning" for e in errors)


def test_persian_digit_and_unit_normalization():
    assert normalize_digits("۱۶ بار") == "16 بار"
    assert parse_number("۱٬۲۵۰") == 1250
    assert normalize_unit("بار") == "bar"
    assert parse_jalali("۱۴۰۴/۰۱/۱۵") == (1404, 1, 15)
    assert parse_jalali("2025/13/40") is None
