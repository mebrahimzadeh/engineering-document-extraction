"""API serialization. Synthetic demo data only."""
from __future__ import annotations


def document_summary(doc, extraction=None) -> dict:
    return {
        "id": doc.id, "file_name": doc.file_name, "mime_type": doc.mime_type,
        "page_count": doc.page_count, "doc_type": doc.doc_type, "status": doc.status,
        "sha256": doc.sha256,
        "overall_confidence": extraction.overall_confidence if extraction else None,
        "created_at": doc.created_at.isoformat() if doc.created_at else None,
        "synthetic": True,
    }


def extraction_dict(ext) -> dict | None:
    if ext is None:
        return None
    return {
        "id": ext.id, "schema_name": ext.schema_name, "schema_version": ext.schema_version,
        "fields": ext.fields, "overall_confidence": ext.overall_confidence,
        "validation_errors": ext.validation_errors, "provider": ext.provider,
        "model_name": ext.model_name, "latency_ms": ext.latency_ms, "cost_usd": ext.cost_usd,
        "created_at": ext.created_at.isoformat() if ext.created_at else None,
    }


def review_task_dict(task, doc=None, extraction=None) -> dict:
    return {
        "id": task.id, "document_id": task.document_id, "reason": task.reason,
        "reasons": task.reasons, "status": task.status, "reviewer_label": task.reviewer_label,
        "corrected_fields": task.corrected_fields, "reject_reason": task.reject_reason,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "resolved_at": task.resolved_at.isoformat() if task.resolved_at else None,
        "document": document_summary(doc, extraction) if doc else None,
    }


def audit_dict(entry) -> dict:
    return {
        "id": entry.id, "actor": entry.actor, "action": entry.action,
        "before": entry.before, "after": entry.after,
        "created_at": entry.created_at.isoformat() if entry.created_at else None,
    }


def latest_extraction(doc):
    return doc.extractions[-1] if doc.extractions else None
