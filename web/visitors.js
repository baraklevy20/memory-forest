/* Memory Forest — the milestone animals and the cabin: where they stand and how they move. */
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
// the ones added in 1.8 (web/animals.js), with how each lives in the scene
Object.assign(VISITORS, AF.MORE_VISITORS || {});
AF.VISITOR_SPRITES = VISITORS;  // (the study calendar draws each on the day it came: web/calendar/paint.js)
/* An environment may give an animal (or the cabin) a sprite of its own (`visitorSprites`, by key:
 * { pal, frames, facesLeft, hop }), e.g. a sea creature in its place under water; the rest are the
 * engine's. The calendar asks here too, so the animal on its day is the one in the scene. */
const spriteOf = AF.visitorSprite = (env, key) => { const own = AF.envOf(env).visitorSprites; return (own && own[key]) || VISITORS[key]; };
const facesLeft = (spr, key) => spr.facesLeft != null ? !!spr.facesLeft : !!FACES_LEFT[key];
const FRONT_SLOTS = [0.9, 0.22, 0.75, 0.38, 0.6];
// seconds: each animal at the front moves on every ROAM_EVERY (plus a little more per
// animal, and offset by ROAM_OFFSET each, so they never set off together), walking there at
// WALK_SPEED pixels a second (of env.u, so the same pace at any size), its legs changing with
// the ground covered: a step every STRIDE of its own length, never with a clock, so its feet
// never slide (a short way is a short walk, not a long one on the spot)
const ROAM_EVERY = 150, ROAM_STAGGER = 41, ROAM_OFFSET = 37, WALK_SPEED = 7, STRIDE = 0.25;
// (the Debug tab's "Play their animations now": every few seconds instead, to watch them without waiting)
const BUSY = { roam: 8, roamStagger: 2, flutter: 6, flutterRest: 2, skein: 14, skeinSpeed: 3 };
const busy = env => !!env.data.busyVisitors;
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

/* Where each lives (the first ten's; the rest say so themselves, web/animals.js), and how many of
 * those living in each place are out on any one day (AF.VISITOR_CAPS, which a debug switch lifts:
 * `allVisitors`). The ones out are chosen each day from the forest's day seed, the same all day,
 * a newcomer always among them for its first FRESH_DAYS days. A family is no animal of its own:
 * it walks (or sits) with its animal, which then has its young about it. The cabin and the pieces
 * of the homestead are always there. */
const PLACE = { rabbit: 'front', fox: 'front', bear: 'front', deer: 'grazing', stag: 'grazing', owl: 'trees',
  heron: 'water', squirrel: 'feet', eagle: 'sky', cabin: 'home' };
const placeOf = key => PLACE[key] || (VISITORS[key] || {}).place || 'front';
AF.visitorPlace = placeOf;  // (the year's recap asks where each animal lives: web/recap.js)
const CAPS = AF.VISITOR_CAPS = { front: 5, trees: 3, feet: 2, grazing: 2, water: 2, sky: 1, night: 1 };
const FRESH_DAYS = 7;
const NIGHT_TIMES = ['dusk', 'night'];
// the homestead's pieces stand this far apart, beside the cabin, going inwards from its corner
const HOME_GAP = 2;

/* today's animals: those out in each place (`out`, by place, the water's chosen later: see
 * waterOut), and which family each animal has with it (`families`, animal -> family) */
function todays(env) {
  // (those hidden from the field guide are left out: data.hiddenVisitors)
  const hidden = new Set(env.data.hiddenVisitors || []);
  const list = (env.data.visitors || []).filter(v => !hidden.has(v.key)), have = new Set(list.map(v => v.key));
  const families = {};
  for (const v of list) { const s = VISITORS[v.key]; if (s && s.place === 'family' && have.has(s.family_of)) families[s.family_of] = v.key; }
  const fresh = v => !!v.new || (typeof v.since === 'number' && v.since >= 0 && v.since < FRESH_DAYS);
  // (the cabin's stages are the cabin's look, not animals of their own: the highest one stands)
  env.cabinStage = Math.max(1, ...list.map(v => /^cabin_(\d)$/.exec(v.key)).filter(Boolean).map(m => +m[1]));
  const by = {};
  for (const v of list) {
    const place = placeOf(v.key);
    if (place === 'family' || place === 'stage') continue;
    if (place === 'night' && !NIGHT_TIMES.includes(env.mood.time)) continue;
    (by[place] = by[place] || []).push(v);
  }
  const all = !!env.data.allVisitors, out = {};
  for (const [place, vs] of Object.entries(by)) {
    if (!(place in CAPS) || all) { out[place] = vs; continue; }
    out[place] = pickOut(env, place, vs, fresh, CAPS[place]);
  }
  return { out, families, fresh };
}
/* `n` of `vs`: the newcomers first (the newest first), then the rest in the day's own order */
function pickOut(env, place, vs, fresh, n) {
  const R = rng((daySeed(env) ^ hashOf(place)) >>> 0);
  const rest = vs.filter(v => !fresh(v));
  for (let i = rest.length - 1; i > 0; i--) { const j = Math.floor(R() * (i + 1)); [rest[i], rest[j]] = [rest[j], rest[i]]; }
  const newest = vs.filter(fresh).sort((a, b) => (a.since || 0) - (b.since || 0));
  return newest.concat(rest).slice(0, n);
}
const hashOf = text => { let h = 2166136261; for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619); return h >>> 0; };
/* the sprite an animal is drawn with in the scene: its family's, while it has its young about */
const drawnSprite = (env, key) => {
  const own = AF.envOf(env).visitorSprites;
  if (own && own[key]) return own[key];
  const fam = env.families && env.families[key];
  if (env.ashore && env.ashore.has(key)) return ashoreOf(VISITORS[key]);
  return (fam && VISITORS[fam]) || VISITORS[key];
};
AF.drawnVisitorSprite = drawnSprite;
/* A water animal in a scene with no water to be on (no lake, no pond) comes ashore, `ashore`: it lives
 * on the front line among the walkers, with what `ashore` changes (the otter's frames on its back,
 * staying put; the turtles walking slowly). Made once for each. */
const ASHORE = new WeakMap();
const ashoreOf = spr => { let a = ASHORE.get(spr); if (!a) ASHORE.set(spr, a = Object.assign({}, spr, { place: 'front', kind: null, where: null, stays: true, walk: 0 }, spr.ashore)); return a; };
// (where each animal lives is chosen before the land is drawn, which is when the lake says where its
// water is: so by the landscape, a scenery's own lake (`ownLake`), and the ponds)
const WET_LANDS = new Set(['lake']);
AF.sceneHasWater = env => WET_LANDS.has(env.mood.landscape) || !!AF.envOf(env).ownLake || (env.placed || []).some(p => p.it.pond && p.it.first);

