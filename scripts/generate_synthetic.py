#!/usr/bin/env python3
"""Generate synthetic demo documents with ground truth (fixed seed).

24 technical_spec + 16 contract documents; 28 dev/demo + 12 held-out eval
(7 technical_spec + 5 contract). Includes 6 scan-like image-only PDFs for the
OCR path, 4 technical docs with incompatible unit / out-of-range value and
4 contracts with installments != 100% or end date before start date
(planted validation errors), and 3 Excel spec sheets.
Every page is watermarked "SYNTHETIC DOCUMENT / سند مصنوعی"; all company and
equipment names are fictional. Synthetic demo data only.

Usage: python scripts/generate_synthetic.py [--out data]
"""
from __future__ import annotations

import argparse
import io
import json
import random
import shutil
from pathlib import Path

import pymupdf
from openpyxl import Workbook
from PIL import Image, ImageFilter
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

SEED = 42
FA_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
]
FA_FONT = "NotoNaskhArabic"
_has_fa = False
for _p in FA_FONT_CANDIDATES:
    if Path(_p).exists():
        pdfmetrics.registerFont(TTFont(FA_FONT, _p))
        _has_fa = True
        break


def fa(text: str) -> str:
    """Shape Persian text for ReportLab (presentation forms + bidi order)."""
    if not _has_fa:
        return ""
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display

        return get_display(arabic_reshaper.reshape(text))
    except Exception:
        return text


EQUIPMENT = [
    ("Centrifugal Pump", "SYN-PMP"), ("Air Compressor", "SYN-CMP"),
    ("Industrial Fan", "SYN-FAN"), ("Heat Exchanger", "SYN-HX"),
    ("Electric Motor", "SYN-MTR"), ("Pressure Vessel", "SYN-PV"),
    ("Chiller Unit", "SYN-CHL"), ("Gearbox", "SYN-GBX"),
]
MANUFACTURERS = [
    "Novin Synthetic Industries", "Pars Demo Manufacturing", "Atlas Fictional Equipment Co.",
    "Saman Synthetic Systems", "Rayan Demo Industries", "Kian Fictional Machinery Co.",
]
PARTIES = [
    "Alpha Synthetic Industries Co.", "Beta Demo Engineering Co.", "Gamma Fictional Trading Co.",
    "Delta Synthetic Projects Co.", "Omega Demo Services Co.", "Sigma Fictional Industries Co.",
    "Zeta Synthetic Construction Co.", "Theta Demo Equipment Co.",
]
SUBJECTS = [
    "Supply of synthetic industrial pumps", "Maintenance services for demo equipment",
    "Supply and installation of fictional compressors", "Engineering services for synthetic plant upgrade",
    "Supply of demo heat exchangers", "Inspection services for fictional pressure vessels",
]
# parameter -> (value choices generator, unit)
PARAM_POOL = {
    "power": (lambda r: r.choice([7.5, 11, 15, 22, 30, 45, 55, 75, 90, 110, 160, 250]), "kW"),
    "flow_rate": (lambda r: r.choice([25, 40, 63, 80, 100, 125, 160, 200, 320, 500]), "m3/h"),
    "working_pressure": (lambda r: r.choice([6, 10, 16, 25, 40, 64]), "bar"),
    "operating_temperature": (lambda r: r.choice([60, 80, 100, 120, 150, 180]), "C"),
    "voltage": (lambda r: r.choice([220, 380, 400, 660, 3300, 6600]), "V"),
    "weight": (lambda r: r.choice([120, 250, 480, 750, 1200, 2400, 3800]), "kg"),
    "dimensions": (lambda r: r.choice([800, 1000, 1250, 1600, 2000, 2500]), "mm"),
    "speed": (lambda r: r.choice([960, 1450, 2900, 3550]), "rpm"),
    "efficiency": (lambda r: r.choice([72, 78, 82, 85, 88, 91, 94]), "%"),
    "inlet_diameter": (lambda r: r.choice([50, 80, 100, 150, 200, 250]), "mm"),
    "noise_level": (lambda r: r.choice([68, 72, 75, 79, 83, 86]), "dB"),
    "reference_standard": (lambda r: r.choice(["SYN-STD-101", "SYN-STD-204", "DEMO-STD-77"]), "-"),
}
FA_LABELS = {
    "Equipment Name": "نام تجهیز", "Manufacturer": "سازنده", "Model Code": "کد مدل",
    "Contract Number": "شماره قرارداد", "Party A": "طرف اول", "Party B": "طرف دوم",
    "Subject": "موضوع", "Total Amount": "مبلغ کل", "Start Date": "تاریخ شروع",
    "End Date": "تاریخ پایان", "Delivery Deadline": "مهلت تحویل",
    "Late Penalty": "جریمه تأخیر", "Warranty": "ضمانت", "Termination": "فسخ",
}
FILLER_TECH = [
    "General requirements apply to materials, fabrication and factory acceptance testing.",
    "The supplier shall provide operation and maintenance manuals in Persian and English.",
    "Spare parts for two years of operation are listed in the accompanying synthetic annex.",
    "Surface preparation and painting follow the fictional coating procedure of the purchaser.",
    "All rotating parts are balanced according to the synthetic quality plan referenced herein.",
    "Packing shall protect the equipment against moisture during transport and storage.",
]
FILLER_CONTRACT = [
    "The parties agree to perform their obligations in good faith under this synthetic agreement.",
    "Any notice under this contract shall be delivered in writing to the addresses stated above.",
    "Force majeure events suspend the affected obligations for the duration of the event.",
    "Confidential information exchanged under this contract shall not be disclosed to third parties.",
    "Disputes shall first be resolved through negotiation between the representatives of the parties.",
    "Amendments to this contract are valid only when made in writing and signed by both parties.",
]


