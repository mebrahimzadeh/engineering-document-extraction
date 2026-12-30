"""Confidence routing (spec section 10.6): auto-approve only when overall >= 0.90,
every required field >= 0.85, no validation errors, and complete sources.
Synthetic demo data only.
"""
from __future__ import annotations

from ..config import settings
from ..schemas import contract as contract_schema
from ..schemas import technical_spec as tech_schema


def required_field_values(doc_type: str, fields: dict) -> list[tuple[str, dict]]:
    out: list[tuple[str, dict]] = []
    if doc_type == "technical_spec":
        for name in tech_schema.REQUIRED_FIELDS:
            out.append((name, fields.get(name) or {}))
        for i, row in enumerate(fields.get("spec_rows") or []):
            out.append((f"spec_rows[{i}]", row))
    elif doc_type == "contract":
        for name in contract_schema.REQUIRED_FIELDS:
            out.append((name, fields.get(name) or {}))
        for i, term in enumerate(fields.get("payment_terms") or []):
            out.append((f"payment_terms[{i}]", term))
    return out


def overall_confidence(doc_type: str, fields: dict) -> float:
    vals = [float(fv.get("confidence") or 0.0) for _, fv in required_field_values(doc_type, fields)]
    if not vals:
        return 0.0
    return round(sum(vals) / len(vals), 4)


def route(doc_type: str, fields: dict, validation_errors: list[dict],
          overall: float | None = None) -> tuple[str, list[str]]:
    """Return (status, reasons). status: auto_approved | needs_review."""
    reasons: list[str] = []
    if doc_type not in ("technical_spec", "contract"):
        return "needs_review", ["unknown_doc_type"]
    if overall is None:
        overall = overall_confidence(doc_type, fields)
    hard_errors = [e for e in validation_errors if e.get("severity", "error") == "error"]
    if any(e["code"] in ("missing_source", "source_page_out_of_range") for e in hard_errors):
        reasons.append("missing_source")
    if hard_errors:
        reasons.append("validation_failed")
    required = required_field_values(doc_type, fields)
    if not required:
        reasons.append("missing_source")
    low = [name for name, fv in required
           if float(fv.get("confidence") or 0.0) < settings.required_field_threshold]
    if overall < settings.auto_approve_threshold or low:
        reasons.append("low_confidence")
    # complete source check independent of validators
    for _name, fv in required:
        src = fv.get("source") or {}
        if fv.get("value") in (None, "") or not src.get("page") or not str(src.get("evidence_text") or "").strip():
            if "missing_source" not in reasons:
                reasons.append("missing_source")
            break
    if reasons:
        return "needs_review", sorted(set(reasons))
    return "auto_approved", []