// which tree (or pond) each animal living in the forest took in the whole forest's view, by
// forest: zoomed in (web/visit.js) it stays there, rather than choosing again among the trees
// in sight
const hostsOf = new WeakMap();
const hostId = it => it.pond ? 'pond' + it.group : 'tree' + it.index;
// the perched birds and the small animals at a tree's foot that move (drawn over the land each
// frame, not painted into it) sit on trees of the front rows only, so nothing stands before them
const OVER_LAND_ROWS = 1;
// a grazer stands GRAZE_AT px right of its tree (its middle), and wants GRAZE_SEEN px clear before it
const GRAZE_AT = 9, GRAZE_SEEN = 10;

/* Which tree (or pond) each animal living in the forest takes, of `trees` in sight: the
 * same all day. `out`: today's animals in each place. */
function chooseHosts(env, out, trees, open) {
  const inForest = {};
  const R = rng(daySeed(env)), any = pool => pool[Math.floor(R() * pool.length)];
  const keysIn = place => (out[place] || []).map(v => v.key);
  const taken = () => new Set(Object.values(inForest).map(s => s.host));
  const free = list => { const t = taken(); return list.filter(p => !t.has(p)); };
  // the owl perches on one of the oldest trees, the heron wades at one of the ponds
  const old = trees.filter(p => p.it.stage === ANCIENT), older = old.length ? old : trees.filter(p => p.it.stage === OLD);
  if (keysIn('trees').includes('owl') && older.length) inForest.owl = { host: any(older) };
  const ponds = env.placed.filter(p => p.it.pond && p.it.first && open(p));
  if (keysIn('water').includes('heron') && ponds.length) inForest.heron = { host: any(ponds) };
  // the squirrels sit at the foot of a grown tree the owl hasn't taken
  const grown = trees.filter(p => p.it.stage >= MATURE);
  if (keysIn('feet').includes('squirrel') && free(grown).length) inForest.squirrel = { host: any(free(grown)) };
  // the rest perched in a tree, or at its foot: a grown tree of the front rows
  const front = () => free(grown.filter(p => p.it.fromFront <= OVER_LAND_ROWS));
  for (const key of keysIn('trees').concat(keysIn('feet'))) {
    if (key in inForest || key === 'owl' || key === 'squirrel') continue;
    const pool = front();
    if (pool.length) inForest[key] = { host: any(pool), over: true };
  }
  // (the snowy owl, the newest of the tree birds, on an old tree too when there is one free)
  // the grazers just behind the front row, where a gap between its trunks lets them be seen: by a
  // tree with no nearer tree standing before the stretch they graze (GRAZE_SEEN px either side)
  const band = (lo, hi) => trees.filter(p => p.it.fromFront >= lo && p.it.fromFront <= hi);
  const seen = h => !trees.some(p => p.it.fromFront < h.it.fromFront && Math.abs(p.x - (h.x + GRAZE_AT)) < GRAZE_SEEN * Math.max(0.6, p.s || 1));
  for (const [key, lo, hi] of [['deer', 1, 2], ['stag', 1, 3], ['white_stag', 1, 2]]) {
    if (!keysIn('grazing').includes(key)) continue;
    // never on a tree another animal already took
    const near = free(band(lo, hi)).length ? free(band(lo, hi)) : free(band(0, 2)), open = near.filter(seen);
    const pool = open.length ? open : near;
    if (pool.length) inForest[key] = { host: any(pool), graze: true };
  }
  return inForest;
}

/* animals that live inside the forest are drawn into the land at the right depth */
// (with the 1.8 animals held back, milestones.py ANIMALS_RELEASED, the page has no `moreVisitors`: 1.7's
// ten are placed and drawn as 1.7 did, web/visitors_1_7.js)
const held = env => !env.data.moreVisitors && !!AF.visitors17;
AF.placeVisitors = function (env) {
  if (held(env)) return AF.visitors17.placeVisitors(env);
  const list = env.data.visitors || [];
  const { out, families, fresh } = todays(env);
  env.families = families; env.visitorsOut = out; env.visitorFresh = fresh;
  // no animal's tree (nor pond) stands in a stretch the environment keeps clear
  const open = p => !inClear(env, p.x - 6, p.x + 10);
  const trees = env.placed.filter(p => !p.it.pond && open(p));
  let inForest = {};
  const chosen = hostsOf.get(env.data);
  if (env.layout.cam && chosen) {
    // zoomed in: each on the tree it took, if that is in sight (and gone with it otherwise)
    for (const [key, spot] of Object.entries(chosen)) {
      const host = env.placed.find(p => (p.it.pond ? p.it.first : true) && hostId(p.it) === spot.id);
      inForest[key] = host ? { host, graze: spot.graze, over: spot.over } : null;
    }
  }
  else inForest = chooseHosts(env, out, trees, open);
  if (!env.layout.cam) hostsOf.set(env.data, Object.fromEntries(Object.entries(inForest).map(([k, s]) => [k, { id: hostId(s.host.it), graze: s.graze, over: s.over }])));
  for (const k of Object.keys(inForest)) if (!inForest[k]) delete inForest[k];
  env.ashore = new Set();
  if (!AF.sceneHasWater(env)) for (const v of out.water || []) if ((VISITORS[v.key] || {}).ashore) env.ashore.add(v.key);
  // at the front: those that live there (and the first ten's that found no tree, as they always did;
  // and the water's come ashore)
  const hosted = new Set(Object.keys(inForest));
  const front = (out.front || []).slice();
  for (const v of (out.trees || []).concat(out.feet || [], out.grazing || [], out.water || [])) if (!hosted.has(v.key) && (PLACE[v.key] || env.ashore.has(v.key))) front.push(v);
  env.inForest = inForest; env.frontVisitors = front;
  env.flyers = (out.sky || []).filter(v => !VISITORS[v.key].skein && (VISITORS[v.key] || {}).flies);
  env.skeins = (out.sky || []).filter(v => VISITORS[v.key].skein);
  env.nightFlyers = out.night || []; env.skyList = env.flyers;
  env.homeVisitors = (out.home || []).concat(out.nest || []);
  env.waterOut = null;  // (chosen on the first frame, when the land has said where its water is)
  env.staticBoxes = [];
  env.overLand = Object.entries(inForest).filter(([, s]) => s.over).map(([key, s]) => ({ key, host: s.host, v: list.find(x => x.key === key) }));
  const byHost = new Map();
  for (const [key, spot] of Object.entries(inForest)) if (!spot.over) byHost.set(spot.host, (byHost.get(spot.host) || []).concat([key]));
  env.afterItem = (lg, p) => {
    const keysHere = byHost.get(p); if (!keysHere) return;
    for (const key of keysHere) {
      const spr = drawnSprite(env, key), v = list.find(x => x.key === key), frame = spr.frames[inForest[key].graze ? 1 : 0] || spr.frames[0];
      const fw = frame[0].length;
      let x0, y0;
      if (key === 'owl') { const h = AF.STAGE_H[p.it.stage] * env.u * p.s; x0 = Math.round(p.x + 0.5 - fw / 2); y0 = Math.round(p.y - h - frame.length + 3); }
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
      env.staticBoxes.push({ v, x0, y0: fy - frame.length * k, x1: x0 + fw * k, y1: fy });
    }
  };
};

/* A sprite's frame at time `t` while it rests: its `idle` loop ([frame, seconds] pairs), or now and
 * then its last frame (a glance, a nibble), as the first ten always did; still, its first. */
