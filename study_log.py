"""What the forest reads from a collection: its cards and review log, fetched once, and
how Anki days map to dates and to searches.

This module never imports aqt, so it runs in unit tests and in the dev export
script against a plain sqlite3 connection.
"""

from __future__ import annotations

import bisect
import datetime as _dt
from array import array
from collections.abc import Iterable
from dataclasses import dataclass, field

if __package__:
    from . import tree_rule
    from .numeric import median
else:  # tests and dev scripts import this as a top-level module
    import tree_rule
    from numeric import median

DAY_SECS = 86400

LAPSE_WINDOW_DAYS = 7

# Revlog types 0-3 are real study (learn, review, relearn, filtered). 4+ are manual
# reschedules and resets, which shouldn't plant or date anything.
STUDY_TYPES = "(0, 1, 2, 3)"
# any answer that counts as a review: on the heatmap, in the review counts and the streak
ANSWERED = f"ease > 0 and type in {STUDY_TYPES}"
# An answer in a filtered deck that doesn't reschedule (a preview) is real work, so it is one of
# those, but it learns nothing and moves no due date: it plants and dates no tree, and says nothing
# about when a card is due. The v3 scheduler logs it as type 3 with factor 0, and the preview's delay
# in lastIvl, as negative seconds; but a delay of 0 (the card goes home) logs lastIvl 0, and one past
# the rollover a number of days. An early review with rescheduling on, also type 3, has the card's
# interval there and its ease (or FSRS difficulty) in factor, never 0. Earlier schedulers don't log
# previews at all.
def _preview(r: str = "") -> str:
    """The test for a preview, on the review log as it is named in the query (`r`: "r.")."""
    return f"({r}type = 3 and ({r}lastIvl < 0 or {r}factor = 0))"


PREVIEW = _preview()
# an answer that can plant or date a tree (TREE_ANSWER_R: on the review log as r)
TREE_ANSWER = f"{ANSWERED} and not {PREVIEW}"
TREE_ANSWER_R = f"r.ease > 0 and r.type in {STUDY_TYPES} and not {_preview('r.')}"
# where a borrowed card stands in its home deck, on the cards as c, and which cards are due at
# all: a new card has no due day, though a filter that doesn't reschedule puts it in queue 2 with
# its place among the new cards in odue (and one answered Again there waits in queue 4)
HOME_DUE = "case when c.odid != 0 and c.odue != 0 then c.odue else c.due end"
HAS_DUE_DAY = "c.type != 0 and c.queue in (2, 3, 4)"
# (a due this big is a timestamp: a learning step, due by the clock, so today)
TIMESTAMP = 1_000_000_000

# Only cards studied within this many days count as a leech: an abandoned deck's old
# leeches say nothing about how you study now.
ACTIVE_DAYS = 60

# A leech whose interval has grown to this many days (mature, as Anki counts it) is cured:
# it keeps Anki's leech tag, but brings no crow (see events.CURED_DAYS for its songbird).
CURED_IVL = 21


@dataclass
class Rows:
    """Everything the forest needs from the database, already fetched."""

    cards: list  # (cid, type, queue, ivl, data_json)
    first_last: dict  # cid -> (first_review_ms, last_review_ms)
    recent_lapses: set  # cids lapsed within LAPSE_WINDOW_DAYS
    review_days: set  # days_ago values that had at least one review
    total_reviews: int
    today_reviews: int
    leeches: set = field(default_factory=set)  # cids of active cards tagged leech (suspended ones too)
    day_reviews: dict = field(default_factory=dict)  # days_ago -> how many reviews that day
    day_time: dict = field(default_factory=dict)  # days_ago -> seconds those reviews took
    # only for a rule that plants by the study itself (tree_rule), None and empty otherwise:
    day_cards: dict | None = None  # days_ago -> the cards answered that day, each once
    amounts: dict = field(default_factory=dict)  # days_ago -> that day's study, in the rule's unit


