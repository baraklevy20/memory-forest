"""Planting on the Forest tab, clicked and typed into as a user would: what each rule saves, which
settings go with it, and its words in every language. Skipped without PyQt6: see settings_qt.py."""

from __future__ import annotations

import sys
import unittest

import settings_qt as Q
from settings_qt import QtCase, addon, saved

if Q.HAVE_QT:
    from PyQt6.QtCore import QPoint, QPointF, Qt
    from PyQt6.QtGui import QWheelEvent
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication


class PlantingTests(QtCase):
    def forest(self, config=None):
        d = self.open_dialog(config)
        self.tab(d, "Forest")
        return d, d.forest

    def test_it_opens_on_new_cards_and_saves_nothing_of_itself(self):
        d, f = self.forest()
        self.assertTrue(f.planting_rule.new.isChecked())
        self.assertFalse(f.short_days.isEnabled())
        self.done(d)
        self.assertEqual(saved(), {})

    def test_choosing_a_rule_saves_it_with_its_amount(self):
        d, f = self.forest()
        f.planting_rule.study.radio.click()
        Q.settle()
        self.assertTrue(f.short_days.isEnabled())
        self.assertFalse(any(fade.isEnabled() for fade in f.planting_rule.study.fades))
        self.assertTrue(all(fade.isEnabled() for fade in f.planting_rule.every.fades))
        self.done(d)
        self.assertEqual(saved(), {"plant_by": "study"})

    def test_typing_an_amount_or_choosing_a_unit_chooses_its_rule(self):
        d, f = self.forest()
        row = f.planting_rule.study
        row.number.setFocus()
        row.number.selectAll()
        QTest.keyClicks(row.number, "25")
        self.press(row.number, Qt.Key.Key_Tab)
        Q.settle()
        self.assertTrue(row.radio.isChecked())
        every = f.planting_rule.every
        every.unit.setCurrentIndex(every.unit.findData("minutes"))
        Q.settle()
        self.assertTrue(every.radio.isChecked())
        self.assertFalse(row.radio.isChecked())
        self.done(d)
        self.assertEqual(saved(), {"plant_by": "every", "plant_minimum": 25, "plant_every": 60, "plant_every_unit": "minutes"})

    def test_a_unit_brings_its_own_number_unless_one_was_chosen(self):
        d, f = self.forest()
        row = f.planting_rule.study
        width = row.number.width()
        for unit, n in (("reviews", 50), ("new", 10), ("minutes", 15)):
            row.unit.setCurrentIndex(row.unit.findData(unit))
            Q.settle()
            self.assertEqual((row.number.value(), row.number.width()), (n, width))
        row.number.setValue(25)
        row.unit.setCurrentIndex(row.unit.findData("reviews"))
        self.assertEqual(row.number.value(), 25)
        row.number.setValue(2000)
        row.unit.setCurrentIndex(row.unit.findData("minutes"))
        self.assertEqual(row.number.value(), 720)
        self.cancel(d)

    def test_the_wheel_over_a_number_scrolls_the_tab_and_changes_nothing(self):
        d, f = self.forest()
        row = f.planting_rule.study

        def wheel(widget):
            at = QPointF(widget.rect().center())
            event = QWheelEvent(at, QPointF(widget.mapToGlobal(at.toPoint())), QPoint(0, -120), QPoint(0, -120), Qt.MouseButton.NoButton,
                                Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
            QApplication.sendEvent(widget, event)
            Q.settle()
        f.planting_rule.new.setFocus()
        for widget in (row.number, row.unit):
            wheel(widget)
        self.assertEqual((f.planting_rule.currentData(), row.number.value(), row.unit.currentData()), ("new", 15, "minutes"))
        d.activateWindow()
        row.number.setFocus()
        Q.settle()
        if row.number.hasFocus():  # (in it, the wheel turns it as any other)
            wheel(row.number)
            self.assertNotEqual(row.number.value(), 15)
        self.cancel(d)

    def test_what_goes_with_new_cards_follows_the_unit(self):
        d, f = self.forest({"nature": "wild"})
        row, grass = f.planting_rule.study, f.nature_page.boxes["grass"]
        self.assertTrue(f.short_days.toolTip())
        row.radio.click()
        Q.settle()
        self.assertFalse(f.short_days.toolTip())
        self.assertFalse(grass.isEnabled())
        self.assertIn("both count", f.planting_rule.note.text())
        row.unit.setCurrentIndex(row.unit.findData("new"))
        Q.settle()
        self.assertTrue(grass.isEnabled())
        self.assertIn("Only new cards count", f.planting_rule.note.text())
        self.cancel(d)

    def test_short_days_are_missed_only_while_there_is_a_minimum(self):
        d, f = self.forest({"plant_by": "study", "nature": "merciless"})
        plain = f.nature_note.text()
        f.short_days.click()
        Q.settle()
        self.assertIn("under your minimum", f.nature_note.text())
        f.planting_rule.new.click()
        Q.settle()
        self.assertFalse(f.short_days.isEnabled())
        self.assertEqual(f.nature_note.text(), plain)
        self.done(d)
        self.assertEqual(saved(), {"nature": "merciless", "plant_minimum_nature": True})  # (kept for the day the minimum is back)

    def test_the_decks_tab_counts_by_the_rule_as_it_changes(self):
        d, f = self.forest()
        for button in (f.planting_rule.study.radio, f.planting_rule.every.radio, f.planting_rule.new):
            button.click()
            Q.settle()
            self.assertEqual(d.decks.rule, f.planting_rule.rule())

    def test_cancel_puts_the_rule_back_and_restore_defaults_keeps_it(self):
        d, f = self.forest({"plant_by": "study", "plant_minimum": 25})
        f.planting_rule.new.click()
        Q.let_save()
        self.cancel(d)
        self.assertEqual(saved(), {"plant_by": "study", "plant_minimum": 25})
        self.assertLessEqual({"plant_by", "plant_minimum", "plant_minimum_nature"}, set(addon.s_dialog.DATA_KEYS))

    def test_the_sentence_holds_the_amount_in_every_language(self):
        i18n = sys.modules[Q.PACKAGE + ".i18n"]
        was = addon.s_dialog.language
        self.addCleanup(setattr, addon.s_dialog, "language", was)
        self.addCleanup(i18n.set_override, None)
        for lang in ("de", "es", "fr", "pt-BR", "he", "ar", "ja", "zh-CN"):
            with self.subTest(lang=lang):
                addon.s_dialog.language = lambda _cfg, lang=lang: lang
                d = self.open_dialog()
                f = d.forest
                for row in (f.planting_rule.study, f.planting_rule.every):
                    self.assertNotIn("{", row.radio.text() + row.after.text())
                    self.assertTrue(row.radio.text() or row.after.text())
                self.cancel(d)


if __name__ == "__main__":
    unittest.main()
