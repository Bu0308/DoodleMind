/* DoodleMind web page. The rules and the score live on the server (game.py);
   this file draws the screens, the canvas and the robot. */
import { ICONS } from "./icons.js";

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const icon = (n) => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${ICONS[n] || ""}</svg>`;
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const num = (n, d = 0) => Number(n).toLocaleString("vi-VN", { maximumFractionDigits: d });
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

async function api(path, body) {
  const headers = store.token ? { Authorization: "Bearer " + store.token } : {};
  const init = body === undefined ? { headers } : { method: "POST", headers: { ...headers, "Content-Type": "application/json" }, body: JSON.stringify(body) };
  let res;
  try { res = await fetch("/api" + path, init); } catch { throw new Error("Mất kết nối với máy chủ."); }
  if (!res.ok) {
    let msg = "AI gặp lỗi, thử lại nhé.";
    try { msg = (await res.json()).detail || msg; } catch { /* keep default */ }
    const err = new Error(typeof msg === "string" ? msg : "AI gặp lỗi, thử lại nhé.");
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
  get muted() { return localStorage.getItem("dm.muted") === "1"; },
  set muted(v) { localStorage.setItem("dm.muted", v ? "1" : "0"); },
};
/* Who is playing: the signed-in account, else the typed name. */
const who = () => store.account || store.player || "Ẩn danh";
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

/* ---------------------------------------------------------------- âm thanh */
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
const FACE = {
  cho: { bulb: "var(--hl)", arm: "chin", face: `<circle cx="68" cy="66" r="11" fill="#fff"/><circle cx="106" cy="66" r="11" fill="#fff"/><circle cx="63" cy="70" r="5" fill="var(--eye)" stroke="none"/><circle cx="101" cy="70" r="5" fill="var(--eye)" stroke="none"/><path d="M58 50c6-2 13-2 19 0"/><path d="M96 50c6-2 13-2 19 0"/><path d="M76 88c5 4 15 4 20 0"/>` },
  "boi-roi": { bulb: "var(--hl)", arm: "chin", face: `<circle cx="68" cy="66" r="11" fill="#fff"/><circle cx="106" cy="68" r="8" fill="#fff"/><circle cx="71" cy="63" r="5" fill="var(--eye)" stroke="none"/><circle cx="104" cy="70" r="3.5" fill="var(--eye)" stroke="none"/><path d="M57 46l20 5"/><path d="M96 52c7-6 15-7 21-1"/><path d="M70 90l6-4 6 4 6-4 6 4 6-4"/><path d="M150 38c-5 8-6 12-2 15 4 2 8-2 6-7z" fill="var(--ai-bg)" stroke="var(--ai)" stroke-width="2"/><text x="14" y="34" font-family="Mali" font-weight="700" font-size="26" fill="var(--eye)" stroke="none">?</text>` },
  nghi: { bulb: "var(--hl)", arm: "chin", face: `<circle cx="68" cy="66" r="11" fill="#fff"/><circle cx="106" cy="66" r="11" fill="#fff"/><circle cx="72" cy="61" r="5" fill="var(--eye)" stroke="none"/><circle cx="110" cy="61" r="5" fill="var(--eye)" stroke="none"/><path d="M57 48c7-3 14-3 20-1"/><path d="M96 44c8-6 17-5 22 0"/><path d="M74 90c4-3 8-3 12 0s8 3 12 0"/>` },
  "sap-ra": { bulb: "var(--primary)", arm: "chin", face: `<circle cx="68" cy="65" r="13" fill="#fff"/><circle cx="106" cy="65" r="13" fill="#fff"/><circle cx="69" cy="64" r="6" fill="var(--eye)" stroke="none"/><circle cx="107" cy="64" r="6" fill="var(--eye)" stroke="none"/><path d="M55 43c6-5 16-5 22 0"/><path d="M95 43c6-5 16-5 22 0"/><ellipse cx="86" cy="91" rx="5" ry="6" fill="var(--ink)"/><path d="M150 22l6-8M156 34l9-3M144 16l1-9" stroke="var(--primary)"/>` },
  vui: { bulb: "var(--ok)", arm: "up", face: `<path d="M58 70c4-9 16-9 20 0"/><path d="M96 70c4-9 16-9 20 0"/><path d="M70 83c8 13 26 13 32 0z" fill="#fff"/><circle cx="54" cy="84" r="6" fill="#ffc9c9" stroke="none"/><circle cx="120" cy="84" r="6" fill="#ffc9c9" stroke="none"/>` },
  buon: { bulb: "#c9c2b6", arm: "down", face: `<circle cx="68" cy="67" r="11" fill="#fff"/><circle cx="106" cy="67" r="11" fill="#fff"/><circle cx="67" cy="72" r="5" fill="var(--eye)" stroke="none"/><circle cx="105" cy="72" r="5" fill="var(--eye)" stroke="none"/><path d="M58 52l18-6"/><path d="M98 46l18 6"/><path d="M74 95c5-6 17-6 22 0"/><path d="M58 82c-3 5-3 8 0 9 3-1 3-4 0-9z" fill="var(--ai-bg)" stroke="var(--ai)" stroke-width="2"/>` },
  ngu: { bulb: "#c9c2b6", arm: "down", face: `<path d="M58 66c6 5 14 5 20 0"/><path d="M96 66c6 5 14 5 20 0"/><circle cx="86" cy="90" r="3.5"/><text x="142" y="34" font-family="Mali" font-size="18" fill="var(--muted)" stroke="none">z</text><text x="152" y="20" font-family="Mali" font-size="13" fill="var(--muted)" stroke="none">z</text>` },
  loi: { bulb: "var(--bad)", arm: "down", face: `<path d="M61 59l14 14M75 59l-14 14"/><path d="M99 59l14 14M113 59l-14 14"/><path d="M72 91c4-4 8 4 12 0s8 4 12 0"/>` },
};
const ARM = {
  chin: `<path d="M124 132l22 22-32-40"/><circle cx="110" cy="110" r="9" fill="var(--surface)"/><path d="M104 104c3-5 9-6 12-2"/>`,
  up: `<path d="M124 132l28-20 4-32"/><circle cx="156" cy="72" r="9" fill="var(--surface)"/>`,
  down: `<path d="M122 134l20 24-6 20"/><circle cx="135" cy="181" r="6" fill="var(--surface)"/>`,
};
/* One robot per mode. All share the eight faces (FACE) and the arm poses (ARM); each has
   its own head, body, top and colour. SKIN is set by the router for the screen on show. */
const SKINS = {
  // Thử thách: square head, orange, a stopwatch knob on top
  tictac: {
    tint: "#fff0e3", eye: "#2b2b2b",
    hand: `<path d="M39 181l-14-8"/><circle cx="19" cy="168" r="9" fill="#fff"/><path d="M19 162v6l4 3"/><path d="M19 157v-3"/>`,
    top: (b) => `<path d="M87 32V20"/><rect x="79" y="8" width="16" height="10" rx="3" fill="${b}"/><path d="M95 13h5"/>`,
    head: `<path d="M40 36c16-6 78-7 94-1 5 18 5 52 0 72-18 6-76 6-94 0-5-18-5-54 0-71z"/><path d="M33 58v26M141 58v26" stroke="var(--primary)" stroke-width="5"/>`,
    body: `<path d="M50 120c22-5 54-5 74 0 4 20 4 50 0 68-22 5-52 5-74 0-4-18-4-48 0-68z"/>`,
    chest: `<path d="M72 170h30"/>`,
  },
  // Vẽ tự do: round cloud-like head, blue, two springy feelers
  bong: {
    tint: "#e8efff", eye: "var(--ai)",
    hand: `<path d="M39 181l-12-18" stroke-width="7" stroke="#ffd43b"/><path d="M27 163l-3-5" stroke-width="7" stroke="var(--ink)"/>`,
    top: (b) => `<path d="M66 34c-4-8-2-14-8-20"/><circle cx="57" cy="12" r="5" fill="${b}"/><path d="M108 34c4-8 2-14 8-20"/><circle cx="117" cy="12" r="5" fill="${b}"/>`,
    head: `<path d="M87 30c32 0 52 13 52 40s-18 40-52 40-52-12-52-40 20-40 52-40z"/>`,
    body: `<path d="M52 118c22-6 48-6 70 0 8 22 6 50-2 70-20 5-46 5-66 0-8-20-10-48-2-70z"/>`,
    chest: `<path d="M68 172c6-8 10 6 16-2s10 6 16-2"/>`,
  },
  // AI vẽ hộ: painter with a beret and paint spots, green
  co: {
    tint: "#e9f8ec", eye: "#2b8a3e",
    hand: `<path d="M39 181 22 150"/><path d="M22 150c-6-4-8-12-4-16 6 2 10 8 8 14z" fill="#ff8787"/>`,
    top: (b) => `<path d="M44 40c-2-14 30-26 64-20 18 3 30 10 28 18-28-6-62-6-92 2z" fill="#ff8787"/><path d="M90 20c0-6 4-8 7-6"/><circle cx="99" cy="13" r="4" fill="${b}"/>`,
    head: `<path d="M42 40c16-4 74-5 90 0 5 18 5 50 0 68-18 6-72 6-90 0-5-18-5-50 0-68z"/>`,
    body: `<path d="M50 120c22-5 54-5 74 0 4 20 4 50 0 68-22 5-52 5-74 0-4-18-4-48 0-68z"/>`,
    chest: `<circle cx="66" cy="132" r="4" fill="#ff8787" stroke="none"/><circle cx="108" cy="130" r="4" fill="var(--ai)" stroke="none"/><circle cx="104" cy="174" r="4" fill="#ffd43b" stroke="none"/>`,
  },
  // AI nghĩ: old TV head with a screen and V antennas, purple
  lup: {
    tint: "#efeaff", eye: "#7048e8",
    hand: `<path d="M39 181 29 166"/><circle cx="23" cy="156" r="11" fill="#fff" fill-opacity=".6"/><path d="M18 151c2-3 5-4 8-3" stroke-width="2"/>`,
    top: (b) => `<path d="M76 32 60 12M98 32l16-20"/><circle cx="58" cy="10" r="4.5" fill="${b}"/><circle cx="116" cy="10" r="4.5" fill="${b}"/>`,
    head: `<rect x="36" y="32" width="102" height="80" rx="12"/><rect x="46" y="40" width="82" height="62" rx="16" fill="#fff"/>`,
    body: `<path d="M56 120c20-4 42-4 62 0 3 22 3 48 0 68-20 4-42 4-62 0-3-20-3-46 0-68z"/>`,
    chest: `<circle cx="72" cy="172" r="4"/><circle cx="102" cy="172" r="4"/>`,
  },
};
let SKIN = "tictac";
const robot = (k, skin = SKIN) => {
  const f = FACE[k] || FACE.cho, r = SKINS[skin] || SKINS.tictac;
  return `<svg class="thinker" data-face="${k}" data-skin="${skin}" style="--eye:${r.eye}" viewBox="0 0 170 196" fill="none" stroke="var(--ink)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
  <g class="body"><g fill="${r.tint}">${r.body}</g>
  <circle cx="87" cy="148" r="8" fill="${f.bulb}"/>${r.chest}<path d="M78 110v10M96 110v10"/>
  <path d="M52 134l-20 24 6 20"/>${r.hand}<circle cx="39" cy="181" r="6" fill="var(--surface)"/>
  <g class="head">${r.top(f.bulb)}<g fill="${r.tint}">${r.head}</g>${f.face}</g>${ARM[f.arm]}</g></svg>`;
};
const DOTS = `<svg class="think-dots" viewBox="0 0 120 58" aria-hidden="true"><circle cx="34" cy="10" r="8"/><circle cx="50" cy="32" r="6"/><circle cx="62" cy="50" r="4"/></svg>`;
const aiCol = (face, html, note = "", extra = "") =>
  `<div class="ai-col ${extra}"><div class="think" role="status" aria-live="polite" data-think>${html}</div>${DOTS}<div class="bot" data-bot>${robot(face)}</div>${note ? `<p class="ai-note">${note}</p>` : ""}</div>`;

function setAI(root, face, html, err = false) {
  const t = $("[data-think]", root), bot = $("[data-bot]", root);
  if (!t) return;
  if (t.innerHTML !== html || t.classList.contains("err") !== err) {
    t.innerHTML = html;
    t.className = "think" + (err ? " err" : "");
    void t.offsetWidth;
    t.classList.add("swap");
  }
  if (bot && $("svg", bot)?.dataset.face !== face) bot.innerHTML = robot(face);
}

const nm = (g) => esc(g.vi || g.en);
const Nm = (g) => { const t = g.vi || g.en; return esc(t.charAt(0).toUpperCase() + t.slice(1)); };
/* Face and words of the robot for a list of guesses. Same steps as the design:
   no ink → cho, first guess under 25 % → boi-roi, under 50 % → nghi, from 50 % → sap-ra, right word → vui. */
function readGuesses(g, word) {
  if (!g || !g.length) return ["cho", "<span>Đang chờ bạn vẽ…</span>"];
  const [a, b, c, d] = g;
  if (word && a.en === word) return ["vui", `<span><b>${Nm(a)}</b>! Đúng chưa nè?</span>`];
  if (!word && a.p >= 0.8) return ["vui", `<span>Chắc chắn là <b>${nm(a)}</b>!</span>`];
  if (a.p >= 0.5) return ["sap-ra", `<span>À! Hình như là <b>${nm(a)}</b>…</span><small>Thêm một nét nữa thôi!</small>`];
  if (a.p >= 0.25 && b) return ["nghi", `<span>Hmm… <b>${nm(a)}</b>?<br>Hay là <b>${nm(b)}</b> nhỉ?</span>${c ? `<small>Cũng có thể: ${[c, d].filter(Boolean).map(nm).join(", ")}…</small>` : ""}`];
  return ["boi-roi", `<span>Hmm… <b>${nm(a)}</b> à?</span><small>Chưa chắc lắm…</small>`];
}

/* ------------------------------------------------------------- khung vẽ */
const PEN = "#1f2937";
const HINT = (text) => `<div class="hint">${icon("pencil")}<span>${text}</span></div>`;

class Pad {
  constructor(el, { onStroke = null, readonly = false, hint = "Vẽ nét đầu tiên vào đây" } = {}) {
    this.el = el; this.cv = $("canvas", el); this.cv.width = this.cv.height = 600;
    this.ctx = this.cv.getContext("2d"); this.strokes = []; this.tool = "pen"; this.cur = null;
    this.onStroke = onStroke; this.locked = false; this.hint = hint;
    el.classList.toggle("readonly", readonly);
    this.showHint(true);
    if (readonly) return;
    el.addEventListener("pointerdown", (e) => this.down(e));
    el.addEventListener("pointermove", (e) => this.move(e));
    el.addEventListener("pointerup", () => this.up());
    el.addEventListener("pointercancel", () => this.up());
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
    this.strokes.push(this.cur); this.showHint(false); this.paint(this.cur);
  }
  move(e) {
    if (!this.cur) return;
    const co = e.getCoalescedEvents?.();
    const evs = co?.length ? co : [e];
    for (const ev of evs) {
      const p = this.pos(ev), q = this.cur.pts.at(-1);
      if (Math.hypot(p[0] - q[0], p[1] - q[1]) < 1.5) continue;
      this.cur.pts.push(p); this.segment(this.cur.tool, q, p);
    }
  }
  up() {
    if (!this.cur) return;
    this.cur = null;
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
  undo() { if (!this.strokes.length || this.locked) return; this.strokes.pop(); this.redraw(); if (!this.hasInk()) this.showHint(true); this.onStroke?.(); }
  clear() { this.strokes = []; this.redraw(); this.showHint(true); }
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

const canvasHtml = (label = "Khung vẽ") => `<div class="canvas" data-pad><canvas role="img" aria-label="${label}"></canvas></div>`;
const toolsHtml = () => `<div class="tools" role="toolbar" aria-label="Công cụ vẽ">
  <button class="icon-btn" data-tool="pen" aria-pressed="true" aria-label="Bút" title="Bút">${icon("pencil")}</button>
  <button class="icon-btn" data-tool="eraser" aria-pressed="false" aria-label="Tẩy" title="Tẩy">${icon("eraser")}</button>
  <button class="icon-btn" data-act="undo" aria-label="Hoàn tác" title="Hoàn tác (Z)">${icon("undo-2")}</button>
  <span class="spacer"></span>
  <button class="btn sm" data-act="clear">${icon("trash-2")}Xoá hết</button></div>`;
function bindTools(root, pad) {
  for (const b of $$("[data-tool]", root)) b.onclick = () => {
    pad.tool = b.dataset.tool;
    for (const o of $$("[data-tool]", root)) o.setAttribute("aria-pressed", String(o === b));
  };
  $("[data-act=undo]", root).onclick = () => pad.undo();
  $("[data-act=clear]", root).onclick = () => { if (pad.locked) return; pad.clear(); pad.onStroke?.(); };
}
/* Send the newest drawing; if the player draws while the AI is busy, only the newest one goes next. */
function latest(send) {
  let busy = false, again = false;
  return async function go() {
    if (busy) { again = true; return; }
    busy = true;
    try { await send(); } finally { busy = false; if (again) { again = false; go(); } }
  };
}

/* -------------------------------------------------------------- khung chung */
const MODES = [["#/", "timer", "Thử thách"], ["#/tu-do", "brush", "Vẽ tự do"], ["#/ai-ve", "wand-sparkles", "AI vẽ hộ"], ["#/ai-nghi", "eye", "AI nghĩ"]];
const muteBtn = () => `<button class="icon-btn" data-mute aria-label="${store.muted ? "Bật âm thanh" : "Tắt âm thanh"}" title="${store.muted ? "Bật âm thanh" : "Tắt âm thanh"}">${icon(store.muted ? "volume-x" : "volume-2")}</button>`;
function topbar(active) {
  const best = ME?.points != null ? ` · Kỷ lục ${num(ME.points)}` : "";
  const chip = store.account
    ? `<a class="chip" href="#/tai-khoan" title="Tài khoản của bạn">${icon("user-round")}<span class="nm">${esc(store.account)}</span>${best}</a>`
    : `<a class="chip" href="#/tai-khoan">${icon("log-in")}<span>Đăng nhập</span></a>`;
  return `<header class="topbar"><a class="logo" href="#/" aria-label="DoodleMind, về trang chủ"><span class="logo-mark">${icon("pencil")}</span><span class="logo-text">DoodleMind</span></a>
  <nav class="nav" aria-label="Chế độ">${MODES.map(([h, i, t]) => `<a href="${h}" title="${t}" ${h === active ? 'aria-current="page"' : ""}>${icon(i)}<span>${t}</span></a>`).join("")}</nav>
  <span class="spacer"></span>${chip}${muteBtn()}</header>`;
}
function boardHtml(board, title = "Bảng kỷ lục") {
  const rows = board?.rows || [];
  const body = rows.length
    ? rows.map((r, i) => `<div class="b-row ${i === 0 ? "first" : ""} ${r.me ? "me" : ""}"><span class="rank">${i + 1}</span><span class="nm">${esc(r.name)}${r.account ? `<span class="acct-badge" title="Tài khoản đã đăng ký" aria-label="tài khoản đã đăng ký">${icon("user-round")}</span>` : ""}</span><span class="pt">${num(r.points)}</span></div>`).join("")
    : `<p class="muted">Chưa ai chơi. Bạn là người đầu tiên!</p>`;
  const mine = board?.rank && board.rank > rows.length ? `<p class="muted" style="font-size:16px">Bạn đang hạng ${board.rank}/${board.players}.</p>` : "";
  return `<section class="sheet board"><h3>${icon("trophy")}${title}</h3>${body}${mine}</section>`;
}
async function loadMe() {
  try {
    const b = await api("/board?me=" + encodeURIComponent(who()));
    ME = b.me_points != null ? { points: b.me_points, rank: b.rank } : null;
    return b;
  } catch { return null; }
}

/* ----------------------------------------------------------- trang chủ */
function home(root) {
  root.innerHTML = `<div class="home"><div class="book">
  <nav class="tabs" aria-label="Chế độ">${MODES.map(([h, i, t]) => `<a href="${h}" ${h === "#/" ? 'aria-current="page"' : ""}>${icon(i)}${t}</a>`).join("")}</nav>
  <div class="spread">
    <section class="page left">
      <div class="row"><a class="logo" href="#/"><span class="logo-mark">${icon("pencil")}</span>DoodleMind</a><span class="spacer"></span>${muteBtn()}</div>
      <h1 style="font-size:52px">Vẽ đi, <span class="scribble-under">AI đoán!</span></h1>
      ${aiCol("vui", `<span>Chào bạn! Vẽ gì mình cũng đoán thử.</span><small>Mình biết 345 thứ, từ con mèo tới tháp Eiffel.</small>`, "", "compact hello")}
      ${store.account
        ? `<p class="acct-line">${icon("user-round")}<span>Bạn đang chơi bằng tài khoản <b>${esc(store.account)}</b>.</span> <a href="#/tai-khoan">Đổi</a></p>`
        : `<form class="field" data-form><label for="pn">Tên bạn hoặc nhóm</label>
        <input id="pn" class="input" maxlength="24" autocomplete="nickname" placeholder="Ví dụ: Nhóm 1" value="${esc(store.player)}"></form>
        <p class="acct-line muted">Muốn giữ tên và kỷ lục? <a href="#/tai-khoan?dang-ky">Tạo tài khoản</a> hoặc <a href="#/tai-khoan">đăng nhập</a>. Không bắt buộc.</p>`}
      <p class="best-line" data-best></p>
      <div class="row"><button class="btn primary big" data-go>${icon("play")}Chơi ngay</button><span class="muted" data-kbd>hoặc bấm <kbd>Space</kbd></span></div>
    </section>
    <section class="page">
      <h2 style="font-size:28px">Cách chơi</h2>
      <ol class="rules">
        <li>Nhận một từ tiếng Anh, ví dụ <span class="hl">bicycle</span>. Vẽ nó ra.</li>
        <li>AI đoán ra càng nhanh, bạn càng nhiều điểm.</li>
        <li>Đúng liền 3 từ: điểm nhân lên, tới <b>x3</b>.</li>
        <li>Bạn có <b>3 tim</b>. Hết giờ hay bỏ qua mất 1 tim.</li>
        <li>Mỗi từ đoán ra, đồng hồ ngắn lại 1 giây.</li>
      </ol>
      <div data-board>${boardHtml(META.board)}</div>
      ${META.lan_url ? `<p class="lan">${icon("wifi")}<span>Bạn bè cùng Wi-Fi mở <b>${esc(META.lan_url)}</b> để chơi chung bảng kỷ lục.</span></p>` : ""}
    </section>
  </div></div></div>`;
  const input = $("#pn", root);
  const showBest = (b) => {
    const el = $("[data-best]", root);
    if (!el) return; // the player already left the home page
    el.innerHTML = b?.me_points != null
      ? `${icon("trophy")}<span>Kỷ lục của bạn: <b>${num(b.me_points)}</b>${b.rank ? ` · hạng ${b.rank}` : ""}</span>`
      : `<span class="muted">Chưa có kỷ lục. Chơi ván đầu nào!</span>`;
    if (b) $("[data-board]", root).innerHTML = boardHtml(b);
  };
  loadMe().then(showBest);
  const onMe = (e) => showBest(e.detail);
  addEventListener("dm:me", onMe);
  let t;
  input?.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { store.player = input.value.trim(); loadMe().then(showBest); }, 350); });
  const go = () => { if (input) store.player = input.value.trim(); RUN = null; location.hash = "#/choi"; };
  $("[data-go]", root).onclick = go;
  if (input) $("[data-form]", root).onsubmit = (e) => { e.preventDefault(); go(); };
  const key = (e) => { if (e.code === "Space" && !e.target.closest("input, textarea, button, a")) { e.preventDefault(); go(); } };
  addEventListener("keydown", key);
  if (matchMedia("(pointer: coarse)").matches) $("[data-kbd]", root).remove();
  return () => { removeEventListener("keydown", key); removeEventListener("dm:me", onMe); };
}

/* -------------------------------------------------------------- tài khoản */
function account(root) {
  const signedIn = store.account;
  let mode = location.hash.includes("dang-ky") ? "up" : "in";
  root.innerHTML = `${topbar("")}<main class="wrap auth-wrap"><section class="sheet auth" data-auth></section></main>`;
  const box = $("[data-auth]", root);
  if (signedIn) {
    box.innerHTML = `${aiCol("vui", `<span>Chào <b>${esc(signedIn)}</b>!</span><small>${ME?.points != null ? `Kỷ lục của bạn: ${num(ME.points)} điểm.` : "Bạn chưa có kỷ lục nào."}</small>`, "", "compact")}
      <p>Tên <b>${esc(signedIn)}</b> là của bạn: không ai khác chơi được bằng tên này, và kỷ lục luôn giữ cho bạn.</p>
      <div class="row"><a class="btn primary" href="#/choi">${icon("play")}Chơi ngay</a><button class="btn" data-out>${icon("log-out")}Đăng xuất</button></div>`;
    $("[data-out]", root).onclick = async () => { store.signOut(); ME = null; await loadMe(); toast("Đã đăng xuất."); location.hash = "#/"; };
    return;
  }
  const draw = () => {
    const up = mode === "up";
    box.innerHTML = `<div class="seg" role="tablist" aria-label="Đăng nhập hoặc tạo tài khoản">
        <button role="tab" aria-selected="${!up}" data-mode="in">${icon("log-in")}Đăng nhập</button>
        <button role="tab" aria-selected="${up}" data-mode="up">${icon("user-round")}Tạo tài khoản</button></div>
      ${aiCol(up ? "vui" : "cho", up ? `<span>Tạo tài khoản để giữ tên của bạn.</span><small>Kỷ lục luôn là của bạn, không ai chơi trùng tên được.</small>` : `<span>Mừng bạn quay lại!</span>`, "", "compact")}
      <form class="auth-form" data-f novalidate>
        <div class="field"><label for="an">Tên người chơi</label><input id="an" class="input" name="name" maxlength="24" autocomplete="username" required value="${esc(store.player)}" placeholder="Ví dụ: Nhóm 1"></div>
        <div class="field"><label for="ap">Mật khẩu</label><input id="ap" class="input" name="password" type="password" autocomplete="${up ? "new-password" : "current-password"}" required ${up ? 'minlength="6"' : ""}>${up ? `<small class="muted">Ít nhất 6 ký tự.</small>` : ""}</div>
        <p class="form-err" data-err role="alert" hidden></p>
        <button class="btn primary" type="submit">${up ? `${icon("user-round")}Tạo tài khoản` : `${icon("log-in")}Đăng nhập`}</button>
      </form>
      <p class="muted">Không muốn tạo tài khoản? <a href="#/">Nhập tên rồi chơi luôn</a>.</p>`;
    for (const b of $$("[data-mode]", box)) b.onclick = () => { mode = b.dataset.mode; draw(); $("#an", box).focus(); };
    const f = $("[data-f]", box), err = $("[data-err]", box);
    f.onsubmit = async (e) => {
      e.preventDefault();
      const name = f.name.value.trim(), password = f.password.value;
      const fail = (m, el) => { err.textContent = m; err.hidden = false; el?.focus(); };
      if (!name) return fail("Nhập tên người chơi nhé.", f.name);
      if (!password) return fail("Nhập mật khẩu nhé.", f.password);
      if (up && password.length < 6) return fail("Mật khẩu cần ít nhất 6 ký tự.", f.password);
      const btn = $("button[type=submit]", f);
      btn.disabled = true; err.hidden = true;
      try {
        const r = await api(up ? "/auth/signup" : "/auth/login", { name, password });
        store.signIn(r); store.player = r.name;
        await loadMe();
        toast(up ? `Đã tạo tài khoản ${r.name}!` : `Chào ${r.name}!`);
        location.hash = "#/";
      } catch (e2) { fail(e2.message, f.password); }
      finally { btn.disabled = false; }
    };
  };
  draw();
}

/* -------------------------------------------------------------- đang chơi */
const HEART = `<path d="M16 27C9 22 4 17.5 4 11.8 4 8 7 5 10.6 5c2.4 0 4.3 1.3 5.4 3.2C17.1 6.3 19 5 21.4 5 25 5 28 8 28 11.8 28 17.5 23 22 16 27z"/>`;
const RING = 2 * Math.PI * 40;
const timerHtml = () => `<div class="timer" data-timer role="timer"><svg viewBox="0 0 92 92" aria-hidden="true"><circle cx="46" cy="46" r="40" stroke="#e7e0d3" stroke-width="8" fill="var(--surface)"/>
  <circle class="arc" cx="46" cy="46" r="40" stroke="var(--primary)" stroke-width="8" fill="none" stroke-linecap="round" stroke-dasharray="${RING}" stroke-dashoffset="0"/></svg><b>–</b></div>`;

function play(root) {
  const player = who();
  root.innerHTML = `${topbar("#/")}<main class="wrap">
  <div class="top">
    <div class="wordcard" data-word><span class="tape"></span><span class="lbl">Đang lấy từ…</span><span class="word">…</span></div>
    <div class="hud"><div class="hearts" data-hearts></div><div class="score"><span data-score>0</span><small>điểm</small><span data-mult></span></div></div>
    <span class="spacer"></span>
    <button class="btn skip" data-skip title="Bỏ qua từ này, mất 1 tim">${icon("skip-forward")}<span>Bỏ qua (−1 tim)</span></button>
    ${timerHtml()}
  </div>
  <div class="grid2">
    <div class="pad-col">${canvasHtml("Khung vẽ của bạn")}${toolsHtml()}</div>
    ${aiCol("ngu", `<span>Đang thức dậy <span class="dots-wait"><i></i><i></i><i></i></span></span>`, "AI đoán lại sau mỗi nét vẽ.")}
  </div></main>`;

  let alive = true, st = null, phase = "loading", deadline = 0, timeoutSent = false, lastSec = null, lives = META.lives;
  const gallery = [];
  const padEl = $("[data-pad]", root);
  const pad = new Pad(padEl, { onStroke: () => { if (phase === "draw") { if (!pad.hasInk()) setAI(root, "cho", "<span>Đang chờ bạn vẽ…</span>"); else guess(); } } });
  bindTools(root, pad);
  pad.locked = true;
  $("[data-word] .lbl", root).textContent = "Sắp có từ đầu tiên…";

  const hud = (s, broke = false) => {
    $("[data-hearts]", root).innerHTML = Array.from({ length: s.max_lives }, (_, i) =>
      `<svg class="heart ${i < s.lives ? "" : "lost"} ${broke && i === s.lives ? "breaking" : ""}" viewBox="0 0 32 32" aria-hidden="true">${HEART}</svg>`).join("");
    $("[data-hearts]", root).setAttribute("aria-label", `Còn ${s.lives} tim`);
    $("[data-hearts]", root).setAttribute("role", "img");
    $("[data-score]", root).textContent = num(s.score);
    const m = $("[data-mult]", root), had = m.textContent;
    m.innerHTML = s.multiplier > 1 ? `<span class="mult" title="Điểm nhân lên nhờ chuỗi đúng liền">${icon("flame")}x${num(s.multiplier, 1)}</span>` : "";
    if (s.multiplier > 1 && m.textContent !== had) $(".mult", m)?.classList.add("bump");
    lives = s.lives;
  };
  const showWord = (s) => {
    const w = $("[data-word]", root);
    w.innerHTML = `<span class="tape"></span><span class="lbl">Từ thứ ${s.index} · vẽ cái này:</span><span class="word">${esc(s.word.en)}</span><span class="vi">(${esc(s.word.vi)})</span>`;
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
    setAI(root, "cho", "<span>Đang chờ bạn vẽ…</span>");
  }
  const tick = setInterval(() => {
    if (phase !== "draw" || !st) return;
    const left = Math.max(0, (deadline - performance.now()) / 1000), sec = Math.ceil(left);
    const t = $("[data-timer]", root);
    $(".arc", t).setAttribute("stroke-dashoffset", String(RING * (1 - left / st.seconds)));
    $("b", t).textContent = sec;
    t.classList.toggle("low", sec <= 5);
    t.setAttribute("aria-label", `Còn ${sec} giây`);
    if (sec !== lastSec && sec <= 5 && sec > 0) sfx.tick();
    lastSec = sec;
    if (left <= 0 && !timeoutSent) { timeoutSent = true; timeUp(); }
  }, 100);

  const guess = latest(async () => {
    if (phase !== "draw") return;
    try {
      const r = await api(`/run/${st.id}/guess`, { image: pad.png() });
      if (alive) handle(r);
    } catch (e) { if (alive && phase === "draw") setAI(root, "loi", `<span>${esc(e.message)}</span><small>Vẽ thêm một nét để thử lại.</small>`, true); }
  });
  function handle(r) {
    if (r.event === "solved") return solved(r);
    if (r.event === "fail") return failed(r);
    if (phase !== "draw") return;
    const [face, html] = readGuesses(r.guesses, st.word.en);
    setAI(root, face, html);
    if (r.state?.left != null) {
      const server = performance.now() + r.state.left * 1000;
      if (Math.abs(server - deadline) > 600) deadline = server;
    }
  }
  function solved(r) {
    phase = "between"; pad.locked = true; $("[data-skip]", root).disabled = true;
    setAI(root, "vui", `<span><b>${Nm(r.word)}</b>! Đúng chưa nè?</span><small>Đoán ra sau ${num(r.seconds, 1)} giây</small>`);
    stamp(`${icon("party-popper")}AI đoán ra rồi!`, false, `+${num(r.points)}`, r.multiplier > 1 ? `Chuỗi đúng: điểm x${num(r.multiplier, 1)}` : "");
    sfx.ding(); navigator.vibrate?.(40);
    gallery.push({ word: r.word, img: pad.snapshot(), ok: true, seconds: r.seconds, points: r.points });
    hud(r.state); st = { ...st, score: r.state.score };
    if (best != null && !beat && r.state.score > best) { beat = true; setTimeout(() => { if (alive) { toast("Vượt kỷ lục cũ rồi! Giữ tim nhé!"); sfx.record(); } }, 700); }
    setTimeout(next, reduced ? 900 : 1500);
  }
  function failed(r) {
    phase = r.state.phase === "over" ? "over" : "between"; pad.locked = true; $("[data-skip]", root).disabled = true;
    const w = r.word;
    setAI(root, "buon", `<span>Chịu thua rồi…</span><small>Từ đó là <b>${esc(w.en)}</b> (${esc(w.vi)})</small>`);
    stamp(r.reason === "skip" ? "Bỏ qua" : "Hết giờ!", true, "", `Từ đó là: ${esc(w.en)} (${esc(w.vi)})`);
    sfx.fail(); navigator.vibrate?.([60, 40, 60]);
    padEl.classList.remove("shake"); void padEl.offsetWidth; padEl.classList.add("shake");
    gallery.push({ word: w, img: pad.hasInk() ? pad.snapshot() : null, ok: false, skipped: r.reason === "skip" });
    hud(r.state, true);
    if (phase === "over") {
      RUN = { id: st.id, player, gallery, summary: r.summary };
      setTimeout(() => { if (alive) location.hash = "#/ket-qua"; }, 1900);
    } else setTimeout(next, reduced ? 1000 : 1700);
  }
  async function next() {
    if (!alive) return;
    try { startWord((await api(`/run/${st.id}/next`, {})).state); }
    catch (e) { setAI(root, "loi", `<span>${esc(e.message)}</span><div><button class="btn" data-retry>Thử lại</button></div>`, true); $("[data-retry]", root).onclick = next; }
  }
  async function timeUp() {
    phase = "waiting";
    try {
      const r = await api(`/run/${st.id}/timeout`, {});
      if (!alive) return;
      if (r.event === "fail") failed(r);
      else { phase = "draw"; timeoutSent = false; deadline = performance.now() + (r.state.left || 0.5) * 1000; }
    } catch (e) { phase = "draw"; timeoutSent = false; deadline = performance.now() + 1500; toast(e.message); }
  }
  $("[data-skip]", root).onclick = async () => {
    if (phase !== "draw") return;
    phase = "waiting"; $("[data-skip]", root).disabled = true;
    try { const r = await api(`/run/${st.id}/skip`, {}); if (alive && r.event === "fail") failed(r); else phase = "draw"; }
    catch (e) { phase = "draw"; $("[data-skip]", root).disabled = false; toast(e.message); }
  };
  const key = (e) => { if (e.key.toLowerCase() === "z" && !e.target.closest("input")) { e.preventDefault(); pad.undo(); } };
  addEventListener("keydown", key);

  hud({ max_lives: META.lives, lives: META.lives, score: 0, multiplier: 1 });
  let best = null, beat = false, quitSent = false;
  /* Leaving mid-run still counts: the server ends the run and keeps the score. */
  const quit = () => {
    if (quitSent || !st || phase === "over") return;
    quitSent = true;
    const score = st.score;
    fetch(`/api/run/${st.id}/quit`, { method: "POST", keepalive: true })
      .then(() => loadMe())
      .then((b) => { if (score > 0) toast(`Đã lưu ván dở: ${num(score)} điểm.`); dispatchEvent(new CustomEvent("dm:me", { detail: b })); })
      .catch(() => {});
  };
  addEventListener("pagehide", quit);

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
      if (localStorage.getItem("dm.seen")) { setAI(root, "cho", "<span>Sẵn sàng chưa?</span>"); count(3); return; }
      setAI(root, "vui", "<span>Lần đầu chơi hả? Dễ lắm!</span>");
      layer.innerHTML = `<div class="howto"><h3>Cách chơi</h3><ol>
        <li>Đọc từ trên tờ giấy vàng, vẽ nó vào đây.</li>
        <li>Mình đoán sau mỗi nét. Mình đoán ra là bạn được điểm.</li>
        <li>Đoán càng nhanh càng nhiều điểm. Vẽ không được thì bấm <b>Bỏ qua</b> (mất 1 tim).</li></ol>
        <button class="btn primary big" data-ready>${icon("play")}Sẵn sàng!</button></div>`;
      const ready = () => { localStorage.setItem("dm.seen", "1"); removeEventListener("keydown", onKey); setAI(root, "cho", "<span>Sẵn sàng chưa?</span>"); count(3); };
      const onKey = (e) => { if (e.code === "Space" || e.key === "Enter") { e.preventDefault(); ready(); } };
      addEventListener("keydown", onKey);
      $("[data-ready]", layer).onclick = ready;
      $("[data-ready]", layer).focus();
    });
  }

  async function begin() {
    try {
      const r = await api("/run", { player });
      if (!alive) return;
      best = r.best;
      sfx.start(); startWord(r.state);
    } catch (e) {
      if (e.status === 409) {
        setAI(root, "boi-roi", `<span>${esc(e.message)}</span><div class="row"><a class="btn sm" href="#/tai-khoan">${icon("log-in")}Đăng nhập</a><a class="btn sm" href="#/">Đổi tên</a></div>`, true);
        return;
      }
      setAI(root, "loi", `<span>${esc(e.message)}</span><div><button class="btn" data-retry>Thử lại</button></div>`, true);
      $("[data-retry]", root).onclick = begin;
    }
  }
  countdown().then(begin);
  return () => { quit(); alive = false; clearInterval(tick); removeEventListener("keydown", key); removeEventListener("pagehide", quit); };
}

/* ---------------------------------------------------------------- kết quả */
function over(root) {
  if (!RUN?.summary) { location.replace("#/"); return; }
  const s = RUN.summary, g = RUN.gallery;
  const item = (it) => `<figure class="g-item ${it.ok ? "ok" : "bad"}"><div class="img">${it.img ? `<img src="${it.img}" alt="Tranh ${esc(it.word.en)}">` : `<div class="empty" style="height:100%;display:grid;place-items:center">${it.skipped ? "Bỏ qua" : "Chưa vẽ"}</div>`}<span class="mark" aria-label="${it.ok ? "Đoán ra" : "Không ra"}">${it.ok ? "✓" : "✗"}</span></div>
    <figcaption><b>${esc(it.word.en)}</b><span>${esc(it.word.vi)}${it.ok ? ` · ${num(it.seconds, 1)}s · +${num(it.points)}` : ""}</span></figcaption></figure>`;
  const gap = s.previous_best != null && !s.record ? s.previous_best - s.score + 1 : null;
  root.innerHTML = `${topbar("#/")}<main class="wrap"><div class="grid2 res">
    <section class="sheet gallery"><h2>Tranh của bạn trong ván này</h2>${g.length ? `<div class="g-grid">${g.map(item).join("")}</div>` : `<p class="empty">Ván này chưa có tranh nào.</p>`}</section>
    <div style="display:grid;gap:22px;align-content:start;min-width:0">
      <section class="sheet res-card">
        <div class="res-head">${robot(s.record ? "vui" : "buon")}<span class="stamp ${s.record ? "" : "bad"}">${s.record ? `${icon("trophy")}Kỷ lục mới!` : "Hết tim rồi!"}</span></div>
        <div class="stats"><div><small>Điểm</small><span class="big-num">${num(s.score)}</span></div><div><small>Đoán ra</small><span class="big-num">${s.solved}/${s.words}</span></div><div><small>Chuỗi dài nhất</small><span class="big-num">${s.best_streak}</span></div></div>
        ${gap ? `<p class="muted">Kỷ lục của bạn là ${num(s.previous_best)}. Chỉ thiếu ${num(gap)} điểm nữa thôi!</p>` : ""}
        <div class="quote" data-cap>AI đang ngắm bức vẽ của bạn <span class="dots-wait"><i></i><i></i><i></i></span></div>
        <div class="row"><button class="btn primary big" data-again>${icon("rotate-ccw")}Chơi lại</button><button class="btn" data-share>${icon("share-2")}Khoe điểm</button><a class="btn ghost" href="#/">Về trang chủ</a></div>
        <p class="muted" style="font-size:16px" data-kbd>Bấm <kbd>Space</kbd> để chơi lại ngay.</p>
      </section>
      ${boardHtml(s.board)}
    </div></div></main>`;
  (s.record ? sfx.record : sfx.over)();
  if (s.board?.rank) ME = { points: Math.max(s.score, s.previous_best || 0), rank: s.board.rank };
  api(`/run/${RUN.id}/caption`).then((c) => {
    const q = $("[data-cap]", root); if (!q) return;
    if (!c.caption) { q.remove(); return; }
    q.innerHTML = `<b>AI tả bức “${esc(c.word.en)}” của bạn:</b> “${esc(c.caption)}”`;
  }).catch(() => $("[data-cap]", root)?.remove());
  const again = () => { RUN = null; location.hash = "#/choi"; };
  $("[data-again]", root).onclick = again;
  $("[data-share]", root).onclick = async () => {
    const url = META.lan_url || location.origin;
    const text = `Mình được ${num(s.score)} điểm ở DoodleMind: vẽ cho AI đoán ra ${s.solved}/${s.words} từ, chuỗi dài nhất ${s.best_streak}. Vượt mình đi!`;
    try {
      if (navigator.share && matchMedia("(pointer: coarse)").matches) { await navigator.share({ title: "DoodleMind", text, url }); return; }
      if (!(await copy(`${text} ${url}`))) throw new Error("copy");
      toast("Đã chép lời khoe. Dán vào Zalo, Messenger là xong!");
    } catch (e) { if (e.name !== "AbortError") toast("Không chép được, bạn chụp màn hình nhé."); }
  };
  if (matchMedia("(pointer: coarse)").matches) $("[data-kbd]", root).remove();
  const key = (e) => { if (e.code === "Space" && !e.target.closest("input, button, a")) { e.preventDefault(); again(); } };
  addEventListener("keydown", key);
  return () => removeEventListener("keydown", key);
}

/* --------------------------------------------------------------- vẽ tự do */
function barsHtml(g, word = null, title = "AI đoán") {
  const rows = g?.length ? g.map((x, i) => `<div class="g-row ${i ? "" : "top"} ${word && x.en === word ? "right" : ""}"><span class="g-name">${nm(x)} ${x.vi ? `<small>${esc(x.en)}</small>` : ""}</span><span class="g-pct">${num(x.p * 100)}%</span><span class="g-bar"><i style="width:${Math.max(1, x.p * 100)}%"></i></span></div>`).join("")
    : `<p class="muted">Chưa có nét nào. Vẽ xong mỗi nét, AI đoán ở đây.</p>`;
  return `<h3>${icon("sparkles")}${title}</h3>${rows}`;
}

function free(root) {
  root.innerHTML = `${topbar("#/tu-do")}<main class="wrap">
  <div class="page-title"><h1>Vẽ tự do</h1><p class="muted">Vẽ gì cũng được, rồi hỏi AI.</p></div>
  <div class="grid2">
    <div class="pad-col">${canvasHtml()}${toolsHtml()}</div>
    <div class="free-col">
      ${aiCol("cho", "<span>Vẽ gì đó cho mình xem đi!</span>", "", "compact")}
      <section class="sheet alt guesses tight" data-bars>${barsHtml([])}</section>
      <section class="sheet panel">
        <h3 class="panel-h">${icon("message-circle-question")}Hỏi thêm AI</h3>
        <div class="row">
          <button class="btn sm" data-cap>${icon("sparkles")}Tả bức vẽ</button>
          <button class="btn sm" data-heat>${icon("scan-search")}AI nhìn vào đâu?</button>
        </div>
        <form class="row" data-ask><input class="input" name="q" placeholder="Hỏi bằng tiếng Anh: does it have wings?" aria-label="Câu hỏi bằng tiếng Anh" autocomplete="off"><button class="btn sm" type="submit">${icon("send")}Hỏi</button></form>
      </section>
      <details class="sheet panel opts">
        <summary>Tuỳ chỉnh cách AI đoán</summary>
        <label class="check"><input type="checkbox" data-ex checked><span>Dùng 10 tranh mẫu cho mỗi từ <span class="muted">(bỏ chọn: AI chỉ dựa vào chữ)</span></span></label>
        <div class="field"><label for="labels">Chỉ đoán trong các từ này</label><input id="labels" class="input" placeholder="ví dụ: con mèo, tiger, lion, Pikachu" autocomplete="off"><small class="muted">Cách nhau bằng dấu phẩy, bấm Enter. Để trống: 345 từ AI biết.</small></div>
      </details>
    </div>
  </div></main>`;
  let alive = true, asking = 0, busy = false;
  const padEl = $("[data-pad]", root);
  const pad = new Pad(padEl, { onStroke: () => { asking++; run(); } });
  bindTools(root, pad);
  const ex = $("[data-ex]", root), labels = $("#labels", root);
  const show = (g) => g.filter((x, i) => i === 0 || x.p >= 0.01);
  const run = latest(async () => {
    if (!pad.hasInk()) { $("[data-bars]", root).innerHTML = barsHtml([]); setAI(root, "cho", "<span>Vẽ gì đó cho mình xem đi!</span>"); return; }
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
    if (!pad.hasInk()) { setAI(root, "cho", "<span>Vẽ gì đó trước đã nhé!</span>"); return; }
    const my = ++asking; busy = true;
    for (const b of buttons()) b.disabled = true;
    setAI(root, "nghi", `<span>${thinking} <span class="dots-wait"><i></i><i></i><i></i></span></span>`);
    try { const [face, html] = await fn(); if (alive && my === asking) setAI(root, face, html); }
    catch (e) { if (alive) setAI(root, "loi", `<span>${esc(e.message)}</span>`, true); }
    finally { busy = false; for (const b of buttons()) b.disabled = false; }
  }
  $("[data-cap]", root).onclick = () => ask("Để mình ngắm kỹ…", async () => {
    const r = await api("/free/caption", { image: pad.png() });
    return ["vui", `<span>Mình thấy: “${esc(r.caption)}”</span>`];
  });
  $("[data-ask]", root).onsubmit = (e) => {
    e.preventDefault();
    const input = e.currentTarget.q, q = input.value.trim();
    if (!q) { input.focus(); return; }
    ask("Để mình nghĩ…", async () => {
      const r = await api("/free/ask", { image: pad.png(), question: q });
      input.value = "";
      return ["vui", `<small>Bạn hỏi: ${esc(r.question)}</small><span>Mình nghĩ: <b>${esc(r.answer)}</b></span>`];
    });
  };
  $("[data-heat]", root).onclick = () => ask("Để mình xem mình nhìn vào đâu…", async () => {
    const r = await api("/free/explain", { image: pad.png() });
    return ["vui", `<span>Chỗ màu nóng là chỗ mình nhìn để nhận ra <b>${nm(r.word)}</b>.</span><img class="heat-img" src="${r.image}" alt="Bản đồ nhiệt: chỗ AI nhìn khi đọc chữ ${esc(r.word.en)}">`];
  });
  return () => { alive = false; };
}

/* --------------------------------------------------------------- AI vẽ hộ */
function aiDraw(root) {
  const ideas = ["con mèo", "bicycle", "cá heo", "ngôi nhà", "The Eiffel Tower", "a dragon"];
  root.innerHTML = `${topbar("#/ai-ve")}<main class="wrap">
  <div class="page-title"><h1>AI vẽ hộ</h1><p class="muted">Gõ một con vật hay đồ vật. AI tìm trong ${num(META.pool)} tranh thật bức hợp nhất rồi vẽ lại từng nét.</p></div>
  <div class="grid2">
    <div class="pad-col">${canvasHtml("Tranh AI vẽ")}</div>
    <div style="display:grid;gap:18px;min-width:0">
      ${aiCol("cho", "<span>Muốn mình vẽ gì nào?</span>", "", "compact")}
      <section class="sheet panel">
        <form class="field" data-form><label for="what">AI vẽ gì đây?</label>
          <div class="row"><input id="what" class="input" placeholder="ví dụ: con mèo, bicycle, a dragon" autocomplete="off"><button class="btn primary" type="submit">${icon("pencil")}Vẽ đi</button></div></form>
        <div class="chips">${ideas.map((t) => `<button type="button" data-idea="${esc(t)}">${esc(t)}</button>`).join("")}</div>
        <button class="btn" data-again hidden>${icon("shuffle")}Vẽ bức khác</button>
        <div class="note" data-note></div>
      </section>
    </div>
  </div></main>`;
  let alive = true, rank = 0, text = "", anim = 0;
  const pad = new Pad($("[data-pad]", root), { readonly: true, hint: "Gõ một từ, AI sẽ vẽ ở đây" });
  async function draw(t, r) {
    text = t; rank = r; const my = ++anim;
    setAI(root, "nghi", `<span>Để mình tìm tranh <b>${esc(t)}</b>…</span>`);
    $("[data-note]", root).innerHTML = "";
    try {
      const d = await api("/draw", { text: t, rank: r });
      if (!alive || my !== anim) return;
      pad.showHint(false);
      setAI(root, "vui", `<span>Mình đang vẽ <b>${nm(d.hit)}</b>…</span>`);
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
      setAI(root, "vui", `<span>Xong! <b>${Nm(d.hit)}</b> nè.</span>`);
      $("[data-again]", root).hidden = false;
      const miss = d.known ? "" : `“${esc(d.text)}” không có trong 345 từ AI biết, nên AI chọn từ gần nghĩa nhất: <b>${esc(d.hit.en)}</b> (${esc(d.hit.vi)}). `;
      $("[data-note]", root).innerHTML = `<p>${miss}Đây là tranh thật của một người chơi Quick, Draw! (${esc(d.country)}), ${d.strokes.length} nét. AI chọn nó trong ${num(d.pool)} tranh vì hợp với “${esc(d.text)}” nhất (độ giống ${num(d.score, 3)}, hạng ${d.rank + 1}).</p><div class="quote" style="margin-top:10px" data-cap>AI đang tả lại tranh <span class="dots-wait"><i></i><i></i><i></i></span></div>`;
      api("/draw/caption", { text: t, rank: r }).then((c) => { if (alive && my === anim) $("[data-cap]", root).innerHTML = `<b>AI tả:</b> “${esc(c.caption)}”`; }).catch(() => $("[data-cap]", root)?.remove());
    } catch (e) { if (alive) setAI(root, "loi", `<span>${esc(e.message)}</span>`, true); }
  }
  $("[data-form]", root).onsubmit = (e) => { e.preventDefault(); const t = $("#what", root).value.trim(); if (t) draw(t, 0); else $("#what", root).focus(); };
  for (const b of $$("[data-idea]", root)) b.onclick = () => { $("#what", root).value = b.dataset.idea; draw(b.dataset.idea, 0); };
  $("[data-again]", root).onclick = () => text && draw(text, rank + 1);
  return () => { alive = false; };
}

/* ---------------------------------------------------------------- AI nghĩ */
function replayScreen(root) {
  root.innerHTML = `${topbar("#/ai-nghi")}<main class="wrap">
  <div class="page-title"><h1>Xem AI nghĩ</h1><p class="muted">Phát lại một bức vẽ thật theo đúng thứ tự người ta vẽ, và xem AI đổi ý.</p></div>
  <div class="grid2">
    <div class="pad-col">${canvasHtml("Tranh đang phát lại")}</div>
    <div style="display:grid;gap:18px;min-width:0">
      ${aiCol("cho", "<span>Chọn một từ rồi bấm Phát nhé.</span>", "", "compact")}
      <section class="sheet panel">
        <form class="field" data-form><label for="pick">Chọn từ (để trống là ngẫu nhiên)</label>
          <div class="row"><input id="pick" class="input" list="words" placeholder="ví dụ: cat (con mèo)" autocomplete="off"><button class="btn primary" type="submit">${icon("play")}Phát</button></div></form>
        <datalist id="words">${META.words.map((w) => `<option value="${esc(w.en)} (${esc(w.vi)})">`).join("")}</datalist>
        <p class="note" data-status></p>
      </section>
      <section class="sheet alt guesses" data-bars>${barsHtml([], null, "AI đoán")}</section>
    </div>
  </div></main>`;
  let alive = true, anim = 0;
  const pad = new Pad($("[data-pad]", root), { readonly: true, hint: "Bấm Phát để xem" });
  async function go(text) {
    const my = ++anim;
    setAI(root, "nghi", "<span>Để mình lấy một bức vẽ…</span>");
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
            $("[data-status]", root).innerHTML = `${fr.fraction >= 1 ? "Vẽ xong" : "Đang vẽ"} <b>${esc(word)}</b> (${esc(d.word.vi)})${fr.fraction >= 1 ? "." : `: ${num(fr.fraction * 100)}% mực.`}${right ? ` AI đoán đúng từ <b>${num(d.first_right * 100)}%</b> mực.` : ""}`;
          }
          if (f < 1) requestAnimationFrame(step); else done();
        };
        requestAnimationFrame(step);
      });
      if (!alive || my !== anim) return;
      if (d.first_right == null) {
        setAI(root, "buon", `<span>Mình không đoán ra <b>${esc(d.word.vi)}</b>…</span>`);
        $("[data-status]", root).innerHTML = `AI không đoán ra <b>${esc(word)}</b> (${esc(d.word.vi)}) trong bức này. Bấm Phát để xem bức khác.`;
      }
    } catch (e) { if (alive) setAI(root, "loi", `<span>${esc(e.message)}</span>`, true); }
  }
  $("[data-form]", root).onsubmit = (e) => { e.preventDefault(); go($("#pick", root).value.trim()); };
  return () => { alive = false; };
}

/* ---------------------------------------------------------------- điều hướng */
const ROUTES = { "tai-khoan": [account, "Tài khoản"], "": [home, "Vẽ đi, AI đoán!"], choi: [play, "Đang chơi"], "ket-qua": [over, "Kết quả"], "tu-do": [free, "Vẽ tự do"], "ai-ve": [aiDraw, "AI vẽ hộ"], "ai-nghi": [replayScreen, "Xem AI nghĩ"] };
const app = $("#app");
let cleanup = null;
function route() {
  cleanup?.(); cleanup = null;
  const key = location.hash.replace(/^#\/?/, "").split("?")[0];
  const [screen, title] = ROUTES[key] || ROUTES[""];
  SKIN = { "tu-do": "bong", "ai-ve": "co", "ai-nghi": "lup" }[key] || "tictac";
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
});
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
