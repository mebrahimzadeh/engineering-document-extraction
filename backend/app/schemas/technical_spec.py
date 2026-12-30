"""technical_spec schema: equipment technical specification (synthetic demo data)."""
from __future__ import annotations

SCHEMA_NAME = "technical_spec"
SCHEMA_VERSION = "1.0"

# Scalar FieldValue fields; spec_rows / notes are lists, operating_limits is a dict of FieldValue.
SCALAR_FIELDS = ["equipment_name", "manufacturer_label", "model_code"]
REQUIRED_FIELDS = ["equipment_name", "model_code"]  # + spec_rows non-empty
OPERATING_LIMIT_FIELDS = ["min_temperature_c", "max_temperature_c", "min_pressure_bar", "max_pressure_bar"]

# parameter -> (allowed units, (min, max) in canonical unit, canonical unit, {unit: factor to canonical})
PARAMETER_RULES: dict[str, dict] = {
    "power": {"units": ["kW", "W", "hp"], "range": (0.01, 100000), "canonical": "kW",
              "factors": {"kW": 1.0, "W": 0.001, "hp": 0.7457}},
    "flow_rate": {"units": ["m3/h", "L/min", "L/s"], "range": (0.001, 1000000), "canonical": "m3/h",
                  "factors": {"m3/h": 1.0, "L/min": 0.06, "L/s": 3.6}},
    "working_pressure": {"units": ["bar", "MPa", "kPa"], "range": (0.01, 1000), "canonical": "bar",
                         "factors": {"bar": 1.0, "MPa": 10.0, "kPa": 0.01}},
    "operating_temperature": {"units": ["C", "°C"], "range": (-100, 1200), "canonical": "C",
                              "factors": {"C": 1.0, "°C": 1.0}},
    "voltage": {"units": ["V", "kV"], "range": (1, 100000), "canonical": "V",
                "factors": {"V": 1.0, "kV": 1000.0}},
    "weight": {"units": ["kg", "t"], "range": (0.01, 1000000), "canonical": "kg",
               "factors": {"kg": 1.0, "t": 1000.0}},
    "dimensions": {"units": ["mm", "cm", "m"], "range": (1, 100000), "canonical": "mm",
                   "factors": {"mm": 1.0, "cm": 10.0, "m": 1000.0}},
    "speed": {"units": ["rpm"], "range": (1, 200000), "canonical": "rpm", "factors": {"rpm": 1.0}},
    "efficiency": {"units": ["%"], "range": (0.1, 100), "canonical": "%", "factors": {"%": 1.0}},
    "inlet_diameter": {"units": ["mm", "inch"], "range": (1, 10000), "canonical": "mm",
                       "factors": {"mm": 1.0, "inch": 25.4}},
    "noise_level": {"units": ["dB"], "range": (0, 200), "canonical": "dB", "factors": {"dB": 1.0}},
    "reference_standard": {"units": ["-", ""], "range": None, "canonical": "-", "factors": {"-": 1.0, "": 1.0}},
}

PARAMETER_LABELS_FA = {
    "power": "توان", "flow_rate": "دبی", "working_pressure": "فشار کاری",
    "operating_temperature": "دمای کاری", "voltage": "ولتاژ", "weight": "وزن",
    "dimensions": "ابعاد", "speed": "سرعت", "efficiency": "بازده",
    "inlet_diameter": "قطر ورودی", "noise_level": "سطح صدا",
    "reference_standard": "استاندارد مرجع",
}
