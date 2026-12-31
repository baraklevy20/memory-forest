"""Everything one forest panel is drawn from: the trees (cached until the collection
changes), the day's scene and weather (live_weather.py), and the numbers the page shows."""

from __future__ import annotations

import copy
import datetime as _dt
import threading
import time
from types import SimpleNamespace

from aqt import mw

from . import (
    events_state,
    panel_cache,
    forest_data,
    heatmap_look,
    i18n,
    journal,
    live_weather,
    marks,
    milestones,
    news,
    planting_words,
    presets,
    scene,
    snapshot as collection_snapshot,
    study_log,
    tree_rule,
    year_log,
)
from .edition import debug_available, debug_edition, language
from .phone_note import phone_cards
from .recap import finished as finished_decks
from .recap import for_page as recap_for_page
from .scope import anki_today, changes, counts_since, day_cutoff, deck_ids, excluded_decks, since, trees_since
from .seasons import follow_season, season_returns
from .seasons import today as scenery_day
from .snapshot import current
from .state import (
    ANIMATION_VALUES,
    MAX_WIDTH_DEFAULT,
    MAX_WIDTH_MAX,
    MAX_WIDTH_MIN,
    MODULE,
    TEST_TREES_DEFAULT,
    TEST_TREES_MAX,
    WEEK_START_DAYS,
    animation_mode,
    calendar_fill,
    calendar_on,
    calendar_shade,
    calendar_view,
    calendar_width,
    clamp_int,
    config,
    forget_remembered,
    hidden_visitors,
    keeps_suspended,
    layout,
    load_state,
    log,
    remembered,
    save_state,
    settings_open,
    shows_record,
    snapshot_remembered,
    start_warming,
    stop_warming,
    streak_from_start,
    take_remembered,
    streak_week,
    streak_week_since,
    week_start,
)

# what each tree holds that the page never reads (it goes to the phone as well, at every sync)
PAGE_LEAVES_OUT = ("mature", "day", "own", "opens")
# zooming in among the trees (web/visit.js): held back for 1.8.0 (False: on only while debugging as
# this copy itself); True releases it, with its release note and the docs' zoom section (in git at
# 2dd582a: release_notes.json "zoom-1.7", README.md and docs/ankiweb.html "Zoom into your forest")
ZOOM_RELEASED = False
# the 1.8 animals (milestones.ANIMALS_RELEASED, the switch): held back, they are on only while
# debugging as this copy itself, as zoom is
milestones.debugging = lambda: debug_available() and not debug_edition()
# the study calendar shows the cards due this many days ahead (today first)
CALENDAR_DUE_DAYS = 800  # (time enough for the next whole year)
NEW_TREE_GLOW_DAYS = 7  # how long from its first tree a forest's new trees glow on their day
# the test forest's reviews in the calendar: a few for each card a day learned, or a day's worth
TEST_REVIEWS_PER_CARD, TEST_DAY_REVIEWS = 4, 40
# the made-up forest's days' time: seconds a review, from a quick day to a slow one, by the day
# (fixed, so a made-up day takes the same time each time it is drawn)
TEST_SECS_PER_REVIEW = (5, 12)
# on a deck screen the test forest lights every this-many-th tree, having no real decks
TEST_LIT_EVERY = 5
# the trees of each forest's deep forest, as last sent (by deck id, "" for the deck list's), while
# zoom is on: the page asks for them when zoomed in among the trees (web/visit.js), to draw them
# one by one
_deep: dict[str, list] = {}


def _for_page(tree: dict) -> dict:
    return {k: v for k, v in tree.items() if k not in PAGE_LEAVES_OUT}


def deep_trees(key: str) -> list:
    """The trees the deep forest of the forest last sent for deck `key` holds, oldest first."""
    return [_for_page(t) for t in _deep.get(key, [])]


# what a background warm (prepare_warm/run_warm) is doing on this thread: its reads and writes
# go to the copies it was handed, never to the caches the page is drawn from
_warm_layers = threading.local()


class _Cache(dict):
    """A cache the payload keeps. In a background warm thread its reads and writes go to the
    copy handed to that warm; on the GUI thread it is the plain dict it looks like."""

    def __init__(self, name: str):
        super().__init__()
        self._name = name

    def _raw(self):
        layers = getattr(_warm_layers, "layers", None)
        if layers is not None:
            found = layers.get(self._name)
            if found is not None:
                return found
        return self

    def get(self, key, default=None):
        return dict.get(self._raw(), key, default)

    def __getitem__(self, key):
        return dict.__getitem__(self._raw(), key)

    def __setitem__(self, key, value):
        dict.__setitem__(self._raw(), key, value)

    def __delitem__(self, key):
        dict.__delitem__(self._raw(), key)

    def __contains__(self, key):
        return dict.__contains__(self._raw(), key)

    def __iter__(self):
        return iter(dict.keys(self._raw()))

    def __len__(self):
        return dict.__len__(self._raw())

    def clear(self):
        dict.clear(self._raw())

    def setdefault(self, key, default=None):
        return dict.setdefault(self._raw(), key, default)

    def update(self, *args, **kwargs):
        dict.update(self._raw(), *args, **kwargs)

    def keys(self):
        return dict.keys(self._raw())

    def values(self):
        return dict.values(self._raw())

    def items(self):
        return dict.items(self._raw())

    def pop(self, key, *default):
        return dict.pop(self._raw(), key, *default)

    def popitem(self):
        return dict.popitem(self._raw())

    def copy(self):
        return dict.copy(self._raw())

    def __repr__(self):
        return repr(self._raw())


_forest_cache = _Cache("forest")
# each forest's review log, read whole once and then only what was added (study_log.ReviewLog)
_logs = _Cache("logs")
# each heatmap's median answer times, read whole once and then only the days added to (study_log.AnswerTimes)
_answer_times = _Cache("answer_times")

# bumped whenever the collection's study data is read afresh (a sync, a collection opened),
# so a warm or a cached payload worked out before it is never taken up after
_generation = 0


