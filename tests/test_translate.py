"""Translating catalogue recipes and Czech units."""
import copy
import sys
from pathlib import Path

import pytest

sys.path.append(str(Path(__file__).resolve().parents[1] / "custom_components" / "monsieur_cuisine"))

from mcbridge import czech  # noqa: E402
from mcbridge.authoring import new_payload  # noqa: E402
from mcbridge.translate import preview, source_view, translated_payload  # noqa: E402

STEPS = [
    {"name": "Zwiebel", "description": "Zwiebel zugeben, 5 Sek. zerkleinern.", "deviceSetting": {
        "mode": "customized", "settings": [{"speed": 6, "time": 5}]}},
    {"name": "Kochen", "description": "500 ml Wasser zugeben, kochen.", "deviceSetting": {
        "mode": "customized", "reverse": True, "settings": [{"speed": 1, "time": 900, "temperature": 100}]}},
    {"name": "Servieren", "description": "Heiß servieren."},
]
SOURCE = {
    "id": 9, "name": "Suppe", "nutrients": [{"name": "Calories", "unit": "kCal", "amount": 210.4}],
    "servingSizes": [
        {"amount": 2, "steps": STEPS, "ingredients": []},
        {"amount": 6, "isDefault": True, "preparationTime": 10, "readyInTime": 25, "steps": STEPS,
         "ingredientGroups": [{"id": 1, "name": "Zutaten"}],
         "ingredients": [{"name": "Zwiebel", "amount": "1", "ingredientGroupId": 1},
                         {"name": "Wasser", "amount": "500", "unit": "ml", "ingredientGroupId": 1},
                         {"name": "Öl", "amount": "2", "unit": "EL", "ingredientGroupId": 1}]}],
}
TEXTS = {
    "title": "Polévka",
    "ingredients": [{"name": "cibule"}, {"name": "voda", "unit": "ml"}, {"name": "olej", "unit": "lžíce"}],
    "steps": [{"title": "Cibule", "text": "Přidejte cibuli a sekejte 5 s."},
              {"title": "Vaření", "text": "Vařte.", "before": ["Přilijte 500 ml vody."]},
              {"title": "Podávání", "text": "Podávejte horké."}],
}


def test_settings_come_from_the_source():
    before = copy.deepcopy(SOURCE)
    payload, notes = translated_payload(SOURCE, TEXTS, "cs-CZ")
    assert notes == [] and SOURCE == before
    assert (payload["status"], payload["languageLocale"], payload["allowSocialSharing"]) == ("draft", "cs-CZ", False)
    size = payload["servingSizes"][0]
    assert (size["amount"], size["unit"], size["preparationTime"], size["readyInTime"]) == (6, "porcí", 10, 25)
    assert [s.get("mode", {}).get("deviceSettings") for s in size["steps"]] == [
        [{"temperature": 0, "speed": 6, "time": 5, "order": 0, "clockwise": True}], None,
        [{"temperature": 100, "speed": 1, "time": 900, "order": 0, "clockwise": False}], None]
    group = size["ingredientGroups"][0]
    assert group["name"] == "Suroviny"
    assert [(i["amount"], i["unit"], i["name"]) for i in group["ingredients"]] == [
        ("1", "", "cibule"), ("500", "g", "voda"), ("2", "lžíce", "olej")]
    assert payload["nutrients"][0]["amount"] == 210
    assert preview(payload)["steps"][2]["temperature"] == 100


def test_changed_number_is_reported():
    texts = copy.deepcopy(TEXTS)
    texts["steps"][0]["text"] = "Sekejte 50 s."
    _, notes = translated_payload(SOURCE, texts, "cs-CZ")
    assert len(notes) == 1 and "missing ['5'], new ['50']" in notes[0]


@pytest.mark.parametrize("key", ["steps", "ingredients"])
def test_everything_must_be_translated(key):
    with pytest.raises(ValueError, match="Translate every one"):
        translated_payload(SOURCE, {**TEXTS, key: TEXTS[key][:-1]}, "cs-CZ")


def test_foreign_letters_are_refused():
    with pytest.raises(ValueError, match="喷"):
        translated_payload(SOURCE, {**TEXTS, "description": "Kokosové喷"}, "cs-CZ")


def test_missing_unit():
    texts = {**TEXTS, "ingredients": [{"name": "cibule"}, {"name": "voda"}, {"name": "olej", "unit": "lžíce"}]}
    with pytest.raises(ValueError, match="unit"):
        translated_payload(SOURCE, texts, "cs-CZ")


@pytest.mark.parametrize("device", [
    {"mode": "ramp", "settings": [{"time": 5}]},
    {"mode": "customized", "settings": [{"time": 5}, {"time": 6}]},
    {"mode": "customized", "settings": [{"time": 5, "temperature": 160}]},
    {"mode": "customized", "settings": [{}]},
])
def test_unclear_settings_are_left_out_loudly(device):
    source = copy.deepcopy(SOURCE)
    source["servingSizes"][1]["steps"][0]["deviceSetting"] = device
    payload, notes = translated_payload(source, TEXTS, "cs-CZ")
    assert "mode" not in payload["servingSizes"][0]["steps"][0]
    assert len(notes) == 1 and "no machine setting" in notes[0]


def test_source_view_and_sizes():
    view = source_view(SOURCE)
    assert (view["servings"], view["available_servings"]) == (6, [2, 6])
    assert view["steps"][1]["n"] == 2 and view["steps"][1]["temperature"] == 100
    with pytest.raises(ValueError, match=r"\[2, 6\]"):
        source_view(SOURCE, 5)


@pytest.mark.parametrize(("given", "want"), [
    (("1", "kg", "mouka"), ("1000", "g", "mouka")),
    (("1,5", "dl", "voda"), ("150", "g", "voda")),
    (("2", "dl", "mléko"), ("200", "ml", "mléko")),
    (("5", "PL", "olej"), ("5", "lžic", "olej")),
    (("1/2", "lžička", "sůl"), ("1/2", "lžičky", "sůl")),
    (("1-2", "lžíce", "olej"), ("1-2", "lžíce", "olej")),
    (("250", "ml", "vodka"), ("250", "ml", "vodka")),
    (("3", "stroužky", "česnek"), ("3", "stroužky", "česnek")),
])
def test_czech_units(given, want):
    assert czech.normalize(*given) == want


def test_czech_volume_stays_readable():
    p = new_payload({"title": "x", "servings": 5, "ingredients": [{"name": "mléko", "amount": "2", "unit": "dl"}],
                     "steps": [{"text": "a"}]}, "cs-CZ")
    size = p["servingSizes"][0]
    assert (size["unit"], size["steps"][0]["title"]) == ("porcí", "Krok 1")
    item = size["ingredientGroups"][0]["ingredients"][0]
    assert (item["amount"], item["unit"], item["name"]) == ("200", "", "mléko (ml)")
