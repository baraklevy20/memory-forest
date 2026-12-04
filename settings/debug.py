"""The Debug tab, a developer's tool that is only there while debug is on: the made-up
test forest and the days passing on it, and a switch for each study event, to see them
without waiting for them."""

from __future__ import annotations

import datetime as _dt

from aqt.qt import QCheckBox, QComboBox, QDate, QFormLayout, QHBoxLayout, QPushButton, QSlider, QSpinBox, Qt, QVBoxLayout, QWidget

from .. import milestones, news
from ..debug_events import DEBUG_BACKLOG_MAX, DEBUG_STREAK_MAX, DEBUG_STREAKS, new_timeline_run
from ..edition import DEBUG_EDITIONS
from ..events import TIMELINE_HAPPENINGS, TIMELINE_MAX_DAYS, timeline_days, timeline_steps
from ..i18n import tx
from ..seasons import forget_seasons
from ..state import TEST_TREES_DEFAULT, TEST_TREES_MAX, config
from .decks import DATE_FORMAT
from .recap_debug import make as recap_group
from .widgets import date_field, group, hint

TREES_STEP, TREES_PAGE = 10, 250
TIMELINE_NOTE = ("Days pass on the test forest, and what they bring follows from them as it would: "
                 "a day away on Merciless brings the asteroid, two on Wild smoke and three a fire (seven days of study put it out), "
                 "and a week of reviewing only lets the grass grow. Studying plants a tree a day. A leech "
                 "brings a crow to a grown tree; curing one sends the oldest crow off and leaves a robin for "
                 "a week. A strike plays once - click its crater, or \"Asteroid struck\" under the forest, "
                 "to watch it again.")
DEBUG_NOTE = ("These show each event on whatever forest is on screen; set them back to off to "
              "see your own again. As the real events, they follow Nature: Peaceful shows no crows, "
              "tall grass or tumbleweeds. A backlog cleared stays cleared until you move the tumbleweeds "
              "again, or Reset.")
DATE_NOTE = ("The scenery is chosen for this date: the seasonal presets, Surprise me daily and the "
             "scenery list all follow it. Days passed on the test forest move it on too, so passing "
             "a holiday's week brings your own scenery back. Your own forest's days are not moved. "
             "A holiday changes the scenery once a year; Replay the seasons lets it happen again.")
EDITION_NOTE = ("Which edition this copy acts as: the sceneries offered, the Plus ones the picker shows "
                "locked, the About tab's What's new, and the Patreon banner and the rest of the About tab (those on "
                "reopening the settings). "
                "The forest on screen keeps whatever scenery is chosen.")
NEWS_NOTE = ("What an update announces (release_notes.json): a note on the deck list's forest for a new "
             "feature, and a dot on the cog (NEW on its tile) for a new scenery, each only where the edition "
             "above has it. Answering one marks it seen. Replay the update to see the newest version's again, "
             "exactly as someone updating from the version before sees it; a fresh install sees none. A note also goes by itself after 3 days: move the date above to see that.")
STREAKS_NOTE = ("A made-up history of days studied on the test forest's heatmap, and its caption's streak, "
                "to try the Streak view and its arrows on. The current streak, if set, replaces today's run "
                "with one that long. Needs the test forest.")
ANIMALS_NOTE = ("The milestones' animals, without earning them: every one, or the one picked alone (with the "
                "animal its young follow, or the cabin a piece stands on), new today, so it is out and the journal says "
                "its line. ‹ › step through them. Play their animations now: the walkers set off every few seconds, the "
                "geese and the butterflies too, rather than every few minutes. Each place shows only a few on any day (web/visitors.js "
                "VISITOR_CAPS); All out at once shows every one. Works on any forest.")
EDITION_LABELS = {"": "This copy (every scenery)", "base": "Memory Forest", "plus": "Memory Forest Plus"}
# what the label calls each kind of day, and what happens (once, and more than once)
DAY_KINDS = {"study": "studying", "review": "reviewing only", "away": "away"}
HAPPENINGS = {"leech": ("a card turns leech", "{n} cards turn leech"), "cure": ("a leech cured", "{n} leeches cured")}


