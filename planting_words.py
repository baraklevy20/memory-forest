"""The words for what plants a tree (tree_rule): amounts such as "15 minutes" and "500 reviews".

This module never imports aqt, so it runs in the tests and the dev scripts.
"""

from __future__ import annotations

try:
    from . import i18n, tree_rule
    from .i18n import tn
except ImportError:  # tests and dev scripts import these files as top-level modules
    import i18n
    import tree_rule
    from i18n import tn


def unit(n: int, key: str) -> str:
    """The unit for `n` of them: "minute", "minutes" (the settings have the number in a box of its own)."""
    if key == tree_rule.MINUTES:
        return tn("planting.minutes", n)
    return tn("planting.reviews", n) if key == tree_rule.REVIEWS else tn("planting.new_cards", n)


def amount(n: int, key: str) -> str:
    """"15 minutes", its number as the language writes it."""
    return f"{i18n.num(n)} {unit(n, key)}"
