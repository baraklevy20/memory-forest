"""The milestone animals that move into the forest, and the trees whose planting day comes
round again.

This module never imports aqt, so it runs in the tests and the dev scripts.
"""

from __future__ import annotations

import calendar
import datetime as _dt
from collections.abc import Iterable

try:
    from . import milestones_1_7 as _v17
    from .i18n import N_, t, tn, tx
except ImportError:  # tests and dev scripts import this as a top-level module
    import milestones_1_7 as _v17
    from i18n import N_, t, tn, tx

# The animals added in 1.8 (MORE, their families, the cabin's stages, the surprises, the field guide),
# with the first ten's new rules and words and one arrival a day: held back (False: every forest has
# 1.7's ten, as 1.7 had them, milestones_1_7.py, but while debugging as this copy itself, see
# `debugging`); True releases them, with their release notes and the docs' animal lines (in git at
# c961f4a: release_notes.json 1.8.0, README.md and docs/ankiweb.html).
ANIMALS_RELEASED = False
# whether debug is on as this copy itself (payload.py sets it: this module never imports aqt)
def debugging() -> bool:
    return False


def released() -> bool:
    """Whether the forest has the 1.8 animals: released, or while debugging as this copy itself."""
    return ANIMALS_RELEASED or bool(debugging())


def arrived_line(v: dict) -> str | None:
    """The journal's line (an id) for an animal on the day it comes: by what brought it (the heron's
    and the turtles' days studied, `by`), or 1.7's line while the 1.8 animals are held back."""
    if not released():
        return _v17.ARRIVED.get(v["key"])
    return ARRIVED.get(_why(v)) or ARRIVED.get(v["key"])

# The milestones the animals come for. The forest remembers the day each animal came
# (events_state.py), which is when the journal announces it.
RABBIT_TREES = 50
DEER_STREAK = 30
STAG_STREAK = 100
FOX_REVIEWS = 10_000
CABIN_DAYS = 365  # (days studied, since 1.8: it went by the forest's age before)
# the cabin's later stages, one a year studied after it: cabin_2 .. cabin_7
CABIN_STAGE_DAYS = (730, 1095, 1460, 1825, 2190, 2555)
# the later ones, years in: a two-year streak, and mature cards (remembered three weeks and more)
BEAR_STREAK = 730
SQUIRREL_MATURE, EAGLE_MATURE = 10_000, 25_000
# the heron comes for your first pond, or for this many days studied, whichever is first (no one
# should have to stop studying to have it); the turtles for coming back after TURTLE_AWAY days
# away, or for TURTLE_DAYS days studied
HERON_DAYS, TURTLE_AWAY, TURTLE_DAYS = 100, 30, 365


def _streak(s: dict) -> int:
    """The longest streak the animals go by: the heatmap's (passing over the days off of a streak of
    5 or 6 days a week, and the days with nothing due), where the forest has worked it out."""
    return s.get("milestone_streak", s["longest_streak"])

VISITORS = (
    # key, and the test that brings it (who and why it came: NAMES, STAYED, CAME and ARRIVED, below)
    ("rabbit", lambda s: s["trees"] >= RABBIT_TREES),
    ("deer", lambda s: _streak(s) >= DEER_STREAK),
    ("fox", lambda s: s["reviews"] >= FOX_REVIEWS),
    ("owl", lambda s: s["ancient"] >= 1),
    ("heron", lambda s: s.get("ponds", 0) >= 1 or s.get("study_days", 0) >= HERON_DAYS),
    ("stag", lambda s: _streak(s) >= STAG_STREAK),
    ("cabin", lambda s: s.get("study_days", 0) >= CABIN_DAYS),
    ("bear", lambda s: _streak(s) >= BEAR_STREAK),
    ("squirrel", lambda s: s.get("mature_cards", 0) >= SQUIRREL_MATURE),
    ("eagle", lambda s: s.get("mature_cards", 0) >= EAGLE_MATURE),
)
# the journal's line on the day each one comes, a whole sentence each (the cabin's says it in its own words)
ARRIVED = {
    "rabbit": N_("visitor.a_rabbit_wandered_in_your_forest"),
    "deer": N_("visitor.a_deer_wandered_in_you_kept"),
    "fox": N_("visitor.a_fox_wandered_in_you_passed"),
    "owl": N_("visitor.an_owl_wandered_in_your_first"),
    "heron": N_("visitor.a_heron_wandered_in_a_pond_formed"),
    "stag": N_("visitor.a_stag_wandered_in_you_kept"),
    "cabin": N_("visitor.a_little_cabin_now_stands_you"),
    "bear": N_("visitor.a_bear_wandered_in_you_kept"),
    "squirrel": N_("visitor.a_family_of_squirrels_wandered_in"),
    "eagle": N_("visitor.an_eagle_wandered_in_you_knew"),
}


