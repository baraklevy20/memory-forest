"""What the way you study does to the forest, besides the trees themselves.

The Nature setting decides what missing days costs. Peaceful: nothing (a week away leaves a
pond). Wild: a day without reviews and smoke rises, a warning; from the second day in a row
a fire takes hold, a little more of the forest each day, and it burns until you have studied for a week again. Merciless:
a single day without reviews and an asteroid strikes; a new forest grows from its crater. Nothing of it is
remembered: it is all read from the days you studied, so changing the setting changes it
back and forth.

Peaceful only ever brings good things: a big day of learning leaves flowers, and a
songbird comes when a leech is cured. Wild and Merciless add the rest - leeches bring
crows, a week without new cards (while there are some left to learn) lets the grass grow tall, and a pile of overdue reviews
brings tumbleweeds, which blow away the day it is cleared.

Customize changes a level: each of those three marks on or off, and the days behind the asteroid,
the fire and the grass (rules). The numbers go back in time as the levels do: they are read
against every day you studied, each time.

Nothing here imports aqt, so it runs in the tests and the dev scripts. Days are counted
as `ago` (0 today, 1 yesterday, ...), as everywhere else in the forest.
"""

from __future__ import annotations

import zlib

if __package__:
    from .i18n import N_
    from .numeric import median
else:  # tests and dev scripts import this as a top-level module
    from i18n import N_
    from numeric import median

NATURE_LABELS = {"peaceful": N_("events.peaceful"), "wild": N_("events.wild"), "merciless": N_("events.merciless")}  # (shown with i18n.tx)
DEFAULT_NATURE = "peaceful"

# what each level means, for the settings dialog (what it costs, by name; the rest each
# level brings only as a hint: it is for the forest to show). Wild's and Merciless's words are
# plurals of their numbers (settings/forest_tab.nature_note), whatever Customize made of them;
# Peaceful's have none. The bad habits are spoken of only while one of them is on.
NATURE_NOTES = {
    "peaceful": N_("events.miss_a_day_nothing_is_lost"),
    "wild": N_("events.miss_n_days_in_a_row_smoke"),
    "merciless": N_("events.miss_n_days_of_reviews_an_asteroid"),
}
# said once, on its own line under Wild's and Merciless's, rather than in each of them
NATURE_SWITCH_NOTE = N_("events.switch_back_any_time_and_every")
BAD_HABITS_NOTE = N_("events.bad_habits_leave_marks_too")


def nature_level(value) -> str:
    """A setting's value, or the default if it isn't one of the levels."""
    return value if isinstance(value, str) and value in NATURE_LABELS else DEFAULT_NATURE


def calm(level: str) -> bool:
    """Whether this nature keeps the forest to the good things only (Peaceful)."""
    return level == "peaceful"


# how many days after a strike it is still news: the journal says so, the caption offers
# to play it again, and it plays by itself if it hasn't been seen
STRIKE_NEWS_DAYS = 7
# a crater has healed away this many days after its strike (asteroid.js's CRATER_GONE)
CRATER_GONE_DAYS = 400

# Wild's fire: it breaks out on the FIRE_FROM-th day in a row without reviews, and each day
# away from then on sets FIRE_PER_DAY of the forest burning, up to FIRE_MAX of it. It is out
# once you have studied on FIRE_HEAL_DAYS days since; staying away FIRE_FROM days again before
# that fans it up anew. Two days off (a weekend) pause it, no more.
FIRE_FROM, FIRE_PER_DAY, FIRE_MAX, FIRE_HEAL_DAYS = 3, 0.05, 0.5, 7

# A big learning day: at least BIG_DAY_JUMP times, and BIG_DAY_MORE cards more than, the
# most you learned on any day of the BIG_DAY_WINDOW days before it - once there are
# BIG_DAY_HISTORY days of learning to measure against.
BIG_DAY_WINDOW, BIG_DAY_JUMP, BIG_DAY_MORE, BIG_DAY_HISTORY = 14, 1.25, 2, 7

# The grass grows tall after STAGNANT_AFTER days without new cards, while you are still
# reviewing (some review within the last STAGNANT_REVIEWING days); it is at its tallest
# at STAGNANT_FULL.
STAGNANT_AFTER, STAGNANT_FULL, STAGNANT_REVIEWING = 7, 30, 3

