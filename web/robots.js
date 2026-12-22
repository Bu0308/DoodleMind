/* The robots and the class room avatars, drawn like the logo: with a brush pen and a marker.
   The pen line swells and thins and never runs quite straight, the marker colour sits a
   little beside the line, and nothing is symmetrical. Every shape is a list of points here;
   the helpers turn it into ink. The wobble depends only on the position, so a drawing looks
   the same every time. */
const INK = "#1d1b1a", CREAM = "#fdf8ee";

/* ---- pen and marker ---- */
const r1 = (n) => Math.round(n * 10) / 10;
const poly = (p) => "M" + p.map(([x, y]) => `${r1(x)} ${r1(y)}`).join("L") + "Z";
const wave = (t, s) => (Math.sin(t * 2.1 + s) + Math.sin(t * 5.3 + s * 2.7) * 0.6 + Math.sin(t * 9.7 + s * 1.3) * 0.35) / 1.95;
const hex = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
const mix = (a, b, t) => { const p = hex(a), q = hex(b); return "#" + p.map((v, i) => Math.round(v + (q[i] - v) * t).toString(16).padStart(2, "0")).join(""); };

/* A smooth line through the points (Catmull-Rom). */
function curve(pts, closed = false, step = 3.2) {
  const n = pts.length, at = (i) => (closed ? pts[(i + n) % n] : pts[Math.max(0, Math.min(n - 1, i))]), out = [];
  for (let i = 0; i < (closed ? n : n - 1); i++) {
    const [a, b, c, d] = [at(i - 1), at(i), at(i + 1), at(i + 2)];
    const m = Math.max(2, Math.round(Math.hypot(c[0] - b[0], c[1] - b[1]) / step));
    for (let k = 0; k < m; k++) {
      const t = k / m, f = (j) => 0.5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t ** 3);
      out.push([f(0), f(1)]);
    }
  }
  if (!closed) out.push(pts[n - 1]);
  return out;
}
const normal = (p, i, closed) => {
  const n = p.length, a = p[closed ? (i - 1 + n) % n : Math.max(0, i - 1)], b = p[closed ? (i + 1) % n : Math.min(n - 1, i + 1)];
  const dx = b[0] - a[0], dy = b[1] - a[1], l = Math.hypot(dx, dy) || 1;
  return [dy / l, -dx / l];
};
/* One stroke of the brush pen: thin where it lands, full in the middle, thinner where it lifts. */
function pen(pts, w = 4.5, color = INK, smooth = true) {
  const p = smooth ? curve(pts) : pts, n = p.length, s = pts[0][0] + pts[0][1] * 1.7, L = [], R = [];
  p.forEach((q, i) => {
    const t = i / (n - 1), [nx, ny] = normal(p, i, false);
    const h = (w / 2) * (0.62 + 0.5 * Math.sin(Math.PI * Math.min(1, t * 0.86 + 0.12)) + 0.1 * wave(i * 0.5, s));
    L.push([q[0] + nx * h, q[1] + ny * h]); R.unshift([q[0] - nx * h, q[1] - ny * h]);
  });
  const [a, b] = [p[0], p[n - 1]];
  return `<path d="${poly([...L, ...R])}" fill="${color}"/><circle cx="${r1(a[0])}" cy="${r1(a[1])}" r="${r1(w * 0.34)}" fill="${color}"/><circle cx="${r1(b[0])}" cy="${r1(b[1])}" r="${r1(w * 0.33)}" fill="${color}"/>`;
}
/* The line around a closed shape, heavier at the bottom right. */
function rim(p, w) {
  const s = p[0][0] * 0.7 + p[0][1], cx = p.reduce((a, q) => a + q[0], 0) / p.length, cy = p.reduce((a, q) => a + q[1], 0) / p.length;
  const O = [], I = [];
  p.forEach((q, i) => {
    let [nx, ny] = normal(p, i, true);
    if (nx * (q[0] - cx) + ny * (q[1] - cy) < 0) { nx = -nx; ny = -ny; }
    const h = (w / 2) * (1 + 0.2 * (nx * 0.6 + ny * 0.8) + 0.16 * wave(i * 0.42, s)), o = 0.35 * wave(i * 0.23, s + 4);
    O.push([q[0] + nx * (h + o), q[1] + ny * (h + o)]); I.push([q[0] - nx * (h - o), q[1] - ny * (h - o)]);
  });
  return `<path d="${poly(O)}${poly(I)}" fill="${INK}" fill-rule="evenodd"/>`;
}
/* A coloured shape: a light first coat, the marker a little to the right, then the ink. */
function shape(p, color, { w = 5, coat = 2.4 } = {}) {
  if (!coat) return `<path d="${poly(p)}" fill="${color}"/>${rim(p, w)}`;
  const cx = p.reduce((a, q) => a + q[0], 0) / p.length, cy = p.reduce((a, q) => a + q[1], 0) / p.length;
  const size = Math.max(...p.map((q) => Math.hypot(q[0] - cx, q[1] - cy))), k = 1 - (coat * 0.75) / size;
  const over = p.map(([x, y]) => [cx + (x - cx) * k + coat * 0.6, cy + (y - cy) * k + coat * 0.6]);
  return `<path d="${poly(p)}" fill="${mix(color, "#ffffff", 0.55)}"/><path d="${poly(over)}" fill="${color}"/>${rim(p, w)}`;
}
/* Rounded shapes: sq 2 is an ellipse, 4 and more a box with soft corners. wide > 0: wider at the bottom. */
function round(cx, cy, a, b, { sq = 2, wide = 0, tilt = 0 } = {}) {
  const n = Math.max(20, Math.round((a + b) * 0.95)), c = Math.cos(tilt * Math.PI / 180), s = Math.sin(tilt * Math.PI / 180), e = 2 / sq, seed = cx + cy * 1.3;
  return Array.from({ length: n }, (_, i) => {
    const t = (i / n) * 2 * Math.PI, C = Math.cos(t), S = Math.sin(t);
    const y = b * Math.sign(S) * Math.abs(S) ** e, x = a * Math.sign(C) * Math.abs(C) ** e * (1 + (wide * y) / b);
    const j = 1 + 0.012 * wave(t * 1.5, seed);
    return [cx + (x * c - y * s) * j, cy + (x * s + y * c) * j];
  });
}
const blob = (pts) => curve(pts, true);
/* Marker strokes for the shaded side. */
const shade = (color, lines, w = 4) => `<g opacity=".55">${lines.map((l) => pen(l, w, mix(color, INK, 0.3))).join("")}</g>`;
const dot = (x, y, a, b = a, tilt = 0, color = INK) => `<path d="${poly(round(x, y, a, b, { tilt }))}" fill="${color}"/>`;

