"""Schema-driven extraction pipeline (spec sections 10, 12). Synthetic demo data only."""
from __future__ import annotations

import logging
import time

from ..schemas import contract as contract_schema
from ..schemas import technical_spec as tech_schema
from . import routing, validators

log = logging.getLogger("demo10.extraction")

PROMPT_VERSION = "v1"
EXTRACTION_PROMPT = """You extract structured fields from Persian/English engineering and contract documents.
Return ONLY valid JSON matching the provided schema.
Rules:
- For every field return value, confidence (0..1), and source {page, evidence_text}.
- evidence_text must be a short exact quote from the document. If you cannot quote it, set value null and confidence 0.
- Never infer or invent values. Missing means null.
- Keep original units; do not convert unless the schema asks for a normalized field.
- Dates stay in Jalali YYYY/MM/DD as printed.
- For spec tables, extract every row; do not summarize or drop rows."""


def build_prompt(doc_type: str, document_text: str) -> str:
    if doc_type == "technical_spec":
        schema_desc = (
            "technical_spec fields: equipment_name, manufacturer_label, model_code (FieldValue), "
            "spec_rows: [{parameter, value, unit, confidence, source}], "
            "operating_limits: {min_temperature_c, max_temperature_c, min_pressure_bar, max_pressure_bar}, "
            "notes: [FieldValue]. FieldValue = {value, unit, confidence, source:{page, evidence_text, bbox}}."
        )
    else:
        schema_desc = (
            "contract fields: " + ", ".join(contract_schema.SCALAR_FIELDS) +
            " (FieldValue), payment_terms: [{percent, trigger, confidence, source}]. "
            "FieldValue = {value, unit, confidence, source:{page, evidence_text, bbox}}."
        )
    return (f"{EXTRACTION_PROMPT}\nPrompt version: {PROMPT_VERSION}\nSchema: {schema_desc}\n"
            f"Document (synthetic demo data):\n{document_text}")


def schema_version(doc_type: str) -> str:
    return tech_schema.SCHEMA_VERSION if doc_type == "technical_spec" else contract_schema.SCHEMA_VERSION


def run_extraction(doc_type: str, pages: list[dict], provider=None) -> dict:
    """OCR scan pages if needed, extract, validate, route. Returns result dict."""
    if provider is None:
        from ..providers.vision_llm import get_provider

        provider = get_provider()
    started = time.perf_counter()
    # OCR path for pages without a text layer (scan-like / image uploads)
    for page in pages:
        if not page.get("has_text_layer"):
            try:
                blocks = provider.ocr_page(page.get("image_path", ""), page["page_number"])
            except Exception as exc:  # noqa: BLE001 - OCR failure must route to review, not crash
                log.warning("ocr_failed page=%s error=%s", page["page_number"], type(exc).__name__)
                blocks = []
            if blocks:
                page["blocks"] = blocks
                page["extracted_text"] = "\n".join(b["text"] for b in blocks)
                page["has_text_layer"] = True
    raw = ""
    try:
        fields, raw = provider.extract(doc_type, pages) if doc_type != "unknown" else ({}, "")
    except Exception as exc:  # noqa: BLE001 - invalid model output -> review, raw stored
        log.warning("extraction_failed error=%s", type(exc).__name__)
        fields, raw = {}, f"extraction error: {type(exc).__name__}: {exc}"
    errors = validators.validate(doc_type, fields, page_count=len(pages))
    overall = routing.overall_confidence(doc_type, fields)
    status, reasons = routing.route(doc_type, fields, errors, overall)
    latency_ms = int((time.perf_counter() - started) * 1000)
    log.info("extracted doc_type=%s status=%s overall=%.3f reasons=%s latency_ms=%d provider=%s",
             doc_type, status, overall, ",".join(reasons) or "-", latency_ms, provider.name)
    return {
        "fields": fields, "validation_errors": errors, "overall_confidence": overall,
        "status": status, "reasons": reasons, "provider": provider.name,
        "model_name": provider.model_name, "latency_ms": latency_ms, "raw_output": raw,
        "schema_name": doc_type, "schema_version": schema_version(doc_type),
    }