def generation() -> int:
    """Which fresh reading of the collection this is (see after_sync)."""
    return _generation


def after_sync() -> None:
    """After a sync, read everything afresh next time: it may have brought in old reviews,
    moved cards between decks or taken reviews away, none of which scope.changes sees (as a
    review deleted by hand, or by Check Database, isn't seen before the next sync, restart or
    new day)."""
    global _generation
    _generation += 1
    _logs.clear()
    _answer_times.clear()
    _forest_cache.clear()
    _deep.clear()
    forget_remembered()


def collection_loaded(_col=None) -> None:
    """A collection was opened: the profile's, or one put in its place - a .colpkg imported,
    a backup restored, a full sync downloaded. That one has the same path as the one before,
    so the review log kept for it (only read on from where it stopped) and everything worked
    out from it must go, or the totals, streak and ponds stay the old collection's.

    panel.json is kept: its key includes the collection's identity (path, file and creation
    time), so a genuinely different collection misses it and is built now, while an ordinary
    startup can draw the last session's payload at once and warm the fresh one off the GUI
    thread."""
    after_sync()
    panel_cache.forget(remove_file=False)


def effective_config(cfg: dict | None = None) -> dict:
    """The config with the seasonal scenery and heatmap look applied for today (the one
    payload() draws with); saved when it changes, as seasons.follow_season and
    heatmap_look.follow_season do."""
    return heatmap_look.follow_season(follow_season(config() if cfg is None else cfg))


def prepare_warm(did: int | None, highlight: bool, show_forest: bool, cfg: dict, changed) -> dict:
    """The GUI thread's part of a background warm: the copies it will read and build on,
    taken here so the warm thread never touches the ones the page is using or the
    collection's backend (see snapshot.py). The database copy is attached by
    attach_snapshot() once the short collection task has made it."""
    cfg = copy.deepcopy(cfg)
    view = None
    try:
        # (load the language's words on the GUI thread before the task thread asks for any)
        i18n.set_override(language(cfg))
        i18n.page_strings()
        base = snapshot_remembered()
        source = mw.col
        view = collection_snapshot.capture(source)
        return {
            "did": did, "highlight": highlight, "show_forest": show_forest,
            "cfg": cfg, "changed": changed, "snapshot": view, "source": source,
            "layers": {
                "forest": {key: value for key, value in _forest_cache.items()},
                "logs": {key: (owner, log_.clone() if log_ is not None else None)
                         for key, (owner, log_) in _logs.items()},
                "answer_times": {key: times.clone() for key, times in _answer_times.items()},
                "finished": {key: value for key, value in _finished_cache.items()},
            },
            "remembered": dict(base),
            "remembered_base": base,
        }
    except Exception:
        if view is not None:
            view.close()
        raise


def attach_snapshot(prepared: dict, db_path: str, directory: str) -> None:
    """Attach the collection copy made by collection_snapshot.copy_to_temp() to a warm."""
    collection_snapshot.attach_copy(prepared["snapshot"], db_path, directory)
    prepared["source"] = None


def discard_warm(prepared: dict) -> None:
    """Let go of a warm that was prepared but never started (a task that could not be queued)."""
    prepared.pop("source", None)
    view = prepared.get("snapshot")
    if view is not None:
        view.close()


def run_warm(prepared: dict) -> dict:
    """The task thread's part of a background warm: work out the payload into the copies
    prepare_warm took, saving and changing nothing (_dry), and return the filled copies.
    Collection reads go to the read-only copy attached to the snapshot, never to Anki's
    backend, so this task does not need Anki's collection executor."""
    view = prepared["snapshot"]
    try:
        if view.db is None:
            raise RuntimeError("warm snapshot has no database copy")
        start_warming(prepared["remembered"])
        _warm_layers.layers = prepared["layers"]
        with collection_snapshot.using(view):
            payload(prepared["did"], prepared["highlight"], prepared["show_forest"],
                    _cfg=prepared["cfg"], _changed=prepared["changed"], _dry=True)
    finally:
        _warm_layers.layers = None
        stop_warming()
        view.close()
    return {"layers": prepared["layers"], "remembered": prepared["remembered"],
            "remembered_base": prepared["remembered_base"]}


def take_warm(warmed: dict) -> None:
    """The GUI thread's part of a background warm, once it is still current: take up the
    caches it worked out, so the payload worked out next is cheap. Remembered answers the
    GUI thread changed meanwhile are left as they are."""
    layers = warmed["layers"]
    _forest_cache.update(layers["forest"])
    _logs.update(layers["logs"])
    _answer_times.update(layers["answer_times"])
    _finished_cache.update(layers["finished"])
    take_remembered(warmed["remembered"], warmed.get("remembered_base"))


def _forest(did: int | None = None, cfg: dict | None = None, changed=None) -> dict:
    """Forest data for the whole collection, or one deck and its subdecks. Recomputed only
    when the study data (scope.changes, `changed` if already read), the day or the decks and
    dates it counts change."""
    col = current()
    cfg = config() if cfg is None else cfg
    cutoff = day_cutoff(col)
    excluded, start, suspended, skip = excluded_decks(cfg), trees_since(cfg), keeps_suspended(cfg), phone_cards()
    counted = counts_since(cfg, cutoff)  # (the trees from before the start date kept: what counts from it)
    changed = changes() if changed is None else changed
    rule = tree_rule.from_config(cfg)  # what plants a tree
    key = (changed, cutoff, frozenset(excluded), start, counted, suspended, frozenset(skip), rule)
    cached = _forest_cache.get(did)
    if changed is not None and cached and cached[0] == key:
        return cached[1]
    # (a day's minimum counts all your study together, so a deck's own forest has its trees on the
    # days the whole forest does: that one's, kept from the deck list as a rule)
    planted = None if rule.plain or not did else _forest(None, cfg, changed)["planted"]
    started = time.perf_counter()
    dids = deck_ids(did, excluded) if did else None
    owner, log_ = _logs.get(did, (None, None))
    here = getattr(col, "path", None) or id(col)  # which collection, without keeping it alive
    if owner != here:
        log_ = study_log.ReviewLog()
    rows = study_log.load_rows(col.db, cutoff, dids, excluded=excluded, since=start, suspended=suspended, skip=skip, log=log_, rule=rule)
    value = forest_data.build_forest(rows, cutoff, col.sched.today, time.time(), counted, rule, planted)
    log(f"built {len(value['trees'])} trees{f' for deck {did}' if did else ''} in {(time.perf_counter() - started) * 1000:.0f} ms")
    # the whole collection's, and the last deck screen's: one per deck ever opened adds up.
    # Only a deck's own build lets the one before go: the whole collection's leaves it, so
    # going back to the deck list and opening the same deck again reads nothing afresh
    if did is not None:
        for kept in (_forest_cache, _logs):
            for other in [d for d in kept if d is not None and d != did]:
                del kept[other]
    _forest_cache[did] = (key, value)
    _logs[did] = (here, log_)
    return value


