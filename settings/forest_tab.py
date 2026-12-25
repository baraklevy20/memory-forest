"""The Forest tab: how the forest behaves and where it shows - what plants a tree, Nature, the screens it is on,
motion and the planting message, and the forest on your phone. The heatmap under it has a tab
of its own (heatmap_tab.py)."""

from __future__ import annotations

import os

from aqt import mw
from aqt.qt import (
    QAbstractButton,
    QCheckBox,
    QColor,
    QEvent,
    QFont,
    QHBoxLayout,
    QLabel,
    QLinearGradient,
    QMovie,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
    QRect,
    QRectF,
    QSize,
    QSpinBox,
    Qt,
    QVBoxLayout,
    QWidget,
)

from .. import tree_rule
from ..events import (
    BAD_HABITS_NOTE,
    DEFAULT_NATURE,
    MARKS,
    NATURE_LABELS,
    NATURE_NOTES,
    NATURE_SWITCH_NOTE,
    calm,
    nature_level,
    own_rules,
)
from ..i18n import N_, t, tn, tx
from ..phone_note import phone_on
from ..state import (
    ANIMATION_VALUES,
    MAX_WIDTH_DEFAULT,
    MAX_WIDTH_MAX,
    MAX_WIDTH_MIN,
    animation_mode,
    shows_on_deck_list,
    shows_on_finished,
)
from .layout_picker import LayoutControls
from .nature_page import NaturePage
from .palette import color
from .planting_group import PlantingChoice
from .scenery_picker import NAME_FONT, NAME_PAD, RING, TILE_RADIUS
from .widgets import Choice, Link, Tab, bidi, form, group, hint, leading, resize_with

NATURE_ICONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nature")
# Nature's levels as picture tiles, each what that level does to a forest over the days: the real
# engine on a made-up forest (dev/nature_gifs.py, npm run nature-gifs), a pixel a point, with the
# level's name on it as a scenery tile has its own (SETTINGS_GUIDELINES.md: Decided)
NATURE_GIF_W, NATURE_GIF_H = 150, 75
NATURE_TILE_GAP = 16
# the shade under a tile's name: its share of the picture's height, and how dark at the foot
# (lighter than a scenery tile's: the crater and the pond lie near the foot)
NATURE_SHADE_H, NATURE_SHADE_ALPHA = 0.4, 150
# while a tile is still (not chosen, or the forest is still: Animate the forest Off, or Follow
# system with Anki's Reduce motion on), the moment that tells the most, in ms from the start:
# the fire at its height, the crater, the pond
NATURE_STILL_MS = {"peaceful": 8000, "wild": 4800, "merciless": 4600}
# what "On finished decks too" covers: both, so it is never greyed out by the Heatmap tab's deck screens
# (SETTINGS_GUIDELINES.md: one tab's control never changes another's)
FINISHED_NOTE = N_("settings.forest.covers_the_forest_and_the_heatmap")
# (one line: SETTINGS_GUIDELINES.md)
PHONE_NOTE = N_("settings.forest.adds_a_memory_forest_deck_with")
ANIMATION_OPTIONS = [("on", N_("settings.forest.on")), ("off", N_("settings.forest.off")),
                     ("system", N_("settings.forest.follow_system"))]
# where the forest shows: the same "No forest" in both, so the two rows read alike
MAIN_OPTIONS = [(True, N_("settings.forest.your_forest")), (False, N_("settings.forest.no_forest"))]
DECK_OPTIONS = [("highlight", N_("settings.forest.your_forest_that_decks_trees_lit")), ("own", N_("settings.forest.a_forest_of_that_decks_own")),
                ("off", N_("settings.forest.no_forest"))]
# points between two fields sharing a row (the deck screens' forest and "On finished decks too",
# the heatmap's two screens), so the tab grows no taller (SETTINGS_GUIDELINES.md)
CALENDAR_GAP = 24
WIDTH_STEP = 50
WIDTH_BOX_W = 110


