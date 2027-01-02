"""The planner screen: a sidebar panel and the WebSocket commands behind it."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from functools import wraps
import logging
from pathlib import Path
import random
import uuid
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import actions
from .actions import Action, Ctx, async_run
from .const import DATA_ACCOUNT, DOMAIN
from .mcbridge.client import McApiError
from .mcbridge.account import plan_date
from .mcbridge.authoring import recipe_summary
from .mcbridge.locales import options
from .mcbridge.suggest import (
    AUDIENCES, SLOTS, WISHES, brief, eaters, pick_prompt, read_picks, read_terms, read_translation, searches,
    shortlist, terms_prompt, translation_prompt,
)

_LOGGER = logging.getLogger(__name__)
PANEL, ELEMENT, STATIC = "jidelnicek", "monsieur-planner", "/monsieur_cuisine_static"
VERSION = "0.9.2"
DATA_PLANNER = f"{DOMAIN}_planner"
MAX_OFFERS = 200


class PlannerData:
    """What the cloud's planner can not hold: meal of the day, notes, skips, family."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.planner")
        self.data: dict[str, Any] = {"profile": "", "people": [], "entries": {}, "skipped": [], "translated": {}}
        # Recipes offered since the start; only these can be confirmed.
        self.offers: dict[int, dict[str, Any]] = {}

    async def async_load(self) -> None:
        self.data.update(await self._store.async_load() or {})

    async def async_save(self) -> None:
        await self._store.async_save(self.data)

    def offer(self, option: dict[str, Any]) -> None:
        self.offers.pop(option["id"], None)
        self.offers[option["id"]] = option
        while len(self.offers) > MAX_OFFERS:
            self.offers.pop(next(iter(self.offers)))


def _planner(hass: HomeAssistant) -> PlannerData:
    return hass.data[DATA_PLANNER]


def _ai_entity(hass: HomeAssistant) -> str | None:
    """The AI Task entity chosen in the settings, else the first one."""
    preferences = hass.data.get("ai_task_preferences")
    chosen = getattr(preferences, "gen_data_entity_id", None)
    found = sorted(hass.states.async_entity_ids("ai_task"))
    return chosen if chosen in found else next(iter(found), None)


class AnswerCut(HomeAssistantError):
    """The AI ran out of the tokens its settings allow; thinking counts too."""

    def __init__(self) -> None:
        super().__init__("AI došel limit délky odpovědi. Zvyš ho v Nastavení → Zařízení a služby → Anthropic → "
                         "AI Task → Překonfigurovat: Maximum tokenů na 16000.")


async def _ask(hass: HomeAssistant, name: str, prompt: str) -> str:
    if not (entity := _ai_entity(hass)):
        raise HomeAssistantError("V Home Assistantu není žádná AI úloha (Anthropic → AI Task)")
    try:
        result = await hass.services.async_call(
            "ai_task", "generate_data", {"task_name": name, "instructions": prompt, "entity_id": entity},
            blocking=True, return_response=True)
    except HomeAssistantError as err:
        if err.translation_key == "response_max_tokens" or "token limit" in str(err):
            raise AnswerCut from err
        raise
    return str((result or {}).get("data") or "")


def _eating(store: PlannerData, args: dict[str, Any]) -> list[dict[str, Any]]:
    """The ticked people; empty only while nobody is entered."""
    chosen = [p for p in store.data["people"] if p["id"] in args["people"]]
    if store.data["people"] and not chosen:
        raise ValueError("Zaškrtni aspoň jednoho, kdo bude jíst")
    return chosen


def _label(store: PlannerData, args: dict[str, Any], chosen: list[dict[str, Any]]) -> str:
    """Who eats, for the week's overview; nothing when it is everybody."""
    if not chosen:
        return "jen dospělí" if args["audience"] == "dospeli" else ""
    return "" if len(chosen) == len(store.data["people"]) else ", ".join(p["name"] for p in chosen)


# --- What the commands do ----------------------------------------------------

