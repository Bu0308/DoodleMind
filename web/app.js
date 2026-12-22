/* DoodleMind web page. The rules and the score live on the server (game.py);
   this file draws the screens, the canvas and the robot. */
import { ICONS } from "./icons.js";
import { robot as drawRobot, avatar, AVATARS } from "./robots.js";

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const icon = (n) => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${ICONS[n] || ""}</svg>`;
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const num = (n, d = 0) => Number(n).toLocaleString("en-US", { maximumFractionDigits: d });
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

async function api(path, body) {
  const headers = store.token ? { Authorization: "Bearer " + store.token } : {};
  const init = body === undefined ? { headers } : { method: "POST", headers: { ...headers, "Content-Type": "application/json" }, body: JSON.stringify(body) };
  let res;
  try { res = await fetch("/api" + path, init); } catch { throw new Error("Lost connection to the server."); }
  if (!res.ok) {
    let msg = "The AI hit an error, try again.";
    try { msg = (await res.json()).detail || msg; } catch { /* keep default */ }
    const err = new Error(typeof msg === "string" ? msg : "The AI hit an error, try again.");
    err.status = res.status;
    throw err;
  }
  return res.json();
}

const store = {
  get player() { return localStorage.getItem("dm.player") || ""; },
  set player(v) { localStorage.setItem("dm.player", v); },
  get token() { return localStorage.getItem("dm.token") || ""; },
  get account() { return localStorage.getItem("dm.account") || ""; },
  signIn(r) { localStorage.setItem("dm.token", r.token); localStorage.setItem("dm.account", r.name); },
  signOut() { localStorage.removeItem("dm.token"); localStorage.removeItem("dm.account"); },
  /* May the server save this player's drawings? */
  get keep() { return localStorage.getItem("dm.keep") !== "0"; },
  set keep(v) { localStorage.setItem("dm.keep", v ? "1" : "0"); },
  /* The doodle that stands for this player in a class room; a random one until they choose. */
  get avatar() {
    let a = localStorage.getItem("dm.avatar");
    if (!AVATARS.some((x) => x.id === a)) localStorage.setItem("dm.avatar", a = AVATARS[Math.floor(Math.random() * AVATARS.length)].id);
    return a;
  },
  set avatar(v) { localStorage.setItem("dm.avatar", v); },
  get muted() { return localStorage.getItem("dm.muted") === "1"; },
  set muted(v) { localStorage.setItem("dm.muted", v ? "1" : "0"); },
};
/* Who is playing: the signed-in account, else the typed name. */
const who = () => store.account || store.player || "Anonymous";
/* The daily words can be left and picked up again: this browser keeps one secret ticket per name and day. */
function dailyTicket() {
  const day = new Date().toDateString(), name = who().toLowerCase();
  let t;
  try { t = JSON.parse(localStorage.getItem("dm.daily")); } catch { /* start a new list */ }
  if (t?.day !== day) t = { day, names: {} };
  t.names[name] ??= Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
  localStorage.setItem("dm.daily", JSON.stringify(t));
  return t.names[name];
}
/* Without --lan the server answers only its own computer, so no link or code can reach a phone. */
const onlyHere = () => /^(localhost|127\.|\[::1\])/.test(new URL(META.lan_url || location.origin).hostname);
let META = { board: { rows: [] }, words: [], pool: 13800, lives: 3 };
let ME = null; // { points, rank } of the current player on the leaderboard
let RUN = null; // the last run: { id, player, gallery, summary }

/* Clipboard API first; the old textarea trick for pages without clipboard permission. */
async function copy(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch { /* fall back */ }
  const t = document.createElement("textarea");
  t.value = text; t.setAttribute("readonly", ""); t.style.cssText = "position:fixed;opacity:0";
  document.body.append(t); t.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch { ok = false; }
  t.remove();
  return ok;
}
function toast(text) {
  $(".toast")?.remove();
  const t = document.createElement("div");
  t.className = "toast"; t.role = "status"; t.textContent = text;
  document.body.append(t);
  setTimeout(() => t.remove(), 3200);
}

/* ------------------------------------------------------------------- sound */
let actx;
function tone(freq, dur, type = "triangle", when = 0, vol = 0.12) {
  if (store.muted) return;
  try {
    actx ??= new AudioContext();
    const t = actx.currentTime + when, o = actx.createOscillator(), g = actx.createGain();
    o.type = type; o.frequency.setValueAtTime(freq, t);
    g.gain.setValueAtTime(vol, t); g.gain.exponentialRampToValueAtTime(0.001, t + dur);
    o.connect(g).connect(actx.destination); o.start(t); o.stop(t + dur + 0.02);
  } catch { /* no audio */ }
}
const sfx = {
  start() { tone(523, 0.1); tone(784, 0.16, "triangle", 0.09); },
  ding() { tone(784, 0.1); tone(1047, 0.1, "triangle", 0.08); tone(1319, 0.28, "triangle", 0.16); },
  fail() { tone(330, 0.2, "sawtooth", 0, 0.06); tone(220, 0.38, "sawtooth", 0.16, 0.06); },
  tick() { tone(1250, 0.05, "square", 0, 0.03); },
  over() { tone(392, 0.2); tone(330, 0.2, "triangle", 0.18); tone(262, 0.45, "triangle", 0.36); },
  record() { [523, 659, 784, 1047, 784, 1047].forEach((f, i) => tone(f, 0.16, "triangle", i * 0.11)); },
};

/* ------------------------------------------------------------------- robot */
/* robots.js draws them; each mode has its own robot (SKIN) and every moment a face. */
let SKIN = "tictac";
const robot = (face, skin = SKIN) => drawRobot(face, skin);
const DOTS = `<svg class="think-dots" viewBox="0 0 120 58" aria-hidden="true"><circle cx="34" cy="10" r="8"/><circle cx="50" cy="32" r="6"/><circle cx="62" cy="50" r="4"/></svg>`;
const aiCol = (face, html, note = "", extra = "") =>
  `<div class="ai-col ${extra}"><div class="think" role="status" aria-live="polite" data-think>${html}</div>${DOTS}<div class="bot" data-bot>${robot(face)}</div>${note ? `<p class="ai-note">${note}</p>` : ""}</div>`;

function setAI(root, face, html, err = false) {
  const t = $("[data-think]", root);
  if (!t) return;
  clearTimeout(t.back); t.back = null; t.style.minHeight = ""; // this is news: nothing said before comes back
  speak(root, face, html, err);
}
function speak(root, face, html, err = false) {
  const t = $("[data-think]", root), bot = $("[data-bot]", root);
  if (t.innerHTML !== html || t.classList.contains("err") !== err) {
    t.innerHTML = html;
    t.className = "think" + (err ? " err" : "");
    void t.offsetWidth;
    t.classList.add("swap");
  }
  if (bot && $("svg", bot)?.dataset.face !== face) bot.innerHTML = robot(face);
}
/* A passing remark: what the robot said before comes back after a moment. The bubble keeps
   its height meanwhile, so nothing under the pointer moves. */
function remark(root, html, act = "nod", face = "cho", ms = 2600) {
  const t = $("[data-think]", root), bot = $("[data-bot]", root);
  if (!t || t.classList.contains("err")) return;
  if (!t.back) t.before = [$("svg", bot).dataset.face, t.innerHTML];
  clearTimeout(t.back);
  t.style.minHeight = `${t.offsetHeight}px`;
  if (t.innerHTML !== `<span>${html}</span>`) { speak(root, face, `<span>${html}</span>`); move(bot, act); }
  t.back = setTimeout(() => { t.back = null; if (t.isConnected) speak(root, ...t.before); }, ms);
}
/* One short movement: nod, shake, jump, wave, or use, which is different for every robot. */
function move(bot, act) {
  if (!bot || !act) return;
  delete bot.dataset.do; void bot.offsetWidth;
  bot.dataset.do = act;
  clearTimeout(bot.done);
  bot.done = setTimeout(() => delete bot.dataset.do, 1500);
}
/* The robot looks at the pointer, the finger, the pen or the field being typed in. */
let lastLook = 0;
function lookAt(x, y) {
  if (reduced) return;
  lastLook = performance.now();
  for (const bot of $$("[data-bot]")) {
    const r = bot.getBoundingClientRect();
    if (!r.width) continue;
    const dx = x - (r.left + r.width / 2), dy = y - (r.top + r.height * 0.38), d = Math.hypot(dx, dy) || 1, k = Math.min(1, d / 160);
    bot.style.setProperty("--gx", `${(dx / d) * k * 5}px`);
    bot.style.setProperty("--gy", `${(dy / d) * k * 4}px`);
    bot.style.setProperty("--turn", `${(dx / d) * k * 3}deg`);
  }
}
let looking = 0;
const follow = (e) => { cancelAnimationFrame(looking); looking = requestAnimationFrame(() => lookAt(e.clientX, e.clientY)); };
addEventListener("pointermove", follow, { passive: true });
addEventListener("pointerdown", follow, { passive: true });
const lookAtField = (e) => {
  if (!e.target.matches?.("input:not([type=checkbox]), select")) return;
  const r = e.target.getBoundingClientRect(), text = e.target.value?.length || 0;
  lookAt(Math.min(r.right, r.left + 16 + text * 10), r.top + r.height / 2);
};
addEventListener("focusin", lookAtField);
addEventListener("input", lookAtField);
/* Left alone, the robot now and then looks around or plays with what it holds. */
setInterval(() => {
  if (reduced || document.hidden || performance.now() - lastLook < 6000) return;
  const bot = $$("[data-bot]")[0], r = bot?.getBoundingClientRect();
  if (!r?.width) return;
  const t = lastLook;
  lookAt(r.left + r.width / 2 + (Math.random() - 0.5) * 500, r.top + (Math.random() - 0.3) * 300);
  lastLook = t;
  if (Math.random() < 0.5) move(bot, "use");
}, 4200);

/* What the robot has to say about the choices on a page. rules: [selector, when, answer];
   when: "point" (mouse over it, or a tap), "pick" (a box or list changed) or "type";
   answer(element) gives [words, movement, face] or nothing. quiet(): true while the robot is busy. */
let talk = null; // the conversation of the page on screen; route() ends it
function chatty(root, rules, quiet = () => false) {
  talk = new AbortController();
  talk.quiet = quiet;
  const on = (type, when, ms) => root.addEventListener(type, (e) => {
    if (quiet()) return;
    for (const [sel, w, answer] of rules) {
      const el = w === when && e.target.closest?.(sel);
      if (!el || (type === "pointerover" && (e.pointerType !== "mouse" || el.contains(e.relatedTarget)))) continue;
      const a = answer(el);
      if (a) remark(root, a[0], a[1], a[2], ms);
      return;
    }
  }, { signal: talk.signal });
  on("pointerover", "point", 2200);
  on("click", "point", 2600);
  on("change", "pick", 3000);
  on("input", "type", 3000);
}
const MODE_TALK = {
  "#/": ["That's me! 3 hearts, 20 seconds a word.", "use"], "#/daily": ["Ten words, the same for everyone today.", "nod"],
  "#/levels": ["50 levels. How far will you get?", "nod"], "#/room": ["Play with your whole class!", "jump", "vui"],
  "#/free": ["No clock there. Draw what you like.", "nod"], "#/ai-draws": ["My turn to draw!", "jump", "vui"], "#/ai-thinks": ["Want to look inside my head?", "nod", "sap-ra"],
};
/* The same small talk on every menu page: modes, the name, saving drawings. */
const SMALL_TALK = [
  [".tabs a, .nav a", "point", (a) => a.getAttribute("aria-current") ? null : MODE_TALK[a.getAttribute("href")]],
  ["a[href='#/badges']", "point", () => ["Come and see your badges.", "nod"]],
  ["[data-name], #pn", "type", (i) => i.value.trim() ? [`Hi <b>${esc(i.value.trim())}</b>!`, "wave", "chao"] : ["What should I call you?", "nod"]],
  ["[data-keep]", "pick", (b) => b.checked ? ["Thanks! Your drawings help to test me.", "jump", "vui"] : ["OK, I won't save your drawings.", "nod"]],
];

const nm = (g) => esc(g.en);
const Nm = (g) => esc(g.en.charAt(0).toUpperCase() + g.en.slice(1));
/* Face and words of the robot for a list of guesses. Same steps as the design:
   no ink → cho, first guess under 25 % → boi-roi, under 50 % → nghi, from 50 % → sap-ra, right word → vui.
   near: the right word is among the guesses but does not count yet. Only then does the robot say it is close;
   being sure of a wrong word is no reason to cheer the player on. */
function readGuesses(g, word, near = false) {
  if (!g || !g.length) return ["cho", "<span>Waiting for you to draw…</span>"];
  const [a, b, c, d] = g;
  if (word && a.en === word) return ["vui", `<span><b>${Nm(a)}</b>! Did I get it?</span>`];
  if (!word && a.p >= 0.8) return ["vui", `<span>That has to be <b>${nm(a)}</b>!</span>`];
  if (near) return ["sap-ra", `<span>Hmm… <b>${nm(a)}</b>?</span><small>Getting warm! Add a detail or two.</small>`];
  if (word && a.p >= 0.5) return ["nghi", `<span>Is it <b>${nm(a)}</b>?</span><small>If not, show me more!</small>`];
  if (a.p >= 0.5) return ["sap-ra", `<span>Oh! Looks like <b>${nm(a)}</b>…</span>`];
  if (a.p >= 0.25 && b) return ["nghi", `<span>Hmm… <b>${nm(a)}</b>?<br>Or maybe <b>${nm(b)}</b>?</span>${c ? `<small>Could also be: ${[c, d].filter(Boolean).map(nm).join(", ")}…</small>` : ""}`];
  return ["boi-roi", `<span>Hmm… <b>${nm(a)}</b>?</span><small>Not so sure…</small>`];
}

/* ------------------------------------------------------------------ canvas */
const PEN = "#1f2937";
const LIVE_MS = 700; // how often the AI may look while the pen is still down
const HINT = (text) => `<div class="hint">${icon("pencil")}<span>${text}</span></div>`;

class Pad {
  /* onStroke: the drawing changed and the pen is up. onLive: the pen is still down; asked every LIVE_MS while it moves. */
  constructor(el, { onStroke = null, onLive = null, readonly = false, hint = "Draw your first stroke here" } = {}) {
    this.el = el; this.cv = $("canvas", el); this.cv.width = this.cv.height = 600;
    this.ctx = this.cv.getContext("2d"); this.strokes = []; this.tool = "pen"; this.cur = null;
    this.onStroke = onStroke; this.onLive = onLive; this.version = 0; this.isLocked = false; this.hint = hint;
    el.classList.toggle("readonly", readonly);
    this.showHint(true);
    if (readonly) return;
    el.addEventListener("pointerdown", (e) => this.down(e));
    el.addEventListener("pointermove", (e) => this.move(e));
    el.addEventListener("pointerup", () => this.up());
    el.addEventListener("pointercancel", () => this.up());
  }
  get locked() { return this.isLocked; }
  /* Locking also ends a stroke in progress, so it cannot run on into the next word. */
  set locked(on) { this.isLocked = on; if (on) this.drop(); }
  drop() { this.cur = null; clearTimeout(this.live); this.live = null; }
  changed() {
    this.version++;
    this.live ??= setTimeout(() => { this.live = null; if (this.cur) this.onLive?.(); }, LIVE_MS);
  }
  showHint(on) {
    $(".hint", this.el)?.remove();
    if (on && this.hint) this.el.insertAdjacentHTML("beforeend", HINT(this.hint));
  }
  pos(e) { const b = this.cv.getBoundingClientRect(); return [(e.clientX - b.left) * 600 / b.width, (e.clientY - b.top) * 600 / b.height]; }
  down(e) {
    if (this.locked || e.button > 0) return;
    e.preventDefault();
    try { this.el.setPointerCapture(e.pointerId); } catch { /* synthetic pointer */ }
    this.cur = { tool: this.tool, pts: [this.pos(e)] };
    this.strokes.push(this.cur); this.showHint(false); this.paint(this.cur); this.changed();
  }
  move(e) {
    if (!this.cur) return;
    const co = e.getCoalescedEvents?.();
    const evs = co?.length ? co : [e];
    for (const ev of evs) {
      const p = this.pos(ev), q = this.cur.pts.at(-1);
      if (Math.hypot(p[0] - q[0], p[1] - q[1]) < 1.5) continue;
      this.cur.pts.push(p); this.segment(this.cur.tool, q, p); this.changed();
    }
  }
  up() {
    if (!this.cur) return;
    this.drop();
    if (!this.hasInk()) this.showHint(true);
    this.onStroke?.();
  }
  style(tool) {
    const c = this.ctx;
    c.globalCompositeOperation = tool === "eraser" ? "destination-out" : "source-over";
    c.strokeStyle = c.fillStyle = PEN; c.lineWidth = tool === "eraser" ? 34 : 10; c.lineCap = "round"; c.lineJoin = "round";
  }
  segment(tool, a, b) { const c = this.ctx; this.style(tool); c.beginPath(); c.moveTo(...a); c.lineTo(...b); c.stroke(); }
  paint(s) {
    const c = this.ctx; this.style(s.tool);
    if (s.pts.length === 1) { c.beginPath(); c.arc(s.pts[0][0], s.pts[0][1], c.lineWidth / 2, 0, 7); c.fill(); return; }
    c.beginPath(); c.moveTo(...s.pts[0]); for (const p of s.pts.slice(1)) c.lineTo(...p); c.stroke();
  }
  redraw() { this.ctx.globalCompositeOperation = "source-over"; this.ctx.clearRect(0, 0, 600, 600); for (const s of this.strokes) this.paint(s); }
  undo() { if (!this.strokes.length || this.locked) return; this.drop(); this.version++; this.strokes.pop(); this.redraw(); if (!this.hasInk()) this.showHint(true); this.onStroke?.(); }
  clear() { this.drop(); this.version++; this.strokes = []; this.redraw(); this.showHint(true); }
  hasInk() { return this.strokes.some((s) => s.tool === "pen"); }
  png() { return this.cv.toDataURL("image/png"); }
  snapshot() {
    const c = document.createElement("canvas"); c.width = c.height = 240;
    const x = c.getContext("2d"); x.fillStyle = "#fff"; x.fillRect(0, 0, 240, 240); x.drawImage(this.cv, 0, 0, 240, 240);
    return c.toDataURL("image/png");
  }
  /* Draw Quick, Draw! strokes (0..255) like doodle.render(): centred, only the first part of the ink. */
  drawQuick(strokes, fraction = 1) {
    const c = this.ctx, total = strokes.reduce((n, [xs]) => n + xs.length, 0);
    let budget = Math.max(1, Math.ceil(total * fraction));
    const pad = 47, scale = (600 - 2 * pad) / 255;
    const xs = strokes.flatMap(([x]) => x), ys = strokes.flatMap(([, y]) => y);
    const dx = (255 - Math.max(...xs) - Math.min(...xs)) / 2 * scale, dy = (255 - Math.max(...ys) - Math.min(...ys)) / 2 * scale;
    c.globalCompositeOperation = "source-over"; c.clearRect(0, 0, 600, 600);
    c.strokeStyle = c.fillStyle = PEN; c.lineWidth = 11; c.lineCap = "round"; c.lineJoin = "round";
    for (const [sx, sy] of strokes) {
      if (budget <= 0) break;
      const pts = sx.map((x, i) => [pad + dx + x * scale, pad + dy + sy[i] * scale]).slice(0, budget);
      budget -= pts.length;
      c.beginPath();
      if (pts.length === 1) { c.arc(pts[0][0], pts[0][1], 5.5, 0, 7); c.fill(); continue; }
      c.moveTo(...pts[0]); for (const p of pts.slice(1)) c.lineTo(...p); c.stroke();
    }
  }
}

const canvasHtml = (label = "Drawing canvas") => `<div class="canvas" data-pad><canvas role="img" aria-label="${label}"></canvas></div>`;
const toolsHtml = () => `<div class="tools" role="toolbar" aria-label="Drawing tools">
  <button class="icon-btn" data-tool="pen" aria-pressed="true" aria-label="Pen" title="Pen">${icon("pencil")}</button>
  <button class="icon-btn" data-tool="eraser" aria-pressed="false" aria-label="Eraser" title="Eraser">${icon("eraser")}</button>
  <button class="icon-btn" data-act="undo" aria-label="Undo" title="Undo (Z)">${icon("undo-2")}</button>
  <span class="spacer"></span>
  <button class="btn sm" data-act="clear" aria-label="Clear">${icon("trash-2")}<span>Clear</span></button></div>`;
function bindTools(root, pad) {
  for (const b of $$("[data-tool]", root)) b.onclick = () => {
    pad.tool = b.dataset.tool;
    for (const o of $$("[data-tool]", root)) o.setAttribute("aria-pressed", String(o === b));
  };
  $("[data-act=undo]", root).onclick = () => pad.undo();
  $("[data-act=clear]", root).onclick = () => { if (pad.locked) return; pad.clear(); pad.onStroke?.(); };
}
/* Send the newest drawing; if the player draws while the AI is busy, only the newest one goes next.
   go.live() is for a stroke still being drawn: a bonus look, left out when the AI is slow. */
function latest(send) {
  let busy = false, again = false, took = 0, ended = 0;
  async function go() {
    if (busy) { again = true; return; }
    busy = true;
    const t = performance.now();
    try { await send(); } finally {
      ended = performance.now(); took = ended - t; busy = false;
      if (again) { again = false; go(); }
    }
  }
  go.live = () => { if (!busy && performance.now() - ended > 3 * took) go(); };
  return go;
}

/* ------------------------------------------------------------ shared frame */
const MODES = [["#/", "timer", "Challenge"], ["#/daily", "calendar", "Daily"], ["#/levels", "flag", "Levels"], ["#/room", "users", "Room"],
  ["#/free", "brush", "Free draw", "x"], ["#/ai-draws", "wand-sparkles", "AI draws", "x"], ["#/ai-thinks", "eye", "AI thinks", "x"]];
const muteBtn = () => `<button class="icon-btn" data-mute aria-label="${store.muted ? "Sound on" : "Sound off"}" title="${store.muted ? "Sound on" : "Sound off"}">${icon(store.muted ? "volume-x" : "volume-2")}</button>`;
function topbar(active) {
  const best = ME?.points != null ? ` · Best ${num(ME.points)}` : "";
  const chip = store.account
    ? `<a class="chip" href="#/account" title="Your account">${icon("user-round")}<span class="nm">${esc(store.account)}</span>${best}</a>`
    : `<a class="chip" href="#/account">${icon("log-in")}<span>Sign in</span></a>`;
  return `<header class="topbar"><a class="logo" href="#/" aria-label="DoodleMind, home"><img class="logo-mark" src="mark.png" alt="" width="44" height="44"><span class="logo-text">Doodle<span class="mind">Mind</span></span></a>
  <nav class="nav" aria-label="Modes">${MODES.map(([h, i, t, x]) => `<a href="${h}" title="${t}" class="${x || ""}" ${h === active ? 'aria-current="page"' : ""}>${icon(i)}<span>${t}</span></a>`).join("")}</nav>
  <span class="spacer"></span>${chip}<a class="icon-btn" href="#/badges" title="Badges" aria-label="Badges" ${active === "#/badges" ? 'aria-current="page"' : ""}>${icon("award")}</a>${muteBtn()}</header>`;
}
function boardHtml(board, title = "Leaderboard") {
  const rows = board?.rows || [];
  const body = rows.length
    ? rows.map((r, i) => `<div class="b-row ${i === 0 ? "first" : ""} ${r.me ? "me" : ""}"><span class="rank">${i + 1}</span><span class="nm">${esc(r.name)}${r.account ? `<span class="acct-badge" title="Registered account" aria-label="registered account">${icon("user-round")}</span>` : ""}</span><span class="pt">${num(r.points)}</span></div>`).join("")
    : `<p class="muted">Nobody has played yet. Be the first!</p>`;
  const mine = board?.rank && board.rank > rows.length ? `<p class="muted" style="font-size:16px">You are ranked ${board.rank} of ${board.players}.</p>` : "";
  return `<section class="sheet board"><h3>${icon("trophy")}${title}</h3>${body}${mine}</section>`;
}
async function loadMe() {
  try {
    const b = await api("/board?me=" + encodeURIComponent(who()));
    ME = b.me_points != null ? { points: b.me_points, rank: b.rank } : null;
    return b;
  } catch { return null; }
}

/* -------------------------------------------------------------------- home */
function home(root) {
  root.innerHTML = `<div class="home"><div class="book">
  <nav class="tabs" aria-label="Modes">${MODES.map(([h, i, t]) => `<a href="${h}" title="${t}" ${h === "#/" ? 'aria-current="page"' : ""}>${icon(i)}<span>${t}</span></a>`).join("")}</nav>
  <div class="spread">
    <section class="page left">
      <div class="row"><a class="logo" href="#/"><img class="logo-mark" src="mark.png" alt="" width="44" height="44"><span>Doodle<span class="mind">Mind</span></span></a><span class="spacer"></span>${muteBtn()}</div>
      <h1 class="home-h1">You draw, <span class="scribble-under">AI guesses!</span></h1>
      ${aiCol("chao", `<span>Hi! Draw anything and I'll take a guess.</span><small>I know 345 things, from a cat to the Eiffel Tower.</small>`, "", "compact hello")}
      ${store.account
        ? `<p class="acct-line">${icon("user-round")}<span>You are playing as <b>${esc(store.account)}</b>.</span> <a href="#/account">Change</a></p>`
        : `<form class="field" data-form><label for="pn">Your name or team</label>
        <input id="pn" class="input" maxlength="24" autocomplete="nickname" placeholder="For example: Team 1" value="${esc(store.player)}"></form>`}
      <div class="row"><button class="btn primary big" data-go>${icon("play")}Play now</button><span class="muted" data-kbd>or press <kbd>Space</kbd></span></div>
      <div class="home-meta"><p class="best-line" data-best></p><p class="best-line"><a href="#/badges" data-badges>${icon("award")}<span>Badges</span></a></p></div>
      ${store.account ? "" : `<p class="acct-line muted">Want to keep your name and best score? <a href="#/account?signup">Create an account</a> or <a href="#/account">sign in</a>. Optional.</p>`}
      ${keepBox()}
    </section>
    <section class="page">
      <h2 class="home-h2">How to play</h2>
      <ol class="rules">
        <li>You get a word, for example <span class="hl">bicycle</span>. Draw it.</li>
        <li>The faster the AI gets it, the more points you score.</li>
        <li>3 words in a row: your points multiply, up to <b>x3</b>.</li>
        <li>You have <b>3 hearts</b>. Running out of time or skipping costs 1.</li>
        <li>Each word solved takes 1 second off the clock.</li>
      </ol>
      <div data-board>${boardHtml(META.board)}</div>
      ${META.lan_url ? `<p class="lan">${icon("wifi")}<span>Friends on the same Wi-Fi can open <b>${esc(META.lan_url)}</b> to share this leaderboard.</span></p>` : ""}
    </section>
  </div></div></div>`;
  const input = $("#pn", root);
  const showBest = (b) => {
    const el = $("[data-best]", root);
    if (!el) return; // the player already left the home page
    el.innerHTML = b?.me_points != null
      ? `${icon("trophy")}<span>Your best: <b>${num(b.me_points)}</b>${b.rank ? ` · rank ${b.rank}` : ""}</span>`
      : `<span class="muted">No best score yet. Play your first run!</span>`;
    if (b) $("[data-board]", root).innerHTML = boardHtml(b);
  };
  chatty(root, [["[data-go]", "point", () => ["Ready? Show me what you can draw!", "use", "sap-ra"]], ...SMALL_TALK]);
  loadMe().then(showBest);
  api("/badges?me=" + encodeURIComponent(who())).then((d) => {
    const a = $("[data-badges] span", root);
    if (a && !d.guest) a.textContent = `Badges: ${d.badges.filter((b) => b.earned).length} of ${d.badges.length}`;
  }).catch(() => {});
  const onMe = (e) => showBest(e.detail);
  addEventListener("dm:me", onMe);
  let t;
  input?.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { store.player = input.value.trim(); loadMe().then(showBest); }, 350); });
  const go = () => { if (input) store.player = input.value.trim(); RUN = null; location.hash = "#/play"; };
  $("[data-go]", root).onclick = go;
  if (input) $("[data-form]", root).onsubmit = (e) => { e.preventDefault(); go(); };
  const key = (e) => { if (e.code === "Space" && !e.target.closest("input, textarea, button, a")) { e.preventDefault(); go(); } };
  addEventListener("keydown", key);
  if (matchMedia("(pointer: coarse)").matches) $("[data-kbd]", root).remove();
  return () => { removeEventListener("keydown", key); removeEventListener("dm:me", onMe); };
}

/* ----------------------------------------------------------------- account */
function account(root) {
  const signedIn = store.account;
  let mode = location.hash.includes("signup") ? "up" : "in";
  root.innerHTML = `${topbar("")}<main class="wrap auth-wrap"><section class="sheet auth" data-auth></section></main>`;
  const box = $("[data-auth]", root);
  if (signedIn) {
    box.innerHTML = `${aiCol("chao", `<span>Hi <b>${esc(signedIn)}</b>!</span><small>${ME?.points != null ? `Your best: ${num(ME.points)} points.` : "You have no best score yet."}</small>`, "", "compact")}
      <p>The name <b>${esc(signedIn)}</b> is yours: nobody else can play under it, and your best score stays with you.</p>
      <div class="row"><a class="btn primary" href="#/play">${icon("play")}Play now</a><button class="btn" data-out>${icon("log-out")}Sign out</button></div>`;
    $("[data-out]", root).onclick = async () => { store.signOut(); ME = null; await loadMe(); toast("Signed out."); location.hash = "#/"; };
    return;
  }
  const eyesShut = ["I'm not looking!", "nod", "ngu"];
  chatty(root, [["[name=password]", "type", () => eyesShut], ["[name=name]", "type", (i) => i.value.trim() ? [`<b>${esc(i.value.trim())}</b>? Nice name.`, "nod"] : null], ...SMALL_TALK]);
  const draw = () => {
    const up = mode === "up";
    box.innerHTML = `<div class="seg" role="tablist" aria-label="Sign in or create an account">
        <button role="tab" aria-selected="${!up}" data-mode="in">${icon("log-in")}Sign in</button>
        <button role="tab" aria-selected="${up}" data-mode="up">${icon("user-round")}Create account</button></div>
      ${aiCol(up ? "cho" : "chao", up ? `<span>Create an account to keep your name.</span><small>Your best score stays yours, and nobody can play under your name.</small>` : `<span>Welcome back!</span>`, "", "compact")}
      <form class="auth-form" data-f novalidate>
        <div class="field"><label for="an">Player name</label><input id="an" class="input" name="name" maxlength="24" autocomplete="username" required value="${esc(store.player)}" placeholder="For example: Team 1"></div>
        <div class="field"><label for="ap">Password</label><input id="ap" class="input" name="password" type="password" autocomplete="${up ? "new-password" : "current-password"}" required ${up ? 'minlength="6"' : ""}>${up ? `<small class="muted">At least 6 characters. Make up a new one: the game sends it over the Wi-Fi without encryption.</small>` : ""}</div>
        <p class="form-err" data-err role="alert" hidden></p>
        <button class="btn primary" type="submit">${up ? `${icon("user-round")}Create account` : `${icon("log-in")}Sign in`}</button>
      </form>
      <p class="muted">Rather not sign up? <a href="#/">Type a name and play</a>.</p>`;
    for (const b of $$("[data-mode]", box)) b.onclick = () => { mode = b.dataset.mode; draw(); $("#an", box).focus(); };
    const f = $("[data-f]", box), err = $("[data-err]", box);
    f.onsubmit = async (e) => {
      e.preventDefault();
      const name = f.name.value.trim(), password = f.password.value;
      const fail = (m, el) => { err.textContent = m; err.hidden = false; el?.focus(); };
      if (!name) return fail("Type a player name.", f.name);
      if (!password) return fail("Type a password.", f.password);
      if (up && password.length < 6) return fail("The password needs at least 6 characters.", f.password);
      const btn = $("button[type=submit]", f);
      btn.disabled = true; err.hidden = true;
      try {
        const r = await api(up ? "/auth/signup" : "/auth/login", { name, password });
        store.signIn(r); store.player = r.name;
        await loadMe();
        toast(up ? `Account ${r.name} created!` : `Hi ${r.name}!`);
        location.hash = "#/";
      } catch (e2) { fail(e2.message, f.password); }
      finally { btn.disabled = false; }
    };
  };
  draw();
}

/* -------------------------------------------------------------------- play */
const HEART = `<path d="M16 27C9 22 4 17.5 4 11.8 4 8 7 5 10.6 5c2.4 0 4.3 1.3 5.4 3.2C17.1 6.3 19 5 21.4 5 25 5 28 8 28 11.8 28 17.5 23 22 16 27z"/>`;
const RING = 2 * Math.PI * 40;
const timerHtml = () => `<div class="timer" data-timer role="timer"><svg viewBox="0 0 92 92" aria-hidden="true"><circle cx="46" cy="46" r="40" stroke="#e7e0d3" stroke-width="8" fill="var(--surface)"/>
  <circle class="arc" cx="46" cy="46" r="40" stroke="var(--primary)" stroke-width="8" fill="none" stroke-linecap="round" stroke-dasharray="${RING}" stroke-dashoffset="0"/></svg><b>–</b></div>`;

function play(root) {
  const player = who();
  const q = qs();
  const mode = q.has("daily") ? "daily" : q.has("level") ? "levels" : "challenge";
  const stage = Math.max(1, Math.min(50, parseInt(q.get("level"), 10) || 1));
  const back = { challenge: "#/", daily: "#/daily", levels: "#/levels" }[mode];
  const hearts = mode === "challenge";
  root.innerHTML = `${topbar(back)}<main class="wrap play">
  <div class="top">
    <div class="wordcard" data-word><span class="tape"></span><span class="lbl">Getting a word…</span><span class="word">…</span></div>
    <div class="hud"><div class="hearts" data-hearts></div><div class="score"><span data-score>0</span><small>points</small><span data-mult></span></div></div>
    <span class="spacer"></span>
    <button class="btn skip" data-skip title="${hearts ? "Skip this word, lose 1 heart" : "Skip this word"}">${icon("skip-forward")}<span>Skip${hearts ? `<span class="cost"> (−1 heart)</span>` : ""}</span></button>
    ${timerHtml()}
  </div>
  <div class="grid2">
    <div class="pad-col">${canvasHtml("Your drawing canvas")}${toolsHtml()}</div>
    ${aiCol("ngu", `<span>Waking up <span class="dots-wait"><i></i><i></i><i></i></span></span>`, "The AI guesses again after every stroke.")}
  </div></main>`;

  let alive = true, st = null, phase = "loading", deadline = 0, timeoutSent = false, lastSec = null, lives = META.lives;
  const gallery = [];
  const padEl = $("[data-pad]", root);
  let seen = -1; // the version of the drawing the AI last looked at
  const pad = new Pad(padEl, {
    onStroke: () => { if (phase === "draw") { if (!pad.hasInk()) setAI(root, "cho", "<span>Waiting for you to draw…</span>"); else guess(); } },
    onLive: () => { if (phase === "draw" && pad.hasInk()) guess.live(); },
  });
  bindTools(root, pad);
  pad.locked = true;
  $("[data-word] .lbl", root).textContent = "First word coming up…";

  const hud = (s, broke = false) => {
    if (s.max_lives) {
      $("[data-hearts]", root).innerHTML = Array.from({ length: s.max_lives }, (_, i) =>
        `<svg class="heart ${i < s.lives ? "" : "lost"} ${broke && i === s.lives ? "breaking" : ""}" viewBox="0 0 32 32" aria-hidden="true">${HEART}</svg>`).join("");
      $("[data-hearts]", root).setAttribute("aria-label", `${s.lives} hearts left`);
    } else {
      const total = s.total || (mode === "daily" ? 10 : 5);
      $("[data-hearts]", root).innerHTML = `<span class="pips">${Array.from({ length: total }, (_, i) =>
        `<i class="${gallery[i] ? (gallery[i].ok ? "ok" : "bad") : i === gallery.length && phase === "draw" ? "now" : ""}"></i>`).join("")}</span>`;
      $("[data-hearts]", root).setAttribute("aria-label", `${gallery.filter((g) => g.ok).length} of ${total} words guessed`);
    }
    $("[data-hearts]", root).setAttribute("role", "img");
    $("[data-score]", root).textContent = num(s.score);
    const m = $("[data-mult]", root), had = m.textContent;
    m.innerHTML = s.multiplier > 1 ? `<span class="mult" title="Points multiplied by your streak">${icon("flame")}x${num(s.multiplier, 1)}</span>` : "";
    if (s.multiplier > 1 && m.textContent !== had) $(".mult", m)?.classList.add("bump");
    lives = s.lives;
  };
  const showWord = (s) => {
    const w = $("[data-word]", root);
    const where = mode === "levels" ? `Level ${stage} · word ${s.index} of ${s.total}` : s.total ? `Word ${s.index} of ${s.total}` : `Word ${s.index}`;
    w.innerHTML = `<span class="tape"></span><span class="lbl">${where} · draw this:</span><span class="word">${esc(s.word.en)}</span>`;
    w.classList.remove("new"); void w.offsetWidth; w.classList.add("new");
  };
  const stamp = (html, bad, plus = "", sub = "") => {
    $(".stamp-layer", padEl)?.remove();
    padEl.insertAdjacentHTML("beforeend", `<div class="stamp-layer"><span class="stamp ${bad ? "bad" : ""}">${html}</span>${plus ? `<span class="plus">${plus}</span>` : ""}${sub ? `<span class="sub">${sub}</span>` : ""}</div>`);
  };

  function startWord(s) {
    st = s; phase = "draw"; timeoutSent = false; lastSec = null;
    $(".stamp-layer", padEl)?.remove();
    pad.clear(); pad.locked = false;
    showWord(s); hud(s);
    deadline = performance.now() + s.left * 1000;
    $("[data-skip]", root).disabled = false;
    setAI(root, "cho", "<span>Waiting for you to draw…</span>");
  }
  const tick = setInterval(() => {
    if (phase !== "draw" || !st) return;
    const left = Math.max(0, (deadline - performance.now()) / 1000), sec = Math.ceil(left);
    const t = $("[data-timer]", root);
    $(".arc", t).setAttribute("stroke-dashoffset", String(RING * (1 - left / st.seconds)));
    $("b", t).textContent = sec;
    t.classList.toggle("low", sec <= 5);
    t.setAttribute("aria-label", `${sec} seconds left`);
    if (sec !== lastSec && sec <= 5 && sec > 0) sfx.tick();
    if (sec !== lastSec && sec === 5) move($("[data-bot]", root), "use"); // hurry!
    lastSec = sec;
    if (left <= 0 && !timeoutSent) { timeoutSent = true; timeUp(); }
  }, 100);

  const look = async () => {
    seen = pad.version;
    const r = await api(`/run/${st.id}/guess`, { image: pad.png() });
    if (alive) handle(r);
  };
  const guess = latest(async () => {
    if (phase !== "draw") return;
    try { await look(); } catch (e) { if (alive && phase === "draw") setAI(root, "loi", `<span>${esc(e.message)}</span><small>Draw another stroke to try again.</small>`, true); }
  });
  function handle(r) {
    if (phase === "between" || phase === "over") return; // the word is already settled on this page
    if (r.event === "solved") return solved(r);
    if (r.event === "fail") return failed(r);
    if (phase !== "draw" || r.state.index !== st.index) return;
    const [face, html] = readGuesses(r.guesses, st.word.en, !!r.near);
    setAI(root, face, html);
    if (r.state?.left != null) {
      const server = performance.now() + r.state.left * 1000;
      if (Math.abs(server - deadline) > 600) deadline = server;
    }
  }
  function solved(r) {
    phase = "between"; pad.locked = true; $("[data-skip]", root).disabled = true;
    setAI(root, "vui", r.rank > 1
      ? `<span>Is it <b>${Nm(r.word)}</b>? Close enough!</span><small>It was my #${r.rank} guess · ${num(r.seconds, 1)} seconds</small>`
      : `<span><b>${Nm(r.word)}</b>! Did I get it?</span><small>Got it in ${num(r.seconds, 1)} seconds</small>`);
    stamp(`${icon("party-popper")}The AI got it!`, false, `+${num(r.points)}`, r.multiplier > 1 ? `Streak: points x${num(r.multiplier, 1)}` : "");
    sfx.ding(); navigator.vibrate?.(40);
    gallery.push({ word: r.word, img: pad.snapshot(), ok: true, seconds: r.seconds, points: r.points });
    hud(r.state); st = { ...st, score: r.state.score };
    if (best != null && !beat && r.state.score > best) { beat = true; setTimeout(() => { if (alive) { toast("New best! Hold on to those hearts!"); sfx.record(); } }, 700); }
    if (r.state.phase === "over") { phase = "over"; done(r.summary); return; }
    setTimeout(next, reduced ? 900 : 1500);
  }
  function failed(r) {
    phase = r.state.phase === "over" ? "over" : "between"; pad.locked = true; $("[data-skip]", root).disabled = true;
    const w = r.word;
    setAI(root, "buon", `<span>I give up…</span><small>The word was <b>${esc(w.en)}</b></small>`);
    stamp(r.reason === "skip" ? "Skipped" : "Time's up!", true, "", `The word was: ${esc(w.en)}`);
    sfx.fail(); navigator.vibrate?.([60, 40, 60]);
    padEl.classList.remove("shake"); void padEl.offsetWidth; padEl.classList.add("shake");
    gallery.push({ word: w, img: pad.hasInk() ? pad.snapshot() : null, ok: false, skipped: r.reason === "skip" });
    hud(r.state, true);
    if (phase === "over") done(r.summary);
    else setTimeout(next, reduced ? 1000 : 1700);
  }
  function done(summary) {
    RUN = { id: st.id, player, gallery, summary, mode, stage };
    hud({ ...st, total: st.total });
    setTimeout(() => { if (alive) location.hash = "#/result"; }, 1900);
  }
  async function next() {
    if (!alive) return;
    try { startWord((await api(`/run/${st.id}/next`, {})).state); }
    catch (e) { setAI(root, "loi", `<span>${esc(e.message)}</span><div><button class="btn" data-retry>Try again</button></div>`, true); $("[data-retry]", root).onclick = next; }
  }
  /* Time is up: the AI gets one last look at ink it has not seen, even mid-stroke, and the word
     is not lost while a drawing sent in time is still with the AI. */
  async function timeUp() {
    phase = "waiting";
    const settled = () => !alive || phase !== "waiting";
    try {
      if (pad.hasInk() && pad.version !== seen) await look().catch(() => {});
      let r;
      for (;;) {
        if (settled()) return;
        r = await api(`/run/${st.id}/timeout`, {});
        if (settled()) return;
        if (!r.wait) break;
        await wait(200);
      }
      if (r.event === "fail") failed(r);
      else { phase = "draw"; timeoutSent = false; deadline = performance.now() + (r.state.left || 0.5) * 1000; }
    } catch (e) { if (settled()) return; phase = "draw"; timeoutSent = false; deadline = performance.now() + 1500; toast(e.message); }
  }
  $("[data-skip]", root).onclick = async () => {
    if (phase !== "draw") return;
    phase = "waiting"; $("[data-skip]", root).disabled = true;
    const settled = () => !alive || phase !== "waiting"; // the AI's answer may arrive first
    try { const r = await api(`/run/${st.id}/skip`, {}); if (settled()) return; if (r.event === "fail") failed(r); else phase = "draw"; }
    catch (e) { if (settled()) return; phase = "draw"; $("[data-skip]", root).disabled = false; toast(e.message); }
  };
  const key = (e) => { if (e.key.toLowerCase() === "z" && !e.target.closest("input")) { e.preventDefault(); pad.undo(); } };
  addEventListener("keydown", key);

  hud(hearts ? { max_lives: META.lives, lives: META.lives, score: 0, multiplier: 1 } : { max_lives: null, total: mode === "daily" ? 10 : 5, score: 0, multiplier: 1 });
  let best = null, beat = false, quitSent = false;
  /* Leaving mid-run still counts: the server ends the run and keeps the score. */
  const quit = () => {
    if (mode === "daily") return; // today's words wait until midnight
    if (quitSent || !st || phase === "over") return;
    quitSent = true;
    const score = st.score;
    fetch(`/api/run/${st.id}/quit`, { method: "POST", keepalive: true })
      .then(() => loadMe())
      .then((b) => { if (score > 0) toast(`Unfinished run saved: ${num(score)} points.`); dispatchEvent(new CustomEvent("dm:me", { detail: b })); })
      .catch(() => {});
  };
  addEventListener("pagehide", quit);
  let onKey = null; // starts the game from the how-to card

  /* 3, 2, 1 before the first word; the first time, a short how-to first. */
  function countdown() {
    return new Promise((resolve) => {
      const layer = document.createElement("div");
      layer.className = "count-layer";
      padEl.append(layer);
      const count = (n) => {
        if (!alive) return;
        if (n === 0) { layer.remove(); resolve(); return; }
        layer.innerHTML = `<span class="count" aria-live="assertive">${n}</span>`;
        sfx.tick();
        setTimeout(() => count(n - 1), 700);
      };
      const seen = "dm.seen" + (hearts ? "" : "." + mode);
      const ready0 = mode === "levels" ? `<span>Level ${stage}: get 3 of 5!</span>` : mode === "daily" ? "<span>Today's 10 words. Ready?</span>" : "<span>Ready?</span>";
      if (localStorage.getItem(seen)) { setAI(root, "cho", ready0); count(3); return; }
      setAI(root, "vui", "<span>First time? It's easy!</span>");
      layer.innerHTML = `<div class="howto"><h3>How to play</h3><ol>
        <li>Read the word on the yellow note and draw it here.</li>
        <li>I guess after every stroke. When I get it, you score.</li>
        <li>${hearts ? "The faster I guess, the more points. Stuck? Press <b>Skip</b> (costs 1 heart)." : mode === "daily" ? "Everyone gets the same 10 words today. Only your first try counts." : `Get 3 of the 5 words to pass level ${stage}.`}</li></ol>
        <button class="btn primary big" data-ready>${icon("play")}Ready!</button></div>`;
      const ready = () => { localStorage.setItem(seen, "1"); removeEventListener("keydown", onKey); setAI(root, "cho", ready0); count(3); };
      onKey = (e) => { if (e.code === "Space" || e.key === "Enter") { e.preventDefault(); ready(); } };
      addEventListener("keydown", onKey);
      $("[data-ready]", layer).onclick = ready;
      $("[data-ready]", layer).focus();
    });
  }

  async function begin() {
    try {
      const r = await api("/run", { player, mode, stage, keep: store.keep, ticket: mode === "daily" ? dailyTicket() : "" });
      if (!alive) return;
      best = r.best;
      for (const h of r.history || []) gallery.push(h);
      if (r.summary) { st = r.state; phase = "over"; RUN = { id: st.id, player, gallery, summary: r.summary, mode, stage }; location.hash = "#/result"; return; }
      if (gallery.length) toast(`Welcome back! On with word ${r.state.index} of ${r.state.total}.`);
      sfx.start(); startWord(r.state);
    } catch (e) {
      if (e.status === 403) {
        setAI(root, "buon", `<span>${esc(e.message)}</span><div class="row"><a class="btn sm" href="${back}">${icon("arrow-left")}Back</a></div>`, true);
        return;
      }
      if (e.status === 409) {
        setAI(root, "boi-roi", `<span>${esc(e.message)}</span><div class="row"><a class="btn sm" href="#/account">${icon("log-in")}Sign in</a><a class="btn sm" href="#/">Change name</a></div>`, true);
        return;
      }
      setAI(root, "loi", `<span>${esc(e.message)}</span><div><button class="btn" data-retry>Try again</button></div>`, true);
      $("[data-retry]", root).onclick = begin;
    }
  }
  countdown().then(begin);
  return () => {
    quit(); alive = false; clearInterval(tick);
    removeEventListener("keydown", key); removeEventListener("keydown", onKey); removeEventListener("pagehide", quit);
    if (mode === "daily" && st && phase !== "over") toast("You can finish today's words until midnight.");
  };
}

