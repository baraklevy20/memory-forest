"""Draw the docs' panel, heatmap and layout pictures, docs/panel.png, docs/heatmap_features.png,
docs/heatmap_sceneries.png, docs/layout.png and docs/zoom.png, from this copy's scripts in headless Chrome, then the grid GIFs (dev/docs_grids.py).
Uses made-up history unless --collection is supplied.

    python3 dev/docs_pictures.py      (npm run docs-pictures)
    python3 dev/docs_pictures.py --only layout
    python3 dev/docs_pictures.py --only features
    python3 dev/docs_pictures.py --only zoom
    python3 dev/docs_pictures.py --collection /path/to/collection.anki2

panel.png: the pages' first picture, the panel as Anki shows it, kept basic: the forest by the lake,
with the animals of its first year, and its heatmap under it, visible streak labels, the current
streak's silver trophy and its next goal's flag; no tooltip open and no marked day (the feature
sheet shows those).
heatmap_features.png: the heatmap section's first picture, six labelled crops of the real panel, each
showing a feature: days Shift-selected and their trees lit, Streak view (one unbroken streak of almost
three years over its rows), the days shaded by pace with the shade's switch and key, the day an animal
came, the goal's flag, and a marked exam's countdown. Always on its own made-up history
(FEATURES_HISTORY, even with --collection): the crops need its long streak.
heatmap_sceneries.png: under it, one heatmap in every scenery, Plus too (tagged PLUS), two to a row,
each beside its picker picture, with its current trophy and flag and no other streak markers.
layout.png: Anki's deck list with a made-up Japanese deck (made up with --collection too), Chalkboard beside it
on the right and the heatmap Full width under them (Layout: One beside), arranged by the add-on's own web/core.js AF.arrange, at
twice the pixels (a Retina screen).
zoom.png: the zoom section's picture, the layout picture's forest by the lake zoomed in (ZOOM_NOTCHES of
the wheel over its middle) with the tree nearest the middle in front picked: its outline, and its day
under the forest with the arrows; at twice the pixels. Needs Chrome, and node with the dev packages.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib
import json
import os
import random
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ADDON, "tests"))
sys.path.insert(0, os.path.join(ADDON, "e2e"))

import fake_anki  # (the add-on as a package, without Anki: heatmap_look's imports are relative)
from render_page import CHROME

PK = fake_anki.PACKAGE
catalog = importlib.import_module(PK + ".catalog")
presets = importlib.import_module(PK + ".presets")
scene = importlib.import_module(PK + ".scene")
fake_forest = importlib.import_module(PK + ".fake_forest")
milestones = importlib.import_module(PK + ".milestones")
HL = importlib.import_module(PK + ".heatmap_look")

DOCS = os.path.join(ADDON, "docs")
PUPPETEER = os.path.join(ADDON, "node_modules", "puppeteer-core", "lib", "esm", "puppeteer", "puppeteer-core.js")
EVENING = dt.datetime(2026, 6, 1, 17, 0)  # (the lake in its golden hour)
PAGE_BG, PAGE_FG = "#2c2c2c", "#ddd"  # (Anki's dark page)
# the made-up history, in days ago: the current streak (the second-longest: silver under today),
# a shorter one (bronze), and an older, longer one (gold, so the flag waits ahead), with scattered
# days between and before. No start date: its day would wear the first seedling, one mark too many
HISTORY = 520
STREAKS = ((0, 139), (150, 209), (230, 409))
SCATTER = 0.35  # (the share of the days studied outside a streak)
SEED = 20261016
# heatmap_sceneries.png: every scenery some edition ships, Plus too, each in its own tile style, two
# to a row, read left to right (2026-11-09). The order is chosen to look good: the picker pictures
# alternate light and dark like a chessboard, and no two heatmaps side by side or one above the
# other share a hue. A new scenery takes a place that keeps both; one this copy doesn't have (the
# public repo has no Plus scenery files) is left out, and so is a seasonal one (only there for its week)
SCENERY_ORDER = ("golden_lake", "lanterns",
                 "aurora", "psychedelic",
                 "cherry_blossom", "starry_night",
                 "savanna_sundown", "coral_reef",
                 "misty_valley", "synthwave",
                 "chalkboard", "bamboo",
                 "midnight_fjord")
def _shown(key: str) -> bool:
    p = presets.by_key()[key]
    return not p.season and (p.environment == "natural" or os.path.exists(os.path.join(ADDON, "web", "envs", p.environment + ".js")))


SCENERIES = tuple(k for k in SCENERY_ORDER if _shown(k))
# the tile style a scenery shows here instead of its own: Aurora wears Contours (his call, 2026-11-09)
SCENERY_TILES = {"aurora": "contours"}
# each heatmap from the month three before today's, Timeline like the panel's, so the trophy and the
# flag ahead both show
SCENERY_MONTHS = 3
# the animals that take years, which the panel picture leaves out (as dev/make_gif.py HIDE does)
YEARS_AWAY = ("bear", "squirrel", "eagle", "cabin")


def history(length: int | None = None, streaks: tuple | None = None) -> dict:
    """The calendar's made-up days: reviews, time and each day's median seconds an answer (so Pace is
    there to pick, as in the add-on), oldest first, and the cards due ahead; `length` days of them
    with `streaks` (HISTORY and STREAKS unless given)."""
    length, streaks = length or HISTORY, streaks or STREAKS
    r = random.Random(SEED)
    today = dt.date.today()
    days, time, pace = [], [], []
    pr = random.Random(SEED + 1)  # (the paces' own: the days' reviews and the cards due stay as they were)
    for ago in range(length - 1, -1, -1):
        studied = any(a <= ago <= b for a, b in streaks) or (ago > streaks[0][1] + 10 and r.random() < SCATTER)
        if not studied:
            days.append(0)
            time.append(0)
            pace.append(None)
            continue
        weekday = (today - dt.timedelta(days=ago)).weekday()
        n = r.randint(90, 300) * (0.6 if weekday >= 5 else 1.0) * (1.8 if r.random() < 0.08 else 1.0)
        days.append(int(n))
        time.append(int(n * r.uniform(6, 11)))
        pace.append(round(time[-1] / max(1, days[-1]) * pr.uniform(0.75, 0.9), 1))  # (a median under the mean, as answers' times run)
    # the cards due ahead, over the whole range the soil's four shades split (calendar/history.js dueShade,
    # by the log of the busiest day ahead): a backlog thinning out, light weekends, a heavy day now
    # and then, a near-empty one here and there
    due = [260]
    for k in range(1, 366):
        base = 24 + 110 * 0.96 ** k
        if (today + dt.timedelta(days=k)).weekday() >= 5:
            base *= 0.25
        if k % 9 == 4:
            base *= 3.2
        n = r.randint(1, 3) if r.random() < 0.08 else int(base * r.uniform(0.6, 1.4))
        due.append(max(1, n))
    return {"start": (today - dt.timedelta(days=length - 1)).isoformat(), "days": days, "time": time, "answerTime": pace, "due": due}


REAL_DATA = None
REAL_HISTORY = None


def collection_data(path: str) -> None:
    """Read a consistent snapshot; never write to the user's collection."""
    global REAL_DATA, REAL_HISTORY
    import export_payload as export

    db = export.DB(":memory:")
    with closing(sqlite3.connect(Path(path).expanduser().resolve().as_uri() + "?mode=ro", uri=True)) as source:
        source.backup(db.con)
    try:
        rollover = int(db.scalar("select val from config where key = 'rollover'") or 4)
        cutoff = export.day_cutoff(rollover)
        today = export.sched_today(int(db.scalar("select crt from col")), cutoff, rollover)
        rows = export.study_log.load_rows(db, cutoff)
        forest = export.forest_data.merge_old(export.forest_data.build_forest(rows, cutoff, today, dt.datetime.now().timestamp()))
        REAL_DATA = {"trees": forest["trees"], "stats": forest["stats"], "merged": forest.get("merged"), "forestSeed": forest["forest_seed"]}
        reviews = export.study_log.load_day_reviews(db, cutoff, None)
        times = export.study_log.load_day_time(db, cutoff, None)
        oldest = max(reviews, default=0)
        REAL_HISTORY = {"start": export.study_log.day_date(oldest, cutoff).isoformat(),
                        "days": [reviews.get(a, 0) for a in range(oldest, -1, -1)],
                        "time": [times.get(a, 0) for a in range(oldest, -1, -1)],
                        "due": export.study_log.load_due(db, today, 366)}
    finally:
        db.con.close()


