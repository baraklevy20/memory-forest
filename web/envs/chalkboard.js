/* Memory Forest - the chalkboard environment (style study n_18).
 *
 * The whole scene drawn in coloured chalk on a green slate blackboard in a wooden frame.
 * The sky is the board itself: smudged, with a few wide eraser swipes, side-of-the-chalk
 * colour laid in strokes thickening toward the hills. On the right third a big chalk sun
 * (a crescent moon at night) with its rays drawn round it; on the left a chalk cloud and
 * two doodled birds; once the eagle has come, it soars between them, big, in chalk. Hills are
 * outlines with hatching; every tree is outlined in chalk with a scribbled fill, so a dense
 * forest still reads crown by crown, and the animals are chalk too, outlined so they stand out.
 * The bay is blue chalk with yellow sand, the sun's (or moon's) path laid on it in dashes. The
 * frame's ledge holds chalk sticks and a felt eraser; a schoolhouse lamp hangs in from the top
 * left and lights the board at dusk and at night.
 * Being a drawing, the water and the weather hold still: the water's strokes are drawn once,
 * rain is streaks laid on the board, and a storm has its bolt drawn coming out of a cloud.
 * What moves: a little chalk dust drifting slowly down the board. */
(() => {
'use strict';
const AF = window.AnkiForest;
const { hex, mix, rgb, rng, B4, clamp, layer } = AF.u;
const H6 = a => a.map(hex);

/* ---------- noise ---------- */
const ih = (x, y, s) => {
  let h = Math.imul(x | 0, 374761393) + Math.imul(y | 0, 668265263) + Math.imul(s | 0, 1013904223) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
};
function vnoise(x, y, s) {
  const xi = Math.floor(x), yi = Math.floor(y), fx = x - xi, fy = y - yi;
  const sx = fx * fx * (3 - 2 * fx), sy = fy * fy * (3 - 2 * fy);
  const a = ih(xi, yi, s), b = ih(xi + 1, yi, s), c = ih(xi, yi + 1, s), d = ih(xi + 1, yi + 1, s);
  return a + (b - a) * sx + (c - a) * sy + (a - b - c + d) * sx * sy;
}
const fbm = (x, y, s) => vnoise(x, y, s) * 0.6 + vnoise(x * 2.3, y * 2.3, s + 1) * 0.3 + vnoise(x * 5, y * 5, s + 2) * 0.1;
const dith = (x, y) => (B4[(y & 3) * 4 + (x & 3)] + 0.5) / 16;

const CHALK = hex('#eef0e4');

/* ---------- the trees in chalk: tones run shade line .. bright line ---------- */
const ROUNDS = [
  H6(['#4f8262', '#5f9a70', '#7ab888', '#a4d4a4', '#d2ecc8']),   // leaf green
  H6(['#467e74', '#579686', '#72b6a2', '#9cd2c0', '#cceee0']),   // teal
  H6(['#5a8a64', '#6ca474', '#8cc290', '#b2dcae', '#daf0d2']),   // mint
];
const PINE = H6(['#3e7064', '#4e8876', '#68a690', '#90c8ae', '#c0e4d2']);
// forgetting: ochre and orange chalk, never in a healthy crown
const SICK = [null, H6(['#8a8248', '#a89a52', '#c8b462', '#e0cc7c', '#f2e2a4']),
  H6(['#946038', '#b47a44', '#d09656', '#e8b474', '#f6d4a0']),
  H6(['#80664a', '#9c7e58', '#b89868', '#d4b484', '#ead2aa'])];
const BARK = { l: hex('#c8b098'), m: hex('#a48c74'), d: hex('#7e6a58') };

/* ---------- each hour ---------- */
// board: the slate under this hour's light. sky: the chalk laid in the sky, top and low, and
// how thick. sun: its fill, its line and its rays. lamp: how much the lamp lights the board
const LOOKS = {
  dawn: { board: '#2f4842', top: '#b6a8da', low: '#f4b4b0', dTop: 0.04, dLow: 0.3, cloud: '#f6e4ea',
    sun: { y: 0.4, fill: '#fcd8bc', line: '#f29a8a', ray: '#f6b2a0' }, warm: '#d8a8c8', warmAmt: 0.05, k: 0.97, lamp: 0 },
  day: { board: '#2d4a3e', top: '#94c4e6', low: '#c8e4f0', dTop: 0.05, dLow: 0.24, cloud: '#f2f6f4',
    sun: { y: 0.3, fill: '#f8eab0', line: '#f2c45a', ray: '#f4d070' }, warm: null, warmAmt: 0, k: 1, lamp: 0 },
  golden_hour: { board: '#2f4a3a', top: '#a2b0dc', low: '#f8b880', dTop: 0.04, dLow: 0.32, cloud: '#fbe6d0',
    sun: { y: 0.36, fill: '#fcdca0', line: '#f29a48', ray: '#f6ae5c' }, warm: '#ffb070', warmAmt: 0.06, k: 1, lamp: 0 },
  dusk: { board: '#2a4038', top: '#8a80c4', low: '#ec98a6', dTop: 0.04, dLow: 0.3, cloud: '#f0c8d0',
    sun: { y: 0.5, fill: '#f8c4a4', line: '#e27a70', ray: '#ea9080' }, warm: '#5a4878', warmAmt: 0.1, k: 0.84, lamp: 0.55 },
  night: { board: '#263a32', top: '#6a7cb0', low: '#6a7cb0', dTop: 0.03, dLow: 0.07, cloud: '#c8d0e4',
    sun: { y: 0.3, fill: '#f2f2e6', line: '#e6e8dc', ray: '#c8d0e4', moon: true }, warm: '#101830', warmAmt: 0.12, k: 0.58, lamp: 1 },
};
const keyOf = mood => mood.time in LOOKS ? mood.time : 'day';

// where things stand, as shares of the scene
const SUN_X = 0.68, LAMP_X = 0.15, CLOUD_X = 0.24;
const FRAME_TOP = 4, FRAME_SIDE = 4, LEDGE = 6;  // in pixels (the frame is drawn at pixel size)

/* ---------- the lamp's light on the board ---------- */
function lampAt(env) {
  const { W, u } = env;
  return { x: Math.round(W * LAMP_X), cord: Math.round(10 * u), r: Math.max(3, Math.round(3.6 * u)) };
}
/* how lit a pixel is: a multiplier, and a colour it is pulled toward (dithered in steps) */
function lightOf(env) {
  const th = env.theme, L = LOOKS[th.chKey], { W, H } = env, lamp = lampAt(env);
  const warm = L.warm ? hex(L.warm) : null, lampC = hex('#ffd49a');
  const lx = lamp.x, ly = lamp.cord + lamp.r * 2 + 6;
  const on = L.lamp > 0 && !th.chNoLamp;
  return (x, y) => {
    let k = L.k, toward = warm, amt = L.warmAmt;
    if (th.chKey === 'golden_hour') { k = 0.97 + 0.07 * (x / W); amt = 0.04 + 0.05 * (x / W); }
    if (on) {
      const dx = (x - lx) / (W * 0.42), dy = (y - ly) / (H * 1.0), q = clamp(1 - Math.hypot(dx, dy), 0, 1);
      // the pool in eight dithered steps, never a smooth airbrush
      const pool = Math.min(1, Math.floor(Math.pow(q, 0.9) * 8 + dith(x, y)) / 8) * L.lamp;
      k = k + (1.04 - k) * pool;
      // the lamp lifts the board and warms the chalk a touch; a heavy orange cast turned the green slate brown
      if (pool > 0.05) { toward = warm ? mix(warm, lampC, Math.min(1, pool * 1.6)) : lampC; amt = amt * (1 - pool) + 0.07 * pool; }
    }
    return [k, toward, amt];
  };
}
function lightPass(env, g, y0, y1) {
  const { W } = env, f = env.chLight; if (!f) return;
  const img = g.getImageData(0, y0, W, y1 - y0), d = img.data;
  for (let y = y0; y < y1; y++) for (let x = 0; x < W; x++) {
    const i = ((y - y0) * W + x) * 4; if (!d[i + 3]) continue;
    const [k0, to, a] = f(x, y);
    // chalk catches what light there is: the brighter a mark, the less the dark takes it
    const l = (d[i] * 0.3 + d[i + 1] * 0.59 + d[i + 2] * 0.11) / 255, k = k0 < 1 ? k0 + (1 - k0) * 0.75 * l * l : k0;
    let c = [d[i] * k, d[i + 1] * k, d[i + 2] * k];
    if (to && a) c = mix(c, to, a);
    d[i] = c[0]; d[i + 1] = c[1]; d[i + 2] = c[2];
  }
  g.putImageData(img, 0, y0);
}

/* ---------- drawing in chalk on ImageData ---------- */
function blend(d, W, Hh, x, y, c, a) {
  x |= 0; y |= 0; if (x < 0 || y < 0 || x >= W || y >= Hh) return;
  const i = (y * W + x) * 4;
  d[i] += (c[0] - d[i]) * a; d[i + 1] += (c[1] - d[i + 1]) * a; d[i + 2] += (c[2] - d[i + 2]) * a;
}
/* a chalk line: grainy, a pixel or two skipped here and there, pressing harder at times */
function chalkLine(d, W, Hh, x0, y0, x1, y1, c, a, seed, gap = 0.16) {
  const n = Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0)) | 0;
  for (let i = 0; i <= n; i++) {
    const t = n ? i / n : 0, x = Math.round(x0 + (x1 - x0) * t), y = Math.round(y0 + (y1 - y0) * t);
    const h = ih(x, y, seed);
    if (h < gap) continue;
    blend(d, W, Hh, x, y, c, a * (0.7 + 0.3 * ih(x, y, seed + 1)));
  }
}