/* ------------------------------------------------------------------ result */
function over(root) {
  if (!RUN?.summary) { location.replace("#/"); return; }
  const s = RUN.summary, g = RUN.gallery, mode = s.mode || "challenge";
  const item = (it) => `<figure class="g-item ${it.ok ? "ok" : "bad"}"><div class="img">${it.img ? `<img src="${it.img}" alt="Drawing of ${esc(it.word.en)}">` : `<div class="empty" style="height:100%;display:grid;place-items:center">${it.skipped ? "Skipped" : "Not drawn"}</div>`}<span class="mark" aria-label="${it.ok ? "Solved" : "Missed"}">${it.ok ? "✓" : "✗"}</span></div>
    <figcaption><b>${esc(it.word.en)}</b><span>${it.ok ? `${num(it.seconds, 1)}s · +${num(it.points)}` : ""}</span></figcaption></figure>`;
  const gap = s.previous_best != null && !s.record ? s.previous_best - s.score + 1 : null;
  const happy = mode === "challenge" ? s.record : mode === "levels" ? s.passed : s.solved >= 5;
  const head = mode === "challenge" ? (s.record ? `${icon("trophy")}New best!` : "Out of hearts!")
    : mode === "daily" ? `${icon("calendar-check")}Daily done!` : s.passed ? `${icon("flag")}Level ${s.stage} passed!` : `Level ${s.stage} not passed`;
  const note = mode === "challenge" ? (gap ? `Your best is ${num(s.previous_best)}. Only ${num(gap)} points short!` : "")
    : mode === "daily" ? (s.counted ? "Your score is on today's board. New words tomorrow!" : RUN.player === "Anonymous" ? "Type a name to get on today's board." : "Only your first try counts on today's board.")
    : s.passed && s.guest ? ""
    : s.passed ? (s.next ? `Level ${s.next} is open!` : "You passed every level!") : `Get ${s.need} of 5 words to pass.`;
  const claiming = mode === "levels" && s.passed && s.guest;
  const buttons = mode === "challenge"
    ? `<button class="btn primary big" data-again>${icon("rotate-ccw")}Play again</button><button class="btn" data-share>${icon("share-2")}Share score</button><a class="btn ghost" href="#/">Home</a>`
    : mode === "daily"
      ? `<a class="btn primary big" href="#/daily">${icon("calendar")}Today's board</a><button class="btn" data-share>${icon("share-2")}Share score</button><a class="btn ghost" href="#/">Home</a>`
      : s.passed && s.guest ? `<form class="form claim" data-claim><div class="field"><label for="cn">Type a name to save your stars</label><input id="cn" class="input" maxlength="24" autocomplete="nickname" placeholder="For example: Team 1" required></div>
          <p class="err-line" data-claim-err role="alert"></p>
          <div class="row"><button class="btn primary big" type="submit">${icon("play")}Save and play level ${s.next}</button><a class="btn ghost" href="#/levels">All levels</a></div></form>`
      : `${s.next ? `<a class="btn primary big" href="#/play?level=${s.next}" data-go>${icon("play")}Level ${s.next}</a><button class="btn" data-again>${icon("rotate-ccw")}Retry</button>` : `<button class="btn primary big" data-again>${icon("rotate-ccw")}Try again</button>`}<a class="btn ghost" href="#/levels">All levels</a>`;
  root.innerHTML = `${topbar({ challenge: "#/", daily: "#/daily", levels: "#/levels" }[mode])}<main class="wrap"><div class="grid2 res">
    <section class="sheet gallery"><h2>Your drawings this run</h2>${g.length ? `<div class="g-grid">${g.map(item).join("")}</div>` : `<p class="empty">No drawings in this run.</p>`}</section>
    <div style="display:grid;gap:22px;align-content:start;min-width:0">
      <section class="sheet res-card">
        <div class="res-head">${robot(happy ? "vui" : "buon")}<span class="stamp ${happy ? "" : "bad"}">${head}</span>${mode === "levels" ? starsHtml(s.stars) : ""}</div>
        <div class="stats"><div><small>Points</small><span class="big-num">${num(s.score)}</span></div><div><small>Solved</small><span class="big-num">${s.solved}/${s.words}</span></div><div><small>Best streak</small><span class="big-num">${s.best_streak}</span></div></div>
        ${note ? `<p class="muted">${note}</p>` : ""}
        ${s.badges?.length ? `<div class="new-badges"><b>${icon("award")}New badge${s.badges.length > 1 ? "s" : ""}!</b>${s.badges.map(badgeChip).join("")}</div>` : ""}
        <div class="quote" data-cap>The AI is looking at your drawing <span class="dots-wait"><i></i><i></i><i></i></span></div>
        <div class="row">${buttons}</div>
        ${mode === "daily" || claiming ? "" : `<p class="muted" style="font-size:16px" data-kbd>Press <kbd>Space</kbd> to ${mode === "levels" && s.next ? "play the next level" : "play again"}.</p>`}
      </section>
      ${mode === "levels" ? "" : boardHtml(s.board, mode === "daily" ? "Today's board" : "Leaderboard")}
    </div></div></main>`;
  (happy ? sfx.record : sfx.over)();
  if (s.badges?.length) setTimeout(() => toast(`New badge: ${s.badges.map((b) => b.title).join(", ")}!`), 900);
  if (mode === "challenge" && s.board?.rank) ME = { points: Math.max(s.score, s.previous_best || 0), rank: s.board.rank };
  api(`/run/${RUN.id}/caption`).then((c) => {
    const q = $("[data-cap]", root); if (!q) return;
    if (!c.caption) { q.remove(); return; }
    q.innerHTML = `<b>The AI describes your “${esc(c.word.en)}”:</b> “${esc(c.caption)}”`;
  }).catch(() => $("[data-cap]", root)?.remove());
  const again = () => { RUN = null; location.hash = mode === "levels" ? `#/play?level=${s.next || s.stage}` : "#/play"; };
  const retry = () => { RUN = null; location.hash = mode === "levels" ? `#/play?level=${s.stage}` : "#/play"; };
  if ($("[data-again]", root)) $("[data-again]", root).onclick = retry;
  if (claiming) $("[data-claim]", root).onsubmit = async (e) => {
    e.preventDefault();
    const err = $("[data-claim-err]", root), btn = $("[data-claim] [type=submit]", root);
    btn.disabled = true; err.textContent = "";
    try {
      const r = await api(`/run/${RUN.id}/claim`, { player: $("#cn", root).value.trim() });
      store.player = r.player;
      if (r.summary.badges.length) toast(`New badge: ${r.summary.badges.map((b) => b.title).join(", ")}!`);
      again();
    } catch (e2) { err.textContent = e2.message; btn.disabled = false; $("#cn", root).focus(); }
  };
  if ($("[data-share]", root)) $("[data-share]", root).onclick = async () => {
    const url = META.lan_url || location.origin;
    const text = mode === "daily"
      ? `DoodleMind daily ${s.day}: ${num(s.score)} points, the AI guessed ${s.solved}/${s.words} of my drawings. Can you beat it?`
      : `I scored ${num(s.score)} points in DoodleMind: the AI guessed ${s.solved}/${s.words} of my drawings, best streak ${s.best_streak}. Beat that!`;
    try {
      if (navigator.share && matchMedia("(pointer: coarse)").matches) { await navigator.share({ title: "DoodleMind", text, url }); return; }
      if (!(await copy(`${text} ${url}`))) throw new Error("copy");
      toast("Copied! Paste it into any chat.");
    } catch (e) { if (e.name !== "AbortError") toast("Could not copy. Take a screenshot instead."); }
  };
  if (matchMedia("(pointer: coarse)").matches) $("[data-kbd]", root)?.remove();
  const key = (e) => { if (mode !== "daily" && !claiming && e.code === "Space" && !e.target.closest("input, button, a")) { e.preventDefault(); again(); } };
  addEventListener("keydown", key);
  return () => removeEventListener("keydown", key);
}

