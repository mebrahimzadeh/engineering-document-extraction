# Engineering Document Extraction with Human Review

> **Synthetic demo data only.** Every document, company, equipment datasheet,
> and contract in this repository is fictional, generated with a fixed seed,
> and watermarked «سند مصنوعی / SYNTHETIC DOCUMENT» on every page. No real
> documents are used or accepted as demo data.
>
> Author: **Mohammad Ebrahimzadeh**

Multi-page engineering datasheets and contracts go in as PDF / Excel / scanned
image and come out as structured, auditable data: every field carries a value,
unit, confidence score, and a source (page, evidence quote, bounding box).
Domain validators catch incompatible units, out-of-range values, Jalali date
errors, and payment installments that do not sum to 100% — with clear Persian
messages. Only confident, valid, fully sourced extractions are auto-approved;
everything else goes to an RTL review UI where clicking a field highlights its
exact region on the rendered page image. Corrections are audit-logged with
before/after diffs, and approved documents export to Excel.

## Architecture

```
Upload UI ──► FastAPI ──► Parser (PyMuPDF blocks+bbox / openpyxl / OCR provider)
                              │
                              ▼
                    Schema extraction (MockProvider offline |
                    OpenAI-compatible vision/LLM behind env)
                              │
                              ▼
                    Domain validators ──► confident+valid+sourced ──► auto-approved
                              └────────► otherwise ──► review queue (bbox highlight UI)
                              │
                    PostgreSQL (documents, pages, extractions, review_tasks, audit_log)
                              │
                    Excel export + accuracy report
```

Details: [docs/architecture.md](docs/architecture.md) ·
Schemas: [docs/schemas.md](docs/schemas.md) ·
Case study: [docs/case-study.md](docs/case-study.md)

Two schemas: `technical_spec` (equipment name/manufacturer/model, spec table
rows with parameter/value/unit, operating limits, notes) and `contract`
(number, fictional parties, subject, total amount in toman, Jalali
start/end/delivery dates, payment installments, late penalty, warranty,
termination clause).

## Quick start

Docker (PostgreSQL + backend + frontend):

```bash
docker compose up --build
# UI:      http://localhost:3000   (also http://localhost:8000/ui/)
# API:     http://localhost:8000/docs
# Health:  http://localhost:8000/api/health
```

Local without Docker (SQLite, mock provider, fully offline):

```bash
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
cd backend && ../.venv/bin/uvicorn app.main:app --port 8000
# open http://localhost:8000/ui/ and upload a sample from ../data/synthetic/
```

Try it: upload `data/synthetic/tech-01/document.pdf` (auto-approved),
`data/eval/contract-13/document.pdf` (installments sum to 90% → review queue
with «جمع اقساط ۹۰٪ است، نه ۱۰۰٪»), or `data/synthetic/tech-02/document.pdf`
(scan-like, no text layer → review; mock OCR invents nothing).

Real provider (optional): set `EXTRACTION_PROVIDER=vision_llm`,
`LLM_API_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL_NAME` (see `.env.example` —
names only, never commit secrets).

## API

| Endpoint | Description |
|---|---|
| `POST /api/documents` | multipart upload → status, doc type, fields with confidence/source, validation errors |
| `GET /api/documents?status=&doc_type=` | document list |
| `GET /api/documents/{id}` | detail + pages/blocks + extraction + audit |
| `GET /api/documents/{id}/pages/{page}/image` | rendered page PNG for review |
| `GET /api/review/queue` | pending review tasks with reasons |
| `POST /api/review/{task_id}/approve` | `{corrected_fields \| null, reviewer_label}`; diff audit-logged |
| `POST /api/review/{task_id}/reject` | `{reason, reviewer_label}` |
| `GET /api/exports/approved.xlsx` | approved docs, one sheet per schema, source-page column |
| `GET /api/reports/accuracy` | latest held-out evaluation report + live counts |
| `GET /api/health` | health + active provider |

## Synthetic data

