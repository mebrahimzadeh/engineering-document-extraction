import os
import sys
import tempfile
from pathlib import Path

# isolated test DB/storage before app import
_tmp = tempfile.mkdtemp(prefix="demo10-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["STORAGE_DIR"] = f"{_tmp}/storage"
os.environ["EXTRACTION_PROVIDER"] = "mock"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi.testclient import TestClient

from app.db import init_db
from app.main import app
from app.schemas.common import make_field

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def client():
    init_db()
    with TestClient(app) as c:
        yield c


def fv(value, unit=None, conf=0.95, page=1, evidence="evidence line"):
    return make_field(value, unit, conf, page, evidence, [0.1, 0.1, 0.5, 0.13])


def valid_contract_fields():
    return {
        "contract_number": fv("SYN-C-1"), "party_a_name": fv("Alpha Synthetic Co."),
        "party_b_name": fv("Beta Demo Co."), "subject": fv("Supply"),
        "total_amount_toman": fv(1000000, "toman"), "currency": fv("toman"),
        "start_date_jalali": fv("1404/01/01"), "end_date_jalali": fv("1405/01/01"),
        "delivery_deadline_jalali": fv("1404/06/01"),
        "payment_terms": [
            {"percent": 30, "trigger": "advance payment", "value": 30, "unit": "%",
             "confidence": 0.95, "source": {"page": 2, "evidence_text": "Installment: 30%", "bbox": None}},
            {"percent": 70, "trigger": "final acceptance", "value": 70, "unit": "%",
             "confidence": 0.95, "source": {"page": 2, "evidence_text": "Installment: 70%", "bbox": None}},
        ],
        "late_penalty_percent_per_day": fv(0.1, "%/day"), "warranty_months": fv(12, "months"),
        "termination_clause_summary": fv("30 days notice"),
    }


def valid_tech_fields():
    return {
        "equipment_name": fv("Centrifugal Pump"), "manufacturer_label": fv("Novin Synthetic"),
        "model_code": fv("SYN-PMP-100"),
        "spec_rows": [
            {"parameter": "power", "value": 45, "unit": "kW", "confidence": 0.94,
             "source": {"page": 1, "evidence_text": "power 45 kW", "bbox": [0.1, 0.2, 0.6, 0.23]}},
            {"parameter": "working_pressure", "value": 16, "unit": "bar", "confidence": 0.94,
             "source": {"page": 1, "evidence_text": "working_pressure 16 bar", "bbox": None}},
        ],
        "operating_limits": {"min_temperature_c": fv(-20, "C"), "max_temperature_c": fv(120, "C"),
                             "min_pressure_bar": fv(0, "bar"), "max_pressure_bar": fv(25, "bar")},
        "notes": [],
    }
