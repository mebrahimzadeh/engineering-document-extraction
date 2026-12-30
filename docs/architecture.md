# Architecture

> Synthetic demo data only — watermarked fictional documents, no real
> contracts, companies, or equipment datasheets.

```mermaid
flowchart LR
    A[Review UI<br/>lightweight RTL static app] -->|POST /api/documents| B[FastAPI backend]
    B --> C[Parser<br/>PyMuPDF blocks / openpyxl / OCR]
    C --> D[Blocks with page + bbox<br/>+ rendered page PNGs]
    D --> E[Structured extraction<br/>MockProvider offline or<br/>OpenAI-compatible vision/LLM]
    E --> F[Domain validators<br/>units, ranges, Jalali dates, installments]
    F -->|confident + valid + sourced| G[Auto-approved]
    F -->|low confidence / invalid / no source| H[Review queue]
    H --> I[Review UI<br/>page image + bbox highlight<br/>editable fields]
    I -->|correct / approve / reject| B
    B --> J[(PostgreSQL<br/>documents, document_pages,<br/>extractions, review_tasks, audit_log)]
    B --> K[Excel export + accuracy report]
```

## Key design decisions

1. **Source is mandatory.** Every field carries
   `{value, unit, confidence, source{page, evidence_text, bbox}}`. The bbox
   comes from the parsed text block containing the evidence line, not from the
   model — model-guessed coordinates are unreliable, block coordinates are
   exact. If evidence cannot be matched to a block, the field has no complete
   source and goes to review (`missing_source`).
2. **Confidence routing, not blind automation.** Auto-approval only when
   overall ≥ 0.90, every required field ≥ 0.85, no validation errors, and
   complete sources. Planted errors (installments ≠ 100%, end date before
   start, incompatible units) therefore always reach a human with a clear
   Persian message.
3. **Mock first, real provider behind env.** `MockProvider` is a deterministic
   rule-based extractor over parsed blocks so the whole pipeline, tests, and
   evaluation run offline. `EXTRACTION_PROVIDER=vision_llm` switches to an
   OpenAI-compatible chat/vision endpoint (extraction prompt `PROMPT_VERSION
   = "v1"`, one schema-repair retry, raw output stored on failure) and uses
   the same provider for OCR of scan-like pages. With the mock, scan-like
   pages have no text layer and honestly route to review as
   `unknown_doc_type` instead of fabricating values.
4. **Page rendering for review.** The backend renders each PDF page to PNG
   (PyMuPDF); the UI overlays the selected field's normalized bbox. Excel
   uploads get a synthesized sheet preview image with row-level bboxes.
5. **Audit everything.** Upload/extraction, approval (with field-level
   before/after diff), and rejection are written to `audit_log`; exports only
   include `approved`/`auto_approved` documents and carry source page +
   reviewer/auto marker.
6. **Shareable core.** `backend/app/schemas/common.py` (field shape),
   `services/validators.py`, `services/routing.py`, and `services/audit.py`
   are scenario-independent and intended to be shared with the sibling
   short-financial-document demo; schemas, data, and UI copy stay separate.

## Scope reductions vs. the original spec (transparent)

- **Frontend:** the spec sketched Next.js 14 + TypeScript + Tailwind. This
  build ships a lightweight single-file RTL static review UI
  (`frontend/index.html`, served by the backend at `/ui/` and as its own
  compose service on port 3000) with the same four views (upload/list,
  review queue, review detail with bbox highlight, reports). This keeps the
  demo runnable with zero Node toolchain; the API contract is unchanged, so a
  Next.js frontend can replace it without backend changes.
- **Database:** PostgreSQL 16 in Docker Compose; SQLite by default for local
  runs/tests. Tables are created on startup; Alembic is wired
  (`backend/alembic/`) for schema evolution but no migration history is
  shipped for this demo.
- **OCR:** no bundled Tesseract. OCR is a provider interface: vision-LLM when
  configured, empty (→ human review) with the mock. Persian OCR quality on
  real scans is therefore not claimed.
- **Optional cited Q&A over approved documents:** not built; acceptance
  criteria for extraction/review came first.
- Spec tables are simple single-column parameter/value/unit tables; complex
  multi-page merged-cell tables and CAD drawing geometry are out of scope.

## Security / privacy notes

- Synthetic documents only, watermarked on every page.
- Uploads stored under UUID names; type/size/page-count limits
  (pdf/xlsx/png/jpg, 20 MB, 30 pages by default); page-image serving checks
  the resolved path stays under the storage directory.
- Full document text is never logged — only id/type/status/confidence/latency.
- Secrets come only from environment variables; `.env.example` lists names.