function restFrame(spr, env, t, i) {
  if (env.still || AF.LOOP) return spr.frames[0];
  // (a bird that sings in bursts, `singsAt`: only at those times of day; quiet otherwise)
  if (spr.singsAt && !spr.singsAt.includes(env.mood.time)) return spr.frames[0];
  if (spr.idle && spr.idle.length) {
    const total = spr.idle.reduce((n, [, s]) => n + s, 0);
    let q = ((t + i * 3.7) % total + total) % total;
    for (const [f, s] of spr.idle) { if (q < s) return spr.frames[f] || spr.frames[0]; q -= s; }
    return spr.frames[0];
  }
  return spr.frames[Math.sin(t * AF.u.cyc(0.7) + i * 2.1) > IDLE_GLANCE ? spr.frames.length - 1 : 0];
}

/* the birds perched in the front rows' trees and the small animals at their feet: drawn each
 * frame over the land, so they move (a peck, a glance, a mole coming up); the butterflies flutter
 * round a little flower of their own */
function drawOverLand(g, env, t) {
  for (const [i, o] of (env.overLand || []).entries()) {
    const p = o.host, spr = drawnSprite(env, o.key), frame0 = spr.frames[0], fw = frame0[0].length, fh = frame0.length;
    const h = AF.STAGE_H[p.it.stage] * env.u * p.s, k = AF.visitK(p), color = visitorColor(env, p.hz);
    let x0, y0;
    if (spr.place === 'trees' && spr.perch === 'trunk') { x0 = Math.round(p.x) - fw + 1; y0 = Math.round(p.y - h * 0.32 - fh / 2); }
    else if (spr.place === 'trees') { x0 = Math.round(p.x + 0.5 - fw / 2); y0 = Math.round(p.y - h - fh + 3); }
    // (a wide one, the fairy ring, round the trunk itself: beside it, it reached the next tree)
    else if (fw > FEET_WIDE) { x0 = Math.round(p.x + 0.5 - fw / 2); y0 = Math.round(p.y - fh + 2); }
    else { x0 = Math.round(p.x) + (AF.trunkRight ? AF.trunkRight(p, env) : 1) + 1; y0 = Math.round(p.y - fh + 1); }
    const fy = y0 + fh;
    AF.scaledAt(g, k, x0, fy, () => {
      if (spr.flutter) flutter(g, env, spr, x0, fy, t, color);
      else paintSprite(g, restFrame(spr, env, t, i), x0, y0, spr.pal, color);
    });
    env.visitorBoxes.push({ v: o.v, x0, y0: fy - fh * k, x1: x0 + fw * k, y1: fy });
  }
}
/* the butterflies: their flower at the foot of the tree, and two of them about it (the second in
 * its own colours), settling on it now and then; at night, still on it */
const FEET_WIDE = 14;
const FLUTTER_EVERY = 18, FLUTTER_REST = 6;
function flutter(g, env, spr, x0, fy, t, color) {
  const fl = spr.flower || [];
  if (fl.length) paintSprite(g, fl, x0 + 3, fy - fl.length, { r: '#c8504a', y: '#e8d8a8', g: '#5e8a3a' }, color);
  const every = busy(env) ? BUSY.flutter : FLUTTER_EVERY, rest = busy(env) ? BUSY.flutterRest : FLUTTER_REST;
  const night = NIGHT_TIMES.includes(env.mood.time), q = env.still || AF.LOOP || night ? 0 : (t % every);
  [spr.pal, spr.pal2 || spr.pal].forEach((pal, n) => {
    let dx = 0, dy = -fl.length - 3;
    if (q > rest) { const a = (q - rest) * 1.7 + n * Math.PI; dx = Math.round(Math.cos(a) * (5 + n * 2)); dy = Math.round(-fl.length - 6 + Math.sin(a * 1.3) * 3 - n * 2); }
    else if (n) dx = 4;
    const flap = q > rest ? Math.floor(t * 6 + n) % 2 : Math.floor(t * 0.5 + n) % 2;
    paintSprite(g, spr.frames[flap] || spr.frames[0], x0 + dx - 3, fy + dy - 4, pal, color);
  });
}

/* the eagle circles high over the forest, behind the trees; a line of geese crosses now and then */
const SKEIN_EVERY = 46, SKEIN_SPEED = 11, SKEIN_Y = 0.12;
AF.drawFlyers = function (g, env, t) {
  if (held(env)) return AF.visitors17.drawFlyers(g, env, t);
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
  // (a scenery that keeps the eagle out of its sky keeps the geese out too: it empties env.flyers)
  if (env.flyers !== env.skyList) return;
  (env.skeins || []).forEach(v => {
    const spr = spriteOf(env, v.key), skein = spr.skein, span = W + 60, speed = SKEIN_SPEED * env.u * (busy(env) ? BUSY.skeinSpeed : 1);
    const every = busy(env) ? BUSY.skein : SKEIN_EVERY;
    // with animations off, half way across
    const n = env.still || AF.LOOP ? 0 : Math.floor(t / every), q = env.still || AF.LOOP ? span / 2 / speed : t - n * every;
    const dir = n % 2 ? -1 : 1, x = dir > 0 ? -30 + q * speed : W + 30 - q * speed;
    if (q * speed > span) return;
    const y = Math.round(H * SKEIN_Y);
    skein.forEach(([dx, dy], i) => {
      const frame = spr.frames[Math.floor(t * 2 + i * 0.35) % spr.frames.length];
      const gx = Math.round(x + dx * dir), gy = y + dy;
      paintSprite(g, frame, gx, gy, spr.pal, color, dir < 0);
      if (i === 0) env.skyBoxes.push({ v, x0: gx - 20, y0: gy - 10, x1: gx + 10, y1: gy + 12 });
    });
  });
};

/* at dusk and night, the bats: jinking loops over the crowns */
function drawNight(g, env, t) {
  if (env.flyers !== env.skyList) return;  // (as the geese: a sky of a scenery's own)
  const color = visitorColor(env, 0);
  (env.nightFlyers || []).forEach((v, i) => {
    const spr = spriteOf(env, v.key), W = env.W, H = env.H, a = env.still || AF.LOOP ? 1 + i : t * 0.9 + i * 2;
    const cx = Math.round(W * (0.35 + 0.2 * i) + Math.sin(a) * W * 0.08 + Math.sin(a * 3.1) * 6);
    const cy = Math.round(H * 0.3 + Math.cos(a * 1.7) * H * 0.05 + Math.sin(a * 4.3) * 3);
    const frame = spr.frames[env.still ? 0 : Math.floor(t * 8) % spr.frames.length];
    paintSprite(g, frame, cx - (frame[0].length >> 1), cy, spr.pal, color, Math.cos(a) < 0);
    env.visitorBoxes.push({ v, x0: cx - 8, y0: cy - 4, x1: cx + 8, y1: cy + frame.length + 4 });
  });
}

/* the water: the lake's, or else the ponds that reach the front (where the heron, if it waded at
 * one, is already: it counts as one of the water's) */