def shown(options) -> list:
    """A choice's options in the reader's language (their labels marked with N_ / NC_)."""
    return [(k, tx(label)) for k, label in options]


def nature_note(level: str, rules: dict | None = None, short: bool = False) -> str:
    """What a Nature level does, its numbers as `rules` (events.rules) has them, the level's own
    if not given, and for a level that takes trees away, that switching back brings them again
    (each sentence its own). The bad habits are spoken of only while one of them is on. `short`: a
    day under the daily minimum counts as missed, so a review alone no longer turns an asteroid back."""
    rules = rules or own_rules(level)
    if level == "wild":
        if rules["fire_from"] == 1:  # (no days before it to warn after: smoke each day until you study)
            parts = [t("events.smoke_rises_each_day_until_you"),
                     tn("events.miss_a_day_a_fire_spreads_until", rules["fire_heal"])]
        else:
            parts = [tn("events.miss_n_days_in_a_row_smoke", rules["fire_from"] - 1),
                     tn("events.miss_one_more_a_fire_spreads_until", rules["fire_heal"])]
    elif level == "merciless":
        parts = [tn("events.miss_n_days_under_your_minimum_an_asteroid", rules["strike_after"]) if short
                 else tn("events.miss_n_days_of_reviews_an_asteroid", rules["strike_after"])]
    else:
        parts = [tx(NATURE_NOTES[level])]
    if any(rules[m] for m in MARKS):
        parts.append(tx(BAD_HABITS_NOTE))
    note = " ".join(parts)
    return note if calm(level) else f"{note} {tx(NATURE_SWITCH_NOTE)}"


def reduce_motion() -> bool:
    """Whether Anki asks for less motion (its Reduce motion preference; older Anki has none)."""
    ask = getattr(getattr(mw, "pm", None), "reduce_motion", None)
    try:
        return bool(ask()) if callable(ask) else False
    except Exception:  # (a profile not loaded yet)
        return False


def nature_moves(mode: str) -> bool:
    """Whether the chosen level's picture moves, for Animate the forest's `mode`."""
    return mode == "on" or (mode == "system" and not reduce_motion())


