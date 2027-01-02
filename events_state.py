"""The events - what the way you study brings to the forest - on Anki's side: what the
page needs to show the Nature setting's asteroid or fire, the big days, the tall grass, the
cured leeches and the backlog of overdue reviews. Nature is read afresh from the days you
studied each time; only what has been shown is remembered (a strike played, the animals
announced). The rules are in events.py, the drawing in web/events/."""

from __future__ import annotations

from collections import Counter

from anki import hooks
from aqt import mw

from . import events, forest_data, milestones, study_log, tree_rule
from .i18n import t, tn
from .phone_note import phone_cards, phone_decks
from .scope import counts_since, day_cutoff, deck_ids, excluded_decks, since
from .state import _profile, load_state, log, remembered, save_state, settings_open

# The profiles a sync has finished for this session, and whether one is under way. Until
# a sync has brought in what you studied elsewhere (on your phone, say), a day you studied
# there looks missed here - so no strike, fire, smoke or doom that hasn't shown yet comes
# before one has, unless the profile doesn't sync at all.
_synced: set = set()
_syncing = False


def nature_level(cfg: dict) -> str:
    return events.nature_level(cfg.get("nature"))


def nature_rules(cfg: dict) -> dict:
    """The level with what Customize changed in it (events.rules)."""
    return events.rules(nature_level(cfg), cfg.get("nature_custom"))


def sync_started() -> None:
    global _syncing
    _syncing = True


def sync_finished() -> None:
    global _syncing
    _syncing = False
    _synced.add(_profile())


def _syncs() -> bool:
    """Whether this profile syncs (is logged in to AnkiWeb)."""
    pm = getattr(mw, "pm", None)
    try:
        auth = getattr(pm, "sync_auth", None)
        if callable(auth):
            return auth() is not None
        return bool((getattr(pm, "profile", None) or {}).get("syncKey"))
    except Exception:  # can't tell: wait for a sync, to be safe
        return True


def settled() -> bool:
    """Whether the review log is all there: a sync has finished this session, or the
    profile doesn't sync; and no sync is under way (the forest written for your phone as
    one starts is made from what is here before it)."""
    return not _syncing and (_profile() in _synced or not _syncs())


def _days_enough(cfg: dict, forest: dict, changed=None) -> set:
    """The days whose study reached the daily minimum, while a day under it counts as missed
    (tree_rule.short_days_missed), in every deck you study, as _nature_days has them."""
    col, rule = mw.col, tree_rule.from_config(cfg)
    phone, cards = phone_decks(), phone_cards()
    if excluded_decks(cfg) == phone and forest.get("planted"):
        return set(forest["planted"].days)  # (the trees' own days: the same decks, and nothing more to read)
    amounts = remembered("nature_amounts", changed and (changed, day_cutoff(col), frozenset(phone), frozenset(cards), rule.unit),
                         lambda: study_log.load_day_amounts(col.db, day_cutoff(col), rule, phone, cards))
    return set(tree_rule.plant(rule, amounts).days)


def _nature_days(cfg: dict, forest: dict, changed=None, own: bool = False) -> set:
    """The days you studied anything at all (see study_log.load_review_days) since the start
    date, but the note that carries the forest to your phone: looking at it there is not
    studying. With no deck
    left out and no start date, those are the main forest's own days, already read (a deck's
    `own` forest has only that deck's). With a day under the minimum counting as missed, only the
    days that reached it (_days_enough)."""
    col = mw.col
    phone, cards = phone_decks(), phone_cards()
    start = since(cfg)
    if tree_rule.short_days_missed(cfg):
        enough = _days_enough(cfg, forest, changed)
        return enough if start is None else {d for d in enough if d <= study_log.days_ago(start, day_cutoff(col))}
    if not own and excluded_decks(cfg) == phone and start is None and forest.get("review_days") is not None:
        return forest["review_days"]
    days = remembered("nature_days", changed and (changed, day_cutoff(col), frozenset(phone), frozenset(cards)),
                      lambda: study_log.load_review_days(col.db, day_cutoff(col), phone, cards))
    if start is None:
        return days
    # nothing before the start date: a break just before it is no break of this forest's
    first = study_log.days_ago(start, day_cutoff(col))
    return {d for d in days if d <= first}


