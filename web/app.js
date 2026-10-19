"use strict";

// Stadium Pulse web UI. Plain JS: the server renders every matrix frame; this
// page only paints pixels, shows state and sends commands.

const W = 64, H = 32;
const $ = (id) => document.getElementById(id);
const TOKEN_KEY = "stadium-pulse-token";

let state = null;
let lastLighting = null;

// ---------------------------------------------------------------- helpers --
function storageGet(key) { try { return localStorage.getItem(key); } catch { return null; } }
function storageSet(key, value) { try { localStorage.setItem(key, value); } catch { /* ignore */ } }

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) node.setAttribute(k, v === true ? "" : v);
  }
  for (const child of children) if (child != null) node.append(child);
  return node;
}

function toast(message, bad = false) {
  const t = $("toast");
  t.textContent = message;
  t.className = bad ? "toast bad" : "toast";
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { t.hidden = true; }, 3500);
}

async function api(method, path, body) {
  const headers = { "Content-Type": "application/json" };
  const token = storageGet(TOKEN_KEY);
  if (token) headers["X-Admin-Token"] = token;
  const res = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  if (res.status === 401) {
    $("token-form").hidden = false;
    throw new Error("Admin token required");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail || data));
  return data;
}

function act(promise, okMessage) {
  return promise.then((r) => { if (okMessage) toast(okMessage); return r; })
    .catch((e) => toast(e.message, true));
}

const fmtTime = (iso) => iso ? new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" }) : "—";
const fmtStart = (iso) => new Date(iso).toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" });
const sideTeam = (game, side) => game ? (side === "home" ? game.home : game.away) : null;

// ----------------------------------------------------------------- matrix --
const matrix = $("matrix");
const mctx = matrix.getContext("2d");
let lastFrame = new Uint8Array(W * H * 3);

function sizeCanvas(canvas, cssHeightFromWidth) {
  const dpr = window.devicePixelRatio || 1;
  const w = Math.max(1, Math.round(canvas.clientWidth * dpr));
  const h = Math.max(1, Math.round(cssHeightFromWidth(canvas.clientWidth) * dpr));
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
}

function drawMatrix(bytes) {
  lastFrame = bytes;
  sizeCanvas(matrix, (w) => w / 2);
  const cell = matrix.width / W;
  const r = cell * 0.42;
  mctx.fillStyle = "#050607";
  mctx.fillRect(0, 0, matrix.width, matrix.height);
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      const i = (y * W + x) * 3;
      const red = bytes[i], green = bytes[i + 1], blue = bytes[i + 2];
      mctx.fillStyle = (red | green | blue) ? `rgb(${red},${green},${blue})` : "#15181d";
      mctx.beginPath();
      mctx.arc((x + 0.5) * cell, (y + 0.5) * cell, r, 0, Math.PI * 2);
      mctx.fill();
    }
  }
}

// ----------------------------------------------------------------- lights --
function renderLightsLayout() {
  const box = $("lights");
  box.replaceChildren();
  const { channels, edition } = state.lighting;
  $("lights-edition").textContent = `${edition} edition`;
  const game = state.view.game;
  const lamps = channels.filter((c) => c.kind === "lamp");
  const bases = lamps.filter((c) => c.name.startsWith("base_"));
  const others = lamps.filter((c) => !c.name.startsWith("base_"));

  if (others.length) {
    const row = el("div", { class: "lamp-row" });
    for (const c of others) {
      let label = c.label;
      const side = c.name.endsWith("_home") ? "home" : c.name.endsWith("_away") ? "away" : null;
      if (side && game && game.sport === "nhl") label += ` (${sideTeam(game, side).abbreviation})`;
      row.append(el("div", { class: "lamp" }, el("div", { class: "lamp-bulb", "data-lamp": c.name }), el("span", { text: label })));
    }
    box.append(row);
  }
  if (bases.length) {
    const diamond = el("div", { class: "diamond" });
    for (const c of bases) {
      diamond.append(el("div", { class: `lamp pos-${c.name.slice(5)}` },
        el("div", { class: "lamp-bulb base", "data-lamp": c.name }), el("span", { text: c.label })));
    }
    box.append(diamond);
  }
  for (const c of channels.filter((ch) => ch.kind === "strip")) {
    box.append(el("div", { class: "strip-wrap" },
      el("span", { class: "muted small", text: `${c.label} · ${c.length} LEDs` }),
      el("canvas", { class: "strip", "data-strip": c.name, "data-length": c.length })));
  }

  const effects = $("effects");
  effects.replaceChildren();
  for (const name of state.lighting.effects) {
    effects.append(el("button", { type: "button", class: "secondary", text: effectLabel(name, game),
      onclick: () => act(api("POST", "/api/lighting/effect", { effect: name })) }));
  }
  if (state.lighting.effects.length) {
    effects.append(el("button", { type: "button", class: "ghost", text: "Stop effects",
      onclick: () => act(api("POST", "/api/lighting/reset", {})) }));
  }
  drawLighting(lastLighting || state.lighting.frame);
}