def _new_ancient_today(forest: dict, today: _dt.date, start: str | None = None) -> bool:
    """True on the day a tree of this forest first turns ancient (remembered across restarts
    in user_files). Which trees turned that day is remembered too: a start date set later the
    same day, or a deck left out, takes the news away with the tree.

    The ancient trees are remembered for each start date (`start`, None for none) as for the
    animals: the first look at a forest begun on another day takes in the ones it has without
    a word, so unticking a start date announces none of the old forest's long-ancient trees
    (and so for each rule that plants them, `forest`'s own: tree_rule.Rule.key).
    Nothing the settings dialog previews is remembered."""
    state = load_state()
    days = sorted(t["day"] for t in forest["trees"] if t["stage"] == forest_data.ANCIENT)
    every = state.get("ancient") if isinstance(state.get("ancient"), dict) else {}
    key = forest.get("rule", tree_rule.PLAIN).key + ("all" if start is None else f"from {start}")
    known = every.get(key, state.get("ancient_days") if key == "all" else None)  # (where 1.1 kept them)
    event = state.get("ancient_event") == today.isoformat()
    turned = set() if known is None else set(days) - set(known)
    if not settings_open() and (known is None or turned):
        if turned:
            # the ones known before stay known: a deck left out and brought back again, or an
            # earlier start date, must not celebrate its old ancient trees a second time
            turned |= set(state.get("ancient_event_days") or []) if event else set()
            state.update(ancient_event=today.isoformat(), ancient_event_days=sorted(turned))
            event = True
        # (a tree that turned today is news once, whichever start date shows it later)
        every = {k: sorted(set(v) | turned) for k, v in every.items() if isinstance(v, list)}
        state["ancient"] = dict(every, **{key: sorted(set(days) | set(known or []))})
        state.pop("ancient_days", None)
        save_state(state)
    return event and bool(set(state.get("ancient_event_days") or []) & set(days))


def _deck_name(name: str, dids: list | None) -> str:
    """The remembered name for one choice of decks: each keeps its own answer, so a deck opened
    again finds its days and times still there instead of only the last deck's."""
    return name if not dids else name + ":" + ",".join(str(int(d)) for d in dids)


def _lit_by_deck(forest: dict, did: int, test: bool, cfg: dict, changed=None) -> dict:
    """The main forest with each tree marked dim unless it holds some of this deck's cards."""
    if test:
        lit = {t["ago"] for t in forest["trees"][::TEST_LIT_EVERY]}
    else:
        col = current()
        dids, suspended, skip = deck_ids(did, excluded_decks(cfg)), keeps_suspended(cfg), phone_cards()
        cutoff = day_cutoff(col)
        # (a tree that holds its days' study: lit if any of them had the deck's cards in it)
        load = study_log.load_deck_days if tree_rule.from_config(cfg).plain else study_log.load_deck_study_days

        def read():
            if load is study_log.load_deck_days:
                # (the main forest's log already has each card's first answer: no query per card)
                owner, log_ = _logs.get(None, (None, None))
                here = getattr(col, "path", None) or id(col)
                return load(col.db, cutoff, dids, suspended, skip,
                            first_last=log_.first_last if log_ is not None and owner == here else None)
            return load(col.db, cutoff, dids, suspended, skip)

        lit = remembered(_deck_name("deck_days", dids),
                         changed and (changed, cutoff, tuple(dids), suspended, frozenset(skip), load.__name__), read)
    trees = [dict(t, dim=lit.isdisjoint(range(t["ago"], t.get("from", t["ago"]) + 1))) for t in forest["trees"]]
    return dict(forest, trees=trees, lit_count=sum(1 for t in trees if not t["dim"]))


def tree_days(from_ago: int, to_ago: int) -> list | None:
    """The days (as days ago, oldest first) whose study the trees planted from `from_ago` to `to_ago`
    days ago hold, for a click on one or on the deep forest: with a daily minimum, not the days
    between that stayed under it. None by the plain rule, whose trees hold new cards."""
    cfg = config()
    rule = tree_rule.from_config(cfg)
    if rule.plain:
        return None
    if from_ago == to_ago or rule.kind == tree_rule.EVERY:
        return list(range(from_ago, to_ago - 1, -1))
    return sorted((d for d in _forest(None, cfg)["planted"].days if to_ago <= d <= from_ago), reverse=True)


def _progress(forest: dict) -> str:
    """How far today is from its tree, by a rule with something to count ("9 of 15 minutes today. 6
    more to plant a tree."), until it is planted; with "every" after it too, as the rest counts
    towards the next one. Nothing by the plain rule."""
    planted, rule = forest.get("planted"), forest.get("rule")
    if planted is None or (rule.kind == tree_rule.STUDY and 0 in planted.days):
        return ""
    have, more = rule.shown(planted.count), rule.amount - rule.shown(planted.count)
    amount = planting_words.amount(rule.amount, rule.unit)
    if rule.kind == tree_rule.STUDY:
        return i18n.t("planting.have_of_amount_today", have=i18n.num(have), amount=amount, more=i18n.num(more))
    return i18n.t("planting.have_of_amount_towards_the_next", have=i18n.num(have), amount=amount)


