"""Provider interfaces: extraction + OCR, swappable (mock offline / vision LLM).
Synthetic demo data only.
"""
from __future__ import annotations

from abc import ABC, abstractmethod


class ExtractionProvider(ABC):
    name = "base"
    model_name = ""

    @abstractmethod
    def extract(self, doc_type: str, pages: list[dict]) -> tuple[dict, str]:
        """Return (fields dict, raw_output). Fields follow the schema field shape."""

    def ocr_page(self, image_path: str, page_number: int) -> list[dict]:
        """Return OCR blocks [{text, page, bbox}] for a scanned page. Default: none."""
        return []