function effectLabel(name, game) {
  const side = name.endsWith("_home") ? "home" : "away";
  const team = game ? sideTeam(game, side).abbreviation : side;
  const what = name.replace(/_(home|away)$/, "").replace(/_/g, " ");
  return `Test ${what} (${team})`;
}

function drawLighting(frame) {
  if (!frame) return;
  lastLighting = frame;
  for (const node of document.querySelectorAll("[data-lamp]")) {
    node.classList.toggle("on", !!frame.lamps[node.dataset.lamp]);
  }
  for (const canvas of document.querySelectorAll("canvas[data-strip]")) {
    const pixels = frame.strips[canvas.dataset.strip] || [];
    sizeCanvas(canvas, () => 22);
    const ctx = canvas.getContext("2d");
    const n = Number(canvas.dataset.length) || pixels.length || 1;
    const w = canvas.width / n;
    ctx.fillStyle = "#050607";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    for (let i = 0; i < n; i++) {
      const c = pixels[i] || "#000000";
      ctx.fillStyle = c === "#000000" ? "#15181d" : c;
      ctx.fillRect(i * w + w * 0.12, canvas.height * 0.15, Math.max(1, w * 0.76), canvas.height * 0.7);
    }
  }
  $("lights-error").hidden = !state?.lighting.error;
  $("lights-error").textContent = state?.lighting.error || "";
}

// ------------------------------------------------------------------ games --
const REASONS = {
  manual: "picked manually",
  favorite_live: "a favorite team is playing",
  live: "live game (no favorite playing)",
  favorite_recent_final: "a favorite's recent final",
  favorite_upcoming: "a favorite's next game",
  upcoming: "next upcoming game",
};