/* --------------------------------------------------------------- free draw */
function barsHtml(g, word = null, title = "AI guesses") {
  const rows = g?.length ? g.map((x, i) => `<div class="g-row ${i ? "" : "top"} ${word && x.en === word ? "right" : ""}"><span class="g-name">${nm(x)}</span><span class="g-pct">${num(x.p * 100)}%</span><span class="g-bar"><i style="width:${Math.max(1, x.p * 100)}%"></i></span></div>`).join("")
    : `<p class="muted">No strokes yet. The AI guesses here after every stroke.</p>`;
  return `<h3>${icon("sparkles")}${title}</h3>${rows}`;
}

function free(root) {
  root.innerHTML = `${topbar("#/free")}<main class="wrap">
  <div class="page-title"><h1>Free draw</h1><p class="muted">Draw anything, then ask the AI.</p></div>
  <div class="grid2">
    <div class="pad-col">${canvasHtml()}${toolsHtml()}</div>
    <div class="free-col">
      ${aiCol("cho", "<span>Draw something for me!</span>", "", "compact")}
      <section class="sheet alt guesses tight" data-bars>${barsHtml([])}</section>
      <section class="sheet panel">
        <h3 class="panel-h">${icon("message-circle-question")}Ask the AI</h3>
        <div class="row">
          <button class="btn sm" data-cap>${icon("sparkles")}Describe it</button>
          <button class="btn sm" data-heat>${icon("scan-search")}Where does it look?</button>
        </div>
        <form class="row" data-ask><input class="input" name="q" placeholder="Ask in English: does it have wings?" aria-label="Question in English" autocomplete="off"><button class="btn sm" type="submit">${icon("send")}Ask</button></form>
      </section>
      <details class="sheet panel opts">
        <summary>How the AI guesses</summary>
        <label class="check"><input type="checkbox" data-ex checked><span>Use 10 example drawings per word <span class="muted">(off: the AI only uses text)</span></span></label>
        <div class="field"><label for="labels">Only guess among these words</label><input id="labels" class="input" placeholder="for example: cat, tiger, lion, Pikachu" autocomplete="off"><small class="muted">Separate with commas, press Enter. Empty: the 345 words the AI knows.</small></div>
      </details>
    </div>
  </div></main>`;
  let alive = true, asking = 0, busy = false;
  const padEl = $("[data-pad]", root);
  const pad = new Pad(padEl, { onStroke: () => { asking++; run(); }, onLive: () => run.live() });
  bindTools(root, pad);
  const ex = $("[data-ex]", root), labels = $("#labels", root);
  chatty(root, [
    ["[data-cap]", "point", () => ["Draw first, then I'll tell you what I see.", "nod"]],
    ["[data-heat]", "point", () => ["Draw first, then I'll show you where I look.", "nod"]],
    ["[data-tool=eraser]", "point", () => ["Nobody will see that mistake.", "nod"]],
    ["[data-ask] input", "type", () => ["A question for me? I'm listening.", "nod", "sap-ra"]],
    ...SMALL_TALK], () => pad.hasInk() || busy);
  const show = (g) => g.filter((x, i) => i === 0 || x.p >= 0.01);
  const run = latest(async () => {
    if (!pad.hasInk()) { $("[data-bars]", root).innerHTML = barsHtml([]); setAI(root, "cho", "<span>Draw something for me!</span>"); return; }
    try {
      const r = await api("/free/guess", { image: pad.png(), use_examples: ex.checked, labels: labels.value });
      if (!alive) return;
      $("[data-bars]", root).innerHTML = barsHtml(show(r.guesses));
      const [face, html] = readGuesses(r.guesses);
      if (!busy) setAI(root, face, html);
    } catch (e) { if (alive) setAI(root, "loi", `<span>${esc(e.message)}</span>`, true); }
  });
  ex.onchange = run;
  labels.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); run(); } };
  labels.onchange = run;
  /* The AI answers in its own bubble. A new stroke makes an answer stale, so the bubble moves on. */
  const buttons = () => $$("[data-cap], [data-heat], [data-ask] button", root);
  async function ask(thinking, fn) {
    if (!pad.hasInk()) { setAI(root, "cho", "<span>Draw something first!</span>"); return; }
    const my = ++asking; busy = true;
    for (const b of buttons()) b.disabled = true;
    setAI(root, "nghi", `<span>${thinking} <span class="dots-wait"><i></i><i></i><i></i></span></span>`);
    try { const [face, html] = await fn(); if (alive && my === asking) setAI(root, face, html); }
    catch (e) { if (alive) setAI(root, "loi", `<span>${esc(e.message)}</span>`, true); }
    finally { busy = false; for (const b of buttons()) b.disabled = false; }
  }
  $("[data-cap]", root).onclick = () => ask("Let me take a close look…", async () => {
    const r = await api("/free/caption", { image: pad.png() });
    return ["vui", `<span>I see: “${esc(r.caption)}”</span>`];
  });
  $("[data-ask]", root).onsubmit = (e) => {
    e.preventDefault();
    const input = e.currentTarget.q, q = input.value.trim();
    if (!q) { input.focus(); return; }
    ask("Let me think…", async () => {
      const r = await api("/free/ask", { image: pad.png(), question: q });
      input.value = "";
      return ["vui", `<small>You asked: ${esc(r.question)}</small><span>I think: <b>${esc(r.answer)}</b></span>`];
    });
  };
  $("[data-heat]", root).onclick = () => ask("Let me check where I am looking…", async () => {
    const r = await api("/free/explain", { image: pad.png() });
    return ["vui", `<span>The warm spots are where I look to spot <b>${nm(r.word)}</b>.</span><img class="heat-img" src="${r.image}" alt="Heatmap: where the AI looks for ${esc(r.word.en)}">`];
  });
  return () => { alive = false; };
}