class PageBuilder:
    """Collect lines per page while recording the page of every ground-truth field."""

    def __init__(self) -> None:
        self.pages: list[list[tuple[str, str]]] = [[]]  # (text, kind)
        self.field_pages: dict[str, int] = {}

    @property
    def page_no(self) -> int:
        return len(self.pages)

    def add(self, text: str, kind: str = "line", field: str | None = None) -> None:
        self.pages[-1].append((text, kind))
        if field:
            self.field_pages[field] = self.page_no

    def new_page(self) -> None:
        self.pages.append([])


def render_pdf(pages: list[list[tuple[str, str]]], out: Path) -> None:
    c = canvas.Canvas(str(out), pagesize=A4)
    width, height = A4
    total = len(pages)
    for idx, lines in enumerate(pages, start=1):
        # watermark
        c.saveState()
        c.translate(width / 2, height / 2)
        c.rotate(32)
        c.setFillColorRGB(0.88, 0.88, 0.90)
        c.setFont("Helvetica-Bold", 44)
        c.drawCentredString(0, 10, "SYNTHETIC DOCUMENT")
        if _has_fa:
            c.setFont(FA_FONT, 30)
            c.drawCentredString(0, -42, fa("سند مصنوعی"))
        c.restoreState()
        # header banner
        c.setFillColorRGB(0.65, 0.12, 0.12)
        c.setFont("Helvetica-Bold", 10)
        c.drawString(48, height - 36, "SYNTHETIC DEMO DATA - fictional document, not a real company or contract")
        if _has_fa:
            c.setFont(FA_FONT, 11)
            c.drawRightString(width - 48, height - 36, fa("دادهٔ نمایشی مصنوعی"))
        c.setStrokeColorRGB(0.65, 0.12, 0.12)
        c.line(48, height - 44, width - 48, height - 44)
        y = height - 78
        for text, kind in lines:
            if kind == "title":
                c.setFillColorRGB(0.08, 0.08, 0.12)
                c.setFont("Helvetica-Bold", 16)
                c.drawString(48, y, text)
                y -= 30
            elif kind == "heading":
                c.setFillColorRGB(0.08, 0.08, 0.12)
                c.setFont("Helvetica-Bold", 12)
                c.drawString(48, y, text)
                y -= 22
            elif kind == "row":
                c.setFillColorRGB(0.1, 0.1, 0.1)
                c.setFont("Courier", 10.5)
                c.drawString(60, y, text)
                y -= 18
            elif kind == "fa":
                if _has_fa:
                    c.setFillColorRGB(0.25, 0.25, 0.3)
                    c.setFont(FA_FONT, 11)
                    c.drawRightString(width - 48, y, fa(text))
                    y -= 18
            else:
                c.setFillColorRGB(0.1, 0.1, 0.1)
                c.setFont("Helvetica", 10.5)
                # simple wrap for long lines
                words, cur = text.split(), ""
                for w in words:
                    if len(cur) + len(w) > 92:
                        c.drawString(48, y, cur)
                        y -= 16
                        cur = w
                    else:
                        cur = f"{cur} {w}".strip()
                if cur:
                    c.drawString(48, y, cur)
                    y -= 18
            if y < 90:
                break
        c.setFillColorRGB(0.45, 0.45, 0.5)
        c.setFont("Helvetica", 8.5)
        c.drawString(48, 36, f"Synthetic demo data - page {idx} of {total}")
        if _has_fa:
            c.setFont(FA_FONT, 9)
            c.drawRightString(width - 48, 36, fa("سند مصنوعی"))
        c.showPage()
    c.save()


