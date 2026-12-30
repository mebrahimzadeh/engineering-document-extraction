"""Vision/LLM provider behind env config (OpenAI-compatible chat completions).

Used for structured extraction and OCR of scanned pages when
EXTRACTION_PROVIDER=vision_llm. Never required for tests/offline runs.
One schema-repair retry, then the caller routes to human review with the raw
output stored. Synthetic demo data only.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

import httpx

from ..config import settings
from ..services.extraction import PROMPT_VERSION, build_prompt
from .base import ExtractionProvider


class VisionLlmProvider(ExtractionProvider):
    name = "vision_llm"

    def __init__(self) -> None:
        self.model_name = settings.llm_model_name
        self.base_url = settings.llm_api_base_url.rstrip("/")
        self.api_key = settings.llm_api_key

    def _chat(self, messages: list[dict]) -> str:
        resp = httpx.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": self.model_name, "messages": messages, "temperature": 0},
            timeout=120,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    def extract(self, doc_type: str, pages: list[dict]) -> tuple[dict, str]:
        text = "\n".join(
            f"[page {p['page_number']}] {line}"
            for p in pages for line in p["extracted_text"].splitlines()
        )
        prompt = build_prompt(doc_type, text)
        raw = self._chat([{"role": "user", "content": prompt}])
        try:
            return json.loads(_strip_fences(raw)), raw
        except json.JSONDecodeError as exc:
            repair = (f"{prompt}\n\nYour previous output was not valid JSON ({exc}). "
                      f"Previous output:\n{raw}\nReturn ONLY valid JSON matching the schema.")
            raw2 = self._chat([{"role": "user", "content": repair}])
            return json.loads(_strip_fences(raw2)), raw2  # may raise -> review with raw stored by caller

    def ocr_page(self, image_path: str, page_number: int) -> list[dict]:
        if not image_path or not Path(image_path).exists():
            return []
        b64 = base64.b64encode(Path(image_path).read_bytes()).decode()
        content = [
            {"type": "text", "text": (
                f"OCR this synthetic document page (prompt {PROMPT_VERSION}). Return ONLY JSON: "
                '{"blocks": [{"text": "...", "bbox": [x0,y0,x1,y1]}]} with bbox normalized 0..1. '
                "Persian/English text, exact transcription, no invention.")},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
        ]
        raw = self._chat([{"role": "user", "content": content}])
        data = json.loads(_strip_fences(raw))
        return [{"text": b["text"], "page": page_number, "bbox": b.get("bbox")}
                for b in data.get("blocks", []) if b.get("text")]


def _strip_fences(raw: str) -> str:
    s = raw.strip()
    if s.startswith("```"):
        s = s.split("\n", 1)[1].rsplit("```", 1)[0]
    return s.strip()


def get_provider() -> ExtractionProvider:
    if settings.extraction_provider == "vision_llm":
        return VisionLlmProvider()
    from .mock import MockProvider

    return MockProvider()
