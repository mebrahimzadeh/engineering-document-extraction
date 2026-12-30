import json
from pathlib import Path

import pytest

from app.providers.mock import MockProvider
from app.services import parser as doc_parser
from app.services.extraction import run_extraction
from tests.conftest import REPO

MANIFEST = REPO / "data" / "synthetic" / "manifest.json"


def _doc(doc_id):
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    entry = next(m for m in manifest["documents"] if m["doc_id"] == doc_id)
    return REPO / entry["file"]


@pytest.mark.skipif(not MANIFEST.exists(), reason="synthetic data not generated")
def test_parse_pdf_blocks_have_page_and_bbox(tmp_path):
    pages = doc_parser.parse_document(_doc("tech-18"), ".pdf", tmp_path)
    assert len(pages) >= 2
    blocks = [b for p in pages for b in p["blocks"]]
    assert blocks and all(b["page"] >= 1 and b["bbox"] for b in blocks)
    assert all(0 <= c <= 1 for b in blocks for c in b["bbox"])
    assert Path(pages[0]["image_path"]).exists()
    assert doc_parser.detect_doc_type(pages) == "technical_spec"


@pytest.mark.skipif(not MANIFEST.exists(), reason="synthetic data not generated")
def test_parse_contract_and_mock_extraction(tmp_path):
    pages = doc_parser.parse_document(_doc("contract-14"), ".pdf", tmp_path)
    assert doc_parser.detect_doc_type(pages) == "contract"
    result = run_extraction("contract", pages, provider=MockProvider())
    assert result["status"] == "auto_approved"
    f = result["fields"]
    assert f["contract_number"]["value"].startswith("SYN-C-")
    assert f["contract_number"]["source"]["evidence_text"]
    assert sum(t["percent"] for t in f["payment_terms"]) == 100


@pytest.mark.skipif(not MANIFEST.exists(), reason="synthetic data not generated")
def test_planted_installment_error_routed_to_review(tmp_path):
    pages = doc_parser.parse_document(_doc("contract-13"), ".pdf", tmp_path)  # held-out, sum=90
    result = run_extraction("contract", pages, provider=MockProvider())
    assert result["status"] == "needs_review"
    assert any(e["code"] == "installments_not_100" for e in result["validation_errors"])


@pytest.mark.skipif(not MANIFEST.exists(), reason="synthetic data not generated")
def test_scan_like_has_no_text_layer_and_goes_to_review(tmp_path):
    pages = doc_parser.parse_document(_doc("tech-02"), ".pdf", tmp_path)  # scan-like
    assert not any(p["has_text_layer"] for p in pages)
    doc_type = doc_parser.detect_doc_type(pages)
    result = run_extraction(doc_type, pages, provider=MockProvider())
    assert result["status"] == "needs_review"
    assert "unknown_doc_type" in result["reasons"]


@pytest.mark.skipif(not MANIFEST.exists(), reason="synthetic data not generated")
def test_parse_excel_spec(tmp_path):
    pages = doc_parser.parse_document(_doc("tech-03"), ".xlsx", tmp_path)
    assert doc_parser.detect_doc_type(pages) == "technical_spec"
    result = run_extraction("technical_spec", pages, provider=MockProvider())
    assert result["fields"]["spec_rows"]
    assert result["fields"]["equipment_name"]["value"]
