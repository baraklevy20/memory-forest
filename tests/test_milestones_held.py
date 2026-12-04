"""The 1.8 animals held back (milestones.ANIMALS_RELEASED False): every forest has 1.7's ten, by 1.7's
rules, coming as they did in 1.7 and saying 1.7's words."""

from __future__ import annotations

import unittest

from helpers import TODAY

import i18n
import journal
import milestones

TEN = ("rabbit", "deer", "fox", "owl", "heron", "stag", "cabin", "bear", "squirrel", "eagle")
STATS = {"trees": 10, "longest_streak": 5, "streak": 5, "reviews": 100, "today_reviews": 10, "ancient": 0,
         "forest_age": 30, "planted_today": False, "ponds": 0, "mature_cards": 0}
# everything the 1.8 milestones count, far past every one of them
EVERYTHING = dict(STATS, trees=5_000, longest_streak=2_000, streak=2_000, reviews=900_000, ancient=200, old=50,
                  forest_age=3_000, ponds=3, mature_cards=90_000, study_days=3_000, milestone_streak=2_000,
                  milestone_streak_now=2_000, longest_away=40, full_month=True, birthday_studied=True,
                  all_months=True, morning=True, evening=True, weekend=True, january=True, clean_day=True, cleared_day=True)


def keys(animals) -> list:
    return [a["key"] for a in animals]


class HeldBackTests(unittest.TestCase):
    def setUp(self):
        self.was = milestones.ANIMALS_RELEASED
        milestones.ANIMALS_RELEASED = False
        i18n.set_override("en")

    def tearDown(self):
        milestones.ANIMALS_RELEASED = self.was
        i18n.set_override(None)

    def test_the_switch_is_off_for_1_8_0(self):
        self.assertIs(milestones.ANIMALS_RELEASED, False)
        self.assertFalse(milestones.released())

    def test_only_the_ten_come_however_far_the_forest_is(self):
        self.assertEqual(keys(milestones.visitors(EVERYTHING)), list(TEN))
        self.assertEqual(tuple(milestones.arrivals(EVERYTHING, {}, 400)), TEN)

    def test_every_one_due_comes_the_same_day(self):
        # (1.8 brings one a day; 1.7 all of them at once, each announced that day)
        arrived = milestones.arrivals(EVERYTHING, {}, 400)
        self.assertEqual(set(arrived.values()), {400})
        self.assertTrue(all(v["new"] for v in milestones.visitors(EVERYTHING, arrived, 400)))

    def test_1_7_rules(self):
        # the heron only for a pond, never for the days studied
        self.assertNotIn("heron", keys(milestones.visitors(dict(STATS, study_days=500))))
        self.assertIn("heron", keys(milestones.visitors(dict(STATS, ponds=1))))
        # the cabin for the forest's first birthday, not for 365 days studied
        self.assertNotIn("cabin", keys(milestones.visitors(dict(STATS, study_days=400, forest_age=364))))
        self.assertIn("cabin", keys(milestones.visitors(dict(STATS, study_days=10, forest_age=365))))
        # the streaks go by the longest streak, not the heatmap's
        self.assertNotIn("deer", keys(milestones.visitors(dict(STATS, milestone_streak=40))))
        self.assertIn("deer", keys(milestones.visitors(dict(STATS, longest_streak=30))))

    def test_1_7_words(self):
        page = {a["key"]: a for a in milestones.for_page([{"key": k, "day": 1} for k in TEN], 9)}
        self.assertEqual(page["heron"]["stayed"], "Moved in when a pond formed where you took a break.")
        self.assertEqual(page["heron"]["came"], "A heron came: a pond formed where you took a break")
        self.assertEqual(page["cabin"]["stayed"], "Built when your forest turned one year old.")
        self.assertEqual(page["cabin"]["came"], "A cabin came: your forest turned one year old")
        self.assertFalse([a for a in page.values() if "since" in a or "family_of" in a])
        forest = {"stats": STATS, "trees": [{"date": "2026-01-01"}], "visitors": [{"key": "cabin", "new": True}]}
        line = journal.journal(forest, {"time": "day", "weather": "clear"}, TODAY, [], [], 0.0)
        self.assertEqual(line, "A little cabin now stands at the edge of your forest: a year since your first tree.")

    def test_the_cabins_day_is_the_forests_birthday(self):
        trees = [{"ago": 400}, {"ago": 10}]
        days = milestones.animal_days([{"key": "cabin"}], trees, {400: 5, 10: 5}, 1000)
        self.assertEqual(days, [{"key": "cabin", "ago": 35}])


if __name__ == "__main__":
    unittest.main()
