"""The planner commands in a real Home Assistant, with a fake cloud and a fake AI."""
import json
from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from test_runtime import CLIENT, tr


@pytest.fixture
async def world(hass, hass_ws_client, hass_read_only_access_token):
    today = dt_util.now().date()
    state = {"plan": [{"id": 5, "plannedTime": f"{today} 00:00:00", "recipe": {"id": 1, "name": "Suppe"}}],
             "own": {}, "log": [], "prompts": [], "picks": [20, 9], "broken": 0, "cut": 0, "extra": 0, "no_image": 0, "fetched": []}

    async def request(self, method, path, *, params=None, json=None, retry_auth=True, language=None):
        state["log"].append((method, path))
        if "weeklyPlanner/detail" in path:
            return {"weeklyPlanner": [dict(r) for r in state["plan"]]}
        if path == "api/v1/users/weeklyPlanner" and method == "POST":
            state["plan"].append({"id": 100 + len(state["plan"]), "plannedTime": json["plannedTime"],
                                  "recipe": {"id": json["recipeId"], "name": "x"}})
        elif path == "api/v1/users/weeklyPlanner":
            for c in json:
                row = next(r for r in state["plan"] if r["id"] == c["id"])
                if c["status"]:
                    row["plannedTime"] = c["plannedTime"]
                else:
                    state["plan"].remove(row)
        elif "search" in path:
            state.setdefault("searched", []).append((str(params), language))
            rid = 9 if language == "de-DE" else 20
            return {"recipes": [{"id": i, "name": f"Rezept {i}", "source": "official",
                                 "thumbnail": {"landscape": "https://example.com/a.jpg"}}
                                for i in range(rid, rid + 1 + state["extra"])]}
        elif path.startswith("api/v2/recipes/"):
            return {"recipe": {**tr.SOURCE, "id": int(path.rsplit("/", 1)[1])}}
        elif method == "POST" and path.endswith("user/recipes/"):
            state["own"] = {**json, "id": 77}
            return {"recipe": {"id": 77}}
        elif method == "PUT":
            # Pictures are written as IDs and read back as objects.
            picture = {"landscapeMedia": {"id": json["detailsImage"]["landscapeMediaId"], "url": "https://x/a.jpg"}}
            state["own"].update({**json, "detailsImage": picture, "thumbnail": picture})
            return {"recipe": {"id": 77}}
        elif method == "PATCH" and path.endswith("recipes/77"):
            state["own"]["status"] = json["status"]
        elif path.endswith("recipes/77"):
            return {"recipe": dict(state["own"])}
        return {}

    async def ai(call):
        state["prompts"].append(call.data["instructions"])
        if "hledaná slova" in call.data["instructions"]:
            return {"data": '{"cs": ["krevety"], "de": ["Garnelen"]}'}
        if "Vyber 3" in call.data["instructions"]:
            if state["cut"]:
                state["cut"] -= 1
                raise HomeAssistantError("Claude reached the output token limit before completing the response.")
            return {"data": json.dumps({"picks": [{"id": i, "name": f"Jídlo {i}", "changes": ["bez mléka"]}
                                                  for i in state["picks"]]})}
        if state["broken"]:
            state["broken"] -= 1
            return {"data": json.dumps({**tr.TEXTS, "steps": tr.TEXTS["steps"][:1]})}
        return {"data": json.dumps(tr.TEXTS)}

    async def image(ctx, url, limit):
        state["fetched"].append(url)
        if state["no_image"]:
            state["no_image"] -= 1
            raise ValueError("certificate verify failed")
        return b"\xff\xd8\xff" + b"0" * 50

    async def upload(self, content, mime):
        return 5

    with patch(CLIENT, request), patch("custom_components.monsieur_cuisine.actions._fetch", image), \
            patch("custom_components.monsieur_cuisine.mcbridge.client.McClient.upload_image", upload), \
            patch("custom_components.monsieur_cuisine.coordinator.McLiveCoordinator.async_start"):
        assert await async_setup_component(hass, "homeassistant", {})
        entry = MockConfigEntry(domain="monsieur_cuisine", version=2, data={
            "jwt": "x", "companion_app_id": "y", "user_id": 1, "locale": "cs-CZ"})
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        hass.states.async_set("ai_task.claude", "unknown")
        hass.services.async_register("ai_task", "generate_data", ai, supports_response=SupportsResponse.ONLY)
        # A household member without administrator rights.
        client = await hass_ws_client(hass, hass_read_only_access_token)

        async def call(name, **args):
            await client.send_json_auto_id({"type": f"monsieur_cuisine/planner/{name}", **args})
            return await client.receive_json()
        state.update(call=call, day=str(today + timedelta(days=2)))
        yield state


async def _suggest(world, **kw):
    return await world["call"]("suggest", **{"date": world["day"], "slot": "vecere", "audience": "rodina",
                                            "wish": "ryba", **kw})


async def test_suggest_and_confirm(world):
    await world["call"]("profile", text="bez laktózy")
    answer = (await _suggest(world))["result"]
    assert [(o["id"], o["translate"]) for o in answer["options"]] == [(20, False), (9, True)] and answer["checked"]
    assert "bez laktózy" in world["prompts"][0]
    assert not [x for x in world["log"] if x[0] != "GET"], "nothing is written before the user confirms"
    args = {"date": world["day"], "slot": "vecere", "audience": "rodina"}
    await world["call"]("skip", date=world["day"], slot="vecere", skip=True)
    assert (await world["call"]("confirm", recipe_id=20, **args))["success"]
    week = (await world["call"]("get"))["result"]
    meal = next(m for m in week["meals"] if m["recipe_id"] == 20)
    assert (meal["slot"], meal["changes"], week["skipped"]) == ("vecere", ["bez mléka"], [])