def make_scan_like(pdf_path: Path, rng: random.Random) -> None:
    """Rebuild PDF as image-only pages with mild rotation/noise (OCR path)."""
    images = []
    with pymupdf.open(pdf_path) as doc:
        for page in doc:
            pix = page.get_pixmap(dpi=110)
            img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("L").convert("RGB")
            img = img.rotate(rng.uniform(-1.2, 1.2), expand=False, fillcolor=(245, 245, 240))
            img = img.filter(ImageFilter.GaussianBlur(radius=0.6))
            images.append(img)
    out = pymupdf.open()
    for img in images:
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=68)
        page = out.new_page(width=A4[0], height=A4[1])
        page.insert_image(page.rect, stream=buf.getvalue())
    out.save(pdf_path.with_suffix(".scan.pdf"))
    out.close()
    shutil.move(pdf_path.with_suffix(".scan.pdf"), pdf_path)


def build_tech(index: int, rng: random.Random) -> tuple[PageBuilder, dict, str | None]:
    planted = None
    name, prefix = EQUIPMENT[index % len(EQUIPMENT)]
    model = f"{prefix}-{100 + index * 7}"
    manufacturer = MANUFACTURERS[index % len(MANUFACTURERS)]
    params = ["power", "working_pressure", "voltage"]
    others = [p for p in PARAM_POOL if p not in params]
    rng.shuffle(others)
    params += others[: rng.randint(5, 11)]  # 8..14 rows total
    rows = []
    for p in params:
        gen, unit = PARAM_POOL[p]
        rows.append({"parameter": p, "value": gen(rng), "unit": unit})
    if index in (3, 19):  # planted: incompatible unit for pressure
        for r in rows:
            if r["parameter"] == "working_pressure":
                r["unit"] = "kg"
        planted = "unit_not_allowed:working_pressure=kg"
    elif index == 8:  # planted: out-of-range voltage
        for r in rows:
            if r["parameter"] == "voltage":
                r["value"] = 999999
        planted = "value_out_of_range:voltage=999999V"
    elif index == 14:  # planted: incompatible unit for flow (ensure flow row exists)
        if not any(r["parameter"] == "flow_rate" for r in rows):
            rows.append({"parameter": "flow_rate", "value": 100, "unit": "bar"})
        else:
            for r in rows:
                if r["parameter"] == "flow_rate":
                    r["unit"] = "bar"
        planted = "unit_not_allowed:flow_rate=bar"
    limits = {"min_temperature_c": rng.choice([-20, -10, 0, 5]),
              "max_temperature_c": rng.choice([90, 120, 150, 180]),
              "min_pressure_bar": 0, "max_pressure_bar": rng.choice([16, 25, 40, 64])}
    notes = [f"Synthetic note {index + 1}: verify {name.lower()} alignment before commissioning.",
             "All values in this fictional datasheet are for demonstration only."]

    b = PageBuilder()
    b.add(f"Technical Specification - {name}", "title")
    b.add("مشخصات فنی تجهیز (سند مصنوعی)", "fa")
    b.add(f"Equipment Name: {name}", field="equipment_name")
    b.add(FA_LABELS["Equipment Name"], "fa")
    b.add(f"Manufacturer: {manufacturer}", field="manufacturer_label")
    b.add(f"Model Code: {model}", field="model_code")
    b.add("Specification Table", "heading")
    b.add(f"{'parameter':<24} {'value':>10}  unit", "row")
    half = (len(rows) + 1) // 2
    for i, r in enumerate(rows[:half]):
        b.add(f"{r['parameter']:<24} {r['value']!s:>10}  {r['unit']}", "row", field=f"spec_rows[{i}]")
        r["page"] = b.page_no
    b.new_page()
    b.add("Specification Table (continued)", "heading")
    for i, r in enumerate(rows[half:], start=half):
        b.add(f"{r['parameter']:<24} {r['value']!s:>10}  {r['unit']}", "row", field=f"spec_rows[{i}]")
        r["page"] = b.page_no
    b.add("Operating Limits", "heading")
    b.add(f"Min Temperature: {limits['min_temperature_c']} C", field="operating_limits.min_temperature_c")
    b.add(f"Max Temperature: {limits['max_temperature_c']} C", field="operating_limits.max_temperature_c")
    b.add(f"Min Pressure: {limits['min_pressure_bar']} bar", field="operating_limits.min_pressure_bar")
    b.add(f"Max Pressure: {limits['max_pressure_bar']} bar", field="operating_limits.max_pressure_bar")
    for n in notes:
        b.add(f"Note: {n}")
    total_pages = rng.randint(2, 4)
    while len(b.pages) < total_pages:
        b.new_page()
        b.add("General Requirements", "heading")
        for line in rng.sample(FILLER_TECH, 4):
            b.add(line)
    gt_fields = {
        "equipment_name": {"value": name, "unit": None, "page": b.field_pages["equipment_name"]},
        "manufacturer_label": {"value": manufacturer, "unit": None, "page": b.field_pages["manufacturer_label"]},
        "model_code": {"value": model, "unit": None, "page": b.field_pages["model_code"]},
        "spec_rows": rows,
        "operating_limits": {k: {"value": v, "unit": "C" if "temperature" in k else "bar",
                                 "page": b.field_pages[f"operating_limits.{k}"]}
                             for k, v in limits.items()},
        "notes": [{"value": n, "page": 2} for n in notes],
    }
    return b, gt_fields, planted


