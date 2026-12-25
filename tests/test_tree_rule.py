"""What plants a tree (tree_rule.py): the rules themselves, the forests they grow from a review log,
and that everything that counts trees by one - the forest, the Decks tab, the message as today's is
planted, a click's search - agrees."""

from __future__ import annotations

import random
import sqlite3
import types
import unittest
from unittest import mock

from fake_anki import addon, browser, mw, reset, tooltips
from helpers import CUTOFF, TODAY, card, ms

import forest_data as fd
import study_log
import tree_rule
from tree_rule import EVERY, MINUTES, NEW_CARDS, REVIEWS, STUDY, Rule

payload = addon.payload
QUARTER = {"plant_by": "study", "plant_minimum": 15, "plant_minimum_unit": "minutes"}


class DB:
    def __init__(self):
        self.con = sqlite3.connect(":memory:")
        self.con.executescript("""
            create table cards (id integer primary key, nid integer, did integer, odid integer, type integer, queue integer, ivl integer, data text, odue integer);
            create table revlog (id integer primary key, cid integer, ease integer, type integer, ivl integer default 0,
                                 lastIvl integer default 0, time integer, factor integer default 2500);
            create table notes (id integer primary key, tags text);
        """)

    def all(self, q, *a):
        return self.con.execute(q, a).fetchall()

    def scalar(self, q, *a):
        row = self.con.execute(q, a).fetchone()
        return row[0] if row else None


def made_up(seed: int) -> DB:
    """Forty days of a study of three decks: days off, deleted, suspended and new cards, reschedules
    and previews among them."""
    rng, db = random.Random(seed), DB()
    for cid in range(1, 61):
        if cid % 13:  # (every 13th card has been deleted since)
            queue = -1 if cid % 9 == 0 else 2
            db.con.execute("insert into cards values (?, ?, ?, ?, 2, ?, ?, '{}', 0)", (cid, cid, *((99, 20) if cid % 11 == 0 else (10 * (1 + cid % 3), 0)), queue, rng.choice((3, 40, 200))))
            db.con.execute("insert into notes values (?, ?)", (cid, " leech " if cid % 17 == 0 else ""))
    at = 0
    for day in range(40, -1, -1):
        if rng.random() < 0.25:
            continue
        for _ in range(rng.randint(1, 30)):
            at += 1
            cid = rng.randint(1, 60)
            kind, factor = rng.choice(((0, 2500), (1, 2500), (1, 2500), (4, 0), (3, 0)))
            db.con.execute("insert or ignore into revlog values (?, ?, ?, ?, 1, 1, ?, ?)",
                           (ms(day) + at * 1000, cid, 0 if kind == 4 else 3, kind, rng.randint(2000, 60000), factor))
    return db


RULES = [Rule(k, n, u) for k in (STUDY, EVERY) for u, ns in ((MINUTES, (1, 6)), (REVIEWS, (1, 12, 40)), (NEW_CARDS, (1, 3))) for n in ns]


class RuleTests(unittest.TestCase):
    def test_a_daily_minimum_plants_each_day_that_reaches_it(self):
        p = tree_rule.plant(Rule(STUDY, 15, MINUTES), {0: 899, 1: 900, 2: 5000, 9: 60})
        self.assertEqual((p.days, p.count), ({1: 1, 2: 2}, 899))

    def test_every_n_carries_the_rest_over_and_plants_one_a_day_at_most(self):
        p = tree_rule.plant(Rule(EVERY, 500, REVIEWS), {5: 300, 4: 150, 3: 100, 2: 1700, 1: 100, 0: 60})
        # 550 on day 3 (50 over), 1750 on day 2: one tree, 250 over; then 350 and 410
        self.assertEqual(p.days, {3: 5, 2: 2})
        self.assertEqual((p.before, p.count), (350, 410))

    def test_what_was_left_as_today_began_whether_or_not_today_has_study(self):
        rule = Rule(EVERY, 100, REVIEWS)
        self.assertEqual(tree_rule.plant(rule, {1: 70})[1:], (70, 70))
        self.assertEqual(tree_rule.plant(rule, {1: 70, 0: 40}), ({0: 1}, 70, 10))
        self.assertEqual(tree_rule.plant(rule, {}), ({}, 0, 0))

    def test_a_config_edited_by_hand_is_still_a_rule(self):
        self.assertEqual(tree_rule.from_config({}), tree_rule.PLAIN)
        self.assertEqual(tree_rule.from_config({"plant_by": ["study"]}), tree_rule.PLAIN)
        self.assertEqual(tree_rule.from_config({"plant_by": "study", "plant_minimum": "x", "plant_minimum_unit": 3}), Rule(STUDY, 15, MINUTES))
        self.assertEqual(tree_rule.from_config({"plant_by": "every", "plant_every": 0}).amount, 1)
        self.assertEqual(tree_rule.from_config({"plant_by": "every", "plant_every": 1e12}).amount, 99999)
        self.assertEqual(tree_rule.from_config({"plant_by": "study", "plant_minimum": 5000}).amount, 720)  # (a day has only so many minutes)
        self.assertEqual(tree_rule.from_config({"plant_by": "every", "plant_every": None, "plant_every_unit": "new"}), Rule(EVERY, 50, NEW_CARDS))

    def test_short_days_are_missed_only_with_a_minimum_and_when_ticked(self):
        self.assertFalse(tree_rule.short_days_missed(QUARTER))
        self.assertTrue(tree_rule.short_days_missed(dict(QUARTER, plant_minimum_nature=True)))
        self.assertFalse(tree_rule.short_days_missed({"plant_by": "every", "plant_minimum_nature": True}))

    def test_a_minute_not_finished_is_not_said_to_be(self):
        self.assertEqual(Rule(STUDY, 15, MINUTES).shown(899), 14)