/* ---------------------------------------------------------------- AI draws */
function aiDraw(root) {
  const ideas = ["cat", "bicycle", "dolphin", "house", "The Eiffel Tower", "a dragon"];
  root.innerHTML = `${topbar("#/ai-draws")}<main class="wrap">
  <div class="page-title"><h1>AI draws</h1><p class="muted">Type an animal or a thing. The AI finds the best match among ${num(META.pool)} real drawings and redraws it stroke by stroke.</p></div>
  <div class="grid2">
    <div class="pad-col">${canvasHtml("The AI's drawing")}</div>
    <div style="display:grid;gap:18px;min-width:0">
      ${aiCol("cho", "<span>What should I draw?</span>", "", "compact")}
      <section class="sheet panel">
        <form class="field" data-form><label for="what">What should the AI draw?</label>
          <div class="row"><input id="what" class="input" placeholder="for example: cat, bicycle, a dragon" autocomplete="off"><button class="btn primary" type="submit">${icon("pencil")}Draw it</button></div></form>
        <div class="chips">${ideas.map((t) => `<button type="button" data-idea="${esc(t)}">${esc(t)}</button>`).join("")}</div>
        <button class="btn" data-again hidden>${icon("shuffle")}Draw another</button>
        <div class="note" data-note></div>
      </section>
    </div>
  </div></main>`;
  let alive = true, rank = 0, text = "", anim = 0;
  const pad = new Pad($("[data-pad]", root), { readonly: true, hint: "Type a word and the AI draws here" });
  async function draw(t, r) {
    text = t; rank = r; const my = ++anim;
    setAI(root, "nghi", `<span>Looking for a drawing of <b>${esc(t)}</b>…</span>`);
    $("[data-note]", root).innerHTML = "";
    try {
      const d = await api("/draw", { text: t, rank: r });
      if (!alive || my !== anim) return;
      pad.showHint(false);
      setAI(root, "vui", `<span>Drawing <b>${nm(d.hit)}</b>…</span>`);
      const total = d.strokes.reduce((n, [xs]) => n + xs.length, 0), ms = reduced ? 0 : Math.min(6000, Math.max(2200, total * 14));
      const t0 = performance.now();
      await new Promise((done) => {
        const step = (now) => {
          if (!alive || my !== anim) return done();
          const f = ms ? Math.min(1, (now - t0) / ms) : 1;
          pad.drawQuick(d.strokes, f);
          if (f < 1) requestAnimationFrame(step); else done();
        };
        requestAnimationFrame(step);
      });
      if (!alive || my !== anim) return;
      setAI(root, "vui", `<span>Done! Here is <b>${nm(d.hit)}</b>.</span>`);
      $("[data-again]", root).hidden = false;
      const miss = d.known ? "" : `“${esc(d.text)}” is not one of the 345 words the AI knows, so it picked the closest: <b>${esc(d.hit.en)}</b>. `;
      $("[data-note]", root).innerHTML = `<p>${miss}This is a real drawing by a Quick, Draw! player (${esc(d.country)}), ${d.strokes.length} strokes. The AI picked it out of ${num(d.pool)} drawings as the best match for “${esc(d.text)}” (similarity ${num(d.score, 3)}, rank ${d.rank + 1}).</p><div class="quote" style="margin-top:10px" data-cap>The AI is describing the drawing <span class="dots-wait"><i></i><i></i><i></i></span></div>`;
      api("/draw/caption", { text: t, rank: r }).then((c) => { if (alive && my === anim) $("[data-cap]", root).innerHTML = `<b>The AI says:</b> “${esc(c.caption)}”`; }).catch(() => $("[data-cap]", root)?.remove());
    } catch (e) { if (alive) setAI(root, "loi", `<span>${esc(e.message)}</span>`, true); }
  }
  const thing = (t) => [`<b>${esc(t)}</b>? I can draw that.`, "use", "sap-ra"];
  chatty(root, [["[data-idea]", "point", (b) => thing(b.dataset.idea)], ["#what", "type", (i) => i.value.trim() ? thing(i.value.trim().slice(0, 24)) : ["What should I draw?", "nod"]], ...SMALL_TALK], () => !!text);
  $("[data-form]", root).onsubmit = (e) => { e.preventDefault(); const t = $("#what", root).value.trim(); if (t) draw(t, 0); else $("#what", root).focus(); };
  for (const b of $$("[data-idea]", root)) b.onclick = () => { $("#what", root).value = b.dataset.idea; draw(b.dataset.idea, 0); };
  $("[data-again]", root).onclick = () => text && draw(text, rank + 1);
  return () => { alive = false; };
}

