import io
import json

import pytest
from openpyxl import load_workbook

from tests.conftest import REPO

MANIFEST = REPO / "data" / "synthetic" / "manifest.json"


def _upload(client, doc_id):
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    entry = next(m for m in manifest["documents"] if m["doc_id"] == doc_id)
    path = REPO / entry["file"]
    mime = "application/pdf" if path.suffix == ".pdf" else \
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    with path.open("rb") as fh:
        return client.post("/api/documents", files={"file": (path.name, fh, mime)})


@pytest.mark.skipif(not MANIFEST.exists(), reason="synthetic data not generated")
def test_health_and_upload_tech_auto_approved(client):
    assert client.get("/api/health").json()["status"] == "ok"
    resp = _upload(client, "tech-18")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["doc_type"] == "technical_spec" and body["status"] == "auto_approved"
    assert body["extraction"]["fields"]["spec_rows"]
    detail = client.get(f"/api/documents/{body['id']}").json()
    assert detail["pages"] and detail["audit"]
    img = client.get(f"/api/documents/{body['id']}/pages/1/image")
    assert img.status_code == 200 and img.headers["content-type"] == "image/png"


@pytest.mark.skipif(not MANIFEST.exists(), reason="synthetic data not generated")
def test_review_cycle_correction_audit_and_export(client):
    resp = _upload(client, "contract-13")  # planted installments = 90%
    body = resp.json()
    assert body["status"] == "needs_review"
    assert any(e["code"] == "installments_not_100" for e in body["validation_errors"])
    queue = client.get("/api/review/queue").json()
    task = next(t for t in queue if t["document_id"] == body["id"])
    assert "validation_failed" in task["reasons"]

    detail = client.get(f"/api/documents/{body['id']}").json()
    corrected = detail["extraction"]["fields"]
    corrected["payment_terms"][2]["percent"] = 40  # 30+30+40 = 100
    corrected["payment_terms"][2]["value"] = 40
    approved = client.post(f"/api/review/{task['id']}/approve",
                           json={"corrected_fields": corrected, "reviewer_label": "reviewer-test"})
    assert approved.status_code == 200 and approved.json()["status"] == "approved"

    detail = client.get(f"/api/documents/{body['id']}").json()
    assert detail["status"] == "approved"
    audit_actions = [a["action"] for a in detail["audit"]]
    assert "review_approved" in audit_actions
    approval = next(a for a in detail["audit"] if a["action"] == "review_approved")
    assert "payment_terms" in approval["before"]  # before/after diff recorded

    export = client.get("/api/exports/approved.xlsx")
    assert export.status_code == 200
    wb = load_workbook(io.BytesIO(export.content))
    assert {"technical_spec", "contract"} <= set(wb.sheetnames)
    contract_rows = list(wb["contract"].iter_rows(values_only=True))
    assert any("40% final acceptance" in str(r) for r in contract_rows)


@pytest.mark.skipif(not MANIFEST.exists(), reason="synthetic data not generated")
def test_reject_flow(client):
    body = _upload(client, "tech-20").json()  # planted wrong unit (held-out)
    assert body["status"] == "needs_review"
    queue = client.get("/api/review/queue").json()
    task = next(t for t in queue if t["document_id"] == body["id"])
    rejected = client.post(f"/api/review/{task['id']}/reject",
                           json={"reason": "wrong unit", "reviewer_label": "reviewer-test"})
    assert rejected.status_code == 200
    assert client.get(f"/api/documents/{body['id']}").json()["status"] == "rejected"
    # double-resolve is a conflict
    again = client.post(f"/api/review/{task['id']}/approve", json={"reviewer_label": "x"})
    assert again.status_code == 409


def test_invalid_and_oversized_uploads_rejected(client):
    bad = client.post("/api/documents", files={"file": ("evil.exe", io.BytesIO(b"MZ"), "application/octet-stream")})
    assert bad.status_code == 415
    big = client.post("/api/documents",
                      files={"file": ("big.pdf", io.BytesIO(b"%PDF" + b"0" * (21 * 1024 * 1024)), "application/pdf")})
    assert big.status_code == 413


def test_list_filter_and_accuracy_report(client):
    docs = client.get("/api/documents", params={"doc_type": "contract"}).json()
    assert all(d["doc_type"] == "contract" for d in docs)
    report = client.get("/api/reports/accuracy").json()
    assert report["synthetic"] is True and "live" in report
    if report["eval_report"]:
        assert report["eval_report"]["held_out_documents"] == 12