def debug_tools(cfg: dict):
    """The debug tools (the made-up test forest, the timeline of events) while debug is on;
    None otherwise - and in a release, which ships without them (edition.debug_available)."""
    if not debug_available(cfg):
        return None
    from . import debug_events, fake_forest
    return SimpleNamespace(debug_events=debug_events, fake_forest=fake_forest)


_UNSET = object()


def payload(did: int | None = None, highlight: bool = False, show_forest: bool = True, *,
            _cfg: dict | None = None, _changed=_UNSET, _dry: bool = False) -> dict:
    cfg = _cfg if _cfg is not None else effective_config()
    if not _dry:
        i18n.set_override(language(cfg))
    # the test forest is a developer's tool, so it only exists while debug is on
    tools = debug_tools(cfg)
    test = bool(tools) and bool(cfg.get("test_forest", False))
    changed = None if test else (changes() if _changed is _UNSET else _changed)  # read once: everything below that is kept goes by it
    forest = (dict(tools.fake_forest.make(clamp_int(cfg.get("test_trees"), TEST_TREES_DEFAULT, 0, TEST_TREES_MAX)), test=True) if test
              else _forest(None if highlight else did, cfg, changed))
    if highlight and did:
        forest = _lit_by_deck(forest, did, test, cfg, changed)
    # a forest's first week, as it grew: not begun again by an asteroid. A deck's own forest has one
    # of its own (its first tree this week, in a collection years old); the main forest, that deck lit
    # on its screen, the main forest's
    first = forest["trees"]
    first_week = bool(first) and first[0]["ago"] < NEW_TREE_GLOW_DAYS
    # Nature and the other study events, on every forest: a deck's screen acts as the main one
    own = did if did and not highlight else None
    progress = _progress(forest)
    planted = forest["trees"]  # (every tree the year's study planted, before Merciless takes any: the year's recap counts them)
    forest, extras = events_state.apply(forest, cfg, test, changed, own, frozenset() if test or not milestones.released() else _streak_skips(forest, cfg, own, changed))
    if tools:
        forest, extras = tools.debug_events.apply(forest, extras, cfg)
    now = _dt.datetime.now()
    today = anki_today()  # (Anki's day: until the rollover hour, still yesterday's anniversaries)
    all_trees = forest["trees"]
    ann_all = milestones.anniversaries(all_trees, today)
    start = str(cfg.get("ignore_before")) if trees_since(cfg) is not None else None  # (its trees' start)
    new_ancient = False if test or (did and not highlight) or _dry else _new_ancient_today(forest, today, start)

    forest = forest_data.merge_old(forest)  # the oldest trees become one deep-forest band
    drawn = len(forest["trees"])
    merged_count = len(all_trees) - drawn
    zoom = ZOOM_RELEASED or (debug_available(cfg) and not debug_edition(cfg))
    if zoom and not _dry:  # (kept only while the page can zoom in to ask for them)
        _deep[str(did or "")] = all_trees[:merged_count]
    # the page can only glow trees it draws; the journal still names any of them
    ann = [i - merged_count for i in ann_all if i >= merged_count]
    # (in a forest's first week the day's new tree is a sprout that's easy to miss: the same glow finds it)
    if first_week and all_trees and all_trees[-1]["ago"] == 0:
        ann = [len(all_trees) - 1]

    real, place, weather_error = (None, None, "") if _dry else live_weather.for_config(cfg)

    day = scenery_day(cfg)  # today, or the debug date: the scenery is chosen for it
    mood = scene.choose_mood(cfg, _dt.datetime.combine(day, now.time()), real, place)
    evs = scene.events(forest["stats"], today, new_ancient)
    if not _dry:
        _log_day(cfg, day, today, mood, forest, test, did)
    calendar = _calendar(forest, all_trees, cfg, test, changed, did, highlight)

    # the year's look back, from Dec 1 to Jan 15 (recap.py, web/recap.js): on the deck list only (its
    # forest's corner, or under its heatmap when the forest is off), never the test forest's. Before
    # what's new: while its card has the corner, a note waits behind it, uncounted
    look_back = None if did or test else _recap(dict(forest, trees=all_trees), cfg, day, mood, changed, planted)

    # (a new install's first day on years of history: nothing else says where all these trees came from)
    if not did and len(all_trees) > 1 and not _dry and news.settling_in(1):
        welcome = i18n.t("journal.grown_from_your_reviews_since", date=i18n.day_month_year(_dt.date.fromisoformat(all_trees[0]["date"])))
    else:
        welcome = ""

    return {
        # each tree's count of cards known well only adds up to the animals' milestones, and
        # its day number is only for remembering ancient trees: the page needs neither
        "trees": [_for_page(t) for t in forest["trees"]],
        "stats": _page_stats(forest, cfg, test, did, highlight, changed, calendar),
        "visitors": milestones.for_page(forest["visitors"], current().sched.today),
        # (and with the 1.8 animals, what goes with them: _more_visitors)
        **_more_visitors(forest, cfg, tools),
        "anniversaries": ann,
        "mood": mood,
        "journal": events_state.news_line(extras) or journal.journal(dict(forest, trees=all_trees), mood, today, ann_all, evs,
                                                                     extras.get("stagnation", 0.0)) or welcome,
        # (no tree for want of new cards: that line has a link to what plants one, web/caption.js)
        "onlyReviews": journal.only_reviews(dict(forest, trees=all_trees)),
        # what plants a tree (tree_rule), for the page's words for one, and how far today is from it: under
        # the forest while the journal has nothing to say (never on the phone: it is this moment's)
        "plantBy": forest["rule"].kind if forest.get("rule") else tree_rule.NEW,
        "plantAmount": planting_words.amount(forest["rule"].amount, forest["rule"].unit) if forest.get("rule") else "",
        "progress": progress,
        "events": evs,
        "merged": forest.get("merged"),
        "forestSeed": forest["forest_seed"],
        "dayNumber": today.toordinal(),  # the animals take new places each day
        "testForest": test,
        "animations": ANIMATION_VALUES[animation_mode(cfg)],
        "tooltips": True,
        "i18n": i18n.page_strings(),  # the page's words in Anki's language (web/i18n.js)
        "zoom": zoom,
        "maxWidth": clamp_int(cfg.get("max_width"), MAX_WIDTH_DEFAULT, MAX_WIDTH_MIN, MAX_WIDTH_MAX),
        # where the forest and the heatmap sit round the deck list (web/core.js AF.arrange); a
        # deck's screen keeps them stacked, in the chosen order
        "layout": layout(cfg, deck_screen=bool(did)),
        "credit": mood.get("source") == "real",
        "weatherError": weather_error,
        "environmentName": i18n.scenery("env", mood["environment"]),
        **_scene_name(cfg, day),
        "inAnki": True,
        "channel": MODULE,  # clicks go back as "<channel>:...", so only this add-on answers them
        "deckId": did,
        "deckName": current().decks.name_if_exists(did) if did else None,
        "highlight": bool(highlight and did),
        "litCount": forest.get("lit_count"),
        # what's new: a note on the deck list's forest only (never counted as shown while that
        # screen has the heatmap alone, web/news.js), and the cog's dot on every one
        "news": None if did or not show_forest or _dry else news.note(cfg, day, held=bool(look_back and look_back.get("entry") == "card")),
        "newDot": "" if _dry else news.cog_dot(cfg),
        # the year's look back, from Dec 1 to Jan 15 (recap.py, web/recap.js): on the deck list only (its forest's
        # corner, or under its heatmap when the forest is off), never the test forest's; worked out above
        "recap": look_back,
        # the forest itself may be switched off on this screen while the study calendar is on
        "showForest": show_forest,
        # the study calendar (web/calendar/): the whole collection's on the main screen, the
        # deck's own on a deck's screen
        "calendar": _with_look(calendar, cfg, mood),
        **extras,
    }