/* --------------------------------------------------------------- AI thinks */
function replayScreen(root) {
  root.innerHTML = `${topbar("#/ai-thinks")}<main class="wrap">
  <div class="page-title"><h1>Watch the AI think</h1><p class="muted">Replay a real drawing in the order it was drawn and watch the AI change its mind.</p></div>
  <div class="grid2">
    <div class="pad-col">${canvasHtml("Drawing being replayed")}</div>
    <div style="display:grid;gap:18px;min-width:0">
      ${aiCol("cho", "<span>Pick a word and press Play.</span>", "", "compact")}
      <section class="sheet panel">
        <form class="field" data-form><label for="pick">Pick a word (empty for random)</label>
          <div class="row"><input id="pick" class="input" list="words" placeholder="for example: cat" autocomplete="off"><button class="btn primary" type="submit">${icon("play")}Play</button></div></form>
        <datalist id="words">${META.words.map((w) => `<option value="${esc(w.en)}">`).join("")}</datalist>
        <p class="note" data-status></p>
      </section>
      <section class="sheet alt guesses" data-bars>${barsHtml([], null, "AI guesses")}</section>
    </div>
  </div></main>`;
  let alive = true, anim = 0;
  const pad = new Pad($("[data-pad]", root), { readonly: true, hint: "Press Play to watch" });
  async function go(text) {
    const my = ++anim;
    setAI(root, "nghi", "<span>Fetching a drawing…</span>");
    try {
      const d = await api("/replay", { word: text.split(" (")[0] });
      if (!alive || my !== anim) return;
      pad.showHint(false);
      const word = d.word.en, ms = reduced ? 0 : 7000, t0 = performance.now();
      let shown = -1;
      await new Promise((done) => {
        const step = (now) => {
          if (!alive || my !== anim) return done();
          const f = ms ? Math.min(1, (now - t0) / ms) : 1;
          pad.drawQuick(d.strokes, Math.max(0.05, f));
          const i = Math.min(d.frames.length - 1, Math.max(0, Math.ceil(f * d.frames.length) - 1));
          if (i !== shown) {
            shown = i; const fr = d.frames[i];
            $("[data-bars]", root).innerHTML = barsHtml(fr.guesses, word);
            const [face, html] = readGuesses(fr.guesses, word); setAI(root, face, html);
            const right = d.first_right != null && fr.fraction >= d.first_right;
            $("[data-status]", root).innerHTML = `${fr.fraction >= 1 ? "Finished drawing" : "Drawing"} <b>${esc(word)}</b>${fr.fraction >= 1 ? "." : `: ${num(fr.fraction * 100)}% of the ink.`}${right ? ` The AI was right from <b>${num(d.first_right * 100)}%</b> of the ink.` : ""}`;
          }
          if (f < 1) requestAnimationFrame(step); else done();
        };
        requestAnimationFrame(step);
      });
      if (!alive || my !== anim) return;
      if (d.first_right == null) {
        setAI(root, "buon", `<span>I could not guess <b>${esc(d.word.en)}</b>…</span>`);
        $("[data-status]", root).innerHTML = `The AI did not guess <b>${esc(word)}</b> in this drawing. Press Play to see another.`;
      }
    } catch (e) { if (alive) setAI(root, "loi", `<span>${esc(e.message)}</span>`, true); }
  }
  chatty(root, [["#pick", "type", (i) => i.value.trim() ? [`<b>${esc(i.value.trim().slice(0, 24))}</b>? Let's see if I can guess it.`, "use"] : ["Empty? Then I'll pick one.", "nod"]],
    ["[data-form] button", "point", () => ["Watch how often I change my mind.", "use", "nghi"]], ...SMALL_TALK], () => anim > 0);
  $("[data-form]", root).onsubmit = (e) => { e.preventDefault(); go($("#pick", root).value.trim()); };
  return () => { alive = false; };
}