# the latest strikes the pages were told of, {key: the crater as events.merciless gave it},
# for the forest it took when a click asks to play one again: the main forest's and a deck's
# own may each have a latest of their own
_strikes: dict = {}
STRIKES_KEPT = 4


def _seen(state: dict, key: str) -> bool:
    """Whether the strike `key` has played: it, or a later one, on whichever forest showed it.
    (A deck's own forest may have a strike the main one doesn't, and the other way round:
    remembering only the last one played, each would play the other's again and again.)"""
    seen = state.get("strike_seen")
    if not isinstance(seen, str):
        return False
    if seen[:1].isdigit() and key[:1].isdigit():  # ISO dates (the debug timeline's keys are not)
        return key <= seen
    return key == seen


def strike_payload(out: dict, seen_key: str, date, playable: bool = True, since: str | None = None) -> dict:
    """What the page needs to show the craters (events.merciless's `out`) and play the
    latest strike. It plays by itself once, while it is news and hasn't been seen (and
    `playable`: not while the settings dialog previews it); the journal speaks of it
    (`told`) until it has played, and for the rest of that day. A strike from before `since`
    (an ISO date: the day the strike rule last changed, strike_rule_since) is no news at all:
    it is there only because the setting changed, so the forest just starts from its crater.
    The forest it took comes along only to play by itself: a replay asks for it
    (strike_before), as it is a second forest's worth of trees."""
    latest = out["latest"]
    _strikes.pop(seen_key, None)
    _strikes[seen_key] = latest
    while len(_strikes) > STRIKES_KEPT:
        del _strikes[next(iter(_strikes))]
    state = load_state()
    news = latest["ago"] <= events.STRIKE_NEWS_DAYS and (since is None or date(latest["ago"]) >= since)
    fresh = news and playable and not _seen(state, seen_key)
    return {
        "craters": [dict(c, date=date(c["ago"])) for c in out["craters"]],
        "strike": {"date": date(latest["ago"]), "lost": latest["lost"], **(strike_before(seen_key) if fresh else {}),
                   "seen": seen_key, "fresh": fresh, "news": news,
                   "told": news and (fresh or state.get("strike_seen_day") == mw.col.sched.today)},
    }


def strike_rule_since(level: str, after: int, live: bool, minimum: str = "") -> str | None:
    """The day (an ISO date) the rule that makes strikes - the level, and on Merciless its Strikes
    after and the `minimum` a day needs to count (_minimum) - last changed, or None if it hasn't
    since this was first kept. Nature is read from the days studied, so a change goes back in time: a lower Strikes after (or Merciless picked)
    can turn a past break into a strike at once, and that strike is no news (strike_payload).
    Remembered per profile, as what has been shown is; only once the dialog's preview is over
    (`live`): what it previews is never news anyway."""
    rule = f"merciless:{after}{minimum}" if level == "merciless" else level
    state = load_state()
    kept = state.get("strike_rule") if isinstance(state.get("strike_rule"), dict) else None
    if kept is not None and kept.get("rule") == rule:
        since = kept.get("since")
        return since if isinstance(since, str) else None
    if not live:  # (the dialog's preview: not kept)
        return None if kept is None else ago_date(0)
    since = None if kept is None else ago_date(0)  # (the first look: nothing changed yet)
    state["strike_rule"] = {"rule": rule, "since": since}
    save_state(state)
    return since


def _minimum(cfg: dict) -> str:
    """The daily minimum under which a day counts as missed, for strike_rule_since ("" for none)."""
    return ":" + tree_rule.from_config(cfg).key.strip() if tree_rule.short_days_missed(cfg) else ""


def keep_strike_rule(cfg: dict) -> None:
    """The settings dialog closed: the strike rule it leaves is kept, dated today if it changed
    (strike_rule_since). Left to the next redraw, a quit before one dated the change a day late,
    and a strike on the day it changed lost its news."""
    strike_rule_since(nature_level(cfg), nature_rules(cfg)["strike_after"], True, _minimum(cfg))


def strike_before(seen_key: str) -> dict | None:
    """The forest the strike `seen_key` took, to play it: None if the page asks for one it
    is no longer the latest of."""
    latest = _strikes.get(seen_key)
    if latest is None:
        return None
    before = forest_data.merge_old({"trees": latest["before"]})
    return {"before": before["trees"], "merged": before.get("merged")}


def ago_date(ago: int) -> str:
    return study_log.day_date(ago, day_cutoff(mw.col)).isoformat()