function renderGames() {
  const auto = state.selection.mode === "auto";
  $("auto-mode").checked = auto;
  $("selection-note").textContent = auto
    ? "Auto: favorites first, then any live game, then the next game. Picking a game switches to manual."
    : "Manual: this game stays on screen until you choose another or turn Auto back on.";
  const ref = state.view.ref;
  const favs = state.settings.favorite_teams;
  const box = $("games");
  box.replaceChildren();
  for (const sport of state.device.sports) {
    const cat = state.catalog[sport];
    if (!cat) continue;
    const isFav = (t) => (favs[sport] || []).includes(t.abbreviation.toUpperCase());
    const title = el("div", { class: "sport-title" }, el("span", { text: sport.toUpperCase() + (sport === state.device.primary_sport ? " · primary" : "") }),
      el("span", { class: "small", text: cat.health.freshness === "fresh" ? "" : cat.health.freshness + (cat.health.last_error ? ` – ${cat.health.last_error}` : "") }));
    const block = el("div", { class: "sport-block" }, title);
    if (!cat.games.length) block.append(el("p", { class: "muted small", text: "No games in the current window." }));
    for (const g of cat.games) {
      const selected = ref && ref.sport === sport && ref.game_id === g.id;
      const team = (t) => el("span", {}, el("span", { class: "swatch", "data-color": t.primary_color || "#888888" }),
        " ", t.abbreviation, isFav(t) ? el("span", { class: "star", text: " ★" }) : null);
      const live = ["in_progress", "break", "delayed"].includes(g.status);
      const score = g.home_score == null ? "" : ` ${g.away_score ?? "-"}–${g.home_score ?? "-"}`;
      const meta = g.status === "scheduled" || g.status === "pregame" ? fmtStart(g.scheduled_start) : (g.status_detail || g.status);
      const row = el("div", { class: "game" + (selected ? " selected" : "") },
        el("div", {},
          el("div", { class: "teams" }, team(g.away), el("span", { class: "muted", text: "@" }), team(g.home), el("span", { text: score })),
          el("div", { class: "meta" }, el("span", { class: live ? "status-live" : "", text: live ? "● LIVE " : "" }), meta)),
        selected ? el("span", { class: "muted small", text: "showing" })
          : el("button", { type: "button", class: "secondary", text: "Show",
            onclick: () => act(api("PUT", "/api/selection", { mode: "manual", sport, game_id: g.id })) }));
      block.append(row);
    }
    box.append(block);
  }
  for (const sw of box.querySelectorAll(".swatch")) sw.style.background = sw.dataset.color;
}

// -------------------------------------------------------------- simulation --
function renderSim() {
  const sim = state.simulation;
  $("sim-card").hidden = !sim.enabled;
  if (!sim.enabled) return;
  $("sim-autoplay").checked = sim.autoplay;
  if (document.activeElement !== $("sim-interval")) $("sim-interval").value = sim.interval;

  const target = simTarget();
  const info = target && sim.sports[target.sport]?.games[target.game_id];
  $("sim-step").textContent = info
    ? `${target.game_id}: step ${info.step + 1} of ${info.total_steps}${info.label ? " – " + info.label : ""}`
    : "The displayed game is not simulated.";
  $("sim-advance").disabled = $("sim-reset").disabled = !info;

  const outages = $("sim-outages");
  outages.replaceChildren(el("span", { class: "muted small", text: "Simulate outage:" }));
  for (const [sport, s] of Object.entries(sim.sports)) {
    const box = el("input", { type: "checkbox", checked: s.outage,
      onchange: (e) => act(api("POST", "/api/sim/outage", { sport, enabled: e.target.checked })) });
    outages.append(el("label", { class: "switch" }, box, el("span", { text: sport.toUpperCase() })));
  }
}

function simTarget() {
  const ref = state.view.ref;
  return ref && state.simulation.sports[ref.sport] ? ref : null;
}

// ------------------------------------------------------------- game state --
function renderState() {
  const dl = $("state-table");
  dl.replaceChildren();
  const { game, health, reason } = state.view;
  const add = (k, v) => {
    const unknown = v === null || v === undefined;
    dl.append(el("dt", { text: k }), el("dd", { class: unknown ? "unknown" : "", text: unknown ? "unknown" : String(v) }));
  };
  if (!game) { add("game", null); add("data", health.freshness); return; }
  add("game", `${game.away.name} @ ${game.home.name}`);
  add("status", `${game.status}${game.status_detail ? " – " + game.status_detail : ""}`);
  add("score", game.away_score == null && game.home_score == null ? null : `${game.away.abbreviation} ${game.away_score ?? "?"} – ${game.home.abbreviation} ${game.home_score ?? "?"}`);
  for (const [k, v] of Object.entries(game.details || {})) {
    if (k === "kind") continue;
    add(k.replace(/_/g, " "), v && typeof v === "object" ? Object.entries(v).map(([a, b]) => `${a}: ${b ?? "?"}`).join(", ") : v);
  }
  add("scoring plays", game.scoring_plays === null ? null : game.scoring_plays.length);
  add("data", `${health.source || ""} · ${health.freshness}`);
  add("last update", fmtTime(health.last_success));

  $("now-showing").textContent = `${game.away.abbreviation} @ ${game.home.abbreviation} · ${game.sport.toUpperCase()} — showing because: ${REASONS[reason] || reason}`;
  $("data-error").hidden = !health.last_error;
  $("data-error").textContent = health.last_error ? `Last error: ${health.last_error}` : "";
}