/* ------------------------------------------------------- shared bits for modes */
const keepBox = () => META.keep_days
  ? `<label class="check keep"><input type="checkbox" data-keep ${store.keep ? "checked" : ""}><span>Save my drawings with my name for ${META.keep_days} days <span class="muted">(on the game's computer, to test the AI)</span></span></label>` : "";
/* A failed page: say what happened and offer another try. */
function oops(el, message, again) {
  el.innerHTML = aiCol("loi", `<span>${esc(message)}</span><div><button class="btn" data-retry>Try again</button></div>`, "", "compact");
  $("[data-think]", el).classList.add("err");
  $("[data-retry]", el).onclick = again;
}
const nameField = (id = "nm") => store.account
  ? `<p class="acct-line">${icon("user-round")}<span>Playing as <b>${esc(store.account)}</b>.</span></p>`
  : `<div class="field"><label for="${id}">Your name or team</label><input id="${id}" class="input" data-name maxlength="24" autocomplete="nickname" placeholder="For example: Team 1" value="${esc(store.player)}"></div>`;
function bindName(root, then = null) {
  const i = $("[data-name]", root);
  if (!i) return;
  let t;
  i.oninput = () => { store.player = i.value.trim(); clearTimeout(t); if (then) t = setTimeout(then, 350); };
}
const qs = () => new URLSearchParams(location.hash.split("?")[1] || "");
const starsHtml = (n, of = 3) => `<span class="stars" aria-label="${n} of ${of} stars">${Array.from({ length: of }, (_, i) => `<span class="${i < n ? "on" : ""}">${icon("star")}</span>`).join("")}</span>`;
const badgeChip = (b) => `<span class="badge-chip">${icon(b.icon)}${esc(b.title)}</span>`;
function untilMidnight() {
  const now = new Date(), next = new Date(now); next.setHours(24, 0, 0, 0);
  const m = Math.ceil((next - now) / 60000);
  return m >= 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${m} min`;
}

/* ------------------------------------------------------------------ daily */
function dailyPage(root) {
  root.innerHTML = `${topbar("#/daily")}<main class="wrap">
  <div class="page-title"><h1>Daily challenge</h1><p class="muted" data-day></p></div>
  <div class="grid2 modes">
    <section class="sheet mode-card">
      ${aiCol("chao", "<span>Same 10 words for everyone today!</span><small>Who draws them best?</small>", "", "compact")}
      <ol class="rules">
        <li><b>10 words</b>, the same for every player today.</li>
        <li><b>20 seconds</b> each, no hearts: a miss just scores 0.</li>
        <li>Only your <b>first try</b> counts on today's board.</li>
        <li>New words every day at midnight.</li>
      </ol>
      ${nameField("dn")}
      <div data-state></div>
      ${keepBox()}
    </section>
    <div data-board>${boardHtml(null, "Today's board")}</div>
  </div></main>`;
  let alive = true;
  const load = async () => {
    try {
      const d = await api(`/daily?me=${encodeURIComponent(who())}&ticket=${dailyTicket()}`);
      if (!alive) return;
      $("[data-day]", root).textContent = new Date(d.day + "T12:00").toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric" });
      $("[data-board]", root).innerHTML = boardHtml(d.board, "Today's board");
      const u = d.unfinished;
      $("[data-state]", root).innerHTML = u
        ? `<div class="row"><a class="btn primary big" href="#/play?daily">${icon("play")}Go on with word ${u.word}</a><span class="muted">${num(u.score)} points so far</span></div>`
        : d.played != null
        ? `<p class="done-line">${icon("calendar-check")}<span>You scored <b>${num(d.played)}</b> today. New words in ${untilMidnight()}.</span></p>`
        : `<div class="row"><a class="btn primary big" href="#/play?daily">${icon("play")}Play today's words</a></div>${who() === "Anonymous" ? `<p class="muted">Type a name to get on the board.</p>` : ""}`;
    } catch (e) { if (alive) oops($("[data-state]", root), e.message, load); }
  };
  bindName(root, load);
  chatty(root, [["[data-state] a", "point", () => ["No hearts to lose today. Go for it!", "use", "sap-ra"]], ...SMALL_TALK]);
  load();
  return () => { alive = false; };
}

