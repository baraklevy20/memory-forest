"""The animals that move in (milestones.py), and the counts they come for."""

from __future__ import annotations

import datetime as dt
import unittest

from helpers import CUTOFF, TODAY, card, rows

import fake_forest
import forest_data as fd
import i18n
import journal
import milestones


class MilestoneTests(unittest.TestCase):
    def test_a_year_of_streak_and_cards_known_well_bring_the_bear_the_squirrels_and_the_eagle(self):
        def keys(mature, streak=1):
            stats = dict(fake_forest.make(1)["stats"], mature_cards=mature, longest_streak=streak)
            return {v["key"] for v in milestones.visitors(stats) if v["key"] in ("squirrel", "bear", "eagle")}
        self.assertEqual(keys(9999, 729), set())
        self.assertEqual(keys(0, 730), {"bear"})
        self.assertEqual(keys(10000), {"squirrel"})
        self.assertEqual(keys(25000), {"squirrel", "eagle"})

    def test_the_animals_that_have_come_stay_and_are_new_the_day_they_came(self):
        stats = dict(fake_forest.make(1)["stats"], mature_cards=25000)
        arrived = milestones.arrivals(stats, {"fox": 1990}, 2000)
        self.assertEqual(arrived, {"fox": 1990, "squirrel": 2000})  # one a day: the eagle waits for tomorrow
        self.assertEqual(milestones.arrivals(stats, arrived, 2000), arrived)  # (all day)
        arrived = milestones.arrivals(stats, arrived, 2001)
        self.assertEqual(arrived, {"fox": 1990, "squirrel": 2000, "eagle": 2001})
        v = {x["key"]: x["new"] for x in milestones.visitors(dict(stats, mature_cards=0), arrived, 2001)}
        self.assertEqual(v, {"fox": False, "squirrel": False, "eagle": True})  # still here with the numbers gone
        first = milestones.arrivals(stats, {}, None)  # a first look: quietly, all of them at once
        self.assertEqual({first[k] for k in ("squirrel", "eagle", "tits", "jay")}, {None})

    def test_every_animal_is_announced_the_day_it_comes(self):
        stats = fake_forest.make(1)["stats"]
        for key, _test in milestones.VISITORS:
            forest = dict(fake_forest.make(1), visitors=milestones.visitors(stats, {key: 2000}, 2000))
            line = journal.journal(forest, {"time": "day"}, dt.date(2026, 9, 19), [])
            self.assertEqual(line, i18n.t(milestones.ARRIVED[key]), key)

    def test_the_test_forest_has_every_card_animal_from_420_trees(self):
        keys = {v["key"] for v in fake_forest.make(fake_forest.FAKE_ALL_ANIMALS_TREES)["visitors"]}
        self.assertTrue({"squirrel", "bear", "eagle"} <= keys)
        self.assertFalse({"squirrel", "bear", "eagle"} & {v["key"] for v in fake_forest.make(300)["visitors"]})

    def test_a_card_is_known_well_from_three_weeks_on(self):
        forest = fd.build_forest(rows([card(1, ivl=21), card(2, ivl=20), card(3, s=400.0)]), CUTOFF, TODAY)
        self.assertEqual(forest["stats"]["mature_cards"], 2)  # three weeks of interval, or of FSRS stability
        self.assertEqual(sum(t["mature"] for t in forest["trees"]), 2)


class AnimalDayTests(unittest.TestCase):
    """The day each animal came, for the study calendar (milestones.animal_days)."""

    @staticmethod
    def visitor(key, day=None):
        return {"key": key, "label": key, "why": "", "new": False, "day": day}

    def test_a_streak_animal_came_the_day_the_streak_reached_its_length(self):
        # studied 40 days ago, then every day from 35 days ago: the 30th day in a row is 6 days ago
        reviews = {40: 5, **dict.fromkeys(range(36), 5)}
        got = milestones.animal_days([self.visitor("deer")], [], reviews, TODAY)
        self.assertEqual(got, [{"key": "deer", "ago": 6}])

    def test_the_fox_came_with_the_10000th_review_and_the_heron_with_the_first_pond(self):
        reviews = {9: 6000, 5: 3000, 2: 2000, 0: 10}
        trees = [{"ago": 9}, {"ago": 2, "gap": 6}, {"ago": 0}]
        got = milestones.animal_days([self.visitor("fox"), self.visitor("heron")], trees, reviews, TODAY)
        self.assertEqual([(a["key"], a["ago"]) for a in got], [("fox", 2), ("heron", 2)])

    def test_one_the_history_cannot_date_goes_by_the_day_the_forest_saw_it_come(self):
        got = milestones.animal_days([self.visitor("owl", TODAY - 12), self.visitor("eagle")], [], {}, TODAY)
        self.assertEqual([(a["key"], a["ago"]) for a in got], [("owl", 12)])  # the eagle came unseen

    def test_the_test_forest_makes_up_a_day_for_each_animal_it_cannot_date(self):
        got = milestones.animal_days([self.visitor("owl"), self.visitor("eagle")], [], {}, TODAY, made_up=True)
        self.assertEqual([a["key"] for a in got], ["owl", "eagle"])
        self.assertNotEqual(got[0]["ago"], got[1]["ago"])