# Review hell: more overdue reviews than REVIEW_HELL_TIMES your usual day's reviews (the
# median of the days you studied among the last REVIEW_HELL_USUAL_DAYS), and more than
# REVIEW_HELL_MIN, so a new deck's first backlog is no hell. The tumbleweeds are at their
# most at twice that.
REVIEW_HELL_TIMES, REVIEW_HELL_MIN, REVIEW_HELL_USUAL_DAYS = 2, 30, 30
# The backlog counts as cleared on the day you bring it down to nothing, if review hell was
# on within the BACKLOG_CLEARED_WITHIN days before.
BACKLOG_CLEARED_WITHIN = 7

# A leech is cured once its interval grows mature (study_log.CURED_IVL): its
# crow is gone, and a songbird sits on its tree for CURED_DAYS days.
CURED_DAYS = 7

# how far back a run of missed days is looked for
LOOKBACK_DAYS = 3660

# Customize (the settings dialog's page behind "Customize <level> ›"): the bad habits' marks, each
# on or off, and the numbers behind what a missed day costs and when the grass grows. The config
# keeps only what differs from the level's own (`nature_custom`), so a level picked is that level
# again; nothing of it is remembered beyond the config: it all reads the days you studied afresh.
MARKS = ("crows", "grass", "tumbleweeds")
# a level's own boxes, not marks: (the level it belongs to, its own value). Merciless's craters can be
# left undrawn: the asteroid still strikes and the forest still starts again, only no scar is left
LEVEL_BOXES = {"craters": ("merciless", True)}
# key: (the level it belongs to, or None for every level's, its own value, lowest, highest)
NUMBERS = {
    "strike_after": ("merciless", 1, 1, 14),       # days missed in a row before the asteroid strikes
    "fire_from": ("wild", FIRE_FROM, 1, 14),       # the day missed in a row the fire breaks out on
    "fire_heal": ("wild", FIRE_HEAL_DAYS, 1, 30),  # days of study that put it out
    "grass_after": (None, STAGNANT_AFTER, 3, 60),  # days without new cards before the grass grows
}


def own_rules(level: str) -> dict:
    """What a level is, as Customize shows it: its marks and its numbers."""
    out = {m: not calm(level) for m in MARKS}
    out.update({key: own for key, (_level, own) in LEVEL_BOXES.items()})
    out.update({key: own for key, (_level, own, _lo, _hi) in NUMBERS.items()})
    return out


def custom_values(level: str, raw) -> dict:
    """The part of `raw` (the config's `nature_custom`) that is a real change to `level`: known
    keys only, marks as booleans, numbers as whole numbers in their range, and none that are the
    level's own anyway (or that the level has no use for: Wild's fire on Merciless)."""
    own, out = own_rules(level), {}
    if not isinstance(raw, dict):
        return out
    for key, value in raw.items():
        if key in MARKS:
            if isinstance(value, bool) and value != own[key]:
                out[key] = value
        elif key in LEVEL_BOXES:
            if LEVEL_BOXES[key][0] == level and isinstance(value, bool) and value != own[key]:
                out[key] = value
        elif key in NUMBERS:
            belongs, _own, lo, hi = NUMBERS[key]
            if belongs not in (None, level) or type(value) is not int or not lo <= value <= hi:
                continue
            if value != own[key]:
                out[key] = value
    return out


def rules(level: str, raw=None) -> dict:
    """The level with its Customize changes (`raw`, the config's `nature_custom`) on top."""
    return dict(own_rules(level), **custom_values(level, raw))


def missed_now(review_days: set) -> int:
    """Days in a row without reviews up to now, counting today while it has none yet."""
    run = 0
    while run < LOOKBACK_DAYS and run not in review_days:
        run += 1
    return run


def _runs(review_days: set, oldest: int) -> list:
    """(oldest missed day, newest missed day) for each run of days without reviews,
    oldest first. Today is left out: it is not over yet."""
    out, start = [], None
    for d in range(oldest, 0, -1):
        if d in review_days:
            if start is not None:
                out.append((start, d + 1))
            start = None
        elif start is None:
            start = d
    if start is not None:
        out.append((start, 1))
    return out


def strikes(review_days: set, after: int = 1) -> list:
    """The days Merciless's asteroid struck, oldest first: the `after`-th day of each run of
    days without reviews since you first studied (the first, unless Customize says otherwise) -
    one strike a run, however long, and none for a run shorter than that."""
    if not review_days:
        return []
    return [start - (after - 1) for start, end in _runs(review_days, min(max(review_days), LOOKBACK_DAYS))
            if start - end + 1 >= after]


