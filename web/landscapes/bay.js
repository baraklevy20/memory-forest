/* A bay: the sea curving in from the right, in front of the forest, down to the bottom edge.
 *
 * Its shore runs from the left edge partway down the ground to the front, bowing out into the
 * land, so it is a line the eye follows from the bottom up into the trees. A strip of sand and
 * pebbles lines it; the forest stands on the land side. The surf washes up the sand and back
 * in a slow, even cycle, each wash brought in by a line of foam from further out.
 *
 * Like the river, its water is painted onto the ground before the trees (`bed`), so trees in
 * front of it stand over it; once they are in, whatever water and sand still shows is known
 * (`env.bay.vis`), and only that carries the surf.
 *
 * It lies on the right because the cabin sits front-left after a year.
 *
 * Depth `p` runs from the horizon (0) to the bottom edge (1). Inside, x is measured from the
 * right edge (`mx`, mirrored), so the shore `edge(p)` is the share of the width the water takes
 * from the right. For environments that float things on it: `edge`, and `center`/`halfWidth`
 * as on the river (real shares, from the left). */
(function () {
'use strict';
const AF = window.AnkiForest;
const { hex, mix, clamp, B4, per } = AF.u;
const WHITE = [255, 255, 255], BLACK = [0, 0, 0];
const { HORIZON, ROWS_TOP, GROUND_BOTTOM } = AF.GEOM;

// the bay starts at the right edge this deep, and reaches this far across at the front
const P0 = 0.3, REACH = 0.43;
// the shore: swelling out fast, then running straight down to the bottom edge, with a soft cove
const flatEdge = p => {
  if (p <= P0) return 0;
  const q = (p - P0) / (1 - P0);
  return REACH * (1 - Math.pow(1 - q, 1.9)) + 0.025 * Math.sin(q * 5.2) * q;
};
// the sand along the shore, as a share of the width: a sliver far off, wider near
const beachOf = p => 0.004 + 0.03 * clamp((p - P0) / (1 - P0), 0, 1);
const depth = (y, H) => (y / H - HORIZON) / (1 - HORIZON);
const lerp = (a, b, k) => a + (b - a) * k;
/* The shore on row y: where it is (`sx`, in pixels from the right edge), how wide its sand is (`bw`, pixels), the
 * depth `p` there, and `k`, pixels per share of the width. Up close (web/visit.js) the camera sees
 * the same shore, at the row of the whole forest's view it puts here. */
function shore(env, y) {
  const { W, H } = env, g = AF.visitGroundAt && AF.visitGroundAt(env, y), p = depth(y, H);
  const flat = { sx: W * flatEdge(p), bw: W * beachOf(p), p, k: W };
  if (!g) return flat;
  const q = clamp(depth(g.yFlat, H), 0, 1.2);
  // (the sand as wide as the camera sees it there: beachOf already narrows it with depth for
  // the whole forest's flat view, and up close the camera's own view narrows it again)
  const near = { sx: flatEdge(q) > 0 ? W - g.toX(1 - flatEdge(q)) : -1e4, bw: CLOSE_SAND * g.perW, p: q, k: g.perW };
  if (g.b >= 1) return near;
  return { sx: lerp(flat.sx, near.sx, g.b), bw: lerp(flat.bw, near.bw, g.b), p: lerp(flat.p, near.p, g.b), k: lerp(flat.k, near.k, g.b) };
}
let drawing = null;
const visiting = () => drawing && drawing.layout && drawing.layout.cam;
const rowOf = p => drawing.H * (HORIZON + p * (1 - HORIZON));
const edge = p => visiting() ? Math.max(0, shore(drawing, rowOf(p)).sx / drawing.W) : flatEdge(p);
const center = p => 1 - edge(p) / 2;
const halfWidth = p => edge(p) / 2;

// room kept between the sand and a tree, and for the deer or stag that grazes just to the right
// of its tree: they only graze in the front rows (at most GRAZER_ROWS from the front, visitors.js)
const TREE_GAP = 0.01, GRAZER_GAP = 0.045, GRAZER_ROWS = 6, POND_SIZE = 0.04;
// the furthest a tall-grass blade leans over to the right
const GRASS_LEAN = 10;
// how far from the water an animal's centre stays (pixels: sprites are never scaled)
const DRY_MARGIN = 9;
// the sea's tone: the sky gradient taken toward the water colour, deeper further out
const SEA_MIN = 62, WATER_MIX = 0.72, DEEPEN = 0.35, SHALLOW = 0.35;
// the surf: a wash every SWELL seconds, running up this share of the sand; the foam lines
// come in from this many sand-widths out
const SWELL = 4.6, RUN_UP = 0.75, OUT = 3.2;
const GLINTS = 22;
// the sand's width up close (web/visit.js), as a share of the width there: the front's
const CLOSE_SAND = 0.034;
// the lightness the night sea's own blue is lifted toward
const NIGHT_LUM = 100;
// the share of the sea's blue at the bay's far end, of what it is at the front
const FAR_SKY = 0.45;
const ICE = [226, 236, 244];
// how far (a share of a swell) one stretch of the shore runs ahead of another
const SWAY = 0.2;
// the aurora in the water, this bright of its own
const AURORA_DIM = 0.85;
// the stars in the water, this bright of their own
const STAR_DIM = 0.6;
// the light path: how much wider it gets toward you (pixels at the front, by u), and how
// often each of its glints is lit
const PATH_WIDE = 13, PATH_FILL = 0.7;
// how strongly the sky's shapes show in the water, and on every third row (a ripple) less
const REFLECT = 0.55, RIPPLE_GAP = 0.35;
// the sky folds into the bay: the horizon's row at its far end, the sky MIRROR of the way up
// at the bottom edge (as its colours always ran); the sky row seen at depth p
const MIRROR = 0.8;
const skyRowAt = (p, hor) => (1 - MIRROR * p) * (hor - 1);

const lum = c => c[0] * 0.3 + c[1] * 0.59 + c[2] * 0.11;
const dith = (x, y) => (B4[(y & 3) * 4 + (x & 3)] + 0.5) / 16;
const hash = (x, y) => { let h = (x * 374761393 + y * 668265263) | 0; h = (h ^ (h >>> 13)) * 1274126177; return ((h ^ (h >>> 16)) >>> 0) / 4294967296; };
const css = (c, a) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a.toFixed(3)})`;
/* the aurora's reflection: a canvas the size of the scene and its pixels, and the rows the
 * last painting reached [y0, y1) */
function auroraBuffer(W, H) {
  const c = document.createElement('canvas'); c.width = W; c.height = H;
  const g = c.getContext('2d'), img = g.createImageData(W, H);
  return { c, g, img, d: img.data, y0: 0, y1: 0 };
}
/* the curtains' columns `cc` mirrored into the water's shown pixels, each pixel blended over
 * what is there in the order the canvas painted them (source over), at alpha `ga` */
function mirrorCurtains(B, env, cc, ga) {
  const { W, H } = env, S = env.bay, wr = S.waterRow, vis = S.vis, d = B.d;
  const at = ys => ys < 0 ? H : ys >= env.hor ? -1 : wr[ys];
  if (B.y1 > B.y0) d.fill(0, B.y0 * W * 4, B.y1 * W * 4);
  let y0 = H, y1 = 0;
  env.curtains.forEach((a, i) => { const cols = cc.cols[i]; if (!cols) return;
    for (let x = 0; x < W; x++) {
      const { y0: hy, hh, col } = cols[x], s1 = Math.round(hh * 0.3);
      for (const [top, bot, c] of [[hy - 1, hy, col[0]], [hy - s1, hy - 1, col[1]]]) {
        const w0 = at(bot), w1 = Math.min(H - 1, at(top));
        if (w0 < 0 || w0 >= H || w1 < w0) continue;
        // (its colours as [r, g, b, alpha], as the canvas took them: whole levels, alpha to 3 places)
        const k = +c[3].toFixed(3) * ga, r = c[0] | 0, gr = c[1] | 0, bl = c[2] | 0;
        // (rippled: every third row left out, the rest each shifted as the water's sky is)
        for (let y = w0; y <= w1; y++) {
          if (y % 3 === 2) continue;
          const wx = x + (hash(y, 5) < 0.5 ? 0 : hash(y, 6) < 0.5 ? -1 : 1);
          if (wx < 0 || wx >= W || vis[y * W + wx] !== 1) continue;
          const j = (y * W + wx) * 4, da = d[j + 3] / 255, oa = k + da * (1 - k);
          if (!oa) continue;
          const q = da * (1 - k);
          d[j] = (r * k + d[j] * q) / oa; d[j + 1] = (gr * k + d[j + 1] * q) / oa; d[j + 2] = (bl * k + d[j + 2] * q) / oa;
          d[j + 3] = oa * 255;
          if (y < y0) y0 = y; if (y >= y1) y1 = y + 1;
        }
      }
    }
  });
  B.y0 = y0; B.y1 = Math.max(y0, y1);
  if (B.y1 > B.y0) B.g.putImageData(B.img, 0, 0, 0, B.y0, W, B.y1 - B.y0);
}
const dimOf = th => { const s = th.sky; return clamp(1.05 - lum(hex(s[s.length - 1])) / 255 * 1.25, 0, 0.8); };

AF.landscape('bay', {
  side: 'right', edge, center, halfWidth,
  prepare(env) { drawing = env; },

  // the rows are squeezed to the left of the sand, so the bay stays open at every depth
  placeX(it, env) {
    const bot = env.bot || GROUND_BOTTOM, top = HORIZON + ROWS_TOP;
    const p = depth(top + (bot - top) * clamp(Math.pow(it.depth, 1.1) + (it.jy || 0) * (it.rowGap || 0), 0, 1), 1);
    if (flatEdge(p) <= 0) return it.x;
    // (kept clear by a grown tree's size, whatever this one's stage: by its own, a tree
    // moved each time it grew a stage, some across to the other bank)
    const size = it.pond ? POND_SIZE : AF.STAGE_H[AF.STAGE.MATURE] * (0.82 + 0.18 * it.depth) * env.layout.zoom * 0.45 / 320;
    const a = clamp(flatEdge(p) + beachOf(p) * 0.6 + size + TREE_GAP + (it.pond || it.fromFront > GRAZER_ROWS ? 0 : GRAZER_GAP), 0, 0.9);
    return ((0.02 + 0.96 * it.x) * (1 - a) - 0.02) / 0.96;
  },

  // the animals along the front keep to the land: the stretch each wanders slides left of the
  // sand, or shrinks to fit there. A crater keeps off the water the same way.
  dryX(env, x, y, home, reach = 0) {
    const { W, u } = env, s = shore(env, y), lo = 4 * u, hi = Math.min(W - 4 * u, W - (s.sx + s.bw + DRY_MARGIN));
    const a = home - reach, b = home + reach;
    if (b <= hi) return x;
    if (hi - lo <= b - a) return lo + (x - a) / Math.max(1, b - a) * (hi - lo);
    return x - (b - hi);
  },

  wet(env, x0, x1, y) { return x1 > env.W - shore(env, y).sx - 2; },

  // tall grass only on the land, short of the sand by as far as a blade leans
  grassRows(env) {
    const { W, H } = env, y = Math.round(H * env.bot), s = shore(env, y);
    return [[0, Math.floor(Math.min(W - 1, W - Math.max(0, s.sx + s.bw) - GRASS_LEAN)), y, y + 1]];
  },

  // the sea and its sand, painted onto the ground before the deep forest and the trees
  bed(env, lg) {
    const { W, H } = env, th = env.theme, s = th.sky.map(hex), n = s.length, water = hex(th.water);
    const dim = dimOf(th), sink = mix(water, BLACK, 0.35), shade = c => mix(c, sink, dim);
    // the sea takes the high sky's blue, not the lake's pale reflection
    // (at night, lifted toward the horizon's glow, so it never sinks to a black hole)
    let sea = mix(mix(s[0], water, 0.35), BLACK, 0.12);
    // (its own blue made lighter, half of it, so a dark night's sea stays blue rather than slate grey)
    const tone = mix(water, s[n - 1], 0.5), tl = Math.max(1, lum(tone));
    const lift = mix(mix(tone, WHITE, 0.3), tone.map(v => Math.min(255, v * NIGHT_LUM / tl)), 0.5);
    if (lum(sea) < SEA_MIN) sea = mix(sea, lift, clamp((SEA_MIN - lum(sea)) / Math.max(1, lum(lift) - lum(sea)), 0, 0.8));
    const deep = mix(sea, mix(s[0], BLACK, 0.45), 0.5);
    // what stands out of the sky's gradient (the moon, the sun, a scenery's own painted sky)
    // lies in the water under itself, stretched down and broken by the ripples
    const SK = env.sky && env.sky.getContext('2d').getImageData(0, 0, W, env.hor).data, sEnd = env.hor - 1;
    // (the midday sun is left out: on a bright sea it showed as a grey smudge)
    const O = th.orb, highSun = O && O.kind === 'sun' && env.mood.time === 'day' ? [W * O.x, H * O.y, (O.r + (O.halo || 0) + 1) * env.u] : null;
    const mirror = (col, x, y, p) => {
      const ys = Math.round(skyRowAt(p, env.hor)); if (!SK || ys < 0 || ys > sEnd) return col;
      const sx = clamp(x + (hash(y, 5) < 0.5 ? 0 : hash(y, 6) < 0.5 ? -1 : 1), 0, W - 1), k = (ys * W + sx) * 4;
      if (highSun && Math.hypot(sx - highSun[0], ys - highSun[1]) < highSun[2]) return col;  // (its glitter is enough)
      const tt = Math.min(1, ys / sEnd) * (n - 1), i0 = Math.min(n - 2, Math.floor(tt));
      const base = (tt - i0) * 16 > B4[(ys % 4) * 4 + sx % 4] + 0.5 ? s[i0 + 1] : s[i0];
      const a = REFLECT * (y % 3 === 2 ? RIPPLE_GAP : 1) * (th.fog ? 0.4 : 1);
      return [0, 1, 2].map(c => clamp(col[c] + (SK[k + c] - base[c]) * a, 0, 255));
    };
    // (under snow, the sand is dusted with it)
    const sandBase = mix(shade(mix([224, 200, 150], hex(th.haze), 0.22)), hex(th.g0), th.snow || th.deepSnow ? 0.6 : 0), wetSand = mix(sandBase, mix(water, BLACK, 0.4), 0.3);
    const pebD = mix(sandBase, mix(hex(th.g1), BLACK, 0.3), 0.45), pebL = mix(sandBase, WHITE, 0.25);
    const img = lg.getImageData(0, 0, W, H), d = img.data, mask = new Uint8Array(W * H), bed = new Uint32Array(W * H);
    const rows = new Array(H).fill(null);
    for (let y = env.hor; y < H; y++) {
      const r = shore(env, y);
      if (r.sx <= 0) continue;  // (no sand where the bay has not begun: it showed as a strip up the right edge)
      rows[y] = r;
      const span = r.k * 0.12;  // how far out the shallows reach
      const f = (n - 1) - r.p * (n - 1) * 0.8, i = clamp(Math.floor(f) - 1, 0, n - 2), fr = f - Math.floor(f);
      const x1 = Math.min(W - 1, Math.ceil(r.sx + r.bw + 1));
      for (let x = 0; x <= x1; x++) {  // (mirrored: from the right edge)
        const rx = W - 1 - x, k = (y * W + rx) * 4, dx = r.sx - (x + 0.5);
        let col;
        if (dx > 0) {  // water: the sky in it, deeper further out, lighter over the shallows
          // (the far water holds more of the horizon's light: the sea's own blue less out there;
          // up close, web/visit.js, the water before you is near water, whatever row it is)
          col = mix(fr > dith(x, y) ? s[i + 1] : s[i], sea, WATER_MIX * (FAR_SKY + (1 - FAR_SKY) * clamp(Math.max((r.p - P0) / (1 - P0) * 1.6, r.k / W - 1), 0, 1)));
          col = mirror(col, rx, y, r.p);
          const out = clamp(dx / span, 0, 1);
          col = mix(col, deep, DEEPEN * (out > dith(x + 1, y) ? 1 : 0.55) * (0.4 + 0.6 * r.p));
          if (out < 0.35) col = mix(col, mix(sandBase, mix(sea, hex(th.g0), 0.4), 0.45), SHALLOW * (1 - out / 0.35) * (1 - dim));
          if (y % 3 === 1 && hash(x >> 2, y) < 0.12) col = mix(col, WHITE, 0.12 * (1 - dim));  // ripples
          // a frozen scene (the market's winter): ice, as on the lake and the ponds, in the hour's
          // ice blue, with short streaks of gloss along it
          if (th.frozen) { col = mix(col, mix(water, ICE, 0.35), 0.5); if (hash(x >> 3, y) < 0.06) col = mix(col, WHITE, 0.22); }
          mask[y * W + rx] = 1;
        } else {  // sand: wet near the water, pebbles scattered, dithered into the grass at the back
          const a = -dx / Math.max(1, r.bw);
          if (a > 1 && (a - 1) * 2 > dith(x, y)) continue;
          col = a < 0.3 ? wetSand : sandBase;
          const hh = hash(x, y);
          if (hh < 0.07) col = pebD; else if (hh < 0.12) col = pebL;
          mask[y * W + rx] = 2;
        }
        d[k] = col[0]; d[k + 1] = col[1]; d[k + 2] = col[2]; d[k + 3] = 255;
        bed[y * W + rx] = (d[k] << 16) | (d[k + 1] << 8) | d[k + 2];
      }
    }
    lg.putImageData(img, 0, 0);
    // where the dry land ends on each row, the sand left whole (a scenery's own floor stops there:
    // Synthwave's grid)
    env.landEnds = rows.map(r => r && r.sx > 0 ? Math.round(W - r.sx - r.bw) : W);
    env.bay = { dim, mask, bed, rows, foam: mix(WHITE, s[n - 1], 0.18 + dim * 0.3), wash: mix(mix(mix(sea, sandBase, 0.3), WHITE, 0.1), sink, dim * 0.4) };  // (the sea's own colour, thinned over the sand)
  },

  // once the trees are in: find the water and sand still showing
  post(env) {
    const S = env.bay; if (!S) return;
    const { W, H } = env, d = env.lg.getImageData(0, 0, W, H).data, vis = new Uint8Array(W * H);
    for (let i = 0; i < W * H; i++) if (S.mask[i] && ((d[i * 4] << 16) | (d[i * 4 + 1] << 8) | d[i * 4 + 2]) === S.bed[i]) vis[i] = S.mask[i];
    S.vis = vis;
    // the water row each sky row lies on, for what moves in the sky to show in the water too
    // (-1: none, beyond the far end; H: past the bottom edge)
    const hor = env.hor, wr = new Int16Array(hor).fill(-1);
    let near = hor;
    for (let y = hor; y < H; y++) {
      const r = S.rows[y]; if (!r || r.sx <= 0) continue;
      const ys = Math.round(skyRowAt(r.p, hor));
      if (ys >= 0 && ys < hor && wr[ys] < 0) wr[ys] = y;
      if (ys >= 0) near = Math.min(near, ys);
    }
    for (let ys = hor - 2; ys >= 0; ys--) if (wr[ys] < 0 && wr[ys + 1] >= 0) wr[ys] = ys < near ? H : wr[ys + 1];
    S.waterRow = wr;
    const th = env.theme;
    S.glint = th.orb && th.orb.kind === 'moon' ? [232, 238, 252] : [255, 244, 214];
  },

  // the surf: foam lines coming in, and each wash running up the sand and sliding back
  frame(g, env, t) {
    drawing = env;
    const S = env.bay; if (!S || !S.vis || env.theme.frozen) return;
    const { W, H, u } = env, still = env.still, T = per(SWELL), ph = still ? 0.3 : (t / T) % 1;
    const fa = 1 - S.dim * 0.45, vis = S.vis;
    // runs of the shown pixels between x0 and x1 (mirrored) on row y
    const run = (m0, m1, y) => {
      const x0 = Math.max(0, W - 1 - Math.round(m1)), x1 = Math.min(W - 1, W - 1 - Math.round(m0));
      let a = -1;
      for (let x = x0; x <= x1 + 1; x++) {
        const on = x <= x1 && vis[y * W + x];
        if (on && a < 0) a = x; else if (!on && a >= 0) { g.fillRect(a, y, x - a, 1); a = -1; }
      }
    };
    for (let y = env.hor; y < H; y++) {
      const r = S.rows[y]; if (!r || r.sx <= 0) continue;
      const prev = S.rows[y - 1] || r, slope = Math.max(1, Math.abs(r.sx - prev.sx)), bw = Math.max(2, r.bw);
      // the wash: up the sand and back, smoothly, cresting as each foam line arrives; a touch
      // later further down the shore, so it rolls along it
      // (and in stretches: each part of the shore a little ahead of or behind the next, so the
      // foam lines come in as separate crests, not one line down the whole shore)
      const lag = (y - env.hor) / (H - env.hor) * 0.18 + SWAY * (0.65 * Math.sin(y * 0.13) + 0.35 * Math.sin(y * 0.051 + 1.7)), w = 0.5 + 0.5 * Math.cos((ph - lag) * Math.PI * 2);
      const up = r.sx + bw * RUN_UP * w * w;
      g.fillStyle = css(S.wash, 0.8 * fa); run(r.sx - 1, up - 1, y);
      // its frothy lip, broken up a little
      if (hash(y, 3) < 0.85) { g.fillStyle = css(S.foam, (0.55 + 0.35 * w) * fa); run(up - slope, up, y); }
      // a wet sheen it leaves on the sand as it slides back
      if (!still && w < 0.6) { g.fillStyle = css(S.wash, 0.25 * fa * (1 - w / 0.6)); run(up, r.sx + bw * RUN_UP * 0.9, y); }
      // two foam lines coming in from out on the bay, fading in, then into the wash
      for (let k = 0; k < 2; k++) {
        const q = (ph - lag + k * 0.5 + 1) % 1, o = (1 - q) * bw * OUT, x = r.sx - o;
        const a = Math.sin(Math.PI * q) * 0.5 * fa * (0.5 + 0.5 * r.p);
        if (a < 0.04 || hash(y >> 2, k + Math.floor((ph + k * 0.5) * 2)) < 0.3) continue;  // broken, as surf is
        g.fillStyle = css(S.foam, a); run(x - slope, x, y);
      }
    }
    // the stars in the water, under their own places in the sky, twinkling with them, dimmer
    const stars = env.fx && env.fx.stars;
    if (stars && stars.length && S.waterRow && !env.theme.fog) {
      const C = env.fx.C.star;
      for (const s of stars) {
        const y = S.waterRow[s.y]; if (y < 0 || y >= H) continue;
        const x = s.x + (hash(y, 5) < 0.5 ? 0 : hash(y, 6) < 0.5 ? -1 : 1);
        if (x < 0 || x >= W || vis[y * W + x] !== 1) continue;
        g.fillStyle = `rgba(${C},${(STAR_DIM * fa * (0.35 + 0.65 * Math.abs(Math.sin(t * AF.u.cyc(s.sp) + s.ph)))).toFixed(3)})`;
        g.fillRect(x, y, 1, 1);
      }
    }
    // the aurora's curtains in the water (web/envs/aurora.js keeps each frame's columns for a
    // water to mirror): the hem and the lowest of the curtain, a little dimmer, upside down.
    // Painted into a pixel buffer of its own and laid on in one copy: as canvas pixels it was
    // thousands of fills a frame. Painted again only for a new moment (a still forest drawn again keeps it).
    const cc = env.curtains && env.curtainCols;
    if (cc && cc.t === t && S.waterRow) {
      const B = S.aurora || (S.aurora = auroraBuffer(W, H)), ga = AURORA_DIM * fa;
      if (B.t !== t || B.ga !== ga) { B.t = t; B.ga = ga; mirrorCurtains(B, env, cc, ga); }  // (the columns are the moment's)
      if (B.y1 > B.y0) g.drawImage(B.c, 0, B.y0, W, B.y1 - B.y0, 0, B.y0, W, B.y1 - B.y0);
    }
    if (still) return;
    // the sun or moon on the water below it: a low sun (dawn, golden hour, dusk) or the moon
    // lays a path of short glints that widens toward you, thickest down its middle; a high
    // sun only scatters a few
    const o = env.theme.orb, hour = env.mood.time;
    if (o) {
      const low = o.kind === 'moon' || hour === 'dawn' || hour === 'golden_hour' || hour === 'dusk';
      const ox = W * o.x, G = AF.u.rng(Math.floor(t * 2) + 7);
      const c = o.kind === 'moon' ? S.glint : mix(hex(o.glow || o.c), WHITE, 0.3);
      g.fillStyle = css(S.glint, 0.5 * fa);
      for (let y = env.hor + 2; y < H; y++) {
        const r = S.rows[y]; if (!r || r.sx <= 0) continue;
        if (!low) {
          const spread = (3 + r.p * 16) * u;
          if (G() >= 0.5) continue;
          const x = Math.round(ox - spread + G() * spread * 2), len = G() < 0.3 ? 2 : 1;
          for (let i = x; i < x + len; i++) if (i >= 0 && i < W && vis[y * W + i] === 1) g.fillRect(i, y, 1, 1);
          continue;
        }
        const hw = (1.5 + r.p * PATH_WIDE) * u, m = 1 + Math.round(r.p * 2);
        for (let k = 0; k < m; k++) {
          if (G() > PATH_FILL) continue;
          const q = G() + G() - 1, x = Math.round(ox + q * hw), len = 1 + (G() < 0.25 + r.p * 0.35 ? 1 : 0) + (r.p > 0.7 && G() < 0.3 ? 1 : 0);
          g.fillStyle = css(c, (0.8 - Math.abs(q) * 0.45) * fa * (env.theme.fog ? 0.45 : 1));  // (muted in fog)
          for (let i = x; i < x + len; i++) if (i >= 0 && i < W && vis[y * W + i] === 1) g.fillRect(i, y, 1, 1);
        }
      }
    }
    // a few slow glints out on the water
    g.fillStyle = css(S.glint, 0.5 * fa);
    for (let k = 0; k < GLINTS; k++) {
      const y = Math.round(env.hor + (0.25 + 0.75 * hash(k, 7)) * (H - env.hor)), r = S.rows[y];
      if (!r || r.sx < 6 * u) continue;
      const x = Math.round(hash(k, 9) * (r.sx - r.bw * 2)), b = Math.sin(t * per(3.1 + hash(k, 5) * 2) ** -1 * Math.PI * 2 + k * 2.3);
      const rx = W - 1 - x;
      if (b > 0.75 && x >= 0 && vis[y * W + rx] === 1) g.fillRect(rx, y, 1 + (r.p > 0.7 ? 1 : 0), 1);
    }
  },
});
})();
