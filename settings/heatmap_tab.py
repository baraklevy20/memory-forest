"""The Heatmap tab: the study heatmap under the forest, on one page. First its look, what people
change most: whose colours its days take and its style (heatmap_look.py, chosen by eye:
settings/heatmap_look.py); then its days (the day its weeks start on, the reviews from before the
forest's start date) and its streak (how many days a week it counts, and where from). Which screens
it is on and its width are the Layout tab's; its view (Timeline | By year | Streak) is the switch on
the heatmap. Without a start date (Decks tab) the earlier reviews and the streak's start change
nothing, so they are never greyed out for it: a hint says so. What the shades go by is the toggle on
the heatmap itself, not repeated here."""

from __future__ import annotations

from aqt.qt import QCheckBox, QVBoxLayout

from ..i18n import N_, t, tx
from ..payload import week_start_day
from ..scope import anki_today
from ..state import (
    STREAK_WEEKS,
    shows_record,
    streak_from_start,
    streak_week,
    streak_week_since,
    week_start,
)
from .forest_tab import shown
from .heatmap_look import LookControls
from .widgets import Choice, JoinedChoice, Tab, form, group, hint, tips, top_label, with_hint

# shown nowhere, the tab is greyed out: why, and where to turn it on
HIDDEN_NOTE = N_("settings.heatmap.the_heatmap_is_hidden_show_it")
# the day its weeks start on
WEEK_OPTIONS = [("system", N_("settings.heatmap.auto")), ("monday", N_("settings.heatmap.mon")),
                ("sunday", N_("settings.heatmap.sun")), ("saturday", N_("settings.heatmap.sat"))]
WEEK_TIPS = {"system": N_("settings.heatmap.your_systems_first_day_of_the"), "monday": N_("settings.heatmap.monday"),
             "sunday": N_("settings.heatmap.sunday"), "saturday": N_("settings.heatmap.saturday")}
# the days as the page counts them (Sunday 0): Auto's label names the system's, short and whole
DAY_NAMES = (N_("settings.heatmap.sunday"), N_("settings.heatmap.monday"), N_("settings.heatmap.tuesday"), N_("settings.heatmap.wednesday"),
             N_("settings.heatmap.thursday"), N_("settings.heatmap.friday"), N_("settings.heatmap.saturday"))
DAY_SHORT = (N_("settings.heatmap.sun"), N_("settings.heatmap.mon"), N_("settings.heatmap.tue"), N_("settings.heatmap.wed"),
             N_("settings.heatmap.thu"), N_("settings.heatmap.fri"), N_("settings.heatmap.sat"))
# where your streak counts from: your real one (from your first review), or from the forest's start date
STREAK_FROM_OPTIONS = [(False, N_("settings.heatmap.your_first_review")), (True, N_("settings.heatmap.the_start_date"))]
# one page (2026-10-16): its look first, what people change most; the view left to the switch on
# the heatmap and the page's hint gone, it fits the dialog without a second page. ("Style", not
# "Tiles", which could as well be the tiles' colours: one word, as Colours is, and shape or texture
# alike, which "Pattern" was not for Flat and Round)
START_NOTE = N_("settings.heatmap.your_forests_start_date_is_set")
FORCED_NOTE = N_("settings.heatmap.counts_from_the_start_date_while")  # (why it is greyed out)
# how many days a week it counts: a week's other days, missed, pass as a day with nothing due does
STREAK_WEEK_OPTIONS = [(7, N_("settings.heatmap.every_day")), (6, N_("settings.heatmap.6_days_a_week")),
                       (5, N_("settings.heatmap.5_days_a_week"))]
# (one line: SETTINGS_GUIDELINES.md)
STREAK_WEEK_NOTE = N_("settings.heatmap.a_day_off_keeps_your_streak")

class WeekChoice(JoinedChoice):
    """The day the heatmap's weeks start on, as a row of joined buttons: Auto (the system's),
    Mon, Sun, Sat."""

    def __init__(self, value: str):
        super().__init__(shown(WEEK_OPTIONS), value, "system", tips(WEEK_TIPS))

    def label_for(self, key, label: str) -> tuple:
        tip = self.tips[key]
        if key == "system":  # (Auto (Mon): the day it comes to here)
            day = week_start_day({})
            label = t("settings.heatmap.auto_day", auto=label, day=tx(DAY_SHORT[day]))
            tip = t("settings.heatmap.your_systems_first_day_of_the_tooltip_the", day=tx(DAY_NAMES[day]))
        return label, tip


