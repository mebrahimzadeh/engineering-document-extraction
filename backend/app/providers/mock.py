"""MockProvider: deterministic, offline, rule-based extraction over parsed blocks.

It is a contract test double for the real vision/LLM provider: same field
shape (value/unit/confidence/source), no network, no invented values — a field
with no quotable evidence line stays null with confidence 0 and is routed to
human review. Scan-like pages without a text layer yield no blocks, so OCR
returns nothing and the document goes to review (honest mock behaviour).
Synthetic demo data only.
"""
from __future__ import annotations

import re

from ..schemas import contract as contract_schema
from ..schemas import technical_spec as tech_schema
from ..schemas.common import empty_field, make_field
from ..services.normalize import normalize_digits, parse_number
from .base import ExtractionProvider

_PARAMS = "|".join(sorted(tech_schema.PARAMETER_RULES, key=len, reverse=True))
_SPEC_ROW_RE = re.compile(
    rf"^({_PARAMS})\s*(?:\||=|:)?\s+(-?[\d۰-۹][\d۰-۹,٫.]*|[A-Za-z][\w\-/ ]*?)\s*(?:\||\s)\s*([A-Za-z%°/³][\w%/°³\-]*|-)?\s*$"
)
_SPEC_ROW_EXCEL_RE = re.compile(rf"^({_PARAMS})\s*\|\s*(.+?)\s*\|\s*(.*?)\s*$")


def _blocks(pages: list[dict]) -> list[dict]:
    return [b for p in pages for b in p.get("blocks", [])]


def _find(blocks: list[dict], pattern: str) -> tuple[re.Match, dict] | tuple[None, None]:
    rx = re.compile(pattern, re.IGNORECASE)
    for b in blocks:
        m = rx.search(normalize_digits(b["text"]))
        if m:
            return m, b
    return None, None


def _field_from(blocks, pattern, confidence=0.96, group=1, unit=None, cast=None):
    m, b = _find(blocks, pattern)
    if not m:
        return empty_field()
    value = m.group(group).strip()
    if cast is not None:
        value = cast(value)
        if value is None:
            return empty_field()
    return make_field(value, unit, confidence, b["page"], b["text"], b.get("bbox"))