# a week start as the page counts days (Date.getUTCDay: Sunday 0, Monday 1 .. Saturday 6)


def week_start_day(cfg: dict) -> int:
    """The day the study calendar's weeks start on, as the page counts days: the chosen one, or
    the system's (Qt's locale: a Mac's Language & Region setting, say), Monday if it can't say."""
    chosen = week_start(cfg)
    if chosen != "system":
        return WEEK_START_DAYS[chosen]
    try:
        from aqt.qt import QLocale
        day = QLocale.system().firstDayOfWeek()  # Qt counts Monday 1 .. Sunday 7
        return int(getattr(day, "value", day)) % 7
    except Exception:
        return WEEK_START_DAYS["monday"]


def _cards_changed(changed):
    """Of scope.changes, only the collection and how many cards it holds: what the heatmap's days
    before today go by (_day_counts, _free_runs, the deleted cards), as a review only ever adds to
    today. A card suspended, reset or moved with no review since changes which days were free,
    as it changes which of its old reviews count for the forest: seen the next day, or after a
    sync (after_sync), as there."""
    return changed and (changed[0], changed[3])


def _day_counts(cutoff: int, dids: list | None, excluded, skip, changed) -> tuple:
    """({days ago: reviews}, {days ago: seconds}) in the `dids` decks (the whole collection for
    None) but the `excluded` ones and the `skip` cards: today's read afresh each time (a few rows,
    by the log's index), the days before it remembered until the cards change (_cards_changed),
    the day ends or a sync brings reviews in. One read of the log gives both."""
    key = changed and (_cards_changed(changed), cutoff, tuple(dids or ()), frozenset(excluded), frozenset(skip))

    def load(since):
        return study_log.load_day_counts(current().db, cutoff, dids, excluded, since, skip)

    past = remembered(_deck_name("day_counts", dids), key,
                      lambda: {ago: v for ago, v in load(None).items() if ago > 0})
    out = dict(past)
    out.update(load(max(0, cutoff - study_log.DAY_SECS)))
    return ({ago: n for ago, (n, _seconds) in out.items()},
            {ago: seconds for ago, (_n, seconds) in out.items()})


def _day_reviews(cutoff: int, dids: list | None, excluded, begin: int | None, skip, changed) -> dict:
    """{days ago: reviews} in the `dids` decks (the whole collection for None) but the `excluded`
    ones and the `skip` cards, from `begin` (None: all of them): the days the caption's streak and
    the study calendar go by when they are not the forest's own."""
    reviews, _seconds = _day_counts(cutoff, dids, excluded, skip, changed)
    if begin is None:
        return reviews
    upto = study_log.days_ago(begin, cutoff)  # (begin is a day's start, scope.since)
    return {ago: n for ago, n in reviews.items() if ago <= upto}


def _day_time(cutoff: int, dids: list | None, excluded, skip, changed, oldest: int, known: dict | None = None) -> list:
    """The seconds spent reviewing on each day the heatmap shows, oldest first: `known`, the
    forest's own days' (study_log.ReviewLog) when the heatmap's days are its, else
    study_log.load_day_counts'."""
    seconds = known
    if seconds is None:
        _reviews, seconds = _day_counts(cutoff, dids, excluded, skip, changed)
    return [seconds.get(ago, 0) for ago in range(oldest, -1, -1)]


def _day_answer_time(cutoff: int, dids: list | None, excluded, skip, changed, oldest: int) -> list:
    """Daily median seconds per answer (study_log.AnswerTimes), remembered until the study data
    changes, and then only the days with new reviews read again (all of them when the cards
    change: _cards_changed). Each choice of decks keeps its own, so switching back to one already
    read carries on from its answers."""
    here = tuple(dids or ())
    times = _answer_times.setdefault(here, study_log.AnswerTimes())
    days = remembered(_deck_name("day_answer_time", dids),
                      changed and (changed, cutoff, tuple(dids or ()), frozenset(excluded), frozenset(skip)),
                      lambda: times.read(current().db, cutoff, dids, excluded, skip, _cards_changed(changed)))
    # (to a tenth of a second, as the heatmap shows them: every day goes to the page and the phone)
    return [None if days.get(ago) is None else round(days[ago], 1) for ago in range(oldest, -1, -1)]