class NatureTile(QAbstractButton):
    """One Nature level: its picture, moving while chosen and the forest is animated (and the tile
    can be seen), else still at NATURE_STILL_MS, with the level's name on it; the chosen one ringed.
    Only the frame on show is kept, as the scenery tiles do."""

    def __init__(self, key: str, label: str):
        super().__init__()
        self.key, self.label = key, label
        self.movie = QMovie(os.path.join(NATURE_ICONS, f"{key}.gif"), parent=self)
        self.movie.setCacheMode(QMovie.CacheMode.CacheNone)
        self.still = self._frame_at(NATURE_STILL_MS.get(key, 0))
        self.movie.frameChanged.connect(lambda _n: self.update())
        self.moving = True
        self.setCheckable(True)  # (Qt's own nextCheckState: the group keeps one chosen, SETTINGS_GUIDELINES.md)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(label)
        font = self.font()
        font.setPixelSize(NAME_FONT)
        font.setWeight(QFont.Weight.DemiBold)
        self.setFont(font)
        self.toggled.connect(lambda _on: self._play())

    def _frame_at(self, ms: int) -> QPixmap:
        """The movie's frame at `ms` from its start (QMovie seeks only by frame)."""
        m, at = self.movie, 0
        if not m.isValid():
            return QPixmap()
        m.jumpToFrame(0)
        for i in range(max(1, m.frameCount())):
            if i and not m.jumpToFrame(i):
                break
            at += max(0, m.nextFrameDelay())
            if at > ms:
                break
        frame = QPixmap(m.currentPixmap())
        m.jumpToFrame(0)
        return frame

    def set_moving(self, moving: bool) -> None:
        self.moving = moving
        self._play()

    def playing(self) -> bool:
        return self.movie.state() == QMovie.MovieState.Running

    def _play(self) -> None:
        if self.isChecked() and self.moving and self.isVisible():
            if not self.playing():
                self.movie.start()
        elif self.playing():
            self.movie.stop()
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._play()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.movie.stop()

    def keyPressEvent(self, event) -> None:
        """Enter picks the tile with the focus, as Space does (as on a scenery tile)."""
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
            return
        super().keyPressEvent(event)

    def sizeHint(self) -> QSize:
        return QSize(NATURE_GIF_W + 2 * RING, NATURE_GIF_H + 2 * RING)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        frame = QRectF(RING, RING, NATURE_GIF_W, NATURE_GIF_H)
        path = QPainterPath()
        path.addRoundedRect(frame, TILE_RADIUS, TILE_RADIUS)
        p.save()
        p.setClipPath(path)
        # a pixel a point, so no smoothing comes into it (the frames are the engine's own pixels)
        p.drawPixmap(frame, self.movie.currentPixmap() if self.playing() else self.still, QRectF(0, 0, NATURE_GIF_W, NATURE_GIF_H))
        # the name, white on a shade that darkens toward the foot, as on a scenery tile
        top = frame.bottom() - NATURE_GIF_H * NATURE_SHADE_H
        shade = QLinearGradient(0, top, 0, frame.bottom())
        shade.setColorAt(0, QColor(0, 0, 0, 0))
        shade.setColorAt(1, QColor(0, 0, 0, NATURE_SHADE_ALPHA))
        p.fillRect(QRectF(frame.left(), top, NATURE_GIF_W, frame.bottom() - top), shade)
        name_h = self.fontMetrics().height()
        name = QRectF(frame.left() + NAME_PAD, frame.bottom() - NAME_PAD + 2 - name_h, NATURE_GIF_W - 2 * NAME_PAD, name_h)
        align = leading(self) | Qt.AlignmentFlag.AlignVCenter
        label = bidi(self.label, self.isRightToLeft())
        p.setPen(QColor(0, 0, 0, 160))
        p.drawText(name.translated(0, 1), align, label)
        p.setPen(QColor("white"))
        p.drawText(name, align, label)
        p.restore()
        # the chosen one ringed in the theme's focus blue; the one with the focus, if another, thinly
        if self.isChecked() or self.hasFocus():
            pen = QPen(QColor(color("BORDER_FOCUS")) if self.isChecked() else self.palette().color(QPalette.ColorRole.Mid))
            pen.setWidthF(RING if self.isChecked() else 1.5)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            edge = RING / 2 if self.isChecked() else 0.75
            p.drawRoundedRect(frame.adjusted(-edge, -edge, edge, edge), TILE_RADIUS + edge, TILE_RADIUS + edge)
        p.end()


class NatureTiles(Choice):
    """The three Nature levels as picture tiles side by side: one choice, one Tab stop (the chosen
    tile) and the arrow keys from one tile to the next, as widgets.JoinedChoice has."""

    def __init__(self, level: str):
        super().__init__([(k, tx(v)) for k, v in NATURE_LABELS.items()], level, DEFAULT_NATURE, gap=NATURE_TILE_GAP, stretch=True)
        for b in self.buttons.values():
            b.installEventFilter(self)
        self.group.buttonToggled.connect(lambda _b, _on: self._tab_stop())
        self._tab_stop()

    def make_button(self, key, label: str):
        return NatureTile(key, label)

    def _tab_stop(self) -> None:
        for b in self.buttons.values():
            b.setFocusPolicy(Qt.FocusPolicy.StrongFocus if b.isChecked() else Qt.FocusPolicy.ClickFocus)

    def eventFilter(self, obj, event):
        if event.type() == event.Type.KeyPress and event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            keys = list(self.buttons)
            at = keys.index(self.currentData()) + (1 if event.key() in (Qt.Key.Key_Right, Qt.Key.Key_Down) else -1)
            if 0 <= at < len(keys):
                self.buttons[keys[at]].setChecked(True)
                self.buttons[keys[at]].setFocus()
            return True
        return False

    def set_moving(self, moving: bool) -> None:
        for tile in self.buttons.values():
            tile.set_moving(moving)