def load_rows(db, day_cutoff: int, dids: list | None = None,
              excluded: Iterable | None = None, since: int | None = None, suspended: bool = False,
              skip: Iterable | None = None, log: ReviewLog | None = None, rule: tree_rule.Rule = tree_rule.PLAIN) -> Rows:
    """Fetch rows with a DB object exposing .all(sql, *args) and .scalar(sql, *args).

    With `dids`, only cards in those decks (a deck and its subdecks) and their reviews count.
    With `excluded`, cards whose home deck is one of those don't, and neither do their
    reviews; reviews of deleted cards still do, having no deck left to be excluded by.
    With `since` (a timestamp in seconds), nothing from before it counts: no review, and no
    card first studied before it, since its tree would stand before the forest begins.
    With `suspended`, suspended cards keep their trees (see build_forest for how they count).
    With `skip` (card ids), those cards and their reviews never count, deleted or not: the
    ones that carry the forest to your phone.
    With `log`, the review log's totals come from it, kept from the last call (see
    ReviewLog): on a big collection, reading the whole log is most of the time this takes.
    With a `rule` that plants by the study itself (tree_rule), the cards of each day too, and
    with `since` the cards first studied before it as well: a review from then on counts.
    Works with Anki's mw.col.db and with the small sqlite3 wrapper in dev/.
    """
    in_decks, only = _filters(dids, excluded, skip)
    since_ms = int(since) * 1000 if since else 0
    # every query but the first-and-last one, which needs a card's whole history to date it
    after = only + (f" and id >= {since_ms}" if since_ms else "")
    cards = db.all(
        "select c.id, c.type, c.queue, c.ivl, c.data "
        "from cards c "
        f"where c.type != 0{'' if suspended else ' and c.queue != -1'}{in_decks}"
    )
    log = log or ReviewLog()
    first_last, day_reviews, day_time = log.read(db, day_cutoff, only, since_ms, not rule.plain)
    if since_ms and rule.plain:
        cards = [row for row in cards if first_last.get(row[0], (row[0],))[0] >= since_ms]
    lapse_since_ms = (day_cutoff - LAPSE_WINDOW_DAYS * DAY_SECS) * 1000
    recent_lapses = {
        row[0] for row in db.all(f"select distinct cid from revlog where type = 1 and ease = 1 and id > ?{after}", lapse_since_ms)
    }
    # the totals come from the days' counts: today's is day 0's
    total, today = sum(day_reviews.values()), day_reviews.get(0, 0)
    # leeches only count among cards studied lately (see ACTIVE_DAYS)
    active_ms = (day_cutoff - ACTIVE_DAYS * DAY_SECS) * 1000
    active = {cid for cid, (_first, last) in first_last.items() if last >= active_ms}
    leeches = {row[0] for row in db.all(
        f"select c.id from cards c join notes n on n.id = c.nid where lower(n.tags) like '% leech %' "
        f"and c.ivl < {CURED_IVL}{in_decks}")} & active
    seconds = {d: ms // 1000 for d, ms in day_time.items()}
    out = Rows(cards, first_last, recent_lapses, set(day_reviews), total, today, leeches, dict(day_reviews), seconds)
    if not rule.plain:
        out.day_cards = log.day_cards
        out.amounts = (seconds if rule.unit == tree_rule.MINUTES else out.day_reviews if rule.unit == tree_rule.REVIEWS
                       else new_per_day((first for first, _last in first_last.values()), day_cutoff, since_ms))
    return out


def new_per_day(firsts: Iterable, day_cutoff: int, since_ms: int = 0) -> dict:
    """{days ago: cards first studied that day}, from each card's first review (ms), none before `since_ms`."""
    out: dict = {}
    for first in firsts:
        if first >= since_ms:
            d = days_ago(first / 1000, day_cutoff)
            if d >= 0:
                out[d] = out.get(d, 0) + 1
    return out


def undone(db, newest: int) -> bool:
    """Whether `newest`, the newest review read last time, is gone (an undo), though one may have
    come since."""
    return bool(newest) and not db.scalar("select exists (select 1 from revlog where id = ?)", newest)


class ReviewLog:
    """The review log's totals for one choice of decks and dates - each card's first and
    last review, and each day's count of reviews and the time they took - kept between redraws. Read whole the first
    time, and after that only the reviews added since: a review session adds a few hundred
    rows to a log that can hold hundreds of thousands. It is read whole again when the day
    or the choice changes, or the newest review is gone (an undo).

    A card moved in or out of a deck the forest leaves out, with no review since, changes
    which of its old reviews count; the add-on reads the log whole again after each sync
    and at the start of each day (see payload.py), which catches that."""

    def __init__(self):
        self.key = None
        self.newest = 0
        self.reads_cards = False
        self.first_last: dict = {}
        self.day_reviews: dict = {}
        self.day_time: dict = {}  # days ago -> milliseconds its answers took (what the heatmap's Time shades by)
        # days ago -> the cards answered that day, each once, while a rule needs them (`cards`): as
        # arrays, 8 bytes a card, as a big collection has most of a million
        self.day_cards: dict = {}

    def clone(self) -> "ReviewLog":
        """A copy, for a background read to carry on from without touching this one."""
        other = ReviewLog()
        other.key, other.newest, other.reads_cards = self.key, self.newest, self.reads_cards
        other.first_last = dict(self.first_last)
        other.day_reviews = dict(self.day_reviews)
        other.day_time = dict(self.day_time)
        other.day_cards = {d: array("q", cards) for d, cards in self.day_cards.items()}
        return other

    def read(self, db, day_cutoff: int, only: str, since_ms: int, cards: bool = False) -> tuple:
        """(first_last, day_reviews, day_time) as load_rows has always counted them: `only` is
        _filters' condition on the review log, `since_ms` when the forest begins. With `cards`,
        each day's cards are read as well (day_cards)."""
        key = (day_cutoff, only, since_ms, cards)
        newest = db.scalar("select max(id) from revlog") or 0
        self.reads_cards = cards
        if key != self.key or newest < self.newest or undone(db, self.newest):
            self._read_all(db, day_cutoff, only, since_ms, newest)
            self.key = key
        elif newest > self.newest:
            self._add(db, day_cutoff, only, since_ms, newest)
        self.newest = newest
        return self.first_last, self.day_reviews, self.day_time

    def _read_all(self, db, day_cutoff: int, only: str, since_ms: int, newest: int) -> None:
        # up to `newest` only: a review made meanwhile is added next time, not counted twice.
        # Not by the cid index: walking the whole table in order is about twice as fast
        self.first_last = {
            cid: (first, last)
            for cid, first, last in db.all(
                f"select cid, min(id), max(id) from revlog not indexed "
                f"where {TREE_ANSWER} and id <= ?{only} group by cid", newest)
        }
        since = f" and id >= {since_ms}" if since_ms else ""
        days = db.all(
            f"select (? - 1 - id / 1000) / {DAY_SECS}, count(), sum(time) from revlog "
            f"where {ANSWERED} and id < ? and id <= ?{only}{since} group by 1",
            day_cutoff, day_cutoff * 1000, newest,
        )
        self.day_reviews = {d: n for d, n, _ms in days}
        self.day_time = {d: ms for d, _n, ms in days}
        # (one line of text a day: a row for each card and day would be most of the log again)
        self.day_cards = {} if not self.reads_cards else {
            d: array("q", map(int, cids.split(","))) for d, cids in db.all(
                f"select (? - 1 - id / 1000) / {DAY_SECS}, group_concat(distinct cid) from revlog "
                f"where {ANSWERED} and id < ? and id <= ?{only}{since} group by 1", day_cutoff, day_cutoff * 1000, newest)}

    def _add(self, db, day_cutoff: int, only: str, since_ms: int, newest: int) -> None:
        for cid, rid, took, preview in db.all(f"select cid, id, time, {PREVIEW} from revlog where id > ? and id <= ? and {ANSWERED}"
                                              f"{only}", self.newest, newest):
            if not preview:
                first, last = self.first_last.get(cid, (rid, rid))
                self.first_last[cid] = (min(first, rid), max(last, rid))
            if rid < day_cutoff * 1000 and rid >= since_ms:
                day = (day_cutoff - 1 - rid // 1000) // DAY_SECS
                self.day_reviews[day] = self.day_reviews.get(day, 0) + 1
                self.day_time[day] = self.day_time.get(day, 0) + took
                if self.reads_cards:
                    held = self.day_cards.setdefault(day, array("q"))
                    if cid not in held:
                        held.append(cid)


def _filters(dids: list | None, excluded: Iterable | None, skip: Iterable | None = None) -> tuple:
    """SQL to add to a query's conditions for the decks and cards that count (see load_rows):
    one for a query on cards (as c), one for a query on the review log."""
    ids = ",".join(str(int(d)) for d in dids) if dids else ""
    out = ",".join(str(int(d)) for d in excluded) if excluded else ""
    cids = ",".join(str(int(c)) for c in skip) if skip else ""
    # a card borrowed by a filtered deck has its home deck in odid, which is what
    # Anki's own deck: search follows
    home = "coalesce(nullif(c.odid, 0), c.did)"
    in_decks = ((f" and (c.did in ({ids}) or c.odid in ({ids}))" if ids else "") + (f" and {home} not in ({out})" if out else "")
                + (f" and c.id not in ({cids})" if cids else ""))
    only = ((f" and cid in (select id from cards c where c.did in ({ids}) or c.odid in ({ids}))" if ids else "")
            + (f" and cid not in (select id from cards c where {home} in ({out}))" if out else "")
            + (f" and cid not in ({cids})" if cids else ""))
    return in_decks, only


def load_review_days(db, day_cutoff: int, excluded: Iterable | None = None, skip: Iterable | None = None) -> set:
    """The days (as `ago`) with at least one review anywhere in the collection but the
    `excluded` decks and the `skip` cards, whatever the forest leaves out or starts after: what
    Nature goes by, so leaving a deck out never makes the days you studied only that deck
    count as missed."""
    _in_decks, only = _filters(None, excluded, skip)
    return {day for (day,) in db.all(
        f"select distinct (? - 1 - id / 1000) / {DAY_SECS} from revlog "
        f"where {ANSWERED} and id < ?{only}", day_cutoff, day_cutoff * 1000)}


def load_backlog(db, today: int, day_cutoff: int, days: int, excluded: Iterable | None = None,
                 skip: Iterable | None = None) -> tuple:
    """(how many reviews are overdue - due before today - and the review counts of the days
    you studied among the `days` before today), for the whole collection but the `excluded`
    decks and the `skip` cards. `today` is the scheduler's day number. A card borrowed by a
    filtered deck is due when its home deck has it due (odue)."""
    in_decks, only = _filters(None, excluded, skip)
    overdue = db.scalar(
        f"select count() from cards c where {HAS_DUE_DAY} "
        f"and ({HOME_DUE}) < ?{in_decks}", today) or 0
    counts = [n for _day, n in db.all(
        f"select (? - 1 - id / 1000) / {DAY_SECS}, count() from revlog "
        f"where {ANSWERED} and id >= ? and id < ?{only} group by 1",
        day_cutoff, (day_cutoff - (days + 1) * DAY_SECS) * 1000, (day_cutoff - DAY_SECS) * 1000)]
    return overdue, counts


def load_free_days(db, day_cutoff: int, dids: list | None, excluded: Iterable | None = None,
                   skip: Iterable | None = None) -> list:
    """The days with no review and nothing due in the `dids` decks (the whole collection for
    None) but the `excluded` ones and the `skip` cards, as [oldest, newest] runs of `ago`,
    oldest first: days a streak passes over (forest_data._streaks), from the review log alone,
    as Anki keeps no record of what was due. Each answer or manual reschedule sets when its card
    falls due (its day plus the interval; a reset to new, none), and the card is due from then
    until its next one, or after its last one on to today while it is still in learning or review.
    A card suspended, buried or deleted since, whose change Anki keeps no date of, is due from
    then until the next day you studied anything: suspending an overdue card, or a deck deleted
    and left behind, never makes days away look like days with nothing due."""
    _in_decks, only = _filters(dids, excluded, skip)
    found = _due_levels(db, day_cutoff, only)
    if found is None:
        return []
    oldest, studied, due = found
    runs, level = [], 0
    for d in range(0, oldest + 1):
        level += due[d]
        if d not in studied and level <= 0:
            if runs and runs[-1][0] == d - 1:
                runs[-1][0] = d
            else:
                runs.append([d, d])
    return runs[::-1]


def _spans(day_cutoff: int, only: str) -> tuple:
    """SQL for each answer (as days ago): its day, the day it set the card due on, and the card's
    next answer's day; and the SQL for a review's day."""
    # each answer's day, the day it set the card due on, and the card's next answer's day (all as
    # days ago), worked out by the database: a big collection has hundreds of thousands
    day = f"(({int(day_cutoff)} - 1 - id / 1000) / {DAY_SECS})"
    # (a learning step, ivl in seconds, falls due that long after the answer itself, which may be
    # the day after: a 12-hour step answered at 20:00. Not by the cid index: walking the whole
    # table in order and sorting is about twice as fast)
    spans = (f"select cid, {day} as d, case when ivl > 0 then {day} - ivl "
             f"when ivl < 0 then ({int(day_cutoff)} - 1 - id / 1000 + ivl) / {DAY_SECS} end as due_on, "
             f"lead({day}) over (partition by cid order by id) as next from revlog not indexed where id < {int(day_cutoff) * 1000} and not {PREVIEW}{only}")
    return day, spans


def _due_levels(db, day_cutoff: int, only: str):
    """(the oldest day, the days studied, and for each day as days ago the change in how many cards
    are due from it: summed from today back, how many are due on each) - see load_free_days - or
    None with no review log."""
    day = f"(({int(day_cutoff)} - 1 - id / 1000) / {DAY_SECS})"
    # (the days go down as the ids go up: the oldest is the first row, not a scan of them all)
    first = db.all(f"select {day} from revlog where id < ? and not {PREVIEW}{only} order by id asc limit 1",
                   day_cutoff * 1000)
    if not first:
        return None
    oldest = first[0][0]
    studied = {d for (d,) in db.all(f"select distinct {day} from revlog where {ANSWERED} and id < ?{only}",
                                    day_cutoff * 1000)}
    # due from due_on back to the day after the next answer, or (its last answer) to today while
    # the card is in learning or review: each span's ends, summed into each day's count. Walked
    # in id order, a card's next answer is just the next row it has (no window sort of the log).
    due = [0] * (oldest + 2)
    after = sorted(studied)  # (days ago, the most recent first)
    active = {cid for (cid,) in db.all("select id from cards where queue in (1, 2, 3)")}
    last = {}  # cid -> the due day its last answer set (None for a reset to new)
    base = int(day_cutoff) - 1
    for cid, rid, ivl in db.all(
            f"select cid, id, ivl from revlog not indexed where id < ? and not {PREVIEW}{only} order by id",
            day_cutoff * 1000):
        sec = base - rid // 1000
        d = sec // DAY_SECS
        prev = last.get(cid)
        if prev is not None:  # (its next answer is this one: due until the day before it)
            older = prev if prev < oldest else oldest
            newer = d + 1
            if older >= newer:
                due[newer] += 1
                due[older + 1] -= 1
        if ivl is None:
            due_on = None
        elif ivl > 0:
            due_on = d - ivl
        elif ivl < 0:  # (a learning step, in seconds: the database truncates toward zero)
            num = sec + ivl
            due_on = num // DAY_SECS if num >= 0 else -((-num) // DAY_SECS)
        else:  # (a reset to new sets no due day)
            due_on = None
        last[cid] = due_on
    for cid, due_on in last.items():
        if due_on is None:
            continue
        older = due_on if due_on < oldest else oldest
        if older < 0:
            continue
        if cid in active:  # (still in learning or review: due on to today)
            due[0] += 1
            due[older + 1] -= 1
            continue
        # (suspended, buried or deleted since: due until the first day studied on or after it)
        at = bisect.bisect_right(after, older)
        newer = after[at - 1] + 1 if at else 0
        if newer > older:
            continue
        due[newer] += 1
        due[older + 1] -= 1
    return oldest, studied, due


def load_surprise_days(db, day_cutoff: int, excluded: Iterable | None = None, skip: Iterable | None = None,
                       today: bool = False) -> dict:
    """The days (as days ago) the 1.8 surprises go by, for the whole collection but the `excluded`
    decks and the `skip` cards, by the clock (local time, not Anki's day, which starts at 4:00):
      morning  a review from 4:00 to before 10:00
      evening  a review at 20:00 or later (or before 4:00: still the night)
      clean    20 reviews or more and not one answered Again (today left out: it isn't over)
      cleared  a day that finished everything due: some card due that day was reviewed, and at the
               day's end none was left due (load_free_days's count of what was due, read for a day
               studied rather than one away; today left out)
    The days before today, or with `today` today's alone (its morning and evening: read from the
    day's own reviews, so a redraw after a review never reads the whole log again)."""
    _in_decks, only = _filters(None, excluded, skip)
    day = f"(({int(day_cutoff)} - 1 - id / 1000) / {DAY_SECS})"
    hour = "cast(strftime('%H', id / 1000, 'unixepoch', 'localtime') as integer)"
    rows = db.all(f"select {day}, sum({hour} between 4 and 9), sum({hour} >= 20 or {hour} < 4), count(), sum(ease = 1), "
                  f"sum(type = 1) from revlog where {ANSWERED} and id >= ? and id < ?{only} group by 1",
                  *(((int(day_cutoff) - DAY_SECS) * 1000, int(day_cutoff) * 1000) if today else (0, (int(day_cutoff) - DAY_SECS) * 1000)))
    out = {"morning": set(), "evening": set(), "clean": set(), "cleared": set()}
    reviewed = set()
    for d, morning, evening, n, again, reviews in rows:
        if morning:
            out["morning"].add(d)
        if evening:
            out["evening"].add(d)
        if d and n >= 20 and not again:
            out["clean"].add(d)
        if reviews:
            reviewed.add(d)
    found = None if today else _due_levels(db, day_cutoff, only)
    if found is not None:
        # (and the days a card was answered on or after the day it fell due: something was due)
        _day, spans = _spans(day_cutoff, only)
        reviewed &= {d for (d,) in db.all(f"select distinct next from ({spans}) where next is not null and due_on >= next")}
        oldest, _studied, due = found
        level = 0
        for d in range(0, oldest + 1):
            level += due[d]
            if d and d in reviewed and level <= 0:
                out["cleared"].add(d)
    return out


def load_deleted_cards(db, day_cutoff: int, excluded: Iterable | None = None, skip: Iterable | None = None) -> dict:
    """{days ago: (how many cards reviewed that day have since been deleted, how many cards it
    reviewed)}, for the days with any deleted, for the whole
    collection but the `excluded` decks and the `skip` cards: Anki keeps a deleted card's reviews,
    which the study calendar counts, but the browser a day's click opens can only list cards that
    still exist. (A deck's own count reads only the cards it holds now: no deleted ones.)"""
    _in_decks, only = _filters(None, excluded, skip)
    existing = {str(cid) for (cid,) in db.all("select id from cards")}
    out = {}
    # (one line of card ids a day rather than the database counting distinct cids against the
    # cards table for every review: about twice as fast on a big log)
    for day, cids in db.all(
            f"select (? - 1 - id / 1000) / {DAY_SECS} as ago, group_concat(distinct cid) "
            f"from revlog where {ANSWERED} and id < ?{only} group by ago",
            day_cutoff, day_cutoff * 1000):
        seen = set(cids.split(","))
        gone = len(seen - existing)
        if gone:
            out[day] = (gone, len(seen))
    return out


def load_day_counts(db, day_cutoff: int, dids: list | None, excluded: Iterable | None = None,
                    since: int | None = None, skip: Iterable | None = None) -> dict:
    """{days ago: (reviews, seconds)} for the cards of the `dids` decks (a deck and its subdecks;
    None for the whole collection) but the `excluded` decks and the `skip` cards, from `since`
    (epoch seconds; None for all of them), counted as load_rows counts them: the study calendar's
    days and how long they took, in one read of the log."""
    _in_decks, only = _filters(dids, excluded, skip)
    since_part = f" and id >= {int(since) * 1000}" if since else ""
    return {ago: (n, ms // 1000) for ago, n, ms in db.all(
        f"select (? - 1 - id / 1000) / {DAY_SECS}, count(), sum(time) from revlog "
        f"where {ANSWERED} and id < ?{only}{since_part} group by 1",
        day_cutoff, day_cutoff * 1000)}


def load_day_reviews(db, day_cutoff: int, dids: list | None, excluded: Iterable | None = None, since: int | None = None,
                     skip: Iterable | None = None) -> dict:
    """{days ago: reviews} for the cards of the `dids` decks (a deck and its subdecks; None for the
    whole collection) but the `excluded` decks and the `skip` cards, from `since` (epoch seconds;
    None for all of them), counted as load_rows counts them, without the rest of a forest: the
    study calendar's days when they are not the forest's own, and the caption's real streak."""
    _in_decks, only = _filters(dids, excluded, skip)
    since_part = f" and id >= {int(since) * 1000}" if since else ""
    return dict(db.all(
        f"select (? - 1 - id / 1000) / {DAY_SECS}, count() from revlog "
        f"where {ANSWERED} and id < ?{only}{since_part} group by 1",
        day_cutoff, day_cutoff * 1000))


def load_day_time(db, day_cutoff: int, dids: list | None, excluded: Iterable | None = None,
                  skip: Iterable | None = None, since: int | None = None) -> dict:
    """{days ago: seconds} spent on the reviews load_day_reviews counts, in the same decks and
    from `since`: the time Anki logged for each answer (which it caps, a minute by default, so a
    card left open while away counts no more), for the study heatmap's "655 reviews in 48 min"."""
    _in_decks, only = _filters(dids, excluded, skip)
    since_part = f" and id >= {int(since) * 1000}" if since else ""
    return {ago: ms // 1000 for ago, ms in db.all(
        f"select (? - 1 - id / 1000) / {DAY_SECS}, sum(time) from revlog "
        f"where {ANSWERED} and id < ?{only}{since_part} group by 1",
        day_cutoff, day_cutoff * 1000)}


def load_day_amounts(db, day_cutoff: int, rule: tree_rule.Rule, excluded: Iterable | None = None,
                     skip: Iterable | None = None, since: int | None = None) -> dict:
    """{days ago: how much you studied} in the rule's unit (seconds for minutes), in the whole
    collection but the `excluded` decks and the `skip` cards, from `since` (epoch seconds) on: as
    load_rows counts it, without the rest of a forest."""
    if rule.unit == tree_rule.MINUTES:
        return load_day_time(db, day_cutoff, None, excluded, skip, since)
    if rule.unit == tree_rule.REVIEWS:
        return load_day_reviews(db, day_cutoff, None, excluded, since, skip)
    _in_decks, only = _filters(None, excluded, skip)
    return new_per_day((first for (first,) in db.all(f"select min(id) from revlog where {TREE_ANSWER}{only} group by cid")),
                       day_cutoff, int(since) * 1000 if since else 0)


def load_today_amount(db, day_cutoff: int, rule: tree_rule.Rule, excluded: Iterable | None = None,
                      skip: Iterable | None = None) -> int:
    """Today's amount alone, from the day's own reviews: a few hundred rows by the log's index, so
    it can be asked after each answer."""
    _in_decks, only = _filters(None, excluded, skip)
    start, end = (day_cutoff - DAY_SECS) * 1000, day_cutoff * 1000
    if rule.unit != tree_rule.NEW_CARDS:
        what = "sum(time) / 1000" if rule.unit == tree_rule.MINUTES else "count()"
        return db.scalar(f"select {what} from revlog where {ANSWERED} and id >= ? and id < ?{only}", start, end) or 0
    return db.scalar(
        f"select count() from (select cid from revlog where {TREE_ANSWER} and id >= ? and id < ?{only} group by cid) d "
        f"where not exists (select 1 from revlog r where r.cid = d.cid and r.id < ? and {TREE_ANSWER_R})", start, end, start) or 0


def load_day_answer_time(db, day_cutoff: int, dids: list | None, excluded: Iterable | None = None,
                         skip: Iterable | None = None, since_ms: int = 0) -> dict:
    """{days ago: median seconds} per answer, using Anki's logged times, from `since_ms` on (all
    of them for 0). Zero times are included; manual reschedules and unanswered cards are
    excluded. The database takes each day's median: a big collection has hundreds of thousands."""
    _in_decks, only = _filters(dids, excluded, skip)
    since = f" and id >= {int(since_ms)}" if since_ms else ""
    day = f"(({int(day_cutoff)} - 1 - id / 1000) / {DAY_SECS})"
    where = f"{ANSWERED} and id < ?{only}{since}"
    try:
        # (SQLite 3.44 and later can sort each day's times in the aggregate itself: one row a
        # day, no window sort over the whole log)
        rows = db.all(
            f"select {day} as ago, group_concat(time order by time) from revlog where {where} group by ago",
            day_cutoff * 1000)
    except Exception:
        # (older SQLite has no ordered aggregate: read the times and take the middle two here)
        by_day = {}
        for ago, took in db.all(f"select {day} as ago, time from revlog where {where}",
                                day_cutoff * 1000):
            by_day.setdefault(ago, []).append(took)
        out = {}
        for ago, times in by_day.items():
            times.sort()
            n = len(times)
            out[ago] = (times[(n - 1) // 2] + times[n // 2]) / 2000
        return out
    out = {}
    for ago, times in rows:
        parts = times.split(",")
        n = len(parts)
        out[ago] = (int(parts[(n - 1) // 2]) + int(parts[n // 2])) / 2000
    return out


class AnswerTimes:
    """load_day_answer_time's days for one choice of decks, kept between redraws: read whole the
    first time, and after that only the days the reviews added since fall on (a day's median
    needs all its answers, so those days are read again whole). Read whole again when the day or
    the choice changes, the cards do (`cards`: payload._cards_changed, as a card moved to another
    deck takes its answers with it), or the newest review is gone (an undo)."""

    def __init__(self):
        self.key = None
        self.newest = 0
        self.days: dict = {}

    def clone(self) -> "AnswerTimes":
        """A copy, for a background read to carry on from without touching this one."""
        other = AnswerTimes()
        other.key, other.newest, other.days = self.key, self.newest, dict(self.days)
        return other

    def read(self, db, day_cutoff: int, dids: list | None, excluded: Iterable | None = None,
             skip: Iterable | None = None, cards=None) -> dict:
        key = (day_cutoff, tuple(dids or ()), frozenset(excluded or ()), frozenset(skip or ()), cards)
        newest = db.scalar("select max(id) from revlog") or 0
        if key != self.key or newest < self.newest or undone(db, self.newest):
            self.days = load_day_answer_time(db, day_cutoff, dids, excluded, skip)
            self.key = key
        elif newest > self.newest:
            first = db.scalar("select min(id) from revlog where id > ?", self.newest)
            ago = (day_cutoff - 1 - first // 1000) // DAY_SECS
            self.days.update(load_day_answer_time(db, day_cutoff, dids, excluded, skip,
                                                  (day_cutoff - (ago + 1) * DAY_SECS) * 1000))
        self.newest = newest
        return self.days


def load_due(db, today: int, days: int, excluded: Iterable | None = None, skip: Iterable | None = None,
             dids: list | None = None) -> list:
    """How many cards fall due on each of the `days` days from today (today first), for the
    whole collection (or the `dids` decks) but the `excluded` decks and the `skip` cards: what
    the study calendar shows ahead. `today` is the scheduler's day number. Overdue cards and cards in learning
    count as today's; suspended and buried ones count nowhere. A card borrowed by a filtered
    deck is due when its home deck has it due (odue)."""
    in_decks, _only = _filters(dids, excluded, skip)
    out = [0] * days
    for queue, due, n in db.all(
            f"select c.queue, {HOME_DUE}, count() "
            f"from cards c where c.type != 0 and c.queue in (1, 2, 3, 4){in_decks} group by 1, 2"):
        ahead = 0 if queue == 1 or due >= TIMESTAMP else max(0, due - today)  # learning is due by the clock: today
        if ahead < days:
            out[ahead] += n
    return out


def has_new_cards(db, excluded: Iterable | None = None, skip: Iterable | None = None, dids: list | None = None) -> bool:
    """Whether any new card is left to learn in the whole collection (or the `dids` decks) but
    the `excluded` decks and the `skip` cards: suspended ones don't count, buried ones do
    (they come back)."""
    in_decks, _only = _filters(dids, excluded, skip)
    return bool(db.scalar(f"select exists (select 1 from cards c where c.type = 0 and c.queue != -1{in_decks})"))


def load_cured(db, day_cutoff: int, days: int, excluded: Iterable | None = None, skip: Iterable | None = None,
               dids: list | None = None) -> dict:
    """The leeches cured (see CURED_IVL) within the last `days` days and still cured, in the
    whole collection (or the `dids` decks), counted by the day of the tree each belongs to (its
    first review): {ago: how many}."""
    out: dict = {}
    for _cid, first in load_cured_cards(db, day_cutoff, days, excluded, skip, dids):
        if first is None:
            continue
        ago = days_ago(first / 1000, day_cutoff)
        if ago >= 0:
            out[ago] = out.get(ago, 0) + 1
    return out


def load_cured_cards(db, day_cutoff: int, days: int, excluded: Iterable | None = None, skip: Iterable | None = None,
                     dids: list | None = None) -> list:
    """The leeches load_cured counts, one by one: (card id, its first review or None)."""
    in_decks, _only = _filters(dids, excluded, skip)
    since_ms = (day_cutoff - days * DAY_SECS) * 1000
    return db.all(
        f"select c.id, (select min(r.id) from revlog r where r.cid = c.id and {TREE_ANSWER_R}) "
        "from cards c join notes n on n.id = c.nid "
        f"where lower(n.tags) like '% leech %' and c.queue != -1 and c.ivl >= {CURED_IVL}{in_decks} "
        f"and exists (select 1 from revlog r where r.cid = c.id and r.ivl >= {CURED_IVL} "
        f"and r.lastIvl < {CURED_IVL} and r.id >= ?)", since_ms)


def load_deck_days(db, day_cutoff: int, dids: list, suspended: bool = False, skip: Iterable | None = None,
                   first_last: dict | None = None) -> set:
    """The `ago` values of the trees a deck would grow, without building its forest.

    Deck screens only need to know which of the main forest's trees hold this deck's
    cards, and that is one query instead of the whole pipeline. The `skip` cards hold none.
    With `first_last` (each card's first and last review, as ReviewLog keeps them), the day each
    card was first studied comes from there instead of a review-log query per card."""
    if not dids:
        return set()
    ids = ",".join(str(int(d)) for d in dids)
    not_skipped, _only = _filters(None, None, skip)
    where = (f"from cards c where c.type != 0{'' if suspended else ' and c.queue != -1'} "
             f"and (c.did in ({ids}) or c.odid in ({ids})){not_skipped}")
    if first_last is None:
        rows = db.all(
            "select distinct (? - 1 - coalesce((select min(r.id) from revlog r "
            f"where r.cid = c.id and {TREE_ANSWER_R}), c.id) / 1000) / {DAY_SECS} "
            f"{where}", day_cutoff)
        return {int(row[0]) for row in rows if row[0] is not None and row[0] >= 0}
    out = set()
    for (cid,) in db.all(f"select c.id {where}"):
        found = first_last.get(cid)
        first = found[0] if found is not None else cid
        ago = (day_cutoff - 1 - first // 1000) // DAY_SECS
        if ago >= 0:
            out.add(ago)
    return out


ANSWERED_R = f"r.ease > 0 and r.type in {STUDY_TYPES}"


def load_deck_study_days(db, day_cutoff: int, dids: list, suspended: bool = False, skip: Iterable | None = None) -> set:
    """The days (as days ago) any card of these decks was answered: which of the trees that hold a
    day's study (tree_rule) hold some of this deck's. As load_deck_days, for those rules."""
    ids = ",".join(str(int(d)) for d in dids)
    not_skipped, _only = _filters(None, None, skip)
    return {d for (d,) in db.all(
        f"select distinct (? - 1 - r.id / 1000) / {DAY_SECS} from revlog r join cards c on c.id = r.cid "
        f"where {ANSWERED_R} and r.id < ? and c.type != 0{'' if suspended else ' and c.queue != -1'} "
        f"and (c.did in ({ids}) or c.odid in ({ids})){not_skipped}", day_cutoff, day_cutoff * 1000)}


@dataclass
class DeckDay:
    """One deck's study on one day, for the settings to count trees by any rule."""
    ms: int = 0
    reviews: int = 0
    new: int = 0
    held: bool = False  # a card answered that day is still there, and studied
    active: bool = False  # and one of them not suspended


def load_study_days(db, day_cutoff: int, skip: Iterable | None = None) -> dict:
    """{home deck: {days ago: DeckDay}}, None for the cards since deleted (their study still counts,
    having no deck left to be left out with): what planted_days and planted_trees count from."""
    cids = ",".join(str(int(c)) for c in skip) if skip else ""
    not_skipped = f" and r.cid not in ({cids})" if cids else ""
    home, day = "coalesce(nullif(c.odid, 0), c.did)", f"(? - 1 - r.id / 1000) / {DAY_SECS}"
    out: dict = {}
    for did, ago, ms, n, held, active in db.all(
            f"select {home}, {day}, sum(r.time), count(), max(coalesce(c.type, 0) != 0), "
            "max(coalesce(c.type, 0) != 0 and c.queue != -1) from revlog r left join cards c on c.id = r.cid "
            f"where {ANSWERED_R} and r.id < ?{not_skipped} group by 1, 2", day_cutoff, day_cutoff * 1000):
        out.setdefault(did, {})[ago] = DeckDay(ms, n, 0, bool(held), bool(active))
    for did, ago, n in db.all(
            f"select {home}, (? - 1 - f.first / 1000) / {DAY_SECS}, count() from (select r.cid as cid, min(r.id) as first from revlog r "
            f"where {TREE_ANSWER_R}{not_skipped} group by r.cid) f left join cards c on c.id = f.cid group by 1, 2", day_cutoff):
        if ago is not None and ago >= 0:
            out.setdefault(did, {}).setdefault(ago, DeckDay()).new = n
    return out


def planted_days(days: dict, rule: tree_rule.Rule, growing: Iterable, since_ago: int | None = None) -> dict:
    """The trees (each day a tree was planted -> the first day it holds) the decks `growing` plant
    together by `rule`, none from before `since_ago` days ago, from load_study_days' answer."""
    amounts: dict = {}
    for did in {*growing, None}:
        for ago, d in days.get(did, {}).items():
            if since_ago is None or ago <= since_ago:
                amounts[ago] = amounts.get(ago, 0) + (d.ms if rule.unit == tree_rule.MINUTES else d.reviews if rule.unit == tree_rule.REVIEWS else d.new)
    if rule.unit == tree_rule.MINUTES:
        amounts = {ago: ms // 1000 for ago, ms in amounts.items()}
    return tree_rule.plant(rule, amounts).days


def planted_trees(days: dict, planted: dict, dids: Iterable, suspended: bool = True) -> set:
    """Those of the `planted` trees that hold any of these decks' cards."""
    tree_at = {d: ago for ago, begun in planted.items() for d in range(ago, begun + 1)}
    return {tree_at[ago] for did in dids for ago, d in days.get(did, {}).items()
            if ago in tree_at and (d.active or (suspended and d.held))}


def load_tree_days(db, day_cutoff: int, skip: Iterable | None = None) -> dict:
    """Every tree each deck holds, for the settings to count without building a forest:
    {home deck: {ago: True if a card first studied that day is not suspended}}.

    A card belongs to its home deck (a filtered deck only borrows it) and is dated as
    build_forest dates it: by its first review, or its id if it has none. The `skip` cards
    hold no tree. One query; tree_days does the counting for any choice of decks, start
    and suspended cards.
    """
    not_skipped, _only = _filters(None, None, skip)
    out: dict = {}
    for did, ago, active in db.all(
            "select coalesce(nullif(c.odid, 0), c.did), (? - 1 - coalesce((select min(r.id) from revlog r "
            f"where r.cid = c.id and {TREE_ANSWER_R}), c.id) / 1000) / {DAY_SECS}, "
            f"max(c.queue != -1) from cards c where c.type != 0{not_skipped} group by 1, 2", day_cutoff):
        if ago is not None and ago >= 0:
            out.setdefault(did, {})[int(ago)] = bool(active)
    return out


def tree_days(days: dict, dids: Iterable, since_ago: int | None = None, suspended: bool = True) -> set:
    """The trees (as `ago`) the decks `dids` grow together, from load_tree_days' answer:
    none older than `since_ago` days, and none made only of suspended cards unless the
    forest keeps them (`suspended`)."""
    out = set()
    for did in dids:
        for ago, active in days.get(did, {}).items():
            if (suspended or active) and (since_ago is None or ago <= since_ago):
                out.add(ago)
    return out


def day_search(days_ago_from: int, until_days_ago: int | None = None, suspended: bool = False) -> list:
    """Anki search terms for the cards a tree (or the deep forest) holds.

    `introduced:N` means "first studied within the last N days", so one day is the
    difference of two of them. Unless the forest keeps suspended cards (`suspended`), they
    are excluded, because the forest does not count them either - without that the
    tooltip and the browser disagree.
    """
    newest = days_ago_from if until_days_ago is None else until_days_ago
    terms = [f"introduced:{days_ago_from + 1}"] + ([] if suspended else ["-is:suspended"])
    if newest > 0:
        terms.append(f"-introduced:{newest}")
    return terms


def day_answer_times(db, day_cutoff: int, offset: int) -> dict:
    """Each card's median answer time on the clicked day, in milliseconds, retries included."""
    return days_answer_times(db, day_cutoff, [(offset, offset)])


def day_card_totals(db, day_cutoff: int, offset: int, mode: str) -> dict:
    """Attempts or total milliseconds per card on one day, including learning and retries."""
    return days_card_totals(db, day_cutoff, [(offset, offset)], mode)


def _days_where(day_cutoff: int, runs: list) -> tuple:
    """The revlog ids of the days in `runs` ((first, last) offsets from today, 0 today), as a
    where clause and its arguments: nested as _any_of nests a search, so a thousand days picked
    apart stay within SQLite's depth (Anki 2.1.50: "Expression tree is too large")."""
    args = []
    for first, last in runs:
        args += [(day_cutoff + (first - 1) * DAY_SECS) * 1000, (day_cutoff + last * DAY_SECS) * 1000]
    return _any_of(["(id >= ? and id < ?)"] * len(runs), " or "), args


def days_answer_times(db, day_cutoff: int, runs: list) -> dict:
    """Each card's median answer time over the days in `runs` (days picked on the heatmap), in
    milliseconds, retries included."""
    where, args = _days_where(day_cutoff, runs)
    times = {}
    for cid, elapsed in db.all(
        f"select cid, time from revlog where {where} "
        f"and {ANSWERED}", *args):
        times.setdefault(cid, []).append(elapsed)
    return {cid: median(values) for cid, values in times.items()}


def days_card_totals(db, day_cutoff: int, runs: list, mode: str) -> dict:
    """Attempts or total milliseconds per card over the days in `runs` (days picked on the
    heatmap), including learning and retries."""
    where, args = _days_where(day_cutoff, runs)
    aggregate = "count()" if mode == "reviews" else "sum(time)"
    return dict(db.all(
        f"select cid, {aggregate} from revlog where {where} "
        f"and {ANSWERED} group by cid", *args))


def calendar_search(db, offset: int, today: int, due: bool = False) -> list:
    """Anki search terms for a study calendar day, `offset` days from today (`today` the
    scheduler's day number): the cards reviewed that day, studied again since or not
    (`prop:rated=-N`, "answered N days ago", in every Anki from 2.1.45: `rated:N` is "answered
    within the last N days", and the difference of two leaves out a card answered again since),
    or for a day ahead, the cards due that day, as load_due counts them: a card a filtered deck
    has borrowed by its home deck's due, which an older Anki's `prop:due` doesn't read. Today
    with `due`: the cards due today, as load_due counts them (overdue, and learning by the clock)."""
    if due and offset == 0:  # (is:learn would add cards in a relearning step of days, due later)
        learning = [cid for (cid,) in db.all("select id from cards where queue = 1 order by id")]
        # is:due reads a borrowed card's due in the filtered deck (its place in it, long past), not
        # its home deck's: those come by id, the ones load_due counts
        borrowed = [cid for (cid,) in db.all(
            f"select c.id from cards c where {HAS_DUE_DAY} and c.odid != 0 "
            f"and (({HOME_DUE}) <= ? or c.odue >= {TIMESTAMP}) order by c.id", today)]
        cids = ",".join(map(str, learning + borrowed))
        return [f"((is:due -deck:filtered) OR cid:{cids})" if cids else "is:due -deck:filtered", "-is:suspended", "-is:buried"]
    if offset > 0:
        borrowed = [cid for (cid,) in db.all(
            f"select c.id from cards c where {HAS_DUE_DAY} and c.odid != 0 and c.odue = ? order by c.id", today + offset)]
        # (and a new card lent to a filter that doesn't reschedule, which prop:due takes its place among the new cards for a due day)
        new = [cid for (cid,) in db.all(
            "select id from cards where type = 0 and odid != 0 and odue = ? order by id", today + offset)]
        terms = [f"(prop:due={offset} OR cid:{','.join(map(str, borrowed))})" if borrowed else f"prop:due={offset}"]
        return terms + ([f"-cid:{','.join(map(str, new))}"] if new else [])
    return [f"prop:rated={offset}" if offset else "rated:1"]


def first_study(db, cid: int) -> bool:
    """Whether the answer just logged for card `cid` is the first of its that counts: the one that
    plants it."""
    return (db.scalar(f"select {PREVIEW} from revlog where cid = ? order by id desc limit 1", cid) == 0
            and db.scalar(f"select count() from revlog where cid = ? and {TREE_ANSWER}", cid) == 1)


def study_search(runs: list, suspended: bool = False) -> list:
    """Anki search terms for the cards a tree that holds its days' study holds (tree_rule), `runs`
    of days as calendar_days_search has them: the cards answered on them, but those new again (reset,
    or only looked at), and the suspended ones unless the forest keeps them."""
    return calendar_days_search(runs) + ["-is:new"] + ([] if suspended else ["-is:suspended"])


def calendar_days_search(runs: list) -> list:
    """Anki search terms for the days picked on the heatmap, `runs` of them as (first, last) days
    from today (0: today), as calendar_search finds one day: the cards answered on them. A run up
    to today is one term (`prop:rated>=-N`, answered since); any other is its days one by one
    (`prop:rated>=-N prop:rated<=-M` would also match a card answered only before and after it)."""
    terms = []
    for first, last in runs:
        if last == 0:
            terms.append(f"prop:rated>={first}" if first else "rated:1")
        else:
            terms += [f"prop:rated={d}" for d in range(first, last + 1)]
    return [_any_of(terms)] if terms else []


OR_FLAT = 64  # terms side by side in one group, at most: see _any_of


def _any_of(terms: list, joint: str = " OR ") -> str:
    """`terms` joined by OR, in nested groups of at most OR_FLAT: SQLite reads a flat chain of
    a thousand as a tree a thousand deep and gives up ("Expression tree is too large (maximum
    depth 1000)"): three years of days picked, a day dropped in the middle. (`joint`: SQL's own
    " or ", for _days_where.)"""
    if len(terms) == 1:
        return terms[0]
    if len(terms) > OR_FLAT:
        step = -(-len(terms) // OR_FLAT)
        terms = [_any_of(terms[i:i + step], joint) for i in range(0, len(terms), step)]
    return "(" + joint.join(terms) + ")"


def days_ago(ts_seconds: float, day_cutoff: int) -> int:
    """0 for today's Anki day, 1 for yesterday, ... (respects the rollover hour)."""
    return int((day_cutoff - 1 - ts_seconds) // DAY_SECS)


def load_deck_firsts(db, excluded: Iterable | None = None, since: int | None = None) -> list:
    """Each deck's own cards (by home deck): (deck id, cards, new cards left, the newest of their
    first answers as a revlog id, or None). A suspended card never studied is left out: put aside,
    not waiting to be learned. `since` (a revlog id): only first answers from then on, a card first
    answered before it as one never answered: all a year's finished decks ask (whether the newest is
    in the year), read from that part of the log alone (by its id) and each such card's first entry,
    not the whole log grouped by card (1M reviews: 2 s, against 0.3)."""
    in_decks, _only = _filters(None, excluded)
    if since is None:
        firsts, args = f"select cid, min(id) as first from revlog where {ANSWERED} group by cid", ()
    else:
        # (in the inner query `ease` and `type` are its own rows': o's)
        firsts = (f"select cid, min(id) as first from revlog r where id >= ? and {ANSWERED} group by cid "
                  f"having not exists (select 1 from revlog o where o.cid = r.cid and o.id < ? and {ANSWERED})")
        args = (int(since), int(since))
    return db.all(
        "select coalesce(nullif(c.odid, 0), c.did), count(), sum(c.type = 0), max(f.first) from cards c "
        f"left join ({firsts}) f on f.cid = c.id "
        f"where not (c.type = 0 and c.queue = -1){in_decks} group by 1", *args)


def day_date(days: int, day_cutoff: int) -> _dt.date:
    """Calendar date of an Anki day (the day that ends at the matching cutoff)."""
    return _dt.datetime.fromtimestamp(day_cutoff - days * DAY_SECS - DAY_SECS // 2).date()


def day_start(date: _dt.date, day_cutoff: int) -> int:
    """When the Anki day on this calendar date began: at the rollover hour, not midnight."""
    days = (day_date(0, day_cutoff) - date).days
    return day_cutoff - (days + 1) * DAY_SECS