class HeatmapTab(Tab):
    def __init__(self, cfg: dict):
        super().__init__()
        self._shown = True  # (on some screen, the Layout tab: shown_on)
        self.hidden_note = hint(tx(HIDDEN_NOTE))
        self.week = WeekChoice(week_start(cfg))
        # the reviews from before the forest's start date, in the heatmap all the same
        self.record = QCheckBox(t("settings.heatmap.show_the_reviews_from_before_your"))
        self.record.setChecked(shows_record(cfg))
        self.streak_from = Choice(shown(STREAK_FROM_OPTIONS), streak_from_start(cfg), False)
        self._streak_pick = self.streak_from.currentData()  # (what it goes back to once the reviews before show again)
        self._streak_free = True  # (whether it is yours to choose just now: sync)
        self._trees_kept = False  # (the Decks tab's "Keep the trees from before it", ticked: trees_kept)
        # days off: counted from the day they are chosen (the dialog keeps that day as it finds it)
        self.streak_week = Choice(shown(STREAK_WEEK_OPTIONS), streak_week(cfg), 7)
        self.week_was = (self.streak_week.currentData(), streak_week_since(cfg))

        days = self.days_form = form()
        days.addRow(t("settings.heatmap.week_starts_on"), self.week)
        days.addRow("", self.record)  # (in the fields' column, as every other field of the tab)
        streak = self.start_form = form()
        streak.addRow(t("settings.heatmap.days_a_week"), with_hint(self.streak_week, tx(STREAK_WEEK_NOTE)))
        # (its hint just under it, in the fields' column, as the days a week have theirs)
        self.streak_from_box = with_hint(self.streak_from, tx(START_NOTE))
        streak.addRow(t("settings.heatmap.counts_from"), self.streak_from_box)
        # (the groups' fields start on one line: one fixed width, which a NEW tag on any of them
        # grows for all, whats_new._tag_label)
        labels = [f.itemAt(r, f.ItemRole.LabelRole).widget() for f in (days, streak) for r in range(f.rowCount())
                  if f.itemAt(r, f.ItemRole.LabelRole) and f.itemAt(r, f.ItemRole.LabelRole).widget()]
        widest = max(label.sizeHint().width() for label in labels)
        for label in labels:
            label.setFixedWidth(widest)
        # its look first, what people change most: whose colours (Scenery, the ready ramps, your
        # own) and its style; then its days and the streak
        for r in range(streak.rowCount()):
            top_label(streak.itemAt(r, streak.ItemRole.LabelRole).widget())
        self.look = LookControls(cfg)
        v = QVBoxLayout(self)
        v.addWidget(self.hidden_note)
        self.hidden_note.setVisible(False)
        self.colours_group = group(t("settings.heatmap.colours"), self.look.colours)
        v.addWidget(self.colours_group)
        self.tiles_group = group(t("settings.heatmap.style"), self.look.tiles_box)
        v.addWidget(self.tiles_group)
        self.days_group = group(t("settings.heatmap.days"), days)
        v.addWidget(self.days_group)
        v.addWidget(group(t("settings.heatmap.streak"), streak))
        v.addStretch(1)  # (in a taller window the groups keep together, the room left under them)

    # the notes that make this whole tab new: their NEW goes on the tab's name too
    new_tab_keys = ("calendar",)

    def news_targets(self) -> dict:
        """The settings here a note can point at (news.py): key -> (widget, name)."""
        return {"calendar": (self.days_group.title, "Study heatmap"),
                "streak_from_start": (self.streak_from, "Streak: Counts from"),
                "streak_week": (self.streak_week, "Streak: Days a week"),
                "calendar_colours": (self.colours_group.title, "Heatmap colours"),
                "calendar_tiles": (self.tiles_group.title, "Heatmap style")}

    def connect(self, changed) -> None:
        for choice in (self.week, self.streak_from, self.streak_week):
            choice.on_change(changed)
        self.record.toggled.connect(changed)
        self.look.on_change(changed)

    def set_scenery(self, key: str, edition_cfg: dict) -> None:
        """The scenery the Scenery tab has chosen, and the edition the Debug tab pretends this is:
        Match the scenery shows its picture, and the Plus sceneries are locked as the picker's are."""
        self.look.set_scenery(key, edition_cfg)

    def shown_on(self, on: bool) -> None:
        """Whether the heatmap is on any screen (the Layout tab's boxes): how it looks and counts its
        weeks only matters then."""
        self._shown = on

    def trees_kept(self, kept: bool) -> None:
        """Whether the Decks tab keeps the trees from before the start date: the heatmap then shows
        the days before it whatever the box here says (they are the forest's own, payload._calendar),
        so leaving them out never decides where your streak counts from."""
        self._trees_kept = kept

    def sync(self) -> None:
        # (how it shows only matters while it shows somewhere)
        on = self._shown
        self.hidden_note.setVisible(not on)
        self.week.setEnabled(on); self.record.setEnabled(on)
        label = self.days_form.labelForField(self.week)  # (its label greys out with it)
        if label is not None:
            label.setEnabled(on)
        # (a heatmap that leaves out the reviews before the start date counts the streak from it
        # too: shown as such while it can't be changed, and back to your own pick after)
        # (with the heatmap shown nowhere the box is greyed, and the streak counts as your pick:
        # payload._page_stats goes by the start date's record only where a heatmap shows; and so
        # with the trees from before it kept, the days before it shown all the same)
        record = self.record.isChecked() or not on or self._trees_kept
        if record and not self.streak_from.isEnabled():
            self.streak_from.set_quietly(self._streak_pick)
        elif not record and self.streak_from.isEnabled():
            self._streak_pick = self.streak_from.currentData()
            self.streak_from.set_quietly(True)
        self.streak_from.setEnabled(record)
        self._streak_free = record
        self.streak_from_box.layout().itemAt(1).widget().setText(tx(START_NOTE if record else FORCED_NOTE))
        label = self.start_form.labelForField(self.streak_from_box)
        if label is not None:
            label.setEnabled(record)
        for g in (self.colours_group, self.tiles_group):
            g.setEnabled(on)
        self.fit()

    def values(self) -> dict:
        return {
            "calendar_week_start": self.week.currentData(),
            "calendar_record": self.record.isChecked(),
            # (your own pick kept while the start date decides it)
            "streak_from_start": self.streak_from.currentData() if self._streak_free else self._streak_pick,
            **self.week_values(),
            **self.look.values(),
        }

    def week_values(self) -> dict:
        """The days a week your streak counts, and the day its days off count from: kept while the
        count stays as it was, today when it changes, none at every day (so days off never reach
        back: from 6 to 5, the old day would give the weeks before a second day off)."""
        week = self.streak_week.currentData()
        was, since = self.week_was
        if week not in STREAK_WEEKS or week == 7:
            return {"streak_week": 7, "streak_week_since": ""}
        keep = since if week == was and since is not None else anki_today()
        return {"streak_week": week, "streak_week_since": keep.isoformat()}