// ----------------------------------------------------------------- events --
function describe(e, game) {
  const team = game && e.game_id === game.id && e.side ? sideTeam(game, e.side).abbreviation : e.side;
  switch (e.type) {
    case "goal_scored": return `GOAL ${team}${e.goals > 1 ? ` ×${e.goals}` : ""}`;
    case "touchdown_scored": return `TOUCHDOWN ${team}`;
    case "field_goal_scored": return `FIELD GOAL ${team}`;
    case "runs_scored": return `${e.home_run ? "HOME RUN" : "RUN"} ${team} (+${e.runs})`;
    case "score_changed": return `Score ${e.previous_away}–${e.previous_home} → ${e.away_score}–${e.home_score}`;
    case "period_changed": return `Period ${e.previous} → ${e.period}`;
    case "inning_changed": return `${e.half === "top" ? "Top" : "Bottom"} ${e.inning}`;
    case "possession_changed": return `Possession → ${game && e.game_id === game.id ? sideTeam(game, e.possession).abbreviation : e.possession}`;
    case "field_position_changed": return `Ball ${e.previous} → ${e.yards_from_home_goal} yds from home goal`;
    case "base_occupancy_changed": return `Bases: ${["first", "second", "third"].filter((b) => e.bases[b]).join(", ") || "empty"}`;
    case "break_started": return `Break${e.label ? ": " + e.label : ""}`;
    case "game_started": return "Game started";
    case "game_final": return `Final ${e.away_score ?? "?"}–${e.home_score ?? "?"}`;
    default: return e.type;
  }
}

function renderEvents(events) {
  const list = $("events");
  list.replaceChildren();
  if (!events.length) { list.append(el("li", { class: "muted", text: "No events yet. Step a simulated game to see some." })); return; }
  for (const e of events) {
    const tag = "confirmed" in e ? el("span", { class: `tag tag-${e.confirmed ? "confirmed" : "inferred"}`, text: e.confirmed ? "confirmed" : "inferred" }) : null;
    list.append(el("li", {}, el("time", { text: fmtTime(e.at) }), el("span", { text: describe(e, state.view.game) }), tag));
  }
}

// --------------------------------------------------------------- settings --
function renderSettings(force = false) {
  const form = $("settings-form");
  if (!force && form.contains(document.activeElement)) return; // don't clobber typing
  const s = state.settings;
  const favs = $("fav-fields");
  favs.replaceChildren();
  for (const sport of state.device.sports) {
    favs.append(el("label", { text: `${sport.toUpperCase()} favorite teams` },
      el("input", { type: "text", "data-sport": sport, value: (s.favorite_teams[sport] || []).join(", "), placeholder: "e.g. BOS, NYR" })));
  }
  $("brightness").value = s.brightness;
  $("brightness-out").textContent = `${s.brightness}%`;
  $("football-orientation").value = s.football_orientation;
  $("goal-light").value = s.goal_light_seconds;
  $("celebration").value = s.celebration_seconds;
}

// ------------------------------------------------------------------ header --
function renderHeader() {
  const { device, view } = state;
  $("device-name").textContent = device.name;
  $("device-meta").textContent = `${device.edition} edition · v${device.version}`;
  const src = $("badge-source"), fresh = $("badge-fresh");
  src.textContent = view.health.source || "no source";
  src.className = "badge " + (view.health.source === "live" ? "badge-ok" : "badge-info");
  const f = view.health.freshness;
  fresh.textContent = { fresh: "data fresh", stale: "data stale", unavailable: "no data", no_game: "no game" }[f] || f;
  fresh.className = "badge " + ({ fresh: "badge-ok", stale: "badge-warn", unavailable: "badge-bad" }[f] || "");
}