if __name__ == "__main__":
    unittest.main()


class MoreMilestoneTests(unittest.TestCase):
    """The 1.8 milestones: the heron and the turtles without a break, families after their animal,
    the heatmap's streak, and the numbers fd.milestone_stats counts."""

    def keys(self, **over):
        stats = dict(fake_forest.make(1)["stats"], **over)
        return {v["key"] for v in milestones.visitors(stats)}

    def test_the_heron_and_the_turtles_come_without_a_break_too(self):
        self.assertNotIn("heron", self.keys(ponds=0, study_days=99))
        self.assertIn("heron", self.keys(ponds=0, study_days=100))
        self.assertIn("heron", self.keys(ponds=1, study_days=3))
        self.assertNotIn("turtle", self.keys(longest_away=29, study_days=364))
        self.assertIn("turtle", self.keys(longest_away=30, study_days=3))
        self.assertIn("turtle", self.keys(longest_away=0, study_days=365))
        # and they say why they came
        v = milestones.for_page(milestones.visitors(dict(fake_forest.make(1)["stats"], ponds=0, study_days=400, longest_away=0)))
        heron = next(a for a in v if a["key"] == "heron")
        self.assertIn("studied on 100 days", heron["stayed"])

    def test_a_family_comes_only_after_its_animal(self):
        stats = dict(fake_forest.make(1)["stats"], mature_cards=5000, ancient=0, old=0)
        self.assertNotIn("owlets", {v["key"] for v in milestones.visitors(stats)})  # no owl yet
        self.assertNotIn("owlets", milestones.arrivals(stats, {}, 10))
        known = {"owl": 3}
        for day in range(10, 20):  # (one a day)
            known = milestones.arrivals(stats, known, day)
        self.assertIn("owlets", known)
        self.assertEqual(milestones.for_page([{"key": "owlets"}])[0]["family_of"], "owl")

    def test_streaks_go_by_the_heatmaps_streak(self):
        self.assertNotIn("deer", self.keys(longest_streak=10, milestone_streak=29))
        self.assertIn("deer", self.keys(longest_streak=10, milestone_streak=30))

    def test_milestone_stats(self):
        today = dt.date(2026, 3, 10)
        ago = lambda d: (today - d).days  # noqa: E731
        # every day of February 2026 but the 14th, which a streak passes over
        feb = {ago(dt.date(2026, 2, 1) + dt.timedelta(days=i)) for i in range(28)}
        days = feb - {ago(dt.date(2026, 2, 14))}
        s = fd.milestone_stats({"oldest_date": "2025-02-20"}, days, frozenset(), today)
        self.assertFalse(s["full_month"])
        self.assertEqual(s["milestone_streak"], 14)
        s = fd.milestone_stats({"oldest_date": "2025-02-20"}, days, frozenset({ago(dt.date(2026, 2, 14))}), today)
        self.assertTrue(s["full_month"])
        self.assertEqual(s["milestone_streak"], 27)  # (passing over the day, not counting it)
        self.assertTrue(s["birthday_studied"])  # 20 February
        self.assertFalse(s["all_months"])
        # back after 40 days away
        s = fd.milestone_stats({}, {100, 59, 58}, frozenset(), today)
        self.assertEqual((s["longest_away"], s["study_days"]), (40, 3))
        # a day in every month of 2025
        year = {ago(dt.date(2025, m, 5)) for m in range(1, 13)}
        self.assertTrue(fd.milestone_stats({}, year, frozenset(), today)["all_months"])

    def test_the_field_guide_shows_each_row_the_next_and_how_far(self):
        stats = dict(fake_forest.make(1)["stats"], trees=120, reviews=900, mature_cards=0, longest_streak=0,
                     ancient=0, old=0, forest_age=50, study_days=120)
        g = milestones.guide(stats, milestones.visitors(stats))
        rows = {r["row"]: r["items"] for r in g["rows"]}
        trees = [(i["key"], i["state"]) for i in rows["trees"]][:6]
        self.assertEqual(trees, [("butterflies", "have"), ("mouse", "have"), ("rabbit", "have"), ("hedgehog", "have"),
                                 ("snail", "next"), ("rabbit_kits", "later")])
        snail = rows["trees"][4]
        self.assertEqual((snail["left"], snail["more"]), (30, "30 more trees"))
        self.assertEqual({i["state"] for i in rows["surprises"]}, {"surprise"})  # nothing said of what brings them
        self.assertEqual(g["next"][0], "frog")  # 100 reviews to go of 1,000: the nearest
        self.assertEqual(sum(len(r["items"]) for r in g["rows"]), len(milestones.KEYS))  # every one, once
