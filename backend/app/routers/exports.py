"""Excel export of approved documents only (spec section 13). Synthetic demo data only."""
from __future__ import annotations

import io

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Document
from ..serializers import latest_extraction

router = APIRouter(prefix="/api/exports", tags=["exports"])
APPROVED_STATUSES = ("approved", "auto_approved")


def build_workbook(db: Session) -> Workbook:
    wb = Workbook()
    tech = wb.active
    tech.title = "technical_spec"
    tech.append(["SYNTHETIC DEMO DATA - not real documents"])
    tech.append(["document_id", "file_name", "status", "equipment_name", "model_code",
                 "parameter", "value", "unit", "confidence", "source_page", "evidence_text"])
    contract = wb.create_sheet("contract")
    contract.append(["SYNTHETIC DEMO DATA - not real documents"])
    contract.append(["document_id", "file_name", "status", "contract_number", "party_a_name",
                     "party_b_name", "total_amount_toman", "start_date_jalali", "end_date_jalali",
                     "payment_terms", "source_page", "reviewer_or_auto"])
    docs = db.query(Document).filter(Document.status.in_(APPROVED_STATUSES)).all()
    for doc in docs:
        ext = latest_extraction(doc)
        if ext is None:
            continue
        f = ext.fields or {}
        reviewer = next((t.reviewer_label for t in doc.review_tasks if t.status == "approved"), "auto")
        if doc.doc_type == "technical_spec":
            for row in f.get("spec_rows") or []:
                src = row.get("source") or {}
                tech.append([doc.id, doc.file_name, doc.status,
                             (f.get("equipment_name") or {}).get("value"),
                             (f.get("model_code") or {}).get("value"),
                             row.get("parameter"), row.get("value"), row.get("unit"),
                             row.get("confidence"), src.get("page"), src.get("evidence_text")])
        elif doc.doc_type == "contract":
            terms = "; ".join(f"{t.get('percent')}% {t.get('trigger')}" for t in f.get("payment_terms") or [])
            src = (f.get("contract_number") or {}).get("source") or {}
            contract.append([doc.id, doc.file_name, doc.status,
                             (f.get("contract_number") or {}).get("value"),
                             (f.get("party_a_name") or {}).get("value"),
                             (f.get("party_b_name") or {}).get("value"),
                             (f.get("total_amount_toman") or {}).get("value"),
                             (f.get("start_date_jalali") or {}).get("value"),
                             (f.get("end_date_jalali") or {}).get("value"),
                             terms, src.get("page"), reviewer])
    return wb


@router.get("/approved.xlsx")
def export_approved(db: Session = Depends(get_db)):
    wb = build_workbook(db)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=approved-synthetic-demo.xlsx"},
    )