/* ---------- the board and the sky ---------- */
function paintSky(env, g) {
  const { W, H, hor, u } = env, th = env.theme, L = LOOKS[th.chKey];
  const img = g.getImageData(0, 0, W, H), d = img.data, board = th.chBoard;
  const boardHi = mix(board, CHALK, 0.1);
  // eraser swipes: wide arcs across the upper board, where the old chalk was rubbed thin
  const R = rng(4242), swipes = [];
  for (let k = 0; k < 3; k++) swipes.push({ x0: W * (0.05 + R() * 0.55), len: W * (0.3 + R() * 0.25), y: hor * (0.12 + R() * 0.4), bow: (R() - 0.5) * 18 * u, t: (6 + R() * 3) * u, s: 300 + k });
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    let c = board;
    // the slate is never even: old chalk worked into it in clouds
    const n = fbm(x / (46 * u), y / (16 * u), 7);
    if (n > 0.5) c = mix(c, boardHi, Math.min(1, (n - 0.5) * 1.6));
    for (const s of swipes) {
      const q = (x - s.x0) / s.len; if (q < 0 || q > 1) continue;
      const cy = s.y + s.bow * 4 * q * (1 - q), dy = Math.abs(y - cy);
      if (dy > s.t) continue;
      const streak = vnoise(x / (14 * u), (y - cy) / (0.9 * u), s.s), edge = Math.min(q, 1 - q) * 6;
      c = mix(c, CHALK, (0.03 + 0.06 * streak) * Math.min(1, edge) * (1 - dy / s.t * 0.5));
    }
    if (ih(x, y, 3) < 0.03) c = mix(c, CHALK, 0.08);
    const i = (y * W + x) * 4; d[i] = c[0]; d[i + 1] = c[1]; d[i + 2] = c[2]; d[i + 3] = 255;
  }
  const grey = th.chGrey;
  CLOUD_BOARD = board;
  // the sky's colour, laid on with the side of the chalk: short slanting strokes,
  // more of them toward the hills
  if (!grey) {
    const top = hex(L.top), low = hex(L.low), SR = rng(515), n = Math.round(W * hor / (14 * u * u));
    for (let k = 0; k < n; k++) {
      const x = SR() * W, y = SR() * hor, q = y / hor, dens = L.dTop + (L.dLow - L.dTop) * Math.pow(q, 1.4);
      if (SR() > dens * 2.2) continue;
      const len = (6 + SR() * 10) * u, ang = -0.12 + (SR() - 0.5) * 0.1, c = SR() < q ? low : top, a = 0.2 + 0.25 * q;
      // the side of the chalk: a broad soft stroke, two rows, the lower one fainter
      chalkLine(d, W, H, x, y, x + Math.cos(ang) * len, y + Math.sin(ang) * len, c, a, 600 + k, 0.35);
      chalkLine(d, W, H, x + 1, y + 1, x + Math.cos(ang) * len - 1, y + 1 + Math.sin(ang) * len, c, a * 0.6, 1600 + k, 0.45);
    }
  }
  // the sun on the right third, or the moon, held clear of the treeline
  const line = AF.treeLine(env), S = L.sun;
  // the low sky at dawn, golden hour and dusk: its colour laid on thick just above the trees,
  // in long flat strokes with the side of the chalk, thinning as it climbs
  if (!grey && (th.chKey === 'dawn' || th.chKey === 'golden_hour' || th.chKey === 'dusk')) {
    const low = hex(L.low), BR = rng(527), bandH = 16 * u, n = Math.round(W / u * 0.9);
    for (let k = 0; k < n; k++) {
      const q = Math.pow(BR(), 1.8), y = line + 2 * u - q * bandH, x = BR() * W, len = (14 + BR() * 22) * u, ang = (BR() - 0.5) * 0.05;
      chalkLine(d, W, H, x, y, x + Math.cos(ang) * len, y + Math.sin(ang) * len, low, 0.58 * (1 - q * 0.7), 2600 + k, 0.2);
    }
  }
  const r0 = 13 * u, reach0 = r0 + 11 * u;
  let s = 1; const room = (line - 3 * u) - (FRAME_TOP + 2);  // the whole sun with its rays must fit here
  if (room < reach0 * 2) s = Math.max(0.55, room / (reach0 * 2));
  const r = r0 * s, reach = reach0 * s;
  const sx = Math.round(W * SUN_X);
  const low = !S.moon && !grey && (th.chKey === 'dawn' || th.chKey === 'dusk');
  const sy = low ? Math.round(Math.max(FRAME_TOP + 2 + reach, line - r * 0.45)) : Math.round(clamp(H * S.y, FRAME_TOP + 2 + reach, line - 3 * u - reach * (S.moon ? 0.7 : 1)));
  env.chSun = { x: sx, y: sy, r, reach };
  if (th.chRainbow && !grey) rainbow(env, d, W, H, line);
  MISTY = !!th.chFog;
  if (th.chOrb) drawOrb(d, W, H, sx, sy, r, s, S, u, grey);
  // a chalk cloud on the left, a small one past the sun, and two doodled birds
  if (!grey) {
    const cy = Math.round(clamp(hor * 0.36, FRAME_TOP + 8 * u, line - 10 * u));
    env.chCloud = { x: W * CLOUD_X, y: cy };
    cloud(d, W, H, W * CLOUD_X, cy, 1 * Math.max(0.7, s), hex(L.cloud), 11, th.chKey === 'night' ? 0.5 : 0.85);
    cloud(d, W, H, W * 0.88, Math.round(clamp(hor * 0.22, FRAME_TOP + 6 * u, line - 8 * u)), 0.55 * Math.max(0.7, s), hex(L.cloud), 12, th.chKey === 'night' ? 0.4 : 0.7);
    if (th.chKey !== 'night') {
      const bc = mix(CHALK, board, 0.15);
      bird(d, W, H, W * CLOUD_X + 26 * u, cy - 5 * u, u, bc, 21);
      bird(d, W, H, W * CLOUD_X + 36 * u, cy - 10 * u, u * 0.75, bc, 22);
    }
  } else {
    // grey weather: the sky scribbled over with heavy grey cloud
    // a bank of cloud of every size, overlapping in two rows, the storm's heavier and darker
    const storm = !!th.lightning, gc = storm ? hex('#97a0aa') : th.rain ? hex('#aab2ba') : hex('#c4c8cc'), CR = rng(31);
    const bank = [];
    for (let k = 0; k < 9; k++) {
      const sz = 0.75 + CR() * 0.65, row = k % 2;
      bank.push({ x: W * (0.03 + (k + CR() * 0.5) / 9 * 0.96), y: FRAME_TOP + (12 * sz + 2 + row * 6 + CR() * 3) * u, sz, row });
    }
    // in a storm, the cloud nearest the left third is the one the bolt comes out of
    let sc = null;
    if (storm) {
      sc = bank.reduce((m, c) => Math.abs(c.x - W * 0.3) < Math.abs(m.x - W * 0.3) ? c : m);
      Object.assign(sc, { x: W * 0.3, sz: Math.max(sc.sz, 1.2), row: 0 });
      sc.y = FRAME_TOP + (12 * sc.sz + 2) * u;
    }
    // the back row first, so the front row's outlines cross over it
    bank.sort((a, b) => b.row - a.row);
    bank.forEach((c, k) => {
      const drawn = cloud(d, W, H, c.x, c.y, c.sz, c.row ? mix(gc, board, 0.25) : gc, 40 + k, 0.85, storm ? 2 : 1);
      if (c === sc) env.chStormCloud = Object.assign(drawn, { x: c.x, sz: c.sz });
    });
  }
  const eg = (env.data && env.data.visitors || []).find(v => v.key === 'eagle');
  const k = clamp((line - FRAME_TOP - 4 * u) / 15, 0.9 * u, 1.6 * u), ex = Math.round(W * 0.46), ey = Math.round(clamp(hor * 0.32, FRAME_TOP + 6.5 * k, line - 8.5 * k));
  env.chEagleAt = eg ? { x: ex, y: ey, k } : null;
  if (th.chStars) stars(env, d, W, H, line);
  if (eg) {
    eagle(d, W, H, ex, ey, k, 990, th.chKey === 'night' ? 0.75 : 0.95);
    env.chEagleBox = { v: eg, x0: ex - 17 * k, y0: ey - 6 * k, x1: ex + 17 * k, y1: ey + 8 * k };
  }
  g.putImageData(img, 0, 0);
}

