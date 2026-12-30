"""Czech units and word forms for the recipe editor.

The editor offers fixed unit texts only, so "2 lžíce" and "5 lžic" are two
different units, and there is no ml, l, dl or kg.
"""
from __future__ import annotations

import re

# (one, two to four, five and more / fractions)
_FORMS = {
    "lžíce": ("lžíce", "lžíce", "lžic"),
    "lžička": ("lžička", "lžičky", "lžiček"),
    "špetka": ("špetka", "špetky", "špetek"),
}
_ALIASES = {
    "lžíce": "lžíce", "lžic": "lžíce", "lžíci": "lžíce", "pl": "lžíce", "polévková lžíce": "lžíce",
    "polévkové lžíce": "lžíce", "polévkových lžic": "lžíce",
    "lžička": "lžička", "lžičky": "lžička", "lžiček": "lžička", "lžičku": "lžička", "čl": "lžička",
    "čajová lžička": "lžička", "čajové lžičky": "lžička", "čajových lžiček": "lžička",
    "špetka": "špetka", "špetky": "špetka", "špetek": "špetka", "špetku": "špetka",
}
_TO_GRAMS = {"g": 1, "gram": 1, "gramy": 1, "gramů": 1, "dkg": 10, "dag": 10, "deka": 10, "kg": 1000}
_TO_ML = {"ml": 1, "cl": 10, "dl": 100, "l": 1000, "litr": 1000, "litru": 1000, "litry": 1000, "litrů": 1000}
_WATER = re.compile(r"\b(?:voda|vody|vodu)\b", re.IGNORECASE)


def number(text: str) -> float | None:
    """The value of "250", "1,5" or "1/2"; None for ranges and words."""
    text = text.strip().replace(",", ".")
    if match := re.fullmatch(r"(?:(\d+)\s+)?(\d+)/([1-9]\d*)", text):
        whole, top, bottom = match.groups()
        return int(whole or 0) + int(top) / int(bottom)
    return float(text) if re.fullmatch(r"\d+(?:\.\d+)?", text) else None


def _text(value: float) -> str:
    return f"{value:.10g}"


def plural(value: float | None, forms: tuple[str, str, str]) -> str:
    if value == 1:
        return forms[0]
    return forms[1] if value in (2, 3, 4) else forms[2]


def normalize(amount: str, unit: str, name: str) -> tuple[str, str, str]:
    """(amount, unit, name) in the editor's terms; unknown units stay as they are."""
    key, value = unit.strip().lower().rstrip("."), number(amount)
    if key in _TO_GRAMS:
        if key in ("g", "gram", "gramy", "gramů"):
            return amount, "g", name
        if value is not None:
            return _text(value * _TO_GRAMS[key]), "g", name
    if key in _TO_ML and value is not None:
        # Only water weighs its volume; everything else keeps the volume.
        return _text(value * _TO_ML[key]), "g" if _WATER.search(name) else "ml", name
    if key in _ALIASES:
        forms = _FORMS[_ALIASES[key]]
        # Fractions take the singular genitive, which the editor has only as "lžíce"/"lžičky".
        if value is not None and value != int(value):
            return amount, forms[1], name
        return amount, plural(value, forms) if value is not None else forms[0], name
    return amount, unit, name


def servings_unit(amount: int) -> str:
    return "porce" if amount in (1, 2, 3, 4) else "porcí"