def _page_stats(forest: dict, cfg: dict, test: bool, did: int | None, highlight: bool, changed, calendar: dict) -> dict:
    """The numbers the page shows, their streak the study calendar's. With a start date, the
    streak is still your real one, unbroken by it (a young forest is a choice of look, not a
    lapse): only the forest's own milestones (its animals, the journal's) go by the days since it
    began, from its stats as the forest has them. Unless the Heatmap tab says to count the streak
    from the start date, or the calendar on this screen shows nothing before it. Under the
    whole forest on a deck's screen the calendar is the deck's own, and so is the streak. A day
    with nothing due never breaks it (_free_days), as on the calendar."""
    stats = forest["stats"]
    if test:  # (the made-up days' streak, with the days off the calendar passes over)
        if not calendar or not calendar["daysOff"]:  # (no heatmap on this screen: None)
            return stats
        days = calendar["days"]
        studied = {len(days) - 1 - i for i, n in enumerate(days) if n}
        streak, _longest = forest_data._streaks(studied, frozenset(calendar["daysOff"]))
        return dict(stats, streak=streak, streak_week=streak_week(cfg))
    begin, kept = since(cfg), trees_since(cfg) is None  # (`kept`: the forest's days are all of them)
    calendar_here = calendar_on("decks" if did else "main", cfg)
    # (with the trees from before it kept, the calendar shows the days before it whatever the Heatmap tab says)
    from_start = begin is not None and (streak_from_start(cfg) or (calendar_here and not kept and not shows_record(cfg)))
    own = bool(did and highlight and calendar_here)
    cutoff, excluded, skip = day_cutoff(current()), excluded_decks(cfg), phone_cards()
    dids = deck_ids(did, excluded) if did and (own or not highlight) else None
    # the forest's own days when they are these (its decks, and from the start date only while
    # the streak counts from there too): read with it, nothing more to read
    forest_days = forest.get("day_reviews")
    if forest_days is not None and (dids is None) == (did is None or highlight) and from_start != kept:
        days = set(forest_days)
    else:
        days = set(_day_reviews(cutoff, dids, excluded, begin if from_start else None, skip, changed))
    free = _free_days(cutoff, dids, excluded, skip, changed)
    streak, longest = forest_data._streaks(days, free | _days_off(cfg, cutoff, days, free))
    return dict(stats, streak=streak, longest_streak=longest, streak_week=streak_week(cfg))


def _more_visitors(forest: dict, cfg: dict, tools) -> dict:
    """What the page needs for the 1.8 animals, while they are out (milestones.released): nothing
    while they are held back, and web/visitors.js then places 1.7's ten as 1.7 did."""
    if not milestones.released():
        return {}
    return {
        "moreVisitors": True,
        # (a debug switch: every animal out at once, not only the day's few in each place)
        "allVisitors": bool(tools) and bool(cfg.get("debug_animals_all_out")),
        "busyVisitors": bool(tools) and bool(cfg.get("debug_animals_busy")),
        # the animals you hid from the forest (a click on one in the field guide; actions.py hide_visitor)
        "hiddenVisitors": hidden_visitors(cfg),
        # the field guide (web/guide.js): every milestone, had or to come, and how far the next ones are
        "guide": milestones.guide(forest.get("milestone_stats") or forest["stats"], forest["visitors"]),
    }


def _streak_skips(forest: dict, cfg: dict, did: int | None, changed) -> frozenset:
    """The days (as days ago) the forest's streak passes over, as the heatmap's does: those with
    nothing due, and a streak of 5 or 6 days a week's days off. The animals' streaks go by it."""
    cutoff, excluded = day_cutoff(current()), excluded_decks(cfg)
    dids = deck_ids(did, excluded) if did else None
    free = _free_days(cutoff, dids, excluded, phone_cards(), changed)
    return free | _days_off(cfg, cutoff, set(forest.get("review_days") or ()), free)


def _days_off(cfg: dict, cutoff: int, review_days: set, free: frozenset, ago: int | None = None) -> frozenset:
    """The missed days (as `ago`) a streak of 6 or 5 days a week passes over (forest_data.days_off),
    in the heatmap's own weeks, from the day it was chosen (or `ago` days ago); none while it
    counts every day."""
    per_week, chosen = 7 - streak_week(cfg), streak_week_since(cfg)
    if not per_week or (chosen is None and ago is None):
        return frozenset()
    today = anki_today(cutoff)
    ago = (today - chosen).days if ago is None else ago
    return forest_data.days_off(review_days, free, per_week, ago, today, week_start_day(cfg)) if ago >= 0 else frozenset()


def _free_days(cutoff: int, dids: list | None, excluded, skip, changed) -> frozenset:
    """The days (as `ago`) with no review and nothing due in these decks (study_log.load_free_days),
    remembered until the study data changes: days a streak passes over."""
    runs = _free_runs(cutoff, dids, excluded, skip, changed)
    return frozenset(d for older, newer in runs for d in range(newer, older + 1))


def _free_runs(cutoff: int, dids: list | None, excluded, skip, changed) -> list:
    # (a review only ends its card's span at today, which is never free: the runs stand until
    # the cards change, see _cards_changed; the slowest read of the log, so never once a session)
    return remembered(_deck_name("free_days", dids),
                      changed and (_cards_changed(changed), cutoff, tuple(dids or ()), frozenset(excluded), frozenset(skip)),
                      lambda: study_log.load_free_days(current().db, cutoff, dids, excluded, skip))


def _test_time(days: list, oldest: int) -> list:
    """A made-up day's time, in seconds, as `days` runs (oldest first): its reviews at a pace of
    its own, TEST_SECS_PER_REVIEW apart, the same each time."""
    lo, hi = TEST_SECS_PER_REVIEW
    return [n * (lo + (oldest - i) * 7 % (hi - lo + 1)) for i, n in enumerate(days)]


