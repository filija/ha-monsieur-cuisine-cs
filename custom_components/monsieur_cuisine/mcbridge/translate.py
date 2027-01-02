"""A catalogue recipe plus translated texts -> an own recipe.

The translator (a language model) supplies words only. Amounts, times,
temperatures, speeds and weights are copied from the source by code, so a
translation can not change what the machine does.
"""
from __future__ import annotations

import copy
import json
import re
import unicodedata
from collections import Counter
from typing import Any

from .authoring import PROGRAMS, STATUS_DRAFT, apply_fields, new_payload, recipe_details

_NUTRIENTS = {"calories": "calories", "protein": "protein", "carbohydrate": "carbohydrate", "fat": "fat"}
_SETTINGS = ("temperature", "speed", "time", "weight")
_MAX = {"temperature": 130, "speed": 10}


def pick_size(source: dict[str, Any], servings: int | None) -> dict[str, Any]:
    sizes = source.get("servingSizes") or []
    if not sizes:
        raise ValueError("The source recipe has no steps")
    if servings is None:
        return next((s for s in sizes if s.get("isDefault")), sizes[0])
    for size in sizes:
        if size.get("amount") == servings:
            return size
    raise ValueError(f"The source recipe has no size for {servings} servings, "
                     f"only {[s.get('amount') for s in sizes]}")


def source_view(source: dict[str, Any], servings: int | None = None) -> dict[str, Any]:
    """What the translator gets: one size, with numbered ingredients and steps."""
    size = pick_size(source, servings)
    view = recipe_details({**source, "servingSizes": [size]})
    chosen = view.pop("serving_sizes")[0]
    for key in ("ingredients", "steps"):
        chosen[key] = [{"n": n, **item} for n, item in enumerate(chosen[key], 1)]
    return {**view, **chosen, "available_servings": [s.get("amount") for s in source["servingSizes"]]}


def _machine(step: dict[str, Any], index: int, notes: list[str]) -> dict[str, Any] | None:
    """The write format of a catalogue step's setting, or None if it must stay manual."""
    device = step.get("deviceSetting") or step.get("mode")
    if not device:
        return None
    program = device.get("mode") or device.get("type")
    settings = device.get("settings") or device.get("deviceSettings") or []
    if program not in PROGRAMS or len(settings) != 1:
        notes.append(f"Step {index}: program {program} with {len(settings)} settings can not be copied, "
                     "the step has no machine setting. Set it by hand on the machine.")
        return None
    given = settings[0]
    out = {key: given[key] for key in _SETTINGS if given.get(key)}
    for key, top in _MAX.items():
        if out.get(key, 0) > top:
            notes.append(f"Step {index}: {key} {out[key]} is above {top}, "
                         "the step has no machine setting. Set it by hand on the machine.")
            return None
    if not out:
        notes.append(f"Step {index}: program {program} has no values, the step has no machine setting.")
        return None
    out["order"] = 0
    if program == "customized":
        reverse = bool(device.get("reverse")) or given.get("clockwise") is False
        out = {"temperature": 0, "speed": 0, "time": 0, **out, "clockwise": not reverse}
    return {"type": program, "modeSetting": None, "deviceSettings": [out]}


def _numbers(text: str) -> Counter[str]:
    return Counter(n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)?", text or ""))


def _check_script(source: dict[str, Any], texts: dict[str, Any], locale: str) -> None:
    """A model now and then slips a Chinese or Cyrillic letter into a word."""
    if locale[:2] in ("bg", "el", "sr"):
        return
    known = set(json.dumps(source, ensure_ascii=False))
    for word in json.dumps(texts, ensure_ascii=False).split():
        if any(c.isalpha() and c not in known and not unicodedata.name(c, "").startswith(("LATIN", "MICRO", "MASCULINE", "FEMININE"))
               for c in word):
            raise ValueError(f"Foreign letters in the translation: {word.strip(chr(34) + ',')}")


def translated_payload(source: dict[str, Any], texts: dict[str, Any], locale: str) -> tuple[dict[str, Any], list[str]]:
    """(write payload of a new draft, notes to show the user)."""
    size = pick_size(source, texts.get("servings"))
    view = recipe_details({**source, "servingSizes": [size]})["serving_sizes"][0]
    steps, ingredients = size.get("steps") or [], view["ingredients"]
    for name, have, want in (("ingredients", texts["ingredients"], ingredients), ("steps", texts["steps"], steps)):
        if len(have) != len(want):
            raise ValueError(f"The source has {len(want)} {name}, the translation {len(have)}. "
                             "Translate every one, in order.")
    _check_script(source, texts, locale)
    notes: list[str] = []

    fields: dict[str, Any] = {k: texts[k] for k in ("title", "description", "category_ids", "complexity_id") if k in texts}
    fields["servings"] = size.get("amount") or 1
    for key, names in (("preparation_minutes", ("preparationTime", "preparationDuration")),
                       ("ready_minutes", ("readyInTime", "duration"))):
        value = next((v for v in (*(size.get(n) for n in names), *(source.get(n) for n in names))
                      if isinstance(v, int) and v > 0), None)
        if value:
            fields[key] = value
        else:
            notes.append(f"The source gives no {key}, 1 minute is entered.")
    for n in source.get("nutrients") or []:
        # The catalogue writes "Calories", own recipes "calories".
        key = str(n.get("name") or "").lower()
        if key in _NUTRIENTS and isinstance(n.get("amount"), (int, float)):
            fields[key] = round(n["amount"])

    fields["ingredients"] = []
    for original, text in zip(ingredients, texts["ingredients"]):
        item = {"name": text["name"], "amount": original.get("amount") or ""}
        if original.get("unit"):
            if not text.get("unit"):
                raise ValueError(f"Ingredient {original['name']}: translate its unit {original['unit']}")
            item["unit"] = text["unit"]
        elif text.get("unit"):
            raise ValueError(f"Ingredient {original['name']} has no unit in the source")
        if text.get("group"):
            item["group"] = text["group"]
        fields["ingredients"].append(item)

    payload = apply_fields(new_payload({}, locale), fields, locale)
    out: list[dict[str, Any]] = []
    for index, (original, text) in enumerate(zip(steps, texts["steps"]), 1):
        parts = [*text.get("before", []), text["text"]]
        was, now = _numbers(original.get("description")), _numbers(" ".join(parts))
        if was != now:
            notes.append(f"Step {index}: numbers differ from the source "
                         f"(missing {sorted((was - now).elements())}, new {sorted((now - was).elements())}).")
        for part in text.get("before", []):
            out.append({"title": text["title"], "description": part, "ingredients": []})
        step = {"title": text["title"], "description": text["text"], "ingredients": []}
        if mode := _machine(original, index, notes):
            step["mode"] = mode
        out.append(step)
    payload["servingSizes"][0]["steps"] = out
    payload["status"] = STATUS_DRAFT
    return copy.deepcopy(payload), notes


def preview(payload: dict[str, Any]) -> dict[str, Any]:
    """The draft as it would be stored, readable."""
    view = recipe_details(payload)
    return {"title": payload["title"], "description": payload.get("description"), **view["serving_sizes"][0]}
