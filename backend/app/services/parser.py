"""Document parser: PDF text blocks with page+bbox (PyMuPDF), Excel tables (openpyxl),
image/scan via OCR provider. Renders page PNGs for the review UI.
Synthetic demo data only.
"""
from __future__ import annotations

import io
from pathlib import Path

import pymupdf
from openpyxl import load_workbook
from PIL import Image


def _norm_bbox(rect, width: float, height: float) -> list[float]:
    return [round(rect[0] / width, 4), round(rect[1] / height, 4),
            round(rect[2] / width, 4), round(rect[3] / height, 4)]


def parse_pdf(path: Path, image_dir: Path) -> list[dict]:
    """Return pages: [{page_number, image_path, extracted_text, blocks:[{text,bbox,page}]}]"""
    image_dir.mkdir(parents=True, exist_ok=True)
    pages = []
    with pymupdf.open(path) as doc:
        for i, page in enumerate(doc, start=1):
            width, height = page.rect.width, page.rect.height
            blocks = []
            # line-level blocks keep evidence bbox tight for highlight
            data = page.get_text("dict")
            for block in data.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    text = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
                    if text:
                        blocks.append({"text": text, "page": i,
                                       "bbox": _norm_bbox(line["bbox"], width, height)})
            pix = page.get_pixmap(dpi=150)
            img_path = image_dir / f"page-{i}.png"
            pix.save(img_path)
            pages.append({
                "page_number": i,
                "image_path": str(img_path),
                "extracted_text": "\n".join(b["text"] for b in blocks),
                "blocks": blocks,
                "has_text_layer": bool(blocks),
            })
    return pages


def parse_excel(path: Path, image_dir: Path) -> list[dict]:
    """Excel spec sheet -> one logical page; bbox synthesized from row position."""
    image_dir.mkdir(parents=True, exist_ok=True)
    wb = load_workbook(path, data_only=True, read_only=True)
    blocks = []
    row_idx = 0
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            cells = [str(c).strip() for c in row if c is not None and str(c).strip() != ""]
            if not cells:
                continue
            row_idx += 1
            text = " | ".join(cells)
            y0 = min(0.95, 0.05 + row_idx * 0.03)
            blocks.append({"text": text, "page": 1, "bbox": [0.05, round(y0, 4), 0.95, round(y0 + 0.025, 4)]})
    img_path = image_dir / "page-1.png"
    _render_text_image([b["text"] for b in blocks], img_path)
    return [{"page_number": 1, "image_path": str(img_path),
             "extracted_text": "\n".join(b["text"] for b in blocks),
             "blocks": blocks, "has_text_layer": bool(blocks)}]


def parse_image(path: Path, image_dir: Path) -> list[dict]:
    """Scanned image: no text layer; OCR provider fills blocks later (mock = none)."""
    image_dir.mkdir(parents=True, exist_ok=True)
    img_path = image_dir / "page-1.png"
    with Image.open(path) as im:
        im.convert("RGB").save(img_path)
    return [{"page_number": 1, "image_path": str(img_path), "extracted_text": "",
             "blocks": [], "has_text_layer": False}]


def _render_text_image(lines: list[str], out: Path) -> None:
    from PIL import ImageDraw

    img = Image.new("RGB", (1240, max(400, 60 + len(lines) * 28)), "white")
    draw = ImageDraw.Draw(img)
    draw.text((40, 20), "SYNTHETIC DEMO DATA - Excel sheet preview", fill=(150, 30, 30))
    for i, line in enumerate(lines[:60]):
        draw.text((40, 60 + i * 28), line[:110], fill=(20, 20, 20))
    img.save(out)


def parse_document(path: Path, suffix: str, image_dir: Path) -> list[dict]:
    if suffix == ".pdf":
        return parse_pdf(path, image_dir)
    if suffix in (".xlsx", ".xls"):
        return parse_excel(path, image_dir)
    if suffix in (".png", ".jpg", ".jpeg"):
        return parse_image(path, image_dir)
    raise ValueError(f"unsupported file type: {suffix}")


def detect_doc_type(pages: list[dict]) -> str:
    text = "\n".join(p["extracted_text"] for p in pages).lower()
    contract_hits = sum(k in text for k in ["contract number", "party a", "payment terms", "installment"])
    tech_hits = sum(k in text for k in ["equipment name", "model code", "technical specification", "specification table"])
    if contract_hits >= 2 and contract_hits >= tech_hits:
        return "contract"
    if tech_hits >= 2:
        return "technical_spec"
    if contract_hits > tech_hits and contract_hits >= 1:
        return "contract"
    if tech_hits >= 1:
        return "technical_spec"
    return "unknown"


def image_bytes(path: str) -> bytes:
    return Path(path).read_bytes() if path and Path(path).exists() else io.BytesIO().getvalue()
