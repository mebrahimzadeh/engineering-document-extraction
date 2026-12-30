"""Shared field shape: every extracted field carries value/unit/confidence/source.

This module is the shareable core (schema + review contract) intended to be
reused by sibling demos; scenario-specific schemas live next to it.
Synthetic demo data only.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class Source(BaseModel):
    page: int | None = None
    evidence_text: str = ""
    bbox: list[float] | None = None  # normalized [x0, y0, x1, y1], 0..1


class FieldValue(BaseModel):
    value: Any = None
    unit: str | None = None
    confidence: float = 0.0
    source: Source = Field(default_factory=Source)

    @property
    def has_valid_source(self) -> bool:
        return bool(self.source.page and self.source.page >= 1 and self.source.evidence_text.strip())


def empty_field() -> dict:
    return FieldValue().model_dump()


def make_field(value, unit, confidence, page, evidence_text, bbox=None) -> dict:
    return FieldValue(
        value=value,
        unit=unit,
        confidence=round(float(confidence), 3),
        source=Source(page=page, evidence_text=evidence_text or "", bbox=bbox),
    ).model_dump()