function waterOf(env) {
  if (env.water) return [{ x0: 0, x1: env.W, y0: env.water.y0, y1: env.water.y0 + env.water.lh, lake: true }];
  return (env.placed || []).filter(p => p.it.pond && p.it.first).map(p => AF.pondBox(env, p)).sort((a, b) => b.y1 - a.y1)
    .map(b => ({ x0: b.x0 + 1, x1: b.x1 - 1, y0: b.y0, y1: b.y1, lake: false, cx: b.cx, cy: b.cy }));
}
const WATER_HOME = [0.3, 0.68], WATER_REACH = 0.07, WATER_REST = 7, WATER_REFLECT = 0.28;
function waterOut(env) {
  if (env.waterOut) return env.waterOut;
  const spots = waterOf(env), cap = spots.length && !spots[0].lake ? 1 : env.data.allVisitors ? Infinity : CAPS.water - (env.inForest.heron ? 1 : 0);
  const out = (env.visitorsOut.water || []).filter(v => v.key !== 'heron' && VISITORS[v.key].where && !env.ashore.has(v.key)).slice(0, spots.length ? cap : 0);
  return (env.waterOut = out.map((v, i) => ({ v, at: spots[0].lake ? spots[0] : spots[i % spots.length], i })));
}
function toAndFro(t, a, b, speed) {
  const len = Math.abs(b - a), leg = len / speed, cyc = 2 * (leg + WATER_REST), q = ((t % cyc) + cyc) % cyc;
  if (q < leg) return { x: a + (b - a) * q / leg, dist: q * speed, dir: 1, moving: true };
  if (q < leg + WATER_REST) return { x: b, dist: len, dir: 1, moving: false };
  if (q < 2 * leg + WATER_REST) { const k = (q - leg - WATER_REST) / leg; return { x: b + (a - b) * k, dist: len + k * len, dir: -1, moving: true }; }
  return { x: a, dist: 2 * len, dir: -1, moving: false };
}
/* ---- the turtles that wade in (kind 'wade') and the frog on its pads (kind 'pads') ---- */
// a few bottom rows of a frame under the water: the rows above it, and a waterline (v at its ends,
// V under the body) where it meets the water; swimming, a short wake (v . v) trails behind it.
// Made once per frame, sink and wake (paintSprite keeps its canvases by the rows' own array).
const SUNK = new WeakMap(), WAKE_PAD = 5;
function sunkRows(rows, sink, wake) {
  let m = SUNK.get(rows); if (!m) SUNK.set(rows, m = new Map());
  const key = sink + (wake ? 'w' + wake : ''); let out = m.get(key);
  if (out) return out;
  const w = Math.max(...rows.map(r => r.length)), keep = rows.slice(0, rows.length - sink).map(r => '.'.repeat(WAKE_PAD) + r.padEnd(w, '.'));
  const last = keep[keep.length - 1], cols = [...last].map((c, i) => c === '.' ? -1 : i).filter(i => i >= 0);
  const a = cols[0], b = cols[cols.length - 1];
  const line = [...last].map((_, i) => i === a - 1 || i === b + 1 ? 'v' : i >= a && i <= b ? 'V' : '.');
  if (wake) { line[a - 3] = 'v'; if (wake === 2) line[a - 5] = 'v'; }
  out = keep.concat([line.join('')]); m.set(key, out); return out;
}
// one drawn piece, where the camera sees (x, feet y): as drawWaterAnimals does
function drawPiece(g, env, rows, pal, color, x, y, flip, reflect) {
  const at = AF.visitProject(env, x, y); if (!at) return null;
  const k = AF.visitK(null, at.k), fw = rows[0].length, x0 = Math.round(at.x - fw / 2), fy = Math.round(at.y), y0 = fy - rows.length;
  AF.scaledAt(g, k, at.x, fy, () => {
    if (reflect) { g.globalAlpha = WATER_REFLECT; paintSprite(g, rows.slice(0, -1).reverse().map(r => r.replace(/[vV]/g, '.')), x0, fy, pal, color, flip); g.globalAlpha = 1; }
    paintSprite(g, rows, x0, y0, pal, color, flip);
  });
  return { x0: Math.round(at.x - fw * k / 2), y0: fy - rows.length * k, x1: Math.round(at.x + fw * k / 2), y1: fy };
}
/* along a looped route of points {x, y, sink, rest}: where it is at `t`, how far it has gone, which
 * way it faces; land legs at `walk`, water legs (both ends sunk) at `swim` pixels a second */
function alongRoute(pts, t, walk, swim) {
  const legs = pts.map((p, j) => { const q = pts[(j + 1) % pts.length], len = Math.hypot(q.x - p.x, q.y - p.y);
    return { p, q, len, dur: len / (p.sink && q.sink ? swim : walk) }; });
  const total = legs.reduce((n, l) => n + l.dur + (l.q.rest || 0), 0);
  let r = ((t % total) + total) % total, gone = 0, dir = 1;
  for (const l of legs) {
    if (Math.abs(l.q.x - l.p.x) > 0.5) dir = l.q.x > l.p.x ? 1 : -1;
    if (r < l.dur) { const k = r / l.dur; return { x: l.p.x + (l.q.x - l.p.x) * k, y: l.p.y + (l.q.y - l.p.y) * k, sink: l.p.sink + (l.q.sink - l.p.sink) * k, dist: gone + l.len * k, dir, moving: true }; }
    r -= l.dur; gone += l.len;
    if (r < (l.q.rest || 0)) return { x: l.q.x, y: l.q.y, sink: l.q.sink, dist: gone, dir: l.q.face || dir, moving: false, rested: r };
    r -= l.q.rest || 0;
  }
  return { x: pts[0].x, y: pts[0].y, sink: pts[0].sink, dist: 0, dir: 1, moving: false, rested: 0 };
}
const pondHalf = (at, y) => { const ry = (at.y1 - at.y0) / 2, dy = (y - (at.y0 + ry)) / ry; return (at.x1 - at.x0) / 2 * Math.sqrt(Math.max(0, 1 - dy * dy)); };
/* the turtle's route on this water: `v` A in and back at one spot, B across to another bank (and
 * back next time), C out to its log to bask (a pond has no room for a log: as A) */