def _streak_before(review_days: set, ago: int) -> int:
    """The run of review days that ended just before the break containing `ago`."""
    d = ago
    while d not in review_days and d < LOOKBACK_DAYS:
        d += 1
    run = 0
    while d + run in review_days:
        run += 1
    return run


def _wipe(trees: list, hits: list, review_days: set) -> tuple:
    """What strikes on the days in `hits` (oldest first) leave: each takes every tree
    planted from the one before it up to its own day. Returns the craters (one per strike
    that took anything and hasn't healed away, see CRATER_GONE_DAYS: its day, the trees it
    took, the streak it ended), oldest first, the latest of them with the trees it took (for
    replaying it), and the trees still standing."""
    craters, latest, prev = [], None, None
    for ago in hits:
        lost = [t for t in trees if t["ago"] >= ago and (prev is None or t["ago"] < prev)]
        prev = ago
        if lost:  # nothing had grown since the last one: no crater, nothing to replay
            latest = {"ago": ago, "lost": len(lost), "streak": _streak_before(review_days, ago), "before": lost}
            if ago <= CRATER_GONE_DAYS:
                craters.append({k: v for k, v in latest.items() if k != "before"})
    kept = [t for t in trees if not hits or t["ago"] < hits[-1]]
    if hits and kept and kept[0].get("gap"):
        # the break that struck is marked by its crater: no pond for it in the new forest
        kept[0] = {k: v for k, v in kept[0].items() if k != "gap"}
    return craters, latest, kept


def merciless(trees: list, review_days: set, hold: frozenset = frozenset(), after: int = 1) -> dict:
    """What Merciless does to this forest: a strike for every run of missed days, and the
    forest starts again after the latest. Strikes on the days in `hold` don't come (yet:
    the review log may not be all there, another device's reviews still on their way).

    Returns `trees` (only those planted since the last strike), `craters` (every strike's
    still to be seen, oldest first), `latest` (the last strike's crater, see _wipe, or None) and `doom`
    (the asteroid on its way: on each day of a run without reviews, today counted while it has none
    yet, until it strikes as the `after`-th of them ends - `missed` days of `grace`, `left` days after
    today before it strikes; the page draws it nearer as `missed` comes to `grace`).
    """
    hits = [d for d in strikes(review_days, after) if d not in hold]
    craters, latest, kept = _wipe(trees, hits, review_days)
    doom, missed = None, missed_now(review_days)
    if review_days and 0 not in review_days and 1 <= missed <= after:
        doom = {"missed": missed, "grace": after, "left": after - missed}
    return {"hits": hits, "trees": kept, "craters": craters, "latest": latest, "doom": doom}


def fire_state(review_days: set, fire_from: int = FIRE_FROM, heal: int = FIRE_HEAL_DAYS) -> dict | None:
    """Wild's fire as the days studied leave it (see FIRE_*): the `share` of the forest
    burning, the days studied since (`healed`), the longest run `missed` that fanned it,
    `began` (the first missed day, as `ago`) and `epoch` (how many days you had studied
    before it: the same every day, to pick the same trees by), `news` on the days you come
    back to it, and `out` if today is the day it went out. None when nothing is burning.
    `fire_from` and `heal` are FIRE_FROM and FIRE_HEAL_DAYS, or what Customize made of them."""
    if not review_days:
        return None
    share, healed, run, missed, began, epoch, out = 0.0, 0, 0, 0, None, 0, False
    for d in range(min(max(review_days), LOOKBACK_DAYS), -1, -1):
        if d in review_days:
            run = 0
            if share:
                healed += 1
                if healed >= heal:
                    share, out = 0.0, d == 0
        elif d:  # (today is not over: it is no day missed yet)
            run += 1
            out = False
            if run >= fire_from:
                if not share:  # a new fire: the forest that stood when the break began
                    began = d + run - 1
                    epoch = sum(1 for x in review_days if x > began)
                    missed = 0
                share = min(FIRE_MAX, max(share, FIRE_PER_DAY * (run - fire_from + 1)))
                healed, missed = 0, max(missed, run)
    if not share and not out:
        return None
    # news on the days you come back to it: until you have studied, and that day itself
    news = bool(share) and (healed == 0 or (healed == 1 and 0 in review_days))
    return {"share": share, "healed": healed, "missed": missed, "began": began, "epoch": epoch, "out": out, "news": news}


