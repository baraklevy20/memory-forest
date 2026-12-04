/* Memory Forest — the first ten milestone animals and the cabin as 1.7 placed and moved them: while the
 * 1.8 animals are held back (milestones.py ANIMALS_RELEASED; the page has no `moreVisitors`), web/visitors.js
 * hands its work here, so the forest looks as it did in 1.7. Kept as 1.7 shipped it (git 22d8d3b), but that
 * it gives its three steps to AF.visitors17 rather than to AF; drop it once the 1.8 animals are released. */
(function () {
'use strict';
const AF = window.AnkiForest;
const { rng, hex, mix, rgb } = AF.u;
const { MATURE, OLD, ANCIENT } = AF.STAGE;
const { GROUND_BOTTOM } = AF.GEOM;

const VISITORS = {
  rabbit: { pal: { b: '#b9a38a', d: '#7a6450', e: '#2a2018', l: '#f1ebe2' }, frames: [
    ['..d.d...', '..d.d...', '..b.b...', '.bbbb...', 'bebbbbb.', '.blllbbl', '..d..d..'],
    ['...d.d..', '..d.d...', '..b.b...', '.bbbb...', 'bebbbbb.', '.blllbbl', '..d..d..']] },
  deer: { pal: { b: '#9a653f', d: '#5a3a26', l: '#c9a07a', w: '#f4ede4' }, frames: [
    ['.......d.d.', '........d..', '.......bbb.', '.......bbbl', 'lbbbbbbbb..', '.bbbbbbbb..', '.d.d..d.d..', '.d.d..d.d..'],
    ['...........', '...........', '...........', '.......d.d.', 'wbbbbbbbd..', '.bbbbbbbbb.', '.d.d..d.bbl', '.d.d..d.d..']] },
  stag: { pal: { b: '#8a5a38', d: '#4e3220', l: '#c9a07a', w: '#f4ede4' }, frames: [
    ['......d...d', '......dd.dd', '.......ddd.', '.......bbb.', '.......bbbl', 'lbbbbbbbb..', '.bbbbbbbb..', '.d.d..d.d..', '.d.d..d.d..'],
    ['...........', '...........', '...........', '...........', '......d.d.d', 'wbbbbbbbdd.', '.bbbbbbbbb.', '.d.d..d.bbl', '.d.d..d.d..']] },
  fox: { pal: { o: '#d9772e', w: '#f3ece2', d: '#3a2418', e: '#1a1008' }, frames: [
    ['........o.o', '........ooo', '........oeow', 'ww.oooooooo', '.wooooooo..', '..d.d..d.d.'],
    ['........o.o', '........ooo', '........oeow', '.w.oooooooo', 'w.ooooooo..', '..d.d..d.d.']] },
  // (the animals perched or sitting in the forest are painted once, into the land: one frame)
  // its eyes are orange, not yellow: yellow on a tree means forgetting
  owl: { pal: { b: '#8a7458', d: '#3e3226', y: '#e8703a', l: '#d8c8a8' }, frames: [
    ['d...d', 'bbbbb', 'bybyb', 'bbdbb', 'blllb', 'blllb', '.b.b.']] },
  heron: { pal: { g: '#9aa4ae', e: '#1a1a1a', d: '#e0a33a', w: '#e6eaee', k: '#4a4f55' }, frames: [
    ['..gg....', '.gegddd.', '..g.....', '..g.....', '.ggg....', 'gggww...', '.gggw...', '..ggg...', '...k....', '...k....', '..kk....']] },
  // sitting up at the foot of its tree with an acorn in its paws, 6 px like the fox; red-brown,
  // its tail curled behind it below the ears, so nothing reads as a yellowing crown
  squirrel: { pal: { r: '#8a3e1c', R: '#6a2c12', t: '#a04a22', T: '#70301a', l: '#e2bf94', e: '#140a04', d: '#3e1a0a', a: '#9a6a36', c: '#4e3016' }, frames: [
    ['.tt..d.d', 'tTTt.rrr', 'tTt.Rrer', '.tTRrrlc', '..tRrrla', '...d.dd.']] },
  // walking with its nose to the ground
  bear: { pal: { b: '#5a3e2c', h: '#7a5a40', d: '#3a271a', e: '#0c0604', l: '#c4a47c', n: '#120a06' }, frames: [
    ['....hhhhhhh......', '..hhbbbbbbbbh....', '.hbbbbbbbbbbbbd.d', '.bbbbbbbbbbbbbddd', '.bbbbbbbbbbbbbbeb', '.bbbbbbbbbbb.bbll', '..bbb..bbb....bln', '..ddd..ddd.......'],
    ['....hhhhhhh......', '..hhbbbbbbbbh....', '.hbbbbbbbbbbbbd.d', '.bbbbbbbbbbbbbddd', '.bbbbbbbbbbbbbbeb', '.bbbbbbbbbbb.bbll', '...bbb..bbb...bln', '...ddd..ddd......']] },
  // gliding, and with its wings raised: d dark wings, b body, h its white head and tail, y beak
  eagle: { flies: true, pal: { d: '#2a2018', b: '#4e3c2c', h: '#f4ede4', y: '#e8b030' }, frames: [
    ['......hh.....', 'dd...bbhy....', '.dddbbbbbbdd.', '...ddbbbbdd..', '......hh.....'],
    ['d..........d.', '.dd..hh...dd.', '...dbbhy.d...', '....bbbbbb...', '......hh.....']] },
  cabin: { pal: { c: '#6e6a70', r: '#7a3a2e', R: '#5a2a22', w: '#9a7250', W: '#7a5a3e', o: '#3e2a1c', n: '#2e3a4a' }, frames: [
    ['......cc....', '......cc....', '...rrrrrrr..', '..rrrrrrrrR.', '.rrrrrrrrrRR', 'RRRRRRRRRRRR', '.wWwWwWwWwW.', '.woowWwnnwW.', '.woowWwnnwW.', '.woowWwWwWw.']] }
};
/* An environment may give an animal (or the cabin) a sprite of its own (`visitorSprites`, by key:
 * { pal, frames, facesLeft, hop }), e.g. a sea creature in its place under water; the rest are the
 * engine's. The calendar asks here too, so the animal on its day is the one in the scene. */
const spriteOf = (env, key) => { const own = AF.envOf(env).visitorSprites; return (own && own[key]) || VISITORS[key]; };
const facesLeft = (spr, key) => spr.facesLeft != null ? !!spr.facesLeft : !!FACES_LEFT[key];
const FRONT_SLOTS = [0.9, 0.22, 0.75, 0.38, 0.6];
// seconds: each animal at the front moves on every ROAM_EVERY (plus a little more per
// animal, and offset by ROAM_OFFSET each, so they never set off together), walking there at
// WALK_SPEED pixels a second (of env.u, so the same pace at any size), its legs changing with
// the ground covered: a step every STRIDE of its own length, never with a clock, so its feet
// never slide (a short way is a short walk, not a long one on the spot)
const ROAM_EVERY = 150, ROAM_STAGGER = 41, ROAM_OFFSET = 37, WALK_SPEED = 7, STRIDE = 0.25;
// how far either side of its spot an animal wanders, as a share of the width
const ROAM_REACH = 0.045;
// a resting animal shows its second frame (a glance, a nibble) while a slow wave is above this
const IDLE_GLANCE = 0.93;
// a rabbit hops rather than walks: a hop every RABBIT_HOP_LEN pixels (of env.u), RABBIT_HOP_PX high
const RABBIT_HOP_LEN = 6, RABBIT_HOP_PX = 3;
// the animals stand this far below the front row (of the height), never off the canvas
const VISITOR_DROP = 0.025, VISITOR_LOWEST = 0.995;
const CABIN_X = 0.05, CABIN_SMOKE_PUFFS = 4;
// the owl's eyes catching the light at night (warm, never yellow)
const OWL_NIGHT_EYES = '#ffa070';
// a pond this near the front (within FRONT_TALLEST pixels above the animals' feet) is in
// their way; they and the cabin keep FRONT_CLEAR pixels off its water
const FRONT_TALLEST = 11, FRONT_CLEAR = 1;
// a flying animal circles SKY_X, SKY_Y (of the width and height), SKY_RX and SKY_RY across,
// SKY_TURN radians a second, raising its wings one beat in SKY_FLAP_EVERY (SKY_FLAP_FPS a second)
const SKY_X = 0.66, SKY_Y = 0.16, SKY_RX = 0.09, SKY_RY = 0.04, SKY_TURN = 0.35, SKY_FLAP_FPS = 2.5, SKY_FLAP_EVERY = 5;
const FACES_LEFT = { rabbit: true };  // which way each sprite is drawn looking

/* A sprite is painted pixel by pixel once, onto a canvas of its own, and copied from there:
 * painted straight onto the forest every frame, the animals were most of a frame's canvas
 * calls. Kept for each frame of a sprite (its rows), by which way it faces and the colours
 * its letters came out in (a tint, the haze, a lit window). */
const SPRITES = new WeakMap();  // rows -> { chars, w, made: Map(key -> canvas) }
const SPRITE_KEEP = 32;  // ways one frame is kept painted at once; more (a scene swapped many times) starts over
function paintSprite(g, rows, x0, y0, pal, colorOf, flip = false) {
  let s = SPRITES.get(rows);
  if (!s) SPRITES.set(rows, s = { chars: [...new Set(rows.join('').replace(/\./g, ''))], w: Math.max(...rows.map(r => r.length)), made: new Map() });
  const cols = s.chars.map(ch => colorOf(pal[ch] || '#000000', ch)), key = (flip ? 'f' : '') + cols.join('|');
  let c = s.made.get(key);
  if (!c) {
    if (s.made.size >= SPRITE_KEEP) s.made.clear();
    c = document.createElement('canvas'); c.width = s.w; c.height = rows.length;
    const sg = c.getContext('2d'), colOf = new Map(s.chars.map((ch, i) => [ch, cols[i]]));
    let style = null;
    rows.forEach((row, yy) => {
      for (let xx = 0; xx < row.length; xx++) {
        const ch = row[xx]; if (ch === '.') continue;
        const col = colOf.get(ch);
        if (col !== style) sg.fillStyle = style = col;
        sg.fillRect(flip ? row.length - 1 - xx : xx, yy, 1, 1);
      }
    });
    s.made.set(key, c);
  }
  g.drawImage(c, x0, y0);
}
/* the line the animals at the front and the cabin stand on */
const frontY = env => Math.round(env.visitorY || env.H * Math.min(VISITOR_LOWEST, (env.bot || GROUND_BOTTOM) + VISITOR_DROP));
/* A new arrangement every day, the same all day: the date mixed into the forest's seed. */
const daySeed = env => ((env.data.forestSeed || 3) ^ Math.imul((env.data.dayNumber || 0) + 1, 2654435761)) >>> 0;
function visitorColor(env, hz) {
  const th = env.theme, tint = th.tint ? hex(th.tint) : null, haze = hex(th.haze);
  // worked out once a scene for each colour and haze: the animals are drawn every frame
  const seen = env.visitorColors || (env.visitorColors = new Map());
  return col => {
    if (env.visitorTint) return env.visitorTint;
    const key = hz + '|' + col;
    let out = seen.get(key);
    if (out === undefined) {
      let c = hex(col); if (tint) c = mix(c, tint, th.tintAmt); if (hz) c = mix(c, haze, hz * th.hzStep * 4);
      seen.set(key, out = rgb(c));
    }
    return out;
  };
}

/* An environment may keep stretches of the scene clear of animals and the cabin
 * (`keepClear`: [from, to] pairs, as shares of the width), e.g. where something of its own
 * stands in front of everything. In pixels here. */
const clearSpans = env => (AF.envOf(env).keepClear || []).map(([a, b]) => [a * env.W, b * env.W]);
const inClear = (env, x0, x1) => clearSpans(env).some(([a, b]) => x1 > a && x0 < b);

// which tree (or pond) each animal living in the forest took in the whole forest's view, by
// forest: zoomed in (web/visit.js) it stays there, rather than choosing again among the trees
// in sight
const hostsOf = new WeakMap();
const hostId = it => it.pond ? 'pond' + it.group : 'tree' + it.index;

/* Which tree (or pond) each animal living in the forest takes, of `trees` in sight: the
 * same all day. */
function chooseHosts(env, keys, trees, open) {
  const inForest = {};
  const R = rng(daySeed(env)), any = pool => pool[Math.floor(R() * pool.length)];
  // the owl perches on one of the oldest trees, the heron wades at one of the ponds
  const old = trees.filter(p => p.it.stage === ANCIENT), older = old.length ? old : trees.filter(p => p.it.stage === OLD);
  if (keys.includes('owl') && older.length) inForest.owl = { host: any(older) };
  const ponds = env.placed.filter(p => p.it.pond && p.it.first && open(p));
  if (keys.includes('heron') && ponds.length) inForest.heron = { host: any(ponds) };
  // the squirrels sit at the foot of a grown tree the owl hasn't taken
  const grown = trees.filter(p => p.it.stage >= MATURE && (!inForest.owl || p !== inForest.owl.host));
  if (keys.includes('squirrel') && grown.length) inForest.squirrel = { host: any(grown) };
  const band = (lo, hi) => trees.filter(p => p.it.fromFront >= lo && p.it.fromFront <= hi);
  for (const [key, lo, hi] of [['deer', 2, 4], ['stag', 4, 6]]) {
    if (!keys.includes(key)) continue;
    // never on a tree another animal already took
    const taken = new Set(Object.values(inForest).map(s => s.host));
    const free = list => list.filter(p => !taken.has(p));
    const pool = free(band(lo, hi)).length ? free(band(lo, hi)) : free(band(0, 2));
    if (pool.length) inForest[key] = { host: any(pool), graze: true };
  }
  return inForest;
}

/* animals that live inside the forest are drawn into the land at the right depth */
const placeVisitors = function (env) {
  const list = env.data.visitors || [], keys = list.map(v => v.key);
  // no animal's tree (nor pond) stands in a stretch the environment keeps clear
  const open = p => !inClear(env, p.x - 6, p.x + 10);
  const trees = env.placed.filter(p => !p.it.pond && open(p));
  let inForest = {};
  const front = [], chosen = hostsOf.get(env.data);
  if (env.layout.cam && chosen) {
    // zoomed in: each on the tree it took, if that is in sight (and gone with it otherwise)
    for (const [key, spot] of Object.entries(chosen)) {
      const host = env.placed.find(p => (p.it.pond ? p.it.first : true) && hostId(p.it) === spot.id);
      inForest[key] = host ? { host, graze: spot.graze } : null;
    }
  }
  else inForest = chooseHosts(env, keys, trees, open);
  if (!env.layout.cam) hostsOf.set(env.data, Object.fromEntries(Object.entries(inForest).map(([k, s]) => [k, { id: hostId(s.host.it), graze: s.graze }])));
  // the rest stand at the front, but the cabin (which has its own corner) and those that fly
  for (const v of list) if (!(v.key in inForest) && v.key !== 'cabin' && !(VISITORS[v.key] || {}).flies) front.push(v);
  for (const k of Object.keys(inForest)) if (!inForest[k]) delete inForest[k];
  env.inForest = inForest; env.frontVisitors = front; env.flyers = list.filter(v => (VISITORS[v.key] || {}).flies); env.staticBoxes = [];
  const byHost = new Map();
  for (const [key, spot] of Object.entries(inForest)) byHost.set(spot.host, (byHost.get(spot.host) || []).concat([key]));
  env.afterItem = (lg, p) => {
    const keysHere = byHost.get(p); if (!keysHere) return;
    for (const key of keysHere) {
      const spr = spriteOf(env, key), v = list.find(x => x.key === key), frame = spr.frames[inForest[key].graze ? 1 : 0] || spr.frames[0];
      let x0, y0;
      if (key === 'owl') { const h = AF.STAGE_H[p.it.stage] * env.u * p.s; x0 = Math.round(p.x - 2); y0 = Math.round(p.y - h - frame.length + 3); }
      else if (key === 'squirrel') { x0 = Math.round(p.x) + (AF.trunkRight ? AF.trunkRight(p, env) : 1); y0 = Math.round(p.y - frame.length + 1); }  // on the roots, just right of the trunk
      else if (key === 'heron') { const b = AF.pondBox(env, p); x0 = Math.round(b.cx + b.w * 0.2); y0 = Math.round(b.cy - frame.length + 1); }
      else { x0 = Math.round(p.x + 4); y0 = Math.round(p.y - frame.length + 1); }
      // up close (a visit) it is as much bigger as its tree, standing where its feet are
      const k = AF.visitK(p), fy = y0 + frame.length;
      AF.scaledAt(lg, k, x0, fy, () => {
        paintSprite(lg, frame, x0, y0, spr.pal, visitorColor(env, p.hz));
        if (key === 'owl' && spr === VISITORS.owl && env.mood.time === 'night') { lg.fillStyle = OWL_NIGHT_EYES; lg.fillRect(x0 + 1, y0 + 2, 1, 1); lg.fillRect(x0 + 3, y0 + 2, 1, 1); }
        // (dressed too, where the environment asks for it: `dressInForest`; painted once, so still)
        const spec = AF.envOf(env);
        if (spec.dressVisitor && spec.dressInForest) spec.dressVisitor(lg, env, { key, rows: frame, x0, y0, flip: false, facesLeft: facesLeft(spr, key), color: visitorColor(env, p.hz), still: true, hz: p.hz });
      });
      env.staticBoxes.push({ v, x0, y0: fy - frame.length * k, x1: x0 + frame[0].length * k, y1: fy });
    }
  };
};

/* the eagle circles high over the forest, behind the trees */
const drawFlyers = function (g, env, t) {
  const { W, H } = env, color = visitorColor(env, 0);
  env.skyBoxes = [];
  (env.flyers || []).forEach(v => {
    const spr = spriteOf(env, v.key), a = env.still ? 1 : t * AF.u.cyc(SKY_TURN);
    const cx = Math.round(W * SKY_X + Math.cos(a) * W * SKY_RX), cy = Math.round(H * SKY_Y + Math.sin(a) * H * SKY_RY);
    const frame = spr.frames[!env.still && Math.floor(t * SKY_FLAP_FPS) % SKY_FLAP_EVERY === 0 ? 1 : 0];
    const x0 = cx - Math.floor(frame[0].length / 2), y0 = cy - Math.floor(frame.length / 2);
    paintSprite(g, frame, x0, y0, spr.pal, color, Math.sin(a) > 0);  // it faces the way it circles
    env.skyBoxes.push({ v, x0: x0 - 1, y0: y0 - 1, x1: x0 + frame[0].length + 1, y1: y0 + frame.length + 1 });
  });
};

/* The ponds that reach the front, and where the cabin stands: in its corner, or the other
 * one if a pond is there. Worked out on the first frame, once the land (an island's edge)
 * has said where the front is. */
function frontWay(env, baseY) {
  if (env.frontWay) return env.frontWay;
  const cw = VISITORS.cabin.frames[0][0].length, ch = VISITORS.cabin.frames[0].length;
  const ponds = env.placed.filter(p => p.it.pond && p.it.first).map(p => AF.pondBox(env, p)).filter(b => b.y1 > baseY - FRONT_TALLEST);
  const pondAt = x0 => ponds.some(b => x0 + cw + FRONT_CLEAR > b.x0 && x0 - FRONT_CLEAR < b.x1 && baseY > b.y0 && baseY - ch < b.y1);
  // (and off a landscape's water across the front)
  const land = AF.landOf(env), wetAt = x0 => !!(land.wet && land.wet(env, x0 - FRONT_CLEAR, x0 + cw + FRONT_CLEAR, baseY));
  const takenAt = x0 => pondAt(x0) || inClear(env, x0, x0 + cw) || wetAt(x0);
  const left = Math.round(env.W * CABIN_X), right = env.W - left - cw;
  let cabinX = takenAt(left) && !takenAt(right) ? right : left;
  // both corners taken (a clearing on the left, water on the right): the nearest free spot inward
  // from the left, never on the water
  if (takenAt(cabinX)) for (let x = left; x <= right; x++) if (!takenAt(x)) { cabinX = x; break; }
  return (env.frontWay = { ponds, cabinX });
}

/* the rest stand at the edge of the forest; the cabin sits front-left after a year (or front-right) */
const drawVisitors = function (g, env, t) {
  const list = env.frontVisitors || [], color = visitorColor(env, 0);
  env.visitorBoxes = (env.staticBoxes || []).concat(env.skyBoxes || []);
  const baseY = frontY(env), way = frontWay(env, baseY);
  const cabin = (env.data.visitors || []).find(v => v.key === 'cabin');
  if (cabin) {
    const spr = spriteOf(env, 'cabin'), frame = spr.frames[0], fw = frame[0].length, lit = env.mood.time === 'night' || env.mood.time === 'dusk';
    // up close (a visit) it stands where the camera sees its spot, as much bigger as things there
    const at = AF.visitProject(env, way.cabinX + fw / 2, baseY);
    if (at) {
      const k = AF.visitK(null, at.k), x0 = Math.round(at.x - fw / 2), fy = Math.round(at.y), y0 = fy - frame.length;
      AF.scaledAt(g, k, at.x, fy, () => {
        paintSprite(g, frame, x0, y0, spr.pal, (col, ch) => ch === 'n' && lit ? '#ffd27a' : color(col));
        if (lit) { g.fillStyle = 'rgba(255,210,122,.18)'; g.fillRect(x0 + 6, y0 + 6, 4, 4); }
        // (an environment may send up something else from the chimney: bubbles under water)
        else if (AF.envOf(env).cabinSmoke) AF.envOf(env).cabinSmoke(g, env, { x0, y0, t });
        else if (!env.theme.rain) for (let s = 0; s < CABIN_SMOKE_PUFFS; s++) { const q = ((AF.LOOP ? t / AF.u.per(4) : t * 0.25) + s / CABIN_SMOKE_PUFFS) % 1, sx = x0 + 6 + Math.round(Math.sin(q * 6 + s) * 1.5 + q * 4), sy = y0 - Math.round(q * 12); g.fillStyle = `rgba(220,220,225,${0.55 * (1 - q)})`; g.fillRect(sx, sy, q > 0.5 ? 2 : 1, 1); }
      });
      env.visitorBoxes.push({ v: cabin, x0: Math.round(at.x - fw * k / 2), y0: fy - frame.length * k, x1: Math.round(at.x + fw * k / 2), y1: fy });
    }
  }
  // Each animal has its own stretch of the front, shuffled daily. Every few minutes it
  // wanders to a new spot in that stretch, then stays there a while.
  const slots = FRONT_SLOTS.slice(), SR = rng(daySeed(env) ^ 0x51ed);
  for (let i = slots.length - 1; i > 0; i--) { const j = Math.floor(SR() * (i + 1)); [slots[i], slots[j]] = [slots[j], slots[i]]; }
  list.forEach((v, i) => {
    const spr = spriteOf(env, v.key); if (!spr || i >= slots.length) return;
    const W = env.W, roam = W * ROAM_REACH, period = ROAM_EVERY + i * ROAM_STAGGER, k = Math.floor((t + i * ROAM_OFFSET) / period), ph = (t + i * ROAM_OFFSET) - k * period;
    // a landscape with water across the front keeps each animal to its own bank
    const home = W * slots[i], land = AF.landOf(env);
    // ...and off any pond at the front, and the cabin: stepped aside to its nearer edge
    const half = spr.frames[0][0].length / 2 + FRONT_CLEAR, lo = half, hi = W - half, cabinW = VISITORS.cabin.frames[0][0].length;
    const blocks = way.ponds.map(b => [b.x0 - half, b.x1 + half]);
    if (cabin) blocks.push([way.cabinX - half, way.cabinX + cabinW + half]);
    for (const [a, b] of clearSpans(env)) blocks.push([a - half, b + half]);
    const blocked = x => blocks.some(([a, b]) => x > a && x < b) || (land.wet && land.wet(env, x - half, x + half, baseY));
    const aside = x => {
      const hit = blocks.find(([a, b]) => x > a && x < b); if (!hit) return x;
      const ok = [hit[0], hit[1]].filter(c => c >= lo && c <= hi && !blocked(c)).sort((a, b) => Math.abs(a - x) - Math.abs(b - x));
      return ok.length ? ok[0] : x;
    };
    const spot = n => { const s = home + (rng((daySeed(env) + n * 7919 + i * 104729) >>> 0)() - 0.5) * 2 * roam; return aside(land.dryX ? land.dryX(env, s, baseY, home, roam) : s); };
    // (two spots the same, or all but, and it stays put rather than walking on the spot)
    const from = spot(k - 1), to = spot(k), dist = Math.abs(to - from), walk = dist / (WALK_SPEED * env.u);
    // eslint-disable-next-line prefer-const -- (the year's recap's walk-in sets it, below)
    let moving = !env.still && !AF.LOOP && ph < walk && dist >= 1, q = moving ? ph / walk : 1;
    let x = from + (to - from) * q, gone = dist * q, dir = to >= from ? 1 : -1;
    // (the year's recap: an animal of that year walking in from the scene's edge, web/recap.js)
    const walking = AF.recapWalk && AF.recapWalk(env, v, x, t);
    if (walking && walking.hide) return;
    if (walking) { x = walking.x; gone = walking.gone; dir = walking.dir; moving = true; }
    const stride = Math.max(1, spr.frames[0][0].length * STRIDE);
    let frame = spr.frames[moving ? Math.floor(gone / stride) % spr.frames.length : (Math.sin(t * AF.u.cyc(0.7) + i * 2.1) > IDLE_GLANCE ? spr.frames.length - 1 : 0)], dy = 0;
    // a rabbit hops rather than walks: each hop a fixed length of ground, the last one shorter
    if (v.key === 'rabbit' && spr.hop !== false) { frame = spr.frames[0]; if (moving) dy = -Math.round(Math.abs(Math.sin(gone / (RABBIT_HOP_LEN * env.u) * Math.PI)) * RABBIT_HOP_PX); }
    const flip = facesLeft(spr, v.key) ? dir > 0 : dir < 0;  // face the way it last went
    // up close (a visit) it stands where the camera sees its spot, as much bigger as things there
    const at = AF.visitProject(env, x, baseY);
    if (!at) return;  // walked past
    const big = AF.visitK(null, at.k), fy = Math.round(at.y), x0 = Math.round(at.x - frame[0].length / 2), y0 = fy - frame.length + dy;
    AF.scaledAt(g, big, at.x, fy, () => {
      paintSprite(g, frame, x0, y0, spr.pal, color, flip);
      // an environment may dress the animal up (it gets the frame as drawn, and which way it faces)
      const dress = AF.envOf(env).dressVisitor;
      if (dress) dress(g, env, { key: v.key, rows: frame, x0, y0, flip, facesLeft: facesLeft(spr, v.key) !== flip, color, t, moving });
    });
    const drawnHalf = Math.round(frame[0].length * big / 2);
    env.visitorBoxes.push({ v, x0: Math.round(at.x) - drawnHalf, y0: fy - frame.length * big, x1: Math.round(at.x) + drawnHalf, y1: fy });
  });
};
AF.visitors17 = { placeVisitors, drawFlyers, drawVisitors };
})();
