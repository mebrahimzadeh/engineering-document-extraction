# Case study — Engineering document extraction with human review

> Synthetic demo data only. All documents, companies, and contracts in this
> project are fictional and watermarked; the numbers below are measured on
> synthetic held-out documents with a deterministic mock provider.

## Problem

Engineering datasheets and contract clauses are still copied by hand from
multi-page PDFs and Excel sheets into structured systems. A missed working
pressure, delivery date, or penalty clause has operational and legal cost, and
a structured value without a traceable source cannot be trusted or audited.

## What was built

A document-extraction pipeline with human-in-the-loop review:

- Upload PDF / Excel / scanned image → parse into page blocks with normalized
  bounding boxes (PyMuPDF / openpyxl), render page images for review.
- Document-type detection between two schemas: `technical_spec` (equipment
  datasheet with spec table, operating limits, notes) and `contract`
  (parties, amount, Jalali dates, payment installments, late penalty,
  warranty, termination clause).
- Schema-driven extraction where **every field** carries value, unit,
  confidence, and source `{page, evidence_text, bbox}`. Deterministic
  `MockProvider` offline; OpenAI-compatible vision/LLM provider (extraction +
  OCR) behind environment config, with a versioned prompt and one
  schema-repair retry.
- Domain validators with clear Persian reviewer messages: per-parameter unit
  allow-lists with conversion (bar/MPa/kPa …), logical ranges, Jalali date
  ordering, installments summing to 100%, penalty/warranty bounds, mandatory
  sources.
- Confidence routing: auto-approve only at overall ≥ 0.90, every required
  field ≥ 0.85, no validation errors, complete sources; otherwise a review
  queue with explicit reasons.
- RTL review UI: page image with bbox highlight of the selected field,
  editable values, validation messages, approve/reject, audit trail with
  before/after diffs.
- Excel export of approved documents (separate sheets per schema, source page
  and reviewer columns) and an accuracy report API.
- Synthetic data generator (fixed seed): 24 technical specs + 16 contracts,
  ground truth per document, 6 scan-like image-only PDFs for the OCR path,
  8 planted validation errors, 3 Excel spec sheets, 12 held-out evaluation
  documents.

## Tools

FastAPI, Pydantic v2, SQLAlchemy 2, PostgreSQL 16 (SQLite locally), PyMuPDF,
openpyxl, ReportLab, Docker Compose, pytest, GitHub Actions. Lightweight RTL
static frontend instead of Next.js (see `docs/architecture.md` for the
trade-off).

## My role

Schema and validator design, synthetic data generation with ground truth,
parsing/extraction/routing pipeline, review UI with bbox highlight, evaluation
harness, tests, and documentation. — Mohammad Ebrahimzadeh

## Results (synthetic held-out set, mock provider)

Measured by `scripts/run_eval.py` on the 12 held-out documents
(7 technical specs + 5 contracts, 170 checked fields); full report in
`data/eval/report.json`:

| Metric | Result |
|---|---|
| Contract required-field accuracy | 1.00 (45/45) |
| Spec-table row accuracy | 1.00 (74/74) |
| Source-page accuracy | 1.00 (170/170) |
| Simulated human-correction rate | 0.00 |
| Auto-approved without required-field error | 1.00 (10 auto-approved, 2 to review) |
| Planted validation errors caught | 2/2 held-out (8 planted across the full set) |
| Latency per document | p50 ≈ 0.49 s, p95 ≈ 0.74 s (local machine) |
| Cost per document | $0 (mock) |

**Honest caveat:** with a deterministic mock extractor reading documents
generated in a known layout, these numbers measure *pipeline contract
correctness* — parsing, schema shape, validators, routing, source tracking —
not generalization to real documents, real OCR, or a real LLM. The scan-like
documents demonstrate the honest failure path: no text layer + mock OCR →
human review, no invented values. Real-provider accuracy must be measured
separately before any production claim.