def _jalali_add_months(y: int, m: int, months: int) -> tuple[int, int]:
    total = (y * 12 + (m - 1)) + months
    return total // 12, total % 12 + 1


def build_contract(index: int, rng: random.Random) -> tuple[PageBuilder, dict, str | None]:
    planted = None
    number = f"SYN-C-{1001 + index}"
    party_a, party_b = rng.sample(PARTIES, 2)
    subject = SUBJECTS[index % len(SUBJECTS)]
    amount = rng.choice([850_000_000, 1_250_000_000, 2_400_000_000, 4_800_000_000, 9_600_000_000, 15_000_000_000])
    sy, sm, sd = 1404, rng.randint(1, 12), rng.randint(1, 28)
    ey, em = _jalali_add_months(sy, sm, rng.choice([12, 18, 24]))
    ed = sd
    dy, dm = _jalali_add_months(sy, sm, rng.choice([3, 6, 9]))
    start = f"{sy:04d}/{sm:02d}/{sd:02d}"
    end = f"{ey:04d}/{em:02d}/{ed:02d}"
    delivery = f"{dy:04d}/{dm:02d}/{sd:02d}"
    splits = rng.choice([[(30, "advance payment"), (40, "on delivery"), (30, "final acceptance")],
                         [(20, "advance payment"), (50, "on delivery"), (30, "final acceptance")],
                         [(50, "advance payment"), (50, "final acceptance")],
                         [(25, "advance payment"), (25, "on delivery"), (25, "installation"), (25, "final acceptance")]])
    if index in (2, 12):
        splits = [(30, "advance payment"), (30, "on delivery"), (30, "final acceptance")]  # sums to 90
        planted = "installments_not_100:sum=90"
    elif index == 8:
        splits = [(40, "advance payment"), (40, "on delivery"), (30, "final acceptance")]  # sums to 110
        planted = "installments_not_100:sum=110"
    elif index == 4:
        end, start = start, end  # end before start
        planted = "end_before_start"
    penalty = rng.choice([0.05, 0.1, 0.15, 0.2, 0.5])
    warranty = rng.choice([6, 12, 18, 24, 36])
    termination = "Either party may terminate with 30 days written notice (Clause 9)."

    b = PageBuilder()
    b.add("Synthetic Contract - Purchase / Services", "title")
    b.add("قرارداد مصنوعی خرید و خدمات", "fa")
    b.add(f"Contract Number: {number}", field="contract_number")
    b.add(f"Party A: {party_a}", field="party_a_name")
    b.add(FA_LABELS["Party A"], "fa")
    b.add(f"Party B: {party_b}", field="party_b_name")
    b.add(f"Subject: {subject}", field="subject")
    b.add(f"Total Amount: {amount:,} Toman", field="total_amount_toman")
    b.add("Currency: toman", field="currency")
    b.add("Clause 1 - General provisions of this fictional agreement are stated in this document.")
    b.new_page()
    b.add("Dates and Payment Terms", "heading")
    b.add(f"Start Date (Jalali): {start}", field="start_date_jalali")
    b.add(f"End Date (Jalali): {end}", field="end_date_jalali")
    b.add(f"Delivery Deadline (Jalali): {delivery}", field="delivery_deadline_jalali")
    b.add("Payment Terms", "heading")
    terms = []
    for i, (pct, trigger) in enumerate(splits):
        b.add(f"Installment: {pct}% | {trigger}", field=f"payment_terms[{i}]")
        terms.append({"percent": pct, "trigger": trigger, "page": b.page_no})
    b.add(f"Late Penalty: {penalty}% per day", field="late_penalty_percent_per_day")
    b.add(f"Warranty: {warranty} months", field="warranty_months")
    b.new_page()
    b.add("Termination and Final Clauses", "heading")
    b.add(f"Termination: {termination}", field="termination_clause_summary")
    for line in rng.sample(FILLER_CONTRACT, 3):
        b.add(line)
    total_pages = rng.randint(3, 6)
    while len(b.pages) < total_pages:
        b.new_page()
        b.add(f"Clause {len(b.pages) + 2} - Additional Provisions", "heading")
        for line in rng.sample(FILLER_CONTRACT, 4):
            b.add(line)
    gt_fields = {
        "contract_number": {"value": number, "unit": None, "page": b.field_pages["contract_number"]},
        "party_a_name": {"value": party_a, "unit": None, "page": b.field_pages["party_a_name"]},
        "party_b_name": {"value": party_b, "unit": None, "page": b.field_pages["party_b_name"]},
        "subject": {"value": subject, "unit": None, "page": b.field_pages["subject"]},
        "total_amount_toman": {"value": amount, "unit": "toman", "page": b.field_pages["total_amount_toman"]},
        "currency": {"value": "toman", "unit": None, "page": b.field_pages["currency"]},
        "start_date_jalali": {"value": start, "unit": None, "page": b.field_pages["start_date_jalali"]},
        "end_date_jalali": {"value": end, "unit": None, "page": b.field_pages["end_date_jalali"]},
        "delivery_deadline_jalali": {"value": delivery, "unit": None,
                                     "page": b.field_pages["delivery_deadline_jalali"]},
        "payment_terms": terms,
        "late_penalty_percent_per_day": {"value": penalty, "unit": "%/day",
                                         "page": b.field_pages["late_penalty_percent_per_day"]},
        "warranty_months": {"value": warranty, "unit": "months", "page": b.field_pages["warranty_months"]},
        "termination_clause_summary": {"value": termination, "unit": None,
                                       "page": b.field_pages["termination_clause_summary"]},
    }
    return b, gt_fields, planted