def smoke_state(review_days: set, fire_from: int = FIRE_FROM, heal: int = FIRE_HEAL_DAYS) -> dict | None:
    """Wild's warning: after fire_from - 1 days missed in a row, while today has no reviews
    yet, smoke rises from the trees that catch fire if today goes by too - `began` and `epoch` as
    fire_state has them for that fire, so it is the same trees. None when there is no fire
    to warn of (it only warns of a new one, not of one already burning fanned up)."""
    run = missed_now(review_days) - 1  # the days before today, missed in a row
    if not review_days or run != fire_from - 1 or fire_state(review_days, fire_from, heal):
        return None
    return {"began": run, "epoch": sum(1 for x in review_days if x > run)}


def _fire_lot(trees: list, share: float, began: int, epoch: int, limit: int | None) -> set:
    """The ids of the trees a fire of `share` takes: among the trees that stood when the break
    began - of the newest `limit`, the ones drawn one by one - picked by lot, the same ones
    every day of it."""
    pool = [t for t in (trees[-limit:] if limit else trees) if t["ago"] > began]
    n = min(len(pool), max(1, round(share * len(pool)))) if pool else 0
    lot = lambda t: zlib.crc32(f"fire|{t.get('seed', t['ago'])}|{epoch}".encode())  # noqa: E731
    return {id(t) for t in sorted(pool, key=lot)[:n]}


def set_fire(trees: list, review_days: set, limit: int | None = None, fire_from: int = FIRE_FROM,
             heal: int = FIRE_HEAL_DAYS) -> tuple:
    """The trees with Wild's fire on them, and what the page says of it (or None): each
    burning tree copied with `burn`, 1 while it blazes and less each day you study, down to
    nothing when it is out. The fire takes FIRE_* of the trees (see _fire_lot). The day
    before one breaks out, the trees it will take are copied with `smoke` instead, and the
    page is told `smoke`, and `from` and `heal`, the days the fire breaks out on and the days of
    study that put it out. The trees given are left alone (they may be cached)."""
    st = fire_state(review_days, fire_from, heal)
    if st is None:
        warn = smoke_state(review_days, fire_from, heal)
        if warn is None:
            return trees, None
        smoking = _fire_lot(trees, FIRE_PER_DAY, warn["began"], warn["epoch"], limit)
        info = {"left": 0, "trees": 0, "missed": fire_from - 1, "began": warn["began"], "out": False, "news": False,
                "smoke": len(smoking), "from": fire_from, "heal": heal}
        return [dict(t, smoke=1) if id(t) in smoking else t for t in trees], info
    info = {"left": 0, "trees": 0, "missed": st["missed"], "began": st["began"], "out": st["out"], "news": st["news"], "smoke": 0,
            "from": fire_from, "heal": heal}
    if not st["share"]:
        return trees, info
    burning = _fire_lot(trees, st["share"], st["began"], st["epoch"], limit)
    burn = round(1 - st["healed"] / heal, 3)
    info.update(left=heal - st["healed"], trees=len(burning))
    return [dict(t, burn=burn) if id(t) in burning else t for t in trees], info


# The Debug tab's timeline passes days on the test forest, each step so many days of one
# kind: studying (reviews and new cards), reviewing only, or away (neither). Between them,
# things happen on the day they are reached: a card turns into a leech, or a leech is cured.
TIMELINE_KINDS = ("study", "review", "away")
TIMELINE_HAPPENINGS = ("leech", "cure")
TIMELINE_MAX_DAYS, TIMELINE_MAX_HAPPENINGS = 3650, 50


def timeline_steps(raw) -> list:
    """The timeline's steps as the config holds them, [kind, how many] each - days, or
    times it happened - keeping only those that make sense (older versions kept strikes
    and bare numbers)."""
    out, total = [], 0
    for step in raw if isinstance(raw, list) else []:
        if not (isinstance(step, list) and len(step) == 2 and type(step[1]) is int):
            continue
        if step[0] in TIMELINE_KINDS:
            n = min(step[1], TIMELINE_MAX_DAYS - total)  # never more days than it holds
            total += max(0, n)
        elif step[0] in TIMELINE_HAPPENINGS:
            n = min(step[1], TIMELINE_MAX_HAPPENINGS)
        else:
            continue
        if n > 0:
            out.append([step[0], n])
    return out


