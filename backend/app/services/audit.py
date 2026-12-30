"""Audit trail helper: before/after for every review action. Synthetic demo data only."""
from __future__ import annotations

from ..models import AuditLog


def log_audit(db, document_id: str, actor: str, action: str, before=None, after=None) -> None:
    db.add(AuditLog(document_id=document_id, actor=actor, action=action, before=before, after=after))


def diff_fields(before: dict, after: dict) -> dict:
    """Field-level diff of scalar/list values between two extraction field dicts."""
    diff = {}
    for key in sorted(set(before) | set(after)):
        b, a = before.get(key), after.get(key)
        if b != a:
            diff[key] = {"before": b, "after": a}
    return diff