/* a rainbow after rain: six bands of coloured chalk laid on their side, its feet behind the
 * forest (the sky is drawn first, the trees go over it), on the left third, arching over the chalk cloud */
const BOW = H6(['#f2a0a4', '#f6c08c', '#f2e29a', '#a8dca8', '#9ccaee', '#c2aee6']);
function rainbow(env, d, W, H, line) {
  const u = env.u, cx = W * CLOUD_X, top = FRAME_TOP + 6 * u, cy = line + 8 * u;
  const ry = cy - top, rx = Math.min(ry * 1.2, W * 0.15), band = Math.max(2, Math.round(1.6 * u));
  for (let y = Math.floor(top - 1); y < Math.min(H, cy); y++) for (let x = Math.floor(cx - rx - 2); x <= cx + rx + 2; x++) {
    const q = Math.hypot((x + 0.5 - cx) / rx, (y + 0.5 - cy) / ry) * ry, k = Math.floor((ry - q) / band);
    if (k < 0 || k >= BOW.length) continue;
    const h = ih(x, y, 140 + k);
    if (h < 0.18) continue;  // the board showing through the side of the chalk
    blend(d, W, H, x, y, BOW[k], (((x + 2 * y) % 3) === 0 ? 0.85 : 0.62) * (0.8 + 0.2 * h));
  }
}

/* the sun: a disc filled in a tight spiral, a heavy line round it, twelve rays alternating
 * long and short. The moon: a crescent with a dashed ring of glow */
function drawOrb(d, W, H, sx, sy, r, s, S, u, grey) {
  const fill = hex(S.fill), line = hex(S.line), ray = hex(S.ray), a = grey ? 0.45 : MISTY ? 0.55 : 1;
  if (S.moon) {
    const off = r * 0.5;
    for (let y = Math.floor(sy - r - 2); y <= sy + r + 2; y++) for (let x = Math.floor(sx - r - 2); x <= sx + r + 2; x++) {
      const dist = Math.hypot(x + 0.5 - sx, y + 0.5 - sy), bite = Math.hypot(x + 0.5 - sx - off, y + 0.5 - sy + off * 0.45);
      if (dist > r + 0.4 || bite < r * 0.86) continue;
      const rim = dist > r - 1.4 || bite < r * 0.86 + 1.4;
      if (rim) { if (ih(x, y, 81) > 0.1) blend(d, W, H, x, y, line, 0.95 * a); }
      else if (((x - y) & 1) === 0 || ih(x, y, 82) < 0.3) blend(d, W, H, x, y, fill, (0.55 + 0.3 * ih(x, y, 83)) * a);
      else blend(d, W, H, x, y, fill, 0.22 * a);
    }
    // a dashed ring of glow round it, and three little glints
    const rr = r + 4 * u * s;
    for (let k = 0; k < 28; k++) {
      if (k % 2) continue;
      const a0 = k / 28 * Math.PI * 2, a1 = a0 + Math.PI * 2 / 28 * 0.9;
      chalkLine(d, W, H, sx + Math.cos(a0) * rr, sy + Math.sin(a0) * rr, sx + Math.cos(a1) * rr, sy + Math.sin(a1) * rr, ray, 0.35 * a, 90 + k, 0.2);
    }
    return;
  }
  // the fill: a spiral drawn round and round, with the board peeking through between turns
  for (let y = Math.floor(sy - r - 1); y <= sy + r + 1; y++) for (let x = Math.floor(sx - r - 1); x <= sx + r + 1; x++) {
    const dx = x + 0.5 - sx, dy = y + 0.5 - sy, dist = Math.hypot(dx, dy);
    if (dist > r + 0.6) continue;
    if (dist > r - 1.6) { if (ih(x, y, 71) > 0.08) blend(d, W, H, x, y, line, 0.95 * a); continue; }
    const turn = (dist + Math.atan2(dy, dx) / (Math.PI * 2) * 2.4) % 2.4;
    const on = turn < 1.3;
    blend(d, W, H, x, y, fill, (on ? 0.8 + 0.2 * ih(x, y, 72) : 0.35) * a);
  }
  // the rays, each a short stroke pressed a little harder at its root
  for (let k = 0; k < 12; k++) {
    const an = k / 12 * Math.PI * 2 + 0.13, long = k % 2 === 0;
    const r1 = r + 3 * u * s, r2 = r + (long ? 10 : 6) * u * s;
    chalkLine(d, W, H, sx + Math.cos(an) * r1, sy + Math.sin(an) * r1, sx + Math.cos(an) * r2, sy + Math.sin(an) * r2, ray, 0.9 * a, 70 + k, 0.12);
    if (long && s > 0.75) chalkLine(d, W, H, sx + Math.cos(an) * r1 + 1, sy + Math.sin(an) * r1, sx + Math.cos(an) * (r2 - 2 * u) + 1, sy + Math.sin(an) * (r2 - 2 * u), ray, 0.5 * a, 170 + k, 0.4);
  }
}

let CLOUD_BOARD = null;
/* a chalk cloud: a scalloped outline over a flat base, filled with a few light strokes */
function cloud(d, W, H, cx, cy, k, c, seed, a, dense = 0) {
  const u = W / 320, R = rng(seed);
  const lobes = [[-10, 0.5, 4.5], [-4, -3, 6.5], [3.5, -4.5, 7], [10, -0.5, 5], [14.5, 1.5, 3]].map(([x, y, r]) => [cx + x * u * k, cy + y * u * k, r * u * k * (0.92 + R() * 0.16)]);
  const base = cy + 3.5 * u * k;
  const inside = (x, y) => y <= base && lobes.some(([lx, ly, r]) => Math.hypot(x - lx, y - ly) <= r);
  // rubbed clean first, so a cloud hides what lies behind it (the sun, a cloud further back)
  if (CLOUD_BOARD) for (let y = Math.floor(cy - 13 * u * k); y <= Math.ceil(base + 1); y++) for (let x = Math.floor(cx - 16 * u * k); x <= Math.ceil(cx + 19 * u * k); x++)
    if (inside(x + 0.5, y + 0.5)) blend(d, W, H, x, y, CLOUD_BOARD, 0.88);
  const x0 = Math.floor(cx - 16 * u * k), x1 = Math.ceil(cx + 19 * u * k), y0 = Math.floor(cy - 13 * u * k), y1 = Math.ceil(base + 1);
  for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
    if (!inside(x + 0.5, y + 0.5)) continue;
    const edge = !inside(x - 0.5, y + 0.5) || !inside(x + 1.5, y + 0.5) || !inside(x + 0.5, y - 0.5) || !inside(x + 0.5, y + 1.5);
    if (edge) { if (ih(x, y, seed) > 0.1) blend(d, W, H, x, y, c, a); }
    else if (dense && y > base - 3 * u * k * dense && ((x - y) % 2) === 0 && ih(x, y, seed + 7) > 0.2) blend(d, W, H, x, y, c, a * 0.6);  // the heavy underside, hatched close
    else if (dense && ((x + 2 * y) % 3) === 0 && ih(x, y, seed + 5) > 0.25) blend(d, W, H, x, y, c, a * 0.5);
    else if (((x + 2 * y) % 4) === 0 && ih(x, y, seed + 5) > 0.3) blend(d, W, H, x, y, c, a * 0.45);
    else if (ih(x, y, seed + 6) < 0.2) blend(d, W, H, x, y, c, a * 0.2);
  }
  return { inside, base };
}
/* the eagle, when it has come: a big soaring bird seen from below, wings spread wide with
 * fingered tips, a white head and a white fanned tail, drawn in brown and white chalk. It holds
 * still on the board (the engine's little circling sprite is turned off: see fx.init) */
