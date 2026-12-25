"""The Layout tab: where the forest and the heatmap show - round the deck list (layout_picker.py), on
which screens and your phone, and how wide. How the forest behaves is the Forest tab's,
how the heatmap looks and counts the Heatmap tab's."""

from __future__ import annotations

from aqt.qt import QCheckBox, QLabel, QSpinBox, QVBoxLayout, QWidget

from ..i18n import N_, t, tx
from ..phone_note import phone_on
from ..state import (
    MAX_WIDTH_DEFAULT,
    MAX_WIDTH_MAX,
    MAX_WIDTH_MIN,
    calendar_fill,
    calendar_on,
    calendar_width,
    shows_on_deck_list,
    shows_on_finished,
)
from .forest_tab import beside, shown
from .layout_picker import LayoutControls
from .widgets import Choice, JoinedChoice, Tab, form, group, no_wheel, tips, top_label, with_hint

# what "On finished decks too" covers: the forest and the heatmap both
FINISHED_NOTE = N_("settings.forest.covers_the_forest_and_the_heatmap")
# (one line: SETTINGS_GUIDELINES.md)
PHONE_NOTE = N_("settings.forest.adds_a_memory_forest_deck_with")
DECK_OPTIONS = [("highlight", N_("settings.forest.your_forest_that_decks_trees_lit")), ("own", N_("settings.forest.a_forest_of_that_decks_own")),
                ("off", N_("settings.forest.no_forest"))]
WIDTH_STEP = 50
WIDTH_BOX_W = 110
# the heatmap's width (state.CALENDAR_WIDTHS) and what fills it (state.CALENDAR_FILLS)
WIDTH_OPTIONS = [("fixed", N_("settings.heatmap.fixed")), ("forest", N_("settings.heatmap.follow_the_forest")),
                 ("full", N_("settings.heatmap.full_width"))]
WIDTH_TIPS = {"fixed": N_("settings.heatmap.680_px_or_less_where_there"),
              "forest": N_("settings.heatmap.85_of_the_forests_width"),
              "full": N_("settings.heatmap.85_of_the_room_it_has")}
FILL_OPTIONS = [("more", N_("settings.heatmap.more_months")), ("bigger", N_("settings.heatmap.bigger_days"))]
FILL_TIPS = {"more": N_("settings.heatmap.every_day_the_same_size_a"),
             "bigger": N_("settings.heatmap.ten_months_with_bigger_days_to")}
# (Fill it with is the Timeline's: never greyed out for the view, which is switched on the heatmap itself)
FILL_NOTE = N_("settings.heatmap.by_year_and_streak_always_fit")
SCREEN_GAP = 6  # between the two boxes beside the deck screens' choice


def box(label: str, on: bool, row: str = "") -> QCheckBox:
    """A tick box; `row` names it whole for a screen reader where its row's label says which screen."""
    b = QCheckBox(label)
    b.setChecked(on)
    if row:
        b.setAccessibleName(f"{row}: {label}")
    return b