/* ---- faces: drawn around (0, 0), eyes close together like the logo ---- */
/* .gaze looks around (app.js), .eyes blinks (app.css). */
const look2 = (inner) => `<g class="gaze"><g class="eyes">${inner}</g></g>`;
const eyes = (dx = 0, dy = 0, k = 1, extra = "") => look2(dot(-15 + dx, -3 + dy, 5.2 * k, 8.8 * k, 4) + dot(15 + dx, -5 + dy, 5 * k, 8.4 * k, 7) + extra);
const spark = (x, y) => `<circle cx="${x}" cy="${y}" r="2.1" fill="#fff"/>`;
const blush = (x, y) => [0, 5, 10].map((d) => pen([[x + d + 2, y - 3], [x + d - 1, y + 3]], 2.4, "#f59a8c")).join("");
const FACE = {
  chao: { arm: "up", in: eyes(0, -2) + shape(blob([[-9, 8], [1, 9], [11, 6], [8, 15], [1, 18], [-6, 15]]), "#c4453c", { w: 3.4, coat: 0 }) + blush(-32, 9) + blush(24, 6) },
  cho: { arm: "hip", in: eyes() + pen([[-6, 8], [0, 12.5], [7, 7]], 4) },
  "boi-roi": { arm: "chin", in: look2(dot(-15, -3, 6, 9, 4) + dot(15, -3, 4, 5.6)) + pen([[-24, -17], [-16, -19], [-8, -15]], 3.6) + pen([[8, -13], [15, -17], [23, -14]], 3.6) + pen([[-11, 13], [-6, 9], [-1, 13], [4, 9], [10, 12]], 3.4),
    out: pen([[10, 38], [11, 29], [21, 28], [21, 37], [15, 42], [15, 47]], 4.2) + dot(15, 55, 2.6) + shape(blob([[154, 20], [160, 32], [154, 38], [147, 32]]), "#cfe0ff", { w: 2.8, coat: 0 }) },
  nghi: { arm: "chin", in: eyes(5, -4) + pen([[-19, -20], [-11, -23], [-2, -19]], 3.6) + pen([[12, -22], [20, -27], [29, -22]], 3.6) + pen([[1, 12], [8, 9], [15, 11]], 3.8) },
  "sap-ra": { arm: "chin", bulb: "#ffd43b", in: eyes(0, -1, 1.2, spark(-13, -8) + spark(17, -10)) + pen([[-24, -20], [-16, -24], [-8, -20]], 3.4) + pen([[8, -22], [16, -26], [24, -21]], 3.4) + shape(round(1, 14, 4.6, 5.6), "#c4453c", { w: 3, coat: 0 }),
    out: pen([[150, 22], [156, 12]], 4, "#e8590c") + pen([[157, 34], [168, 30]], 4, "#e8590c") + pen([[141, 14], [142, 3]], 4, "#e8590c") },
  vui: { arm: "up", bulb: "#3aa655", in: pen([[-23, 0], [-16, -9], [-8, -1]], 4.6) + pen([[8, -2], [15, -11], [23, -4]], 4.6) + shape(blob([[-10, 6], [1, 7], [12, 4], [9, 14], [1, 18], [-7, 14]]), "#c4453c", { w: 3.4, coat: 0 }) + dot(2, 14, 4.5, 2.4, 0, "#f59a8c") + blush(-32, 8) + blush(24, 5) },
  buon: { arm: "down", bulb: "#c9c2b6", in: eyes(0, 3, 0.9) + pen([[-25, -10], [-17, -15], [-9, -17]], 3.6) + pen([[8, -18], [16, -16], [24, -11]], 3.6) + pen([[-8, 17], [0, 11], [9, 16]], 3.8) + shape(blob([[-22, 9], [-18, 17], [-22, 21], [-26, 17]]), "#cfe0ff", { w: 2.4, coat: 0 }) },
  ngu: { arm: "down", bulb: "#c9c2b6", in: pen([[-23, -3], [-16, 2], [-8, -3]], 4) + pen([[8, -5], [15, 0], [23, -5]], 4) + shape(round(1, 12, 3, 3.4), CREAM, { w: 2.8, coat: 0 }),
    out: pen([[146, 26], [156, 25]], 3, "#8a8378") + pen([[156, 25], [147, 36]], 3, "#8a8378") + pen([[147, 36], [158, 35]], 3, "#8a8378") + pen([[158, 9], [165, 8]], 2.4, "#8a8378") + pen([[165, 8], [159, 16]], 2.4, "#8a8378") + pen([[159, 16], [167, 15]], 2.4, "#8a8378") },
  loi: { arm: "down", bulb: "#d43c3c", in: pen([[-21, -9], [-10, 3]], 4.4) + pen([[-10, -10], [-21, 3]], 4.4) + pen([[9, -11], [21, 1]], 4.4) + pen([[20, -12], [10, 2]], 4.4) + pen([[-11, 14], [-5, 10], [0, 14], [6, 10], [12, 13]], 3.6) },
};