function eagle(d, W, H, cx, cy, k, seed, a) {
  const brown = hex('#c49a74'), dark = hex('#a07a58'), white = hex('#f2f0e6'), beak = hex('#f2c85a');
  // which part a point (in units, the bird's middle at 0,0) belongs to, or null
  const part = (x, y) => {
    const ax = Math.abs(x), f = ax / 16;
    if (Math.hypot(x, y + 3.4) <= 1.5) return 'head';
    if (y >= -5.6 && y < -4.8 && ax < 0.6) return 'beak';
    if (y >= 4 && y <= 7.4 && ax <= 1.2 + 0.5 * (y - 4)) return 'tail';
    if ((x / 1.9) ** 2 + ((y - 0.8) / 3.8) ** 2 <= 1) return 'body';
    if (ax <= 16) {
      // broad wings lifted in a shallow V, the trailing edge bulging, narrowing to the tips
      const top = -0.4 - 3.4 * f + 1.2 * f * f, bot = top + 5 - 2.6 * f + 1.1 * Math.sin(Math.PI * Math.min(1, f * 1.4));
      if (y < top || y > bot) return null;
      if (f > 0.74 && Math.floor((y - top) * 1.3) % 2) return null;  // the fingers at its wingtips
      return 'wing';
    }
    return null;
  };
  const R = 17 * k;
  for (let py = Math.floor(cy - 8 * k); py <= cy + 8 * k; py++) for (let px = Math.floor(cx - R); px <= cx + R; px++) {
    const x = (px + 0.5 - cx) / k, y = (py + 0.5 - cy) / k, pt = part(x, y);
    if (!pt) continue;
    const st = 1 / k, edge = part(x - st, y) !== pt || part(x + st, y) !== pt || part(x, y - st) !== pt || part(x, y + st) !== pt;
    const h = ih(px, py, seed);
    const col = pt === 'head' || pt === 'tail' ? white : pt === 'beak' ? beak : pt === 'body' ? dark : brown;
    if (pt === 'beak') { blend(d, W, H, px, py, col, a); continue; }
    if (edge) { if (h > 0.1) blend(d, W, H, px, py, col, a * 0.95); }
    else if (((px + 2 * py) % 3) === 0 && h > 0.2) blend(d, W, H, px, py, col, a * 0.7);  // scribbled fill
    else if (h < 0.3) blend(d, W, H, px, py, col, a * 0.3);
  }
  // the eye
  blend(d, W, H, Math.round(cx + 0.6 * k), Math.round(cy - 3.6 * k), hex('#2a3a30'), 0.9);
}
/* a doodled bird: two little arcs */
function bird(d, W, H, x, y, s, c) {
  // two wings, each an arc rising from the body and dipping at the tip
  for (let i = -5; i <= 5; i++) {
    const t = Math.abs(i) / 5, yy = y - Math.sin(Math.min(1, t * 1.25) * Math.PI * 0.8) * 2.6 * s;
    blend(d, W, H, Math.round(x + i * s), Math.round(yy), c, 0.9);
  }
}
/* stars: chalk crosses and dots, and a few drawn five-pointed */
function stars(env, d, W, H, line) {
  const R = rng(77), c = hex('#f4f0dc'), S = env.chSun, u = env.u;
  for (let k = 0; k < 46; k++) {
    const x = Math.round(FRAME_SIDE + 3 + R() * (W - 2 * FRAME_SIDE - 6)), y = Math.round(FRAME_TOP + 3 + R() * Math.max(4, line - FRAME_TOP - 8)), kind = R();
    if (Math.hypot(x - S.x, y - S.y) < S.r + 8 * u) continue;
    if (Math.abs(x - env.W * LAMP_X) < 9 * u && y < 26 * u) continue;
    if (env.chEagleAt && Math.abs(x - env.chEagleAt.x) < 19 * env.chEagleAt.k && Math.abs(y - env.chEagleAt.y - env.chEagleAt.k) < 9 * env.chEagleAt.k) continue;  // nor over the eagle
    if (env.chCloud && Math.abs(x - env.chCloud.x - 2 * u) < 20 * u && y > env.chCloud.y - 15 * u && y < env.chCloud.y + 6 * u) continue;  // not over the cloud
    if (kind < 0.09) {
      // a five-pointed star, drawn in one go
      const r = 3.8 * u, pts = [];
      for (let j = 0; j < 5; j++) { const a = -Math.PI / 2 + j * 4 * Math.PI / 5; pts.push([x + Math.cos(a) * r, y + Math.sin(a) * r]); }
      for (let j = 0; j < 5; j++) chalkLine(d, W, H, pts[j][0], pts[j][1], pts[(j + 1) % 5][0], pts[(j + 1) % 5][1], c, 0.85, 900 + k * 7 + j, 0.08);
    } else if (kind < 0.4) {
      blend(d, W, H, x, y, c, 0.9); blend(d, W, H, x - 1, y, c, 0.45); blend(d, W, H, x + 1, y, c, 0.45); blend(d, W, H, x, y - 1, c, 0.45); blend(d, W, H, x, y + 1, c, 0.45);
    } else blend(d, W, H, x, y, c, 0.4 + R() * 0.4);
  }
}

/* ---------- the hills: outlines with hatching, the far ones paler ---------- */
function backdrop(env, g) {
  const { W, H, hor, u } = env, th = env.theme, board = th.chBoard;
  const img = g.getImageData(0, 0, W, H), d = img.data;
  const far = x => Math.round(hor - (19 + 8 * Math.sin(x / W * 5.3 + 0.8) + 3.5 * Math.sin(x / W * 13 + 2) + 2 * Math.abs(Math.sin(x / W * 29 + 1))) * u);
  const near = x => Math.round(hor - (6 + 3 * Math.sin(x / W * 7.1 + 2.6) + 1.5 * Math.sin(x / W * 17 + 1)) * u);
  const fc = th.snow ? hex('#e4e8f0') : hex(th.chKey === 'night' ? '#8a96c4' : '#a8b4d8'), nc = th.snow ? hex('#f0f2f6') : hex('#86c0a0');
  const layers = [{ y: far, c: fc, line: 0.9, hatch: 0.24, sp: 3, s: 1, dbl: true }, { y: near, c: nc, line: 0.9, hatch: 0.3, sp: 3, s: 2, dbl: true }];
  for (const L of layers) for (let x = 0; x < W; x++) {
    const top = L.y(x), prev = L.y(x - 1);
    for (let y = Math.min(top, prev); y <= hor + 1; y++) {
      if (y < top) { // the outline climbing a steep step
        if (ih(x, y, L.s) > 0.12) { const i = (y * W + x) * 4; const c = mix(board, L.c, L.line); d[i] = c[0]; d[i + 1] = c[1]; d[i + 2] = c[2]; d[i + 3] = 255; }
        continue;
      }
      let c = board;
      if (y === top) { if (ih(x, y, L.s) > 0.1) c = mix(board, L.c, L.line); }
      else if (L.dbl && y === top + 1 && ih(x, y, L.s + 4) > 0.45) c = mix(board, L.c, L.line * 0.5);  // pressed twice: a second, broken line under the first
      else if (((x + y * 2 + L.s) % L.sp) === 0 && ih(x, y, L.s + 9) > 0.35) c = mix(board, L.c, L.hatch * (1 - (y - top) / (hor - top + 3) * 0.5) * 2);
      const i = (y * W + x) * 4; d[i] = c[0]; d[i + 1] = c[1]; d[i + 2] = c[2]; d[i + 3] = 255;
    }
  }
  g.putImageData(img, 0, 0);
}


/* ---------- the deep forest: its bands of canopy redrawn as chalk ----------
 * The ground is kept just before the deep forest goes on (spec.ground); when the first tree
 * comes, whatever changed since is the deep forest, and each band gets a chalk line along its
 * crowns over a thin hatch, so the distant canopy reads as drawn rows, not a woven mat. */
function chalkDeep(env, g) {
  const snap = env.chSnap; env.chSnap = null;
  const { W } = env, Hh = snap.h, board = env.theme.chBoard;
  const img = g.getImageData(0, 0, W, Hh), d = img.data, o = snap.d;
  const lumAt = (x, y) => { const i = (y * W + x) * 4; return d[i] * 0.3 + d[i + 1] * 0.59 + d[i + 2] * 0.11; };
  const changed = (x, y) => { const i = (y * W + x) * 4; return d[i] !== o[i] || d[i + 1] !== o[i + 1] || d[i + 2] !== o[i + 2]; };
  const src = new Uint8ClampedArray(d);
  for (let y = 1; y < Hh - 2; y++) for (let x = 0; x < W; x++) {
    if (!changed(x, y)) continue;
    const i = (y * W + x) * 4, c = [src[i], src[i + 1], src[i + 2]];
    const top = !changed(x, y - 1) || lumAt(x, y) > Math.max(lumAt(x, y + 1), lumAt(x, y + 2)) + 4;
    let out;
    if (top) out = ih(x, y, 901) > 0.1 ? mix(board, mix(c, CHALK, 0.25), 0.9) : mix(board, c, 0.3);
    else if (((x + y * 2) % 4) === 0 && ih(x, y, 902) > 0.25) out = mix(board, c, 0.6);
    else out = mix(board, c, 0.18);
    d[i] = out[0]; d[i + 1] = out[1]; d[i + 2] = out[2];
  }
  g.putImageData(img, 0, 0);
}

/* ---------- the land, once it is all in: grain, the water in blue chalk, the light ----------
 * The river (its mask) or the bay (mask 1 the sea, 2 its sand), drawn once: the water holds
 * still, as a drawing does. */