// its home on the lake's bank: its usual spot, or the first free one along the lake, never in a
// stretch the scenery keeps clear (its whole round, from 30 px left to 60 px right of home)
const WADER_HOMES = [0.68, 0.3, 0.45, 0.15, 0.82];
function waderHome(env, i) {
  const tries = [WATER_HOME[i % WATER_HOME.length]].concat(WADER_HOMES);
  for (const f of tries) { const x = Math.round(env.W * f); if (!inClear(env, x - 30, x + 60) && x + 60 < env.W) return x; }
  return Math.round(env.W * tries[0]);
}
function wadeRoute(env, at, spr, v, i) {
  const S = spr.wade.sink, busyK = busy(env) ? 0.25 : 1, R = n => n * busyK;
  if (at.lake) {
    const land = frontY(env), y0 = at.y0, hx = waderHome(env, i);
    const bank = (x, rest, face) => ({ x, y: land, sink: 0, rest, face }), edge = x => ({ x, y: y0 + 1, sink: 0 }), wet = (x, dy = 5, rest) => ({ x, y: y0 + dy, sink: S, rest });
    if (v === 'B') return [bank(hx - 28, R(40)), edge(hx - 22), wet(hx - 16), wet(hx, 9), wet(hx + 16), edge(hx + 22), bank(hx + 28, R(40), -1), edge(hx + 22), wet(hx + 16), wet(hx, 9), wet(hx - 16), edge(hx - 22)];
    if (v === 'C') { const lx = hx + 36, ly = y0 + 10;
      return [bank(hx, R(30)), edge(hx + 6), wet(hx + 12), wet(lx - 22, 10), { x: lx - 12, y: ly - 4, sink: 0, rest: R(45) }, wet(lx - 22, 11), wet(hx + 14, 6), edge(hx + 8)]; }
    return [bank(hx, R(40)), edge(hx + 6), wet(hx + 12), wet(hx + 34, 8), wet(hx + 50, 7, R(8)), wet(hx + 30, 10), wet(hx + 14, 5), edge(hx + 7)];
  }
  // a pond: on a bank row in its nearer half, from the side with room, or across it (B)
  const y = Math.round(at.cy + (at.y1 - at.y0) * 0.2), half = pondHalf(at, y), side = at.x1 + 16 < env.W ? 1 : -1;
  const e = s => at.cx + s * half, bank = (s, rest) => ({ x: e(s) + s * 9, y, sink: 0, rest, face: -s }), edge = s => ({ x: e(s) + s * 3, y, sink: 0 }), wet = (s, d, rest) => ({ x: e(s) - s * d, y, sink: S, rest });
  if (v === 'B') return [bank(side, R(40)), edge(side), wet(side, 4), wet(-side, 4), edge(-side), bank(-side, R(40)), edge(-side), wet(-side, 4), wet(side, 4), edge(side)];
  return [bank(side, R(40)), edge(side), wet(side, 4), wet(side, Math.max(5, half), R(6)), wet(side, 4)];
}
function drawWader(g, env, t, spr, v, at, i, color) {
  const vari = spr.wade.variant || 'A', pts = wadeRoute(env, at, spr, vari, i), u = env.u;
  if (vari === 'C' && at.lake && spr.wade.log) drawPiece(g, env, spr.wade.log, spr.pal, color, waderHome(env, i) + 36 + 4, at.y0 + 10, false, true);
  const m = env.still || AF.LOOP ? Object.assign({}, pts[0], { dist: 0, dir: 1, moving: false, rested: 0 }) : alongRoute(pts, t + i * 13, (spr.wade.walk || 1.6) * u, (spr.wade.swim || 2) * u);
  const sink = Math.round(m.sink), S = spr.wade.sink, swimming = sink >= S, step = Math.floor(m.dist / ((spr.stride || 4) * u));
  let rows;
  if (m.moving) rows = swimming ? spr.frames[spr.wade.frames[step % 2]] : spr.frames[step % 2];
  else rows = swimming ? spr.frames[spr.wade.frames[0]] : restFrame(spr, env, m.rested || 0, i);
  if (sink > 0) rows = sunkRows(rows, swimming ? S : sink, swimming && m.moving ? 1 + (Math.floor(m.dist / 3) % 2) : 0);
  // (the wake pads the tail side: centred on the body, not on the padding)
  const pad = sink > 0 ? WAKE_PAD : 0, flip = m.dir < 0, x = m.x + (flip ? 1 : -1) * pad / 2;
  const box = drawPiece(g, env, rows, spr.pal, color, x, m.y + (sink > 0 ? 1 : 0), flip, at.lake && sink > 0);
  if (box) env.visitorBoxes.push(Object.assign({ v }, box));
}
/* the frog: its pads stay put; it sits (its throat going), now and then a fly comes round and its
 * tongue takes it, now and then it hops to another pad (an arc, a ring of ripples where it lands).
 * Its acts loop: `v` A home on the flower pad and out to another and back, B two pads to and fro,
 * C round all three in turn */
const FROG_ACTS = {
  A: [['sit', 14], ['fly', 6], ['sit', 10], ['hop', 1], ['sit', 16], ['fly', 6], ['sit', 8], ['hop', 0], ['sit', 12], ['hop', 2], ['sit', 14], ['hop', 0]],
  B: [['sit', 14], ['fly', 6], ['sit', 10], ['hop', 1], ['sit', 14], ['fly', 6], ['sit', 8], ['hop', 0]],
  C: [['sit', 14], ['hop', 1], ['sit', 12], ['fly', 6], ['sit', 8], ['hop', 2], ['sit', 14], ['hop', 1], ['sit', 10], ['fly', 6], ['hop', 0]],
};
const HOP_T = 0.7, CROUCH_T = 0.35, RING_T = 1.4, FLICK_T = 0.3;
function frogPads(env, at, i, n) {
  if (at.lake) { const cx = Math.round(env.W * WATER_HOME[i % WATER_HOME.length]), by = at.y0 + 11; return [[cx, by], [cx + 15, by - 2], [cx - 14, by + 3]].slice(0, n); }
  const by = Math.round(at.cy + (at.y1 - at.y0) * 0.25), reach = Math.max(4, pondHalf(at, by) - 5);
  return [[at.cx - reach * 0.1, by], [at.cx + reach * 0.75, by - 1], [at.cx - reach * 0.8, by + 1]].slice(0, n).map(([x, y]) => [Math.round(x), y]);
}
function drawPadFrog(g, env, t, spr, v, at, i, color) {
  const vari = !at.lake ? 'B' : spr.pads.variant || 'A', acts = FROG_ACTS[vari] || FROG_ACTS.A;
  const pads = frogPads(env, at, i, vari === 'B' ? 2 : 3), F = spr.pads.frames, k = busy(env) ? 0.3 : 1;
  pads.forEach(([x, y], n) => drawPiece(g, env, n ? spr.pads.pad : spr.pads.flower, spr.pal, color, x + (n ? 0 : 2), y + 1, n === 2));
  // where in its loop: the pad it is on, the act, the time into it
  const len = ([a, s]) => a === 'sit' ? s * k : a === 'fly' ? s * k + FLICK_T + 1 : CROUCH_T + HOP_T + RING_T;
  const total = acts.reduce((n, a) => n + len(a), 0);
  let r = env.still || AF.LOOP ? 0 : ((t + i * 7) % total + total) % total, pad = acts[acts.length - 1][0] === 'hop' ? acts[acts.length - 1][1] : 0, act = acts[0];
  for (const a of acts) { if (r < len(a)) { act = a; break; } r -= len(a); if (a[0] === 'hop') pad = a[1]; }
  const [px, py] = pads[pad % pads.length]; let x = px, y = py - 1, rows = spr.frames[F.sit[Math.floor(t / 0.3) % 9 === 0 ? 1 : 0]], flip = false;
  if (act[0] === 'hop') {
    const [tx, ty] = pads[act[1] % pads.length]; flip = tx < px;
    if (r < CROUCH_T) rows = spr.frames[F.crouch];
    else if (r < CROUCH_T + HOP_T) { const q = (r - CROUCH_T) / HOP_T; x = px + (tx - px) * q; y = py - 1 + (ty - py) * q - Math.round(Math.sin(q * Math.PI) * spr.pads.hop); rows = spr.frames[F.leap]; }
    else { x = tx; y = ty - 1; if (r < CROUCH_T * 2 + HOP_T) rows = spr.frames[F.crouch]; }
    // ripples where it lands, spreading and gone
    const since = r - CROUCH_T - HOP_T;
    if (since >= 0 && since < RING_T) drawPiece(g, env, drawRing(Math.floor(5 + since * 4)), {}, color, tx + 1, ty + 2, false);
  } else if (act[0] === 'fly') {
    // the fly circles in front of it, comes to its mouth, the tongue: gone
    const flyT = act[1] * k, mouthX = x + (flip ? -1 : 1) * 7, mouthY = y - 3;
    if (r < flyT) { const a = r * 2.4, fx = mouthX + 2 + Math.cos(a) * 4 * (1 - r / flyT * 0.6), fy = mouthY - 3 + Math.sin(a * 1.6) * 2 * (1 - r / flyT);
      drawPiece(g, env, spr.pads.fly[Math.floor(t * 8) % 2], spr.pal, color, Math.round(fx), Math.round(fy), false); }
    else if (r < flyT + FLICK_T) rows = spr.frames[F.tongue];
    else rows = spr.frames[F.sit[1]];  // (a gulp)
  }
  const box = drawPiece(g, env, rows, spr.pal, color, Math.round(x) + 1, Math.round(y), flip);
  if (box) env.visitorBoxes.push(Object.assign({ v }, box));
}
// a ring of ripples `r` across (half): light water letters at its ends and a broken line between
const RINGS = new Map();
function drawRing(r) { let s = RINGS.get(r); if (!s) { const w = 2 * r + 1; s = [[...Array(w)].map((_, j) => j === 0 || j === w - 1 ? 'v' : j % 3 === 0 ? 'v' : '.').join('')]; RINGS.set(r, s); } return s; }