def write_excel_tech(builder: PageBuilder, gt_fields: dict, out: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "technical_spec"
    ws.append(["SYNTHETIC DEMO DATA - fictional equipment specification"])
    ws.append(["Technical Specification"])
    ws.append(["Equipment Name", gt_fields["equipment_name"]["value"]])
    ws.append(["Manufacturer", gt_fields["manufacturer_label"]["value"]])
    ws.append(["Model Code", gt_fields["model_code"]["value"]])
    ws.append(["Specification Table"])
    ws.append(["parameter", "value", "unit"])
    for r in gt_fields["spec_rows"]:
        ws.append([r["parameter"], r["value"], r["unit"]])
        r["page"] = 1
    ws.append(["Operating Limits"])
    labels = {"min_temperature_c": "Min Temperature", "max_temperature_c": "Max Temperature",
              "min_pressure_bar": "Min Pressure", "max_pressure_bar": "Max Pressure"}
    for k, label in labels.items():
        ws.append([label, gt_fields["operating_limits"][k]["value"], gt_fields["operating_limits"][k]["unit"]])
        gt_fields["operating_limits"][k]["page"] = 1
    for n in gt_fields["notes"]:
        ws.append(["Note", n["value"]])
        n["page"] = 1
    for k in ("equipment_name", "manufacturer_label", "model_code"):
        gt_fields[k]["page"] = 1
    wb.save(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data")
    args = ap.parse_args()
    root = Path(args.out)
    rng = random.Random(SEED)
    scan_tech, xlsx_tech, scan_contract = {1, 5, 9, 13}, {2, 7, 11}, {1, 6}
    manifest = []
    for i in range(24):
        split = "eval" if i >= 17 else "dev"  # 7 held-out technical_spec
        doc_id = f"tech-{i + 1:02d}"
        builder, gt, planted = build_tech(i, rng)
        folder = root / ("eval" if split == "eval" else "synthetic") / doc_id
        folder.mkdir(parents=True, exist_ok=True)
        if i in xlsx_tech:
            file_name = "document.xlsx"
            write_excel_tech(builder, gt, folder / file_name)
            page_count = 1
        else:
            file_name = "document.pdf"
            render_pdf(builder.pages, folder / file_name)
            page_count = len(builder.pages)
            if i in scan_tech:
                make_scan_like(folder / file_name, rng)
        record = {"doc_id": doc_id, "doc_type": "technical_spec", "split": split,
                  "file": str(folder / file_name), "page_count": page_count,
                  "scan_like": i in scan_tech, "planted_error": planted, "fields": gt,
                  "synthetic": True}
        (folder / "ground_truth.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest.append({k: record[k] for k in ("doc_id", "doc_type", "split", "file", "page_count",
                                               "scan_like", "planted_error", "synthetic")})
    for i in range(16):
        split = "eval" if i >= 11 else "dev"  # 5 held-out contracts
        doc_id = f"contract-{i + 1:02d}"
        builder, gt, planted = build_contract(i, rng)
        folder = root / ("eval" if split == "eval" else "synthetic") / doc_id
        folder.mkdir(parents=True, exist_ok=True)
        file_name = "document.pdf"
        render_pdf(builder.pages, folder / file_name)
        if i in scan_contract:
            make_scan_like(folder / file_name, rng)
        record = {"doc_id": doc_id, "doc_type": "contract", "split": split,
                  "file": str(folder / file_name), "page_count": len(builder.pages),
                  "scan_like": i in scan_contract, "planted_error": planted, "fields": gt,
                  "synthetic": True}
        (folder / "ground_truth.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest.append({k: record[k] for k in ("doc_id", "doc_type", "split", "file", "page_count",
                                               "scan_like", "planted_error", "synthetic")})
    (root / "synthetic").mkdir(parents=True, exist_ok=True)
    (root / "synthetic" / "manifest.json").write_text(
        json.dumps({"seed": SEED, "synthetic": True, "documents": manifest}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    dev = sum(1 for m in manifest if m["split"] == "dev")
    ev = sum(1 for m in manifest if m["split"] == "eval")
    print(f"generated {len(manifest)} synthetic documents: {dev} dev, {ev} eval; "
          f"scan-like={sum(m['scan_like'] for m in manifest)}, "
          f"planted={sum(1 for m in manifest if m['planted_error'])}")


if __name__ == "__main__":
    main()