class ForestTests(unittest.TestCase):
    def rows(self, cards, days, amounts=None, **kw):
        """`cards` studied on `days` ({ago: cids}), each day worth `amounts` reviews (its cards, by default)."""
        first_last = {c: (min(ms(d) for d, cs in days.items() if c in cs), max(ms(d) for d, cs in days.items() if c in cs))
                      for c in {c for cs in days.values() for c in cs}}
        counts = amounts or {d: len(cs) for d, cs in days.items()}
        return study_log.Rows(cards, first_last, set(), set(days), sum(counts.values()), counts.get(0, 0),
                              day_reviews=counts, day_cards=days, amounts=counts, **kw)

    def grow(self, rule, *a, **kw):
        return fd.build_forest(self.rows(*a, **kw), CUTOFF, TODAY, rule=rule)

    def test_reviews_alone_plant_a_tree_each_day(self):
        # the vacation: cards learned long ago, only reviewed since the forest began again
        days = {d: [1, 2, 3] for d in range(5)}
        f = self.grow(Rule(STUDY, 3, REVIEWS), [card(c, s=400) for c in (1, 2, 3)], days)
        self.assertEqual([t["ago"] for t in f["trees"]], [4, 3, 2, 1, 0])
        self.assertEqual({t["n"] for t in f["trees"]}, {3})
        self.assertEqual(f["stats"]["cards"], 3)  # (each card once, however many trees hold it)
        self.assertEqual(f["stats"]["mature_cards"], 3)
        self.assertTrue(f["stats"]["planted_today"])

    def test_a_tree_never_grows_past_its_age_nor_its_cards(self):
        ages = {0: fd.SEEDLING, 1: fd.SAPLING, 3: fd.YOUNG, 20: fd.YOUNG, 21: fd.MATURE, 180: fd.OLD, 364: fd.OLD, 365: fd.ANCIENT}
        f = self.grow(Rule(STUDY, 1, REVIEWS), [card(1, s=2000)], {d: [1] for d in ages})
        self.assertEqual({t["ago"]: t["stage"] for t in f["trees"]}, ages)
        self.assertEqual(f["trees"][0]["strength"], 2000)  # (its tooltip says how long its cards last, whatever its age)
        f = self.grow(Rule(STUDY, 1, REVIEWS), [card(1, s=30)], {d: [1] for d in ages})
        self.assertEqual(f["trees"][0]["stage"], fd.MATURE)

    def test_a_crown_goes_by_the_days_before_it_and_never_changes(self):
        amounts = {9 - i: n for i, n in enumerate((10, 10, 10, 10, 10, 6, 13, 14, 10, 90))}
        days = {d: [1] for d in amounts}
        f = self.grow(Rule(STUDY, 1, REVIEWS), [card(1, s=9)], days, amounts)
        self.assertEqual([t["size"] for t in f["trees"]], [1, 1, 1, 1, 1, 0, 1, 2, 1, 2])
        amounts.pop(0), days.pop(0)
        g = self.grow(Rule(STUDY, 1, REVIEWS), [card(1, s=9)], days, amounts)
        self.assertEqual([t["size"] for t in g["trees"]], [t["size"] for t in f["trees"]][:-1])
        self.assertEqual({t["size"] for t in self.grow(Rule(EVERY, 5, REVIEWS), [card(1, s=9)], days, amounts)["trees"]}, {1})

    def test_every_n_holds_all_the_cards_since_the_last_tree(self):
        f = self.grow(Rule(EVERY, 4, REVIEWS), [card(c, s=9) for c in range(1, 6)], {5: [1, 2], 3: [2, 3], 1: [4, 5]})
        self.assertEqual([(t["ago"], t["from"], t["n"]) for t in f["trees"]], [(3, 5, 3)])

    def test_a_strike_leaves_the_cards_of_the_trees_still_standing(self):
        f = self.grow(Rule(STUDY, 1, REVIEWS), [card(1, s=40), card(2, s=40)], {9: [1, 2], 5: [1], 1: [1]})
        left = fd.rebuild(f, [t for t in f["trees"] if t["ago"] < 6])
        self.assertEqual((left["stats"]["cards"], left["stats"]["mature_cards"]), (1, 1))

    def test_the_deep_forest_counts_each_card_once_and_opens_from_its_first_day(self):
        f = self.grow(Rule(EVERY, 2, REVIEWS), [card(1, s=40), card(2, s=40)], {d: [1 + d % 2] for d in range(12)})
        m = fd.merge_old(f, limit=2)["merged"]
        self.assertEqual((m["cards"], m["from"], m["from_ago"]), (2, 11, 10))

    def test_a_leech_brings_one_crow_however_many_trees_hold_it(self):
        f = self.grow(Rule(STUDY, 1, REVIEWS), [card(1, s=4)], {d: [1] for d in range(6)}, leeches={1})
        self.assertEqual([t.get("leeches", 0) for t in f["trees"]], [1, 0, 0, 0, 0, 0])