/* each on the water: swimming to and fro (its frame from the way swum), or still (from a clock);
 * letters v and V are the water's own colour, and a swimmer has a faint reflection under it */
function drawWaterAnimals(g, env, t) {
  const list = waterOut(env); if (!list.length) return;
  const th = env.theme, water = hex(th.water || '#8fbcd8');
  const wet = { v: rgb(mix(water, [255, 255, 255], 0.4)), V: rgb(mix(water, [0, 0, 0], 0.18)) }, base = visitorColor(env, 0);
  const color = (col, ch) => wet[ch] || base(col);
  for (const { v, at, i } of list) {
    const spr = spriteOf(env, v.key), fw = spr.frames[0][0].length, fh = spr.frames[0].length, u = env.u;
    if (spr.kind === 'wade' && spr.wade) { drawWader(g, env, t, spr, v, at, i, color); continue; }
    if (spr.kind === 'pads' && spr.pads) { drawPadFrog(g, env, t, spr, v, at, i, color); continue; }
    let cx, by, reflect = false;
    if (at.lake) {
      cx = env.W * WATER_HOME[i % WATER_HOME.length];
      by = spr.where === 'shore_water' ? at.y0 + 4 : spr.where === 'water_edge' ? at.y0 + 11 : at.y0 + Math.round((at.y1 - at.y0) * 0.62);
      reflect = spr.where === 'water';
    } else { cx = at.cx; by = Math.round(at.cy + (at.y1 - at.y0) * 0.3); }
    let frame = spr.frames[0], flip = false;
    if (spr.kind === 'swim') {
      let reach = env.W * WATER_REACH;
      if (!at.lake) reach = Math.max(0, (at.x1 - at.x0 - fw) / 2);
      const m = env.still || AF.LOOP ? { x: cx, dist: 0, dir: 1, moving: false } : toAndFro(t + i * 11, cx - reach, cx + reach, (spr.speed || 3) * u);
      cx = m.x; flip = m.dir < 0;
      frame = spr.frames[m.moving ? Math.floor(m.dist / ((spr.stride || 3) * u)) % spr.frames.length : 0];
    } else if (!env.still && !AF.LOOP) {
      const seq = spr.seq || [0, 1], k = Math.floor(t / (spr.beat || 0.5)) % seq.length;
      frame = spr.frames[seq[k]] || frame;
    }
    const at2 = AF.visitProject(env, cx, by); if (!at2) continue;
    const k = AF.visitK(null, at2.k), x0 = Math.round(at2.x - fw / 2), fy = Math.round(at2.y), y0 = fy - fh;
    AF.scaledAt(g, k, at2.x, fy, () => {
      if (reflect) { g.globalAlpha = WATER_REFLECT; paintSprite(g, frame.slice().reverse().map(r => r.replace(/[vV]/g, '.')), x0, fy, spr.pal, color, flip); g.globalAlpha = 1; }
      paintSprite(g, frame, x0, y0, spr.pal, color, flip);
    });
    env.visitorBoxes.push({ v, x0: Math.round(at2.x - fw * k / 2), y0: fy - fh * k, x1: Math.round(at2.x + fw * k / 2), y1: fy });
  }
}

/* The ponds that reach the front, and where the cabin stands: in its corner, or the other
 * one if a pond is there. Worked out on the first frame, once the land (an island's edge)
 * has said where the front is. With it, the homestead: its pieces beside it, going inwards. */
function frontWay(env, baseY) {
  if (env.frontWay) return env.frontWay;
  const cf = cabinSprite(env).spr.frames[0], cw = cf[0].length, ch = cf.length;
  const ponds = env.placed.filter(p => p.it.pond && p.it.first).map(p => AF.pondBox(env, p)).filter(b => b.y1 > baseY - FRONT_TALLEST);
  const pondAt = (x0, w = cw) => ponds.some(b => x0 + w + FRONT_CLEAR > b.x0 && x0 - FRONT_CLEAR < b.x1 && baseY > b.y0 && baseY - ch < b.y1);
  // (and off a landscape's water across the front)
  const land = AF.landOf(env), wetAt = (x0, w = cw) => !!(land.wet && land.wet(env, x0 - FRONT_CLEAR, x0 + w + FRONT_CLEAR, baseY));
  const takenAt = (x0, w = cw) => pondAt(x0, w) || inClear(env, x0, x0 + w) || wetAt(x0, w);
  const left = Math.round(env.W * CABIN_X), right = env.W - left - cw;
  let cabinX = takenAt(left) && !takenAt(right) ? right : left;
  // both corners taken (a clearing on the left, water on the right): the nearest free spot inward
  // from the left, never on the water
  if (takenAt(cabinX)) for (let x = left; x <= right; x++) if (!takenAt(x)) { cabinX = x; break; }
  // the pieces, nearest the cabin first, each where the ground is free going inwards
  const keys = new Set(env.homeVisitors.map(v => v.key)), hasCabin = keys.has('cabin');
  const pieces = env.homeVisitors.filter(v => v.key !== 'cabin' && VISITORS[v.key] && !VISITORS[v.key].on)
    .sort((a, b) => homeOrder(a.key) - homeOrder(b.key));
  const inward = cabinX < env.W / 2 ? 1 : -1, spots = [];
  let edge = hasCabin ? (inward > 0 ? cabinX + cw : cabinX) : (inward > 0 ? cabinX : cabinX + cw);
  for (const v of pieces) {
    const w = VISITORS[v.key].frames[0][0].length;
    let x = inward > 0 ? edge + (hasCabin || spots.length ? HOME_GAP : 0) : edge - (hasCabin || spots.length ? HOME_GAP : 0) - w;
    for (let n = 0; n < env.W && takenAt(x, w); n++) x += inward;
    if (x < 0 || x + w > env.W) break;
    spots.push({ v, x });
    edge = inward > 0 ? x + w : x;
  }
  const span = spots.length || hasCabin ? [Math.min(cabinX, ...spots.map(s => s.x)), Math.max(hasCabin ? cabinX + cw : 0, ...spots.map(s => s.x + VISITORS[s.v.key].frames[0][0].length))] : null;
  return (env.frontWay = { ponds, cabinX, cabinW: cw, spots, span });
}
// along the homestead from the cabin: the order its pieces say (the right-hand ones first)
const homeOrder = key => { const s = VISITORS[key] || {}; return (s.side === 'left' ? 10 : 0) + (s.order || 0); };