def _overdue(by_date: int, excluded: set) -> int:
    """How many reviews are overdue: those past their due date, unless another add-on says
    otherwise (DEVELOPMENT.md, "For other add-ons")."""
    try:
        return max(0, int(hooks.runFilter("memory_forest_overdue", by_date, frozenset(excluded))))
    except Exception as e:
        log(f"another add-on could not count the overdue reviews: {e!r}")
        return by_date


def _backlog(cfg: dict, changed=None) -> dict:
    """The overdue reviews, how deep in review hell they put you, and whether today is the
    day you cleared them (and if so, how deep it `was`) - remembering, per profile, the last
    day of review hell, how deep it was then, and the last backlog cleared."""
    col = mw.col
    today = col.sched.today
    excluded, skip, cutoff = excluded_decks(cfg), phone_cards(), day_cutoff(col)
    overdue, counts = remembered("backlog", changed and (changed, today, cutoff, frozenset(excluded), frozenset(skip)),
                                 lambda: study_log.load_backlog(col.db, today, cutoff, events.REVIEW_HELL_USUAL_DAYS, excluded, skip))
    overdue = _overdue(overdue, excluded)  # (asked each time: it can change with no card or review changing)
    usual = events.usual_reviews(counts)
    hell = events.review_hell(overdue, usual)
    state = load_state()
    day = lambda key: state.get(key) if type(state.get(key)) is int else None  # noqa: E731
    cleared = events.backlog_cleared(overdue, today, day("hell_day"), day("backlog_cleared"))
    remember = {k: today for k, on in (("hell_day", hell > 0), ("backlog_cleared", cleared)) if on and state.get(k) != today}
    if hell and state.get("hell_level") != round(hell, 3):
        remember["hell_level"] = round(hell, 3)
    if remember:
        state.update(remember)
        save_state(state)
    out = {"overdue": overdue, "usual": round(usual), "hell": round(hell, 3), "cleared": cleared}
    if cleared:
        level = state.get("hell_level")
        out["was"] = level if isinstance(level, (int, float)) and 0 < level <= 1 else 0.5
    return out


def _pond_days(cfg: dict, changed=None) -> set:
    """The days the main forest's ponds go by: a review in any deck it grows from."""
    col, excluded, skip = mw.col, excluded_decks(cfg), phone_cards()
    return remembered("pond_days", changed and (changed, day_cutoff(col), frozenset(excluded), frozenset(skip)),
                      lambda: study_log.load_review_days(col.db, day_cutoff(col), excluded, skip))


def _mark_cured(trees: list, cfg: dict, changed=None, dids: list | None = None, tree_of: dict | None = None) -> list:
    """The trees, each holding a leech cured lately copied with `cured` (how many): of the
    whole collection, or of the `dids` decks for a deck's own forest. `tree_of`: the tree each card's
    birds sit on, where that isn't its first study's (forest_data._study_trees)."""
    col, excluded, skip = mw.col, excluded_decks(cfg), phone_cards()
    key = (changed, day_cutoff(col), frozenset(excluded), frozenset(skip), dids and tuple(dids))
    if tree_of is None:
        cured = remembered("cured", changed and key,
                           lambda: study_log.load_cured(col.db, day_cutoff(col), events.CURED_DAYS, excluded, skip, dids))
    else:
        cids = remembered("cured_cards", changed and key,
                          lambda: study_log.load_cured_cards(col.db, day_cutoff(col), events.CURED_DAYS, excluded, skip, dids))
        cured = Counter(tree_of[cid] for cid, _first in cids if cid in tree_of)
    return [dict(t, cured=cured[t["ago"]]) if cured.get(t["ago"]) else t for t in trees] if cured else trees