def beside(first, *rest, top: bool = False) -> QHBoxLayout:
    """A row's field with more after it, CALENDAR_GAP on: centred on the row, or along its top
    line (`top`) beside a choice of several lines."""
    row, align = QHBoxLayout(), Qt.AlignmentFlag.AlignTop if top else Qt.AlignmentFlag.AlignVCenter
    row.addWidget(first, 0, align)
    row.addSpacing(CALENDAR_GAP)
    for w in rest:
        row.addWidget(w, 0, align)
    row.addStretch(1)
    return row


FOOT_GAP = 16  # points: between Customize Nature and the box beside it


class ForestTab(Tab):
    def __init__(self, cfg: dict, on_phone, phone_was: bool | None = None):
        super().__init__()
        self._changed = None  # the dialog's, once connected
        self.planting_rule = PlantingChoice(cfg)  # what plants a tree
        self.short_days = QCheckBox(t("settings.planting.a_day_under_my_minimum_counts"))
        self.short_days.setChecked(cfg.get("plant_minimum_nature", False) not in tree_rule.OFF_VALUES)
        self.on_phone = on_phone  # makes or takes away the phone's deck (actions.phone_switched)
        self.nature = NatureTiles(nature_level(cfg.get("nature")))
        # Customize, in the tiles' place while open (as the scenery's is): what the level brings, changed
        self.nature_page = NaturePage(self.nature.currentData(), cfg.get("nature_custom"), lambda: self.show_nature_page(False),
                                      {k: tile.still for k, tile in self.nature.buttons.items()})
        self.nature_link = Link("", lambda: self.show_nature_page(True))
        # what the chosen level does, under the tiles in the dialog's own text size: a hint's small
        # grey under pictures this loud reads as a footnote (SETTINGS_GUIDELINES.md: Decided)
        self.nature_note = QLabel("")
        self.nature_note.setWordWrap(True)
        self.nature_note.setAlignment(leading() | Qt.AlignmentFlag.AlignTop)  # (its room fits the longest level)
        self.nature_note.installEventFilter(self)
        self.main_forest = Choice(shown(MAIN_OPTIONS), shows_on_deck_list(cfg), True)
        self.deck_mode = Choice(shown(DECK_OPTIONS), cfg.get("deck_forest_mode", "highlight"), "highlight", vertical=True)
        # the deck screens' forest and heatmap on a deck you have finished too (Anki's
        # congratulations page), beside their choice
        self.finished = QCheckBox(t("settings.forest.on_finished_decks_too"))
        self.finished.setChecked(shows_on_finished(cfg))
        self.max_width = QSpinBox(); self.max_width.setRange(MAX_WIDTH_MIN, MAX_WIDTH_MAX); self.max_width.setSingleStep(WIDTH_STEP); self.max_width.setSuffix(t("settings.forest.px"))
        self.max_width.setMaximumWidth(WIDTH_BOX_W)
        try:
            self.max_width.setValue(int(cfg.get("max_width", MAX_WIDTH_DEFAULT)))
        except (TypeError, ValueError):
            self.max_width.setValue(MAX_WIDTH_DEFAULT)
        # On, Off, or Follow system (still while the system asks for reduced motion)
        self.animations = Choice(shown(ANIMATION_OPTIONS), animation_mode(cfg), "on")
        self.planting = QCheckBox(t("settings.forest.show_a_message_when_todays_tree"))
        self.planting.setChecked(bool(cfg.get("planting_tooltip", True)))
        self.phone = QCheckBox(t("settings.forest.show_my_forest_on_my_phone"))
        # not the add-on config's: whether the collection holds the note that takes the forest
        # to your phone (phone.py), made or taken away as it is ticked, and put back on Cancel -
        # as it was when the first of the dialogs opened, after Restore defaults reopened it
        self.phone_was = phone_on() if phone_was is None else phone_was
        self.phone.setChecked(phone_on())
        self.phone.toggled.connect(self.on_phone)

        # the levels as picture tiles, what the chosen one does under them and the way to Customize;
        # or Customize in their place, the group as tall as the one in view
        self.nature_tiles = QWidget()
        tv = QVBoxLayout(self.nature_tiles)
        tv.setContentsMargins(0, 0, 0, 0)
        tv.addWidget(self.nature)
        tv.addWidget(self.nature_note)
        foot = QHBoxLayout()
        foot.addWidget(self.nature_link)
        foot.addSpacing(FOOT_GAP)
        foot.addWidget(self.short_days)
        foot.addStretch(1)
        tv.addLayout(foot)
        nv = QVBoxLayout()
        nv.addWidget(self.nature_tiles)
        nv.addWidget(self.nature_page)
        where = form()
        # where the forest and the heatmap sit round the deck list: first, the row people look for
        # here (layout_picker.py)
        self.layout_pick = LayoutControls(cfg)
        where.addRow(t("settings.forest.layout"), self.layout_pick.box)
        self.layout_label = where.labelForField(self.layout_pick.box)  # (a note's NEW goes on it: news_targets)
        where.addRow(t("settings.forest.main_screen"), self.main_forest)
        finished = QWidget()  # (the box with its hint just under it, as heatmap_tab.with_hint has them)
        fv = QVBoxLayout(finished)
        fv.setContentsMargins(0, 0, 0, 0)
        fv.setSpacing(4)
        fv.addWidget(self.finished)
        note = hint(tx(FINISHED_NOTE))
        note.setWordWrap(False)  # (one short line: wrapped, it took the box's width and broke in two)
        fv.addWidget(note)
        where.addRow(t("settings.forest.deck_screens"), beside(self.deck_mode, finished, top=True))
        where.addRow(t("settings.forest.forest_width"), self.max_width)
        motion = QVBoxLayout()
        animate = form()
        # (the planting message beside it, on one row: room for Nature's moving picture)
        animate.addRow(t("settings.forest.animate_the_forest"), beside(self.animations, self.planting))
        motion.addLayout(animate)
        pv = QVBoxLayout()
        pv.addWidget(self.phone)
        pv.addWidget(hint(tx(PHONE_NOTE)))
        v = QVBoxLayout(self)
        plant = QVBoxLayout()
        plant.addWidget(self.planting_rule)
        self.planting_group = group(t("settings.planting.planting"), plant)
        v.addWidget(self.planting_group)
        self.nature_group = group(t("settings.forest.nature"), nv)
        v.addWidget(self.nature_group)
        v.addWidget(group(t("settings.forest.where_it_shows"), where))
        v.addWidget(group(t("settings.forest.motion_and_messages"), motion))
        v.addWidget(group(t("settings.forest.on_your_phone"), pv))
        v.addStretch(1)
        self.nature_page.setVisible(False)  # (it always opens on the tiles; hidden once in a layout)

    def show_nature_page(self, on: bool) -> None:
        """Customize in the tiles' place, or the tiles back, the window as much taller or shorter
        as the page is (SETTINGS_GUIDELINES.md: Size)."""
        if self.nature_page.isVisibleTo(self) == on:
            return

        def turn() -> None:
            self.nature_tiles.setVisible(not on)
            self.nature_page.setVisible(on)
        resize_with(self, turn)
        (self.nature_page.back if on else self.nature_link).setFocus()

    def customizing_nature(self) -> bool:
        return self.nature_page.isVisibleTo(self)

    def put_phone_back(self) -> None:
        """Cancel puts the phone setting back as the dialog found it, as it does the add-on
        config."""
        if phone_on() != self.phone_was:
            self.on_phone(self.phone_was)

    def news_targets(self) -> dict:
        """The settings here a note can point at (news.py): key -> (widget, name)."""
        return {"plant_by": (self.planting_group.title, "Planting"), "plant_minimum_nature": (self.short_days, "A day under the minimum"),
                "nature": (self.nature_group.title, "Nature"), "main_forest": (self.main_forest, "Main screen"),
                "deck_forest_mode": (self.deck_mode, "Deck screens"), "finished_decks": (self.finished, "On finished decks too"),
                "max_width": (self.max_width, "Forest width"), "layout": (self.layout_label, "Layout"),
                "animations": (self.animations, "Animate the forest"), "planting_tooltip": (self.planting, "The planting message"),
                "phone": (self.phone, "Your forest on your phone"), "nature_custom": (self.nature_link, "Customize Nature")}

    def connect(self, changed) -> None:
        for choice in (self.animations, self.main_forest, self.deck_mode):
            choice.on_change(changed)
        self.max_width.valueChanged.connect(changed)
        self.layout_pick.on_change(changed)
        self.planting_rule.connect(changed)
        for box in (self.planting, self.phone, self.finished, self.short_days):
            box.toggled.connect(changed)
        self.nature.on_change(changed)
        self._changed = changed
        self.nature_page.connect(changed)

    def sync(self) -> None:
        level = self.nature.currentData()
        if self.nature_page.level != level:
            # another level picked (a click, or the arrow keys): that level with its own marks and
            # numbers, as a scenery tile picks its own five. The chosen one clicked again changes
            # nothing, the mix made from it kept (SETTINGS_GUIDELINES.md: clicking the chosen option keeps it)
            self.nature_page.set_level(level)
        self.planting_rule.sync()
        kind = self.planting_rule.currentData()
        self.short_days.setEnabled(kind == tree_rule.STUDY)  # (only a daily minimum has days under it)
        self.short_days.setToolTip("" if kind == tree_rule.STUDY else t("settings.planting.needs_a_daily_minimum"))
        self.nature_page.set_planting(self.planting_rule.rule().unit == tree_rule.NEW_CARDS, self.short())
        self.nature_page.sync()
        self.nature_note.setText(nature_note(level, self.nature_page.rules(), self.short()))
        self.nature_link.setText(self.nature_page.link_text())
        self.nature.set_moving(nature_moves(self.animations.currentData()))
        self.fit()

    def short(self) -> bool:
        """Whether a day under the minimum counts as missed, as the tab stands now."""
        return self.short_days.isChecked() and self.planting_rule.currentData() == tree_rule.STUDY

    def fit(self) -> None:
        self._note_room()
        super().fit()

    def _note_room(self) -> None:
        """Nature's words ask for room for the longest level's at their width, so picking another
        never makes the dialog grow - measured again as they are laid out wider or narrower (the
        tab's own resize comes before theirs, so its width there is the last one's)."""
        width = self.nature_note.width()
        if width > 0:
            metrics = self.nature_note.fontMetrics()
            texts = [nature_note(k, short=s) for k in NATURE_NOTES for s in (False, True)] + [self.nature_note.text()]
            tallest = max(metrics.boundingRect(QRect(0, 0, width, 10000), Qt.TextFlag.TextWordWrap, text).height() for text in texts)
            if tallest != self.nature_note.minimumHeight():
                self.nature_note.setMinimumHeight(tallest)

    def eventFilter(self, obj, event):
        if obj is self.nature_note and event.type() == QEvent.Type.Resize:
            self._note_room()
        return False

    def values(self) -> dict:
        return {
            "animations": ANIMATION_VALUES[self.animations.currentData()],
            "planting_tooltip": self.planting.isChecked(),
            **self.planting_rule.values(),
            "plant_minimum_nature": self.short_days.isChecked(),
            "nature": self.nature.currentData(),
            "nature_custom": self.nature_page.custom(),
            "main_forest": self.main_forest.currentData(),
            "deck_forest_mode": self.deck_mode.currentData(),
            "finished_decks": self.finished.isChecked(),
            "max_width": self.max_width.value(),
            **self.layout_pick.values(),
        }