class CountTests(unittest.TestCase):
    """The same trees, whoever counts them, on made-up collections."""

    def test_the_decks_tab_counts_the_forest_s_trees(self):
        for seed in range(4):
            db = made_up(seed)
            days = study_log.load_study_days(db, CUTOFF, skip=[7])
            for rule in RULES:
                for excluded, since_ago, suspended in (([], None, True), ([20], None, False), ([10, 30], 25, True), ([], 12, False)):
                    since = None if since_ago is None else study_log.day_start(study_log.day_date(since_ago, CUTOFF), CUTOFF)
                    rows = study_log.load_rows(db, CUTOFF, excluded=excluded, since=since, suspended=suspended, skip=[7], rule=rule)
                    f = fd.build_forest(rows, CUTOFF, TODAY, rule=rule)
                    growing = [d for d in (10, 20, 30) if d not in excluded]
                    planted = study_log.planted_days(days, rule, growing, since_ago)
                    with self.subTest(seed=seed, rule=rule, excluded=excluded, since=since_ago, suspended=suspended):
                        self.assertEqual(study_log.planted_trees(days, planted, growing, suspended), {t["ago"] for t in f["trees"]})
                        for did in growing:  # and each deck's own forest
                            own = study_log.load_rows(db, CUTOFF, [did], excluded=excluded, since=since, suspended=suspended, skip=[7], rule=rule)
                            trees = {t["ago"] for t in fd.build_forest(own, CUTOFF, TODAY, rule=rule, planted=f["planted"])["trees"]}
                            self.assertEqual(study_log.planted_trees(days, planted, [did], suspended), trees)

    def test_the_log_read_on_is_the_log_read_whole(self):
        for rule in (Rule(STUDY, 6, MINUTES), Rule(EVERY, 40, REVIEWS), Rule(STUDY, 2, NEW_CARDS)):
            db, log, rng = made_up(1), study_log.ReviewLog(), random.Random(5)
            for i in range(30):
                db.con.execute("insert into revlog values (?, ?, 3, 1, 1, 1, 9000, 2500)", (ms(0, 20) + i, rng.randint(1, 60)))
                if i % 7 == 6:  # an undo
                    db.con.execute("delete from revlog where id = (select max(id) from revlog)")
                on, whole = (study_log.load_rows(db, CUTOFF, rule=rule, log=x) for x in (log, None))
                self.assertEqual(on.amounts, whole.amounts)
                self.assertEqual({d: sorted(c) for d, c in on.day_cards.items()}, {d: sorted(c) for d, c in whole.day_cards.items()})

    def test_another_rule_and_back_is_the_same_forest(self):
        db, log = made_up(2), study_log.ReviewLog()
        def plain():
            return fd.build_forest(study_log.load_rows(db, CUTOFF, log=log), CUTOFF, TODAY)
        was = plain()
        fd.build_forest(study_log.load_rows(db, CUTOFF, log=log, rule=RULES[0]), CUTOFF, TODAY, rule=RULES[0])
        self.assertEqual(plain(), was)

    def test_today_alone_is_today_s_part_of_the_log(self):
        for seed in range(6):
            db = made_up(seed)
            for rule in RULES:
                for excluded in ([], [10]):
                    self.assertEqual(study_log.load_today_amount(db, CUTOFF, rule, excluded, [7]),
                                     study_log.load_day_amounts(db, CUTOFF, rule, excluded, [7]).get(0, 0), (seed, rule, excluded))


