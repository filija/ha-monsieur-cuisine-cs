"""The integration in a real Home Assistant, with a fake cloud."""
import importlib.util
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.core import Context
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

spec = importlib.util.spec_from_file_location("tr", Path(__file__).parents[1] / "tests" / "test_translate.py")
tr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tr)
CLIENT = "custom_components.monsieur_cuisine.mcbridge.client.McClient._request"


@pytest.fixture
async def cloud(hass):
    calls = []

    async def request(self, method, path, *, params=None, json=None, retry_auth=True, language=None):
        calls.append((method, path, language, json))
        if method == "POST":
            return {"recipe": {"id": 77}}
        if path.startswith("api/v2/recipes/"):
            return {"recipe": tr.SOURCE}
        if path.endswith("/recipes/77"):
            return {"recipe": {**next(c[3] for c in calls if c[0] == "POST"), "id": 77}}
        if "search" in path:
            return {"recipes": [{"id": 9, "name": "Suppe"}], "total": 1}
        return {}

    with patch(CLIENT, request), \
            patch("custom_components.monsieur_cuisine.coordinator.McLiveCoordinator.async_start"):
        assert await async_setup_component(hass, "homeassistant", {})
        entry = MockConfigEntry(domain="monsieur_cuisine", title="Robot", version=2, data={
            "jwt": "x", "companion_app_id": "y", "user_id": 1, "locale": "cs-CZ"})
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        yield calls


async def _tool(hass, name, args):
    api = await llm.async_get_api(hass, "monsieur_cuisine", llm.LLMContext(
        platform="t", context=Context(), language="cs", assistant=None, device_id=None))
    assert {"translate_recipe", "get_recipe_for_translation"} <= {t.name for t in api.tools}
    return await api.async_call_tool(llm.ToolInput(tool_name=name, tool_args=args))


async def test_translate_through_llm_tools(hass, cloud):
    await _tool(hass, "search_recipes", {"query": "Suppe", "language": "de-DE"})
    assert cloud[-1][2] == "de-DE"
    await _tool(hass, "get_recipe_for_translation", {"recipe_id": 9, "language": "de-DE"})
    args = {"recipe_id": 9, "language": "de-DE", **tr.TEXTS}
    result = await _tool(hass, "translate_recipe", args)
    assert "dry_run" in str(result) and not [c for c in cloud if c[0] == "POST"]
    result = await _tool(hass, "translate_recipe", {**args, "dry_run": False})
    posts = [c for c in cloud if c[0] == "POST"]
    assert len(posts) == 1 and posts[0][3]["status"] == "draft" and "77" in str(result)


async def test_service_rejects_incomplete_translation(hass, cloud):
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call("monsieur_cuisine", "translate_recipe", {
            "recipe_id": 9, "language": "de-DE", **tr.TEXTS, "steps": tr.TEXTS["steps"][:1]},
            blocking=True, return_response=True)


async def test_setup_dialog_offers_czech(hass):
    hass.config.language, hass.config.country = "cs", "CZ"
    flow = await hass.config_entries.flow.async_init("monsieur_cuisine", context={"source": "user"})
    assert flow["type"] == "form", flow
    assert next(iter(flow["data_schema"].schema)).default() == "cs-CZ"
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"locale": "cs-CZ"})
    assert flow["step_id"] == "login"
    assert "Country=CZ" in flow["description_placeholders"]["login_url"]


async def test_meal_plan_writes(hass, cloud):
    from datetime import timedelta
    from homeassistant.util import dt as dt_util

    today = dt_util.now().date()
    plan = [{"id": 5, "plannedTime": f"{today} 00:00:00", "recipe": {"name": "Suppe"}}]
    sent = []

    async def request(self, method, path, *, params=None, json=None, retry_auth=True, language=None):
        if method == "POST" and path == "api/v1/users/weeklyPlanner":
            sent.append(json)
            plan.append({"id": 6, "plannedTime": json["plannedTime"], "recipe": {"name": "Vafle"}})
        elif method == "PATCH":
            sent.append(json)
            for change in json:
                row = next(r for r in plan if r["id"] == change["id"])
                if change["status"]:
                    row["plannedTime"] = change["plannedTime"]
                else:
                    plan.remove(row)
        elif "weeklyPlanner/detail" in path:
            return {"weeklyPlanner": [dict(r) for r in plan]}
        return {}

    day, later = str(today + timedelta(days=2)), str(today + timedelta(days=3))
    with patch(CLIENT, request):
        assert '"entry_id": 6' in str(await _tool(hass, "add_to_meal_plan", {"recipe_id": 9, "date": day})).replace("'", '"')
        assert sent[-1] == {"recipeId": 9, "plannedTime": f"{day} 00:00:00"}
        await _tool(hass, "move_in_meal_plan", {"entry_id": 6, "date": later})
        assert sent[-1] == [{"id": 6, "plannedTime": f"{later} 00:00:00", "status": True}]
        await _tool(hass, "remove_from_meal_plan", {"entry_id": 6})
        assert sent[-1] == [{"id": 6, "status": False}] and [r["id"] for r in plan] == [5]
        count = len(sent)
        for name, args in (("remove_from_meal_plan", {"entry_id": 999}),
                           ("add_to_meal_plan", {"recipe_id": 9, "date": str(today - timedelta(days=1))}),
                           ("add_to_meal_plan", {"recipe_id": 9, "date": "zitra"})):
            with pytest.raises(ServiceValidationError):
                await hass.services.async_call("monsieur_cuisine", name, args, blocking=True, return_response=True)
        assert len(sent) == count
