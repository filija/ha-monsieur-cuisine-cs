// Jídelníček – panel for the Monsieur Cuisine integration. No dependencies.
const SLOTS = { snidane: "Snídaně", obed: "Oběd", vecere: "Večeře" };
const DAYS = ["neděle", "pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota"];

// Text always goes in as text nodes: names come from the web and from a language model.
const el = (tag, props = {}, ...kids) => {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false || (k === "disabled" && !v)) continue;
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k === "class") node.className = v;
    else if (k === "value") node.value = v;
    else node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...kids.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
  return node;
};
const picture = (url, cls) => (/^https:\/\//.test(url || "")
  ? el("img", { class: cls, src: url, alt: "", loading: "lazy", referrerpolicy: "no-referrer" })
  : el("div", { class: cls }));
// "TÁTA (33)" followed by "- …" lines is a person, unless the heading speaks of rules for all.
const splitPeople = (text) => {
  const people = [], common = [];
  for (const block of text.split(/\n\s*\n/)) {
    const [head, ...lines] = block.trim().split("\n");
    const person = lines.length && !/^\s*[-#]/.test(head) && lines.every((l) => /^\s*-/.test(l))
      && !/^(když|zvyklosti|společn|pravidla|bezpečnost|styl)/i.test(head);
    if (person) people.push({ id: "", name: head.replace(/\s*\(.*$|:$/, "").toLowerCase().replace(/^./, (c) => c.toUpperCase()).slice(0, 40),
      born: "", notes: lines.join("\n") + (/\((.*)\)/.test(head) ? `\n- Věk: ${head.match(/\((.*)\)/)[1]}` : "") });
    else if (block.trim()) common.push(block.trim());
  }
  return { people, text: common.join("\n\n") };
};
const addDays = (iso, n) => {
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
};
const dayName = (iso) => DAYS[new Date(`${iso}T12:00:00Z`).getUTCDay()];
const shortDate = (iso) => `${Number(iso.slice(8))}. ${Number(iso.slice(5, 7))}.`;

const CSS = `
:host { display: block; min-height: 100vh; background: var(--primary-background-color); color: var(--primary-text-color); }
* { box-sizing: border-box; }
header { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 4px; padding: 8px;
  background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff); }
header h1 { flex: 1; margin: 0; font-size: 20px; font-weight: 500; }
button { font: inherit; color: inherit; background: none; border: 0; cursor: pointer; border-radius: 12px; min-height: 44px; }
button:focus-visible, textarea:focus-visible, input:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
button:disabled { opacity: .5; cursor: default; }
.icon { min-width: 44px; font-size: 22px; }
main { max-width: 720px; margin: 0 auto; padding: 12px 12px 48px; }
.nav, .row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.nav { justify-content: space-between; margin-bottom: 8px; }
.card { background: var(--card-background-color); border-radius: 16px; padding: 12px; margin-bottom: 12px;
  border: 1px solid var(--divider-color); }
.card h2 { margin: 0 0 8px; font-size: 16px; font-weight: 500; }
.card h2 span { color: var(--secondary-text-color); font-weight: 400; }
.slot { width: 100%; display: flex; align-items: center; gap: 12px; text-align: left; padding: 6px; }
.slot:hover { background: var(--secondary-background-color); }
.thumb { width: 64px; height: 48px; flex: none; border-radius: 8px; object-fit: cover; background: var(--secondary-background-color); }
.grow { flex: 1; min-width: 0; }
.small { font-size: 13px; color: var(--secondary-text-color); }
.add { border: 1px dashed var(--divider-color); color: var(--secondary-text-color); margin-top: 4px; }
.primary { background: var(--primary-color); color: var(--text-primary-color, #fff); padding: 0 18px; }
.ghost { border: 1px solid var(--divider-color); padding: 0 14px; }
.danger { border: 1px solid var(--error-color); color: var(--error-color); padding: 0 14px; }
.chips { display: flex; flex-wrap: wrap; gap: 8px; margin: 6px 0 14px; }
.chip { border: 1px solid var(--divider-color); padding: 0 14px; border-radius: 22px; }
.person { border: 1px solid var(--divider-color); border-radius: 14px; padding: 12px; margin: 10px 0; display: grid; gap: 8px; }
.person textarea { min-height: 110px; }
.common { min-height: 150px; }
.chip[aria-pressed=true] { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
.back { position: fixed; inset: 0; z-index: 9; background: rgba(0,0,0,.5); display: flex; align-items: flex-end; justify-content: center; }
.sheet { width: 100%; max-width: 640px; max-height: 92vh; overflow: auto; background: var(--card-background-color);
  border-radius: 20px 20px 0 0; padding: 16px 16px calc(24px + env(safe-area-inset-bottom)); }
.sheet h2 { margin: 0; font-size: 20px; font-weight: 500; }
.option { border: 1px solid var(--divider-color); border-radius: 16px; overflow: hidden; margin: 12px 0; }
.option .photo { display: block; width: 100%; height: 150px; object-fit: cover; background: var(--secondary-background-color); }
.option .body { padding: 12px; }
.option h3 { margin: 4px 0; font-size: 17px; font-weight: 500; }
.tag { display: inline-block; font-size: 12px; padding: 2px 8px; border-radius: 8px; margin-right: 6px; background: var(--secondary-background-color); }
.warn { border-left: 4px solid var(--warning-color); padding: 6px 10px; margin: 8px 0; background: var(--secondary-background-color); }
.error { border-left: 4px solid var(--error-color); padding: 10px; margin: 10px 0; background: var(--secondary-background-color); }
ul { margin: 6px 0; padding-left: 20px; }
input, textarea { width: 100%; font: inherit; font-size: 16px; color: inherit; padding: 10px; border-radius: 10px;
  border: 1px solid var(--divider-color); background: var(--primary-background-color); }
a { color: var(--primary-color); }
@media (min-width: 700px) { .back { align-items: center; } .sheet { border-radius: 20px; } }
`;

class MonsieurPlanner extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.page = 0;
    this.data = null;
    this.error = "";
    this.sheet = null;   // {kind: suggest | meal | profile | clear, ...}
    this.walk = null;    // remaining days of "Projít týden"
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) { this.draw(); this.load(); }
  }

  connectedCallback() {
    this._key = (e) => { if (e.key === "Escape" && this.sheet && !this.sheet.busy && !this.sheet.dirty) this.close(); };
    window.addEventListener("keydown", this._key);
    // Meals are also planned on the robot, in the app and by the agent.
    this._fresh = () => {
      if (!document.hidden && this.data && !this.sheet && Date.now() - this._loaded > 20000) this.load();
    };
    document.addEventListener("visibilitychange", this._fresh);
    window.addEventListener("focus", this._fresh);
    this._timer = setInterval(this._fresh, 300000);
    this._fresh();
  }

  disconnectedCallback() {
    window.removeEventListener("keydown", this._key);
    document.removeEventListener("visibilitychange", this._fresh);
    window.removeEventListener("focus", this._fresh);
    clearInterval(this._timer);
  }

  ws(name, args = {}) { return this._hass.callWS({ type: `monsieur_cuisine/planner/${name}`, ...args }); }

  async load() {
    this._loaded = Date.now();
    try { this.data = await this.ws("get"); this.error = ""; } catch (e) { this.error = e.message || String(e); }
    this.draw();
  }

  close() { this.sheet = null; this.walk = null; this.draw(); }

  // Runs a change with the sheet locked; a failed one stays open with its message.
  async run(text, job) {
    const sheet = this.sheet;
    Object.assign(sheet, { busy: text, error: "" });
    this.draw();
    try { await job(); } catch (e) { sheet.error = e.message || String(e); }
    sheet.busy = "";
    this.draw();
  }

  week() {
    return Array.from({ length: 7 }, (_, i) => addDays(this.data.today, this.page * 7 + i))
      .filter((d) => d <= addDays(this.data.today, this.data.days));
  }

  meals(date, slot) { return this.data.meals.filter((m) => m.date === date && (m.slot || null) === slot); }

  skipped(date, slot) { return this.data.skipped.includes(`${date}|${slot}`); }

  draw() {
    const scroll = this.shadowRoot.querySelector(".sheet")?.scrollTop || 0;
    this.shadowRoot.replaceChildren(el("style", {}, CSS), this.header(), this.main(), this.sheet ? this.overlay() : "");
    const sheet = this.shadowRoot.querySelector(".sheet");
    if (sheet) sheet.scrollTop = scroll;
  }

  header() {
    return el("header", {},
      el("button", { class: "icon", "aria-label": "Menu", onclick: () =>
        this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })) }, "☰"),
      el("h1", {}, "Jídelníček"),
      this.data && el("button", { class: "icon", "aria-label": "Obnovit", onclick: () => this.load() }, "↻"),
      this.data && el("button", { class: "icon", "aria-label": "O rodině",
        onclick: () => this.openProfile() }, "⚙"));
  }

  main() {
    if (!this.data) return el("main", {}, this.error ? el("div", { class: "error" }, this.error) : "Načítám…",
      this.error && el("button", { class: "ghost", onclick: () => this.load() }, "Zkusit znovu"));
    const days = this.week();
    const any = this.data.meals.some((m) => days.includes(m.date));
    return el("main", {},
      this.error && el("div", { class: "error" }, this.error),
      !this.data.ai && el("div", { class: "warn" }, "Chybí AI úloha (Anthropic → Claude AI Task), návrhy nepůjdou."),
      !this.data.profile && !this.data.people.length && el("div", { class: "warn" }, "Zatím nevím nic o rodině, návrhy se nekontrolují na diety ani věk dětí. ",
        el("button", { class: "ghost", onclick: () => this.openProfile() }, "Doplnit")),
      el("div", { class: "nav" },
        el("button", { class: "icon", "aria-label": "Předchozí týden", disabled: this.page === 0, onclick: () => { this.page--; this.draw(); } }, "‹"),
        el("strong", {}, `${shortDate(days[0])} – ${shortDate(days[days.length - 1])}`),
        el("button", { class: "icon", "aria-label": "Další týden", disabled: this.page === 3, onclick: () => { this.page++; this.draw(); } }, "›")),
      el("div", { class: "row", style: "margin-bottom:12px" },
        el("button", { class: "primary", disabled: !this.data.ai, onclick: () => this.startWalk() }, "Projít večeře"),
        any && el("button", { class: "ghost", onclick: () => { this.sheet = { kind: "clear" }; this.draw(); } }, "Vymazat týden")),
      days.map((d) => this.day(d)));
  }

  day(date) {
    return el("section", { class: "card" },
      el("h2", {}, dayName(date).replace(/^./, (c) => c.toUpperCase()), " ", el("span", {}, shortDate(date))),
      ["snidane", "obed", "vecere", null].map((slot) => {
        const meals = this.meals(date, slot);
        const rows = meals.map((m) => this.mealRow(m));
        if (!slot || slot === "snidane" || meals.length) return rows;
        const skip = this.skipped(date, slot);
        return el("button", { class: "slot add", onclick: () => this.openSuggest(date, slot) },
          el("span", { class: "grow" }, skip ? `${SLOTS[slot]}: vynecháno` : `+ ${SLOTS[slot]}`));
      }));
  }

  mealRow(m) {
    return el("button", { class: "slot", onclick: () => { this.sheet = { kind: "meal", meal: m }; this.draw(); } },
      picture(m.image_url, "thumb"),
      el("span", { class: "grow" }, el("div", {}, m.name),
        el("div", { class: "small" }, [m.slot ? SLOTS[m.slot] : "Bez určení", m.minutes && `${m.minutes} min`,
          m.who, (m.changes.length || m.warning) && "⚠ úpravy"].filter(Boolean).join(" · "))));
  }

  overlay() {
    const s = this.sheet;
    const body = { suggest: () => this.suggestSheet(s), meal: () => this.mealSheet(s), profile: () => this.profileSheet(s),
      clear: () => this.clearSheet(s) }[s.kind]();
    return el("div", { class: "back", onclick: (e) => { if (e.target === e.currentTarget && !s.busy && !s.dirty) this.close(); } },
      el("div", { class: "sheet", role: "dialog", "aria-modal": "true" }, body,
        s.error && el("div", { class: "error", role: "alert" }, s.error),
        s.busy && el("p", { role: "status" }, s.busy)));
  }

  title(text, sub) {
    return el("div", { class: "row" }, el("div", { class: "grow" }, el("h2", {}, text), sub && el("div", { class: "small" }, sub)),
      el("button", { class: "icon", "aria-label": "Zavřít", disabled: this.sheet.busy, onclick: () => this.close() }, "✕"));
  }

  openProfile() {
    this.sheet = { kind: "profile", text: this.data.profile, people: this.data.people.map((p) => ({ ...p })) };
    this.draw();
  }

  openSuggest(date, slot) {
    this.sheet = { kind: "suggest", date, slot, wish: "prekvap", audience: "rodina", text: "", options: null, seen: [],
      people: this.data.people.map((p) => p.id) };
    this.draw();
  }

  startWalk() {
    this.walk = this.week().filter((d) => !this.meals(d, "vecere").length && !this.skipped(d, "vecere"));
    this.nextInWalk();
  }

  nextInWalk() {
    const next = this.walk?.shift();
    if (next) this.openSuggest(next, "vecere"); else this.close();
  }

  chips(s, key, items) {
    return el("div", { class: "chips" }, items.map(([id, label]) => el("button", {
      class: "chip", "aria-pressed": String(s[key] === id), disabled: s.busy,
      onclick: () => { s[key] = id; if (key !== "slot") s.options = null; this.draw(); } }, label)));
  }

  who(s) {
    if (!this.data.people.length) return this.chips(s, "audience", [["rodina", "Celá rodina"], ["dospeli", "Jen dospělí"]]);
    return el("div", { class: "chips" }, this.data.people.map((p) => el("button", {
      class: "chip", "aria-pressed": String(s.people.includes(p.id)), disabled: s.busy,
      onclick: () => {
        s.people = s.people.includes(p.id) ? s.people.filter((id) => id !== p.id) : [...s.people, p.id];
        // Offers were checked for other people.
        s.options = null; s.seen = []; this.draw();
      } }, s.people.includes(p.id) ? `✓ ${p.name}` : p.name)));
  }

  find(s) {
    return this.run("Hledám a kontroluji recepty, chvilku to trvá…", async () => {
      const result = await this.ws("suggest", { date: s.date, slot: s.slot, audience: s.audience, people: s.people, wish: s.wish,
        text: s.text.trim(), exclude: s.seen.slice(-100) });
      s.options = result.options;
      s.checked = result.checked;
      s.seen.push(...result.options.map((o) => o.id));
    });
  }

  suggestSheet(s) {
    return [
      this.title(`${SLOTS[s.slot]}, ${dayName(s.date)} ${shortDate(s.date)}`, this.walk && `Zbývá dnů: ${this.walk.length}`),
      this.chips(s, "slot", Object.entries(SLOTS)),
      el("div", { class: "small" }, "Kdo bude jíst"),
      this.who(s),
      el("div", { class: "small" }, "Na co je chuť"),
      this.chips(s, "wish", this.data.wishes.map((w) => [w.id, w.label])),
      el("input", { type: "text", maxlength: 80, value: s.text, disabled: s.busy, "aria-label": "Vlastní přání",
        placeholder: "Nebo napiš, třeba něco s krevetami",
        oninput: (e) => { s.text = e.target.value; s.seen = []; } }),
      s.options && !s.options.length && el("p", {}, s.text.trim() ? `Na přání „${s.text.trim()}“ jsem nic dalšího vhodného nenašla. Zkus ho napsat jinak nebo obecněji.` : "Nic vhodného jsem nenašla. Zkus jinou chuť."),
      (s.options || []).map((o) => this.option(s, o)),
      el("div", { class: "row", style: "margin-top:12px" },
        el("button", { class: s.options?.length ? "ghost" : "primary", disabled: s.busy || (this.data.people.length > 0 && !s.people.length), onclick: () => this.find(s) },
          s.options ? "Jiné návrhy" : "Navrhnout"),
        el("button", { class: "ghost", disabled: s.busy, onclick: () => this.skip(s) },
          this.skipped(s.date, s.slot) ? "Zrušit vynechání" : "Vynechat")),
    ];
  }

  option(s, o) {
    return el("article", { class: "option" }, picture(o.image_url, "photo"), el("div", { class: "body" },
      el("span", { class: "tag" }, "Odzkoušený"), o.translate && el("span", { class: "tag" }, "Přeložím z němčiny"),
      el("h3", {}, o.name),
      el("div", { class: "small" }, [o.minutes && `${o.minutes} min`, o.rating && `${o.rating} ★ (${o.ratings})`,
        o.official && "oficiální"].filter(Boolean).join(" · ")),
      o.why && el("p", {}, o.why),
      this.notes(o), !s.checked && el("div", { class: "warn" }, "Nezkontrolováno, chybí údaje o rodině."),
      el("div", { class: "row" },
        el("button", { class: "primary", disabled: s.busy, onclick: () => this.confirm(s, o) }, "Vybrat"),
        /^https:\/\//.test(o.url || "") && el("a", { href: o.url, target: "_blank", rel: "noopener noreferrer" }, "Celý recept"))));
  }

  notes(o) {
    return [o.warning && el("div", { class: "warn" }, o.warning),
      o.changes.length > 0 && el("div", {}, el("div", { class: "small" }, "Pro nás upravit"), el("ul", {}, o.changes.map((c) => el("li", {}, c))))];
  }

  confirm(s, o) {
    return this.run(o.translate ? "Překládám a ukládám do robota, může to trvat i minutu…" : "Zapisuji do jídelníčku…", async () => {
      const result = await this.ws("confirm", { recipe_id: o.id, date: s.date, slot: s.slot, audience: s.audience, people: s.people });
      await this.load();
      if (result.notes.length) {
        this.walk = null;
        this.sheet = { kind: "meal", meal: this.data.meals.find((m) => m.entry_id === result.entry_id), notes: result.notes };
      } else this.nextInWalk();
    });
  }

  skip(s) {
    return this.run("Ukládám…", async () => {
      await this.ws("skip", { date: s.date, slot: s.slot, skip: !this.skipped(s.date, s.slot) });
      await this.load();
      this.nextInWalk();
    });
  }

  mealSheet(s) {
    const m = s.meal;
    const save = (date, slot) => this.run("Ukládám…", async () => {
      await this.ws("change", { entry_id: m.entry_id, date, slot }); await this.load(); this.close();
    });
    const last = addDays(this.data.today, this.data.days);
    return [this.title(m.name, `${dayName(m.date)} ${shortDate(m.date)}`), this.notes(m),
      s.notes && el("div", { class: "warn" }, "Při překladu zkontroluj: ", el("ul", {}, s.notes.map((n) => el("li", {}, n)))),
      el("div", { class: "small", style: "margin-top:12px" }, "Jídlo dne"),
      el("div", { class: "chips" }, Object.entries(SLOTS).map(([id, label]) => el("button", { class: "chip", disabled: s.busy,
        "aria-pressed": String(m.slot === id), onclick: () => save(m.date, id) }, label))),
      el("div", { class: "small" }, "Přesunout na den"),
      el("input", { type: "date", min: this.data.today, max: last, value: m.date, disabled: s.busy, "aria-label": "Den",
        onchange: (e) => { if (e.target.value >= this.data.today && e.target.value <= last) save(e.target.value, m.slot || "vecere"); } }),
      el("div", { class: "row", style: "margin-top:16px" },
        el("button", { class: "danger", disabled: s.busy, onclick: () => this.run("Odebírám…", async () => {
          await this.ws("remove", { entry_ids: [m.entry_id] }); await this.load(); this.close(); }) }, "Odebrat z jídelníčku")),
      el("p", { class: "small" }, "Recept zůstane v robotu, zmizí jen z plánu.")];
  }

  clearSheet(s) {
    const days = this.week();
    const meals = this.data.meals.filter((m) => days.includes(m.date));
    return [this.title("Vymazat týden?", `${shortDate(days[0])} – ${shortDate(days[days.length - 1])}`),
      el("p", {}, `Z jídelníčku zmizí tato jídla (${meals.length}), i na robotu a v appce. Recepty zůstanou.`),
      el("ul", {}, meals.map((m) => el("li", {}, `${shortDate(m.date)} ${m.name}`))),
      el("button", { class: "danger", disabled: s.busy, onclick: () => this.run("Mažu…", async () => {
        await this.ws("remove", { entry_ids: meals.map((m) => m.entry_id) }); await this.load(); this.close(); }) }, "Vymazat")];
  }

  profileSheet(s) {
    const edit = (obj, key) => (e) => { obj[key] = e.target.value; s.dirty = true; };
    const split = !s.people.length && splitPeople(s.text);
    return [this.title("O rodině", "Kdo u vás jí a na co dát pozor"),
      split && split.people.length > 0 && el("div", { class: "warn" }, `V textu vidím osoby: ${split.people.map((p) => p.name).join(", ")}. `,
        el("button", { class: "ghost", disabled: s.busy, onclick: () => { Object.assign(s, split, { dirty: true }); this.draw(); } }, "Rozdělit na osoby")),
      s.people.map((p, i) => el("div", { class: "person" },
        el("input", { type: "text", maxlength: 40, value: p.name, disabled: s.busy, placeholder: "Jméno", "aria-label": "Jméno", oninput: edit(p, "name") }),
        el("label", { class: "small" }, "Datum narození (hlavně u dětí)",
          el("input", { type: "date", max: this.data.today, value: p.born, disabled: s.busy, onchange: (e) => {
            p.born = e.target.value; s.dirty = true;
            // The age from the old text would go stale next to the date.
            if (p.born) p.notes = p.notes.replace(/\n?- Věk: .*$/, "");
            this.draw(); } })),
        el("textarea", { maxlength: 3000, value: p.notes, disabled: s.busy, "aria-label": `Poznámky: ${p.name}`,
          placeholder: "Alergie, diety, co má a nemá rád", oninput: edit(p, "notes") }),
        el("button", { class: "danger", disabled: s.busy, onclick: () => { s.people.splice(i, 1); s.dirty = true; this.draw(); } }, "Odebrat osobu"))),
      el("button", { class: "ghost", disabled: s.busy || s.people.length >= 12, onclick: () => {
        s.people.push({ id: "", name: "", born: "", notes: "" }); s.dirty = true; this.draw(); } }, "+ Přidat osobu"),
      el("div", { class: "small", style: "margin-top:16px" }, "Společné pro všechny: pravidla pro děti, zvyklosti, rozpočet"),
      el("textarea", { class: "common", maxlength: 8000, value: s.text, disabled: s.busy, "aria-label": "Společné", oninput: edit(s, "text") }),
      el("p", { class: "small" }, "AI dostane jen údaje těch, které u jídla zaškrtneš, a místo data narození věk. Kontrola je pomůcka, u alergií vždy čti etiketu."),
      el("button", { class: "primary", disabled: s.busy, onclick: () => this.run("Ukládám…", async () => {
        if (s.people.some((p) => !p.name.trim())) throw new Error("U každé osoby vyplň jméno.");
        await this.ws("profile", { text: s.text, people: s.people.map(({ id, name, born, notes }) => ({ id, name, born, notes })) });
        await this.load(); this.close(); }) }, "Uložit")];
  }
}
if (!customElements.get("monsieur-planner")) customElements.define("monsieur-planner", MonsieurPlanner);