def visitors(stats: dict, arrived: dict | None = None, today: int | None = None) -> list:
    """Milestone animals that have moved in.

    Once an animal has come it stays for good: `arrived` holds every one that has (see
    arrivals), and each is new on the day it came (`today`, the scheduler's day number).
    Only an asteroid sends them away (see events_state._animals), and then they have to be
    earned again.

    Without `arrived` (the test forest) there is nothing remembered, so the animals are
    those today's numbers bring, and new when _arrived_today can tell.
    """
    if not released():
        return _v17.visitors(stats, arrived, today)
    out = []
    have, by = set(), reasons(stats)
    for key, test in MILESTONES:
        if arrived is not None:
            if key in arrived:
                # the day it came (the scheduler's day number), if it came while the forest watched
                out.append({"key": key, "new": today is not None and arrived[key] == today,
                            "day": arrived[key]})
        elif test(stats) and FAMILY_OF.get(key, key) in have | {key}:
            have.add(key)
            out.append({"key": key, "new": _arrived_today(key, stats)})
    for v in out:
        if v["key"] in by:
            v["by"] = by[v["key"]]
    return out


# what the page calls each, over its tooltip
NAMES = {
    "rabbit": N_("visitor.a_rabbit"),
    "deer": N_("visitor.a_deer"),
    "fox": N_("visitor.a_fox"),
    "owl": N_("visitor.an_owl"),
    "heron": N_("visitor.a_heron"),
    "stag": N_("visitor.a_stag"),
    "cabin": N_("visitor.a_cabin"),
    "bear": N_("visitor.a_bear"),
    "squirrel": N_("visitor.a_family_of_squirrels"),
    "eagle": N_("visitor.an_eagle"),
}
# its tooltip's line: why it is there, a whole sentence
STAYED = {
    "rabbit": N_("visitor.moved_in_when_your_forest_reached"),
    "deer": N_("visitor.moved_in_when_you_kept_a"),
    "fox": N_("visitor.moved_in_when_you_passed_10"),
    "owl": N_("visitor.moved_in_when_your_first_tree"),
    "heron": N_("visitor.moved_in_when_a_pond"),
    "stag": N_("visitor.moved_in_when_you_kept_a_2"),
    "cabin": N_("visitor.built_when_you_studied_on_365"),
    "bear": N_("visitor.moved_in_when_you_kept_a_3"),
    "squirrel": N_("visitor.moved_in_when_you_knew_10"),
    "eagle": N_("visitor.moved_in_when_you_knew_25"),
}
# the heatmap's line on the day it came (web/calendar/tooltips.js)
CAME = {
    "rabbit": N_("visitor.a_rabbit_came_your_forest_reached"),
    "deer": N_("visitor.a_deer_came_you_kept_a"),
    "fox": N_("visitor.a_fox_came_you_passed_10"),
    "owl": N_("visitor.an_owl_came_your_first_tree"),
    "heron": N_("visitor.a_heron_came_a_pond"),
    "stag": N_("visitor.a_stag_came_you_kept_a"),
    "cabin": N_("visitor.a_cabin_came_you_studied_on"),
    "bear": N_("visitor.a_bear_came_you_kept_a"),
    "squirrel": N_("visitor.a_family_of_squirrels_came_you"),
    "eagle": N_("visitor.an_eagle_came_you_knew_25"),
}