/* the cabin, and the birdhouse beside it */
function drawHome(g, env, t, baseY, way, color) {
  const has = key => env.homeVisitors.find(v => v.key === key);
  const cabin = has('cabin'), lit = env.mood.time === 'night' || env.mood.time === 'dusk';
  const stand = (v, frame, xLeft, spr, extra) => {
    const fw = frame[0].length, at = AF.visitProject(env, xLeft + fw / 2, baseY);
    if (!at) return null;
    const k = AF.visitK(null, at.k), x0 = Math.round(at.x - fw / 2), fy = Math.round(at.y), y0 = fy - frame.length;
    AF.scaledAt(g, k, at.x, fy, () => {
      paintSprite(g, frame, x0, y0, spr.pal, (col, ch) => lit && v.key === 'cabin' && (ch === 'n' || ch === 'l') ? (ch === 'n' ? '#ffd27a' : '#ffb84a') : color(col));
      if (extra) extra(x0, y0);
    });
    env.visitorBoxes.push({ v, x0: Math.round(at.x - fw * k / 2), y0: fy - frame.length * k, x1: Math.round(at.x + fw * k / 2), y1: fy });
    return { x0, y0 };
  };
  for (const s of way.spots) { const spr = spriteOf(env, s.v.key); stand(s.v, restFrame(spr, env, t, 3), s.x, spr); }
  if (!cabin) return;
  const st = cabinSprite(env), spr = st.spr, frame = spr.frames[0];
  stand(cabin, frame, way.cabinX, spr, (x0, y0) => {
    if (lit) { g.fillStyle = 'rgba(255,210,122,.18)'; for (const [gx, gy, gw, gh] of st.glow) g.fillRect(x0 + gx, y0 + gy, gw, gh);
      if (st.pool) { g.fillStyle = 'rgba(255,200,110,.14)'; g.fillRect(x0 + 2, y0 + frame.length, frame[0].length - 4, 2); } }
    // (an environment may send up something else from the chimney: bubbles under water)
    if (AF.envOf(env).cabinSmoke) AF.envOf(env).cabinSmoke(g, env, { x0, y0, t });
    else if (!env.theme.rain) for (const [cx, cy] of st.smoke) cabinSmoke(g, env, t, x0 + cx, y0 + cy);
    // on it (a piece with `on`): at `at`, its cabin pixels
    for (const v of env.homeVisitors) {
      const piece = VISITORS[v.key]; if (!piece || !piece.on) continue;
      const [ax, ay] = piece.at || [0, 0];
      paintSprite(g, restFrame(piece, env, t, 5), x0 + ax, y0 + ay, piece.pal, color);
      env.visitorBoxes.push({ v, x0: x0 + ax, y0: y0 + ay, x1: x0 + ax + piece.frames[0][0].length, y1: y0 + ay + piece.frames[0].length });
    }
  });
}
/* thin slow puffs: 1px growing to 2x2, rising CABIN_SMOKE_RISE px over CABIN_SMOKE_SECS, leaning with the wind */
// (a little stronger and higher than the first cabin's: seen over the crowns behind it)
const CABIN_SMOKE_SECS = 8, CABIN_SMOKE_RISE = 20, CABIN_SMOKE_ALPHA = 0.7;
function cabinSmoke(g, env, t, x, y) {
  const lean = env.theme.wind ? 7 : 3;
  for (let s = 0; s < CABIN_SMOKE_PUFFS; s++) {
    const q = ((AF.LOOP ? t / AF.u.per(CABIN_SMOKE_SECS) : t / CABIN_SMOKE_SECS) + s / CABIN_SMOKE_PUFFS) % 1, n = q > 0.45 ? 2 : 1;
    g.fillStyle = `rgba(206,206,212,${(CABIN_SMOKE_ALPHA * (1 - q)).toFixed(3)})`;
    g.fillRect(x + Math.round(Math.sin(q * 5 + s) * 1 + q * lean), y - 1 - Math.round(q * CABIN_SMOKE_RISE), n, n);
  }
}
/* which stage of the cabin stands: the highest the forest has (env.cabinStage: its cabin_2 .. cabin_7,
 * see todays), as its sprite, with its glows worked out from its windows ('n') and lanterns ('l'). A
 * scenery's own cabin (visitorSprites) stays as it is. */
const CABIN_SPR = new Map();
function cabinSprite(env) {
  const S = AF.CABIN_STAGES, own = AF.envOf(env).visitorSprites;
  if (!S || (own && own.cabin)) return { spr: spriteOf(env, 'cabin'), glow: [[6, 6, 4, 4]], smoke: [[6, 0]], stage: 1 };
  const stage = Math.max(1, Math.min(AF.CABIN_LAST_STAGE, env.cabinStage || 1));
  if (CABIN_SPR.has(stage)) return CABIN_SPR.get(stage);
  const d = S[stage], glow = [];
  d.rows.forEach((r, y) => [...r].forEach((ch, x) => { if (ch === 'n' || ch === 'l') glow.push([x - 1, y - 1, 3, 3]); }));
  const out = { spr: stage === 1 ? VISITORS.cabin : { pal: AF.CABIN_PAL, frames: [d.rows] }, glow: stage === 1 ? [[6, 6, 4, 4]] : glow, smoke: d.smoke, stage };
  CABIN_SPR.set(stage, out); return out;
}
AF.cabinSprite = cabinSprite;

/* the snail's trail (`trail`): a faint wet line on the ground behind it, a glint running slowly along
 * it now and then; at night only the line, dimmer */