def timeline_days(steps: list) -> tuple:
    """The days the timeline's `steps` pass, as (how many, the days with new cards, the
    days with reviews, and what happened when: (kind, day, how many times) in order), each
    day as `ago`. Every step's days are over: today is the day after the last of them, and
    goes on as it did - with reviews, unless you were away - so a day away is a whole day
    missed, as Nature counts it. What happens, happens on the next day to come (today,
    after the last step)."""
    days = [s for s in steps if s[0] in TIMELINE_KINDS]
    span = sum(n for _kind, n in days)
    ago, new, reviewed, happened = span, [], set(), []
    for kind, n in steps:
        if kind in TIMELINE_HAPPENINGS:
            happened.append((kind, ago, n))
            continue
        for _ in range(n):
            if kind != "away":
                reviewed.add(ago)
            if kind == "study":
                new.append(ago)
            ago -= 1
    if days and days[-1][0] != "away":
        reviewed.add(0)
    return span, new, reviewed, happened


def mark_big_days(trees: list) -> list:
    """The trees, each whose day was a big jump in new cards (see BIG_DAY_*) copied with
    `big`: what it beat, the most in the two weeks before. The trees given are left alone
    (they may be cached)."""
    out = []
    # oldest first, as forests are: the days before a tree are the few just before it in the
    # list, so the window is found walking back from it (scanning every older tree for each
    # one took most of a second on a forest of thousands, at every redraw)
    oldest_first = all(a["ago"] > b["ago"] for a, b in zip(trees, trees[1:]))
    for i, t in enumerate(trees):
        t = {k: v for k, v in t.items() if k != "big"}
        new = t.get("new", t["n"])  # (a tree that holds a day's study says how many of its cards were new)
        if i >= BIG_DAY_HISTORY:
            if oldest_first:
                window, j = [], i - 1
                while j >= 0 and trees[j]["ago"] <= t["ago"] + BIG_DAY_WINDOW:
                    window.append(trees[j].get("new", trees[j]["n"]))
                    j -= 1
            else:
                window = [u.get("new", u["n"]) for u in trees[:i] if t["ago"] < u["ago"] <= t["ago"] + BIG_DAY_WINDOW]
            best = max(window, default=0)
            if best and new >= best * BIG_DAY_JUMP and new >= best + BIG_DAY_MORE:
                t["big"] = best
        out.append(t)
    return out


def stagnation(trees: list, review_days: set, after: int = STAGNANT_AFTER, learned: int | None = None) -> float:
    """0, or how tall the grass has grown (up to 1) after weeks without new cards: from the
    `after`-th day (STAGNANT_AFTER, or what Customize made of it), at its tallest as many days
    later as STAGNANT_FULL is after STAGNANT_AFTER. `learned`: the last day new cards were studied,
    where a tree needs more than one (None: the last tree's)."""
    if not trees or not any(d in review_days for d in range(STAGNANT_REVIEWING)):
        return 0.0  # not reviewing either: that is a break, not coasting
    idle = trees[-1]["ago"] if learned is None else learned
    if idle < after:
        return 0.0
    return min(1.0, (idle - after + 1) / (STAGNANT_FULL - STAGNANT_AFTER + 1))


def usual_reviews(day_counts: list) -> float:
    """Your usual day's reviews: the median of the counts of the days you studied."""
    counts = [n for n in day_counts if n > 0]
    return float(median(counts)) if counts else 0.0


def review_hell(overdue: int, usual: float) -> float:
    """0, or how deep in review hell (up to 1) this many overdue reviews put you."""
    limit = max(REVIEW_HELL_MIN, REVIEW_HELL_TIMES * usual)
    if overdue <= limit:
        return 0.0
    return min(1.0, overdue / limit - 1)


def backlog_cleared(overdue: int, today: int, hell_day: int | None, cleared_day: int | None) -> bool:
    """Whether today is the day a backlog was cleared: nothing overdue, review hell on (at
    `hell_day`, the last day it was) within BACKLOG_CLEARED_WITHIN days, and not already
    cleared since. `today`, `hell_day` and `cleared_day` are the scheduler's day numbers."""
    if cleared_day == today:
        return True
    return (overdue == 0 and hell_day is not None and 0 <= today - hell_day <= BACKLOG_CLEARED_WITHIN
            and (cleared_day is None or cleared_day < hell_day))


def marks(r: dict) -> dict:
    """The bad habits' marks on and off, for the page (which leaves out what is off)."""
    return {m: bool(r[m]) for m in MARKS}


def calm_trees(trees: list) -> list:
    """The trees without their crows, for Peaceful. The trees given are left alone (they
    may be cached)."""
    return [{k: v for k, v in t.items() if k != "leeches"} if t.get("leeches") else t for t in trees]