class MockProvider(ExtractionProvider):
    name = "mock"
    model_name = "mock-rules-v1"

    def extract(self, doc_type: str, pages: list[dict]) -> tuple[dict, str]:
        blocks = _blocks(pages)
        if doc_type == "technical_spec":
            fields = self._extract_tech(blocks)
        elif doc_type == "contract":
            fields = self._extract_contract(blocks)
        else:
            fields = {}
        return fields, "mock: deterministic rule extraction over parsed blocks"

    # -- technical_spec -------------------------------------------------
    def _extract_tech(self, blocks: list[dict]) -> dict:
        fields: dict = {
            "equipment_name": _field_from(blocks, r"Equipment Name\s*[:|]\s*(.+)$"),
            "manufacturer_label": _field_from(blocks, r"Manufacturer(?: Label)?\s*[:|]\s*(.+)$"),
            "model_code": _field_from(blocks, r"Model Code\s*[:|]\s*([\w\-]+)"),
        }
        rows, seen = [], set()
        for b in blocks:
            text = normalize_digits(b["text"]).strip()
            m = _SPEC_ROW_EXCEL_RE.match(text) or _SPEC_ROW_RE.match(text)
            if not m:
                continue
            param, raw_value, unit = m.group(1), m.group(2).strip(), (m.group(3) or "-").strip()
            if param in seen:
                # keep duplicates: validator warns; still record the row
                pass
            seen.add(param)
            num = parse_number(raw_value) if re.fullmatch(r"-?[\d,]+(?:\.\d+)?", raw_value) else None
            value = num if num is not None else raw_value
            if isinstance(value, float) and value == int(value):
                value = int(value)
            rows.append({
                "parameter": param, "value": value, "unit": unit, "confidence": 0.94,
                "source": {"page": b["page"], "evidence_text": b["text"], "bbox": b.get("bbox")},
            })
        fields["spec_rows"] = rows
        limits = {}
        for key, label, unit in [
            ("min_temperature_c", r"Min(?:imum)? Temperature", "C"),
            ("max_temperature_c", r"Max(?:imum)? Temperature", "C"),
            ("min_pressure_bar", r"Min(?:imum)? Pressure", "bar"),
            ("max_pressure_bar", r"Max(?:imum)? Pressure", "bar"),
        ]:
            limits[key] = _field_from(blocks, rf"{label}\s*[:|]\s*(-?[\d.]+)", 0.93, unit=unit,
                                      cast=lambda v: float(v) if "." in v else int(v))
        fields["operating_limits"] = limits
        notes = []
        for b in blocks:
            m = re.search(r"^Note\s*[:|]\s*(.+)$", b["text"], re.IGNORECASE)
            if m:
                notes.append(make_field(m.group(1).strip(), None, 0.90, b["page"], b["text"], b.get("bbox")))
        fields["notes"] = notes
        return fields

    # -- contract --------------------------------------------------------
    def _extract_contract(self, blocks: list[dict]) -> dict:
        fields: dict = {
            "contract_number": _field_from(blocks, r"Contract Number\s*[:|]\s*([\w\-/]+)"),
            "party_a_name": _field_from(blocks, r"Party A\s*[:|]\s*(.+)$"),
            "party_b_name": _field_from(blocks, r"Party B\s*[:|]\s*(.+)$"),
            "subject": _field_from(blocks, r"Subject\s*[:|]\s*(.+)$", 0.94),
            "currency": _field_from(blocks, r"Currency\s*[:|]\s*(\w+)", 0.95),
            "start_date_jalali": _field_from(blocks, r"Start Date(?: \(Jalali\))?\s*[:|]\s*(\d{4}/\d{1,2}/\d{1,2})"),
            "end_date_jalali": _field_from(blocks, r"End Date(?: \(Jalali\))?\s*[:|]\s*(\d{4}/\d{1,2}/\d{1,2})"),
            "delivery_deadline_jalali": _field_from(
                blocks, r"Delivery Deadline(?: \(Jalali\))?\s*[:|]\s*(\d{4}/\d{1,2}/\d{1,2})", 0.94),
            "termination_clause_summary": _field_from(blocks, r"Termination(?: Clause)?\s*[:|]\s*(.+)$", 0.90),
        }
        amount = _field_from(blocks, r"Total Amount\s*[:|]\s*([\d,]+)", 0.96, unit="toman",
                             cast=lambda v: int(v.replace(",", "")))
        fields["total_amount_toman"] = amount
        if fields["currency"]["value"] is None and amount["value"] is not None:
            fields["currency"] = make_field("toman", None, 0.88, amount["source"]["page"],
                                            amount["source"]["evidence_text"], amount["source"]["bbox"])
        fields["late_penalty_percent_per_day"] = _field_from(
            blocks, r"Late Penalty\s*[:|]\s*([\d.]+)\s*%", 0.95, unit="%/day", cast=float)
        fields["warranty_months"] = _field_from(
            blocks, r"Warranty\s*[:|]\s*(\d+)\s*months?", 0.95, unit="months", cast=int)
        terms = []
        for b in blocks:
            m = re.search(r"Installment\s*[:|]\s*([\d.]+)\s*%\s*\|\s*(.+)$",
                          normalize_digits(b["text"]), re.IGNORECASE)
            if m:
                pct = float(m.group(1))
                terms.append({
                    "percent": int(pct) if pct == int(pct) else pct,
                    "trigger": m.group(2).strip(),
                    "value": int(pct) if pct == int(pct) else pct,
                    "unit": "%", "confidence": 0.95,
                    "source": {"page": b["page"], "evidence_text": b["text"], "bbox": b.get("bbox")},
                })
        fields["payment_terms"] = terms
        # stable field order
        return {k: fields.get(k, empty_field()) for k in contract_schema.SCALAR_FIELDS} | {
            "payment_terms": terms}
