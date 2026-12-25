"""Turn a collection's cards and review log into forest trees.

One tree per Anki day on which new cards were first studied, unless another rule plants
them (tree_rule: a day you studied enough, or every so many reviews). A tree's stage
comes from how well that day's cards are remembered now (FSRS stability when
available, otherwise the review interval), its crown size from how many cards
it holds, and its health from how many of them are currently being relearned
or were recently forgotten. The rows come from study_log, the memory maths from
memory, and the animals from milestones.

This module never imports aqt, so it runs in unit tests and in the dev export
script against a plain sqlite3 connection.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
from collections import Counter

if __package__:
    from . import tree_rule
    from .memory import retrievability, stability
    from .milestones import visitors
    from .numeric import median
    from .study_log import DAY_SECS, Rows, day_date, days_ago
else:  # tests and dev scripts import these files as top-level modules
    import tree_rule
    from memory import retrievability, stability
    from milestones import visitors
    from numeric import median
    from study_log import DAY_SECS, Rows, day_date, days_ago


MATURE_DAYS = 21
OLD_DAYS = 180
ANCIENT_DAYS = 365
SEEDLING, SAPLING, YOUNG, MATURE, OLD, ANCIENT = range(6)  # a tree's stage
# A tree that holds a day's study, reviews and all, may hold cards known for years: it still starts as
# a seedling and never grows past its own age, a sapling until it is this many days old.
STUDY_YOUNG_DAYS = 3
# Its crown goes by the day against your usual one: the median of this many trees before it (none
# after it, so a tree's size never changes), under and over these shares of it. Until there are a few
# to compare with, and where every tree took the same work, medium.
USUAL_TREES, USUAL_LEAST = 30, 5
USUAL_SHARES = (0.7, 1.35)
# A day whose cards are mostly still in their first learning steps stays a sapling.
SAPLING_LEARNING_SHARE = 0.5

# Cards a day needs for a medium, then a large crown.
CROWN_SIZE_CARDS = (15, 40)
# About a third of the trees are conifers, picked by each day's seed.
PINE_PERCENT = 34

HEALTH_THRESHOLDS = (0.12, 0.25, 0.45)  # share of struggling cards → health 1, 2, 3
# Forgetting is part of learning new cards, so trees only yellow once they have matured.
HEALTH_MIN_STAGE = MATURE

# A break has to be long enough to be worth marking: a week away shows as a pond and a
# gap in the planting, a long weekend does not.
BREAK_DAYS = 7
# ... and a break makes a pond only while the forest has this many trees for each of its ponds (one
# pond at least): a few trees and forty breaks read as a lake district with a forest somewhere behind
# it (a review, 2026-10-18)
TREES_PER_POND = 20

# Trees drawn one by one. Older ones become the deep forest at the back: a few receding
# bands of canopy instead of hundreds of sprites. At a tree a day this keeps two years
# individual, and holds the render cost (and the payload) flat however long you study.
MAX_INDIVIDUAL_TREES = 730


def _seed(day: int) -> int:
    return int.from_bytes(hashlib.sha1(f"anki-forest-{day}".encode()).digest()[:4], "big") & 0x7FFFFFFF


def make_tree(day: int, ago: int, date: str, n: int, stage: int, health: int,
          remembered: float, strength: float, struggling: int, measured: bool = True) -> dict:
    """One tree, however the numbers were arrived at (real cohort or test forest)."""
    seed = _seed(day)
    return {
        "day": day,
        "ago": ago,
        "date": date,
        "n": n,
        "stage": stage,
        "size": 0 if n < CROWN_SIZE_CARDS[0] else 1 if n < CROWN_SIZE_CARDS[1] else 2,
        "health": health,
        "kind": 1 if seed % 100 < PINE_PERCENT else 0,
        "seed": seed,
        "remembered": round(remembered, 3),
        "strength": round(strength, 1),
        "struggling": struggling,
        "measured": measured,  # False when "% remembered" is a guess, not a forgetting curve
    }


def make_forest(trees: list, streak: int, longest: int, reviews: int, today_reviews: int) -> dict:
    stats = {
        "trees": len(trees),
        # (a card may be in many trees by the rules that hold a day's study: counted in the last of them)
        "cards": sum(t.get("own", t["n"]) for t in trees),
        "ancient": sum(1 for t in trees if t["stage"] == ANCIENT),
        "old": sum(1 for t in trees if t["stage"] == OLD),
        "young": sum(1 for t in trees if t["stage"] == YOUNG),
        "yellowing": sum(1 for t in trees if t["health"] > 0),
        "streak": streak,
        "longest_streak": longest,
        "reviews": reviews,
        "today_reviews": today_reviews,
        "forest_age": trees[0]["ago"] if trees else 0,
        "oldest_date": trees[0]["date"] if trees else None,
        "planted_today": bool(trees and trees[-1]["ago"] == 0),
        "today_cards": trees[-1]["n"] if trees and trees[-1]["ago"] == 0 else 0,
        "ponds": sum(1 for t in trees if t.get("gap")),
        "mature_cards": sum(t.get("mature", 0) for t in trees),
    }
    return {"trees": trees, "stats": stats, "visitors": visitors(stats),
            "forest_seed": trees[0]["seed"] if trees else 0}


def _stage(strengths: list, learning_share: float, is_today: bool, age: int | None = None) -> int:
    """A tree's stage; `age`, in days, for one that can't grow past it (see STUDY_YOUNG_DAYS)."""
    if is_today:
        return SEEDLING
    if not strengths or learning_share > SAPLING_LEARNING_SHARE or (age is not None and age < STUDY_YOUNG_DAYS):
        return SAPLING
    m = median(strengths)
    if age is not None:
        m = min(m, age)
    if m >= ANCIENT_DAYS:
        return ANCIENT
    if m >= OLD_DAYS:
        return OLD
    if m >= MATURE_DAYS:
        return MATURE
    return YOUNG


def _health(struggling_share: float) -> int:
    level = 0
    for threshold in HEALTH_THRESHOLDS:
        if struggling_share >= threshold:
            level += 1
    return level


def rebuild(forest: dict, trees: list, review_days: set | None = None, reviews: int | None = None) -> dict:
    """`forest` with only `trees` standing (after an asteroid, or on the debug timeline):
    its stats and animals counted again from them, its streak from `review_days` (by
    default, the forest's own), and its reviews from `reviews` (by default, all it had).
    Everything else it carries is kept."""
    days = forest.get("review_days") or set() if review_days is None else review_days
    streak, longest = _streaks(set(days))
    s = forest["stats"]
    out = dict(forest, **make_forest(trees, streak, longest, s["reviews"] if reviews is None else reviews, s["today_reviews"]))
    if "lit_count" in forest:  # a deck's trees lit in the main forest: count what still stands
        out["lit_count"] = sum(1 for t in trees if not t.get("dim"))
    return out


def _streaks(review_days: set, free: frozenset = frozenset()) -> tuple:
    """(current streak, longest streak), in days studied. A streak survives until today ends,
    and over `free` days (no review, nothing due: study_log.load_free_days), which it passes
    without growing."""
    if not review_days:
        return 0, 0
    current, d = 0, 0
    while d in review_days or d in free or d == 0:  # (today may not be studied yet)
        current += d in review_days
        d += 1
    longest = run = 0
    for d in range(max(review_days), -1, -1):
        run = run + 1 if d in review_days else run if d in free else 0
        longest = max(longest, run)
    return current, longest


def milestone_stats(stats: dict, review_days: set, skip: frozenset, today: _dt.date, surprise_days: dict | None = None) -> dict:
    """`stats` with what the milestones count besides (milestones.TRACKS), from the days studied
    (`review_days`, as days ago) and the days a streak passes over (`skip`: days off, days with
    nothing due): the longest streak as the heatmap counts it, the days studied, the longest time
    away you came back from, and whether you studied every day of some calendar month (or passed
    over it as a streak does), on one of your forest's birthdays, and in every month of some year; and
    the surprises added in 1.8: both days of a weekend, a day in the first week of January, and from
    `surprise_days` (study_log.load_surprise_days: sets of days ago, of which only the days studied
    here count) a review before 10:00, one at 20:00 or later, a day of 20 reviews or more with no
    Again, and a day that finished everything due."""
    days = set(review_days)
    if not days:
        return dict(stats, milestone_streak=0, milestone_streak_now=0, study_days=0, longest_away=0)
    current, longest = _streaks(days, skip)
    away = run = 0
    for d in range(max(days), -1, -1):
        if d in days:
            away, run = max(away, run), 0
        else:
            run += 1
    def date(d):
        return today - _dt.timedelta(days=d)
    studied = {date(d) for d in days}
    months = {}
    for day in studied:
        months.setdefault((day.year, day.month), set()).add(day.day)
    # a calendar month every day of which was studied or passed over (one that is over, or this one, done)
    full = False
    for (y, m) in months:
        first = _dt.date(y, m, 1)
        last = (first.replace(day=28) + _dt.timedelta(days=4)).replace(day=1) - _dt.timedelta(days=1)
        if last > today:
            continue
        if all((today - d_).days in days or (today - d_).days in skip
               for d_ in (first + _dt.timedelta(days=i) for i in range(last.day))):
            full = True
            break
    years = {}
    for (y, m) in months:
        years.setdefault(y, set()).add(m)
    # (the forest's birthday is its first tree's; one planted on 29 February has it on the 28th in other years)
    try:
        born = _dt.date.fromisoformat(str(stats.get("oldest_date") or ""))
    except ValueError:
        born = date(max(days))

    def birthday_in(y):
        try:
            return _dt.date(y, born.month, born.day)
        except ValueError:
            return _dt.date(y, 2, 28)
    birthday = any(birthday_in(y) in studied for y in range(born.year + 1, today.year + 1))
    extra = surprise_days or {}
    weekend = any(day.weekday() == 5 and day + _dt.timedelta(days=1) in studied for day in studied)
    january = any(day.month == 1 and day.day <= 7 for day in studied)

    def any_of(name):
        return bool(set(extra.get(name) or ()) & days)
    return dict(stats, weekend=weekend, january=january, morning=any_of("morning"), evening=any_of("evening"),
                clean_day=any_of("clean"), cleared_day=any_of("cleared"), milestone_streak=longest, milestone_streak_now=current, study_days=len(days), longest_away=away, full_month=full,
                birthday_studied=birthday, all_months=any(len(ms) == 12 for ms in years.values()))


def days_off(review_days: set, free: frozenset, per_week: int, since: int | None, today: _dt.date, week_start: int) -> frozenset:
    """The missed days (as `ago`) a streak of 6 or 5 days a week passes over as it does a day with
    nothing due: in each week (starting on `week_start`, as the page counts days: Sunday 0), the
    first `per_week` days with cards due and no review, from the day this was chosen (`since`,
    days ago), or your first review if later, to yesterday. Today is never one: it isn't over."""
    if not per_week or since is None or not review_days:
        return frozenset()
    used: dict = {}
    out = []
    for d in range(min(since, max(review_days)), 0, -1):  # (oldest first: a week's first misses are its days off)
        if d in review_days or d in free:
            continue
        day = today - _dt.timedelta(days=d)
        week = (day - _dt.timedelta(days=((day.weekday() + 1) % 7 - week_start) % 7)).toordinal()
        if used.get(week, 0) < per_week:
            used[week] = used.get(week, 0) + 1
            out.append(d)
    return frozenset(out)


def _breaks(review_days: set, oldest: int, counts_from: int | None = None) -> list:
    """(days_ago of the day that ended the break, length) for each stretch of at least
    BREAK_DAYS days without reviews, oldest first. A break still in progress is ignored.
    With `counts_from` (days ago: the start date, its trees from before it kept) only the days
    from then on: a break before it is none, and one running over it counts from it."""
    if counts_from is not None:
        oldest = min(oldest, counts_from)
    out = []
    gap = 0
    for d in range(oldest, -1, -1):
        if d in review_days:
            if gap >= BREAK_DAYS:
                out.append((d, gap))
            gap = 0
        else:
            gap += 1
    return out


POND_KEYS = ("gap", "gap_from", "gap_to", "gap_short")  # what _ponds and with_ponds mark a tree with


def _ponds(trees: list, breaks: list, date_of) -> None:
    """Mark each break on the first tree planted after it: its `gap` (days away) and the
    dates it ran (`gap_from`, `gap_to`, from `date_of(days_ago)`).

    Breaks with no tree between them, or only one, were one spell away with a day or two
    of reviews in it: they make one pond, as long as all the days away together, rather
    than several ponds side by side. A break after the last tree marks that tree."""
    ponds: list = []  # [index of the tree after it, days away, days_ago it began, days_ago it ended]
    for resumed, length in breaks:
        i = next((k for k, t in enumerate(trees) if t["ago"] <= resumed), len(trees))
        if ponds and i <= ponds[-1][0] + 1:
            ponds[-1][1] += length
            ponds[-1][3] = resumed + 1
        else:
            ponds.append([i, length, resumed + length, resumed + 1])
    # Oldest first, each by the trees planted before it, so that what comes later never changes it: a
    # pond takes slots in the planting, so one that came or went later would move every tree after it.
    kept = 0
    for i, days, began, ended in ponds:
        if kept >= max(1, i // TREES_PER_POND):
            continue
        kept += 1
        tree = trees[min(i, len(trees) - 1)]
        tree.update(gap=days, gap_from=date_of(began), gap_to=date_of(ended))


def with_ponds(trees: list, review_days: set, date_of, counts_from: int | None = None, short: bool = False) -> list:
    """Copies of `trees` with their ponds marked afresh from `review_days` (see _ponds): a
    deck's own forest has the main forest's breaks, not the days away from that deck alone
    (and from the same day, `counts_from`: see _breaks). `short`: `review_days` are only the days that
    reached the daily minimum, so a pond is of days under it, which its tooltip says (`gap_short`)."""
    out = [{k: v for k, v in t.items() if k not in POND_KEYS} for t in trees]
    if out:
        _ponds(out, _breaks(review_days, out[0]["ago"], counts_from), date_of)
        if short:
            for t in out:
                if t.get("gap"):
                    t["gap_short"] = True
    return out


def _cohort() -> dict:
    return {"n": 0, "learning": 0, "strengths": [], "struggling": 0, "r": [], "suspended": 0}


def _tree(c: dict, d: int, today: int, day_cutoff: int, age: int | None = None) -> dict:
    """The tree of a cohort of cards (_cohort), planted `d` days ago."""
    n = c["n"]
    # health and recall are about the cards still being studied; suspended ones only
    # hold the tree's size and stage
    active = n - c["suspended"]
    stage = _stage(c["strengths"], c["learning"] / n, d == 0, age)
    health = _health(c["struggling"] / active) if active and stage >= HEALTH_MIN_STAGE else 0
    strength = round(median(c["strengths"]), 1) if c["strengths"] else 0
    measured = bool(active) and len(c["r"]) >= active / 2  # most of the day's cards have a forgetting curve
    remembered = sum(c["r"]) / len(c["r"]) if c["r"] else 1 - c["struggling"] / active if active else 1.0
    t = make_tree(today - d, d, day_date(d, day_cutoff).isoformat(), n, stage, health,
                  remembered, strength, c["struggling"], measured)
    if c["suspended"]:
        t["suspended"] = c["suspended"]
    return t


def _add_card(c: dict, row, rows: Rows, now_ts: float) -> None:
    """Count a card (a row of Rows.cards) into its cohort."""
    cid, ctype, queue, ivl, data = row
    c["n"] += 1
    stab = stability(data)
    if ctype == 1:  # still in initial learning
        c["learning"] += 1
    else:
        c["strengths"].append(stab if stab is not None else max(ivl, 0))
    # a suspended card keeps its place in the tree as it stood when it was suspended: it
    # can neither struggle nor slip any more, so it counts towards neither
    if queue == -1:
        c["suspended"] += 1
        return
    if ctype == 3 or cid in rows.recent_lapses:
        c["struggling"] += 1
    first_last = rows.first_last.get(cid)
    if stab is not None and first_last:
        elapsed = max(0.0, (now_ts - first_last[1] / 1000) / DAY_SECS)
        c["r"].append(retrievability(stab, elapsed, data))


def _new_card_trees(rows: Rows, day_cutoff: int, today: int, now_ts: float) -> list:
    """A tree for each day new cards were first studied, oldest first, holding those cards."""
    cohorts: dict = {}

    def day_of(cid: int) -> int:
        fl = rows.first_last.get(cid)
        return days_ago((fl[0] if fl else cid) / 1000, day_cutoff)

    for row in rows.cards:
        d = day_of(row[0])
        if d >= 0:
            _add_card(cohorts.setdefault(d, _cohort()), row, rows, now_ts)
    # which day's tree each leech belongs to (a suspended leech is not among the cards
    # above, so go by its first review)
    leeches = Counter(day_of(cid) for cid in rows.leeches)
    trees = []
    for d in sorted(cohorts, reverse=True):  # oldest first
        t = _tree(cohorts[d], d, today, day_cutoff)
        t["mature"] = sum(1 for s in cohorts[d]["strengths"] if s >= MATURE_DAYS)
        if leeches.get(d):
            t["leeches"] = leeches[d]
        trees.append(t)
    return trees


def _crown(amount: int, before: list) -> int:
    """How large a day's tree is, from its amount of study and those of the trees before it."""
    if len(before) < USUAL_LEAST:
        return 1
    usual = median(before[-USUAL_TREES:])
    return 0 if amount < usual * USUAL_SHARES[0] else 1 if amount < usual * USUAL_SHARES[1] else 2


def _study_trees(rows: Rows, day_cutoff: int, today: int, now_ts: float, rule, planted: dict, new_days: dict) -> tuple:
    """(the trees of a rule that plants by the study itself, oldest first, and {card: the first tree
    that holds it, as days ago}): each holds every card answered on its days, new or not, so a card
    is in as many trees as it had days. `planted` says which days those are (tree_rule.plant)."""
    # each card's part in a tree, worked out once: big collections have most of a million cards and
    # days, so a tree is then put together from these with no arithmetic of its own
    known, strengths, learning, struggling, suspended, recall = set(), {}, set(), set(), set(), {}
    for row in rows.cards:
        one = _cohort()
        _add_card(one, row, rows, now_ts)
        cid = row[0]
        known.add(cid)
        if one["strengths"]:
            strengths[cid] = one["strengths"][0]
        for name, cids in (("learning", learning), ("struggling", struggling), ("suspended", suspended)):
            if one[name]:
                cids.add(cid)
        if one["r"]:
            recall[cid] = one["r"][0]
    day_cards = rows.day_cards or {}
    trees, first, last, usual = [], {}, {}, []
    for d in sorted(planted, reverse=True):  # oldest first
        days = [day_cards[x] for x in range(d, planted[d] + 1) if x in day_cards]
        cids = known.intersection(*days) if len(days) == 1 else known.intersection(set().union(*days))
        if not cids:  # (its cards all deleted since, or none of them this deck's)
            continue
        c = {"n": len(cids), "learning": len(cids & learning), "strengths": [strengths[x] for x in cids if x in strengths],
             "struggling": len(cids & struggling), "r": [recall[x] for x in cids if x in recall], "suspended": len(cids & suspended)}
        t = _tree(c, d, today, day_cutoff, age=d)
        amount = rows.amounts.get(d, 0)
        t["size"] = _crown(amount, usual) if rule.kind == tree_rule.STUDY else 1
        usual.append(amount)
        t["new"] = sum(new_days.get(x, 0) for x in range(d, planted[d] + 1))
        if planted[d] != d:
            t["from"] = planted[d]
        first.update(dict.fromkeys(cids.difference(first), d))
        last.update(dict.fromkeys(cids, d))
        trees.append(t)
    # each card counts once: in the last tree that holds it for the forest's totals (what an asteroid
    # leaves standing keeps its own), in the first for the deep forest's (its trees are the oldest)
    own, opens = Counter(last.values()), Counter(first.values())
    mature = Counter(d for cid, d in last.items() if strengths.get(cid, 0) >= MATURE_DAYS)
    leeches = Counter(first[cid] for cid in rows.leeches if cid in first)
    for t in trees:
        t.update(own=own[t["ago"]], opens=opens[t["ago"]], mature=mature[t["ago"]])
        if leeches[t["ago"]]:
            t["leeches"] = leeches[t["ago"]]
    return trees, first


def build_forest(rows: Rows, day_cutoff: int, today: int, now_ts: float | None = None,
                 counts_from: int | None = None, rule=tree_rule.PLAIN, planted: tree_rule.Planted | None = None) -> dict:
    """Group cards into daily trees and compute everything the renderer shows.

    `today` is the scheduler's day number (sched.today); trees are keyed by absolute
    day number so their seed and position never change. With `counts_from` (days ago: a start
    date whose trees from before it are kept), the ponds are only the breaks from then on.
    `rule` is what plants a tree (tree_rule), its days worked out from the rows, or `planted` for a
    deck's own forest: the days the whole collection's study planted one, of which it has those
    the deck was studied on.
    """
    now_ts = now_ts if now_ts is not None else day_cutoff - DAY_SECS / 2
    if rule.plain:
        trees = _new_card_trees(rows, day_cutoff, today, now_ts)
    else:
        planted = planted or tree_rule.plant(rule, rows.amounts)
        new_days = Counter(days_ago(rows.first_last[row[0]][0] / 1000, day_cutoff) for row in rows.cards if row[0] in rows.first_last)
        # (not the cards first studied before the start date: a tree may hold them, but they were new before it)
        new_days = Counter({d: n for d, n in new_days.items() if d in rows.day_reviews})
        trees, tree_of = _study_trees(rows, day_cutoff, today, now_ts, rule, planted.days, new_days)

    if trees:
        _ponds(trees, _breaks(rows.review_days, trees[0]["ago"], counts_from), lambda d: day_date(d, day_cutoff).isoformat())

    current, longest = _streaks(rows.review_days)
    forest = make_forest(trees, current, longest, rows.total_reviews, rows.today_reviews)
    forest["review_days"] = rows.review_days  # for the events; never sent to the page
    forest["day_reviews"] = rows.day_reviews  # (and how many each day, to count again from a strike)
    forest["day_time"] = rows.day_time  # (and how long each day took: the heatmap's, read with the rest)
    if not rule.plain:
        # (never sent to the page either: the days planted, each card's first tree, for a leech's bird,
        # and the new cards of each day, planted or not, for the year's recap)
        forest.update(rule=rule, planted=planted, tree_of=tree_of, new_days=dict(new_days))
    return forest


def merge_old(forest: dict, limit: int = MAX_INDIVIDUAL_TREES) -> dict:
    """Fold everything older than the newest `limit` trees into one summary.

    The renderer draws that summary as the deep forest at the back, so a ten-year
    forest costs the same to draw (and to send to the page) as a one-year one. The
    stats line still counts every tree; only the drawing is grouped.
    """
    trees = forest["trees"]  # oldest first
    if len(trees) <= limit:
        return forest
    old, kept = trees[:len(trees) - limit], trees[len(trees) - limit:]
    merged = {
        "count": len(old),
        "cards": sum(t.get("opens", t["n"]) for t in old),
        "ancient": sum(1 for t in old if t["stage"] == ANCIENT),
        "ponds": sum(1 for t in old if t.get("gap")),
        "from_date": old[0]["date"],
        "to_date": old[-1]["date"],
        "from_ago": old[0]["ago"],
        "to_ago": old[-1]["ago"],
    }
    if "from" in old[0]:  # (the first day whose study the oldest one holds: what a click opens from)
        merged["from"] = old[0]["from"]
    return dict(forest, trees=kept, merged=merged)