/* ----------------------------------------------------------------- levels */
function levelsPage(root) {
  root.innerHTML = `${topbar("#/levels")}<main class="wrap">
  <div class="page-title"><h1>Levels</h1><p class="muted">5 words a level. Get 3 to pass and open the next one.</p></div>
  <div class="lv-head">${aiCol("chao", "<span>50 levels in 5 worlds, each a bit harder and faster.</span><small>All 5 words right: 3 stars!</small>", "", "compact")}<div class="lv-name">${nameField("ln")}<p class="muted" data-total></p>${keepBox()}</div></div>
  <div class="worlds" data-grid></div></main>`;
  let alive = true;
  const load = async () => {
    try {
      const d = await api("/levels?me=" + encodeURIComponent(who()));
      if (!alive) return;
      const got = d.stages.reduce((n, s) => n + s.stars, 0);
      $("[data-total]", root).innerHTML = `${icon("star")} ${got} of ${d.stages.length * 3} stars${who() === "Anonymous" ? " · type a name to save your levels" : ""}`;
      const card = (s) => s.open
        ? `<a class="lv ${s.stars ? "won" : "now"}" data-n="${s.n}" data-s="${s.seconds}" data-stars="${s.stars}" href="#/play?level=${s.n}"><small>Level</small><span class="n">${s.n}</span>${starsHtml(s.stars)}<span class="lv-meta">${esc(s.label)} · ${s.seconds} s</span></a>`
        : `<div class="lv locked" data-n="${s.n}" aria-label="Level ${s.n}, locked"><small>Level</small><span class="n">${s.n}</span>${icon("lock")}<span class="lv-meta">${s.seconds} s</span></div>`;
      $("[data-grid]", root).innerHTML = d.worlds.map((w) => {
        const list = d.stages.filter((s) => s.world === w.n), stars = list.reduce((n, s) => n + s.stars, 0);
        const open = list[0].open;
        return `<section class="world ${open ? "" : "shut"}"><div class="world-head"><h2><span class="world-no">World ${w.n}</span>${esc(w.name)}</h2>
          <span class="muted">Levels ${w.first}–${w.last} · ${open ? `${icon("star")} ${stars} of ${list.length * 3}` : `${icon("lock")} Pass level ${w.first - 1} to open`}</span></div>
          <div class="lv-grid">${list.map(card).join("")}</div></section>`;
      }).join("");
    } catch (e) { if (alive) oops($("[data-grid]", root), e.message, load); }
  };
  bindName(root, load);
  chatty(root, [
    [".lv.locked", "point", (a) => [`Level ${a.dataset.n} is locked. Pass level ${a.dataset.n - 1} first!`, "shake", "boi-roi"]],
    [".lv.won", "point", (a) => [`Level ${a.dataset.n}: ${a.dataset.stars === "3" ? "3 stars, wow!" : "done. Want more stars?"}`, "jump", "vui"]],
    [".lv", "point", (a) => [`Level ${a.dataset.n}: you get ${a.dataset.s} seconds a word.`, "use"]],
    ...SMALL_TALK]);
  load();
  return () => { alive = false; };
}

/* ----------------------------------------------------------------- badges */
function badgesPage(root) {
  root.innerHTML = `${topbar("#/badges")}<main class="wrap">
  <div class="page-title"><h1>Badges</h1><p class="muted" data-sub>Earn them in any game mode.</p></div>
  <div class="bd-stats" data-stats></div>
  <div class="bd-grid" data-grid></div></main>`;
  let alive = true;
  const load = () => api("/badges?me=" + encodeURIComponent(who())).then((d) => {
    if (!alive) return;
    const got = d.badges.filter((b) => b.earned).length, s = d.stats;
    $("[data-sub]", root).textContent = d.guest ? "Type a name on the home page or sign in to collect badges." : `${who()} has ${got} of ${d.badges.length}.`;
    $("[data-stats]", root).innerHTML = [["Games", s.games], ["Words guessed", s.solved], ["Best streak", s.best_streak], ["Daily days", s.days], ["Top level", s.top_level]]
      .map(([k, v]) => `<div><small>${k}</small><b>${num(v)}</b></div>`).join("");
    $("[data-grid]", root).innerHTML = d.badges.map((b) => `<div class="bd ${b.earned ? "earned" : ""}"><span class="bd-ic">${icon(b.earned ? b.icon : "lock")}</span><b>${esc(b.title)}</b><small>${esc(b.text)}</small></div>`).join("");
  }).catch((e) => { if (alive) oops($("[data-grid]", root), e.message, load); });
  load();
  return () => { alive = false; };
}

/* --------------------------------------------------------------- class room */
/* The seat in a room. This tab goes straight back to it (sessionStorage); after closing the tab, joining
   again with the same name gives the seat back (localStorage), so two people can still share a device. */
const ROOM_KEY = "dm.room", ROOM_HOURS = 3;
const readRoom = (box) => { try { return JSON.parse(box.getItem(ROOM_KEY) || "null"); } catch { return null; } };
const roomSaved = () => readRoom(sessionStorage);
const roomLast = () => { const r = readRoom(localStorage); return r && Date.now() - r.at < ROOM_HOURS * 3600e3 ? r : null; };
const saveRoom = (code, pid) => { const r = JSON.stringify({ code, pid, at: Date.now() }); sessionStorage.setItem(ROOM_KEY, r); localStorage.setItem(ROOM_KEY, r); };
function forgetRoom(code) {
  sessionStorage.removeItem(ROOM_KEY);
  if (readRoom(localStorage)?.code === code) localStorage.removeItem(ROOM_KEY);
}
function roomPage(root) {
  const code = (qs().get("code") || "").toUpperCase().replace(/[^A-Z]/g, "").slice(0, 4);
  const saved = roomSaved();
  if (code && saved?.code === code) return roomGame(root, saved);
  return roomJoin(root, code);
}
const avatarPicker = () => `<fieldset class="avatars"><legend>Pick your avatar</legend>${AVATARS.map((a) => `<label title="${a.title}"><input type="radio" name="avatar" value="${a.id}" aria-label="${a.title}" ${a.id === store.avatar ? "checked" : ""}>${avatar(a.id)}</label>`).join("")}</fieldset>`;
const AVATAR_TALK = {
  cat: "Meow! Paws off my pencil.", bear: "A bear! Big hugs.", frog: "Ribbit! Jump in.", bunny: "Bunny! Quick feet.", penguin: "Penguin! Stay cool.", octopus: "Eight arms, eight pens!",
  ghost: "Boo! You scared me.", cactus: "Ouch! Careful, spiky.", mushroom: "A mushroom! Fun guy.", robot: "Hey, that's my cousin!", dino: "Rawr! So fierce.", strawberry: "Sweet choice!",
};
function roomJoin(root, linked) {
  const last = roomLast(), code = linked || last?.code || "";
  root.innerHTML = `${topbar("#/room")}<main class="wrap">
  <div class="page-title"><h1>Class room</h1><p class="muted">Everyone draws the same word at the same time. Faster drawings score more.</p></div>
  <div class="grid2 modes">
    <section class="sheet mode-card">
      ${aiCol("chao", "<span>Got a code from your host?</span><small>Type it here to join.</small>", "", "compact")}
      <form class="form" data-join>
        ${nameField("rn")}
        ${avatarPicker()}
        <div class="field"><label for="code">Room code</label><div class="row code-row"><input id="code" class="input code-input" maxlength="4" autocomplete="off" autocapitalize="characters" placeholder="ABCD" value="${esc(code)}" required><button class="btn primary big" type="submit">${icon("users")}Join room</button></div></div>
        <p class="err-line" data-err hidden></p>
        ${keepBox()}
      </form>
    </section>
    <section class="sheet mode-card">
      <h2>${icon("plus")}Host a room</h2>
      <p>You get a code to show the class. Players join from their phones or laptops, and you start each word.</p>
      <form class="form" data-host>
        <div class="field"><label for="rounds">Words in the game</label><select id="rounds" class="input"><option>3</option><option selected>5</option><option>10</option></select></div>
        <label class="check"><input type="checkbox" data-only><span>I only run the room <span class="muted">(for teachers: you do not draw)</span></span></label>
        <p class="err-line" data-err2 hidden></p>
        <button class="btn big" type="submit">${icon("plus")}Create room</button>
      </form>
      ${onlyHere() ? `<p class="lan warn">${icon("wifi")}<span>${META.lan_url ? "This computer is not on a Wi-Fi network, so phones cannot join. Connect it and start the game again."
        : "Phones cannot join yet. Stop the game and start it again with <b>app.py --lan</b> to let them in."}</span></p>`
        : META.lan_url ? `<p class="lan">${icon("wifi")}<span>Players on the same Wi-Fi open <b>${esc(META.lan_url)}</b>.</span></p>` : ""}
    </section>
  </div></main>`;
  bindName(root);
  chatty(root, [
    ["[name=avatar]", "pick", (i) => { store.avatar = i.value; return [AVATAR_TALK[i.value], i.value === "ghost" ? "shake" : "jump", i.value === "ghost" || i.value === "dino" ? "sap-ra" : "vui"]; }],
    ["#code", "type", (i) => i.value.length === 4 ? ["That's a room code. Press Join!", "jump", "vui"] : i.value ? [`<b>${esc(i.value.toUpperCase())}</b>… ${4 - i.value.length} more.`, "nod"] : null],
    ["#rounds", "pick", (i) => [{ 3: "3 words: short and sweet.", 5: "5 words: just right.", 10: "10 words? Brave class!" }[i.value], "nod", i.value === "10" ? "sap-ra" : "cho"]],
    ["[data-only]", "pick", (i) => i.checked ? ["You run it, the class draws.", "use"] : ["You draw too? Great!", "jump", "vui"]],
    ["[data-host] button", "point", () => ["I'll call the class together!", "use", "sap-ra"]],
    ...SMALL_TALK]);
  const codeIn = $("#code", root);
  codeIn.oninput = () => { codeIn.value = codeIn.value.toUpperCase().replace(/[^A-Z]/g, ""); };
  const enter = (r) => {
    saveRoom(r.state.code, r.pid);
    const to = `#/room?code=${r.state.code}`;
    if (location.hash === to) route(); // opened from the invite link: the address does not change
    else location.hash = to;
  };
  const fail = (el, e) => { el.hidden = false; el.textContent = e.message; };
  $("[data-join]", root).onsubmit = async (e) => {
    e.preventDefault();
    const c = codeIn.value.trim();
    if (c.length !== 4) return fail($("[data-err]", root), new Error("A room code has 4 letters."));
    try { enter(await api(`/room/${c}/join`, { player: who() === "Anonymous" ? "" : who(), pid: last?.code === c ? last.pid : "", keep: store.keep, avatar: store.avatar })); }
    catch (err) { fail($("[data-err]", root), err); }
  };
  $("[data-host]", root).onsubmit = async (e) => {
    e.preventDefault();
    try { enter(await api("/room", { player: who() === "Anonymous" ? "" : who(), rounds: Number($("#rounds", root).value), plays: !$("[data-only]", root).checked, keep: store.keep, avatar: store.avatar })); }
    catch (err) { fail($("[data-err2]", root), err); }
  };
  if (!code) $("#rn", root)?.focus(); else codeIn.focus();
}