def study(days, minutes=20, cids=(1, 2), start=0):
    """These cards reviewed on each of `days`, `minutes` a day between them."""
    for d in days:
        for i, cid in enumerate(cids):
            mw.col.db.con.execute("insert into revlog (id, cid, ease, type, time) values (?, ?, 3, 1, ?)",
                                  (ms(d, 15) + start + i, cid, minutes * 60000 // len(cids)))
    payload.after_sync()


class InAnkiTests(unittest.TestCase):
    def test_only_reviews_since_a_new_start_grow_a_forest(self):
        old, back = [(1, 10, 300), (2, 20, 299)], {"ignore_before": study_log.day_date(6, CUTOFF).isoformat()}
        reset(old, back)
        study(range(1, 7))
        self.assertEqual(payload.payload()["trees"], [])  # (as it has been: nothing new learned)
        reset(old, dict(back, **QUARTER))
        study(range(1, 7))
        study([0], minutes=9)
        p = payload.payload()
        self.assertEqual([t["ago"] for t in p["trees"]], [6, 5, 4, 3, 2, 1])
        self.assertEqual((p["plantBy"], p["progress"]), ("study", "9 of 15 minutes today. 6 more to plant a tree."))
        self.assertTrue({"own", "opens", "mature"}.isdisjoint(p["trees"][0]))
        study([0], minutes=6, start=50)
        p = payload.payload()
        self.assertEqual((p["trees"][-1]["ago"], p["progress"]), (0, ""))

    def test_every_n_says_how_far_the_next_tree_is(self):
        reset([(1, 10, 30)], {"plant_by": "every", "plant_every": 5})
        study([4, 3, 2], cids=(1,))  # (with the day it was learned: 4)
        self.assertEqual(payload.payload()["progress"], "4 of 5 reviews towards the next tree.")
        study([0], cids=(1, 1, 1))  # (the tree comes, and what is past it counts towards the next)
        p = payload.payload()
        self.assertEqual((p["trees"][-1]["ago"], p["progress"], p["plantAmount"]), (0, "2 of 5 reviews towards the next tree.", "5 reviews"))

    def test_with_only_reviews_the_empty_forest_says_why_and_links_to_planting(self):
        old, back = [(1, 10, 300)], {"ignore_before": study_log.day_date(6, CUTOFF).isoformat()}
        reset(old, back)
        self.assertFalse(payload.payload()["onlyReviews"])  # (nothing studied yet)
        study(range(1, 7))
        p = payload.payload()
        self.assertEqual((p["onlyReviews"], p["journal"]), (True, "Only new cards plant trees right now."))
        reset(old, dict(back, **QUARTER))
        study(range(1, 7), minutes=2)
        self.assertFalse(payload.payload()["onlyReviews"])
        with mock.patch.object(addon.actions, "open_settings") as opened:
            for message in ("settings", "settings:planting"):
                addon.actions.on_js_message((False, None), f"{addon.state.MODULE}:{message}", addon.actions.DeckBrowser())
        self.assertNotEqual(opened.call_args_list[0], mock.call("plant_by"))
        self.assertEqual(opened.call_args_list[1], mock.call("plant_by"))

    def test_the_recap_counts_no_card_learned_before_the_start_date(self):
        reset([(1, 10, 300), (2, 10, 3)], dict(QUARTER, ignore_before=study_log.day_date(6, CUTOFF).isoformat()))
        study(range(6), cids=(1,))
        self.assertEqual(payload._forest(None, mw.addonManager.config)["new_days"], {3: 1})

    def test_a_deck_s_own_forest_has_the_days_all_the_study_reached_the_minimum(self):
        reset([(1, 10, 30), (2, 20, 30), (3, 20, 30)], dict(QUARTER, deck_forest_mode="own"))
        study([5], cids=(1, 2))
        study([4], cids=(2, 3))
        self.assertEqual([t["ago"] for t in payload.payload(10)["trees"]], [5])
        lit = payload.payload(10, highlight=True)["trees"]
        self.assertEqual([(t["ago"], t["dim"]) for t in lit], [(5, False), (4, True)])

    def test_a_click_opens_the_cards_of_the_tree_s_days(self):
        reset([(1, 10, 30)], QUARTER)
        study([9, 8, 5, 0])
        addon.actions.browse_day(5)
        addon.actions.browse_day(9, None, 5)
        addon.actions.browse_day(0)
        self.assertTrue(browser.searches[0].startswith("prop:rated=-5 -is:new"))
        self.assertTrue(browser.searches[1].startswith("(prop:rated=-9 OR prop:rated=-8 OR prop:rated=-5) "))  # (not the days between, under it)
        self.assertTrue(browser.searches[2].startswith("rated:1 "))
        mw.addonManager.config = {"plant_by": "every", "plant_every": 3}
        addon.actions.browse_day(9, None, 7)
        self.assertTrue(browser.searches[3].startswith("(prop:rated=-9 OR prop:rated=-8 OR prop:rated=-7) "))

    def test_the_message_comes_as_the_forest_has_today_s_tree(self):
        for cfg in (QUARTER, {"plant_by": "every", "plant_every": 7}, {"plant_by": "study", "plant_minimum": 3, "plant_minimum_unit": "reviews"}):
            with self.subTest(cfg=cfg):
                reset([(1, 10, 30), (2, 10, 30)], cfg)
                study([3], cids=(1, 2))
                for i in range(12):
                    study([0], minutes=4, cids=(1,), start=10 * i)
                    addon.planting.on_answer(None, types.SimpleNamespace(id=1, did=10, odid=0), 3)
                    planted = payload.payload()["stats"]["planted_today"]
                    self.assertEqual(len(tooltips), int(planted), i)
                self.assertTrue(planted)

    def test_short_days_are_missed_by_nature_only_when_ticked(self):
        def twenty_days_one_of_them_short(**config):
            reset([(1, 10, 30)], config)
            study([d for d in range(1, 21) if d != 8])
            study([8], minutes=2)
        twenty_days_one_of_them_short()
        streak = payload.payload()["stats"]["streak"]
        self.assertGreaterEqual(streak, 20)
        for ticked in (False, True):
            twenty_days_one_of_them_short(**dict(QUARTER, nature="merciless", plant_minimum_nature=ticked))
            p = payload.payload()
            self.assertEqual((len(p["craters"]), p["shortDays"]), (int(ticked), ticked))
            self.assertEqual([t["ago"] for t in p["trees"]], list(range(7, 0, -1)) if ticked else [d for d in range(20, 0, -1) if d != 8])
            self.assertEqual(p["stats"]["streak"], streak)  # (the streak counts any day with a review)
            self.assertEqual(bool((p["doom"] or {}).get("short")), ticked)

    def test_a_pond_of_short_days_says_so(self):
        reset([(1, 10, 30)], dict(QUARTER, plant_minimum_nature=True))
        study([29, 28, *range(1, 15)])
        study(range(15, 28), minutes=2)
        ponds = [t for t in payload.payload()["trees"] if t.get("gap")]
        self.assertEqual([(t["gap"], t["gap_short"]) for t in ponds], [(13, True)])

    def test_the_grass_never_grows_for_want_of_new_cards_that_plant_nothing(self):
        for cfg, grows in (({"nature": "wild"}, True), (dict(QUARTER, nature="wild"), False)):
            reset([(1, 10, 60)], cfg)
            mw.col.db.con.execute("insert into cards (id, nid, did, odid, type, queue, ivl, data, due) values (900, 900, 10, 0, 0, 0, 0, '{}', 1)")
            study(range(60), cids=(1,))
            self.assertEqual(payload.payload()["stagnation"] > 0, grows)

    def test_a_minimum_of_new_cards_grows_the_grass_from_the_last_one_learned(self):
        for learned, grows in ((60, True), (3, False)):  # (one new card is under the minimum: no tree, but no grass either)
            reset([(1, 10, 60), (2, 10, 60), (3, 10, learned)], {"nature": "wild", "plant_by": "study", "plant_minimum": 2, "plant_minimum_unit": "new"})
            mw.col.db.con.execute("insert into cards (id, nid, did, odid, type, queue, ivl, data, due) values (900, 900, 10, 0, 0, 0, 0, '{}', 1)")
            study(range(60), cids=(1,))
            p = payload.payload()
            self.assertEqual(([t["ago"] for t in p["trees"]], p["stagnation"] > 0), ([60], grows))

    def test_each_rule_s_animals_are_remembered_apart(self):
        reset([(1, 10, 40)])
        study(range(1, 40), cids=(1,))
        payload.payload()
        mw.addonManager.config = dict(QUARTER)
        self.assertEqual([v for v in payload.payload()["visitors"] if v.get("new")], [])
        self.assertEqual(sorted(addon.state.load_state()["animals"]), ["all", "study 15 minutes all"])


if __name__ == "__main__":
    unittest.main()