/* ---- arms, hands and feet ---- */
const mitt = (x, y, thumb = [-6, -5]) => shape(round(x + thumb[0], y + thumb[1], 4, 4.6), CREAM, { w: 3.2, coat: 0 }) + shape(round(x, y, 8.2, 7.6), CREAM, { w: 3.8, coat: 0 }) + dot(x + thumb[0] * 0.55, y + thumb[1] * 0.55, 3, 3, 0, CREAM);
const ARM = { // from the shoulder (x, y)
  hip: (x, y) => pen([[x, y], [x + 17, y + 6], [x + 19, y + 18], [x + 8, y + 25]], 6) + mitt(x + 7, y + 25, [5, -6]),
  chin: (x, y) => pen([[x, y + 2], [x + 20, y + 5], [x + 21, y - 10], [x + 9, y - 18]], 6) + mitt(x + 5, y - 21, [-7, -3]),
  up: (x, y) => pen([[x, y], [x + 24, y + 1], [x + 42, y - 14], [x + 47, y - 34]], 6) + [[-7, -8], [0, -11], [7, -8]].map(([a, b]) => shape(round(x + 47 + a, y - 40 + b, 3.6, 5), CREAM, { w: 3, coat: 0 })).join("") + mitt(x + 47, y - 40, [-8, 2]),
  down: (x, y) => pen([[x, y], [x + 13, y + 10], [x + 12, y + 30]], 6) + mitt(x + 12, y + 33, [-6, -4]),
};
const legs = (color, x1, x2, top) => [[x1, -1], [x2, 1]].map(([x, d]) => pen([[x, top], [x + d, 184]], 7) + shape(blob([[x - 9 + d * 4, 191], [x - 7 + d * 4, 184], [x + d * 4, 181], [x + 8 + d * 4, 184], [x + 10 + d * 4, 191], [x + d * 4, 193]]), color, { w: 4, coat: 1.6 })).join("");

/* ---- the seven robots: each its own build ---- */
const ball = (x, y, r, color) => shape(round(x, y, r, r * 0.96), color, { w: 4.2, coat: 1.6 });
const muffs = (color, l, r, h = 18) => shape(round(l[0], l[1], 12, h, { sq: 2.6 }), color, { w: 4.6 }) + pen([[l[0] - 2, l[1] - h + 6], [l[0] - 4, l[1]], [l[0] - 2, l[1] + h - 6]], 2.8)
  + shape(round(r[0], r[1], 12, h, { sq: 2.6 }), color, { w: 4.6 }) + pen([[r[0] + 2, r[1] - h + 6], [r[0] + 4, r[1]], [r[0] + 2, r[1] + h - 6]], 2.8);
