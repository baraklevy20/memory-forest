"""The small message when today's tree is planted: at the first new card of the day, or by another
rule (tree_rule) as the day's study reaches what plants one."""

from __future__ import annotations

import traceback

from aqt import mw
from aqt.utils import tooltip

from . import study_log, tree_rule
from .i18n import t
from .phone_note import phone_cards
from .scope import day_cutoff, excluded_decks, trees_since
from .state import config, load_state, log, remembered, save_state

PLANTING_TOOLTIP_MS = 3500
FIRST_TREE_MS = 7000  # (one that says where to look and how to get another takes longer to read)

_planted_today: str | None = None


def reached(rule: tree_rule.Rule, cfg: dict) -> bool:
    """Whether today's study so far has planted a tree by `rule`: today's few reviews read after
    each answer, and with "every" what the days before had left over, worked out once a day."""
    db, cutoff, excluded, skip = mw.col.db, day_cutoff(mw.col), excluded_decks(cfg), phone_cards()
    amount = study_log.load_today_amount(db, cutoff, rule, excluded, skip)
    if rule.kind == tree_rule.EVERY and amount < rule.need:
        start = trees_since(cfg)

        def left_over() -> int:
            days = study_log.load_day_amounts(db, cutoff, rule, excluded, skip, start)
            return tree_rule.plant(rule, {d: n for d, n in days.items() if d > 0}).count
        amount += remembered("planting_left_over", (cutoff, rule, frozenset(excluded), frozenset(skip), start), left_over)
    return amount >= rule.need


def on_answer(reviewer, card, ease) -> None:
    """A small tooltip as today's tree is planted, once a day."""
    cfg = config()
    if not cfg.get("planting_tooltip", True):
        return
    global _planted_today
    # the Anki day, not the calendar day: studying at 00:30 still joins yesterday's tree
    today = study_log.day_date(0, day_cutoff(mw.col)).isoformat()
    if _planted_today == today:  # already shown this session, no need to touch the disk
        return
    try:
        rule = tree_rule.from_config(cfg)
        if rule.plain and not study_log.first_study(mw.col.db, card.id):
            return
        if (card.odid or card.did) in excluded_decks(cfg) or card.id in phone_cards():  # plants nothing in the forest
            return
        state = load_state()
        if state.get("last_planted") == today:
            _planted_today = today
            return
        if not rule.plain and not reached(rule, cfg):
            return
        state["last_planted"] = today
        save_state(state)
        _planted_today = today
        # (nothing from before today: there is no forest yet to have grown)
        # (by another rule, the plain words: a first day doesn't start with one chosen)
        first = rule.plain and not mw.col.db.scalar(f"select exists (select 1 from revlog where id < ? and {study_log.TREE_ANSWER})", study_log.day_start(study_log.day_date(0, day_cutoff(mw.col)), day_cutoff(mw.col)) * 1000)
        tooltip("🌱 " + t("planting.your_first_tree_was_planted") if first else "🌱 " + t("planting.a_new_tree_was_planted_in"),
                period=FIRST_TREE_MS if first else PLANTING_TOOLTIP_MS)
    except Exception:
        log("planting tooltip failed:\n" + traceback.format_exc())