class DebugTab(QWidget):
    def __init__(self, cfg: dict):
        super().__init__()
        self.test = QCheckBox("Show a made-up test forest instead of mine")
        self.test.setChecked(bool(cfg.get("test_forest", False)))
        self.trees = QSlider(Qt.Orientation.Horizontal); self.trees.setRange(0, TEST_TREES_MAX); self.trees.setSingleStep(TREES_STEP); self.trees.setPageStep(TREES_PAGE)
        self.trees_box = QSpinBox(); self.trees_box.setRange(0, TEST_TREES_MAX); self.trees_box.setSingleStep(TREES_STEP); self.trees_box.setSuffix(" trees")
        try:
            n = max(0, min(TEST_TREES_MAX, int(cfg.get("test_trees", TEST_TREES_DEFAULT))))
        except (TypeError, ValueError):
            n = TEST_TREES_DEFAULT
        self.trees.setValue(n); self.trees_box.setValue(n)
        self.trees.valueChanged.connect(self.trees_box.setValue); self.trees_box.valueChanged.connect(self.trees.setValue)

        # and a switch for each study event, to see them without waiting for them
        def spin(key, top, suffix):
            box = QSpinBox(); box.setRange(0, top); box.setSuffix(suffix)
            try:
                box.setValue(max(0, min(top, int(cfg.get(key, 0) or 0))))
            except (TypeError, ValueError):  # a hand-edited config
                box.setValue(0)
            return box
        # days to pass on the test forest: so many at a time, studying, reviewing only or away
        self.timeline = timeline_steps(cfg.get("debug_timeline"))
        self.timeline_label = hint("")
        self.days = QSpinBox(); self.days.setRange(1, TIMELINE_MAX_DAYS); self.days.setSuffix(" days"); self.days.setValue(1)
        self.timeline_steps = [self.days]  # what steps forward, which needs the test forest
        for text, kind in (("Studying", "study"), ("Reviewing only", "review"), ("Away", "away")):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, k=kind: self._timeline_step(k))
            self.timeline_steps.append(b)
        self.timeline_reset = QPushButton("Reset")
        self.timeline_reset.clicked.connect(lambda: self._timeline_step(None))
        # and what happens along the way, on the next day to come
        self.happen = []
        for text, kind in (("A card turns leech", "leech"), ("A leech is cured", "cure")):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, k=kind: self._timeline_step(k))
            self.happen.append(b)
        self.backlog = spin("debug_backlog", DEBUG_BACKLOG_MAX, "% deep")
        # a backlog cleared stays cleared until the tumbleweeds are moved again (or Reset)
        self.backlog.valueChanged.connect(self._backlog_moved)
        # clearing the backlog is a moment, not a state: each click blows the tumbleweeds away again
        self.clears = cfg.get("debug_backlog_cleared") if type(cfg.get("debug_backlog_cleared")) is int else 0
        self.was = cfg.get("debug_backlog_was") if type(cfg.get("debug_backlog_was")) is int else 0
        self.clear = QPushButton("Clear the backlog")
        self.clear.clicked.connect(self._clear_backlog)
        self.big = QCheckBox("Big learning days (wildflowers)"); self.big.setChecked(bool(cfg.get("debug_big_days", False)))
        # the date the scenery is chosen for
        try:
            pretend = _dt.date.fromisoformat(cfg.get("debug_date") or "")
        except (TypeError, ValueError):
            pretend = None
        self.pretend = QCheckBox("Pretend today is"); self.pretend.setChecked(pretend is not None)
        self.date = date_field(DATE_FORMAT)
        # a date counts once it is typed in full, not at every keystroke on the way to it
        self.date.setKeyboardTracking(False)
        day = pretend or _dt.date.today()
        self.date.setDate(QDate(day.year, day.month, day.day))
        self.date_label = hint("")
        # a holiday's week changes the scenery once a year: forget that, to see it again
        self.replay = QPushButton("Replay the seasons")
        self.replay.clicked.connect(self._replay_seasons)
        # what's new (news.py): replayed as someone who just updated, or as a fresh install
        self.news_update = QPushButton(f"Replay the update from {news.update_label()}")
        self.news_update.clicked.connect(lambda: self._replay_news(news.replay_update))
        self.news_fresh = QPushButton("Replay as a fresh install")
        self.news_fresh.clicked.connect(lambda: self._replay_news(news.replay_fresh))
        self.news_label = hint("")
        # a made-up study history on the test forest's heatmap, to try Streak view on
        self.streaks = QComboBox()
        self.streaks.addItem("The test forest's own", "")
        for key, pick in DEBUG_STREAKS.items():
            self.streaks.addItem(pick["label"], key)
        self.streaks.setCurrentIndex(max(0, self.streaks.findData(cfg.get("debug_streaks") or "")))
        self.streak_days = spin("debug_streak_days", DEBUG_STREAK_MAX, " days")
        self.streak_days.setSpecialValueText("As the history has it")
        # the milestones' animals, unlocked to look at (debug_events.unlocked)
        self.animals = QComboBox()
        self.animals.addItem("As earned", "")
        self.animals.addItem("Every animal", "all")
        for key in milestones.KEYS:
            self.animals.addItem(f"{tx(milestones.NAMES[key])} ({key})", key)
        self.animals.setCurrentIndex(max(0, self.animals.findData(cfg.get("debug_animals") or "")))
        # (‹ › for the one before and after it: there are sixty)
        self.animal_steps = [QPushButton("‹"), QPushButton("›")]
        for b, step in zip(self.animal_steps, (-1, 1)):
            b.setFixedWidth(32)
            b.clicked.connect(lambda _c=False, step=step: self._step_animal(step))
        self.animals_out = QCheckBox("All out at once")
        self.animals_out.setChecked(bool(cfg.get("debug_animals_all_out", False)))
        self.animals_busy = QCheckBox("Play their animations now")
        self.animals_busy.setChecked(bool(cfg.get("debug_animals_busy", False)))
        # the edition this copy pretends to be (edition.debug_edition)
        self.edition = QComboBox()
        for key in ("",) + DEBUG_EDITIONS:
            self.edition.addItem(EDITION_LABELS[key], key)
        i = self.edition.findData(cfg.get("debug_edition") or "")
        self.edition.setCurrentIndex(max(0, i))
        self._changed = None
        self._lay_out()

    def _lay_out(self) -> None:
        tv = QVBoxLayout()
        row = QHBoxLayout(); row.addWidget(self.trees); row.addWidget(self.trees_box)
        tv.addWidget(self.test); tv.addLayout(row)
        tf = QFormLayout()
        steps = QHBoxLayout()
        for w in self.timeline_steps + [self.timeline_reset]:
            steps.addWidget(w)
        tf.addRow("Pass", steps)
        happen = QHBoxLayout()
        for b in self.happen:
            happen.addWidget(b)
        happen.addStretch(1)
        tf.addRow("Then", happen)
        tf.addRow("", self.timeline_label)
        tv.addLayout(tf)
        tv.addWidget(hint(TIMELINE_NOTE))
        ef = QFormLayout()
        hell = QHBoxLayout(); hell.addWidget(self.backlog); hell.addWidget(self.clear)
        ef.addRow("Tumbleweeds (review hell)", hell)
        ef.addRow("", self.big)
        ev = QVBoxLayout()
        ev.addLayout(ef)
        ev.addWidget(hint(DEBUG_NOTE))
        dr = QHBoxLayout(); dr.addWidget(self.pretend); dr.addWidget(self.date); dr.addStretch(1); dr.addWidget(self.replay)
        dtv = QVBoxLayout(); dtv.addLayout(dr); dtv.addWidget(self.date_label); dtv.addWidget(hint(DATE_NOTE))
        er = QHBoxLayout(); er.addWidget(self.edition); er.addStretch(1)
        etv = QVBoxLayout(); etv.addLayout(er); etv.addWidget(hint(EDITION_NOTE))
        nr = QHBoxLayout(); nr.addWidget(self.news_update); nr.addWidget(self.news_fresh); nr.addStretch(1)
        ntv = QVBoxLayout(); ntv.addLayout(nr); ntv.addWidget(self.news_label); ntv.addWidget(hint(NEWS_NOTE))
        dv = QVBoxLayout(self)
        dv.addWidget(group("Edition", etv))
        hf = QFormLayout()
        hf.addRow("Study history", self.streaks)
        hf.addRow("Current streak", self.streak_days)
        hv = QVBoxLayout(); hv.addLayout(hf); hv.addWidget(hint(STREAKS_NOTE))
        dv.addWidget(group("Heatmap", hv))
        ar = QHBoxLayout(); ar.addWidget(self.animals)
        for b in self.animal_steps:
            ar.addWidget(b)
        ar.addStretch(1)
        ab = QHBoxLayout(); ab.addWidget(self.animals_out); ab.addWidget(self.animals_busy); ab.addStretch(1)
        av = QVBoxLayout(); av.addLayout(ar); av.addLayout(ab); av.addWidget(hint(ANIMALS_NOTE))
        if milestones.released():  # (the 1.8 animals, held back: milestones.ANIMALS_RELEASED)
            dv.addWidget(group("Animals", av))
        dv.addWidget(recap_group(lambda: self._changed and self._changed(), self._date()))
        dv.addWidget(group("What's new", ntv))
        dv.addWidget(group("Date", dtv))
        dv.addWidget(group("Test forest", tv))
        dv.addWidget(group("Study events", ev))
        dv.addStretch(1)

    def _timeline_step(self, kind) -> None:
        """Pass the days asked for, of this kind, or have something happen once (None
        starts the timeline over)."""
        n = 1 if kind in TIMELINE_HAPPENINGS else self.days.value()
        if not self.timeline:
            new_timeline_run()  # its strikes land somewhere new
        if kind is None:
            self.timeline = []
            self.clears = 0  # and no backlog cleared either
        elif self.timeline and self.timeline[-1][0] == kind:
            self.timeline[-1][1] += n  # days of one kind in a row add up, and so does what happens
        else:
            self.timeline.append([kind, n])
        self.timeline = timeline_steps(self.timeline)  # never past the most days it holds
        if self._changed:
            self._changed()

    def _step_animal(self, step: int) -> None:
        """The animal before or after the one picked (from the first one, the first of them)."""
        i, first = self.animals.currentIndex(), 2  # (As earned and Every animal come first)
        n = self.animals.count()
        self.animals.setCurrentIndex(first if i < first else first + (i - first + step) % (n - first))

    def _replay_seasons(self) -> None:
        forget_seasons()
        if self._changed:
            self._changed()

    def _replay_news(self, replay) -> None:
        replay()
        if self._changed:
            self._changed()

    def _backlog_moved(self, _value) -> None:
        self.clears = 0

    def _clear_backlog(self) -> None:
        """The tumbleweeds there are now (or some, if there are none) blow away."""
        self.was = self.backlog.value() or DEBUG_BACKLOG_MAX // 2
        self.clears += 1
        self.backlog.blockSignals(True)
        self.backlog.setValue(0)
        self.backlog.blockSignals(False)
        if self._changed:
            self._changed()

    def connect(self, changed) -> None:
        self._changed = changed
        for box in (self.test, self.big, self.pretend, self.animals_out, self.animals_busy):
            box.toggled.connect(changed)
        self.date.dateChanged.connect(changed)
        self.edition.currentIndexChanged.connect(changed)
        self.streaks.currentIndexChanged.connect(changed)
        self.animals.currentIndexChanged.connect(changed)
        self.streak_days.valueChanged.connect(changed)
        for box in (self.trees_box, self.backlog):
            box.valueChanged.connect(changed)

    def sync(self) -> None:
        on = self.test.isChecked()
        self.trees.setEnabled(on); self.trees_box.setEnabled(on)
        def said(kind, n):
            if kind in HAPPENINGS:
                return HAPPENINGS[kind][n != 1].format(n=n)
            return f"{n} day{'s' if n != 1 else ''} {DAY_KINDS[kind]}"
        self.timeline_label.setText(" → ".join(said(kind, n) for kind, n in self.timeline)
                                    or "No days passed yet (needs the test forest)")
        for w in self.timeline_steps + self.happen + [self.streaks, self.streak_days]:
            w.setEnabled(on)
        waiting = news.unseen(dict(config(), debug_edition=self.edition.currentData() or ""))
        self.news_label.setText("Still to show: " + ", ".join(f"{e['id']} ({e['kind']})" for e in waiting) if waiting
                                else "Nothing left to show.")
        self.date.setEnabled(self.pretend.isChecked())
        day = self._date() or _dt.date.today()
        passed = timeline_days(self.timeline)[0] if on else 0
        day += _dt.timedelta(days=passed)
        self.date_label.setText(f"The scenery is chosen for {day.strftime('%a')} {day.day} {day.strftime('%b %Y')}"
                                + (f" ({passed} day{'s' if passed != 1 else ''} passed)" if passed else "") + ".")

    def _date(self) -> _dt.date | None:
        if not self.pretend.isChecked():
            return None
        q = self.date.date()
        return _dt.date(q.year(), q.month(), q.day())

    def values(self) -> dict:
        return {
            "test_forest": self.test.isChecked(),
            "test_trees": self.trees_box.value(),
            "debug_timeline": [list(step) for step in self.timeline],
            "debug_backlog": self.backlog.value(),
            "debug_backlog_cleared": self.clears,
            "debug_backlog_was": self.was,
            "debug_big_days": self.big.isChecked(),
            "debug_date": self._date().isoformat() if self._date() else "",
            "debug_edition": self.edition.currentData() or "",
            "debug_streaks": self.streaks.currentData() or "",
            "debug_streak_days": self.streak_days.value(),
            "debug_animals": self.animals.currentData() or "",
            "debug_animals_all_out": self.animals_out.isChecked(),
            "debug_animals_busy": self.animals_busy.isChecked(),
        }