function waterOf(env) {
  if (env.river) return { S: env.river, wet: i => env.river.mask[i] === 1 };
  if (env.bay) return { S: env.bay, wet: i => env.bay.mask[i] === 1, sand: i => env.bay.mask[i] === 2 };
  return null;
}
const strokeOn = (x, y, u) => ((y + Math.round(Math.sin(x / (3.2 * u) + y * 0.9) * 0.8)) % 3 + 3) % 3 === 0 && vnoise(x / (5 * u), y, 502) > 0.38;
function chalkLand(env) {
  const { W, H, hor, u } = env, th = env.theme, g = env.lg, board = th.chBoard;
  const img = g.getImageData(0, 0, W, H), d = img.data;
  const Wt = waterOf(env), S = Wt && Wt.S, wc = th.snow ? hex('#c8dcec') : hex(th.chKey === 'night' ? '#8aa4d8' : '#9ccce8');
  const sandC = hex(th.chKey === 'night' ? '#b8ae96' : '#e4d4a8');
  env.chWc = wc;
  // the sun's (or moon's) path on the water: a column of short dashes under it, wider toward you
  const O = th.chOrb && env.chSun, Lk = LOOKS[th.chKey].sun;
  const glintC = O ? hex(Lk.moon ? Lk.fill : Lk.ray) : null;
  const glint = O ? (x, y, p) => {
    const half = O.r * (0.5 + 1.1 * p), dx = Math.abs(x - O.x);
    if (dx > half || (y % 3) !== 1) return false;
    const seg = Math.floor((x + ih(y, 0, 532) * 9) / Math.max(3, 3 * env.u));
    return ih(seg, y, 533) < 0.62 - dx / half * 0.45;
  } : null;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const i = (y * W + x) * 4, k = y * W + x; if (!d[i + 3]) continue;
    if (S && S.vis && S.vis[k] && Wt.wet(k)) {
      // the water: the board with long wavy blue strokes across it, a line along its banks
      const wet = (a, b) => a >= 0 && a < W && b < H && Wt.wet(b * W + a);
      const bank = !wet(x - 1, y) || !wet(x + 1, y);
      const p = (y - hor) / (H - hor);
      const nb = th.chKey === 'night' ? 1.35 : th.chKey === 'dusk' ? 1.15 : 1;
      let c = mix(board, wc, (0.14 + 0.06 * p) * nb);
      if (bank) c = ih(x, y, 501) > 0.12 ? mix(board, wc, 0.85) : c;
      else if (glint && glint(x, y, p)) c = th.chKey === 'night' ? mix(board, CHALK, 0.95) : mix(board, glintC, 0.75 + 0.2 * ih(x, y, 531));
      else if (strokeOn(x, y, u)) c = mix(board, wc, Math.min(0.95, (0.5 + 0.25 * ih(x, y, 503)) * (nb > 1 ? 1.15 : 1)));
      d[i] = c[0]; d[i + 1] = c[1]; d[i + 2] = c[2];
      continue;
    }
    if (S && S.vis && S.vis[k] && Wt.sand && Wt.sand(k)) {
      // the sand: pale yellow chalk laid on its side, the board showing through
      const c = ih(x >> 1, y, 521) < 0.55 ? mix(board, sandC, 0.62 + 0.2 * ih(x, y, 522)) : mix(board, sandC, 0.3);
      d[i] = c[0]; d[i + 1] = c[1]; d[i + 2] = c[2];
      continue;
    }
    // chalk grain: the board shows through anything drawn, and dust lies on it
    const c = [d[i], d[i + 1], d[i + 2]], h = ih(x, y, 511);
    let out = c;
    if (h < 0.09) out = mix(c, board, 0.5);
    else if (h > 0.985) out = mix(c, CHALK, 0.18);
    d[i] = out[0]; d[i + 1] = out[1]; d[i + 2] = out[2];
  }
  if (S && S.vis && th.rain && !th.snow) rings(env, d, Wt, S, wc, board);
  g.putImageData(img, 0, 0);
  if (S) S.vis = null;  // the landscape's own flecks and surf give way to the chalk
}
/* fog, in chalk: three wide bands of white rubbed in with the side of the stick, soft at the
 * ends, streaky along their length: over the sky just above the trees and across the far rows */
let MISTY = false;
function mist(env, g) {
  const { W, H, u } = env, line = AF.treeLine(env), img = g.getImageData(0, 0, W, H), d = img.data;
  const c = env.theme.chKey === 'night' ? hex('#b8c4dc') : hex('#eef0ea'), MR = rng(616);
  const bands = [{ y: line - 3 * u, t: 6 * u, a: 0.46 }, { y: line + 9 * u, t: 5 * u, a: 0.4 }, { y: line + 22 * u, t: 6 * u, a: 0.32 }]
    .map((b, k) => Object.assign(b, { x0: -W * 0.1 + MR() * W * 0.1, x1: W * (1 - MR() * 0.12), s: 620 + k }));
  for (const b of bands) for (let y = Math.max(0, Math.floor(b.y - b.t)); y < Math.min(H - LEDGE, b.y + b.t); y++) for (let x = 0; x < W; x++) {
    const q = (x - b.x0) / (b.x1 - b.x0); if (q < 0 || q > 1) continue;
    const cy = b.y + Math.sin(x / (40 * u) + b.s) * 2 * u, dy = Math.abs(y - cy) / b.t; if (dy > 1) continue;
    const streak = vnoise(x / (12 * u), (y - cy) / (0.9 * u), b.s), end = Math.min(1, Math.min(q, 1 - q) * 5);
    const amt = b.a * (0.45 + 0.55 * streak) * end * (1 - dy * dy);
    const step = Math.floor(amt * 10 + dith(x, y)) / 10;  // in dithered steps, never an airbrush
    if (step > 0) blend(d, W, H, x, y, c, step);
  }
  g.putImageData(img, 0, 0);
}

/* rain on the water, in chalk: small flat rings where drops land, a dot in the middle of some */
function rings(env, d, Wt, S, wc, board) {
  const { W, H, hor, u } = env, RR = rng(7310), c = mix(board, mix(wc, CHALK, 0.5), 0.9);
  const wetAt = (x, y) => x >= 0 && y >= 0 && x < W && y < H && S.vis[y * W + x] && Wt.wet(y * W + x);
  const put = (x, y, a) => { x = Math.round(x); y = Math.round(y); if (!wetAt(x, y)) return; const j = (y * W + x) * 4, o = mix([d[j], d[j + 1], d[j + 2]], c, a); d[j] = o[0]; d[j + 1] = o[1]; d[j + 2] = o[2]; };
  let made = 0;
  for (let k = 0; k < 500 && made < (env.theme.lightning ? 18 : 13); k++) {
    const x = RR() * W, y = hor + RR() * (H - hor - LEDGE - 2), p = (y - hor) / (H - hor), rx = (1.4 + 2.4 * p) * u * (0.8 + RR() * 0.4), ry = Math.max(1, rx * 0.32);
    if (!wetAt(Math.round(x - rx - 1), Math.round(y)) || !wetAt(Math.round(x + rx + 1), Math.round(y))) continue;
    const n = Math.max(8, Math.round(rx * 5));
    for (let i = 0; i < n; i++) { const a = i / n * Math.PI * 2; if (ih(i, k, 7311) < 0.15) continue; put(x + Math.cos(a) * rx, y + Math.sin(a) * ry, 0.8); }
    if (RR() < 0.4) put(x, y, 0.7);
    made++;
  }
}