async def test_only_ticked_people_are_told(world):
    people = [{"name": "Táta", "notes": "bez laktózy"}, {"name": "Ema", "born": "2025-07-01", "notes": "tajné-dítě"}]
    assert (await world["call"]("profile", text="šetříme", people=people))["success"]
    saved = (await world["call"]("get"))["result"]["people"]
    assert all(p["id"] for p in saved)
    assert not (await _suggest(world))["success"], "somebody must eat"
    assert (await _suggest(world, people=[saved[0]["id"]]))["result"]["checked"]
    prompt = world["prompts"][-1]
    assert "bez laktózy" in prompt and "šetříme" in prompt and "tajné-dítě" not in prompt and "Ema" not in prompt
    args = {"recipe_id": 20, "date": world["day"], "slot": "vecere"}
    assert (await world["call"]("confirm", people=[saved[0]["id"]], **args))["success"]
    week = (await world["call"]("get"))["result"]
    assert next(m for m in week["meals"] if m["recipe_id"] == 20)["who"] == "Táta"
    await _suggest(world, people=[p["id"] for p in saved])
    assert "tajné-dítě" in world["prompts"][-1] and "2025-07-01" not in world["prompts"][-1]
    bad = await world["call"]("profile", text="", people=[{"name": "X", "born": "2025-13-01"}])
    assert not bad["success"] and len((await world["call"]("get"))["result"]["people"]) == 2


async def test_cut_answer_is_retried_with_fewer_recipes(world):
    world.update(cut=1, extra=5, picks=list(range(9, 26)))
    assert (await _suggest(world))["result"]["options"]
    first, second = (json.loads(p.split("Kandidáti:\n")[1]) for p in world["prompts"])
    assert len(first) == 8 and second == first[:4]
    world["cut"] = 2
    failed = await _suggest(world)
    assert not failed["success"] and "16000" in failed["error"]["message"]


async def test_own_words_search_only_for_the_wish(world):
    assert (await _suggest(world, wish="prekvap", text="něco s krevetama"))["success"]
    assert [language for _, language in world["searched"]] == ["cs-CZ", "de-DE"]
    assert "krevety" in world["searched"][0][0] and "Garnelen" in world["searched"][1][0]
    assert "něco s krevetama" in world["prompts"][1] and "musí splnit" in world["prompts"][1]


async def test_german_recipe_is_translated_once(world):
    world["broken"] = 1
    await _suggest(world)
    args = {"recipe_id": 9, "date": world["day"], "slot": "obed", "audience": "dospeli"}
    first = await world["call"]("confirm", **args)
    assert first["success"], first
    assert world["own"]["status"] == "private-publish" and world["own"]["title"] == "Polévka"
    assert "odmítnut" in world["prompts"][-1]
    assert world["plan"][-1]["recipe"]["id"] == 77
    asked = len(world["prompts"])
    assert (await world["call"]("confirm", **args))["success"] and len(world["prompts"]) == asked


async def test_draft_without_picture_is_finished_next_time(world):
    world["no_image"] = 1
    await _suggest(world)
    args = {"recipe_id": 9, "date": world["day"], "slot": "obed", "audience": "rodina"}
    first = await world["call"]("confirm", **args)
    assert not first["success"] and "naváže se" in first["error"]["message"] and len(world["plan"]) == 1
    asked = len(world["prompts"])
    assert (await world["call"]("confirm", **args))["success"]
    assert len(world["prompts"]) == asked and world["own"]["status"] == "private-publish"


async def test_member_pictures_come_from_the_working_server(hass, aioclient_mock):
    from types import SimpleNamespace
    from custom_components.monsieur_cuisine import actions
    aioclient_mock.get("https://mc-web-content-cdn.tecpal.com/a/b.jpg", status=404)
    ctx = SimpleNamespace(hass=hass, untrusted=False)
    with pytest.raises(ValueError, match="mc-web-content-cdn.tecpal.com answered 404"):
        await actions._fetch(ctx, "https://mc-web-user-content-cdn.tecpal.com/a/b.jpg", 10)


async def test_failed_translation_saves_nothing(world):
    world["broken"] = 2
    await _suggest(world)
    answer = await world["call"]("confirm", recipe_id=9, date=world["day"], slot="obed", audience="rodina")
    assert not answer["success"] and "nic se neuložilo" in answer["error"]["message"]
    assert world["own"] == {} and len(world["plan"]) == 1


async def test_change_remove_and_refusals(world):
    assert (await world["call"]("change", entry_id=5, date=world["day"], slot="obed"))["success"]
    meal = (await world["call"]("get"))["result"]["meals"][0]
    assert (meal["date"], meal["slot"]) == (world["day"], "obed")
    for name, args in (("confirm", {"recipe_id": 20, "date": world["day"], "slot": "obed", "audience": "rodina"}),
                       ("confirm", {"recipe_id": 20, "date": "2020-01-01", "slot": "obed", "audience": "rodina"}),
                       ("change", {"entry_id": 999, "date": world["day"], "slot": "obed"}),
                       ("skip", {"date": world["day"], "slot": "svacina", "skip": True})):
        assert not (await world["call"](name, **args))["success"], name
    assert (await world["call"]("remove", entry_ids=[5, 999]))["success"]
    assert world["plan"] == []