function renderAll() {
  if (!state) return;
  renderHeader();
  renderLightsLayout();
  renderGames();
  renderSim();
  renderState();
  renderEvents(state.events);
  renderSettings();
}

// --------------------------------------------------------------- live link --
let ws = null, retry = 0;

function connect() {
  ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  ws.binaryType = "arraybuffer";
  ws.onopen = () => { retry = 0; setConn(true); };
  ws.onclose = () => { setConn(false); setTimeout(connect, Math.min(10000, 500 * 2 ** retry++)); };
  ws.onmessage = (msg) => {
    if (msg.data instanceof ArrayBuffer) { drawMatrix(new Uint8Array(msg.data)); return; }
    const m = JSON.parse(msg.data);
    if (m.type === "state") { state = m.data; renderAll(); }
    else if (m.type === "lighting") drawLighting(m.data);
    else if (m.type === "event" && state) { state.events = [m.data, ...state.events].slice(0, 25); renderEvents(state.events); }
  };
}

function setConn(on) {
  const b = $("badge-conn");
  b.textContent = on ? "connected" : "offline";
  b.className = "badge " + (on ? "badge-ok" : "badge-bad badge-off");
}

// Fallback refresh so stale/fresh badges update even if nothing is pushed.
setInterval(() => {
  if (document.hidden) return;
  fetch("/api/status").then((r) => r.json()).then((s) => { state = s; renderAll(); }).catch(() => {});
}, 15000);

// ---------------------------------------------------------------- wiring --
$("auto-mode").addEventListener("change", (e) => {
  if (e.target.checked) act(api("PUT", "/api/selection", { mode: "auto" }), "Auto selection on");
  else {
    const ref = state.view.ref;
    if (!ref) { e.target.checked = true; toast("Pick a game to switch to manual"); return; }
    act(api("PUT", "/api/selection", { mode: "manual", sport: ref.sport, game_id: ref.game_id }));
  }
});

$("sim-advance").addEventListener("click", () => {
  const t = simTarget();
  if (t) act(api("POST", "/api/sim/advance", { sport: t.sport, game_id: t.game_id }));
});
$("sim-reset").addEventListener("click", () => {
  const t = simTarget();
  if (t) act(api("POST", "/api/sim/reset", { sport: t.sport, game_id: t.game_id }), "Game restarted");
});
$("sim-autoplay").addEventListener("change", (e) =>
  act(api("POST", "/api/sim/autoplay", { enabled: e.target.checked, interval: Number($("sim-interval").value) || undefined })));
$("sim-interval").addEventListener("change", (e) =>
  act(api("POST", "/api/sim/autoplay", { enabled: $("sim-autoplay").checked, interval: Number(e.target.value) })));

$("brightness").addEventListener("input", (e) => { $("brightness-out").textContent = `${e.target.value}%`; });
$("settings-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const favorite_teams = {};
  for (const input of document.querySelectorAll("#fav-fields input")) {
    favorite_teams[input.dataset.sport] = input.value.split(/[\s,]+/).filter(Boolean);
  }
  act(api("PUT", "/api/settings", {
    favorite_teams,
    brightness: Number($("brightness").value),
    football_orientation: $("football-orientation").value,
    goal_light_seconds: Number($("goal-light").value),
    celebration_seconds: Number($("celebration").value),
  }).then((s) => { state.settings = s; document.activeElement.blur(); renderSettings(true); }), "Settings saved");
});
$("settings-reset").addEventListener("click", () =>
  act(api("POST", "/api/settings/reset", {}).then((s) => { state.settings = s; renderSettings(true); }), "Defaults restored"));

$("token-form").addEventListener("submit", (e) => {
  e.preventDefault();
  storageSet(TOKEN_KEY, $("token-input").value);
  $("token-form").hidden = true;
  toast("Token saved – try again");
});

window.addEventListener("resize", () => { drawMatrix(lastFrame); drawLighting(lastLighting); });
drawMatrix(lastFrame);
connect();