class LayoutTab(Tab):
    def __init__(self, cfg: dict, on_phone, phone_was: bool | None = None):
        super().__init__()
        self.on_phone = on_phone  # makes or takes away the phone's deck (actions.phone_switched)
        self.layout_pick = LayoutControls(cfg)
        forest, heatmap = t("settings.layout.forest"), t("settings.layout.heatmap")
        main, decks = t("settings.forest.main_screen"), t("settings.forest.deck_screens")
        self.main_forest = box(forest, shows_on_deck_list(cfg), main)
        self.calendar_main = box(heatmap, calendar_on("main", cfg), main)
        self.deck_mode = Choice(shown(DECK_OPTIONS), cfg.get("deck_forest_mode", "highlight"), "highlight", vertical=True)
        self.calendar_decks = box(heatmap, calendar_on("decks", cfg), decks)
        # the deck screens' forest and heatmap on a deck you have finished too (Anki's congratulations page)
        self.finished = box(t("settings.forest.on_finished_decks_too"), shows_on_finished(cfg))
        self.finished.setToolTip(tx(FINISHED_NOTE))
        self.max_width = QSpinBox(); self.max_width.setRange(MAX_WIDTH_MIN, MAX_WIDTH_MAX); self.max_width.setSingleStep(WIDTH_STEP); self.max_width.setSuffix(t("settings.forest.px"))
        self.max_width.setMaximumWidth(WIDTH_BOX_W)
        self.max_width.setAccessibleName(f"{t('settings.heatmap.width')}: {t('settings.layout.forest')}")
        no_wheel(self.max_width)
        try:
            self.max_width.setValue(int(cfg.get("max_width", MAX_WIDTH_DEFAULT)))
        except (TypeError, ValueError):
            self.max_width.setValue(MAX_WIDTH_DEFAULT)
        self.heat_width = JoinedChoice(shown(WIDTH_OPTIONS), calendar_width(cfg), "forest", tips(WIDTH_TIPS))
        self.fill = JoinedChoice(shown(FILL_OPTIONS), calendar_fill(cfg), "more", tips(FILL_TIPS))
        self.fill_label = QLabel(t("settings.heatmap.fill_it_with"))
        self.phone = QCheckBox(t("settings.forest.show_my_forest_on_my_phone"))
        # not the add-on config's: whether the collection holds the note that takes the forest
        # to your phone (phone.py), made or taken away as it is ticked, and put back on Cancel -
        # as it was when the first of the dialogs opened, after Restore defaults reopened it
        self.phone_was = phone_on() if phone_was is None else phone_was
        self.phone.setChecked(phone_on())
        self.phone.toggled.connect(self.on_phone)

        around = QVBoxLayout()
        around.addWidget(self.layout_pick.box)
        show = form()
        show.addRow(main, beside(self.main_forest, self.calendar_main))
        also = QWidget()
        av = QVBoxLayout(also)
        av.setContentsMargins(0, 0, 0, 0)
        av.setSpacing(SCREEN_GAP)
        av.addWidget(self.calendar_decks)
        av.addWidget(self.finished)
        show.addRow(decks, beside(self.deck_mode, also, top=True))
        # (one more place the forest shows: a group of its own made the tab scroll on a small laptop)
        show.addRow(t("settings.layout.your_phone"), with_hint(self.phone, tx(PHONE_NOTE)))
        wide = self.width_form = form()
        wide.addRow(forest, self.max_width)
        # (the heatmap's width with what fills it on one row: two parts of one size, each a word or two)
        self.width_box = with_hint(beside(self.heat_width, self.fill_label, self.fill), tx(FILL_NOTE))
        wide.addRow(heatmap, self.width_box)
        for row in (1, 2):  # (Deck screens and Your phone)
            top_label(show.itemAt(row, show.ItemRole.LabelRole).widget())
        top_label(wide.labelForField(self.width_box), 4)
        # (the two groups' fields start on one line)
        labels = [f.itemAt(r, f.ItemRole.LabelRole).widget() for f in (show, wide) for r in range(f.rowCount())]
        widest = max(label.sizeHint().width() for label in labels)
        for label in labels:
            label.setFixedWidth(widest)
        v = QVBoxLayout(self)
        self.around_group = group(t("settings.layout.around_the_deck_list"), around)
        v.addWidget(self.around_group)
        v.addWidget(group(t("settings.heatmap.show_on"), show))
        v.addWidget(group(t("settings.heatmap.width"), wide))
        v.addStretch(1)

    def news_targets(self) -> dict:
        """The settings here a note can point at (news.py): key -> (widget, name)."""
        return {"layout": (self.around_group.title, "Around the deck list"),
                "main_forest": (self.main_forest, "Main screen"), "deck_forest_mode": (self.deck_mode, "Deck screens"),
                "finished_decks": (self.finished, "On finished decks too"), "max_width": (self.max_width, "Forest width"),
                "calendar_width": (self.heat_width, "Heatmap width"), "calendar_fill": (self.fill, "Fill it with"),
                "phone": (self.phone, "Your forest on your phone")}

    def connect(self, changed) -> None:
        self.layout_pick.on_change(changed)
        for choice in (self.deck_mode, self.heat_width, self.fill):
            choice.on_change(changed)
        for tick in (self.main_forest, self.calendar_main, self.calendar_decks, self.finished, self.phone):
            tick.toggled.connect(changed)
        self.max_width.valueChanged.connect(changed)

    def heatmap_shows(self) -> bool:
        """Whether the heatmap is on any screen, as the tab stands now."""
        return self.calendar_main.isChecked() or self.calendar_decks.isChecked()

    def sync(self) -> None:
        on = self.heatmap_shows()  # (its width only matters while it shows somewhere)
        for w in (self.heat_width, self.fill_label, self.fill, self.width_form.labelForField(self.width_box)):
            w.setEnabled(on)
        # (nothing on a deck's screen, nothing on a finished one's)
        self.finished.setEnabled(self.deck_mode.currentData() != "off" or self.calendar_decks.isChecked())
        # (the forest's width: while it shows somewhere, or the heatmap goes by it)
        forest = (self.main_forest.isChecked() or self.deck_mode.currentData() != "off" or self.phone.isChecked()
                  or (on and self.heat_width.currentData() == "forest"))
        self.max_width.setEnabled(forest)
        self.width_form.labelForField(self.max_width).setEnabled(forest)
        self.fit()

    def put_phone_back(self) -> None:
        """Cancel puts the phone setting back as the dialog found it, as it does the add-on
        config."""
        if phone_on() != self.phone_was:
            self.on_phone(self.phone_was)

    def values(self) -> dict:
        return {
            **self.layout_pick.values(),
            "main_forest": self.main_forest.isChecked(),
            "deck_forest_mode": self.deck_mode.currentData(),
            "finished_decks": self.finished.isChecked(),
            "calendar_main": self.calendar_main.isChecked(),
            "calendar_decks": self.calendar_decks.isChecked(),
            "max_width": self.max_width.value(),
            "calendar_width": self.heat_width.currentData(),
            "calendar_fill": self.fill.currentData(),
        }