def _animals(forest: dict, struck: int | None, did: int | None = None, start: str | None = None,
             skip: frozenset = frozenset(), surprises: dict | None = None) -> dict:
    """The forest with every animal that has come to it, remembered per profile for each
    forest there has been (the whole of it, and the one that grew since each asteroid -
    `struck`, the day it began again - the same for each deck's own forest, `did`, and all of
    them again for each start date, `start`: a forest begun later earns its own): once
    come, an animal stays, and is new on the day it came. The first look at a forest
    remembers the animals it already has without announcing them all at once - so changing
    the Nature setting back and forth announces nothing - and nothing the settings dialog
    previews is remembered."""
    today = mw.col.sched.today
    key = "all" if struck is None else str(struck)
    if did is not None:  # a deck's own forest earns its own
        key = f"deck {did} {key}"
    if start is not None:
        key = f"from {start} {key}"
    key = forest.get("rule", tree_rule.PLAIN).key + key  # (and each rule that plants them grows a forest of its own)
    state = load_state()
    every = state.get("animals")
    every = every if isinstance(every, dict) and all(isinstance(v, dict) for v in every.values()) else {}
    known = every.get(key)
    first = known is None
    known = {k: v for k, v in (known or {}).items() if v is None or type(v) is int}
    # (with the trees from before a start date kept, the whole of what stands earns them: forty old
    # trees and no rabbit, a four-year-old forest and no cabin, was the price of losing its ponds)
    # (and what the milestones count besides: the streak as the heatmap has it, passing over `skip`)
    # (only with the 1.8 animals: 1.7's ten go by the forest's own stats, milestones.ANIMALS_RELEASED)
    days = forest.get("milestone_days", forest.get("review_days")) or set()
    stats = forest_data.milestone_stats(
        forest["stats"], days, skip, study_log.day_date(0, day_cutoff(mw.col)), surprises) if milestones.released() else forest["stats"]
    arrived = milestones.arrivals(stats, known, None if first or settings_open() else today)
    if not settings_open() and arrived != every.get(key):
        state["animals"] = dict(every, **{key: arrived})
        save_state(state)
    return dict(forest, visitors=milestones.visitors(stats, arrived, today), milestone_stats=stats)


def _surprise_days(cfg: dict, changed=None) -> dict:
    """The days the surprise animals go by (study_log.load_surprise_days), from every deck the forest
    grows from: the days before today read once a day (a sync, which may bring in old reviews,
    forgets them), and today's afresh with each change."""
    col, excluded, skip = mw.col, excluded_decks(cfg), phone_cards()
    key = (day_cutoff(col), frozenset(excluded), frozenset(skip))
    past = remembered("surprise_days", key, lambda: study_log.load_surprise_days(col.db, day_cutoff(col), excluded, skip))
    now = remembered("surprise_today", changed and (changed, *key),
                     lambda: study_log.load_surprise_days(col.db, day_cutoff(col), excluded, skip, today=True))
    return {k: past[k] | now[k] for k in past}


def _held(days: set, after: int = 1) -> frozenset:
    """The strikes that don't come yet: until the review log is all there (see settled),
    any newer than the last one shown - a day studied on another device looks missed until
    it syncs. The ones shown before stay, each with its own trees."""
    if settled():
        return frozenset()
    last = _last_shown("strike")
    return frozenset(d for d in events.strikes(days, after) if last is None or ago_date(d) > last)


def _last_shown(kind: str) -> str | None:
    """The day (an ISO date) of the last `kind` shown once the review log was all there:
    a strike (or the strike played, strike_seen), a fire, its smoke, or a doom."""
    state = load_state()
    shown = state.get("shown") if isinstance(state.get("shown"), dict) else {}
    # (dates only: the debug timeline's strikes are seen by keys of their own)
    days = [d for d in (shown.get(kind), state.get("strike_seen") if kind == "strike" else None)
            if isinstance(d, str) and d[:1].isdigit()]
    return max(days, default=None)


def _shows(kind: str, day: str, remember: bool) -> bool:
    """Whether Wild's fire or smoke, or Merciless's doom - `kind`, of `day` (an ISO date) -
    shows. Once the review log is all there (see settled) it does, and is remembered (unless
    not `remember`: the settings dialog's preview); before that, only if it showed so
    already, as a day studied on another device looks missed until it syncs."""
    if not settled():
        return _last_shown(kind) == day
    if remember:
        _remember_shown(kind, day)
    return True


def _remember_shown(kind: str, day: str) -> None:
    state = load_state()
    shown = state.get("shown") if isinstance(state.get("shown"), dict) else {}
    if shown.get(kind) != day:
        state["shown"] = dict(shown, **{kind: day})
        save_state(state)


