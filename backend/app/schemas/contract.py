"""contract schema: synthetic purchase/service contract (synthetic demo data)."""
from __future__ import annotations

SCHEMA_NAME = "contract"
SCHEMA_VERSION = "1.0"

SCALAR_FIELDS = [
    "contract_number", "party_a_name", "party_b_name", "subject",
    "total_amount_toman", "currency", "start_date_jalali", "end_date_jalali",
    "delivery_deadline_jalali", "late_penalty_percent_per_day",
    "warranty_months", "termination_clause_summary",
]
REQUIRED_FIELDS = [
    "contract_number", "party_a_name", "party_b_name", "total_amount_toman",
    "start_date_jalali", "end_date_jalali",
]  # + payment_terms non-empty summing to 100