# The milestones added in 1.8, each the first time its number is reached: (key, track, number),
# and for a family the animal it joins (it comes only once that one has; see FAMILY_OF)
MORE = (
    ("butterflies", "trees", 10),
    ("mouse", "trees", 25),
    ("hedgehog", "trees", 100),
    ("snail", "trees", 150),
    ("rabbit_kits", "trees", 200),
    ("badger", "trees", 300),
    ("woodpecker", "trees", 500),
    ("boar", "trees", 750),
    ("moose", "trees", 1_000),
    ("horse", "trees", 1_250),
    ("boar_piglets", "trees", 1_500),
    ("bison", "trees", 2_000),
    ("finches", "streak", 7),
    ("pheasant", "streak", 14),
    ("fawn", "streak", 60),
    ("cranes", "streak", 150),
    ("wolf", "streak", 365),
    ("geese", "streak", 500),
    ("white_stag", "streak", 1_000),
    ("bear_cubs", "streak", 1_500),
    ("sea_otter", "reviews", 1_000),
    ("magpie", "reviews", 5_000),
    ("frog", "reviews", 20_000),
    ("fox_kits", "reviews", 25_000),
    ("beaver", "reviews", 50_000),
    ("toad", "reviews", 75_000),
    ("swans", "reviews", 250_000),
    ("snowy_owl", "reviews", 500_000),
    ("tits", "mature", 250),
    ("jay", "mature", 1_000),
    ("mole", "mature", 1_500),
    ("kingfisher", "mature", 2_500),
    ("owlets", "mature", 5_000),
    ("goat", "mature", 50_000),
    ("birdhouse", "days", 100),
    *((f"cabin_{n}", "days", d) for n, d in enumerate(CABIN_STAGE_DAYS, 2)),
    ("raccoon", "days", 550),
    ("nuthatch", "old", 1),
    ("mushrooms", "ancient", 10),
    ("deer_herd", "ancient", 100),
    ("turtle", "away", 30),
    ("ducks", "month", 1),
    ("goldfinches", "birthday", 1),
    ("badger_cubs", "allmonths", 1),
    ("blackbird", "morning", 1),
    ("bats", "evening", 1),
    ("hoglets", "weekend", 1),
    ("stoat", "january", 1),
    ("hare", "clean", 1),
    ("pine_marten", "cleared", 1),
)
FAMILY_OF = {"rabbit_kits": "rabbit", "boar_piglets": "boar", "fawn": "deer", "bear_cubs": "bear", "fox_kits": "fox", "owlets": "owl", "deer_herd": "deer", "badger_cubs": "badger", "hoglets": "hedgehog"}
NAMES_MORE = {
    "butterflies": N_("visitor.butterflies"),
    "mouse": N_("visitor.mouse"),
    "hedgehog": N_("visitor.hedgehog"),
    "snail": N_("visitor.snail"),
    "rabbit_kits": N_("visitor.rabbit_kits"),
    "badger": N_("visitor.badger"),
    "woodpecker": N_("visitor.woodpecker"),
    "boar": N_("visitor.boar"),
    "moose": N_("visitor.moose"),
    "horse": N_("visitor.horse"),
    "boar_piglets": N_("visitor.boar_piglets"),
    "bison": N_("visitor.bison"),
    "finches": N_("visitor.finches"),
    "pheasant": N_("visitor.pheasant"),
    "fawn": N_("visitor.fawn"),
    "cranes": N_("visitor.cranes"),
    "bats": N_("visitor.bats"),
    "wolf": N_("visitor.wolf"),
    "geese": N_("visitor.geese"),
    "white_stag": N_("visitor.white_stag"),
    "bear_cubs": N_("visitor.bear_cubs"),
    "frog": N_("visitor.frog"),
    "magpie": N_("visitor.magpie"),
    "sea_otter": N_("visitor.sea_otter"),
    "fox_kits": N_("visitor.fox_kits"),
    "beaver": N_("visitor.beaver"),
    "toad": N_("visitor.toad"),
    "swans": N_("visitor.swans"),
    "snowy_owl": N_("visitor.snowy_owl"),
    "tits": N_("visitor.tits"),
    "jay": N_("visitor.jay"),
    "mole": N_("visitor.mole"),
    "kingfisher": N_("visitor.kingfisher"),
    "owlets": N_("visitor.owlets"),
    "goat": N_("visitor.goat"),
    "birdhouse": N_("visitor.birdhouse"),
    "raccoon": N_("visitor.raccoon"),
    "nuthatch": N_("visitor.nuthatch"),
    "mushrooms": N_("visitor.mushrooms"),
    "deer_herd": N_("visitor.deer_herd"),
    "turtle": N_("visitor.turtle"),
    "ducks": N_("visitor.ducks"),
    "goldfinches": N_("visitor.goldfinches"),
    "badger_cubs": N_("visitor.badger_cubs"),
    "cabin_2": N_("visitor.cabin_2"),
    "cabin_3": N_("visitor.cabin_3"),
    "cabin_4": N_("visitor.cabin_4"),
    "cabin_5": N_("visitor.cabin_5"),
    "cabin_6": N_("visitor.cabin_6"),
    "cabin_7": N_("visitor.cabin_7"),
    "blackbird": N_("visitor.blackbird"),
    "hoglets": N_("visitor.hoglets"),
    "stoat": N_("visitor.stoat"),
    "hare": N_("visitor.hare"),
    "pine_marten": N_("visitor.pine_marten"),
}
ARRIVED_MORE = {
    "butterflies": N_("visitor.butterflies_arrived"),
    "mouse": N_("visitor.mouse_arrived"),
    "hedgehog": N_("visitor.hedgehog_arrived"),
    "snail": N_("visitor.snail_arrived"),
    "rabbit_kits": N_("visitor.rabbit_kits_arrived"),
    "badger": N_("visitor.badger_arrived"),
    "woodpecker": N_("visitor.woodpecker_arrived"),
    "boar": N_("visitor.boar_arrived"),
    "moose": N_("visitor.moose_arrived"),
    "horse": N_("visitor.horse_arrived"),
    "boar_piglets": N_("visitor.boar_piglets_arrived"),
    "bison": N_("visitor.bison_arrived"),
    "finches": N_("visitor.finches_arrived"),
    "pheasant": N_("visitor.pheasant_arrived"),
    "fawn": N_("visitor.fawn_arrived"),
    "cranes": N_("visitor.cranes_arrived"),
    "bats": N_("visitor.bats_arrived"),
    "wolf": N_("visitor.wolf_arrived"),
    "geese": N_("visitor.geese_arrived"),
    "white_stag": N_("visitor.white_stag_arrived"),
    "bear_cubs": N_("visitor.bear_cubs_arrived"),
    "frog": N_("visitor.frog_arrived"),
    "magpie": N_("visitor.magpie_arrived"),
    "sea_otter": N_("visitor.sea_otter_arrived"),
    "fox_kits": N_("visitor.fox_kits_arrived"),
    "beaver": N_("visitor.beaver_arrived"),
    "toad": N_("visitor.toad_arrived"),
    "swans": N_("visitor.swans_arrived"),
    "snowy_owl": N_("visitor.snowy_owl_arrived"),
    "tits": N_("visitor.tits_arrived"),
    "jay": N_("visitor.jay_arrived"),
    "mole": N_("visitor.mole_arrived"),
    "kingfisher": N_("visitor.kingfisher_arrived"),
    "owlets": N_("visitor.owlets_arrived"),
    "goat": N_("visitor.goat_arrived"),
    "birdhouse": N_("visitor.birdhouse_arrived"),
    "raccoon": N_("visitor.raccoon_arrived"),
    "nuthatch": N_("visitor.nuthatch_arrived"),
    "mushrooms": N_("visitor.mushrooms_arrived"),
    "deer_herd": N_("visitor.deer_herd_arrived"),
    "turtle": N_("visitor.turtle_arrived"),
    "turtle_days": N_("visitor.turtle_days_arrived"),
    "heron_days": N_("visitor.heron_days_arrived"),
    "ducks": N_("visitor.ducks_arrived"),
    "goldfinches": N_("visitor.goldfinches_arrived"),
    "badger_cubs": N_("visitor.badger_cubs_arrived"),
    "cabin_2": N_("visitor.cabin_2_arrived"),
    "cabin_3": N_("visitor.cabin_3_arrived"),
    "cabin_4": N_("visitor.cabin_4_arrived"),
    "cabin_5": N_("visitor.cabin_5_arrived"),
    "cabin_6": N_("visitor.cabin_6_arrived"),
    "cabin_7": N_("visitor.cabin_7_arrived"),
    "blackbird": N_("visitor.blackbird_arrived"),
    "hoglets": N_("visitor.hoglets_arrived"),
    "stoat": N_("visitor.stoat_arrived"),
    "hare": N_("visitor.hare_arrived"),
    "pine_marten": N_("visitor.pine_marten_arrived"),
}
STAYED_MORE = {
    "butterflies": N_("visitor.butterflies_stayed"),
    "mouse": N_("visitor.mouse_stayed"),
    "hedgehog": N_("visitor.hedgehog_stayed"),
    "snail": N_("visitor.snail_stayed"),
    "rabbit_kits": N_("visitor.rabbit_kits_stayed"),
    "badger": N_("visitor.badger_stayed"),
    "woodpecker": N_("visitor.woodpecker_stayed"),
    "boar": N_("visitor.boar_stayed"),
    "moose": N_("visitor.moose_stayed"),
    "horse": N_("visitor.horse_stayed"),
    "boar_piglets": N_("visitor.boar_piglets_stayed"),
    "bison": N_("visitor.bison_stayed"),
    "finches": N_("visitor.finches_stayed"),
    "pheasant": N_("visitor.pheasant_stayed"),
    "fawn": N_("visitor.fawn_stayed"),
    "cranes": N_("visitor.cranes_stayed"),
    "bats": N_("visitor.bats_stayed"),
    "wolf": N_("visitor.wolf_stayed"),
    "geese": N_("visitor.geese_stayed"),
    "white_stag": N_("visitor.white_stag_stayed"),
    "bear_cubs": N_("visitor.bear_cubs_stayed"),
    "frog": N_("visitor.frog_stayed"),
    "magpie": N_("visitor.magpie_stayed"),
    "sea_otter": N_("visitor.sea_otter_stayed"),
    "fox_kits": N_("visitor.fox_kits_stayed"),
    "beaver": N_("visitor.beaver_stayed"),
    "toad": N_("visitor.toad_stayed"),
    "swans": N_("visitor.swans_stayed"),
    "snowy_owl": N_("visitor.snowy_owl_stayed"),
    "tits": N_("visitor.tits_stayed"),
    "jay": N_("visitor.jay_stayed"),
    "mole": N_("visitor.mole_stayed"),
    "kingfisher": N_("visitor.kingfisher_stayed"),
    "owlets": N_("visitor.owlets_stayed"),
    "goat": N_("visitor.goat_stayed"),
    "birdhouse": N_("visitor.birdhouse_stayed"),
    "raccoon": N_("visitor.raccoon_stayed"),
    "nuthatch": N_("visitor.nuthatch_stayed"),
    "mushrooms": N_("visitor.mushrooms_stayed"),
    "deer_herd": N_("visitor.deer_herd_stayed"),
    "turtle": N_("visitor.turtle_stayed"),
    "turtle_days": N_("visitor.turtle_days_stayed"),
    "heron_days": N_("visitor.heron_days_stayed"),
    "ducks": N_("visitor.ducks_stayed"),
    "goldfinches": N_("visitor.goldfinches_stayed"),
    "badger_cubs": N_("visitor.badger_cubs_stayed"),
    "cabin_2": N_("visitor.cabin_2_stayed"),
    "cabin_3": N_("visitor.cabin_3_stayed"),
    "cabin_4": N_("visitor.cabin_4_stayed"),
    "cabin_5": N_("visitor.cabin_5_stayed"),
    "cabin_6": N_("visitor.cabin_6_stayed"),
    "cabin_7": N_("visitor.cabin_7_stayed"),
    "blackbird": N_("visitor.blackbird_stayed"),
    "hoglets": N_("visitor.hoglets_stayed"),
    "stoat": N_("visitor.stoat_stayed"),
    "hare": N_("visitor.hare_stayed"),
    "pine_marten": N_("visitor.pine_marten_stayed"),
}
CAME_MORE = {
    "butterflies": N_("visitor.butterflies_came"),
    "mouse": N_("visitor.mouse_came"),
    "hedgehog": N_("visitor.hedgehog_came"),
    "snail": N_("visitor.snail_came"),
    "rabbit_kits": N_("visitor.rabbit_kits_came"),
    "badger": N_("visitor.badger_came"),
    "woodpecker": N_("visitor.woodpecker_came"),
    "boar": N_("visitor.boar_came"),
    "moose": N_("visitor.moose_came"),
    "horse": N_("visitor.horse_came"),
    "boar_piglets": N_("visitor.boar_piglets_came"),
    "bison": N_("visitor.bison_came"),
    "finches": N_("visitor.finches_came"),
    "pheasant": N_("visitor.pheasant_came"),
    "fawn": N_("visitor.fawn_came"),
    "cranes": N_("visitor.cranes_came"),
    "bats": N_("visitor.bats_came"),
    "wolf": N_("visitor.wolf_came"),
    "geese": N_("visitor.geese_came"),
    "white_stag": N_("visitor.white_stag_came"),
    "bear_cubs": N_("visitor.bear_cubs_came"),
    "frog": N_("visitor.frog_came"),
    "magpie": N_("visitor.magpie_came"),
    "sea_otter": N_("visitor.sea_otter_came"),
    "fox_kits": N_("visitor.fox_kits_came"),
    "beaver": N_("visitor.beaver_came"),
    "toad": N_("visitor.toad_came"),
    "swans": N_("visitor.swans_came"),
    "snowy_owl": N_("visitor.snowy_owl_came"),
    "tits": N_("visitor.tits_came"),
    "jay": N_("visitor.jay_came"),
    "mole": N_("visitor.mole_came"),
    "kingfisher": N_("visitor.kingfisher_came"),
    "owlets": N_("visitor.owlets_came"),
    "goat": N_("visitor.goat_came"),
    "birdhouse": N_("visitor.birdhouse_came"),
    "raccoon": N_("visitor.raccoon_came"),
    "nuthatch": N_("visitor.nuthatch_came"),
    "mushrooms": N_("visitor.mushrooms_came"),
    "deer_herd": N_("visitor.deer_herd_came"),
    "turtle": N_("visitor.turtle_came"),
    "turtle_days": N_("visitor.turtle_days_came"),
    "heron_days": N_("visitor.heron_days_came"),
    "ducks": N_("visitor.ducks_came"),
    "goldfinches": N_("visitor.goldfinches_came"),
    "badger_cubs": N_("visitor.badger_cubs_came"),
    "cabin_2": N_("visitor.cabin_2_came"),
    "cabin_3": N_("visitor.cabin_3_came"),
    "cabin_4": N_("visitor.cabin_4_came"),
    "cabin_5": N_("visitor.cabin_5_came"),
    "cabin_6": N_("visitor.cabin_6_came"),
    "cabin_7": N_("visitor.cabin_7_came"),
    "blackbird": N_("visitor.blackbird_came"),
    "hoglets": N_("visitor.hoglets_came"),
    "stoat": N_("visitor.stoat_came"),
    "hare": N_("visitor.hare_came"),
    "pine_marten": N_("visitor.pine_marten_came"),
}

