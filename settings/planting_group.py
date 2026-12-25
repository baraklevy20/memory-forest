"""Planting, on the Forest tab: what plants a tree (tree_rule). Three rules one above another, two of
them with an amount in the sentence itself ("Each day I study at least [15] [minutes]")."""

from __future__ import annotations

from aqt.qt import QButtonGroup, QEvent, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QRadioButton, QSpinBox, Qt, QVBoxLayout, QWidget

from .. import planting_words, tree_rule
from ..i18n import N_, t, tx
from .widgets import CHOICE_ROW_GAP, combo, hint, unmarked

ROW_LABELS = {tree_rule.STUDY: N_("settings.planting.each_day_i_study_at_least"), tree_rule.EVERY: N_("settings.planting.every_amount")}
NOTES = {tree_rule.NEW: N_("settings.planting.days_with_only_reviews_plant_nothing"),
         tree_rule.STUDY: N_("settings.planting.reviews_and_new_cards_both_count"),
         tree_rule.EVERY: N_("settings.planting.the_count_carries_over")}
# (the amount in the sentence: what comes before it and after it, as each language has them)
AMOUNT = "{amount}"
FIELD_GAP = 6
# the amounts of the rules not chosen: still there to click, which chooses their rule, but quieter
QUIET = 0.5
# each unit's step, by the arrows (a minute at a time is a long way to 60)
STEPS = {tree_rule.MINUTES: 5, tree_rule.REVIEWS: 10, tree_rule.NEW_CARDS: 1}
EVERY_STEPS = {tree_rule.MINUTES: 10, tree_rule.REVIEWS: 50, tree_rule.NEW_CARDS: 10}


class AmountRow:
    """A rule with an amount: its radio button, a number and its unit, in the sentence's order
    (`box`, a layout: held in a widget of their own, a Mac's controls sit off the words' line and
    leave wide gaps between the rows). A change to either chooses the rule."""

    def __init__(self, kind: str, amount: int, unit: str, steps: dict):
        self.kind, self.steps = kind, steps
        sentence = tx(ROW_LABELS[kind])  # (a language without the placeholder: the amount after the words)
        before, _amount, after = sentence.partition(AMOUNT)
        self.radio = QRadioButton(before.strip())
        self.number = QSpinBox()
        self.number.setRange(1, max(tree_rule.MOST[kind].values()))
        self.number.setFixedWidth(self.number.sizeHint().width())  # (as wide in every unit)
        self.number.setMaximum(tree_rule.MOST[kind][unit])
        self.number.setValue(amount)
        self.unit = combo([(u, planting_words.unit(amount, u)) for u in tree_rule.UNITS], unit)
        self.was = unit
        self.unit.setAccessibleName(t("settings.planting.unit"))
        self.after = QLabel(after.strip())
        self.after.setVisible(bool(after.strip()))
        self.fades = []
        for field in (self.number, self.unit):
            fade = QGraphicsOpacityEffect(field)
            fade.setOpacity(QUIET)
            field.setGraphicsEffect(fade)
            self.fades.append(fade)
        self.box = QHBoxLayout()
        self.box.setSpacing(FIELD_GAP)
        for w in (self.radio, self.number, self.unit, self.after):
            self.box.addWidget(w)
        self.box.addStretch(1)
        self.number.valueChanged.connect(self._changed)
        self.unit.currentIndexChanged.connect(self._unit_changed)
        self.on_edit = lambda: None
        self._words()

    def _words(self) -> None:
        """The units in the plural the number takes, the arrows' step, and the row's name for a screen reader."""
        n, unit = self.number.value(), self.unit.currentData()
        self.unit.blockSignals(True)
        for i in range(self.unit.count()):
            words = planting_words.unit(n, self.unit.itemData(i))
            if unmarked(self.unit.itemText(i)) != words:
                self.unit.setItemText(i, words)
        self.unit.blockSignals(False)
        self.number.setSingleStep(self.steps[unit])
        self.radio.setAccessibleName(tx(ROW_LABELS[self.kind], amount=planting_words.amount(n, unit)))
        self.number.setAccessibleName(unmarked(self.unit.currentText()))

    def _unit_changed(self, *_args) -> None:
        """Another unit: a number left as it started becomes that unit's own (500 reviews are not 500
        minutes), and one chosen stays, up to the most that unit can be."""
        starts, unit = tree_rule.STARTS[self.kind], self.unit.currentData()
        n = self.number.value()
        self.number.blockSignals(True)
        self.number.setMaximum(tree_rule.MOST[self.kind][unit])
        if n == starts[self.was]:
            self.number.setValue(starts[unit])
        self.number.blockSignals(False)
        self.was = unit
        self._changed()

    def _changed(self, *_args) -> None:
        self._words()
        self.radio.setChecked(True)
        self.on_edit()

    def sync(self) -> None:
        for fade in self.fades:
            fade.setEnabled(not self.radio.isChecked())  # (off, the field is drawn as any other)