const screen = (x, y, a, b, o) => shape(round(x, y, a, b, { sq: 3.4, ...o }), CREAM, { w: 4.4, coat: 0 });
const top = (parts) => `<g class="top">${parts}</g>`;
const SKINS = {
  // Challenge: the robot of the logo, with a stopwatch
  tictac: {
    tint: "#ee6a1c", face: [88, 74, 1.08], tilt: -5, arms: [111, 141, 63, 143],
    head: (c, b) => top(pen([[86, 38], [84, 26], [85, 18]], 6) + ball(85, 12, 9, b)) + muffs(c, [33, 79], [142, 72])
      + shape(round(87, 74, 54, 41, { sq: 3.3, wide: 0.04 }), c) + shade(c, [[[126, 104], [134, 92]], [[116, 110], [126, 105]]]) + screen(88, 74, 40, 28),
    body: (c, b) => legs(c, 76, 100, 170) + shape(round(87, 149, 28, 27, { sq: 3, wide: 0.12 }), c) + shade(c, [[[105, 167], [111, 155]]]) + screen(86, 151, 16, 14) + ball(86, 151, 6.5, b),
    prop: (x, y) => pen([[x - 8, y - 32], [x - 9, y - 38]], 5) + shape(round(x - 8, y - 18, 13.5, 13.5), CREAM, { w: 4.2, coat: 0 }) + pen([[x - 8, y - 18], [x - 7, y - 26]], 3) + pen([[x - 8, y - 18], [x - 2, y - 16]], 3),
  },
  // Daily: round as the sun, with today's page of the calendar
  sun: {
    tint: "#f4b52a", face: [87, 73, 1], tilt: 4, arms: [107, 143, 66, 145],
    head: (c, b) => top(Array.from({ length: 11 }, (_, i) => { const t = (i / 11) * 2 * Math.PI - 1.4, u = (d, r) => [87 + Math.cos(t + d) * r, 73 + Math.sin(t + d) * r * 0.97]; return shape(curve([u(-0.17, 41), u(-0.07, 51), u(0, i % 2 ? 58 : 63), u(0.08, 51), u(0.18, 41)]), i % 3 ? mix(c, "#e8590c", 0.35) : b, { w: 4, coat: 0 }); }).join(""))
      + shape(round(87, 73, 45, 43, { sq: 2.15 }), c) + shade(c, [[[116, 101], [124, 89]], [[106, 107], [115, 102]]]) + screen(87, 74, 34, 28, { sq: 2.3 }),
    body: (c, b) => legs("#e8812c", 78, 97, 168) + shape(round(87, 150, 23, 25, { sq: 2.3, wide: 0.1 }), c) + ball(87, 146, 6.5, b) + pen([[81, 160], [87, 162], [94, 159]], 3),
    prop: (x, Y) => { const y = Y - 13; return shape(curve([[x - 20, y - 14], [x - 19.5, y - 14], [x + 3, y - 17], [x + 3.5, y - 17], [x + 5, y + 6], [x + 4.5, y + 6], [x - 17, y + 8], [x - 17.5, y + 8]], true), CREAM, { w: 3.8, coat: 0 }) + pen([[x - 19, y - 8], [x + 3, y - 11]], 5, "#d9483b") + pen([[x - 13, y + 1], [x - 9, y + 4], [x - 2, y - 4]], 3.2); },
  },
  // Levels: a tall climber with a flag, holding a star
  flag: {
    tint: "#dc4a3d", face: [87, 78, 0.92], tilt: -3, arms: [105, 146, 68, 148],
    head: (c, b) => pen([[90, 36], [89, 18], [90, 4]], 5) + top(shape(blob([[91, 4], [104, 7], [118, 3], [115, 12], [119, 20], [104, 22], [91, 19]]), b, { w: 4, coat: 1.6 }))
      + shape(round(46, 80, 8, 9), "#8f8a83", { w: 4.2 }) + shape(round(128, 77, 8, 9), "#8f8a83", { w: 4.2 })
      + shape(round(87, 78, 39, 45, { sq: 3.6, wide: 0.09 }), c) + shade(c, [[[112, 114], [120, 102]], [[102, 118], [111, 114]]]) + screen(87, 77, 30, 27) + pen([[62, 42], [84, 39]], 3) ,
    body: (c, b) => legs("#5b5650", 78, 97, 170) + shape(round(87, 153, 21, 24, { sq: 3 }), c) + pen([[72, 134], [88, 152], [101, 171]], 5) + ball(80, 160, 5.6, b),
    prop: (x, y) => shape(curve(Array.from({ length: 10 }, (_, i) => { const t = (i / 10) * 2 * Math.PI - 1.75, r = i % 2 ? 7 : 15; return [x - 7 + Math.cos(t) * r, y - 6 + Math.sin(t) * r]; }), true, 6), "#ffd43b", { w: 3.6, coat: 1.4 }),
  },
  // Class room: the teacher, wide, with glasses and a bow tie, and a megaphone
  horn: {
    tint: "#2ba293", face: [87, 76, 0.98], tilt: 3, arms: [113, 143, 61, 145], glasses: true,
    head: (c, b) => top(pen([[66, 46], [58, 32], [60, 22]], 5) + ball(60, 17, 7.5, b) + pen([[108, 46], [113, 31], [122, 25]], 5) + ball(125, 21, 6.5, b))
      + muffs(c, [28, 80], [147, 74], 13) + shape(round(87, 76, 58, 36, { sq: 3 }), c) + shade(c, [[[130, 100], [138, 88]], [[120, 105], [129, 101]]]) + screen(87, 76, 45, 25, { sq: 3 }),
    body: (c, b) => legs("#5b5650", 74, 102, 170) + shape(round(87, 150, 31, 25, { sq: 2.7, wide: 0.08 }), c) + shape(blob([[86, 131], [72, 124], [71, 138], [86, 133], [101, 139], [102, 125]]), "#dc4a3d", { w: 3.8, coat: 1.4 }) + ball(87, 151, 5.5, b) + dot(87, 165, 2.6),
    prop: (x, y) => shape(curve([[x + 2, y - 7], [x - 20, y - 24], [x - 27, y - 14], [x - 28, y - 2], [x + 0, y + 2]], true), "#ffd43b", { w: 4, coat: 1.6 }) + pen([[x - 21, y - 23], [x - 19, y - 12], [x - 27, y - 2]], 3) + pen([[x - 33, y - 20], [x - 40, y - 24]], 3.4) + pen([[x - 35, y - 9], [x - 43, y - 9]], 3.4),
  },
  // Free draw: a bubble with one springy feeler and a crayon
  bong: {
    tint: "#4d8be0", face: [88, 76, 1.04], tilt: 5, arms: [105, 146, 68, 147],
    head: (c, b) => top(pen([[84, 38], [77, 30], [90, 27], [78, 21], [90, 17], [85, 11]], 3.8) + ball(86, 7, 7.5, b))
      + shape(round(40, 80, 8, 12), c, { w: 4.4 }) + shape(round(135, 75, 8, 12), c, { w: 4.4 })
      + shape(round(87, 76, 48, 43, { sq: 2.1, wide: 0.06 }), c) + shade(c, [[[118, 106], [127, 93]], [[107, 112], [117, 107]]]) + screen(88, 77, 36, 28, { sq: 2.3 }),
    body: (c, b) => legs(c, 79, 96, 168) + shape(round(87, 151, 21, 23, { sq: 2, wide: 0.12 }), c) + ball(87, 148, 6, b) + pen([[78, 162], [83, 159], [88, 163], [95, 159]], 3),
    prop: (x, y) => shape(curve([[x + 6, y + 8], [x - 12, y - 19], [x - 4, y - 25], [x + 13, y + 3]], true, 5), "#ffd43b", { w: 3.8, coat: 1.4 }) + shape(curve([[x - 12, y - 18], [x - 15, y - 34], [x - 3, y - 25]], true, 5), "#f0a35e", { w: 3.4, coat: 0 }) + dot(x - 13.5, y - 30, 2.6),
  },
  // AI draws: the painter, a paint tin with a beret and a brush
  co: {
    tint: "#5cab58", face: [87, 80, 0.98], tilt: -4, arms: [109, 146, 64, 147],
    head: (c, b) => muffs(c, [38, 84], [136, 80], 12) + shape(round(87, 80, 46, 38, { sq: 4.6, wide: -0.05 }), c) + shade(c, [[[117, 111], [124, 99]], [[107, 114], [117, 111]]]) + screen(87, 81, 35, 26)
      + top(shape(blob([[36, 45], [44, 26], [72, 16], [108, 17], [134, 30], [136, 41], [112, 46], [84, 43], [56, 48]]), "#dc4a3d", { w: 4.8 }) + shade("#dc4a3d", [[[112, 38], [126, 35]]]) + pen([[84, 17], [87, 7]], 5) + ball(99, 31, 4.6, b)),
    body: (c, b) => legs("#5b5650", 77, 98, 170) + shape(round(87, 151, 25, 25, { sq: 3.4 }), c) + shape(blob([[70, 141], [104, 140], [107, 170], [88, 173], [68, 171]]), CREAM, { w: 3.8, coat: 0 }) + dot(79, 152, 4.4, 3.6, 20, "#dc4a3d") + dot(94, 150, 3.6, 4.4, 10, "#4d8be0") + dot(88, 163, 5, 3.6, -10, "#f4b52a"),
    prop: (x, y) => pen([[x + 5, y + 11], [x - 4, y - 8], [x - 10, y - 22]], 5.4, "#b9793f") + shape(blob([[x - 8, y - 20], [x - 5, y - 29], [x - 12, y - 41], [x - 18, y - 31], [x - 15, y - 20]]), "#dc4a3d", { w: 3.6, coat: 1.4 }),
  },
  // AI thinks: an old television with a magnifying glass
  lup: {
    tint: "#8f74d1", face: [78, 78, 1.02], tilt: 3, arms: [107, 147, 67, 149],
    head: (c, b) => top(pen([[84, 44], [70, 26], [58, 14]], 4.6) + ball(56, 11, 6.5, b) + pen([[88, 44], [103, 28], [112, 9]], 4.6) + ball(113, 7, 5.6, b))
      + shape(round(87, 78, 58, 38, { sq: 6 }), c) + shade(c, [[[126, 109], [138, 101]], [[114, 112], [124, 111]]]) + screen(78, 78, 39, 27, { sq: 3.8 })
      + shape(round(131, 64, 6, 6), CREAM, { w: 3.4, coat: 0 }) + pen([[131, 64], [134, 60]], 2.6) + shape(round(131, 81, 6, 6), CREAM, { w: 3.4, coat: 0 }) + pen([[131, 81], [127, 79]], 2.6) + pen([[126, 94], [136, 93]], 2.8),
    body: (c, b) => legs(c, 77, 97, 170) + shape(round(87, 152, 24, 23, { sq: 3 }), c) + screen(87, 153, 13, 12, { sq: 2.4 }) + ball(87, 153, 5.6, b),
    prop: (x, y) => pen([[x + 3, y + 8], [x - 6, y - 8]], 7) + shape(round(x - 13, y - 20, 13, 13), "#e8f1ff", { w: 4.6, coat: 0 }) + pen([[x - 20, y - 22], [x - 17, y - 27], [x - 12, y - 28]], 2.6, "#ffffff"),
  },
};
const drawn = new Map();
export function robot(face, skin) {
  const id = face + skin;
  if (!drawn.has(id)) {
    const f = FACE[face] || FACE.cho, r = SKINS[skin] || SKINS.tictac, b = f.bulb || mix(r.tint, "#ffffff", 0.25), [fx, fy, k] = r.face, [ax, ay, hx, hy] = r.arms;
    const glasses = r.glasses ? rim(round(-15, -4, 11.6, 12), 2.8) + rim(round(15, -5, 11.6, 12), 2.8) + pen([[-4, -6], [0, -8], [4, -7]], 2.8) : "";
    drawn.set(id, `<svg class="thinker" data-face="${face}" data-skin="${skin}" viewBox="0 0 170 196" aria-hidden="true"><g class="body">
      ${pen([[86, 106], [87, 132]], 11)}${r.body(r.tint, b)}<g class="prop">${pen([[hx, hy], [hx - 17, hy + 6], [hx - 22, hy + 20]], 6)}${r.prop(hx - 24, hy + 24)}${mitt(hx - 23, hy + 24, [6, -5])}</g>
      <g class="head"><g transform="rotate(${r.tilt} 87 110)">${r.head(r.tint, b)}<g transform="translate(${fx} ${fy}) scale(${k})">${f.in}${glasses}</g></g>${f.out || ""}</g><g class="arm">${ARM[f.arm](ax, ay)}</g></g></svg>`);
  }
  return drawn.get(id);
}