def mood_of(key: str) -> dict:
    p = presets.by_key()[key]
    return scene.choose_mood({"environment": p.environment, "landscape": p.landscape, "landmark": p.landmark,
                              "weather": p.weather, "time_of_day": p.time}, EVENING)


def calendar(mood: dict, marks: list, tiles: str | None = None, view: str = "timeline") -> dict:
    look = HL.page_look({"calendar_tiles": tiles} if tiles else {}, mood)
    return dict(REAL_HISTORY or history(), view=view, weekStart=1, shadeBy="reviews", animals=[], browse=False,
                marks=marks, free=[], daysOff=[], streakFromStart=False, look=look)


def script_tags(mood: dict, data: dict) -> str:
    files = [os.path.join(catalog.WEB, s) for s in catalog.SCRIPTS]
    files += [os.path.join(catalog.WEB, f) for f in catalog.scenery_files(mood)]
    files += [os.path.join(catalog.WEB, f) for f in data["calendar"]["look"].get("files", [])]
    tags = ""
    for f in dict.fromkeys(files):
        if f == os.path.join(catalog.WEB, "calendar", "paint.js"):
            # Screenshot presentation only: keep the real ranking, show just the current streak.
            script = Path(f).read_text()
            script = script.replace("for (const r of H.runs) {", "for (const r of [H.current].filter(Boolean)) {")
            script = script.replace("for (const [run, i] of H.podium) lane.push", "for (const [run, i] of H.podium) if (run === H.current) lane.push")
            tags += f"<script>{script}</script>"
        else:
            tags += f'<script src="file://{f}"></script>'
    return tags


