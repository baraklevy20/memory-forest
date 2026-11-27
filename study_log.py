"""What the forest reads from a collection: its cards and review log, fetched once, and
how Anki days map to dates and to searches.

This module never imports aqt, so it runs in unit tests and in the dev export
script against a plain sqlite3 connection.
"""

from __future__ import annotations

import bisect
import datetime as _dt
from collections.abc import Iterable
from dataclasses import dataclass, field

if __package__:
    from .numeric import median
else:  # tests and dev scripts import this as a top-level module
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


def load_rows(db, day_cutoff: int, dids: list | None = None,
              excluded: Iterable | None = None, since: int | None = None, suspended: bool = False,
              skip: Iterable | None = None, log: ReviewLog | None = None) -> Rows:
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
    first_last, day_reviews, day_time = (log or ReviewLog()).read(db, day_cutoff, only, since_ms)
    if since_ms:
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
    return Rows(cards, first_last, recent_lapses, set(day_reviews), total, today, leeches, dict(day_reviews),
                {d: ms // 1000 for d, ms in day_time.items()})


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
        self.first_last: dict = {}
        self.day_reviews: dict = {}
        self.day_time: dict = {}  # days ago -> milliseconds its answers took (what the heatmap's Time shades by)

    def read(self, db, day_cutoff: int, only: str, since_ms: int) -> tuple:
        """(first_last, day_reviews, day_time) as load_rows has always counted them: `only` is
        _filters' condition on the review log, `since_ms` when the forest begins."""
        key = (day_cutoff, only, since_ms)
        newest = db.scalar("select max(id) from revlog") or 0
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
    day, spans = _spans(day_cutoff, only)
    oldest = db.all(f"select max({day}) from revlog where id < ? and not {PREVIEW}{only}", day_cutoff * 1000)[0][0]
    if oldest is None:
        return None
    studied = {d for (d,) in db.all(f"select distinct {day} from revlog where {ANSWERED} and id < ?{only}",
                                    day_cutoff * 1000)}
    # due from due_on back to the day after the next answer, or (its last answer) to today while
    # the card is in learning or review: each span's ends, summed into each day's count
    # (the last answer of a card suspended, buried or deleted since: -1 here, its end worked out
    # below from the days studied)
    ranges = (f"select min(due_on, {oldest}) as older, case when next is not null then next + 1 "
              f"when cid in (select id from cards where queue in (1, 2, 3)) then 0 else -1 end as newer from ({spans}) "
              "where due_on is not null")
    due = [0] * (oldest + 2)
    after = sorted(studied)  # (days ago, the most recent first)
    for older, newer, n in db.all(f"select older, newer, count() from ({ranges}) where older >= max(newer, 0) group by 1, 2"):
        if newer < 0:  # due until the first day studied on or after its due day
            at = bisect.bisect_right(after, older)  # (the first day studied on or after it)
            newer = after[at - 1] + 1 if at else 0
            if newer > older:
                continue
        due[newer] += n
        due[older + 1] -= n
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
    return {day: (gone, cards) for day, gone, cards in db.all(
        f"select (? - 1 - id / 1000) / {DAY_SECS}, count(distinct case when cid not in (select id from cards) then cid end) as gone, "
        f"count(distinct cid) from revlog where {ANSWERED} and id < ?{only} group by 1 having gone > 0",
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


def load_day_answer_time(db, day_cutoff: int, dids: list | None, excluded: Iterable | None = None,
                         skip: Iterable | None = None, since_ms: int = 0) -> dict:
    """{days ago: median seconds} per answer, using Anki's logged times, from `since_ms` on (all
    of them for 0). Zero times are included; manual reschedules and unanswered cards are
    excluded. The database takes each day's median: a big collection has hundreds of thousands."""
    _in_decks, only = _filters(dids, excluded, skip)
    since = f" and id >= {int(since_ms)}" if since_ms else ""
    answers = (f"select (? - 1 - id / 1000) / {DAY_SECS} as ago, time from revlog "
               f"where {ANSWERED} and id < ?{only}{since}")
    ranked = (f"select ago, time, row_number() over (partition by ago order by time) as r, "
              f"count() over (partition by ago) as n from ({answers})")
    return {ago: ms / 1000 for ago, ms in db.all(
        f"select ago, avg(time) from ({ranked}) where r in ((n + 1) / 2, (n + 2) / 2) group by ago",
        day_cutoff, day_cutoff * 1000)}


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
    in_decks, _only = _filters(dids, excluded, skip)
    since_ms = (day_cutoff - days * DAY_SECS) * 1000
    out: dict = {}
    for _cid, first in db.all(
        f"select c.id, (select min(r.id) from revlog r where r.cid = c.id and {TREE_ANSWER_R}) "
        "from cards c join notes n on n.id = c.nid "
        f"where lower(n.tags) like '% leech %' and c.queue != -1 and c.ivl >= {CURED_IVL}{in_decks} "
        f"and exists (select 1 from revlog r where r.cid = c.id and r.ivl >= {CURED_IVL} "
        f"and r.lastIvl < {CURED_IVL} and r.id >= ?)", since_ms):
        if first is None:
            continue
        ago = days_ago(first / 1000, day_cutoff)
        if ago >= 0:
            out[ago] = out.get(ago, 0) + 1
    return out


def load_deck_days(db, day_cutoff: int, dids: list, suspended: bool = False, skip: Iterable | None = None) -> set:
    """The `ago` values of the trees a deck would grow, without building its forest.

    Deck screens only need to know which of the main forest's trees hold this deck's
    cards, and that is one query instead of the whole pipeline. The `skip` cards hold none.
    """
    ids = ",".join(str(int(d)) for d in dids)
    not_skipped, _only = _filters(None, None, skip)
    rows = db.all(
        "select distinct (? - 1 - coalesce((select min(r.id) from revlog r "
        f"where r.cid = c.id and {TREE_ANSWER_R}), c.id) / 1000) / {DAY_SECS} "
        f"from cards c where c.type != 0{'' if suspended else ' and c.queue != -1'} and (c.did in ({ids}) or c.odid in ({ids})){not_skipped}",
        day_cutoff,
    )
    return {int(row[0]) for row in rows if row[0] is not None and row[0] >= 0}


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