/* ---- class room avatars: twelve doodles, only a head, in a 100 x 100 box ---- */
const look = (x, y, k = 1, mouth = pen([[x - 5 * k, y + 9 * k], [x, y + 12.5 * k], [x + 6 * k, y + 8 * k]], 3.6 * k)) => dot(x - 12 * k, y, 4 * k, 6.4 * k, 4) + dot(x + 12 * k, y - 1, 3.8 * k, 6 * k, 6) + mouth;
const cheeks = (x, y, d = 20) => [[-d, 0], [d - 3, -1]].map(([a, b]) => pen([[x + a + 1, y + b - 2], [x + a - 1, y + b + 3]], 2.4, "#ef8f80") + pen([[x + a + 5, y + b - 2], [x + a + 3, y + b + 3]], 2.4, "#ef8f80")).join("");
const O = { w: 4.4, coat: 2.2 };
const DOODLES = {
  cat: ["Cat", () => { const c = "#f0943a"; return shape(blob([[14, 58], [12, 34], [15, 10], [34, 24], [50, 22], [66, 23], [86, 9], [88, 34], [87, 60], [72, 82], [50, 88], [27, 82]]), c, O) + pen([[43, 25], [44, 35]], 4, mix(c, INK, 0.35)) + pen([[51, 24], [51, 37]], 4, mix(c, INK, 0.35)) + pen([[59, 25], [58, 34]], 4, mix(c, INK, 0.35)) + dot(35, 52, 4, 6.4) + dot(65, 51, 3.8, 6.2) + shape(blob([[46, 61], [55, 60], [50, 66]]), "#e8736a", { w: 2.6, coat: 0 }) + pen([[40, 70], [45, 74], [50, 68], [56, 74], [61, 69]], 3.2) + pen([[24, 62], [6, 58]], 2.4) + pen([[24, 68], [7, 71]], 2.4) + pen([[76, 61], [95, 56]], 2.4) + pen([[76, 67], [94, 70]], 2.4); }],
  bear: ["Bear", () => { const c = "#a9713f"; return shape(round(23, 25, 14, 14), c, O) + dot(23, 26, 6.5, 6.5, 0, "#e9bd8d") + shape(round(77, 23, 14, 14), c, O) + dot(77, 24, 6.5, 6.5, 0, "#e9bd8d") + shape(round(50, 54, 39, 35, { sq: 2.2, wide: 0.06 }), c, O) + shape(round(50, 65, 18, 14), "#f3d5ad", { w: 3.2, coat: 0 }) + dot(32, 47, 4, 5.8) + dot(68, 46, 4, 5.6) + dot(50, 58, 6, 4.4) + pen([[50, 62], [50, 68], [43, 71]], 3) + pen([[50, 68], [57, 71]], 3); }],
  frog: ["Frog", () => { const c = "#6bb24a"; return shape(round(28, 27, 15, 15), c, O) + shape(round(72, 25, 15, 15), c, O) + shape(round(50, 57, 42, 30, { sq: 2.3, wide: 0.05 }), c, O) + dot(29, 27, 9, 9.4, 0, CREAM) + dot(72, 25, 9, 9.4, 0, CREAM) + dot(31, 28, 4.6, 6) + dot(74, 26, 4.6, 6) + pen([[22, 60], [36, 70], [52, 72], [68, 69], [80, 57]], 4) + dot(45, 53, 1.6) + dot(55, 52.5, 1.6) + cheeks(50, 63, 29); }],
  bunny: ["Bunny", () => { const c = "#f3b7bd"; return shape(blob([[30, 46], [20, 22], [24, 4], [36, 8], [42, 28], [43, 44]]), c, O) + pen([[29, 13], [32, 27], [36, 38]], 4.4, "#dd7d8a") + shape(blob([[57, 44], [58, 24], [70, 10], [88, 14], [84, 24], [74, 32], [70, 46]]), c, O) + shape(round(50, 63, 34, 29, { sq: 2.2, wide: 0.06 }), c, O) + look(50, 59, 0.95, "") + dot(50, 67, 3.8, 2.8, 0, "#d85c6e") + pen([[42, 72], [46, 75], [50, 71], [55, 75], [59, 71]], 3) + shape(blob([[46, 76], [55, 76], [54, 84], [47, 84]]), "#ffffff", { w: 2.6, coat: 0 }) + cheeks(50, 71, 23); }],
  penguin: ["Penguin", () => { const c = "#46556e"; return shape(blob([[50, 9], [76, 18], [89, 46], [86, 76], [68, 90], [32, 90], [13, 76], [11, 46], [24, 18]]), c, O) + shape(blob([[50, 38], [60, 27], [75, 32], [79, 54], [70, 77], [50, 83], [30, 78], [21, 55], [25, 33], [40, 27]]), CREAM, { w: 3.4, coat: 0 }) + look(50, 48, 1, "") + shape(blob([[40, 60], [51, 55], [62, 59], [51, 70]]), "#f4a62a", { w: 3.4, coat: 1.2 }) + cheeks(50, 63, 22) + pen([[46, 9], [42, 1]], 4) + pen([[51, 9], [53, 1]], 4); }],
  octopus: ["Octopus", () => { const c = "#9a78d6"; return shape(blob([[50, 8], [76, 17], [84, 42], [80, 62], [92, 76], [86, 86], [73, 78], [70, 91], [58, 90], [54, 80], [46, 80], [42, 91], [30, 90], [27, 78], [13, 86], [8, 76], [20, 62], [16, 42], [25, 17]]), c, O) + shade(c, [[[70, 24], [76, 38]]], 4) + look(49, 43, 1.1) + cheeks(49, 53, 23) + dot(34, 21, 4, 3, -30, mix(c, "#ffffff", 0.55)); }],
  ghost: ["Ghost", () => shape(blob([[50, 7], [74, 16], [84, 42], [86, 72], [88, 90], [75, 83], [64, 92], [51, 84], [38, 92], [27, 83], [12, 90], [15, 70], [16, 42], [27, 16]]), "#dfe6f3", O) + dot(38, 42, 5.4, 8.4, 4) + dot(63, 41, 5.2, 8, 6) + shape(round(51, 61, 6, 7.4), "#c4453c", { w: 3.2, coat: 0 }) + cheeks(50, 55, 25)],
  cactus: ["Cactus", () => { const c = "#4f9e5b"; return shape(blob([[25, 58], [11, 52], [9, 34], [15, 28], [22, 34], [24, 44], [32, 46]]), c, O) + shape(blob([[73, 52], [79, 48], [80, 34], [87, 29], [93, 36], [91, 54], [78, 64], [70, 63]]), c, O) + shape(round(51, 44, 24, 37, { sq: 2.5 }), c, O) + pen([[42, 14], [40, 22]], 2.8, CREAM) + pen([[61, 17], [62, 25]], 2.8, CREAM) + shape(blob([[44, 10], [48, 2], [54, 7], [62, 4], [60, 12], [52, 15]]), "#ef7fa0", { w: 3.2, coat: 1.2 }) + look(51, 41, 0.9) + shape(blob([[25, 72], [77, 70], [76, 79], [71, 95], [31, 96], [26, 81]]), "#d9743a", O) + pen([[28, 81], [74, 79]], 3); }],
  mushroom: ["Mushroom", () => shape(blob([[33, 52], [67, 51], [70, 72], [73, 88], [50, 94], [28, 89], [31, 72]]), "#f5e3c3", O) + shape(blob([[50, 6], [76, 14], [94, 38], [92, 53], [70, 56], [50, 53], [30, 57], [8, 54], [7, 38], [24, 14]]), "#dc4a3d", O) + dot(30, 29, 8, 7, 10, CREAM) + dot(57, 20, 7, 6, 0, CREAM) + dot(76, 38, 7.4, 6.4, 20, CREAM) + dot(48, 42, 5, 4, 0, CREAM) + look(50, 70, 0.82) + cheeks(50, 78, 16)],
  robot: ["Robot", () => { const c = "#ee6a1c"; return pen([[50, 26], [48, 17], [49, 11]], 5) + shape(round(49, 9, 6.5, 6.4), "#ffd43b", { w: 3.6, coat: 1.4 }) + shape(round(11, 57, 8, 13), c, O) + shape(round(90, 54, 8, 13), c, O) + `<g transform="rotate(-4 50 56)">` + shape(round(50, 56, 38, 31, { sq: 3.4 }), c, O) + shape(round(50, 56, 28, 21, { sq: 3.2 }), CREAM, { w: 3.6, coat: 0 }) + look(50, 53, 0.95) + "</g>"; }],
  dino: ["Dinosaur", () => { const c = "#3aa394"; return [[22, 34, -40], [36, 17, -18], [55, 12, 5], [73, 19, 28]].map(([x, y, t]) => { const u = (a, b) => { const s = t * Math.PI / 180; return [x + a * Math.cos(s) - b * Math.sin(s), y + a * Math.sin(s) + b * Math.cos(s)]; }; return shape(curve([u(-9, 9), u(-3, -4), u(0, -11), u(4, -4), u(9, 9)]), "#f4b52a", { w: 3.6, coat: 0 }); }).join("") + shape(blob([[50, 18], [75, 26], [84, 48], [93, 60], [90, 78], [70, 88], [42, 88], [18, 78], [12, 54], [23, 29]]), c, O) + shade(c, [[[26, 74], [38, 81]]]) + dot(40, 45, 4.4, 6.8, 4) + dot(67, 44, 4.2, 6.4, 6) + dot(76, 61, 2) + dot(85, 61, 1.8) + pen([[42, 68], [58, 75], [76, 73], [86, 69]], 3.8) + shape(curve([[56, 74], [60, 82], [65, 75]], true, 5), "#ffffff", { w: 2.4, coat: 0 }) + cheeks(42, 58, 17); }],
  strawberry: ["Strawberry", () => shape(blob([[50, 21], [74, 19], [90, 34], [85, 60], [67, 84], [50, 94], [33, 84], [15, 60], [10, 34], [26, 19]]), "#e2483f", O) + [[23, 42], [36, 33], [64, 32], [78, 43], [25, 60], [75, 60], [38, 80], [62, 79]].map(([x, y]) => dot(x, y, 1.7, 2.7, 12, "#ffe08a")).join("") + shape(blob([[50, 24], [36, 32], [35, 22], [18, 22], [33, 13], [47, 12], [50, 3], [56, 11], [69, 11], [83, 20], [66, 22], [64, 31]]), "#5cab58", { w: 3.8, coat: 1.6 }) + look(50, 53, 1) + cheeks(50, 62, 22)],
};
export const AVATARS = Object.entries(DOODLES).map(([id, [title]]) => ({ id, title }));
const faces = new Map();
/* An unknown id gets a doodle picked from the name, so nobody is without one. */
export function avatar(id, name = "") {
  const known = DOODLES[id] ? id : AVATARS[[...name].reduce((n, ch) => (n * 31 + ch.codePointAt(0)) >>> 0, 7) % AVATARS.length].id;
  if (!faces.has(known)) faces.set(known, `<svg class="avatar" data-avatar="${known}" viewBox="-2 -2 104 104" aria-hidden="true">${DOODLES[known][1]()}</svg>`);
  return faces.get(known);
}