const TRAIL_LEN = 12, TRAIL_GLINT_EVERY = 7;
function slimeTrail(g, env, t, x0, fy, fw, flip, i) {
  const night = NIGHT_TIMES.includes(env.mood.time), dir = flip ? 1 : -1, start = flip ? x0 + fw : x0 - 1;
  for (let n = 0; n < TRAIL_LEN; n++) {
    const a = (night ? 0.12 : 0.22) * (1 - n / TRAIL_LEN);
    g.fillStyle = `rgba(230,236,242,${a.toFixed(3)})`; g.fillRect(start + dir * n, fy - 1, 1, 1);
  }
  if (night || env.still || AF.LOOP) return;
  const q = ((t + i * 3) % TRAIL_GLINT_EVERY) / 2;  // (two seconds along it, then a rest)
  if (q < 1) { g.fillStyle = `rgba(255,255,255,${(0.75 * Math.sin(q * Math.PI)).toFixed(3)})`; g.fillRect(start + dir * Math.floor(q * TRAIL_LEN), fy - 1, 1, 1); }
}

/* the rest stand at the edge of the forest, with the homestead in its corner */
AF.drawVisitors = function (g, env, t) {
  if (held(env)) return AF.visitors17.drawVisitors(g, env, t);
  const list = env.frontVisitors || [], color = visitorColor(env, 0);
  env.visitorBoxes = (env.staticBoxes || []).concat(env.skyBoxes || []);
  const baseY = frontY(env), way = frontWay(env, baseY);
  drawOverLand(g, env, t);
  drawWaterAnimals(g, env, t);
  drawHome(g, env, t, baseY, way, color);
  drawNight(g, env, t);
  // Each animal has its own stretch of the front, shuffled daily. Every few minutes it
  // wanders to a new spot in that stretch, then stays there a while (or, if it `stays`, rests
  // there: a badger at its sett). More of them than the stretches (a debug switch shows them
  // all): the front shared out evenly.
  const slots = list.length > FRONT_SLOTS.length ? list.map((_, i) => (i + 0.5) / list.length) : FRONT_SLOTS.slice(), SR = rng(daySeed(env) ^ 0x51ed);
  for (let i = slots.length - 1; i > 0; i--) { const j = Math.floor(SR() * (i + 1)); [slots[i], slots[j]] = [slots[j], slots[i]]; }
  list.forEach((v, i) => {
    const spr = drawnSprite(env, v.key); if (!spr || i >= slots.length) return;
    const W = env.W, roam = spr.stays ? 0 : W * ROAM_REACH, period = busy(env) ? BUSY.roam + i * BUSY.roamStagger : ROAM_EVERY + i * ROAM_STAGGER, k = Math.floor((t + i * ROAM_OFFSET) / period), ph = (t + i * ROAM_OFFSET) - k * period;
    // a landscape with water across the front keeps each animal to its own bank
    const land = AF.landOf(env);
    // ...and off any pond at the front, and the homestead: stepped aside to its nearer edge
    const half = spr.frames[0][0].length / 2 + FRONT_CLEAR, lo = half, hi = W - half;
    // (one that lives on the shore, `shore`: beside a pond at the front, its back to the water; the
    // lake's front line is its shore already, and with no water at all its own stretch of the front)
    const pond = spr.shore && way.ponds.find(b => b.x1 + 2 * half < W);
    const home = pond ? pond.x1 + half : W * slots[i];
    const blocks = way.ponds.map(b => [b.x0 - half, b.x1 + half]);
    if (way.span) blocks.push([way.span[0] - half, way.span[1] + half]);
    for (const [a, b] of clearSpans(env)) blocks.push([a - half, b + half]);
    const blocked = x => blocks.some(([a, b]) => x > a && x < b) || (land.wet && land.wet(env, x - half, x + half, baseY));
    const aside = x => {
      const hit = blocks.find(([a, b]) => x > a && x < b); if (!hit) return x;
      const ok = [hit[0], hit[1]].filter(c => c >= lo && c <= hi && !blocked(c)).sort((a, b) => Math.abs(a - x) - Math.abs(b - x));
      return ok.length ? ok[0] : x;
    };
    const spot = n => { const s = home + (rng((daySeed(env) + n * 7919 + i * 104729) >>> 0)() - 0.5) * 2 * roam; return aside(land.dryX ? land.dryX(env, s, baseY, home, roam) : s); };
    // (two spots the same, or all but, and it stays put rather than walking on the spot)
    const pace = WALK_SPEED * env.u * (spr.speed || 1);
    const from = spot(k - 1), to = spot(k), dist = Math.abs(to - from), walk = dist / pace;
    // eslint-disable-next-line prefer-const -- (the year's recap's walk-in sets it, below)
    let moving = !spr.stays && !env.still && !AF.LOOP && ph < walk && dist >= 1, q = moving ? ph / walk : 1;
    let x = from + (to - from) * q, gone = dist * q, dir = to >= from ? 1 : -1;
    // (the year's recap: an animal of that year walking in from the scene's edge, web/recap.js)
    const walking = AF.recapWalk && AF.recapWalk(env, v, x, t);
    if (walking && walking.hide) return;
    if (walking) { x = walking.x; gone = walking.gone; dir = walking.dir; moving = true; }
    const steps = spr.walk || spr.frames.length, stride = spr.stride || Math.max(1, spr.frames[0][0].length * STRIDE);
    let frame = moving ? spr.frames[Math.floor(gone / stride) % steps] : restFrame(spr, env, t, i), dy = 0;
    // a rabbit hops rather than walks (and any that says so: `hop`): each hop a fixed length of
    // ground, the last one shorter
    const hop = v.key === 'rabbit' && spr.hop !== false ? { len: RABBIT_HOP_LEN, px: RABBIT_HOP_PX } : spr.hop;
    if (hop && moving) { frame = spr.frames[0]; dy = -Math.round(Math.abs(Math.sin(gone / (hop.len * env.u) * Math.PI)) * hop.px); }
    const flip = spr.stays ? false : facesLeft(spr, v.key) ? dir > 0 : dir < 0;  // face the way it last went
    // up close (a visit) it stands where the camera sees its spot, as much bigger as things there
    const at = AF.visitProject(env, x, baseY);
    if (!at) return;  // walked past
    const big = AF.visitK(null, at.k), fy = Math.round(at.y), x0 = Math.round(at.x - frame[0].length / 2), y0 = fy - frame.length + dy;
    AF.scaledAt(g, big, at.x, fy, () => {
      if (spr.trail) slimeTrail(g, env, t, x0, fy, frame[0].length, flip, i);
      paintSprite(g, frame, x0, y0, spr.pal, color, flip);
      // an environment may dress the animal up (it gets the frame as drawn, and which way it faces)
      const dress = AF.envOf(env).dressVisitor;
      if (dress) dress(g, env, { key: v.key, rows: frame, x0, y0, flip, facesLeft: facesLeft(spr, v.key) !== flip, color, t, moving });
    });
    const drawnHalf = Math.round(frame[0].length * big / 2);
    env.visitorBoxes.push({ v, x0: Math.round(at.x) - drawnHalf, y0: fy - frame.length * big, x1: Math.round(at.x) + drawnHalf, y1: fy });
  });
};
})();