def page(mood: dict, data: dict, width: int, extra_css: str = "", head: str = "", opts: dict | None = None) -> str:
    """The panel on Anki's dark page; `head` goes first (dev/post_gifs.py: its clock), `opts` to mount."""
    css = open(os.path.join(catalog.WEB, "forest.css"), encoding="utf-8").read()
    tags = script_tags(mood, data)
    return f"""<!doctype html><meta charset="utf-8">{head}<style>body {{ margin: 0; padding: 0; background: {PAGE_BG}; color: {PAGE_FG};
--fg: {PAGE_FG}; --fg-subtle: #999 }} #p {{ width: {width}px; padding: 24px 22px 10px }} {css} .af-cal-tip {{ display: none !important }} body.af-shot-tip .af-cal-tip:not([hidden]) {{ display: block !important; z-index: 9 }} .af-cal .af-cal-above {{ opacity: 1 }} {extra_css}</style>
<body class="nightMode night_mode"><div class="af-panel" id="p"></div><script>window.pycmd = () => false;</script>{tags}
<script>AnkiForest.mount(document.getElementById('p'), {json.dumps(data)}{', ' + json.dumps(opts) if opts else ''});</script>"""


def forest_data(mood: dict) -> dict:
    """Preview settings with the chosen forest and matching study statistics."""
    raw = open(os.path.join(HERE, "payload.js"), encoding="utf-8").read()
    data = json.loads(raw.split("=", 1)[1].strip().rstrip(";"))
    forest = fake_forest.make(150)
    stats = dict(forest["stats"], streak=STREAKS[0][1] + 1, longest_streak=STREAKS[2][1] - STREAKS[2][0] + 1)
    data.update(REAL_DATA or {"trees": forest["trees"], "stats": stats, "forestSeed": forest["forest_seed"]})
    return dict(data, visitors=[], anniversaries=[], events=[], journal="",
                mood=mood, animations=False, inAnki=True, maxWidth=756)


# the layout picture: a made-up deck list (name, indent, new, learn, due), the window's width in css
# px and its Forest width (the side column's)
# (long enough to stand about 80% of the forest's height beside it)
DECKS = (("Japanese", 0, 25, 7, 177), ("Kana", 1, 0, 0, 12), ("Kanji", 1, 10, 4, 63), ("Vocabulary", 1, 10, 2, 51),
         ("Grammar", 1, 5, 1, 14), ("Particles", 1, 0, 0, 6), ("Reading", 1, 0, 0, 11), ("Listening", 1, 0, 0, 8),
         ("Writing", 1, 0, 0, 12))
LAYOUT_WINDOW, LAYOUT_FOREST = 1440, 800
# its forest, as (first, last, every) in days ago: a tree only on the days new cards were learned,
# every few days lately (so the trees in front are grown, as in a real forest: a tree every day
# made a front row of saplings), more often a year and more back (old and ancient), and a break
# between (a pond)
LAYOUT_DAYS = ((1, 79, 7), (95, 330, 3), (430, 600, 2))
LAYOUT_STREAK = 146
# its caption's journal line (an animal of the forest's own) and its heatmap's view, as in the add-on
LAYOUT_JOURNAL = "A family of squirrels wandered in: you knew 10,000 cards well."
LAYOUT_VIEW = "by_year"
# where Anki's own stylesheets are, to look as it does (without them, plain stand-ins)
AQT_WEB = os.path.expanduser("~/Library/Application Support/AnkiProgramFiles/.venv/lib/python3.13/site-packages/_aqt/data/web")


def layout_forest() -> dict:
    """The layout picture's forest: a couple of years of made-up days (LAYOUT_DAYS), so some trees
    are old and ancient as in a real one, with the animals its numbers bring."""
    r = random.Random(SEED)
    ages = [ago for a, b, every in LAYOUT_DAYS for ago in range(a, b + 1, every)]
    trees, prev = [], None
    for ago in sorted(ages, reverse=True):
        t = fake_forest.tree(r, fake_forest.FAKE_TODAY - ago, ago)
        if prev is not None and prev - ago > fake_forest.BREAK_DAYS:
            t["gap"] = prev - ago - 1
        prev = ago
        trees.append(t)
    forest = fake_forest.make_forest(trees, LAYOUT_STREAK, LAYOUT_STREAK, len(trees) * fake_forest.FAKE_REVIEWS_PER_TREE, 186)
    stats = forest["stats"]
    stats["mature_cards"] = max(stats["mature_cards"], fake_forest.SQUIRREL_MATURE)
    return {"trees": forest["trees"], "stats": stats, "forestSeed": forest["forest_seed"], "visitors": milestones.for_page(fake_forest.visitors(stats))}