def _new_cards_left(cfg: dict, changed=None, dids: list | None = None) -> bool:
    """Whether the decks the forest grows from (all of them, or the `dids` decks) have any new
    cards left to learn (suspended ones aside): with none, you have learned them all, and
    only reviewing is no stagnation."""
    col, excluded, skip = mw.col, excluded_decks(cfg), phone_cards()
    return remembered("new_left", changed and (changed, frozenset(excluded), frozenset(skip), dids and tuple(dids)),
                      lambda: study_log.has_new_cards(col.db, excluded, skip, dids))


def apply(forest: dict, cfg: dict, test: bool, changed=None, did: int | None = None, skip: frozenset = frozenset()) -> tuple:
    """The forest after Nature has had its say, and everything else the way you study
    brings to it: (forest, extras for the page). `did` for a forest of that deck's own: it
    goes through all the same, the trees' own events (crows, robins, flowers, grass) from
    that deck's cards, and the rest (Nature, the ponds, the backlog) from every deck you
    study, as on the main forest. What is read from the collection is kept until `changed`
    (scope.changes) is different. `skip`: the days (as days ago) a streak passes over, the
    heatmap's, which the animals' streaks go by too."""
    level, rules = nature_level(cfg), nature_rules(cfg)
    days = forest.get("review_days") or set()
    dids = deck_ids(did, excluded_decks(cfg)) if did is not None and not test else None
    extras = {"nature": level, "craters": [], "strike": None, "doom": None, "fire": None,
              "strikeAfter": rules["strike_after"], "shortDays": False,
              "cratersHidden": level == "merciless" and not rules["craters"]}
    reviewing = days
    if not test:
        # Nature goes by every deck you study, whichever the forest leaves out
        nature_days = _nature_days(cfg, forest, changed, own=did is not None)
        extras["shortDays"] = short = tree_rule.short_days_missed(cfg)  # (for the words: "under your minimum")
        if did is not None:  # as on the main forest: coasting is reviewing anywhere, a break is from every deck
            reviewing = nature_days
        if did is not None or short:
            ponds = set(forest["planted"].days) if short else _pond_days(cfg, changed)
            forest = dict(forest, trees=forest_data.with_ponds(forest["trees"], ponds, ago_date, counts_since(cfg, day_cutoff(mw.col)), short))
        struck = None
        live = not settings_open()  # (what the settings dialog previews is not remembered as shown)
        strike_since = strike_rule_since(level, rules["strike_after"], live, _minimum(cfg))
        if level == "merciless":
            after = rules["strike_after"]
            out = events.merciless(forest["trees"], nature_days, _held(nature_days, after), after)
            if out["hits"] and settled() and live:
                _remember_shown("strike", ago_date(out["hits"][-1]))
            if out["latest"]:
                extras.update(strike_payload(out, ago_date(out["latest"]["ago"]), ago_date, live, strike_since))
            if out["hits"]:
                # the forest now: only what grew since, its streak, reviews and animals counted
                # from there - the animals have to be earned again, as the trees do
                hit = out["hits"][-1]
                struck = mw.col.sched.today - hit
                reviews = sum(n for d, n in (forest.get("day_reviews") or {}).items() if d < hit)
                forest = forest_data.rebuild(forest, out["trees"], {d for d in days if d < hit}, reviews)
                forest["milestone_days"] = {d for d in days if d < hit}
            # tonight's asteroid, only once it is sure no review today is still on its way
            if out["doom"] and _shows("doom", ago_date(0), live):
                extras["doom"] = dict(out["doom"], short=True) if short else out["doom"]
        elif level == "wild":
            trees, fire = events.set_fire(forest["trees"], nature_days, forest_data.MAX_INDIVIDUAL_TREES,
                                          rules["fire_from"], rules["fire_heal"])
            # smoke or a fire, only once the days it goes by are sure (the day it goes out is
            # good news: that may come any time)
            kind = "smoke" if fire and fire["smoke"] else "fire" if fire and fire["trees"] else None
            if kind is None or _shows(kind, ago_date(fire["began"]), live):
                forest, extras["fire"] = dict(forest, trees=trees), dict(fire, short=True) if fire and short else fire
        start = str(cfg.get("ignore_before")) if since(cfg) is not None else None
        if start and counts_since(cfg, day_cutoff(mw.col)) is not None:
            # (the kept trees earn them from all that stands, since 1.6.0: remembered apart from the
            # ones earned from the start date alone, so the first look under it announces nothing)
            start += " kept"
        forest = _animals(forest, struck, did, start, skip, _surprise_days(cfg, changed) if milestones.released() else None)
    forest = dict(forest, trees=events.mark_big_days(forest["trees"]))
    # (the grass grows for want of new cards: only where they are what plants a tree)
    by_new = tree_rule.from_config(cfg).unit == tree_rule.NEW_CARDS
    learned = min(forest["new_days"], default=None) if forest.get("rule") else None
    extras["stagnation"] = events.stagnation(forest["trees"], reviewing, rules["grass_after"], learned) if by_new else 0.0
    if extras["stagnation"] and not test and not _new_cards_left(cfg, changed, dids):
        extras["stagnation"] = 0.0  # every card learned: reviewing alone is what is left to do
    if not test:
        extras["backlog"] = _backlog(cfg, changed)
        forest = dict(forest, trees=_mark_cured(forest["trees"], cfg, changed, dids, forest.get("tree_of")))
    return keep_calm(forest, extras, cfg)