# what each track counts, in the stats (forest_data.make_forest, and events_state's milestone_stats)
TRACKS = {
    "trees": lambda s: s["trees"],
    "streak": _streak,
    "reviews": lambda s: s["reviews"],
    "mature": lambda s: s.get("mature_cards", 0),
    "age": lambda s: s["forest_age"],
    "days": lambda s: s.get("study_days", 0),
    "old": lambda s: s.get("old", 0) + s.get("ancient", 0),  # (an ancient tree was old first)
    "ancient": lambda s: s.get("ancient", 0),
    "away": lambda s: s.get("longest_away", 0),
    "month": lambda s: int(bool(s.get("full_month"))),
    "birthday": lambda s: int(bool(s.get("birthday_studied"))),
    "allmonths": lambda s: int(bool(s.get("all_months"))),
    # (the surprises added in 1.8: forest_data.milestone_stats)
    "morning": lambda s: int(bool(s.get("morning"))),
    "evening": lambda s: int(bool(s.get("evening"))),
    "weekend": lambda s: int(bool(s.get("weekend"))),
    "january": lambda s: int(bool(s.get("january"))),
    "clean": lambda s: int(bool(s.get("clean_day"))),
    "cleared": lambda s: int(bool(s.get("cleared_day"))),
}


def _more_test(track: str, n: int):
    if track == "away":  # (the turtles: or for the days studied)
        return lambda s: TRACKS["away"](s) >= n or s.get("study_days", 0) >= TURTLE_DAYS
    return lambda s: TRACKS[track](s) >= n


