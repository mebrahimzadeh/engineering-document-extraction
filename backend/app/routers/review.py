"""Review queue / approve / reject with audit before-after (spec section 13).
Synthetic demo data only.
"""
from __future__ import annotations

import copy
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Document, ReviewTask
from ..serializers import latest_extraction, review_task_dict
from ..services import validators
from ..services.audit import diff_fields, log_audit

router = APIRouter(prefix="/api/review", tags=["review"])


class ApproveBody(BaseModel):
    corrected_fields: dict | None = None
    reviewer_label: str = "reviewer"


class RejectBody(BaseModel):
    reason: str = ""
    reviewer_label: str = "reviewer"


@router.get("/queue")
def review_queue(db: Session = Depends(get_db)):
    tasks = (db.query(ReviewTask).filter(ReviewTask.status == "pending")
             .order_by(ReviewTask.created_at.asc()).all())
    out = []
    for t in tasks:
        doc = db.get(Document, t.document_id)
        out.append(review_task_dict(t, doc, latest_extraction(doc) if doc else None))
    return out


def _get_pending_task(db: Session, task_id: str) -> tuple[ReviewTask, Document]:
    task = db.get(ReviewTask, task_id)
    if task is None:
        raise HTTPException(404, "review task not found")
    if task.status != "pending":
        raise HTTPException(409, f"review task already {task.status}")
    doc = db.get(Document, task.document_id)
    return task, doc


@router.post("/{task_id}/approve")
def approve(task_id: str, body: ApproveBody, db: Session = Depends(get_db)):
    task, doc = _get_pending_task(db, task_id)
    ext = latest_extraction(doc)
    before = copy.deepcopy(ext.fields) if ext else {}
    if body.corrected_fields:
        after = copy.deepcopy(before)
        after.update(body.corrected_fields)
        if ext is not None:
            ext.fields = after
            ext.validation_errors = validators.validate(doc.doc_type, after, page_count=doc.page_count)
        task.corrected_fields = body.corrected_fields
    else:
        after = before
    task.status = "approved"
    task.reviewer_label = body.reviewer_label
    task.resolved_at = datetime.now(UTC)
    doc.status = "approved"
    log_audit(db, doc.id, body.reviewer_label, "review_approved",
              before=diff_fields(before, after) or {"fields": "unchanged"},
              after={"status": "approved", "corrected": bool(body.corrected_fields)})
    db.commit()
    return review_task_dict(task, doc, ext)


@router.post("/{task_id}/reject")
def reject(task_id: str, body: RejectBody, db: Session = Depends(get_db)):
    task, doc = _get_pending_task(db, task_id)
    task.status = "rejected"
    task.reviewer_label = body.reviewer_label
    task.reject_reason = body.reason
    task.resolved_at = datetime.now(UTC)
    doc.status = "rejected"
    log_audit(db, doc.id, body.reviewer_label, "review_rejected",
              before={"status": "needs_review"}, after={"status": "rejected", "reason": body.reason})
    db.commit()
    return review_task_dict(task, doc, latest_extraction(doc))