/* ---------- the frame, the ledge, the lamp: built once, laid over each frame ---------- */
function buildFrame(env) {
  const { W, H, u } = env, th = env.theme, [cv, g] = layer(W, H), img = g.createImageData(W, H), d = img.data;
  const set = (x, y, c, a = 255) => { x |= 0; y |= 0; if (x < 0 || y < 0 || x >= W || y >= H) return; const i = (y * W + x) * 4; d[i] = c[0]; d[i + 1] = c[1]; d[i + 2] = c[2]; d[i + 3] = a; };
  const WOOD = H6(['#5a3a22', '#7c5232', '#9a6c42', '#b88a58', '#d0a670']);
  const wood = (x, y, base, along) => {
    // grain: long streaks running along the piece
    const gr = vnoise(along ? x / (9 * u) : y / (9 * u), along ? y * 1.3 : x * 1.3, 33);
    const k = clamp(base + (gr > 0.66 ? 1 : gr < 0.28 ? -1 : 0), 0, 4);
    return WOOD[k];
  };
  const ly = H - LEDGE;
  // the inner shadow the frame casts on the board
  for (let x = FRAME_SIDE; x < W - FRAME_SIDE; x++) { set(x, FRAME_TOP, [0, 0, 0], 70); set(x, FRAME_TOP + 1, [0, 0, 0], 30); }
  for (let y = FRAME_TOP; y < ly; y++) { set(FRAME_SIDE, y, [0, 0, 0], 60); set(W - FRAME_SIDE - 1, y, [0, 0, 0], 40); }
  // the top rail and the two stiles
  for (let y = 0; y < FRAME_TOP; y++) for (let x = 0; x < W; x++) set(x, y, wood(x, y, y === 0 ? 3 : y === FRAME_TOP - 1 ? 1 : 2, true));
  for (let y = FRAME_TOP; y < ly; y++) for (let x = 0; x < FRAME_SIDE; x++) {
    set(x, y, wood(x, y, x === 0 ? 3 : x === FRAME_SIDE - 1 ? 1 : 2, false));
    set(W - 1 - x, y, wood(W - 1 - x, y, x === 0 ? 1 : x === FRAME_SIDE - 1 ? 3 : 2, false));
  }
  // mitred corners: a dark seam
  for (let k = 0; k < FRAME_TOP; k++) { set(k, k, WOOD[0]); set(W - 1 - k, k, WOOD[0]); }
  // the ledge: a lit top face, a lip, the front face in shade
  for (let x = 0; x < W; x++) {
    set(x, ly, wood(x, ly, 4, true)); set(x, ly + 1, wood(x, ly + 1, 3, true));
    set(x, ly + 2, WOOD[1]);
    for (let y = ly + 3; y < H; y++) set(x, y, wood(x, y, y === H - 1 ? 0 : 1, true));
  }
  // chalk dust along the ledge's top
  for (let x = FRAME_SIDE; x < W - FRAME_SIDE; x++) if (ih(x, 0, 701) < 0.22) set(x, ly + (ih(x, 1, 702) < 0.5 ? 0 : 1), mix(WOOD[4], CHALK, 0.55 + ih(x, 2, 703) * 0.3));
  // the felt eraser on the left: a wooden back, grey felt underneath, white with dust
  const ex = Math.round(W * 0.2), ew = Math.max(12, Math.round(15 * u)), eh = Math.max(4, Math.round(5 * u));
  for (let y = ly - eh; y <= ly + 1; y++) for (let x = ex; x < ex + ew; x++) {
    const fy = y - (ly - eh), back = fy < eh * 0.55;
    let c = back ? (fy === 0 ? hex('#c8a070') : x === ex ? hex('#8a6440') : x === ex + ew - 1 ? hex('#6a4a30') : hex('#a88052')) : (fy === Math.round(eh * 0.55) ? hex('#4a4a50') : hex('#6c6c74'));
    if (!back && ih(x, y, 711) < 0.45) c = mix(c, CHALK, 0.55);
    set(x, y, c);
  }
  for (let x = ex - 3; x < ex + ew + 4; x++) if (ih(x, 5, 712) < 0.6) set(x, ly, mix(WOOD[4], CHALK, 0.7));  // the dust round it
  // chalk sticks on the right: white, pink, blue, a stub of green; one lying askew
  const sticks = [[0.74, 9, '#f2f0e6', 0], [0.775, 7, '#f4b4c4', 0], [0.81, 6, '#a8d0f0', -1], [0.84, 4, '#a8dca8', 0]];
  for (const [fx, len, col, tilt] of sticks) {
    const x0 = Math.round(W * fx), c = hex(col), hi = mix(c, [255, 255, 255], 0.35), sh = mix(c, [60, 60, 70], 0.35), L = Math.round(len * u);
    // its own coloured dust on the ledge round it
    for (let i = -2; i < L + 3; i++) if (ih(x0 + i, 7, 721) < 0.5) set(x0 + i, ly + (ih(x0 + i, 8, 722) < 0.6 ? 0 : 1), mix(WOOD[4], c, 0.55));
    for (let i = 0; i < L; i++) {
      const lift = tilt && i > L / 2 ? -1 : 0, y = ly - 2 + lift, tip = i === L - 1, end = i === 0;
      // a round stick lying on the ledge: lit along its top, shaded under; the far end worn to a tip
      if (!(tip && !tilt)) set(x0 + i, y, end ? mix(hi, CHALK, 0.3) : hi);
      set(x0 + i, y + 1, tip ? hi : end ? mix(c, CHALK, 0.4) : c);
      if (!lift) set(x0 + i, y + 2, sh);
    }
  }
  // the lamp: a schoolhouse pendant hanging in from the top on its cord
  const lamp = lampAt(env), lit = LOOKS[th.chKey].lamp > 0 && !th.chNoLamp;
  const cordC = hex('#2a2420'), brass = H6(['#6a4e24', '#a07a3a', '#d4b064']);
  for (let y = 0; y < lamp.cord; y++) set(lamp.x, y, cordC);
  const fy = lamp.cord;  // the brass fitter
  for (let x = lamp.x - 2; x <= lamp.x + 2; x++) { set(x, fy, brass[x < lamp.x ? 2 : x > lamp.x ? 0 : 1]); set(x, fy + 1, brass[x < lamp.x ? 1 : 0]); }
  for (let x = lamp.x - 3; x <= lamp.x + 3; x++) set(x, fy + 2, brass[x < lamp.x - 1 ? 2 : x > lamp.x + 1 ? 0 : 1]);
  // the opal globe
  const gr = lamp.r, gcx = lamp.x + 0.5, gcy = fy + 3 + gr;
  for (let y = fy + 3; y <= fy + 3 + gr * 2; y++) for (let x = lamp.x - gr - 1; x <= lamp.x + gr + 1; x++) {
    const dx = x + 0.5 - gcx, dy = y + 0.5 - gcy, q = Math.hypot(dx, dy) / gr;
    if (q > 1) continue;
    let c;
    if (lit) c = q < 0.45 ? hex('#fff6dc') : q < 0.8 ? hex('#ffe0a0') : hex('#f4b868');
    else { const l = -(dx * 0.7 + dy * 0.7) / gr; c = l > 0.35 ? hex('#f4f2ea') : l > -0.3 ? hex('#d4d4cc') : hex('#a4a69e'); }
    set(x, y, c);
  }
  set(lamp.x, fy + 3 + gr * 2 + 1, brass[1]);  // the finial
  g.putImageData(img, 0, 0);
  // the frame itself takes the hour's light too
  if (env.chLight) lightPass(env, g, 0, H);
  // the lit globe: its halo, laid on after the light so it stays bright
  if (lit) {
    const [hc, hg] = layer(W, H), hi = hg.createImageData(W, H), hd = hi.data, R2 = gr + 7 * u;
    for (let y = Math.max(0, Math.floor(gcy - R2)); y < Math.min(H, gcy + R2); y++) for (let x = Math.max(0, Math.floor(gcx - R2)); x < Math.min(W, gcx + R2); x++) {
      const q = Math.hypot(x + 0.5 - gcx, y + 0.5 - gcy); if (q <= gr || q > R2) continue;
      const f = 1 - (q - gr) / (R2 - gr), b = dith(x, y);
      const a = f > 0.66 ? 0.4 : f > 0.33 ? (b < 0.6 ? 0.25 : 0.1) : (b < 0.25 ? 0.14 : 0);
      if (!a) continue;
      const i = (y * W + x) * 4; hd[i] = 255; hd[i + 1] = 214; hd[i + 2] = 140; hd[i + 3] = Math.round(a * 255 * LOOKS[th.chKey].lamp);
    }
    hg.putImageData(hi, 0, 0);
    g.drawImage(hc, 0, 0);
  }
  return cv;
}

/* ---------- the motion: chalk dust drifting down the board ---------- */
const DUST = 40, DUST_FALL = 2.6, DUST_SWAY = 1.4;
function dust(g, env, t) {
  const { W, H, u } = env, R = rng(4711), f = env.chLight, night = env.theme.chKey === 'night' || env.theme.chKey === 'dusk';
  const top = FRAME_TOP + 1, bot = H - LEDGE - 1, span = bot - top;
  for (let k = 0; k < DUST; k++) {
    const x0 = FRAME_SIDE + 2 + R() * (W - 2 * FRAME_SIDE - 4), ph = R(), v = (0.6 + R() * 0.8) * DUST_FALL * u, sw = R() * 6.28, big = R() < 0.2, br = 0.5 + R() * 0.5;
    const q = (ph + t * AF.u.drift(v / span, 1)) % 1;
    const y = Math.round(top + q * span), x = Math.round(x0 + Math.sin(t * AF.u.cyc(0.5 + br * 0.3) + sw) * DUST_SWAY * u);
    // each fades in near the top of its fall and out near the ledge
    let a = Math.min(1, q * 6, (1 - q) * 5) * 0.7 * br;
    if (night && f) { const [k2] = f(x, y); a *= clamp((k2 - 0.5) * 2.2, 0.15, 1.2); }
    if (a < 0.05) continue;
    g.fillStyle = rgb(night ? [255, 236, 200] : [244, 244, 236], a);
    g.fillRect(x, y, 1, 1);
    if (big) { g.fillStyle = rgb([244, 244, 236], a * 0.5); g.fillRect(x + 1, y, 1, 1); g.fillRect(x, y - 1, 1, 1); }
  }
}

/* ---------- the animals and the cabin in chalk ----------
 * Whatever an engine sprite changed inside its box (against what lay there before) is redrawn
 * as chalk: a broken light outline round a hatched fill, colours lifted to chalk, the darkest
 * marks (eyes, doors) left as the board showing through. Only those few small boxes. */
