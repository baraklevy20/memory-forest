"""The Decks tab: which decks and days the forest grows from."""

from __future__ import annotations

import datetime as _dt

from aqt import mw
from aqt.qt import (
    QCheckBox,
    QColor,
    QDate,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    Qt,
    QTimer,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from .. import i18n, study_log, tree_rule
from ..i18n import N_, t, tn, tx
from ..phone_note import phone_cards, phone_decks
from ..scope import anki_today, day_cutoff
from ..state import OFF_VALUES, keeps_earlier_trees, log
from .palette import HINT, readable
from .widgets import Tab, date_field, group, grow_window, hint

DECK_ROLE = Qt.ItemDataRole.UserRole
DATE_FORMAT = "d MMMM yyyy"  # (the Debug tab's, in English; the Decks tab's is its language's: settings.decks.date_format)
DECKS_NOTE = N_("settings.decks.unticked_decks_grow_no_trees_you")
SINCE_NOTE = N_("settings.decks.days_before_date_grow_no_trees")
SINCE_HIDDEN_NOTE = N_("settings.decks.days_before_date_no_trees")  # (the heatmap leaves them out, or shows nowhere)
KEEP_NOTE = N_("settings.decks.your_trees_from_before_it_stay")
SINCE_OFF_NOTE = N_("settings.decks.your_forest_starts_on_your_first")
SUSPENDED_NOTE = N_("settings.decks.they_keep_their_trees_size_but")
COUNTING = N_("settings.decks.counting_your_trees")
# with fewer decks than this, the list opens fully; with more, only down to the decks left out
UNFOLD_UNDER = 15
# room between the start date and the suspended cards, now they share a group
WHAT_COUNTS_GAP = 8
SCROLL_ROOM = 12  # points at the end of the deck list's rows
# how far in the checkbox under the start date sits: under the start date's own label
KEEP_INDENT = 22


def _ids(cfg: dict) -> set:
    """The decks a config leaves out, however it was hand-edited."""
    out = set()
    for did in cfg.get("excluded_decks") or []:
        try:
            out.add(int(did))
        except (TypeError, ValueError):
            pass
    return out


def outside_moves(before: set, after: set, left_out: set, brought_back: set) -> tuple:
    """The decks left out and brought back from outside the dialog, `left_out` and
    `brought_back` so far, once the config has gone from `before` to `after` behind its back."""
    added, removed = after - before, before - after
    return (left_out | added) - removed, (brought_back | removed) - added


def undo_here(original: set, left_out: set, brought_back: set) -> set:
    """The decks left out as the dialog opened, with only the changes made outside it."""
    return (original - brought_back) | left_out


class DecksTab(Tab):
    def __init__(self, cfg: dict, original: dict | None = None):
        super().__init__()
        self.excluded = _ids(cfg)
        # what the config held when last read or written here: a deck left out from its gear
        # menu while the dialog is open changes it behind the dialog's back
        self.known = set(self.excluded)
        # as the dialog opened (the first one, when Restore defaults reopened it), and what was
        # changed behind its back since: Cancel undoes only what was changed here
        self.original = _ids(original) if original is not None else set(self.excluded)
        self.left_out_outside: set = set()
        self.brought_back_outside: set = set()
        self.changed_outside = False
        # {home deck: {ago: has a card not suspended}}, once the collection has been read
        self.days: dict | None = None
        # what plants a tree, as the Forest tab has it now (set_rule); and for a rule that goes by the study
        # itself, each deck's study day by day, read the first time one is chosen
        self.rule, self.study = tree_rule.from_config(cfg), None
        self.today = anki_today()
        self._heatmap_shows = True  # (set_heatmap)
        self.decks = QTreeWidget()
        self.decks.setAccessibleName(t("settings.decks.decks"))
        self.decks.setHeaderHidden(True)
        # each deck's tree count sits on the right, in the second column; the third is room for a Mac's
        # scroll bar, which lies over the list
        self.decks.setColumnCount(3)
        header = self.decks.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setMinimumSectionSize(1)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(2, SCROLL_ROOM)
        self._fill_decks()
        since = None
        try:
            since = _dt.date.fromisoformat(str(cfg.get("ignore_before") or ""))
        except ValueError:
            pass
        self.since_on = QCheckBox(t("settings.decks.start_the_forest_on"))
        self.since_on.setChecked(since is not None)
        self.since = date_field(t("settings.decks.date_format"))
        self.since.setAccessibleName(self.since_on.text())
        # Anki's today, not the calendar's: after midnight, until the rollover hour, the
        # calendar's is Anki's tomorrow, and a forest started then would be empty
        today = QDate(self.today.year, self.today.month, self.today.day)
        self.since.setMaximumDate(today)
        # ticked for the first time, it starts at the beginning of this month, not today,
        # which would leave only a seedling
        self.since.setDate(QDate(since.year, since.month, since.day) if since else QDate(today.year(), today.month(), 1))
        self.keep_trees = QCheckBox(t("settings.decks.keep_the_trees_from_before_it"))
        self.keep_trees.setChecked(keeps_earlier_trees(cfg))
        self.summary = QLabel(tx(COUNTING))
        deck_box = QVBoxLayout(); deck_box.addWidget(self.decks); deck_box.addWidget(self.summary); deck_box.addWidget(hint(tx(DECKS_NOTE)))
        sv = QVBoxLayout()
        since_row = QHBoxLayout(); since_row.addWidget(self.since_on); since_row.addWidget(self.since); since_row.addStretch(1)
        self.since_hint = hint(self._since_note())
        self._first = None  # (the first day studied, once the counts are in: _show_first_day)
        # (the reviews from before it, and where your streak counts from: the Heatmap tab)
        keep_row = QHBoxLayout(); keep_row.addSpacing(KEEP_INDENT); keep_row.addWidget(self.keep_trees); keep_row.addStretch(1)
        sv.addLayout(since_row); sv.addLayout(keep_row); sv.addWidget(self.since_hint)
        sv.addSpacing(WHAT_COUNTS_GAP)
        self.keep_suspended = QCheckBox(t("settings.decks.keep_suspended_cards_in_their_trees"))
        self.keep_suspended.setChecked(cfg.get("keep_suspended", True) not in OFF_VALUES)
        sv.addWidget(self.keep_suspended); sv.addWidget(hint(tx(SUSPENDED_NOTE)))
        hv = QVBoxLayout(self)
        hv.addWidget(group(t("settings.decks.decks"), deck_box), 1)
        hv.addWidget(group(t("settings.decks.what_counts"), sv))
        # reading the collection can take a moment on a big one: after the dialog is up
        QTimer.singleShot(0, self._load_days)

    def _load_days(self) -> None:
        """Read every deck's trees, once; each count after that is done here in Python. If
        the collection can't be read, the counts are simply left out."""
        try:
            cutoff = day_cutoff(mw.col)
            days = study_log.load_tree_days(mw.col.db, cutoff, phone_cards())
            today = anki_today(cutoff)
        except Exception as e:  # the counts are a nicety, never an error
            log(f"decks: tree counts unavailable ({e!r})")
            self.summary.hide()
            return
        self.days, self.today = days, today
        self.recount()

    def set_rule(self, rule: tree_rule.Rule) -> None:
        """What plants a tree, chosen on the Forest tab: the counts here follow it (sync recounts)."""
        self.rule = rule

    def _studied(self) -> dict:
        if self.study is None:
            self.study = study_log.load_study_days(mw.col.db, day_cutoff(mw.col), phone_cards())
        return self.study

    def _trees(self, growing: set, since_ago: int | None, suspended: bool):
        """(the trees the decks `growing` have together, and a function giving those of some of them)"""
        if self.rule.plain:
            def of(dids):
                return study_log.tree_days(self.days, dids, since_ago, suspended)
        else:
            studied = self._studied()
            planted = study_log.planted_days(studied, self.rule, growing, since_ago)

            def of(dids):
                return study_log.planted_trees(studied, planted, dids, suspended)
        return of(growing), of

    def _fill_decks(self) -> None:
        """The deck tree, one checkbox a deck; filtered decks only borrow cards, and the
        phone's deck holds the forest itself, so they are not in it."""
        items: dict = {}
        phone = phone_decks()
        self.items: dict = {}
        for deck in mw.col.decks.all_names_and_ids(include_filtered=False):
            if deck.id in phone:
                continue
            parent, _sep, leaf = deck.name.rpartition("::")
            item = QTreeWidgetItem([leaf if parent in items else deck.name])
            item.setData(0, DECK_ROLE, deck.id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            (items[parent] if parent in items else self.decks.invisibleRootItem()).addChild(item)
            items[deck.name] = item
            self.items[deck.id] = item
        self._paint_decks()
        if len(self.items) < UNFOLD_UNDER:
            self.decks.expandAll()
        else:
            self._show_left_out()

    def _show_left_out(self) -> None:
        """Open the tree down to every deck left out, so none is hidden in a folded parent."""
        for did in self.excluded:
            item = self.items.get(did)
            parent = item.parent() if item is not None else None
            while parent is not None:
                parent.setExpanded(True)
                parent = parent.parent()

    def reload(self, cfg: dict) -> None:
        """Take in a deck left out or brought back from its gear menu since the config was
        last read here."""
        outside = _ids(cfg)
        if outside == self.known:
            return
        self.changed_outside = True
        self.left_out_outside, self.brought_back_outside = outside_moves(
            self.known, outside, self.left_out_outside, self.brought_back_outside)
        # keep what was changed here and not saved yet
        self.excluded = (outside | (self.excluded - self.known)) - (self.known - self.excluded)
        self.known = outside
        self._paint_decks()
        self._show_left_out()
        self.recount()

    def cancelled(self) -> list:
        """The decks left out once Cancel undoes what was changed here (call reload first)."""
        return sorted(undo_here(self.original, self.left_out_outside, self.brought_back_outside))

    def _paint_decks(self) -> None:
        """Tick every deck that counts. Under an unticked one, its subdecks are unticked
        and greyed out, but each keeps its own choice for when the parent comes back."""
        def paint(item, parent_off: bool) -> None:
            off = parent_off or item.data(0, DECK_ROLE) in self.excluded
            item.setCheckState(0, Qt.CheckState.Unchecked if off else Qt.CheckState.Checked)
            item.setDisabled(parent_off)
            for i in range(item.childCount()):
                paint(item.child(i), off)
        self.decks.blockSignals(True)
        root = self.decks.invisibleRootItem()
        for i in range(root.childCount()):
            paint(root.child(i), False)
        self.decks.blockSignals(False)

    def _counted(self) -> set:
        """The decks that grow trees as the tab stands now: ticked, under a ticked parent."""
        return {did for did, item in self.items.items()
                if item.checkState(0) == Qt.CheckState.Checked and not item.isDisabled()}

    def recount(self) -> None:
        """Show each deck's trees, the whole forest's, and the day it starts on, for the
        decks, start date and suspended cards chosen here (before they are saved)."""
        if self.days is None:
            return
        counted = self._counted()
        since_ago = (self.today - self.since.date().toPyDate()).days if self.since_on.isChecked() and not self.keep_trees.isChecked() else None
        suspended = self.keep_suspended.isChecked()

        # a deck the list doesn't show (a card whose deck is gone) still grows trees, as in the
        # forest; the phone's deck never does
        growing = counted | (set(self.days) - set(self.items) - phone_decks())
        try:
            total, trees_of = self._trees(growing, since_ago, suspended)
            everything, _of = self._trees(growing, None, suspended)
        except Exception as e:  # the counts are a nicety, never an error
            log(f"decks: tree counts unavailable ({e!r})")
            return

        dim = QColor(readable(HINT))
        self.decks.blockSignals(True)
        root = self.decks.invisibleRootItem()
        for i in range(root.childCount()):
            self._deck_trees(root.child(i), counted, trees_of, dim)
        self.decks.blockSignals(False)
        trees, earlier = _trees_text(len(total)), len(everything) - len(total)
        self.summary.setText(tn("settings.decks.your_forest_trees_n_earlier_ones", earlier, trees=trees)
                             if earlier > 0 else t("settings.decks.your_forest_trees", trees=trees))
        # (the first day studied, by any rule: another may plant its first tree weeks later)
        self._show_first_day(max(study_log.tree_days(self.days, growing, None, suspended), default=None))
        # the counts come in just after the dialog opens, and can make this tab taller
        grow_window(self)

    def _deck_trees(self, item, counted: set, trees_of, dim) -> set:
        """A deck's trees with those of its subdecks that count, written on its row. (A
        method, not a function nested in recount: one calling itself there held on to itself,
        and so to the whole collection's tree days, after every count.)"""
        did = item.data(0, DECK_ROLE)
        out = trees_of([did]) if did in counted else set()
        for i in range(item.childCount()):
            out |= self._deck_trees(item.child(i), counted, trees_of, dim)
        if did not in counted:  # its subdecks may count, but it grows nothing itself
            out = set()
        item.setText(1, _trees_text(len(out)) if out else t("settings.decks.no_trees"))
        item.setForeground(1, dim)
        item.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return out

    def _show_first_day(self, oldest: int | None) -> None:
        """Without a start date, say which day the forest starts on: the first one studied.
        The calendar goes no further back, but never moves a date already chosen."""
        self._first = None if oldest is None else self.today - _dt.timedelta(days=oldest)
        if self._first is not None:
            first, chosen = self._first, self.since.date().toPyDate()
            self.since.blockSignals(True)
            self.since.setMinimumDate(QDate(*(min(first, chosen) if self.since_on.isChecked() else first).timetuple()[:3]))
            self.since.blockSignals(False)
        self._show_hint()

    def _show_hint(self) -> None:
        """The start date's hint as the tab stands now: the date chosen and whether the trees from
        before it stay, or without one the first day studied. On every change, not only with the
        counts (recount): without them (the collection unread) it went stale; and with no start date
        and no counts to name the first day, none."""
        first = self._first
        text = (self._since_note() if self.since_on.isChecked() else
                tx(SINCE_OFF_NOTE, first=i18n.day_month_year(first)) if first is not None else "")
        self.since_hint.setText(text)
        if self.since_hint.parent() is not None:  # (shown before it has a parent, it flashes up as a window)
            self.since_hint.setVisible(bool(text))

    def _since_note(self) -> str:
        chosen = self.since.date().toPyDate()  # (the date itself: "this date" read as today)
        note = KEEP_NOTE if self.keep_trees.isChecked() else SINCE_NOTE if self._heatmap_shows else SINCE_HIDDEN_NOTE
        return tx(note, date=i18n.day_month_year(chosen))

    def set_heatmap(self, shows: bool) -> None:
        """Whether the heatmap shows the days before the start date, as the Heatmap and Layout tabs stand now."""
        self._heatmap_shows = shows
        self._show_hint()

    def news_targets(self) -> dict:
        """The settings here a note can point at (news.py): key -> (widget, name)."""
        return {"excluded_decks": (self.decks, "Decks in the forest"), "ignore_before": (self.since_on, "Start the forest on a date"),
                "keep_earlier_trees": (self.keep_trees, "Keep the trees from before the start date"),
                "keep_suspended": (self.keep_suspended, "Suspended cards")}

    def connect(self, changed) -> None:
        def deck_toggled(item, _column) -> None:
            did = item.data(0, DECK_ROLE)
            if item.checkState(0) == Qt.CheckState.Checked:
                self.excluded.discard(did)
            else:
                self.excluded.add(did)
            self._paint_decks()
            changed()
        self.decks.itemChanged.connect(deck_toggled)
        self.since_on.toggled.connect(changed)
        self.keep_trees.toggled.connect(changed)
        self.keep_suspended.toggled.connect(changed)
        self.since.dateChanged.connect(changed)

    def sync(self) -> None:
        self.since.setEnabled(self.since_on.isChecked())
        self.keep_trees.setEnabled(self.since_on.isChecked())
        self.recount()
        self._show_hint()  # (recount shows it too, but only once the counts are in)

    def values(self, cfg: dict) -> dict:
        """What this tab saves, over `cfg`, the config as it is now."""
        self.reload(cfg)
        # only decks that still exist, so a deleted one doesn't linger
        excluded = self.excluded & {d.id for d in mw.col.decks.all_names_and_ids(include_filtered=False)}
        self.known = set(excluded)
        return {
            "excluded_decks": sorted(excluded),
            "ignore_before": self.since.date().toString("yyyy-MM-dd") if self.since_on.isChecked() else "",
            "keep_earlier_trees": self.keep_trees.isChecked(),
            "keep_suspended": self.keep_suspended.isChecked(),
        }


def _trees_text(n: int) -> str:
    return tn("caption.n_trees", n)