# what needs the cabin to be out: its later stages (the Debug tab's Animals puts it out with one)
HOMESTEAD = frozenset(f"cabin_{n}" for n in range(2, 2 + len(CABIN_STAGE_DAYS)))
# every milestone: (key, the test that brings it), the first ten first, as they always were
MILESTONES = VISITORS + tuple((key, _more_test(track, n)) for key, track, n in MORE)
KEYS = tuple(key for key, _test in MILESTONES)
NAMES.update(NAMES_MORE)
ARRIVED.update(ARRIVED_MORE)
STAYED.update(STAYED_MORE)
CAME.update(CAME_MORE)


def for_page(animals: list, today: int | None = None) -> list:
    """Visitors (or animal_days) as the page shows them: their name, and why they came in whole
    sentences, in the reader's language (rather than who and why, which only English can join),
    and with `today` (the scheduler's day number) how many days ago each came, if it is known
    (`since`: the scene keeps a newcomer out for its first week)."""
    if not released():
        return _v17.for_page(animals)
    out = []
    for a in animals:
        page = dict(a)
        if today is not None and isinstance(a.get("day"), int):
            page["since"] = today - a["day"]
        if a["key"] in NAMES:
            why = _why(a)
            page.update(name=tx(NAMES[a["key"]]), stayed=tx(STAYED[why]), came=tx(CAME[why]))
            if a["key"] in FAMILY_OF:
                page["family_of"] = FAMILY_OF[a["key"]]
        out.append(page)
    return out


