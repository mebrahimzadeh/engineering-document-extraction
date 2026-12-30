"""Document upload/list/detail/page-image APIs (spec section 13). Synthetic demo data only."""
from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import Document, DocumentPage, Extraction, ReviewTask
from ..serializers import audit_dict, document_summary, extraction_dict, latest_extraction
from ..services import parser as doc_parser
from ..services.audit import log_audit
from ..services.extraction import run_extraction

router = APIRouter(prefix="/api/documents", tags=["documents"])
ALLOWED_SUFFIXES = {".pdf", ".xlsx", ".png", ".jpg", ".jpeg"}


def process_upload(db: Session, file_name: str, content: bytes, mime_type: str = "") -> Document:
    suffix = Path(file_name).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(415, f"unsupported file type '{suffix}'; allowed: pdf, xlsx, png, jpg")
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"file exceeds {settings.max_upload_mb} MB limit")
    storage = Path(settings.storage_dir)
    storage.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4()}{suffix}"  # UUID name, no user-controlled path
    stored_path = storage / stored_name
    stored_path.write_bytes(content)
    doc = Document(file_name=file_name, file_path=str(stored_path), mime_type=mime_type,
                   status="parsing", sha256=hashlib.sha256(content).hexdigest())
    db.add(doc)
    db.flush()
    try:
        pages = doc_parser.parse_document(stored_path, suffix, storage / doc.id)
    except Exception as exc:
        doc.status = "failed"
        log_audit(db, doc.id, "system", "parse_failed", after={"error": type(exc).__name__})
        db.commit()
        raise HTTPException(422, f"could not parse document: {type(exc).__name__}") from exc
    if len(pages) > settings.max_pages:
        doc.status = "failed"
        db.commit()
        raise HTTPException(413, f"document has {len(pages)} pages; limit is {settings.max_pages}")
    doc.page_count = len(pages)
    doc.doc_type = doc_parser.detect_doc_type(pages)
    doc.status = "extracting"
    for p in pages:
        db.add(DocumentPage(document_id=doc.id, page_number=p["page_number"],
                            image_path=p["image_path"], extracted_text=p["extracted_text"],
                            blocks=p["blocks"]))
    result = run_extraction(doc.doc_type, pages)
    # OCR may have filled blocks after initial parse; persist final page state
    for p in pages:
        row = next((r for r in doc.pages if r.page_number == p["page_number"]), None)
        if row is not None:
            row.blocks, row.extracted_text = p["blocks"], p["extracted_text"]
    # doc_type may become known after OCR
    if doc.doc_type == "unknown":
        detected = doc_parser.detect_doc_type(pages)
        if detected != "unknown":
            doc.doc_type = detected
            result = run_extraction(doc.doc_type, pages)
    extraction = Extraction(
        document_id=doc.id, schema_name=result["schema_name"], schema_version=result["schema_version"],
        fields=result["fields"], overall_confidence=result["overall_confidence"],
        validation_errors=result["validation_errors"], provider=result["provider"],
        model_name=result["model_name"], latency_ms=result["latency_ms"], raw_output=result["raw_output"],
    )
    db.add(extraction)
    doc.status = result["status"]
    if result["status"] == "needs_review":
        db.add(ReviewTask(document_id=doc.id, reason=result["reasons"][0], reasons=result["reasons"]))
    log_audit(db, doc.id, "system", "uploaded_and_extracted",
              after={"doc_type": doc.doc_type, "status": doc.status,
                     "overall_confidence": result["overall_confidence"], "reasons": result["reasons"],
                     "synthetic": True})
    db.commit()
    db.refresh(doc)
    return doc


@router.post("")
async def upload_document(file: UploadFile = File(...), db: Session = Depends(get_db)):
    content = await file.read()
    doc = process_upload(db, file.filename or "upload", content, file.content_type or "")
    ext = latest_extraction(doc)
    return {**document_summary(doc, ext), "extraction": extraction_dict(ext),
            "validation_errors": ext.validation_errors if ext else []}


@router.get("")
def list_documents(status: str | None = None, doc_type: str | None = None, db: Session = Depends(get_db)):
    q = db.query(Document).order_by(Document.created_at.desc())
    if status:
        q = q.filter(Document.status == status)
    if doc_type:
        q = q.filter(Document.doc_type == doc_type)
    return [document_summary(d, latest_extraction(d)) for d in q.all()]


@router.get("/{document_id}")
def get_document(document_id: str, db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(404, "document not found")
    ext = latest_extraction(doc)
    return {
        **document_summary(doc, ext),
        "pages": [{"page_number": p.page_number, "extracted_text": p.extracted_text,
                   "blocks": p.blocks} for p in sorted(doc.pages, key=lambda x: x.page_number)],
        "extraction": extraction_dict(ext),
        "review_tasks": [{"id": t.id, "reason": t.reason, "reasons": t.reasons, "status": t.status,
                          "reviewer_label": t.reviewer_label} for t in doc.review_tasks],
        "audit": [audit_dict(a) for a in sorted(doc.audit_entries, key=lambda x: x.created_at)],
    }


@router.get("/{document_id}/pages/{page}/image")
def page_image(document_id: str, page: int, db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(404, "document not found")
    row = next((p for p in doc.pages if p.page_number == page), None)
    if row is None or not row.image_path:
        raise HTTPException(404, "page image not found")
    # path traversal guard: image must live under the storage dir
    storage = Path(settings.storage_dir).resolve()
    img = Path(row.image_path).resolve()
    if storage not in img.parents or not img.exists():
        raise HTTPException(404, "page image not found")
    return FileResponse(img, media_type="image/png")