def keep_calm(forest: dict, extras: dict, cfg: dict) -> tuple:
    """(forest, extras) with the bad habits' marks that are off taken out - the crows, the tall
    grass, the tumbleweeds: all three on Peaceful, and any Customize turned off - whichever forest
    it is: every forest drawn goes through here. The page is told which are on (`marks`)."""
    on = events.marks(nature_rules(cfg))
    extras = dict(extras, marks=on)
    if not on["crows"]:
        forest = dict(forest, trees=events.calm_trees(forest["trees"]))
    if not on["grass"] and "stagnation" in extras:
        extras["stagnation"] = 0.0
    if not on["tumbleweeds"] and extras.get("backlog"):
        # none roll, and none blow away the day it is cleared: the journal says so plainly
        backlog = extras["backlog"]
        extras["backlog"] = dict(backlog, hell=0.0, cleared=False)
        if backlog.get("cleared"):
            extras["cleared_quietly"] = True
    return forest, extras


def fire_line(extras: dict) -> str:
    """The journal's line for Wild's fire: the smoke that warns of it, the days you come back
    to it (until you have studied), and the day it goes out."""
    fire = extras.get("fire")
    if not fire:
        return ""
    short = extras.get("shortDays")  # (missed: under the daily minimum, not away)
    if fire.get("smoke"):
        if short:
            return t("event.fire.smoke_is_rising_reach_your_minimum")
        missed = fire.get("from", events.FIRE_FROM) - 1
        if not missed:  # (the fire breaks out after a single day: smoke before today's study)
            return t("events.smoke_is_rising_from_your_forest_study")
        return tn("events.smoke_is_rising_from_your_forest_n", missed)
    if fire["out"]:
        return t("events.the_last_of_the_fire_is")
    if not fire["news"]:
        return ""
    n = fire["trees"]
    if short:
        return tn("events.a_fire_broke_out_after_days_under", n, trees=n, days=fire.get("heal", events.FIRE_HEAL_DAYS))
    # ({trees} as written so far: 1000, not 1,000)
    return tn("events.a_fire_broke_out_while_you",
              n, trees=n, days=fire.get("heal", events.FIRE_HEAL_DAYS))


def strike_line(extras: dict) -> str:
    """The journal's line after an asteroid struck, until it has played and for the rest of
    that day - then the new forest has its own news (the caption keeps it for the week)."""
    strike = extras.get("strike")
    if not strike or not strike["news"] or not strike.get("told"):
        return ""
    lost = strike["lost"]
    return tn("events.an_asteroid_took_your_forest_of", lost, trees=lost)


def news_line(extras: dict) -> str:
    """The journal's line for what the events brought today, if anything: an asteroid's
    strike, a fire, or a backlog cleared."""
    line = strike_line(extras) or fire_line(extras)
    if line:
        return line
    backlog = extras.get("backlog")
    if backlog and backlog["cleared"]:  # (only with tumbleweeds to blow away: keep_calm)
        return t("events.you_cleared_your_overdue_reviews_the")
    if extras.get("cleared_quietly"):
        return t("events.you_cleared_your_overdue_reviews")
    return ""


def mark_seen(key: str) -> None:
    """The page has played the strike `key`: it plays once (and so does every strike before
    it: an older one played again leaves the newest seen as it was)."""
    state = load_state()
    if not _seen(state, key):
        state["strike_seen"] = key
    state["strike_seen_day"] = mw.col.sched.today
    save_state(state)
