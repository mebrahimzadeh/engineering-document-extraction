#!/usr/bin/env python3
"""Held-out evaluation on 12 synthetic documents (7 technical_spec + 5 contract).

Metrics (spec section 15): field accuracy, source-page accuracy, simulated
human-correction rate, routing precision, p50/p95 latency, planted-error catch
rate. With the mock provider on synthetic data this measures contract
correctness of the pipeline, NOT generalization to real documents.
Synthetic demo data only.

Usage: python scripts/run_eval.py [--data data] [--out data/eval/report.json]
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.providers.mock import MockProvider
from app.schemas import contract as contract_schema
from app.schemas import technical_spec as tech_schema
from app.services import parser as doc_parser
from app.services.extraction import run_extraction
from app.services.normalize import normalize_unit, parse_number


def values_equal(gt, got) -> bool:
    if gt is None or got is None:
        return gt is got
    gn, on = parse_number(gt), parse_number(got)
    if gn is not None and on is not None and str(gt).replace(",", "").replace(".", "").replace("-", "").isdigit():
        return abs(gn - on) < 1e-9
    return str(gt).strip().lower() == str(got).strip().lower()


def evaluate_doc(record: dict, tmp: Path) -> dict:
    path = Path(record["file"])
    started = time.perf_counter()
    pages = doc_parser.parse_document(path, path.suffix.lower(), tmp / record["doc_id"])
    doc_type = doc_parser.detect_doc_type(pages)
    result = run_extraction(doc_type, pages, provider=MockProvider())
    latency_ms = (time.perf_counter() - started) * 1000
    fields, gt = result["fields"], record["fields"]
    checks: list[dict] = []  # {field, correct, page_correct|None, required}

    def check_scalar(name: str, required: bool) -> None:
        g, f = gt.get(name) or {}, fields.get(name) or {}
        correct = values_equal(g.get("value"), f.get("value"))
        if g.get("unit") and f.get("value") is not None:
            correct = correct and normalize_unit(g["unit"]) == normalize_unit(f.get("unit"))
        page = (f.get("source") or {}).get("page")
        checks.append({"field": name, "correct": bool(correct), "required": required,
                       "page_correct": (page == g.get("page")) if page else None})

    if record["doc_type"] == "technical_spec":
        for name in tech_schema.SCALAR_FIELDS:
            check_scalar(name, name in tech_schema.REQUIRED_FIELDS)
        got_rows = {r.get("parameter"): r for r in fields.get("spec_rows") or []}
        for row in gt.get("spec_rows") or []:
            got = got_rows.get(row["parameter"]) or {}
            correct = (values_equal(row["value"], got.get("value"))
                       and normalize_unit(row["unit"]) == normalize_unit(got.get("unit")))
            page = (got.get("source") or {}).get("page")
            checks.append({"field": f"spec_rows.{row['parameter']}", "correct": bool(correct),
                           "required": True, "page_correct": (page == row.get("page")) if page else None})
    else:
        for name in contract_schema.SCALAR_FIELDS:
            check_scalar(name, name in contract_schema.REQUIRED_FIELDS)
        got_terms = fields.get("payment_terms") or []
        for i, term in enumerate(gt.get("payment_terms") or []):
            got = got_terms[i] if i < len(got_terms) else {}
            correct = (values_equal(term["percent"], got.get("percent"))
                       and str(term["trigger"]).lower() == str(got.get("trigger", "")).lower())
            page = (got.get("source") or {}).get("page")
            checks.append({"field": f"payment_terms[{i}]", "correct": bool(correct),
                           "required": True, "page_correct": (page == term.get("page")) if page else None})

    required_checks = [c for c in checks if c["required"]]
    return {
        "doc_id": record["doc_id"], "doc_type": record["doc_type"],
        "detected_doc_type": doc_type, "status": result["status"], "reasons": result["reasons"],
        "overall_confidence": result["overall_confidence"],
        "validation_errors": result["validation_errors"],
        "planted_error": record.get("planted_error"), "scan_like": record.get("scan_like", False),
        "latency_ms": round(latency_ms, 1), "checks": checks,
        "required_field_errors": sum(1 for c in required_checks if not c["correct"]),
    }


def _rate(num: int, den: int) -> float | None:
    return round(num / den, 4) if den else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", default="data/eval/report.json")
    args = ap.parse_args()
    root = Path(args.data)
    manifest = json.loads((root / "synthetic" / "manifest.json").read_text(encoding="utf-8"))
    eval_docs = [m for m in manifest["documents"] if m["split"] == "eval"]
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        for m in eval_docs:
            gt_path = Path(m["file"]).parent / "ground_truth.json"
            record = json.loads(gt_path.read_text(encoding="utf-8"))
            # manifest paths are relative to repo root; keep as stored
            results.append(evaluate_doc(record, Path(tmp)))

    def agg(doc_type: str | None, required_only: bool = False, prefix: str | None = None):
        checks = [c for r in results if doc_type is None or r["doc_type"] == doc_type
                  for c in r["checks"]
                  if (not required_only or c["required"])
                  and (prefix is None or c["field"].startswith(prefix))]
        return _rate(sum(c["correct"] for c in checks), len(checks)), len(checks)

    contract_acc, contract_n = agg("contract", required_only=True)
    spec_row_acc, spec_row_n = agg("technical_spec", prefix="spec_rows.")
    tech_acc, tech_n = agg("technical_spec", required_only=True)
    overall_acc, overall_n = agg(None)
    page_checks = [c for r in results for c in r["checks"] if c["page_correct"] is not None]
    page_acc = _rate(sum(c["page_correct"] for c in page_checks), len(page_checks))
    all_checks = [c for r in results for c in r["checks"]]
    correction_rate = _rate(sum(1 for c in all_checks if not c["correct"]), len(all_checks))
    auto = [r for r in results if r["status"] == "auto_approved"]
    routing_precision = _rate(sum(1 for r in auto if r["required_field_errors"] == 0), len(auto))
    planted = [r for r in results if r["planted_error"]]
    planted_caught = [r for r in planted if r["status"] == "needs_review"
                      and any(e["severity"] == "error" for e in r["validation_errors"])]
    latencies = sorted(r["latency_ms"] for r in results)

    def pct(p: float) -> float:
        if not latencies:
            return 0.0
        k = max(0, min(len(latencies) - 1, round(p / 100 * len(latencies)) - 1))
        return latencies[k]

    per_field: dict[str, dict] = {}
    for r in results:
        for c in r["checks"]:
            key = c["field"].split("[")[0]
            per_field.setdefault(key, {"correct": 0, "total": 0})
            per_field[key]["total"] += 1
            per_field[key]["correct"] += int(c["correct"])
    for v in per_field.values():
        v["accuracy"] = _rate(v["correct"], v["total"])

    report = {
        "synthetic": True,
        "provider": "mock",
        "model_name": MockProvider.model_name,
        "held_out_documents": len(results),
        "by_doc_type": {"technical_spec": sum(1 for r in results if r["doc_type"] == "technical_spec"),
                        "contract": sum(1 for r in results if r["doc_type"] == "contract")},
        "field_accuracy": {
            "contract_required": contract_acc, "contract_required_n": contract_n,
            "technical_spec_required": tech_acc, "technical_spec_required_n": tech_n,
            "spec_table_rows": spec_row_acc, "spec_table_rows_n": spec_row_n,
            "overall": overall_acc, "overall_n": overall_n,
        },
        "source_page_accuracy": page_acc, "source_page_n": len(page_checks),
        "simulated_correction_rate": correction_rate,
        "routing": {
            "auto_approved": len(auto), "needs_review": len(results) - len(auto),
            "auto_approved_without_required_error_rate": routing_precision,
        },
        "planted_errors": {"held_out_total": len(planted), "caught": len(planted_caught),
                           "catch_rate": _rate(len(planted_caught), len(planted))},
        "latency_ms": {"p50": pct(50), "p95": pct(95),
                       "mean": round(statistics.mean(latencies), 1) if latencies else 0},
        "cost_usd_per_document": 0.0,
        "per_field": per_field,
        "documents": [{k: r[k] for k in ("doc_id", "doc_type", "detected_doc_type", "status",
                                         "reasons", "overall_confidence", "planted_error",
                                         "latency_ms", "required_field_errors")} for r in results],
        "caveat": ("Mock provider on synthetic held-out documents: these numbers measure pipeline "
                   "contract correctness (parsing, schema, validators, routing), not generalization "
                   "to real documents or real OCR/LLM accuracy."),
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("field_accuracy", "source_page_accuracy",
                                             "simulated_correction_rate", "routing",
                                             "planted_errors", "latency_ms")}, indent=2))
    print(f"report written to {out}")


if __name__ == "__main__":
    main()