class PlantingChoice(QWidget):
    def __init__(self, cfg: dict):
        super().__init__()
        self.setAccessibleName(t("settings.planting.plant_a_tree"))
        kept = tree_rule.from_config(cfg).kind
        # (each rule's own amount as it was left, chosen or not)
        study = tree_rule.from_config(dict(cfg, plant_by=tree_rule.STUDY))
        every = tree_rule.from_config(dict(cfg, plant_by=tree_rule.EVERY))
        self.new = QRadioButton(t("settings.planting.each_day_i_learn_new_cards"))
        self.study = AmountRow(tree_rule.STUDY, study.amount, study.unit, STEPS)
        self.every = AmountRow(tree_rule.EVERY, every.amount, every.unit, EVERY_STEPS)
        self.buttons = {tree_rule.NEW: self.new, tree_rule.STUDY: self.study.radio, tree_rule.EVERY: self.every.radio}
        self.group = QButtonGroup(self)
        for b in self.buttons.values():
            self.group.addButton(b)
            b.setAccessibleDescription(t("settings.planting.plant_a_tree"))  # (the words over the three)
        # scrolling the tab with the pointer over a number must not change it, and the rule with it: the
        # wheel turns only the one you are in
        for w in (self.study.number, self.study.unit, self.every.number, self.every.unit):
            w.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            w.installEventFilter(self)
        self.buttons[kept].setChecked(True)
        self.note = hint("")
        self.note.setAlignment(self.note.alignment() | Qt.AlignmentFlag.AlignTop)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(CHOICE_ROW_GAP)
        v.addWidget(QLabel(t("settings.planting.plant_a_tree")))
        first = QHBoxLayout()  # (in a row as the others are, so a Mac sets all three on one line down)
        first.addWidget(self.new)
        v.addLayout(first)
        v.addLayout(self.study.box)
        v.addLayout(self.every.box)
        v.addWidget(self.note)
        self.sync()

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.Type.Wheel and not obj.hasFocus():
            event.ignore()  # (the tab scrolls)
            return True
        return super().eventFilter(obj, event)

    def currentData(self) -> str:
        return next(k for k, b in self.buttons.items() if b.isChecked())

    def setFocus(self) -> None:
        """Focus the chosen rule (a note pointing here, news.py): the group itself takes none."""
        self.buttons[self.currentData()].setFocus()

    def rule(self) -> tree_rule.Rule:
        return tree_rule.from_config(self.values())

    def values(self) -> dict:
        return {"plant_by": self.currentData(),
                "plant_minimum": self.study.number.value(), "plant_minimum_unit": self.study.unit.currentData(),
                "plant_every": self.every.number.value(), "plant_every_unit": self.every.unit.currentData()}

    def sync(self) -> None:
        rule = self.rule()
        only_new = rule.kind == tree_rule.STUDY and rule.unit == tree_rule.NEW_CARDS
        self.note.setText(t("settings.planting.only_new_cards_count") if only_new else tx(NOTES[rule.kind]))
        self.study.sync()
        self.every.sync()

    def connect(self, changed) -> None:
        self.group.buttonToggled.connect(lambda _b, on: on and changed())
        self.study.on_edit = self.every.on_edit = changed