def _why(a: dict) -> str:
    """Which of its reasons an animal's sentences give: the heron's and the turtles' are the days
    studied, when that is what brought them (`by`, see arrivals)."""
    return a["key"] + "_days" if a.get("by") == "days" and a["key"] + "_days" in CAME else a["key"]


def reasons(stats: dict) -> dict:
    """What brought the animals with two ways to come, for those it was the days studied: key -> "days"."""
    out = {}
    if not stats.get("ponds") and stats.get("study_days", 0) >= HERON_DAYS:
        out["heron"] = "days"
    if stats.get("longest_away", 0) < TURTLE_AWAY and stats.get("study_days", 0) >= TURTLE_DAYS:
        out["turtle"] = "days"
    return out


def arrivals(stats: dict, known: dict, today: int | None) -> dict:
    """`known` - every animal that has come, and the day it came - with one more of those today's
    numbers bring, coming on `today`: one a day, so each has its day to be announced, and one
    reached with others (a forest updated to new milestones it had long earned) waits its turn.
    With `today` None (the first look at a forest that already had them), all of them, quietly, on no day.
    A family comes once the animal it joins has."""
    if not released():
        return _v17.arrivals(stats, known, today)
    out = dict(known)
    due = [key for key, test in MILESTONES if key not in out and test(stats)]
    if today is None:
        for key in due:
            if key not in FAMILY_OF:
                out[key] = None
        for key in due:  # (then the families, whose animal may have come in this same look)
            if key in FAMILY_OF and FAMILY_OF[key] in out:
                out[key] = None
        return out
    if today in out.values():
        return out  # (today's has come)
    for key in due:
        if key not in FAMILY_OF or FAMILY_OF[key] in out:
            out[key] = today
            break
    return out