const lum3 = (a, i) => a[i] * 0.3 + a[i + 1] * 0.59 + a[i + 2] * 0.11;
function chalkBox(env, d, o, bw, bh, bx, by, light) {
  const board = env.theme.chBoard, mask = new Uint8Array(bw * bh);
  for (let i = 0, n = bw * bh; i < n; i++) { const j = i * 4; if (d[j] !== o[j] || d[j + 1] !== o[j + 1] || d[j + 2] !== o[j + 2]) mask[i] = 1; }
  const m = (x, y) => x >= 0 && y >= 0 && x < bw && y < bh && mask[y * bw + x];
  const src = new Uint8ClampedArray(d);
  const lit = (X, Y, c) => {
    if (!light) return c;
    const [k0, to, a] = light(X, Y), ll = lum3(c, 0) / 255, k = k0 < 1 ? k0 + (1 - k0) * 0.85 * ll * ll : k0;
    c = [c[0] * k, c[1] * k, c[2] * k];
    return to && a ? mix(c, to, a) : c;
  };
  const put = (x, y, c) => { const j = (y * bw + x) * 4; d[j] = c[0]; d[j + 1] = c[1]; d[j + 2] = c[2]; d[j + 3] = 255; };
  // round each animal: a clear band of board first, so it stands apart from the busy chalk
  // trees behind it, then a firm chalk outline just outside its shape
  const near = (x, y, r) => { for (let dy = -r; dy <= r; dy++) for (let dx = -r; dx <= r; dx++) if (Math.abs(dx) + Math.abs(dy) <= r && m(x + dx, y + dy)) return true; return false; };
  for (let y = 0; y < bh; y++) for (let x = 0; x < bw; x++) {
    if (mask[y * bw + x]) continue;
    const X = bx + x, Y = by + y;
    if (near(x, y, 1)) { if (ih(X, Y, 955) > 0.04) put(x, y, lit(X, Y, mix(board, CHALK, 0.86))); }
    else if (near(x, y, 2)) { const j = (y * bw + x) * 4; put(x, y, mix([src[j], src[j + 1], src[j + 2]], board, 0.8)); }
  }
  for (let y = 0; y < bh; y++) for (let x = 0; x < bw; x++) {
    if (!mask[y * bw + x]) continue;
    const j = (y * bw + x) * 4, l = lum3(src, j), X = bx + x, Y = by + y;
    const col = [src[j], src[j + 1], src[j + 2]];
    let out;
    if (l < 42) out = mix(board, col, 0.2);  // an eye, a doorway: the board shows through
    else {
      // lifted to chalk brightness, keeping its hue (a red roof stays red chalk) and its shading
      const f = Math.min(2.4, Math.max(1.1, 150 / l)), chalk = mix([Math.min(255, col[0] * f), Math.min(255, col[1] * f), Math.min(255, col[2] * f)], CHALK, 0.12);
      const h = ih(X, Y, 951);
      out = h > 0.14 ? mix(board, chalk, 0.95) : mix(board, chalk, 0.7);  // laid on thick, a grain of board here and there
      if (((X + 2 * Y) % 4) === 0 && h > 0.4) out = mix(out, CHALK, 0.18);  // and a stroke of the hatching showing
    }
    put(x, y, lit(X, Y, out));
  }
}
/* the animals that live in the forest are painted into the land as it is built: each is
 * chalked the moment it is painted (the light comes later, with the rest of the land) */
function wrapInForest(env) {
  const orig = env.afterItem; if (!orig || orig.chalked) return;
  const wrapped = (lg, p) => {
    const before = (env.staticBoxes || []).length;
    const x0 = Math.max(0, Math.round(p.x - 30)), y0 = Math.max(0, Math.round(p.y - 60)), x1 = Math.min(env.W, Math.round(p.x + 30)), y1 = Math.min(env.H, Math.round(p.y + 3));
    const snap = x1 > x0 && y1 > y0 ? lg.getImageData(x0, y0, x1 - x0, y1 - y0) : null;
    orig(lg, p);
    if (!snap || (env.staticBoxes || []).length === before) return;
    const img = lg.getImageData(x0, y0, x1 - x0, y1 - y0);
    chalkBox(env, img.data, snap.data, x1 - x0, y1 - y0, x0, y0, null);
    lg.putImageData(img, x0, y0);
    // kept, to lay over the trees once they are all in (see keepInSight)
    const keep = new ImageData(x1 - x0, y1 - y0), kd = keep.data, a = img.data, o = snap.data;
    for (let i = 0; i < a.length; i += 4) if (a[i] !== o[i] || a[i + 1] !== o[i + 1] || a[i + 2] !== o[i + 2]) { kd[i] = a[i]; kd[i + 1] = a[i + 1]; kd[i + 2] = a[i + 2]; kd[i + 3] = 255; }
    (env.chKept = env.chKept || []).push({ x0, y0, keep });
  };
  wrapped.chalked = true;
  env.afterItem = wrapped;
}
/* The trees in the rows in front, drawn after an animal, hid most of it in chalk (a deer or a
 * heron among 600 trees was gone). So once the land is in, each animal and its outline is laid
 * back over the trees: on a drawing, the animals are drawn last. */
function keepInSight(env) {
  const g = env.lg;
  for (const k of env.chKept || []) {
    const [c, cg] = layer(k.keep.width, k.keep.height); cg.putImageData(k.keep, 0, 0);
    g.drawImage(c, k.x0, k.y0);
  }
}
/* the walkers at the front, the cabin and anything flying: their boxes, each frame */
function chalkVisitors(g, env) {
  const bg = env.chBg; if (!bg) return;
  const { W, H } = env;
  for (const b of (env.visitorBoxes || [])) {
    if (env.staticBoxes && env.staticBoxes.includes(b)) continue;  // already chalk, in the land
    const x0 = Math.max(0, Math.floor(b.x0) - 3), y0 = Math.max(0, Math.floor(b.y0) - 3), x1 = Math.min(W, Math.ceil(b.x1) + 3), y1 = Math.min(H, Math.ceil(b.y1) + 3);  // room for the outline and the clear band
    const bw = x1 - x0, bh = y1 - y0; if (bw <= 0 || bh <= 0) continue;
    const img = g.getImageData(x0, y0, bw, bh), o = new Uint8ClampedArray(bw * bh * 4);
    for (let y = 0; y < bh; y++) o.set(bg.subarray(((y0 + y) * W + x0) * 4, ((y0 + y) * W + x1) * 4), y * bw * 4);
    chalkBox(env, img.data, o, bw, bh, x0, y0, env.chLight);
    g.putImageData(img, x0, y0);
  }
}

/* ---------- still weather, drawn in chalk ----------
 * The weather holds still on the board (env.stillWeather), so a storm has its bolt drawn on it:
 * a zigzag outlined in soft yellow chalk, lightly filled, coming out from under the storm cloud
 * on the left third, with zap marks at its tip. */
// the bolt's outline, in units: a zigzag 15 wide and 34 tall, its tip at the bottom
const BOLT = [[2, 0], [11, 0], [6.5, 11], [12, 11], [5, 21], [9, 21], [-2, 34], [1.5, 23], [-2.5, 23], [1.5, 14], [-3, 14]];
function chalkBolt(g, env, st) {
  if (!st._chBolt) {
    const { W, H, u } = env, [cv, cg] = layer(W, H), img = cg.createImageData(W, H), d = img.data;
    const SC = env.chStormCloud, line = AF.treeLine(env);
    const top = SC ? SC.base - 4 * u * SC.sz : FRAME_TOP + 17 * u, k = clamp((line + 3 * u - top) / (34 * u), 0.7, 1.4) * u;  // its tip just touching the treetops
    const bx = Math.round((SC ? SC.x : W * 0.3) - 4.5 * k), by = Math.round(top);
    const under = SC ? (x, y) => SC.inside(x + 0.5, y + 0.5) : () => false;  // the cloud stays drawn over the bolt's root
    const P = BOLT.map(([x, y]) => [bx + x * k, by + y * k]);
    const inside = (x, y) => { let c = false; for (let i = 0, j = P.length - 1; i < P.length; j = i++) { const [xi, yi] = P[i], [xj, yj] = P[j]; if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) c = !c; } return c; };
    const put = (x, y, c, a) => { x |= 0; y |= 0; if (x < 0 || y < 0 || x >= W || y >= H || under(x, y)) return; const i = (y * W + x) * 4; d[i] = c[0]; d[i + 1] = c[1]; d[i + 2] = c[2]; d[i + 3] = Math.max(d[i + 3], Math.round(a * 255)); };
    const yel = hex('#e2cf7c'), pale = hex('#ece2b4');  // soft yellow chalk: a drawing of a bolt, not a flash
    const xs = P.map(p => p[0]), ys = P.map(p => p[1]);
    for (let y = Math.floor(Math.min(...ys)) - 1; y <= Math.max(...ys) + 1; y++) for (let x = Math.floor(Math.min(...xs)) - 1; x <= Math.max(...xs) + 1; x++) {
      if (!inside(x + 0.5, y + 0.5)) continue;
      const edge = !inside(x - 0.5, y + 0.5) || !inside(x + 1.5, y + 0.5) || !inside(x + 0.5, y - 0.5) || !inside(x + 0.5, y + 1.5);
      if (edge) { if (ih(x, y, 971) > 0.12) put(x, y, yel, 0.72); }
      else if (((x + 2 * y) % 3) !== 0 && ih(x, y, 972) > 0.3) put(x, y, pale, 0.42);  // the fill, chalk laid lightly on its side, the board showing through
      else if (ih(x, y, 973) < 0.3) put(x, y, yel, 0.22);
    }
    // zap marks round the tip, where it strikes
    const [tx, ty] = P[6], [qx, qy] = P[1];
    for (const [an, r0, r1] of [[0.35, 1.5, 5.5], [1.2, 1.5, 5], [2.0, 1.5, 5], [2.8, 1.5, 5.5]]) {
      const ox = Math.cos(an), oy = Math.sin(an), cx = an < 0 ? qx : tx, cy = an < 0 ? qy : ty;
      const n = Math.round((r1 - r0) * k);
      for (let i = 0; i <= n; i++) if (ih(i, an * 100 | 0, 974) > 0.15) { put(cx + ox * (r0 * k + i), cy + oy * (r0 * k + i), yel, 0.6); }
    }
    cg.putImageData(img, 0, 0);
    st._chBolt = cv;
  }
  st.flash = 0;
  env.chBolt = st._chBolt;  // drawn over the land with the frame (see fx.front), so its tip can reach the trees
}