def layout_page(mood: dict, data: dict) -> str:
    """Anki's deck list as aqt/deckbrowser.py builds it (<center><table>decks</table><br>stats</center>),
    on its dark page in its card style (body.fancy), the panel first among the stats as panel.py puts it."""
    rows = "<tr><th colspan=5 align=start>Deck</th><th class=count>New</th><th class=count>Learn</th><th class=count>Due</th><th class=optscol></th></tr>"
    for i, (name, level, new, learn, due) in enumerate(DECKS):
        num = lambda n, cls: f"<td align=end>{f'<span class={cls}>{n}</span>' if n else ''}</td>"  # noqa: E731
        fold = "<a class=collapse>-</a>" if level == 0 and i == 0 else ""
        rows += (f"<tr class='deck' id='{i + 1}'><td class=decktd colspan=5>{'&nbsp;' * 6 * level}<span class=collapse>{fold}</span>"
                 f'<a class="deck" href=#>{name}</a></td>{num(new, "new-count")}{num(learn, "learn-count")}{num(due, "review-count")}'
                 "<td align=center class=opts></td></tr>")
    css = "".join(open(os.path.join(AQT_WEB, "css", f), encoding="utf-8").read() for f in ("webview.css", "deckbrowser.css")
                  if os.path.exists(os.path.join(AQT_WEB, "css", f)))
    forest_css = open(os.path.join(catalog.WEB, "forest.css"), encoding="utf-8").read()
    return f"""<!doctype html><html class="night-mode"><head><meta charset="utf-8"><style>{css}</style>
<style>body {{ margin: 0; padding: 28px 0 24px; background: {PAGE_BG}; color: {PAGE_FG}; font: 14px -apple-system, system-ui, sans-serif;
--fg: {PAGE_FG}; --fg-subtle: #999 }} td, th {{ padding: 4px 8px }} .new-count {{ color: #6ca3f4 }} .learn-count {{ color: #e57373 }}
.review-count {{ color: #63c463 }} {forest_css}</style></head>
<body class="nightMode night_mode fancy isMac"><center>
<table cellspacing=0 cellpadding=3>{rows}<tr class='top-level-drag-row'><td colspan='6'>&nbsp;</td></tr></table>
<br>
<div class="af-panel" id="p"></div><div id="studiedToday"><span>Studied 186 cards in 24 minutes today (7.7s/card)</span></div>
</center><script>window.pycmd = () => false;</script>{script_tags(mood, data)}
<script>AnkiForest.mount(document.getElementById('p'), {json.dumps(data)});</script></body></html>"""


SHOOT = r"""
import puppeteer from '%(puppeteer)s';
const jobs = %(jobs)s;
const b = await puppeteer.launch({ executablePath: %(chrome)s, headless: 'new', args: ['--disable-gpu', '--allow-file-access-from-files'] });
const p = await b.newPage();
p.on('pageerror', e => console.log('ERR', e.message));
for (const j of jobs) {
  await p.setViewport({ width: j.width, height: 1000, deviceScaleFactor: j.scale || 1 });
  await p.goto('file://' + j.page);
  await p.waitForSelector('.af-cal-canvas', { timeout: 15000 });
  await new Promise(r => setTimeout(r, 1500));
  const el = await p.$(j.shoot);
  if (j.fromMonth !== undefined) {
    const clip = await el.evaluate((e, month, pad) => {
      const r = e.getBoundingClientRect();
      const start = [...e.querySelectorAll(`.af-cal-months span[data-m="${month}"]`)].pop();
      if (!start) throw new Error('Comparison start month is outside the timeline');
      const x = Math.max(r.left, Math.floor(start.getBoundingClientRect().left) - pad);
      return { x, y: r.top, width: r.right - x, height: r.height };
    }, j.fromMonth, j.pad === undefined ? 2 : j.pad);
    await p.screenshot({ path: j.out, clip });
  } else {
    await el.screenshot({ path: j.out });
  }
}
await b.close();
"""


def shoot(jobs: list) -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False, encoding="utf-8") as f:
        f.write(SHOOT % {"puppeteer": PUPPETEER, "jobs": json.dumps(jobs), "chrome": json.dumps(CHROME)})
    try:
        run = subprocess.run(["node", f.name], capture_output=True, text=True, timeout=600)
    finally:
        os.unlink(f.name)
    print(run.stdout + run.stderr, end="")
    if run.returncode:
        raise SystemExit(run.returncode)