def _arrived_today(key: str, s: dict) -> bool:
    if key == "fox":
        return s["reviews"] - s["today_reviews"] < FOX_REVIEWS <= s["reviews"]
    if key == "deer":
        return s["streak"] == DEER_STREAK and s["longest_streak"] == DEER_STREAK
    if key == "stag":
        return s["streak"] == STAG_STREAK and s["longest_streak"] == STAG_STREAK
    if key == "bear":
        return s["streak"] == BEAR_STREAK and s["longest_streak"] == BEAR_STREAK
    if key == "cabin":
        return s.get("study_days") == CABIN_DAYS and s.get("today_reviews", 0) > 0
    if key == "rabbit":
        return s["trees"] == RABBIT_TREES and s["planted_today"]
    return False


def anniversaries(trees: Iterable[dict], on: _dt.date) -> list:
    """Indexes of trees planted on this calendar day in an earlier year. A tree planted on
    29 Feb has its anniversary on 28 Feb in the years without one."""
    leapless = on.month == 2 and on.day == 28 and not calendar.isleap(on.year)
    out = []
    for i, t in enumerate(trees):
        d = _dt.date.fromisoformat(t["date"])
        if d.year < on.year and ((d.month, d.day) == (on.month, on.day) or (leapless and (d.month, d.day) == (2, 29))):
            out.append(i)
    return out


# the test forest's made-up day for an animal its history cannot date (the owl, the squirrels,
# the eagle): this many days ago, and this many more for each animal before it in VISITORS
MADE_UP_AGO, MADE_UP_APART = 9, 13


def animal_days(visitors: list, trees: list, day_reviews: dict, today: int, made_up: bool = False) -> list:
    """When each animal in the forest came, as days ago: worked out from the history where its
    milestone can be (the day a streak reached its length, the 50th tree, the 10,000th review,
    the first pond, the forest's birthdays), so the animals a forest had before the add-on
    came still have their day; otherwise the day the forest saw it come, if it did. The test
    forest (`made_up`) saw none come, so it gives those a made-up day, to see them all."""
    if not released():
        return _v17.animal_days(visitors, trees, day_reviews, today, made_up)
    studied = sorted((ago for ago, n in day_reviews.items() if n), reverse=True)  # oldest first
    streak_at, run, last = {}, 0, None
    for ago in studied:
        run = run + 1 if last is not None and last - ago == 1 else 1
        last = ago
        streak_at.setdefault(run, ago)
    counts = sorted({n for _key, track, n in MORE if track == "reviews"} | {FOX_REVIEWS})
    total, passed = 0, {}
    for ago in sorted(day_reviews, reverse=True):
        total += day_reviews[ago]
        for n in counts:
            if total >= n:
                passed.setdefault(n, ago)
    first_pond = next((t["ago"] for t in trees if t.get("gap")), None)

    def studied_on(n):  # the day you studied on for the nth time
        return studied[n - 1] if len(studied) >= n else None

    def aged(days):
        ago = trees[0]["ago"] - days if trees else -1
        return ago if ago >= 0 else None
    found = {
        "deer": streak_at.get(DEER_STREAK), "stag": streak_at.get(STAG_STREAK),
        "bear": streak_at.get(BEAR_STREAK),
        "rabbit": trees[RABBIT_TREES - 1]["ago"] if len(trees) >= RABBIT_TREES else None,
        "fox": passed.get(FOX_REVIEWS), "heron": first_pond, "cabin": studied_on(CABIN_DAYS),
    }
    # (and the new ones whose day the history can tell)
    for key, track, n in MORE:
        if track == "trees":
            found[key] = trees[n - 1]["ago"] if len(trees) >= n else None
        elif track == "streak":
            found[key] = streak_at.get(n)
        elif track == "reviews":
            found[key] = passed.get(n)
        elif track == "age":
            found[key] = aged(n)
        elif track == "days":
            found[key] = studied_on(n)
    out = []
    for v in visitors:
        ago = found.get(v["key"])
        if ago is None and isinstance(v.get("day"), int):
            ago = today - v["day"]
        if ago is None and made_up:
            ago = MADE_UP_AGO + MADE_UP_APART * KEYS.index(v["key"])
        if ago is not None and ago >= 0:
            out.append({"key": v["key"], "ago": ago})
    return out


# The field guide's rows (web/guide.js): each row's milestones in the order they come. A row may count
# two things (Time: the days studied, and the old trees): it shows the next of each. The surprises
# say nothing of what brings them until they come.
FIRST_TEN = {"rabbit": ("trees", RABBIT_TREES), "deer": ("streak", DEER_STREAK), "stag": ("streak", STAG_STREAK),
             "bear": ("streak", BEAR_STREAK), "fox": ("reviews", FOX_REVIEWS), "owl": ("ancient", 1),
             "heron": ("days", HERON_DAYS), "cabin": ("days", CABIN_DAYS), "squirrel": ("mature", SQUIRREL_MATURE),
             "eagle": ("mature", EAGLE_MATURE)}