AF.env('chalkboard', {
  calendar: '#ffd99a',  // the study calendar in yellow chalk (green chalk sank into the board)
  pals: { rounds: ROUNDS, round: ROUNDS[0], pine: PINE, bark: BARK, leaf: hex('#8cc890'), leafL: hex('#c4e8c0'), stem: hex('#78b07c') },
  deepBands: 3,

  theme(th, mood) {
    const key = keyOf(mood), L = LOOKS[key];
    th.chKey = key;
    th.chAfter = mood.weather === 'after_rain';
    th.sky = [L.board, L.board, L.board, L.board, L.board];
    th.haze = L.board; th.hzStep = 0.16;
    th.tint = null; th.tintAmt = 0; th.rim = null;
    th.water = '#5c86a0'; th.pondSky = 0;  // (a pond is chalk on the board: mixed into the slate it was gone)
    th.wind = false;
  },
  after(th) {
    const L = LOOKS[th.chKey];
    th.chBoard = hex(L.board);
    // after rain the sky clears: the drips stop, the sun is back, and a rainbow is drawn
    if (th.chAfter) { th.chRainbow = !!th.rainbow; th.rain = 0; th.splashes = 0; }
    th.chGrey = !!(th.rain || th.deck || th.flat);
    th.chOrb = !!th.orb && !th.rain;
    if (th.orb) { th.orb.x = SUN_X; th.orb.halo = 0; }
    th.chStars = !!th.stars && !th.chGrey;
    th.stars = 0; th.shooting = false; th.meteors = false; th.bigStar = false;
    th.clouds = null; th.deck = null; th.rainbow = false; th.birds = 0; th.flies = 0;
    th.chFog = !!th.fog;
    th.fog = null;  // chalk does not fog the scene: the mist is rubbed in by hand (mist())
    th.haze = L.board; th.tint = null; th.tintAmt = 0; th.rim = null; th.shadow = 0;
    // the ground: green chalk, or white chalk under snow
    if (th.snow) { th.g0 = '#e8ecf0'; th.g1 = '#c8d4dc'; th.grass = '#f4f6f8'; }
    else { th.g0 = '#7cb888'; th.g1 = '#94c890'; th.grass = '#a8d8a4'; }
    th.sky = [L.board, L.board, L.board, L.board, L.board];
    th.water = '#5c86a0';
  },
  prepare(env) {
    env.stillWeather = true;  // a drawing: the weather holds still (see web/effects/weather.js)
    env.stillBolt = chalkBolt;
    env.visitorY = env.H - LEDGE;  // the animals at the front stand above the ledge, not behind it
    env.fxColors = { rain: 'rgba(236,240,232,.5)', rainFar: 'rgba(236,240,232,.28)', rainLight: 'rgba(236,240,232,.4)', splash: 'rgba(240,242,236,.7)', snow: 'rgba(246,246,240,.95)' };
  },

  tree: {
    sickPalette: c => SICK[c.t.health],
    /* the trunk: drawn down in chalk, the lit side pressed hard, the shaded side faint, the board
     * showing through the grain; the roots two short strokes */
    trunk(c) {
      const { put, base, trunkH, tw, tx0, t, ancient } = c, board = c.th.chBoard, sd = t.seed | 0;
      const lit = mix(board, BARK.l, 0.92), mid = mix(board, BARK.m, 0.72), dim = mix(board, BARK.d, 0.5);
      for (let y = base - trunkH; y <= base; y++) for (let x = tx0; x < tx0 + tw; x++) {
        const h = ih(x, y, sd & 0xffff), shade = y <= base - trunkH + 2;
        const col = tw === 1 ? (shade ? dim : h < 0.2 ? mid : lit) : x === tx0 ? (shade ? mid : lit) : x === tx0 + tw - 1 ? dim : mid;
        put(x, y, h < 0.08 && !shade ? mix(col, board, 0.5) : col);
      }
      if (t.stage >= AF.STAGE.MATURE && !ancient) { put(tx0 - 1, base, mid); put(tx0 + tw, base, dim); }
      if (ancient) { put(tx0 - 1, base, mid); put(tx0 + tw, base, dim); put(tx0 - 2, base, dim); put(tx0 + tw + 1, base, dim); }
      return true;
    },
    /* each crown: a chalk outline, broken here and there, round a scribbled fill */
    pixel(col, { x, y, tn, sr, pal, c }) {
      const board = c.th.chBoard, ins = c.inside;
      const lEdge = !ins(x - 1, y) || !ins(x, y - 1), rEdge = !ins(x + 1, y) || !ins(x, y + 1);
      const h = ih(x, y, sr & 0xffff);
      if ((lEdge || rEdge) && h > 0.07) return lEdge ? mix(board, mix(pal[4], CHALK, 0.15), 0.88) : mix(board, pal[3], 0.85);
      const small = c.h < 9;
      const dir = (sr >> 2) & 1 ? x + y : x - y + 64;
      const sp = tn >= 3 ? 3 : 4;
      const along = (sr >> 2) & 1 ? x - y : x + y, line = Math.floor((dir + (sr & 3)) / sp);
      // dashed strokes: each hatch line breaks off and starts again, like a hand scribbling
      const on = ((dir + (sr & 3)) % sp) === 0 && ih(line, Math.floor((along + line * 3) / 3), sr & 0xfff) > 0.3;
      if (small) return mix(board, pal[Math.max(1, tn)], 0.45);
      if (on && h > 0.15) return mix(board, pal[Math.max(1, tn)], tn >= 3 ? 0.9 : 0.7);
      if (h > 0.95) return mix(board, pal[3], 0.7);
      return mix(board, pal[Math.max(1, tn - 1)], 0.16 + 0.04 * tn);
    },
  },

  sky(env, g) { env.chKept = []; paintSky(env, g); wrapInForest(env); },
  /* the ground in chalk: the board with short side-of-the-chalk strokes, thicker toward you */
  groundPixel(c, x, y, env) {
    const th = env.theme, { H, hor, u } = env, p = (y - hor) / (H - hor), board = th.chBoard;
    const L = Math.max(3, Math.round(5 * u)), off = Math.floor(ih(y, 0, 801) * L), seg = Math.floor((x + off) / L);
    const dens = 0.16 + 0.3 * p + (fbm(x / (30 * u), y / (8 * u), 803) - 0.5) * 0.3;
    const g0 = hex(th.g0), g1 = hex(th.g1);
    if (ih(seg, y, 802) < dens && ih(x, y, 804) > 0.22) return mix(board, ih(seg, y, 805) < 0.5 ? g0 : g1, 0.42 + 0.25 * ih(seg, y, 806));
    return ih(x, y, 807) < 0.05 ? mix(board, g1, 0.2) : board;
  },
  backdrop(env, g) { backdrop(env, g); },
  ground(env, g) {
    if (!env.deep) return;
    const h = Math.min(env.H, env.deep.base + 3);
    env.chSnap = { d: g.getImageData(0, 0, env.W, h).data.slice(), h };
  },
  groundDetail(env, lg) { if (env.chSnap) chalkDeep(env, lg); },

  fx: {
    init(st, { env }) {
      env.flyers = [];  // the eagle is drawn big, in chalk, on the board instead (see paintSky)
      if (env.chEagleBox && env.staticBoxes && !env.staticBoxes.includes(env.chEagleBox)) env.staticBoxes.push(env.chEagleBox);
      if (env.chDone !== env.land) {
        env.chLight = env.theme.chKey === 'day' ? null : lightOf(env);
        chalkLand(env);
        keepInSight(env);
        if (env.theme.chFog) { mist(env, env.lg); mist(env, env.sky.getContext('2d')); }
        if (env.chLight) {
          lightPass(env, env.lg, 0, env.H);
          lightPass(env, env.sky.getContext('2d'), 0, env.H);
        }
        env.chFrame = buildFrame(env);
        // the still scene, to tell an animal's pixels from what lies under it
        const [, bg] = layer(env.W, env.H); bg.drawImage(env.sky, 0, 0); bg.drawImage(env.land, 0, 0);
        env.chBg = bg.getImageData(0, 0, env.W, env.H).data;
        env.chDone = env.land;
      }
    },
    front(g, env, t, st, layerKey) {
      if (layerKey !== 'sky') return;
      chalkVisitors(g, env);
      if (env.chBolt && env.theme.lightning) g.drawImage(env.chBolt, 0, 0);
      if (env.chFrame) g.drawImage(env.chFrame, 0, 0);
      dust(g, env, t);
    },
  },
});
})();