async def _week(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    store = _planner(ctx.hass)
    await actions._meals(ctx)  # refreshes the account data and checks it
    today, meals = dt_util.now().date().isoformat(), []
    for row in ctx.data[DATA_ACCOUNT].data.get("planner") or []:
        if not (day := plan_date(row.get("plannedTime"))):
            continue
        recipe = recipe_summary(row.get("recipe") or {})
        extra = store.data["entries"].get(str(row["id"]), {})
        meals.append({"entry_id": row["id"], "date": day.isoformat(), "recipe_id": recipe.get("id"),
                      "name": recipe.get("name") or extra.get("name") or "Recept",
                      "image_url": recipe.get("image_url") or extra.get("image_url"),
                      "minutes": recipe.get("ready_minutes") or extra.get("minutes"),
                      "slot": extra.get("slot"), "changes": extra.get("changes") or [],
                      "warning": extra.get("warning") or "",
                      "who": extra.get("who") or ("jen dospělí" if extra.get("audience") == "dospeli" else "")})
    known = {str(m["entry_id"]) for m in meals}
    entries = {k: v for k, v in store.data["entries"].items() if k in known}
    skipped = [s for s in store.data["skipped"] if s[:10] >= today]
    if entries != store.data["entries"] or skipped != store.data["skipped"]:
        store.data.update(entries=entries, skipped=skipped)
        await store.async_save()
    return {"today": today, "days": actions.PLAN_DAYS, "meals": meals, "skipped": skipped,
            "profile": store.data["profile"], "people": store.data["people"], "ai": _ai_entity(ctx.hass) is not None,
            "wishes": [{"id": k, "label": v[0]} for k, v in WISHES.items()]}


async def _suggest(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    store, rng = _planner(ctx.hass), random.Random()
    actions._plan_day(args["date"])
    today, chosen_people = dt_util.now().date(), _eating(store, args)
    audience = AUDIENCES[args["audience"]]
    if chosen_people:
        audience = f"{', '.join(p['name'] for p in chosen_people)} (počet: {len(chosen_people)})"
    profile = "\n\n".join(t for t in (eaters(chosen_people, today), store.data["profile"]) if t)
    planned = [m["recipe"].strip() for m in await actions._meals(ctx)]
    found: list[dict[str, Any]] = []
    text = args["text"].strip()
    if text:
        # Only the wish itself: filling up with other dishes would ignore it.
        queries = read_terms(await _ask(ctx.hass, "Jídelníček: hledání", terms_prompt(args["wish"], text)), ctx.locale)
        queries = queries or [(text, ctx.locale)]
    else:
        queries = searches(args["wish"], ctx.locale, rng)
    for query, language in queries:
        result = await actions._search(ctx, {"query": query, "page": 1, "smart_only": True, "language": language})
        found += [{**r, "language": language} for r in result["recipes"]]
    chosen = shortlist(found, set(args["exclude"]), {n.lower() for n in planned}, ctx.locale, rng)
    if not chosen:
        return {"options": [], "checked": False}
    by_id = {r["id"]: r for r in chosen}
    candidates = [brief(r, await actions._get_recipe(ctx, {"recipe_id": r["id"], "language": r["language"]}))
                  for r in chosen]

    async def pick(some: list[dict[str, Any]]) -> str:
        return await _ask(ctx.hass, "Jídelníček: výběr", pick_prompt(
            some, profile=profile, slot=args["slot"], audience=audience, wish=args["wish"], text=text,
            planned=planned, today=today.isoformat()))
    try:
        answer = await pick(candidates)
    except AnswerCut:
        # Half the recipes need about half the thinking.
        if len(candidates) < 4:
            raise
        candidates = candidates[:len(candidates) // 2]
        answer = await pick(candidates)
    picks = read_picks(answer, candidates)
    out = []
    for pick in picks:
        recipe = by_id[pick["id"]]
        option = {**pick, "name": pick["name"] or recipe["name"], "language": recipe["language"],
                  "original": recipe["name"], "image_url": recipe.get("image_url"), "url": recipe.get("url"),
                  "minutes": recipe.get("ready_minutes"), "rating": recipe.get("rating"),
                  "ratings": recipe.get("ratings"), "official": recipe.get("source") == "official",
                  "translate": recipe["language"] != ctx.locale}
        store.offer(option)
        out.append(option)
    return {"options": out, "checked": bool(store.data["profile"] or any(p["notes"] for p in chosen_people))}


_BY_NAME: dict[str, Action] = {a.name: a for a in actions.ACTIONS}


async def _do(ctx: Ctx, name: str, args: dict[str, Any]) -> dict[str, Any]:
    action = _BY_NAME[name]
    return await action.func(ctx, vol.Schema(action.schema)(args))


async def _finish(ctx: Ctx, own: int, option: dict[str, Any]) -> None:
    try:
        await _do(ctx, "set_recipe_image", {"recipe_id": own, "image_url": option["image_url"]})
        await _do(ctx, "publish_recipe_privately", {"recipe_id": own})
    except Exception as err:
        raise HomeAssistantError(f"Recept je přeložený, ale zatím jen jako koncept číslo {own}. "
                                 f"Zkus ho vybrat znovu, naváže se. ({err})") from err


async def _translated(ctx: Ctx, option: dict[str, Any], slot: str) -> tuple[int, list[str]]:
    """An own Czech copy of a foreign recipe, made once and reused."""
    store = _planner(ctx.hass)
    if own := store.data["translated"].get(str(option["id"])):
        try:
            recipe = await ctx.client.get_own_recipe(own)
        except McApiError as err:
            if err.status != 404:
                raise
            recipe = None  # deleted in the app meanwhile
        if recipe and recipe.get("status") == "private-publish":
            return own, []
        if recipe and recipe.get("status") == "draft":
            # The picture or the publishing failed last time.
            await _finish(ctx, own, option)
            return own, []
    source = await _do(ctx, "get_recipe_for_translation", {"recipe_id": option["id"], "language": option["language"]})
    choice = options(ctx.locale)
    wanted = "Snídaně" if slot == "snidane" else "Hlavní jídla"
    categories = [c["id"] for c in choice["categories"] if c["name"] == wanted] or [choice["categories"][0]["id"]]
    prompt = translation_prompt(source, choice["ingredient_units"])
    fixed = {"recipe_id": option["id"], "language": option["language"], "category_ids": categories}
    error, args = "", {}
    for attempt in range(2):
        text = await _ask(ctx.hass, "Jídelníček: překlad",
                          prompt + (f"\n\nMinulý pokus byl odmítnut, oprav to: {error}" if error else ""))
        try:
            new = {**fixed, **read_translation(text)}
            checked = await _do(ctx, "translate_recipe", {**new, "dry_run": True})
            args = new
            lost = [n for n in checked["notes"] if "numbers differ" in n]
            if not lost or attempt:
                break
            # Usable, but an amount got lost in a step: one more try.
            error = " ".join(lost)[:600]
        except (vol.Invalid, ValueError, AttributeError, TypeError) as err:
            error = str(err)[:300]
    if not args:
        raise HomeAssistantError(f"Překlad se nepovedl, nic se neuložilo ({error})")
    saved = await _do(ctx, "translate_recipe", {**args, "dry_run": False})
    own = saved["recipe_id"]
    store.data["translated"][str(option["id"])] = own
    await store.async_save()
    await _finish(ctx, own, option)
    return own, saved["notes"]


async def _confirm(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    store = _planner(ctx.hass)
    actions._plan_day(args["date"])
    if not (option := store.offers.get(args["recipe_id"])):
        raise ValueError("Návrh už neplatí, nech si navrhnout znovu")
    who = _label(store, args, _eating(store, args))
    recipe_id, notes = option["id"], []
    if option["translate"]:
        recipe_id, notes = await _translated(ctx, option, args["slot"])
    added = (await _do(ctx, "add_to_meal_plan", {"recipe_id": recipe_id, "date": args["date"]}))["added"]
    store.data["entries"][str(added["entry_id"])] = {
        "slot": args["slot"], "who": who, "name": option["name"], "minutes": option["minutes"],
        "image_url": option["image_url"], "changes": option["changes"], "warning": option["warning"]}
    key = f"{args['date']}|{args['slot']}"
    store.data["skipped"] = [s for s in store.data["skipped"] if s != key]
    await store.async_save()
    return {"entry_id": added["entry_id"], "notes": notes}


async def _change(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    store, meal = _planner(ctx.hass), await actions._planned(ctx, args["entry_id"])
    if args["date"] != meal["date"]:
        await ctx.client.move_planned(args["entry_id"], actions._plan_day(args["date"]))
    store.data["entries"].setdefault(str(args["entry_id"]), {"name": meal["recipe"]})["slot"] = args["slot"]
    await store.async_save()
    return {}


async def _remove(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    known = {m["entry_id"] for m in await actions._meals(ctx)}
    for entry_id in args["entry_ids"]:
        if entry_id in known:
            await ctx.client.remove_planned(entry_id)
    return {}


async def _skip(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    store, key = _planner(ctx.hass), f"{actions._plan_day(args['date'])}|{args['slot']}"
    store.data["skipped"] = [s for s in store.data["skipped"] if s != key] + ([key] if args["skip"] else [])
    await store.async_save()
    return {}


async def _profile(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    store = _planner(ctx.hass)
    people = []
    for person in args["people"]:
        if person["born"] and dt_util.parse_date(person["born"]) is None:
            raise ValueError(f"{person['name']}: datum narození není platné")
        people.append({"id": person["id"] or uuid.uuid4().hex, "name": person["name"].strip(),
                       "born": person["born"], "notes": person["notes"].strip()})
    store.data.update(profile=args["text"].strip(), people=people)
    await store.async_save()
    return {}


# --- Registration ------------------------------------------------------------

_DATE, _ID = vol.All(str, vol.Length(min=10, max=10)), vol.All(int, vol.Range(min=1))
_SLOT = vol.In(list(SLOTS))
_WHO = {vol.Optional("audience", default="rodina"): vol.In(list(AUDIENCES)),
        vol.Optional("people", default=[]): vol.All([str], vol.Length(max=12))}
_PERSON = vol.Schema({
    vol.Optional("id", default=""): vol.All(str, vol.Length(max=40)),
    vol.Required("name"): vol.All(str, vol.Strip, vol.Length(min=1, max=40)),
    vol.Optional("born", default=""): vol.All(str, vol.Length(max=10)),
    vol.Optional("notes", default=""): vol.All(str, vol.Length(max=3000)),
})
_COMMANDS: dict[str, tuple[Callable[[Ctx, dict[str, Any]], Awaitable[dict[str, Any]]], dict[Any, Any]]] = {
    "get": (_week, {}),
    "suggest": (_suggest, {vol.Required("date"): _DATE, vol.Required("slot"): _SLOT,
                           **_WHO, vol.Required("wish"): vol.In(list(WISHES)),
                           vol.Optional("text", default=""): vol.All(str, vol.Length(max=80)),
                           vol.Optional("exclude", default=[]): vol.All([_ID], vol.Length(max=100))}),
    "confirm": (_confirm, {vol.Required("recipe_id"): _ID, vol.Required("date"): _DATE,
                           vol.Required("slot"): _SLOT, **_WHO}),
    "change": (_change, {vol.Required("entry_id"): _ID, vol.Required("date"): _DATE, vol.Required("slot"): _SLOT}),
    "remove": (_remove, {vol.Required("entry_ids"): vol.All([_ID], vol.Length(min=1, max=60))}),
    "skip": (_skip, {vol.Required("date"): _DATE, vol.Required("slot"): _SLOT, vol.Required("skip"): bool}),
    "profile": (_profile, {vol.Required("text"): vol.All(str, vol.Length(max=8000)),
                           vol.Optional("people", default=[]): vol.All([_PERSON], vol.Length(max=12))}),
}


def _handler(name: str, func: Callable[[Ctx, dict[str, Any]], Awaitable[dict[str, Any]]]) -> Any:
    action = Action(name, name, name, {}, func)

    @wraps(func)
    async def handle(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
        try:
            # Language model output is involved, so addresses must be public.
            connection.send_result(msg["id"], await async_run(hass, action, msg, untrusted=True))
        except (HomeAssistantError, vol.Invalid) as err:
            connection.send_error(msg["id"], "failed", str(err))
    return websocket_api.async_response(handle)


async def async_setup(hass: HomeAssistant) -> None:
    """Load the data and register commands and panel, once per start."""
    if DATA_PLANNER in hass.data:
        return
    hass.data[DATA_PLANNER] = data = PlannerData(hass)
    await data.async_load()
    for name, (func, schema) in _COMMANDS.items():
        websocket_api.async_register_command(hass, websocket_api.websocket_command(
            {vol.Required("type"): f"{DOMAIN}/planner/{name}", **schema})(_handler(name, func)))
    if "frontend" not in hass.config.components:
        return
    from homeassistant.components.http import StaticPathConfig
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC, str(Path(__file__).parent / "www"), False)])


async def async_show(hass: HomeAssistant) -> None:
    if "frontend" not in hass.config.components:
        return
    from homeassistant.components import frontend, panel_custom
    frontend.async_remove_panel(hass, PANEL, warn_if_unknown=False)
    await panel_custom.async_register_panel(
        hass, PANEL, ELEMENT, sidebar_title="Jídelníček", sidebar_icon="mdi:silverware-fork-knife",
        module_url=f"{STATIC}/planner.js?v={VERSION}", require_admin=False)


def async_hide(hass: HomeAssistant) -> None:
    if "frontend" in hass.config.components:
        from homeassistant.components import frontend
        frontend.async_remove_panel(hass, PANEL, warn_if_unknown=False)