SURPRISES = ("month", "birthday", "allmonths", "morning", "evening", "weekend", "january", "clean", "cleared")
GUIDE_ROWS = (("trees", ("trees",)), ("streak", ("streak",)), ("reviews", ("reviews",)), ("mature", ("mature",)),
              ("cabin", ("cabin",)), ("time", ("time",)), ("surprises", SURPRISES))
# which row each milestone is in, where its track doesn't say (the cabin's and the time's both count days)
ROW_OF = {"birdhouse": "cabin", "cabin": "cabin", **{f"cabin_{n}": "cabin" for n in range(2, 8)},
          "heron": "time", "owl": "time", "nuthatch": "time", "turtle": "time", "mushrooms": "time",
          "raccoon": "time", "deer_herd": "time"}
# what each counts, for "N more" (the turtles': the days studied); old and ancient trees are one count
GUIDE_COUNTS = dict(TRACKS, away=lambda s: s.get("study_days", 0))
COUNT_OF = {"old": "trees_age", "ancient": "trees_age", "away": "days"}
# how many of the next milestones the caption's tooltip names
GUIDE_NEXT = 3


def _guide_track(key: str) -> tuple:
    if key in FIRST_TEN:
        return FIRST_TEN[key]
    track, n = next((t, n) for k, t, n in MORE if k == key)
    return ("days", TURTLE_DAYS) if track == "away" else (track, n)


def _guide_row(key: str) -> str:
    track = _guide_track(key)[0]
    return ROW_OF.get(key) or ("surprises" if track in SURPRISES else track)


def guide(stats: dict, visitors: list) -> dict:
    """The field guide: its rows, each milestone in it had (with the day it came), the next in each
    row (and how far it is: `left`, in what the row counts; a row counting two things has the next of
    each), or later; and the few nearest of all."""
    have = {v["key"]: v for v in visitors}
    rows, nearest = [], []
    for row, _tracks in GUIDE_ROWS:
        keys = [k for k in KEYS if _guide_row(k) == row]
        if row == "time":
            keys.sort(key=TIME_ORDER.index)
        elif row != "surprises":
            keys.sort(key=lambda k: _guide_track(k)[1])
        items, next_found = [], set()
        for k in keys:
            track, n = _guide_track(k)
            item = {"key": k}
            count_of = COUNT_OF.get(track, track)
            if k in have:
                item["state"] = "have"
            elif track in SURPRISES:
                item["state"] = "surprise"
            elif count_of not in next_found:
                next_found.add(count_of)
                # (a streak's is the days still to go on the one you have now: a longer one before
                # it doesn't bring the milestone any nearer)
                count = stats.get("milestone_streak_now", stats.get("streak", 0)) if track == "streak" else GUIDE_COUNTS[track](stats)
                left = max(0, n - count)
                item.update(state="next", left=left, n=n, name=tx(NAMES[k]), more=_more(track, n, left),
                            done=round(1 - left / n, 3) if n else 0)
                nearest.append((left / n if n else 1, k))
            else:
                item["state"] = "later"
            items.append(item)
        rows.append({"row": row, "items": items})
    return {"rows": rows, "next": [k for _f, k in sorted(nearest)[:GUIDE_NEXT]], "count": len(have),
            "labels": {row: tx(GUIDE_LABELS[row]) for row, _tracks in GUIDE_ROWS}}


# the Time row in the order they mostly come: the days studied and the trees' age in turn
TIME_ORDER = ("heron", "owl", "nuthatch", "turtle", "mushrooms", "raccoon", "deer_herd")


GUIDE_LABELS = {"trees": N_("guide.row_trees"), "streak": N_("guide.row_streak"), "reviews": N_("guide.row_reviews"),
                "mature": N_("guide.row_known_well"), "cabin": N_("guide.row_cabin"), "time": N_("guide.row_time"),
                "surprises": N_("guide.row_surprises")}


def _more(track: str, n: int, left: int) -> str:
    """How far the next milestone of a track is, in a few words."""
    if track == "trees":
        return tn("guide.n_more_trees", left)
    if track == "streak":
        return tn("guide.n_more_days_in_a_row", left)
    if track == "reviews":
        return tn("guide.n_more_reviews", left)
    if track == "mature":
        return tn("guide.n_more_cards_known_well", left)
    if track == "age":
        return tn("guide.in_n_days", left)
    if track == "days":
        return tn("guide.n_more_days_studied", left)
    if track == "ancient":
        return tn("guide.n_more_ancient_trees", left)
    if track == "old":
        return t("guide.when_a_tree_grows_old")
    return tn("guide.n_more_days_studied", left)