`scripts/generate_synthetic.py` (seed 42) generates 40 documents under
`data/`: 24 technical specs (2–4 pages, 8–14 spec rows, Persian/English mix,
3 of them Excel) + 16 contracts (3–6 pages, numbered clauses), each with
`ground_truth.json` (exact values + page per field). Deliberate variety:
6 scan-like image-only PDFs (rotation/blur, for the OCR path), 4 technical
docs with incompatible unit / out-of-range value, 4 contracts with
installments ≠ 100% or end date before start. Split: 28 dev/demo +
12 held-out evaluation (7 technical + 5 contract) in `data/eval/`.

## Evaluation results (real measured numbers)

`scripts/run_eval.py` on the 12 held-out synthetic documents
(170 checked fields), mock provider, local machine; full report:
`data/eval/report.json`.

| Metric | Target | Measured |
|---|---|---|
| Contract required-field accuracy | ≥ 0.90 | **1.00** (45/45) |
| Spec-table row accuracy | ≥ 0.85 | **1.00** (74/74) |
| Source-page accuracy | ≥ 0.90 | **1.00** (170/170) |
| Simulated human-correction rate | report | **0.00** |
| Auto-approved without required-field error | ≥ 0.98 | **1.00** (10 auto, 2 review) |
| Planted errors caught (held-out) | 1.00 | **2/2** |
| Latency p50 / p95 per document | report | **≈0.49 s / ≈0.74 s** |
| Cost per document | report | **$0** (mock) |

> **Caveat, honestly:** a deterministic mock extractor reading synthetic
> documents in a known layout measures *contract correctness* of the pipeline
> (parsing, schema, validators, routing, source tracking), **not**
> generalization to real documents, real Persian OCR, or a real LLM. The
> scan-like documents show the intended failure path — no text layer and no
> OCR provider means human review, never invented values. Latency is
> machine-dependent; `data/eval/report.json` holds the exact run.

## Design decisions

- **Mandatory source:** a field without a quotable evidence line is `null`
  and routed to review. Bbox comes from the parsed block containing the
  evidence, not from model-guessed coordinates.
- **Confidence routing:** auto-approve only if overall ≥ 0.90, every required
  field ≥ 0.85, zero validation errors, complete sources.
- **Rendered-page highlight:** backend renders page PNGs; the UI overlays the
  selected field's normalized bbox — no PDF.js dependency.
- **Mock first:** everything (tests, CI, eval) runs offline; the
  OpenAI-compatible vision/LLM provider (extraction + OCR, prompt `v1`, one
  repair retry) is env-gated.

## Scope reductions & limitations

- Frontend is a lightweight single-file RTL static app instead of
  Next.js/TypeScript/Tailwind (same four views, same API contract) so the
  demo runs with no Node toolchain. See `docs/architecture.md`.
- No bundled Tesseract; OCR is a provider interface (vision-LLM when
  configured, empty → review with the mock). No Persian OCR accuracy claim.
- Simple parameter/value/unit spec tables only; complex merged-cell tables,
  CAD drawing geometry, legal interpretation, e-signature, and DMS
  integration are out of scope.
- Optional cited Q&A over approved documents was not built.
- Tables are created on startup; Alembic is wired but ships no migration
  history. SQLite locally, PostgreSQL 16 in Compose.

## Difference from the sibling short-document demo

The sibling demo handles short financial documents (receipts/invoices) from a
messaging channel. This demo handles multi-page engineering/contract
documents with spec tables, contract clauses, per-field page+bbox references,
and specialist review. The schema/review core
(`schemas/common.py`, validators, routing, audit) is kept clean and shareable;
scenarios, schemas, and data are separate.

## Tests & CI

```bash
cd backend && ../.venv/bin/pip install pytest ruff && ../.venv/bin/python -m pytest -q
../.venv/bin/ruff check backend scripts   # from repo root
```

28 tests: validators (both schemas, planted-error messages), routing
threshold boundaries, Persian digit/unit normalization, PDF/Excel parsing
with bbox, scan-like routing, full upload → review → correction → audit →
Excel export cycle, invalid/oversized upload rejection. GitHub Actions runs
ruff, data generation, pytest, the held-out evaluation with report-structure
assertions, and Docker image builds.

## License

MIT — see [LICENSE](LICENSE).
