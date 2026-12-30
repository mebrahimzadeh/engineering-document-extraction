# Extraction schemas

> Synthetic demo data only. Every extracted field has the same shape:

```json
{
  "value": 16,
  "unit": "bar",
  "confidence": 0.94,
  "source": {"page": 1, "evidence_text": "working_pressure          16  bar", "bbox": [0.10, 0.34, 0.62, 0.37]}
}
```

`bbox` is normalized to 0..1 (`[x0, y0, x1, y1]`) and comes from the parsed
text block that contains the evidence line. A field whose value cannot be
quoted from the document is `null` with confidence `0` and no source — it is
always routed to human review, never invented.

## `technical_spec` (equipment datasheet, schema version 1.0)

| Field | Type | Required | Validation |
|---|---|---|---|
| `equipment_name` | FieldValue (string) | yes | non-empty, source required |
| `manufacturer_label` | FieldValue (string, fictional) | no | source if present |
| `model_code` | FieldValue (string) | yes | non-empty, source required |
| `spec_rows[]` | list of `{parameter, value, unit, confidence, source}` | yes (non-empty) | per-parameter unit allow-list + logical range (below); duplicate parameter = warning |
| `operating_limits.min/max_temperature_c` | FieldValue (number, °C) | no | min ≤ max |
| `operating_limits.min/max_pressure_bar` | FieldValue (number, bar) | no | min ≤ max |
| `notes[]` | list of FieldValue | no | source if present |

### Spec-table parameter rules

Original units are kept; range checks convert to the canonical unit first
(e.g. `1.6 MPa` → `16 bar`). Persian unit names (بار، کیلووات، …) and Persian
digits are normalized before validation.

| Parameter | Allowed units | Logical range (canonical) |
|---|---|---|
| `power` | kW, W, hp | 0.01–100,000 kW |
| `flow_rate` | m3/h, L/min, L/s | 0.001–1,000,000 m3/h |
| `working_pressure` | bar, MPa, kPa | 0.01–1,000 bar |
| `operating_temperature` | C, °C | −100–1,200 °C |
| `voltage` | V, kV | 1–100,000 V |
| `weight` | kg, t | 0.01–1,000,000 kg |
| `dimensions` | mm, cm, m | 1–100,000 mm |
| `speed` | rpm | 1–200,000 rpm |
| `efficiency` | % | 0.1–100 % |
| `inlet_diameter` | mm, inch | 1–10,000 mm |
| `noise_level` | dB | 0–200 dB |
| `reference_standard` | `-` (text value) | — |

## `contract` (synthetic purchase/service contract, schema version 1.0)

| Field | Type | Required | Validation |
|---|---|---|---|
| `contract_number` | FieldValue (string) | yes | source required |
| `party_a_name`, `party_b_name` | FieldValue (string, fictional) | yes | source required |
| `subject` | FieldValue (string) | no | source if present |
| `total_amount_toman` | FieldValue (number) | yes | > 0 |
| `currency` | FieldValue (string) | no | — |
| `start_date_jalali`, `end_date_jalali` | FieldValue (`YYYY/MM/DD`) | yes | valid Jalali date; end ≥ start |
| `delivery_deadline_jalali` | FieldValue (`YYYY/MM/DD`) | no | inside contract range, else warning |
| `payment_terms[]` | list of `{percent, trigger, confidence, source}` | yes | percents sum to exactly 100 |
| `late_penalty_percent_per_day` | FieldValue (number, %/day) | no | 0–5 |
| `warranty_months` | FieldValue (number) | no | ≥ 0 |
| `termination_clause_summary` | FieldValue (string) | no | source if present |

## General rules (both schemas)

- Required field `null`/empty → error `missing_required`.
- Value without page + evidence text → error `missing_source`.
- Source page beyond the document page count → error `source_page_out_of_range`.
- Every error carries a clear Persian message for the reviewer, e.g.
  «جمع اقساط ۹۰٪ است، نه ۱۰۰٪» or «واحد «kg» برای پارامتر «فشار کاری» مجاز نیست».

## Confidence routing

Auto-approval requires **all** of: overall confidence ≥ 0.90, every required
field ≥ 0.85, zero validation errors, and a complete source (page + evidence)
for every required field. Anything else goes to the review queue with reasons
from `low_confidence | validation_failed | missing_source | unknown_doc_type`.
