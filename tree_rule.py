"""What plants a tree (Forest tab, Planting): a day you learn new cards, as always; a day you
study at least so much; or every so many reviews, minutes or new cards. One tree a day at most,
whichever it is.

The rule is applied to the whole history each time the forest is built, and nothing of it is
remembered, so another rule shows the forest it would have grown and the first one brings the
old forest back.

This module never imports aqt, so it runs in the tests and the dev scripts.
"""

from __future__ import annotations

from typing import NamedTuple

NEW, STUDY, EVERY = "new", "study", "every"
KINDS = (NEW, STUDY, EVERY)
MINUTES, REVIEWS, NEW_CARDS = "minutes", "reviews", "new"
UNITS = (MINUTES, REVIEWS, NEW_CARDS)
# what each rule's amount starts at, by its unit, and the most it can be (a day has 1440 minutes)
STARTS = {STUDY: {MINUTES: 15, REVIEWS: 50, NEW_CARDS: 10}, EVERY: {MINUTES: 60, REVIEWS: 500, NEW_CARDS: 50}}
MOST = {STUDY: {MINUTES: 720, REVIEWS: 9999, NEW_CARDS: 9999}, EVERY: {MINUTES: 99999, REVIEWS: 99999, NEW_CARDS: 99999}}
OFF_VALUES = (False, "false", "False", 0, "0", None)


class Rule(NamedTuple):
    kind: str = NEW
    amount: int = 0
    unit: str = NEW_CARDS

    @property
    def plain(self) -> bool:
        """The forest as it has always been: a tree holds the cards first learned on its day."""
        return self.kind == NEW

    @property
    def need(self) -> int:
        """The amount as a day's is counted: seconds for minutes."""
        return self.amount * 60 if self.unit == MINUTES else self.amount

    def shown(self, amount: int) -> int:
        """A day's amount as it is said: whole minutes, never rounded up to one not reached."""
        return amount // 60 if self.unit == MINUTES else amount

    @property
    def key(self) -> str:
        """The rule in a word, to tell what is remembered of each one's forest apart ("" for the
        plain one's, remembered before there were others)."""
        return "" if self.plain else f"{self.kind} {self.amount} {self.unit} "


PLAIN = Rule()


def _rule(kind: str, amount, unit, usual_unit: str) -> Rule:
    unit = unit if isinstance(unit, str) and unit in UNITS else usual_unit
    try:
        amount = max(1, min(MOST[kind][unit], int(amount)))
    except (TypeError, ValueError, OverflowError):
        amount = STARTS[kind][unit]
    return Rule(kind, amount, unit)


def from_config(cfg: dict) -> Rule:
    """The rule chosen, however badly the config was hand-edited."""
    kind = cfg.get("plant_by")
    if kind == STUDY:
        return _rule(STUDY, cfg.get("plant_minimum"), cfg.get("plant_minimum_unit"), MINUTES)
    if kind == EVERY:
        return _rule(EVERY, cfg.get("plant_every"), cfg.get("plant_every_unit"), REVIEWS)
    return PLAIN


def short_days_missed(cfg: dict) -> bool:
    """Whether a day under the minimum counts as missed for Nature and the ponds ("A day under my
    minimum counts as missed"): only while there is a daily minimum, and off unless switched on."""
    return from_config(cfg).kind == STUDY and cfg.get("plant_minimum_nature", False) not in OFF_VALUES


class Planted(NamedTuple):
    days: dict  # each tree's day -> the first day of the study it holds (both as days ago)
    before: int  # what had been counted towards the next tree as today began
    count: int  # and as it stands now


def plant(rule: Rule, amounts: dict) -> Planted:
    """The days (as days ago) a tree was planted on, from each day's amount of study in the rule's
    unit (seconds for minutes). With a daily minimum each day stands on its own. With "every", the
    days add up until they reach it, and what goes past it counts towards the next one; a day that
    passes it several times over still plants one tree, and only the rest carries on."""
    if rule.kind == STUDY:
        days = {d: d for d, n in amounts.items() if d >= 0 and n >= rule.need}
        return Planted(days, 0, amounts.get(0, 0))
    days, count, before, begun = {}, 0, 0, None
    for d in sorted((d for d, n in amounts.items() if d >= 0 and n > 0), reverse=True):  # oldest first
        if d == 0:
            before = count
        if begun is None:
            begun = d
        count += amounts[d]
        if count >= rule.need:
            days[d] = begun
            count, begun = count % rule.need, None
    return Planted(days, before if amounts.get(0, 0) > 0 else count, count)
