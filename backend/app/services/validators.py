"""Domain validators with clear Persian messages for the reviewer (spec section 11).

Synthetic demo data only.
"""
from __future__ import annotations

from ..schemas import contract as contract_schema
from ..schemas import technical_spec as tech_schema
from .normalize import normalize_unit, parse_jalali, parse_number


def _err(code: str, field: str, message_fa: str, severity: str = "error") -> dict:
    return {"code": code, "field": field, "message_fa": message_fa, "severity": severity}


def _check_source(errors: list, field: str, fv: dict, page_count: int, required: bool) -> None:
    src = (fv or {}).get("source") or {}
    if required and (fv or {}).get("value") in (None, ""):
        errors.append(_err("missing_required", field, f"فیلد اجباری «{field}» خالی است."))
        return
    if (fv or {}).get("value") in (None, ""):
        return
    page = src.get("page")
    if not page or not str(src.get("evidence_text") or "").strip():
        errors.append(_err("missing_source", field, f"برای فیلد «{field}» منبع (صفحه و متن شاهد) ثبت نشده است."))
    elif page_count and page > page_count:
        errors.append(_err("source_page_out_of_range", field,
                           f"صفحهٔ منبع فیلد «{field}» ({page}) از تعداد صفحات سند ({page_count}) بیشتر است."))


def validate_technical_spec(fields: dict, page_count: int = 0) -> list[dict]:
    errors: list[dict] = []
    for name in tech_schema.SCALAR_FIELDS:
        _check_source(errors, name, fields.get(name) or {}, page_count, name in tech_schema.REQUIRED_FIELDS)

    rows = fields.get("spec_rows") or []
    if not rows:
        errors.append(_err("missing_required", "spec_rows", "جدول مشخصات فنی خالی است؛ هیچ ردیفی استخراج نشده است."))
    seen: set[str] = set()
    for i, row in enumerate(rows):
        param = row.get("parameter") or ""
        label = tech_schema.PARAMETER_LABELS_FA.get(param, param)
        if param in seen:
            errors.append(_err("duplicate_parameter", f"spec_rows[{i}]",
                               f"پارامتر «{label}» در جدول مشخصات تکراری است.", severity="warning"))
        seen.add(param)
        _check_source(errors, f"spec_rows[{i}].{param}", row, page_count, required=True)
        rule = tech_schema.PARAMETER_RULES.get(param)
        if rule is None:
            errors.append(_err("unknown_parameter", f"spec_rows[{i}]",
                               f"پارامتر «{param}» در فهرست پارامترهای شناخته‌شده نیست.", severity="warning"))
            continue
        unit = normalize_unit(row.get("unit"))
        if unit not in rule["units"]:
            allowed = "، ".join(u for u in rule["units"] if u) or "بدون واحد"
            errors.append(_err("unit_not_allowed", f"spec_rows[{i}].{param}",
                               f"واحد «{row.get('unit')}» برای پارامتر «{label}» مجاز نیست؛ واحدهای مجاز: {allowed}."))
            continue
        if rule["range"] is not None:
            num = parse_number(row.get("value"))
            if num is None:
                errors.append(_err("not_numeric", f"spec_rows[{i}].{param}",
                                   f"مقدار پارامتر «{label}» عددی نیست: «{row.get('value')}»."))
            else:
                canonical = num * rule["factors"].get(unit, 1.0)
                lo, hi = rule["range"]
                if not (lo <= canonical <= hi):
                    errors.append(_err("value_out_of_range", f"spec_rows[{i}].{param}",
                                       f"مقدار «{label}» برابر {canonical:g} {rule['canonical']} خارج از بازهٔ منطقی "
                                       f"{lo:g} تا {hi:g} {rule['canonical']} است."))
    limits = fields.get("operating_limits") or {}
    for name in tech_schema.OPERATING_LIMIT_FIELDS:
        if name in limits:
            _check_source(errors, f"operating_limits.{name}", limits.get(name) or {}, page_count, required=False)
    mn = parse_number((limits.get("min_temperature_c") or {}).get("value"))
    mx = parse_number((limits.get("max_temperature_c") or {}).get("value"))
    if mn is not None and mx is not None and mn > mx:
        errors.append(_err("limits_inverted", "operating_limits",
                           f"حداقل دمای کاری ({mn:g}) از حداکثر آن ({mx:g}) بزرگ‌تر است."))
    pmin = parse_number((limits.get("min_pressure_bar") or {}).get("value"))
    pmax = parse_number((limits.get("max_pressure_bar") or {}).get("value"))
    if pmin is not None and pmax is not None and pmin > pmax:
        errors.append(_err("limits_inverted", "operating_limits",
                           f"حداقل فشار کاری ({pmin:g} bar) از حداکثر آن ({pmax:g} bar) بزرگ‌تر است."))
    return errors


