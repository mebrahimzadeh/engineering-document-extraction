"""Number/unit/date normalization (Persian digits included). Synthetic demo data only."""
from __future__ import annotations

import re

_FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize_digits(text: str) -> str:
    return str(text).translate(_FA_DIGITS)


def parse_number(value) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = normalize_digits(str(value)).replace(",", "").replace("٬", "").replace("٫", ".").strip()
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    return float(m.group()) if m else None


def normalize_unit(unit: str | None) -> str:
    if not unit:
        return ""
    u = str(unit).strip()
    aliases = {
        "بار": "bar", "مگاپاسکال": "MPa", "کیلوپاسکال": "kPa", "کیلووات": "kW",
        "وات": "W", "ولت": "V", "کیلوگرم": "kg", "مترمکعب بر ساعت": "m3/h",
        "m³/h": "m3/h", "degC": "C", "℃": "C", "درصد": "%", "percent": "%",
    }
    return aliases.get(u, u)


def parse_jalali(value) -> tuple[int, int, int] | None:
    if not value:
        return None
    s = normalize_digits(str(value)).strip()
    m = re.search(r"(\d{4})[/-](\d{1,2})[/-](\d{1,2})", s)
    if not m:
        return None
    y, mo, d = (int(x) for x in m.groups())
    if not (1300 <= y <= 1500 and 1 <= mo <= 12 and 1 <= d <= 31):
        return None
    return (y, mo, d)


def format_jalali(t: tuple[int, int, int]) -> str:
    return f"{t[0]:04d}/{t[1]:02d}/{t[2]:02d}"
