"""Environment-driven config. Secrets only from env. Synthetic demo data only."""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]  # repo root when running from backend/, else parent of backend


def _default_storage() -> str:
    return os.getenv("STORAGE_DIR", str(Path(__file__).resolve().parents[1] / "storage"))


class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./demo10.db")
    extraction_provider: str = os.getenv("EXTRACTION_PROVIDER", "mock")  # mock | vision_llm
    llm_api_base_url: str = os.getenv("LLM_API_BASE_URL", "https://api.openai.com/v1")
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_model_name: str = os.getenv("LLM_MODEL_NAME", "gpt-4o-mini")
    auto_approve_threshold: float = float(os.getenv("AUTO_APPROVE_CONFIDENCE_THRESHOLD", "0.90"))
    required_field_threshold: float = float(os.getenv("REQUIRED_FIELD_CONFIDENCE_THRESHOLD", "0.85"))
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "20"))
    max_pages: int = int(os.getenv("MAX_PAGES", "30"))
    storage_dir: str = _default_storage()
    eval_report_path: str = os.getenv("EVAL_REPORT_PATH", "")


settings = Settings()
