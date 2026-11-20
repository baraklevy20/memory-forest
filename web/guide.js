/* Memory Forest — the field guide: every milestone's animal, row by row as each kind of milestone
 * brings them, opened from the caption's "28 visitors" on a card of its own over it. Those that came in their colours (a dot by one new this week), the
 * next in each row a silhouette in the card's ink with how far it is, the rest small dots (a "+N"
 * past a few), the surprises a pixel "?". A click on one that came hides it from the forest, or shows it again. Dressed as the tooltips are (dark on a light page, beige on a dark one): small labels in
 * their soft colour, the animals the only colour. */
(function () {
'use strict';
const AF = window.AnkiForest;
const { esc, canBrowse, send } = AF.u;
// every animal at one pixel size, so a mouse stays smaller than a stag
const SCALE = 2;
// at most this many marks for a row's later milestones: past it, that many less one and a "+N"
const LATER_MAX = 5;
// a newcomer (its dot) for this many days
const NEW_DAYS = 7;

/* (its fullest frame: the badger out of its sett, the mole out of its hill, not the empty mound) */
const fullest = spr => spr.frames.reduce((a, f) => (f.join('').replace(/[.vV]/g, '').length > a.join('').replace(/[.vV]/g, '').length ? f : a), spr.frames[0]);
/* the surprise's "?", drawn in pixels as the animals are (a font's "?" in a box read as a missing glyph) */
const ASK = { frames: [['.###.', '#...#', '....#', '...#.', '..#..', '.....', '..#..']], pal: {} };
// (its empty and water rows trimmed off the bottom: every animal, and the "?", on the same ground)
const solid = row => /[^.vV]/.test(row);
function spriteCanvas(spr, shadow) {
  const rows = fullest(spr).slice(); while (rows.length > 1 && !solid(rows[rows.length - 1])) rows.pop();
  const h = rows.length, w = Math.max(...rows.map(r => r.length)), k = SCALE;
  const c = document.createElement('canvas'); c.width = w * k; c.height = h * k; c.className = 'af-guide-art';
  const g = c.getContext('2d');
  rows.forEach((row, y) => { for (let x = 0; x < row.length; x++) { const ch = row[x]; if (ch === '.' || ch === 'v' || ch === 'V') continue;
    g.fillStyle = shadow || spr.pal[ch] || '#000'; g.fillRect(x * k, y * k, k, k); } });
  return c;
}

/* the guide, built for this page's numbers, on a card of its own dressed as the tooltips are, over
 * the caption (or under it, with no room above), wherever the forest stands; × , Esc or a click
 * anywhere else closes it. What is pointed at is said on its last line (a tooltip on a tooltip read
 * as clutter). */
let openGuide = null, themeWatch = null;
AF.toggleGuide = function (root, data) {
  if (openGuide) { const was = openGuide; closeGuide(); if (was.root === root) return; }
  const guide = data.guide; if (!guide) return;
  const have = new Map((data.visitors || []).map(v => [v.key, v]));
  const box = document.createElement('div'); box.className = 'af-guide';
  box.setAttribute('role', 'dialog'); box.tabIndex = -1;
  if (root.closest('.af-rtl') || (data.i18n && data.i18n.dir === 'rtl')) box.dir = 'rtl';
  // (in the page before the rows, so the card's colours can be read for the silhouettes; a theme
  // switch closes it rather than leave them in the old ink)
  document.body.append(box);
  if (!themeWatch) themeWatch = AF.u.onTheme(closeGuide);
  const ink = name => window.getComputedStyle(box).getPropertyValue(name).trim() || 'rgba(128,128,128,0.6)';
  const ghost = ink('--af-tip-line'), faint = ink('--af-tip-faint');
  const total = guide.rows.reduce((n, r) => n + r.items.length, 0);
  box.innerHTML = `<div class="af-guide-head"><b>${esc(AF.t('guide.title'))}</b>`
    + `<span class="af-meta">${esc(guide.count + ' / ' + total)}</span>`
    + `<button class="af-guide-close" aria-label="${esc(AF.t('guide.close'))}">×</button></div>`;
  const say = document.createElement('div'); say.className = 'af-guide-say';
  const next = new Map(guide.rows.flatMap(r => r.items).filter(it => it.state === 'next').map(it => [it.key, it]));
  // (at rest only the nearest: three wrapped in German and French and set the card's width)
  const first = guide.next.map(k => next.get(k)).find(Boolean);
  const atRest = first ? `<span class="af-guide-key">${esc(AF.t('guide.coming_next'))}</span><b>${esc(first.name)}</b> · ${esc(first.more)}` : '';
  say.innerHTML = atRest || '&nbsp;';
  const rows = document.createElement('div'); rows.className = 'af-guide-rows';
  const hover = (el, words) => {
    el.addEventListener('mouseenter', () => { say.innerHTML = words(); });
    el.addEventListener('focus', () => { say.innerHTML = words(); });
    el.addEventListener('mouseleave', () => { say.innerHTML = atRest || '&nbsp;'; });
    el.addEventListener('blur', () => { say.innerHTML = atRest || '&nbsp;'; });
  };
  for (const row of guide.rows) {
    const line = document.createElement('div'); line.className = 'af-guide-row';
    line.innerHTML = `<span class="af-guide-label">${esc(guide.labels[row.row])}</span>`;
    const cells = document.createElement('span'); cells.className = 'af-guide-cells';
    const later = row.items.filter(it => it.state === 'later').length;
    let laterShown = 0;
    for (const it of row.items) {
      if (it.state === 'later' && later > LATER_MAX && ++laterShown >= LATER_MAX) {
        if (laterShown === LATER_MAX) {
          const more = document.createElement('span'); more.className = 'af-guide-more'; more.tabIndex = 0; more.dir = 'ltr';  // ("+3", not "3+", in Hebrew and Arabic)
          more.textContent = '+' + (later - LATER_MAX + 1);
          hover(more, () => esc(AF.t('guide.still_to_come'))); cells.append(more);
        }
        continue;
      }
      const cell = document.createElement('span'); cell.className = 'af-guide-cell af-guide-' + it.state;
      const spr = AF.VISITOR_SPRITES[it.key], v = have.get(it.key);
      let words = '';
      cell.tabIndex = 0;
      if (it.state === 'have' && spr) {
        const pic = document.createElement('span'); pic.className = 'af-guide-pic';
        pic.append(spriteCanvas(spr)); cell.append(pic);
        if (v && (v.new || (typeof v.since === 'number' && v.since < NEW_DAYS))) { const dot = document.createElement('i'); dot.className = 'af-guide-dot'; pic.append(dot); }
        const about = `<b>${esc(v ? v.name : '')}</b> · ${esc(v ? v.stayed : '')}`;
        // a click hides it from the forest, or shows it again (kept in the config: actions.py hide_visitor)
        const hides = canBrowse() && !data.testForest;
        const hidden = () => (data.hiddenVisitors || []).includes(it.key);
        const show = () => {
          cell.classList.toggle('af-guide-hidden', hidden());
          words = about + (hides ? `<br><span class="af-hint">${esc(hidden() ? AF.t('guide.hidden_click_to_show') : AF.t('guide.click_to_hide'))}</span>` : '');
        };
        show();
        if (hides) {
          cell.classList.add('af-click'); cell.setAttribute('role', 'button');
          const flip = () => {
            const off = !hidden();
            data.hiddenVisitors = (data.hiddenVisitors || []).filter(k => k !== it.key).concat(off ? [it.key] : []);
            send(`${data.channel}:hide_visitor:${it.key}:${off ? 1 : 0}`);
            show(); say.innerHTML = words;
            if (root.afRebuild) root.afRebuild();
          };
          cell.addEventListener('click', flip);
          cell.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); flip(); } });
        }
      } else if (it.state === 'next' && spr) {
        cell.append(spriteCanvas(spr, ghost));
        const bar = document.createElement('i'); bar.className = 'af-guide-bar'; bar.style.setProperty('--done', Math.round(it.done * 100) + '%'); cell.append(bar);
        words = `<b>${esc(it.name)}</b> · ${esc(it.more)}`;
      } else if (it.state === 'surprise') {
        cell.append(spriteCanvas(ASK, faint)); words = esc(AF.t('guide.a_surprise'));
      } else words = esc(AF.t('guide.still_to_come'));
      hover(cell, () => words);
      cells.append(cell);
    }
    line.append(cells); rows.append(line);
  }
  box.append(rows, say);
  box.querySelector('.af-guide-close').addEventListener('click', closeGuide);
  const anchor = () => itemOf(root) || root.querySelector('.af-meta') || root;
  // (its width set once, as it first came out: the last line, changing as the pointer moves over
  // the animals, wraps inside it rather than widening it for a moment)
  box.style.width = Math.ceil(box.getBoundingClientRect().width) + 'px';
  place(box, anchor());
  const outside = e => { if (!box.contains(e.target) && !(e.target.closest && e.target.closest('.af-meta'))) closeGuide(); };
  const key = e => { if (e.key === 'Escape') closeGuide(); };
  const again = () => place(box, anchor());
  document.addEventListener('pointerdown', outside, true);
  document.addEventListener('keydown', key);
  window.addEventListener('resize', again);
  openGuide = { root, box, off: () => { document.removeEventListener('pointerdown', outside, true); document.removeEventListener('keydown', key); window.removeEventListener('resize', again); } };
  box.focus({ preventScroll: true });
};
/* the caption's "28 visitors" (its click is the guide's, AF.guideItem) */
function itemOf(root) {
  const i = (root.afCaptionActs || []).findIndex(f => f && f.guide);
  return i < 0 ? null : root.querySelector(`.af-meta [data-act="${i}"]`);
}
function closeGuide() {
  if (!openGuide) return;
  openGuide.off(); openGuide.box.remove(); openGuide = null;
}
/* over what opened it, centred on it and kept in the window (under it when there is no room above) */
const GAP = 8, EDGE = 8;
function place(box, anchor) {
  const r = anchor.getBoundingClientRect(), w = box.offsetWidth, h = box.offsetHeight;
  const left = Math.max(EDGE, Math.min(r.left + r.width / 2 - w / 2, window.innerWidth - w - EDGE));
  let top = r.top - h - GAP;
  if (top < EDGE) top = Math.min(r.bottom + GAP, window.innerHeight - h - EDGE);
  box.style.left = Math.round(left) + 'px'; box.style.top = Math.round(Math.max(EDGE, top)) + 'px';
}

/* the caption's item: how many came, the next few in its tooltip, a click for the guide */
AF.guideItem = function (data) {
  const guide = data.guide; if (!guide || !guide.count) return null;
  const next = new Map(guide.rows.flatMap(r => r.items).filter(it => it.state === 'next').map(it => [it.key, it]));
  const open = root => AF.toggleGuide(root, data);
  open.guide = true;
  open.hint = () => {
    const lines = guide.next.map(k => next.get(k)).filter(Boolean).map(it => `${esc(it.name)}: ${esc(it.more)}`);
    return (lines.length ? `<br><br>${esc(AF.t('guide.coming_next'))}<br>${lines.join('<br>')}` : '')
      + `<br><span class="af-hint">${esc(AF.t('guide.click_to_see_them_all'))}</span>`;
  };
  return [AF.tn('guide.n_visitors', guide.count), AF.t('guide.the_animals_your_study_brought'), open];
};
})();
