"""Accuracy report API (spec section 13). Synthetic demo data only."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import Document, ReviewTask

router = APIRouter(prefix="/api/reports", tags=["reports"])


def _find_report() -> dict | None:
    candidates = []
    if settings.eval_report_path:
        candidates.append(Path(settings.eval_report_path))
    here = Path(__file__).resolve()
    candidates += [here.parents[3] / "data" / "eval" / "report.json",
                   here.parents[2] / "data" / "eval" / "report.json",
                   Path("data/eval/report.json")]
    for c in candidates:
        if c.exists():
            return json.loads(c.read_text(encoding="utf-8"))
    return None


@router.get("/accuracy")
def accuracy(db: Session = Depends(get_db)):
    report = _find_report()
    docs = db.query(Document).all()
    tasks = db.query(ReviewTask).all()
    live = {
        "documents_total": len(docs),
        "by_status": {s: sum(1 for d in docs if d.status == s)
                      for s in sorted({d.status for d in docs})},
        "review_tasks_pending": sum(1 for t in tasks if t.status == "pending"),
        "review_tasks_resolved": sum(1 for t in tasks if t.status != "pending"),
    }
    return {"synthetic": True, "eval_report": report, "live": live,
            "note": "Run scripts/run_eval.py to (re)generate the held-out accuracy report."
            if report is None else "Held-out synthetic evaluation; mock provider = contract correctness, not generalization."}
