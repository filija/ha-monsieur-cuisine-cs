"""Choosing dishes for the planner screen."""
import json
from datetime import date
import random
import sys
from pathlib import Path

import pytest

sys.path.append(str(Path(__file__).resolve().parents[1] / "custom_components" / "monsieur_cuisine"))

from mcbridge.suggest import WISHES, parse_json, age, eaters, pick_prompt, proven, read_picks, read_terms, searches, shortlist  # noqa: E402


def recipe(i, lang="cs-CZ", **kw):
    return {"id": i, "name": f"R{i}", "language": lang, "source": "official", "rating": 4.5, "ratings": 100, **kw}


def test_only_tested_recipes():
    assert proven(recipe(1)) and proven(recipe(1, ratings=0, rating=None))
    assert not proven(recipe(1, rating=3.2))
    assert not proven(recipe(1, source="member", ratings=12))
    assert proven(recipe(1, source="member", ratings=60))


def test_shortlist_mixes_languages_and_excludes():
    found = [recipe(i) for i in range(20)] + [recipe(i, "de-DE") for i in range(30, 40)] + [recipe(3)]
    out = shortlist(found, {1, 2}, {"r4"}, "cs-CZ", random.Random(1))
    assert len(out) == len({r["id"] for r in out}) == 8
    assert sum(r["language"] == "de-DE" for r in out) == 3
    assert not {1, 2, 4} & {r["id"] for r in out}
    assert len(shortlist([recipe(i, "de-DE") for i in range(20)], set(), set(), "cs-CZ", random.Random(1))) == 8


def test_searches():
    for wish in WISHES:
        assert len(searches(wish, "cs-CZ", random.Random(1))) == 3


def test_wish_becomes_search_words():
    answer = '{"cs": ["krevety", " ", 5, "krevetami"], "de": ["Garnelen", "Shrimps", "Scampi"]}'
    assert read_terms(answer, "cs-CZ") == [("krevety", "cs-CZ"), ("Garnelen", "de-DE"), ("Shrimps", "de-DE")]
    assert read_terms('{"cs": "krevety"}', "cs-CZ") == []


def test_picks_are_limited_to_candidates():
    picks = [{"id": 1, "name": "A", "changes": "x"}, {"id": 99}, {"id": 1}, "x",
             {"id": 2, "changes": ["bezlaktózová smetana", None], "warning": None}]
    out = read_picks("Tady je výběr:\n```json\n" + json.dumps({"picks": picks}) + "\n```", [{"id": 1}, {"id": 2}])
    assert [p["id"] for p in out] == [1, 2]
    assert out[0]["changes"] == [] and out[1]["changes"] == ["bezlaktózová smetana"] and out[1]["warning"] == ""


@pytest.mark.parametrize("text", ["", "nevím", "{rozbité", "[1]"])
def test_bad_answers(text):
    with pytest.raises(ValueError):
        parse_json(text)


def test_prompt_holds_the_family_rules():
    text = pick_prompt([{"id": 1}], profile="bez ořechů", slot="obed", audience="Táta, Ema (počet: 2)", wish="ryba", text="",
                       planned=["Suppe"], today="2027-01-01")
    assert "bez ořechů" in text and "Suppe" in text and "Ema" in text


def test_ages():
    today = date(2027, 1, 1)
    assert age("2025-07-02", today) == "1 let a 5 měsíců"
    assert age("2025-07-01", today) == "1 let a 6 měsíců"
    assert age("1993-05-01", today) == "33 let"
    text = eaters([{"name": "Ema", "born": "2025-07-01", "notes": "bez medu"}, {"name": "Táta"}], today)
    assert "2025" not in text and "bez medu" in text and "bez omezení" in text
