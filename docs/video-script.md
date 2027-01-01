# Video script (75 seconds, English captions, no voiceover)

Design system: Graphite palette, copper accent for extraction work,
Newsreader/Archivo (demo design system). Seven scenes, synthetic-data
label visible in every scene; no audio, no music.

- **0:00–0:09 — Intro.** Datasheets and contracts, made auditable:
  multi-page PDF / Excel / scanned image in, structured fields out with
  value, unit, confidence and source; every field points back to its
  page. Synthetic documents only, watermarked on every page.
- **0:09–0:20 — Problem.** Specs buried in PDFs: spec tables retyped by
  hand, incompatible units and out-of-range values slipping in,
  contract installments that do not sum to 100%.
- **0:20–0:31 — System.** Model · Data · Backend · Interface: mock
  provider offline with a vision LLM behind env, 40 synthetic
  documents, parser with bounding boxes plus domain validators, RTL
  review UI where clicking a field highlights its exact page region.
- **0:31–0:43 — Flow.** Upload to approved data: spec rows with
  parameter/value/unit, validators check units, ranges and Jalali
  dates, confident and fully sourced documents auto-approve and export
  to Excel. A field without a quotable evidence line is null and goes
  to review.
- **0:43–0:55 — Guardrails.** Planted errors caught: installments
  summing to 90% route to review with a clear Persian message;
  scan-like PDFs without OCR route to review and nothing is invented;
  corrections are audit-logged with before/after diffs.
- **0:55–1:06 — Results.** 12 held-out synthetic documents, 170 checked
  fields, mock provider: contract required-field accuracy 1.00 (45/45),
  spec-table row accuracy 1.00 (74/74), source-page accuracy 1.00.
  Pipeline contract correctness, not real-document or OCR quality.
- **1:06–1:15 — Outro.** Every number traceable to its page; review by
  highlight, export with a source-page column; repository link and
  synthetic-data caveat.