def validate_contract(fields: dict, page_count: int = 0) -> list[dict]:
    errors: list[dict] = []
    for name in contract_schema.SCALAR_FIELDS:
        _check_source(errors, name, fields.get(name) or {}, page_count, name in contract_schema.REQUIRED_FIELDS)

    amount = parse_number((fields.get("total_amount_toman") or {}).get("value"))
    if amount is not None and amount <= 0:
        errors.append(_err("amount_not_positive", "total_amount_toman",
                           f"مبلغ کل قرارداد باید مثبت باشد؛ مقدار استخراج‌شده {amount:g} تومان است."))

    start = parse_jalali((fields.get("start_date_jalali") or {}).get("value"))
    end = parse_jalali((fields.get("end_date_jalali") or {}).get("value"))
    delivery = parse_jalali((fields.get("delivery_deadline_jalali") or {}).get("value"))
    for name, parsed in [("start_date_jalali", start), ("end_date_jalali", end)]:
        raw = (fields.get(name) or {}).get("value")
        if raw and parsed is None:
            errors.append(_err("invalid_date", name, f"تاریخ «{name}» معتبر نیست: «{raw}»."))
    if start and end and end < start:
        errors.append(_err("end_before_start", "end_date_jalali",
                           "تاریخ پایان قرارداد قبل از تاریخ شروع آن است."))
    if delivery and start and end and not (start <= delivery <= end):
        errors.append(_err("delivery_outside_contract", "delivery_deadline_jalali",
                           "مهلت تحویل خارج از بازهٔ قرارداد (شروع تا پایان) است.", severity="warning"))

    terms = fields.get("payment_terms") or []
    if not terms:
        errors.append(_err("missing_required", "payment_terms", "شرایط پرداخت (اقساط) استخراج نشده است."))
    else:
        total_pct = 0.0
        for i, term in enumerate(terms):
            _check_source(errors, f"payment_terms[{i}]", term, page_count, required=True)
            pct = parse_number(term.get("percent", term.get("value")))
            if pct is None:
                errors.append(_err("not_numeric", f"payment_terms[{i}]", "درصد یک قسط عددی نیست."))
            else:
                total_pct += pct
        if abs(total_pct - 100.0) > 0.01:
            errors.append(_err("installments_not_100", "payment_terms",
                               f"جمع اقساط {total_pct:g}٪ است، نه ۱۰۰٪."))

    penalty = parse_number((fields.get("late_penalty_percent_per_day") or {}).get("value"))
    if penalty is not None and not (0 <= penalty <= 5):
        errors.append(_err("penalty_out_of_range", "late_penalty_percent_per_day",
                           f"جریمهٔ تأخیر روزانه {penalty:g}٪ خارج از بازهٔ مجاز ۰ تا ۵٪ است."))
    warranty = parse_number((fields.get("warranty_months") or {}).get("value"))
    if warranty is not None and warranty < 0:
        errors.append(_err("warranty_negative", "warranty_months",
                           f"مدت ضمانت نمی‌تواند منفی باشد؛ مقدار استخراج‌شده {warranty:g} ماه است."))
    return errors


def validate(doc_type: str, fields: dict, page_count: int = 0) -> list[dict]:
    if doc_type == "technical_spec":
        return validate_technical_spec(fields, page_count)
    if doc_type == "contract":
        return validate_contract(fields, page_count)
    return [_err("unknown_doc_type", "doc_type", "نوع سند تشخیص داده نشد؛ بازبینی انسانی لازم است.")]