def _calendar(forest: dict, trees: list, cfg: dict, test: bool, changed=None, did: int | None = None,
              highlight: bool = False) -> dict | None:
    """What the study calendar is drawn from: its view, the date of the first day counted, each
    day's reviews from then to today, the cards due on each day from today on, the day each of
    the forest's animals came (milestones.animal_days), and the rule for ponds it shares with the forest;
    None while it is off on this screen. On the main screen the days are the forest's own (its
    decks and start date), so its streak is the caption's; on a deck's screen they are that
    deck's and its subdecks', with the animals of its own forest if it shows one. `trees` are
    all of the forest's, the deep forest's too."""
    if not calendar_on("decks" if did else "main", cfg):
        return None
    col = current()
    cutoff = day_cutoff(col)
    excluded, skip = excluded_decks(cfg), phone_cards()
    dids = deck_ids(did, excluded) if did and not test else None
    animals = not did or not highlight  # a lit-up deck screen shows the main forest's animals, not the deck's
    day_time = None  # (each day's seconds, when they come with the forest's own days below)
    if test:
        # the test forest's days studied: the debug timeline's, or its trees' days and as many
        # days back from today as its streak claims (the day before it missed, so it is no
        # longer); each with a few reviews for each card learned
        studied = forest.get("review_days")
        if studied is None:
            streak = forest["stats"]["streak"]
            studied = ({t["ago"] for t in trees} - {streak}) | set(range(streak))
        learned = {t["ago"]: t["n"] for t in trees}
        day_reviews = {ago: learned.get(ago, 0) * TEST_REVIEWS_PER_CARD or TEST_DAY_REVIEWS for ago in studied}
    elif dids and highlight:  # the main forest above it: the deck's own days, read on their own
        day_reviews = _day_reviews(cutoff, dids, excluded, trees_since(cfg), skip, changed)
    else:  # (the forest's own days, and how long each took, read with it: nothing more to read)
        day_reviews, day_time = forest.get("day_reviews") or {}, forest.get("day_time")
    # with a start date (Ignore before), the reviews from before it too: the calendar shows your
    # whole record as if there were none, but for the animals, the forest's own (web/calendar/)
    begin, forest_start, own = since(cfg), None, day_reviews  # (the animals' days stay the forest's own)
    hidden_before = None  # (with that record left out, the start date: the days before it say why they're empty)
    counted, counts_from = None if test else counts_since(cfg, cutoff), None
    if counted is not None:  # the trees from before it kept: every day is the forest's, and so its animals' (from all of them)
        counts_from = study_log.day_date(counted, cutoff).isoformat()
    elif begin and not test and shows_record(cfg):
        forest_start = study_log.day_date((cutoff - 1 - begin) // study_log.DAY_SECS, cutoff).isoformat()
        day_reviews, day_time = _day_reviews(cutoff, dids, excluded, None, skip, changed), None
    elif begin and not test:
        hidden_before = study_log.day_date((cutoff - 1 - begin) // study_log.DAY_SECS, cutoff).isoformat()
    oldest = max(day_reviews, default=0)
    days = [day_reviews.get(ago, 0) for ago in range(oldest, -1, -1)]
    due = remembered(_deck_name("calendar_due", dids),
                     changed and (changed, cutoff, frozenset(excluded), frozenset(skip), tuple(dids or ())),
                     lambda: study_log.load_due(col.db, col.sched.today, CALENDAR_DUE_DAYS, excluded, skip, dids))
    return {"view": calendar_view(cfg), "shadeBy": calendar_shade(cfg), "weekStart": week_start_day(cfg), "start": study_log.day_date(oldest, cutoff).isoformat(), "days": days, "due": due,
            # Compact planting dates survive the drawing limit, without sending old sprites.
            "planted": [[t["ago"], t["n"]] for t in trees],
            "animals": milestones.for_page(milestones.animal_days(forest.get("visitors") or [], trees, own, col.sched.today, test))
                       if animals else [],
            # the time each day's reviews took, in seconds, day by day as `days` (made up for a made-up
            # day, so Reviews | Time and its key can be tried on the test forest too)
            "time": _test_time(days, oldest) if test else _day_time(cutoff, dids, excluded, skip, changed, oldest, day_time),
            # each day's median seconds an answer (what Pace shades by), day by day as `days`
            "answerTime": [] if test else _day_answer_time(cutoff, dids, excluded, skip, changed, oldest),
            # the forest's own ponds, [first day, last day] (its trees' gaps): on a deck's screen
            # the main forest's breaks, not the days away from that deck alone (events_state.apply)
            "ponds": [[t["gap_from"], t["gap_to"]] for t in trees if t.get("gap") and t.get("gap_from") and t.get("gap_to")],
            "forestStart": forest_start,
            "hiddenBefore": hidden_before,
            # (the trees from before the start date kept: the day its ponds, animals and a streak counted from it begin)
            "countsFrom": counts_from,
            "streakFromStart": streak_from_start(cfg),  # (else a streak runs on over the start date)
            "marks": marks.important_days(col),
            # the days' cards since deleted, [days ago, how many, of how many], where a day has any (the whole
            # collection's calendar only: a deck's counts hold none; only a deletion changes it, _cards_changed)
            "gone": [] if test or dids else sorted([ago, n, of] for ago, (n, of) in remembered(
                "deleted_cards", changed and (_cards_changed(changed), cutoff, frozenset(excluded), frozenset(skip)),
                lambda: study_log.load_deleted_cards(col.db, cutoff, excluded, skip)).items() if ago <= oldest),
            # the days with nothing due, as [oldest, newest] runs of days ago: a streak passes over them
            "free": [] if test else [r for r in _free_runs(cutoff, dids, excluded, skip, changed) if r[1] <= oldest],
            # the days off a streak of 6 or 5 days a week passes over (days ago), as it does a free day;
            # a test forest's from its first made-up day, so they show however lately they were chosen
            # (from the days the caption's streak counts: from the start date when it counts from there)
            "daysOff": sorted(_days_off(cfg, cutoff, set(studied), frozenset(), oldest)) if test else sorted(_days_off(
                cfg, cutoff, {a for a, n in (own if (forest_start or counts_from) and streak_from_start(cfg) else day_reviews).items() if n},
                _free_days(cutoff, dids, excluded, skip, changed))),
            "browse": not test}  # a day's tile opens its cards (actions.browse_reviews), but not a made-up day


def _recap(forest: dict, cfg: dict, day: _dt.date, mood: dict, changed, planted: list | None = None) -> dict | None:
    """The year's look back for the deck list's page (recap.py), or None: never in the forest's way."""
    try:
        cutoff, excluded = day_cutoff(current()), excluded_decks(cfg)
        free = _free_days(cutoff, None, excluded, phone_cards(), changed)
        off = _days_off(cfg, cutoff, set(forest.get("day_reviews") or ()), free)
        today = anki_today(cutoff)
        # (its window by Anki's day, as its numbers are: at 1 am on Jan 16 Anki's day is still Jan 15, and
        # at 1 am on Dec 1 still Nov 30; the Debug tab's date, when one is set, as it is)
        when = today if day == _dt.date.today() else day
        record = None
        if since(cfg) is not None and counts_since(cfg, cutoff) is None and shows_record(cfg):
            # (a start date, with the heatmap showing the reviews from before it: the year's days are the
            # heatmap's, as _calendar has them, not the young forest's alone)
            days = _day_reviews(cutoff, None, excluded, None, phone_cards(), changed)
            oldest = max(days, default=0)
            record = (days, dict(enumerate(reversed(_day_time(cutoff, None, excluded, phone_cards(), changed, oldest)))))
        return recap_for_page(forest, when, today, current().sched.today, lambda ago: study_log.day_date(ago, cutoff),
                              free, off, week_start_day(cfg), lambda cal: _with_look(cal, cfg, mood), planted, record,
                              lambda year: _finished_decks(year, cutoff, excluded))
    except Exception as e:  # (the deck list draws all the same)
        log(f"could not work out the year's recap: {e!r}")
        return None


# the year's finished decks, worked out once for each state of the decks and their new cards (the
# deck list draws often; this reads every card and the year's reviews): a review of a card already
# learned changes nothing of it, and had it read again at every return to the deck list (2 s on a
# collection of 1M reviews, all through the study of the window's month)
_finished_cache = _Cache("finished")


def _finished_decks(year: int, cutoff: int, excluded: set) -> list:
    """The decks learned to their last card in `year` (recap.finished), from the collection."""
    db = current().db
    names = {d.id: d.name for d in current().decks.all_names_and_ids(include_filtered=False)}
    # (each deck's cards, new ones and those put aside, by the scheduler's index: a new card's first answer,
    # one suspended or unsuspended, reset, moved, deleted or added, and nothing else, moves it. The cards'
    # newest mod moved with every review, and missed a card deleted)
    cards = tuple(db.all("select did, count(), sum(queue = 0), sum(queue < 0) from cards group by did"))
    key = (year, cutoff, cards, tuple(sorted(names.items())), tuple(sorted(excluded)))
    if _finished_cache.get("key") != key:
        # (only the first answers from the year's first day on: whether a deck's newest is in it)
        rows = study_log.load_deck_firsts(db, excluded, study_log.day_start(_dt.date(year, 1, 1), cutoff) * 1000)
        day = lambda ms: study_log.day_date((cutoff - 1 - ms // 1000) // study_log.DAY_SECS, cutoff)  # noqa: E731
        _finished_cache.update(key=key, value=finished_decks(rows, names, year, day, frozenset(excluded)))
    return _finished_cache["value"]


def _log_day(cfg: dict, day: _dt.date, today: _dt.date, mood: dict, forest: dict, test: bool, did) -> None:
    """Today's scenery and real weather kept for next year's recap (year_log.py): the deck list's
    forest only, on a day you studied, never the test forest's or a debug date's."""
    if test or did or not forest["stats"].get("today_reviews") or day != _dt.date.today():
        return
    try:
        year_log.record(current(), cfg, today, mood, shown=day)  # (Anki's day; the scenery chosen for the date)
    except Exception as e:  # (never in the way of drawing the forest)
        log(f"could not keep the day for next year's recap: {e}")


def _with_look(cal: dict | None, cfg: dict, mood: dict) -> dict | None:
    """The calendar with the Heatmap tab's colours and tiles (heatmap_look.page_look): the
    scenery's own unless chosen, whichever scenery is on."""
    # (its width and what fills it, Layout tab)
    size = {"width": calendar_width(cfg), "fill": calendar_fill(cfg)}
    return None if cal is None else dict(cal, look=heatmap_look.page_look(cfg, mood), size=size)


def _scene_name(cfg: dict, today: _dt.date) -> dict:
    """What the caption calls the scene: the preset's name, today's pick for Surprise me
    daily, or nothing for the plain default."""
    key = presets.match(cfg)
    if key == presets.FOREST_PRESETS[0].key:
        return {}
    if key == "daily":
        pick = presets.todays(cfg, today)
        return {"sceneName": i18n.tx(pick.name),
                "sceneTip": i18n.t("panel.todays_scenery_from_surprise_me_daily")}
    if key == presets.CUSTOM:
        name = i18n.scenery("env", cfg["environment"]) if cfg.get("environment") in scene.ENVIRONMENTS else ""
        return {"sceneName": name, "sceneTip": i18n.t("panel.your_own_mix_from_customize_in")} if name else {}
    spec = presets.by_key()[key]
    name = i18n.tx(spec.name)
    back = season_returns(cfg, today)
    if back:
        return {"sceneName": name,
                "sceneTip": i18n.t("panel.seasonal_scenery_for_this_week_only", date=i18n.day_month(back))}
    if spec.season:  # picked by hand in its week: it goes with the week all the same
        last = presets.season_ends(spec, today) - _dt.timedelta(days=1)
        return {"sceneName": name, "sceneTip": i18n.t("panel.seasonal_scenery_here_until_date", date=i18n.day_month(last))}
    return {"sceneName": name}