function roomGame(root, sess) {
  const { code, pid } = sess;
  const joinUrl = `${META.lan_url || location.origin}/#/room?code=${code}`;
  root.innerHTML = `${topbar("#/room")}<main class="wrap play">
  <div class="top">
    <div class="wordcard" data-word><span class="tape"></span><span class="lbl">Room ${esc(code)}</span><span class="word">…</span></div>
    <div class="hud"><div class="round-line" data-round></div><div class="score"><span data-score>0</span><small>points</small></div></div>
    <span class="spacer"></span>
    ${timerHtml()}
  </div>
  <div class="grid2">
    <div class="pad-col">${canvasHtml("Your drawing canvas")}${toolsHtml()}</div>
    <div class="room-col">
      ${aiCol("cho", "<span>Waiting for the host…</span>", "", "compact")}
      <section class="sheet room-board"><div class="rb-head"><h3>${icon("users")}Room <span class="room-code-sm">${esc(code)}</span></h3><button class="btn sm ghost" data-leave>Leave</button></div>
        <div data-players></div><div class="row" data-host-ctl></div></section>
    </div>
  </div></main>`;
  const padEl = $("[data-pad]", root);
  let alive = true, st = null, deadline = 0, lastSec = null, shownRound = -1, shownPhase = "", seen = -1;
  const drawing = () => st?.phase === "draw" && st.me.plays && !st.me.solved;
  const pad = new Pad(padEl, {
    onStroke: () => { if (drawing()) { if (!pad.hasInk()) setAI(root, "cho", "<span>Waiting for you to draw…</span>"); else guess(); } },
    onLive: () => { if (drawing() && pad.hasInk()) guess.live(); },
  });
  bindTools(root, pad);
  pad.locked = true;
  const layer = (html) => { $(".stamp-layer", padEl)?.remove(); if (html) padEl.insertAdjacentHTML("beforeend", `<div class="stamp-layer">${html}</div>`); };
  const players = (s) => s.players.map((p, i) => `<div class="b-row ${p.me ? "me" : ""} ${p.here ? "" : "away"} ${i === 0 && s.phase === "over" ? "first" : ""}"><span class="rank">${p.plays ? i + 1 : "–"}</span>${avatar(p.avatar, p.name)}<span class="nm">${esc(p.name)}${p.host ? `<span class="acct-badge" title="Host">${icon("crown")}</span>` : ""}</span><span class="pl-done">${s.phase !== "lobby" && p.solved ? `${icon("check")}${num(p.seconds, 1)}s` : p.here ? "" : "away"}</span><span class="pt">${p.plays ? num(p.score) : ""}</span></div>`).join("");
  const control = (what, label, ic, cls = "primary") => {
    const ctl = $("[data-host-ctl]", root);
    if ($("[data-next]", ctl)?.dataset.label === label) return;
    ctl.innerHTML = `<button class="btn ${cls}" data-next data-label="${label}">${icon(ic)}${label}</button>`;
    $("[data-next]", ctl).onclick = async (e) => {
      const b = e.currentTarget; b.disabled = true;
      try { apply(await api(`/room/${code}/${what}`, { pid })); } catch (err) { toast(err.message); } finally { b.disabled = false; }
    };
  };

  /* The lobby shows everyone's avatar on the big screen, and the robot greets each newcomer. */
  let there = null;
  function crowd() {
    const box = $("[data-crowd]", root);
    if (!alive || !box || st.phase !== "lobby") return;
    const names = st.players.map((p) => p.name), fresh = there ? names.filter((n) => !there.includes(n)) : [];
    if (there && !fresh.length && names.length === there.length) return;
    there = names;
    const most = 24, some = st.players.slice(-most);
    box.innerHTML = some.map((p) => `<span class="mate ${fresh.includes(p.name) ? "new" : ""}">${avatar(p.avatar, p.name)}<small>${esc(p.name)}</small></span>`).join("") + (names.length > most ? `<span class="mate"><b>+${names.length - most}</b></span>` : "");
    if (fresh.length) remark(root, `<b>${esc(fresh.at(-1))}</b> is here!`, "wave", "chao");
  }

  function apply(s) {
    const fresh = s.round !== shownRound || s.phase !== shownPhase;
    st = s;
    $("[data-players]", root).innerHTML = players(s);
    $("[data-score]", root).textContent = num(s.me.score);
    $("[data-round]", root).textContent = s.round ? `Word ${s.round} of ${s.rounds}` : `${s.players.length} in the room`;
    const ctl = $("[data-host-ctl]", root);
    if (s.is_host && s.phase !== "draw" && s.phase !== "over") {
      control("next", s.phase === "lobby" ? "Start the first word" : s.round >= s.rounds ? "Show the results" : "Next word", "play");
    } else if (s.is_host && s.phase === "draw") {
      control("end", "End this word", "skip-forward", "sm");
    } else if (s.phase === "over") {
      ctl.innerHTML = `<a class="btn primary" href="#/room" data-new>${icon("plus")}New room</a><a class="btn ghost" href="#/">Home</a>`;
      $("[data-new]", ctl).onclick = () => forgetRoom(code);
    } else ctl.innerHTML = s.phase === "draw" ? "" : `<p class="muted">The host starts the next word.</p>`;
    if (s.phase === "draw" && s.left != null) {
      const server = performance.now() + s.left * 1000;
      if (Math.abs(server - deadline) > 600) deadline = server;
    }
    $(".tools", root).style.display = s.me.plays ? "" : "none";
    if (s.phase === "lobby") setTimeout(crowd);
    if (!fresh) return;
    shownRound = s.round; shownPhase = s.phase;
    const w = $("[data-word]", root);
    if (s.phase === "lobby") {
      layer(`<span class="sub">Room code</span><span class="room-code">${esc(code)}</span><span class="sub">${onlyHere() ? "Phones cannot join: start the game with app.py --lan" : `Join at ${esc(joinUrl.replace(/^https?:\/\//, ""))}`}</span><div class="crowd" data-crowd></div>`);
      setAI(root, "cho", s.is_host ? "<span>Show the code to the class.</span><small>Start when everyone is in.</small>" : "<span>You're in!</span><small>Waiting for the host to start…</small>");
    } else if (s.phase === "draw") {
      layer(s.me.plays ? "" : `<span class="sub">Everyone draws</span><span class="room-code room-word">${esc(s.word.en)}</span>`);
      pad.clear(); pad.locked = s.me.solved || !s.me.plays; lastSec = null; seen = -1;
      if (!s.me.plays) pad.showHint(false);
      w.innerHTML = `<span class="tape"></span><span class="lbl">Word ${s.round} of ${s.rounds} · draw this:</span><span class="word">${esc(s.word.en)}</span>`;
      w.classList.remove("new"); void w.offsetWidth; w.classList.add("new");
      sfx.start();
      setAI(root, "cho", s.me.plays ? "<span>Waiting for you to draw…</span>" : "<span>The class is drawing!</span><small>The word ends when everyone is done.</small>");
    } else if (s.phase === "reveal" && !s.me.plays) {
      const got = s.players.filter((p) => p.solved).length;
      layer(`<span class="stamp">${got} of ${s.players.filter((p) => p.plays).length} got it</span><span class="sub">The word was: ${esc(s.word.en)}</span>`);
      setAI(root, got ? "vui" : "buon", "<span>Ready for the next one?</span>");
    } else if (s.phase === "reveal") {
      pad.locked = true;
      layer(s.me.solved ? `<span class="stamp">${icon("party-popper")}Got it!</span><span class="plus">+${num(s.me.points)}</span>` : `<span class="stamp bad">Time's up!</span><span class="sub">The word was: ${esc(s.word.en)}</span>`);
      if (!s.me.solved) { setAI(root, "buon", `<span>I missed it…</span><small>The word was <b>${esc(s.word.en)}</b></small>`); sfx.fail(); }
    } else if (s.phase === "over") {
      pad.locked = true;
      const top = s.players[0], won = top && top.me && top.score > 0;
      layer(`<span class="stamp ${won ? "" : "bad"}">${icon("trophy")}${top?.score ? `${esc(top.name)} wins!` : "Game over"}</span>${top?.score ? `<div class="podium">${[1, 0, 2].map((i) => s.players[i]).map((p, i) => p?.plays && p.score ? `<span class="p${[2, 1, 3][i]}">${avatar(p.avatar, p.name)}<small>${esc(p.name)}</small><b>${[2, 1, 3][i]}</b></span>` : "").join("")}</div>` : ""}${s.me.plays ? `<span class="sub">You scored ${num(s.me.score)} points</span>` : ""}`);
      setAI(root, won || !s.me.plays ? "vui" : "buon", won ? "<span>You won the room!</span>" : `<span>${top?.score ? `${esc(top.name)} won this time.` : "Nobody scored this time."}</span><small>Play again in a new room?</small>`);
      (won ? sfx.record : sfx.over)();
      for (const b of s.badges || []) toast(`New badge: ${b.title}!`);
    }
  }
  const guess = latest(async () => {
    if (!drawing()) return;
    seen = pad.version;
    try {
      const r = await api(`/room/${code}/guess`, { pid, image: pad.png() });
      if (!alive) return;
      if (r.event === "solved") {
        pad.locked = true;
        setAI(root, "vui", r.rank > 1 ? `<span>Is it <b>${Nm(r.state.word)}</b>? Close enough!</span><small>It was my #${r.rank} guess · ${num(r.seconds, 1)} s</small>` : `<span><b>${Nm(r.state.word)}</b>! Got it in ${num(r.seconds, 1)} s</span>`);
        layer(`<span class="stamp">${icon("party-popper")}Got it!</span><span class="plus">+${num(r.points)}</span><span class="sub">Waiting for the others…</span>`);
        sfx.ding(); navigator.vibrate?.(40);
      } else if (r.guesses.length && st.phase === "draw") {
        const [face, html] = readGuesses(r.guesses, st.word.en, !!r.near);
        setAI(root, face, html);
      }
      apply(r.state);
    } catch (e) { if (alive) setAI(root, "loi", `<span>${esc(e.message)}</span>`, true); }
  });
  const poll = async () => {
    try { const s = await api(`/room/${code}?pid=${pid}`); if (alive) apply(s); }
    catch (e) {
      if (!alive) return;
      if (e.status === 404) { forgetRoom(code); clearInterval(timer); layer(`<span class="stamp bad">Room closed</span><span class="sub">${esc(e.message)}</span>`); $("[data-host-ctl]", root).innerHTML = `<a class="btn primary" href="#/room">${icon("users")}Join or host a room</a>`; }
    }
  };
  const timer = setInterval(poll, 1000);
  const tick = setInterval(() => {
    const t = $("[data-timer]", root);
    if (st?.phase !== "draw") { $("b", t).textContent = "–"; $(".arc", t).setAttribute("stroke-dashoffset", "0"); t.classList.remove("low"); return; }
    const left = Math.max(0, (deadline - performance.now()) / 1000), sec = Math.ceil(left);
    $(".arc", t).setAttribute("stroke-dashoffset", String(RING * (1 - left / st.seconds)));
    $("b", t).textContent = sec; t.classList.toggle("low", sec <= 5); t.setAttribute("aria-label", `${sec} seconds left`);
    if (sec !== lastSec && sec <= 5 && sec > 0 && !st.me.solved) sfx.tick();
    if (sec === 0 && lastSec !== 0 && drawing() && pad.hasInk() && pad.version !== seen) guess(); // one last look, even mid-stroke
    lastSec = sec;
  }, 100);
  $("[data-leave]", root).onclick = async () => {
    try { await api(`/room/${code}/leave`, { pid }); } catch { /* the room may be gone already */ }
    forgetRoom(code); location.hash = "#/room";
  };
  const back = () => { if (!document.hidden) poll(); }; // a page in the background asks rarely: catch up at once
  document.addEventListener("visibilitychange", back);
  const key = (e) => { if (e.key.toLowerCase() === "z" && !e.target.closest("input")) { e.preventDefault(); pad.undo(); } };
  addEventListener("keydown", key);
  poll();
  return () => { alive = false; clearInterval(timer); clearInterval(tick); removeEventListener("keydown", key); document.removeEventListener("visibilitychange", back); };
}

/* ------------------------------------------------------------------ router */
const ROUTES = { account: [account, "Account"], "": [home, "You draw, AI guesses!"], play: [play, "Playing"], result: [over, "Result"],
  daily: [dailyPage, "Daily challenge"], levels: [levelsPage, "Levels"], room: [roomPage, "Class room"], badges: [badgesPage, "Badges"],
  free: [free, "Free draw"], "ai-draws": [aiDraw, "AI draws"], "ai-thinks": [replayScreen, "Watch the AI think"] };
const app = $("#app");
let cleanup = null;
function route() {
  cleanup?.(); cleanup = null;
  talk?.abort(); talk = null;
  const key = location.hash.replace(/^#\/?/, "").split("?")[0];
  const [screen, title] = ROUTES[key] || ROUTES[""];
  const sub = key === "play" || key === "result" ? (location.hash.includes("daily") || RUN?.mode === "daily" && key === "result" ? "daily" : location.hash.includes("level") || RUN?.mode === "levels" && key === "result" ? "levels" : "") : key;
  SKIN = { free: "bong", "ai-draws": "co", "ai-thinks": "lup", daily: "sun", levels: "flag", room: "horn" }[sub] || "tictac";
  document.title = `${title} · DoodleMind`;
  app.innerHTML = "";
  cleanup = screen(app) || null;
  scrollTo(0, 0);
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-mute]");
  if (!b) return;
  store.muted = !store.muted;
  for (const m of $$("[data-mute]")) m.outerHTML = muteBtn();
  if (talk && !talk.quiet()) remark(app, store.muted ? "Shh… I'll be quiet." : "Beep! I'm back.", store.muted ? "nod" : "jump", store.muted ? "ngu" : "vui");
});
document.addEventListener("change", (e) => { if (e.target.matches("[data-keep]")) store.keep = e.target.checked; });
addEventListener("hashchange", route);
(async () => {
  try { META = await api("/meta"); } catch { /* the screens show the error when they call the AI */ }
  if (store.token) {
    try { const m = await api("/auth/me"); store.signIn({ token: store.token, name: m.name }); }
    catch (e) { if (e.status === 401) store.signOut(); }
  }
  await loadMe();
  route();
})();