def label_font(size: int):
    from PIL import ImageFont
    for path in ("/System/Library/Fonts/SFNS.ttf", "/System/Library/Fonts/Helvetica.ttc", "/Library/Fonts/Arial.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def sceneries_picture(shots: dict, out: str) -> None:
    """Two to a row: each scenery's picker picture and name (a PLUS tag on those only Plus has),
    its heatmap beside it."""
    import editions
    from PIL import Image, ImageDraw
    base = editions.scenery("base")["presets"]
    thumb_w, thumb_h, gap, pad, col_gap, label_h = 192, 108, 14, 12, 28, 22
    cals = {k: Image.open(shots[k]) for k in SCENERIES}
    cell_w = thumb_w + gap + max(c.width for c in cals.values())
    row_h = max(max(c.height for c in cals.values()), thumb_h + label_h)
    rows = (len(SCENERIES) + 1) // 2
    sheet = Image.new("RGB", (pad * 2 + cell_w * 2 + col_gap, pad + rows * (row_h + pad)), PAGE_BG)
    draw, font, tag_font = ImageDraw.Draw(sheet), label_font(12), label_font(10)
    for i, key in enumerate(SCENERIES):
        x, y = pad + (i % 2) * (cell_w + col_gap), pad + (i // 2) * (row_h + pad)
        thumb = Image.open(os.path.join(ADDON, "settings", "scenery", f"{key}.png")).convert("RGB").resize((thumb_w, thumb_h), Image.NEAREST)
        mask = Image.new("L", thumb.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, thumb_w - 1, thumb_h - 1), radius=6, fill=255)
        sheet.paste(thumb, (x, y), mask)
        name = presets.by_key()[key].label
        draw.text((x, y + thumb_h + 4), name, fill="#bbbbbb", font=font)
        if key not in base:
            tx = x + draw.textlength(name, font=font) + 6
            draw.rounded_rectangle((tx, y + thumb_h + 4, tx + draw.textlength("PLUS", font=tag_font) + 8, y + thumb_h + 18), radius=4, fill="#4a4335")
            draw.text((tx + 4, y + thumb_h + 5), "PLUS", fill="#e8c872", font=tag_font)
        sheet.paste(cals[key], (x + thumb_w + gap, y))
    sheet.save(out, optimize=True)


# the heatmap section's feature sheet (heatmap_features.png): its own made-up history, a current streak
# of almost three years unbroken (Streak view's rows), the second-longest (silver under today), and,
# two months before it, an older and longer one (gold, so the flag waits ahead, two months on). Over
# a month apart (calendar/history.js BROKE_LATELY), so Streak view shows the current one alone
FEATURES_HISTORY = 2260
FEATURES_STREAKS = ((0, 1040), (1100, 2200))
# its forest: a tree on each day studied in the last FEATURES_TREES days, so the days selected light
# trees that are there
FEATURES_TREES = 230
# each crop is this wide, at the panel's own pixels (two to a row, as wide as the panel); its edges
# fade into the page this far, so what they cut reads as cut on purpose
CROP_W, CROP_FADE = 370, 22
# the sheet: its margin, the gap between crops, a label's line over each, in Nunito Bold (dev/fonts/,
# as the grid GIFs have it) in a soft white
SHEET_PAD, SHEET_GAP, LABEL_LINE, LABEL_PX, LABEL_FG = 12, 16, 26, 15, (236, 234, 228)
FONT = os.path.join(HERE, "fonts", "Nunito", "Nunito[wght].ttf")
# the panel's controls shown (they come with the pointer), and room under it for a tooltip
SHOWN_CSS = (".af-cog { display: none !important } .af-cal-acts, .af-cal-key, .af-cal-foot > .af-cal-shade { opacity: 1 !important;"
             " transition: none !important }")
FEATURES_CSS = SHOWN_CSS + " #p { padding-bottom: 110px } body.af-shot-tip .af-cal-tip:not([hidden]) { display: block !important }"

FEATURES_SHOOT = r"""
import puppeteer from '%(puppeteer)s';
import fs from 'fs';
const job = %(job)s;
const b = await puppeteer.launch({ executablePath: %(chrome)s, headless: 'new', args: ['--disable-gpu', '--allow-file-access-from-files'] });
const p = await b.newPage();
p.on('pageerror', e => console.log('ERR', e.message));
const wait = ms => new Promise(r => setTimeout(r, ms));
await p.setViewport({ width: 800, height: 1400 });
await p.goto('file://' + job.page);
await p.waitForSelector('.af-cal-canvas', { timeout: 15000 });
await wait(1500);
await p.evaluate(() => document.body.classList.add('af-shot-tip'));
// each step: a click by script (the view, the shade), the days by the keyboard (as page_check does),
// then the panel shot, with where its tooltip, the day's ring, the weeks and the footer are
for (const s of job.steps) {
  await p.evaluate(() => { if (document.activeElement) document.activeElement.blur(); });
  await p.keyboard.press('Escape');
  if (s.click) { await p.evaluate(q => document.querySelector(q).click(), s.click); await wait(500); }
  if (s.keys) {
    await p.evaluate(() => document.querySelector('.af-cal-canvas:not(.af-cal-past-weeks)').focus());
    for (const k of s.keys) {
      const [mod, key] = k.includes('+') ? k.split('+') : [null, k];
      if (mod) await p.keyboard.down(mod);
      await p.keyboard.press(key);
      if (mod) await p.keyboard.up(mod);
    }
    await wait(800);
    if (s.tipHas && !(await p.evaluate(m => { const t = document.querySelector('.af-cal-tip'); return !!t && !t.hidden && t.textContent.includes(m); }, s.tipHas)))
      throw new Error(s.out + ': no tooltip saying ' + s.tipHas);
  }
  const el = await p.$('#p');
  await el.screenshot({ path: s.out });
  const rects = await p.evaluate(() => {
    const base = document.querySelector('#p').getBoundingClientRect(), out = {};
    for (const [k, q] of Object.entries({ tip: '.af-cal-tip', ring: '.af-cal-hover', grid: '.af-cal-grid', foot: '.af-cal-foot', scene: '.af-scene' })) {
      const e = document.querySelector(q);
      if (!e || e.hidden || !e.getClientRects().length) continue;
      const r = e.getBoundingClientRect();
      out[k] = [r.left - base.left, r.top - base.top, r.right - base.left, r.bottom - base.top];
    }
    return out;
  });
  fs.writeFileSync(s.out + '.json', JSON.stringify(rects));
}
await b.close();
"""


def features_data(mood: dict) -> dict:
    """The panel on the feature sheet's history (FEATURES_*): a forest of a tree a day studied, its
    animals each on its day, and an exam on a Monday two weeks ahead."""
    hist = history(FEATURES_HISTORY, FEATURES_STREAKS)
    n = len(hist["days"])
    reviews = {n - 1 - i: v for i, v in enumerate(hist["days"])}
    r = random.Random(SEED)
    trees, prev = [], None
    for ago in sorted((a for a in range(FEATURES_TREES) if reviews[a]), reverse=True):
        t = fake_forest.tree(r, fake_forest.FAKE_TODAY - ago, ago)
        if prev is not None and prev - ago > fake_forest.BREAK_DAYS:
            t["gap"] = prev - ago - 1
        prev = ago
        trees.append(t)
    streak = FEATURES_STREAKS[0][1] + 1
    longest = FEATURES_STREAKS[1][1] - FEATURES_STREAKS[1][0] + 1
    forest = fake_forest.make_forest(trees, streak, longest, len(trees) * fake_forest.FAKE_REVIEWS_PER_TREE, 186)
    stats = dict(forest["stats"], streak=streak, longest_streak=longest)
    visitors = [v for v in fake_forest.visitors(stats) if v["key"] not in YEARS_AWAY]
    animals = milestones.for_page(milestones.animal_days(visitors, trees, reviews, fake_forest.FAKE_TODAY, True))
    monday = dt.date.today() + dt.timedelta(days=(7 - dt.date.today().weekday()) % 7 or 7)
    exam = {"day": (monday + dt.timedelta(days=14)).isoformat(), "icon": "exam", "name": "Exam"}
    look = HL.page_look({}, mood)
    cal = dict(hist, view="timeline", weekStart=1, shadeBy="reviews", animals=animals, browse=False, marks=[exam],
               free=[], daysOff=[], streakFromStart=False, look=look)
    data = dict(forest_data(mood), trees=trees, stats=stats, forestSeed=forest["forest_seed"],
                visitors=milestones.for_page(visitors), calendar=cal, showForest=True)
    data.pop("merged", None)
    return data


def features_steps(data: dict, tmp: str) -> list:
    """The panel's states the sheet crops: (name, step), each shot to tmp/<name>.png."""
    cal = data["calendar"]
    rabbit = next(a["ago"] for a in cal["animals"] if a["key"] == "rabbit")
    exam = (dt.date.fromisoformat(cal["marks"][0]["day"]) - dt.date.today()).days
    # (today's weekday's row, counted from the week's first day: up to Monday's, the top row)
    to_monday = (dt.date.today().weekday() - cal["weekStart"] + 1) % 7
    steps = {
        "rest": {},
        "streak": {"click": '[data-view="streak"]'},
        # (five weeks of August, their trees standing mid-forest, lit; the summary hidden in the crop)
        "select": {"click": '[data-view="timeline"]', "keys": ["Home"] + ["ArrowLeft"] * 10 + ["ArrowUp"] * 2 + ["Shift+ArrowLeft"] * 4},
        # (a Monday a week back: its tooltip over the weeks, clear of the footer's switch and key)
        "pace": {"click": '[data-by="median"]', "keys": ["Home", "ArrowLeft"] + ["ArrowUp"] * to_monday, "tipHas": "per answer"},
        "animal": {"click": '[data-by="reviews"]', "keys": ["Home"] + ["ArrowLeft"] * (rabbit // 7) + ["ArrowUp"] * (rabbit % 7), "tipHas": "rabbit"},
        "exam": {"keys": ["Home"] + ["ArrowDown"] * exam, "tipHas": "Exam in"},
    }
    return [dict(s, name=k, out=os.path.join(tmp, k + ".png")) for k, s in steps.items()]


def features_picture(tmp: str, out: str) -> None:
    """Six labelled crops of the panel's shots, three rows of two, on Anki's dark page."""
    from PIL import Image, ImageDraw, ImageFont
    shot = {k: Image.open(os.path.join(tmp, k + ".png")).convert("RGB") for k in ("rest", "streak", "select", "pace", "animal", "exam")}
    at = {k: json.load(open(os.path.join(tmp, k + ".png.json"), encoding="utf-8")) for k in shot}
    W = shot["rest"].width
    right = lambda k: int(min(W, at[k]["grid"][2] + 8))  # noqa: E731  (the weeks' right end, and a little)

    def around(k: str) -> tuple:
        """A crop round the tooltip and the day it is about, from the months' row down past the tooltip."""
        tip, ring, grid = at[k]["tip"], at[k]["ring"], at[k]["grid"]
        x0 = int(max(0, min(W - CROP_W, (min(tip[0], ring[0]) + max(tip[2], ring[2])) / 2 - CROP_W / 2)))
        return (x0, int(grid[1]) - 2, x0 + CROP_W, int(max(tip[3], grid[3])) + 6)

    g = at["rest"]["grid"]
    scene = at["select"]["scene"]
    sel_x0 = int(max(0, min(W - CROP_W, scene[0] + (scene[2] - scene[0]) * 0.18)))
    cells = [
        ("Shift-click days to light up their trees",
         [("select", (sel_x0, int(scene[1] + (scene[3] - scene[1]) * 0.33), sel_x0 + CROP_W, int(scene[1] + (scene[3] - scene[1]) * 0.71))),
          ("select", (sel_x0, int(g[1]) - 2, sel_x0 + CROP_W, int(g[3]) - 10))]),
        ("Streak view: your whole streak at once",
         # (from the rows' left end: each row's year, and the streak's length under the last)
         [("streak", (int(at["streak"]["grid"][0]) - 4, int(at["streak"]["grid"][1]) - 2,
                      int(at["streak"]["grid"][0]) - 4 + CROP_W, int(at["streak"]["grid"][3]) + 5))]),
        ("Shade the days by reviews, time or pace",
         [("pace", (int(min(W, at["pace"]["foot"][2] + 20)) - CROP_W, int(g[1]) - 2, int(min(W, at["pace"]["foot"][2] + 20)), int(at["pace"]["foot"][3]) + 4))]),
        ("The day each animal came", [("animal", around("animal"))]),
        ("A flag for your next goal", [("rest", (right("rest") - CROP_W, int(g[1]) - 2, right("rest"), int(g[3]) + 5))]),
        ("Right-click a day to mark an exam or a trip", [("exam", around("exam"))]),
    ]
    bg = PAGE_BG

    def cell(parts: list):
        ims = [shot[k].crop(box) for k, box in parts]
        h = sum(i.height for i in ims) + 6 * (len(ims) - 1)
        im = Image.new("RGB", (CROP_W, h), bg)
        y = 0
        for i in ims:
            im.paste(i, (0, y))
            y += i.height + 6
        mask = Image.new("L", im.size, 255)
        d = ImageDraw.Draw(mask)
        for x in range(CROP_FADE):
            a = int(255 * (x + 1) / (CROP_FADE + 1))
            d.line([(x, 0), (x, im.height)], fill=a)
            d.line([(im.width - 1 - x, 0), (im.width - 1 - x, im.height)], fill=a)
        return Image.composite(im, Image.new("RGB", im.size, bg), mask)

    crops = [cell(parts) for _label, parts in cells]
    rows = [crops[i:i + 2] for i in range(0, len(crops), 2)]
    row_h = [max(c.height for c in r) for r in rows]
    width = 2 * SHEET_PAD + 2 * CROP_W + SHEET_GAP
    sheet = Image.new("RGB", (width, 2 * SHEET_PAD + sum(row_h) + len(rows) * LABEL_LINE + (len(rows) - 1) * SHEET_GAP), bg)
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype(FONT, LABEL_PX)
    font.set_variation_by_axes([700])
    y = SHEET_PAD
    for r, row in enumerate(rows):
        for k, im in enumerate(row):
            x = SHEET_PAD + k * (CROP_W + SHEET_GAP)
            draw.text((x + 4, y + 17), cells[2 * r + k][0], fill=LABEL_FG, font=font, anchor="ls")
            # (each crop in the middle of its row's height: the taller one sets it)
            sheet.paste(im, (x, y + LABEL_LINE + (row_h[r] - im.height) // 2))
        y += LABEL_LINE + row_h[r] + SHEET_GAP
    sheet.save(out, optimize=True)


def features_shoot(tmp: str) -> None:
    """The feature sheet's shots, in one Chrome, then the sheet (docs/heatmap_features.png)."""
    lake = mood_of("golden_lake")
    data = features_data(lake)
    path = os.path.join(tmp, "features.html")
    with open(path, "w", encoding="utf-8") as f:
        # (the current streak's bracket and trophy alone, as on the panel picture: script_tags)
        f.write(page(lake, data, 756, FEATURES_CSS))
    job = {"page": path, "steps": features_steps(data, tmp)}
    with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False, encoding="utf-8") as f:
        f.write(FEATURES_SHOOT % {"puppeteer": PUPPETEER, "job": json.dumps(job), "chrome": json.dumps(CHROME)})
    try:
        run = subprocess.run(["node", f.name], capture_output=True, text=True, timeout=600)
    finally:
        os.unlink(f.name)
    print(run.stdout + run.stderr, end="")
    if run.returncode:
        raise SystemExit(run.returncode)
    features_picture(tmp, os.path.join(DOCS, "heatmap_features.png"))

# the zoom picture: the wheel's notches in, over the forest's middle (ZOOM_AIM, a share of its
# width and height): in among the trees, every one whole, and the ones behind still showing
ZOOM_NOTCHES, ZOOM_AIM = 7, (0.5, 0.55)
ZOOM_SHOOT = r"""
import puppeteer from '%(puppeteer)s';
const wait = ms => new Promise(r => setTimeout(r, ms));
const b = await puppeteer.launch({ executablePath: %(chrome)s, headless: 'new', args: ['--disable-gpu', '--allow-file-access-from-files'] });
const p = await b.newPage();
p.on('pageerror', e => console.log('ERR', e.message));
await p.setViewport({ width: 800, height: 1000, deviceScaleFactor: 2 });
await p.goto('file://' + %(page)s);
await wait(1500);
await (await p.$('#p .af-zoom')).click();
await wait(300);
const r = await p.evaluate(() => { const c = document.querySelector('#p canvas').getBoundingClientRect(); return [c.left, c.top, c.width, c.height]; });
await p.mouse.move(r[0] + r[2] * %(fx)s, r[1] + r[3] * %(fy)s);
for (let i = 0; i < %(notches)s; i++) { await p.mouse.wheel({ deltaY: -100 }); await wait(40); }
await wait(600);
// the front tree nearest the middle, clicked at the middle of its tap box (as web/hover.js has it)
const at = await p.evaluate(() => {
  const root = document.getElementById('p'), env = root.afEnv, c = root.querySelector('canvas').getBoundingClientRect(), k = c.width / env.W;
  const q = env.placed.filter(q => !q.it.pond && q.x > 0.2 * env.W && q.x < 0.8 * env.W && q.y < env.H)
    .sort((a, b) => Math.abs(a.x - env.W / 2) - Math.abs(b.x - env.W / 2) + (b.y - a.y) * 0.5)[0];
  return q && [c.left + q.x * k, c.top + (q.y - AnkiForest.STAGE_H[q.it.stage] * env.u * q.s / 2) * k];
});
if (!at) throw new Error('No tree to pick');
await p.mouse.click(at[0], at[1]);
await wait(900);
if (!(await p.evaluate(() => document.getElementById('p').afVisits.picked != null))) throw new Error('The tree was not picked');
await p.mouse.move(0, 0);
await wait(300);
await (await p.$('#p')).screenshot({ path: %(out)s });
await b.close();
"""


def zoom_shoot(tmp: str) -> None:
    """docs/zoom.png: the layout picture's forest (layout_forest) by the lake, zoomed in, a tree picked."""
    lake = mood_of("golden_lake")
    trees = layout_forest() if REAL_DATA is None else {}
    data = dict(forest_data(lake), **trees, calendar=calendar(lake, []), showForest=True, zoom=True)
    path = os.path.join(tmp, "zoom.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(page(lake, data, 756, SHOWN_CSS + " .af-cal { display: none }"))
    js = ZOOM_SHOOT % {"puppeteer": PUPPETEER, "chrome": json.dumps(CHROME), "page": json.dumps(path), "out": json.dumps(os.path.join(DOCS, "zoom.png")),
                       "fx": ZOOM_AIM[0], "fy": ZOOM_AIM[1], "notches": ZOOM_NOTCHES}
    with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False, encoding="utf-8") as f:
        f.write(js)
    try:
        run = subprocess.run(["node", f.name], capture_output=True, text=True, timeout=600)
    finally:
        os.unlink(f.name)
    print(run.stdout + run.stderr, end="")
    if run.returncode:
        raise SystemExit(run.returncode)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collection", help="Use your own review history and forest (read-only)")
    parser.add_argument("--only", choices=("heatmap", "features", "layout", "zoom"),
                        help="Draw only the panel and the heatmap pictures, only the feature sheet, only the layout picture, or only the zoom picture")
    args = parser.parse_args()
    if args.collection:
        collection_data(args.collection)
    lake = mood_of("golden_lake")
    with tempfile.TemporaryDirectory() as tmp:
        jobs = []
        if args.only == "zoom":
            zoom_shoot(tmp)
            print("docs/zoom.png")
            return
        if args.only == "features":
            features_shoot(tmp)
            print("docs/heatmap_features.png")
            return
        if args.only != "heatmap":
            # the layout: Chalkboard beside the deck list and its heatmap Full width under it (One beside), the page shot whole
            # with its margins, down to Anki's studied-today line
            board = mood_of("chalkboard")
            # (with --collection, your own forest and the animals its numbers bring; the decks stay made up)
            trees = layout_forest() if REAL_DATA is None else {"visitors": milestones.for_page(fake_forest.visitors(REAL_DATA["stats"]))}
            lay = dict(forest_data(board), **trees, calendar=dict(calendar(board, [], view=LAYOUT_VIEW), size={"width": "full", "fill": "more"}), showForest=True, maxWidth=LAYOUT_FOREST,
                       journal=LAYOUT_JOURNAL, sceneName=presets.by_key()["chalkboard"].label,
                       layout={"forest": "right", "heatmap": "below", "first": "forest"})
            path = os.path.join(tmp, "layout.html")
            with open(path, "w", encoding="utf-8") as f:
                f.write(layout_page(board, lay))
            jobs.append({"page": path, "width": LAYOUT_WINDOW, "scale": 2, "shoot": "body", "out": os.path.join(DOCS, "layout.png")})
        if args.only == "layout":
            shoot(jobs)
            print("docs/layout.png")
            return
        # the big picture, kept basic: the forest and its heatmap, with the streak labels unobstructed,
        # the heatmap's switches and key shown (they come with the pointer), and the animals its numbers
        # bring but those that take years (left for people to find, as in the GIFs); no tooltip and no
        # marked day (the feature sheet shows those)
        big = dict(forest_data(lake), calendar=calendar(lake, []), showForest=True)
        if REAL_DATA is None:
            big["visitors"] = [v for v in milestones.for_page(fake_forest.visitors(big["stats"])) if v["key"] not in YEARS_AWAY]
        path = os.path.join(tmp, "big.html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(page(lake, big, 756, SHOWN_CSS))
        jobs.append({"page": path, "width": 800, "shoot": "#p", "out": os.path.join(DOCS, "panel.png")})
        # the sceneries: the heatmap alone, with only the current trophy and flag revealed
        shots = {}
        first = (dt.date.today().month - 1 - SCENERY_MONTHS) % 12
        for key in SCENERIES:
            mood = mood_of(key)
            tiles = SCENERY_TILES.get(key)
            data = dict(forest_data(mood), calendar=calendar(mood, [], tiles), showForest=False, maxWidth=756)
            path = os.path.join(tmp, f"{key}.html")
            with open(path, "w", encoding="utf-8") as f:
                f.write(page(mood, data, 756, ".af-cal .af-cal-above { opacity: 1 } .af-cal-foot, .af-cal-notes { display: none }"))
            shots[key] = os.path.join(tmp, f"{key}.png")
            jobs.append({"page": path, "width": 800, "shoot": ".af-cal", "fromMonth": first,
                         "pad": 0 if tiles == "contours" else 2, "out": shots[key]})  # (Contours outlines the month before up to the cut)
        shoot(jobs)
        sceneries_picture(shots, os.path.join(DOCS, "heatmap_sceneries.png"))
        features_shoot(tmp)
        if not args.only:
            zoom_shoot(tmp)
    print("docs/panel.png, docs/heatmap_features.png, docs/heatmap_sceneries.png" + ("" if args.only else ", docs/layout.png, docs/zoom.png"))
    if not args.only:
        subprocess.run([sys.executable, os.path.join(HERE, "docs_grids.py")], check=True)


if __name__ == "__main__":
    main()
