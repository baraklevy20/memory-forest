"""What a panel is drawn from (payload.py), in a stand-in Anki."""

from __future__ import annotations

import os
import unittest
from unittest import mock

from fake_anki import Col, addon, hooks, mw, reset
from helpers import ms

payload = addon.payload

# French (10) and its subdeck (11) on days 5 and 3, German (20) on day 3; card 4 is French's,
# borrowed by the filtered deck (30)
CARDS = [(1, 10, 5), (2, 11, 5), (3, 20, 3), (4, 30, 3, 10)]


class PayloadTests(unittest.TestCase):
    def test_the_heatmap_takes_the_look_and_no_width_of_its_own(self):
        mood = {"special": "natural"}
        cal = payload._with_look({}, {"debug": True}, mood)
        self.assertIn("look", cal)
        self.assertNotIn("width", cal)  # (its days' own size: web/calendar/base.js DAY_K)
        self.assertEqual(cal["size"], {"width": "forest", "fill": "more"})
        cfg = {"calendar_width": "full", "calendar_fill": "bigger"}
        self.assertEqual(payload._with_look({}, cfg, mood)["size"], {"width": "full", "fill": "bigger"})
        self.assertIsNone(payload._with_look(None, {}, mood))

    def test_the_whole_collection_grows_one_tree_a_day(self):
        reset(CARDS)
        p = payload.payload()
        self.assertEqual([(t["ago"], t["n"]) for t in p["trees"]], [(5, 2), (3, 2)])
        self.assertEqual(p["stats"]["trees"], 2)
        self.assertFalse(p["testForest"])
        self.assertEqual(p["channel"], addon.state.MODULE)

    def test_a_decks_own_forest_holds_its_cards_and_its_subdecks(self):
        reset(CARDS)
        p = payload.payload(10)
        self.assertEqual([(t["ago"], t["n"]) for t in p["trees"]], [(5, 2), (3, 1)])  # card 4 is still French's
        self.assertEqual(p["deckName"], "French")
        self.assertFalse(p["highlight"])

    def test_highlighting_a_deck_lights_its_trees_in_the_main_forest(self):
        reset(CARDS)
        p = payload.payload(20, highlight=True)
        self.assertEqual([(t["ago"], t["dim"]) for t in p["trees"]], [(5, True), (3, False)])
        self.assertEqual(p["litCount"], 1)

    def test_the_calendar_holds_each_day_s_reviews_from_the_first_to_today(self):
        reset(CARDS)
        cal = payload.payload()["calendar"]
        self.assertEqual(cal["view"], "timeline")
        self.assertEqual(len(cal["days"]), 6)  # days 5 to 0 ago
        self.assertEqual([i for i, n in enumerate(cal["days"]) if n], [0, 2])  # 5 and 3 days ago
        self.assertEqual(cal["start"], addon.study_log.day_date(5, mw.col.sched.day_cutoff).isoformat())
        self.assertEqual(len(cal["due"]), payload.CALENDAR_DUE_DAYS)

    def test_with_a_start_date_the_calendar_still_has_the_record_before_it(self):
        reset(CARDS, {"ignore_before": "2026-09-16"})  # the forest from 3 days ago: the day 5 days ago is before it
        cal = payload.payload()["calendar"]
        self.assertEqual(cal["forestStart"], "2026-09-16")
        self.assertEqual(len(cal["days"]), 6)  # from day 5 ago, as without a start date
        self.assertEqual([i for i, n in enumerate(cal["days"]) if n], [0, 2])
        reset(CARDS, {"ignore_before": "2026-09-16", "calendar_record": False})  # a clean slate: from the start date only
        self.assertIsNone(payload.payload()["calendar"]["forestStart"])
        self.assertEqual(payload.payload()["calendar"]["hiddenBefore"], "2026-09-16")  # (its days before say why they're empty)
        self.assertEqual(len(payload.payload()["calendar"]["days"]), 4)
        reset(CARDS)
        self.assertIsNone(payload.payload()["calendar"]["forestStart"])

    def test_with_a_start_date_the_streak_is_still_your_real_one(self):
        days = [(1, 10, 2), (2, 10, 1), (3, 10, 0)]  # studied three days running, up to today
        reset(days, {"ignore_before": "2026-09-18"})  # the forest from yesterday
        p = payload.payload()
        self.assertEqual(p["stats"]["streak"], 3)  # the caption: the streak isn't broken by it
        self.assertEqual(payload._forest()["stats"]["streak"], 2)  # the forest's own, for its animals
        self.assertFalse(p["calendar"]["streakFromStart"])
        reset(days, {"ignore_before": "2026-09-18", "streak_from_start": True})  # counted from the start date too
        p = payload.payload()
        self.assertEqual(p["stats"]["streak"], 2)
        self.assertTrue(p["calendar"]["streakFromStart"])

    def test_the_streak_is_the_calendar_s_own(self):
        days = [(1, 10, 2), (2, 20, 1), (3, 10, 1), (4, 10, 0)]  # French three days running, German only yesterday
        reset(days)
        self.assertEqual(payload.payload(20, highlight=True)["stats"]["streak"], 1)  # under the main forest: German's calendar
        self.assertEqual(payload.payload(10, highlight=True)["stats"]["streak"], 3)
        reset(days, {"calendar_decks": False})  # no calendar: the main forest's own streak
        self.assertEqual(payload.payload(20, highlight=True)["stats"]["streak"], 3)
        reset(days, {"ignore_before": "2026-09-18", "calendar_record": False})  # the calendar from the start date only
        self.assertEqual(payload.payload()["stats"]["streak"], 2)
        reset(days, {"ignore_before": "2026-09-18", "calendar_record": False, "calendar_main": False})  # no calendar there
        self.assertEqual(payload.payload()["stats"]["streak"], 3)

    def test_a_day_with_nothing_due_never_breaks_the_streak(self):
        reset([(1, 10, 5), (2, 10, 4), (3, 10, 1)])  # each answered once, and due nowhere since (ivl 0)
        p = payload.payload()
        self.assertEqual(p["stats"]["streak"], 3)  # 2 and 3 days ago had nothing due: passed over
        self.assertEqual(p["calendar"]["free"], [[3, 2], [0, 0]])
        # card 2 due again the day after it was answered, and never since: those days were missed
        mw.col.db.con.execute("update revlog set ivl = 1 where cid = 2")
        addon.payload.forget_remembered()
        p = payload.payload()
        self.assertEqual(p["stats"]["streak"], 1)
        self.assertEqual(p["calendar"]["free"], [])

    def test_a_days_cards_since_deleted_are_counted_for_its_tooltip(self):
        reset([(1, 10, 5), (2, 10, 5), (3, 10, 3)])
        mw.col.db.con.execute("delete from cards where id = 2")  # its review stays in the log, as Anki keeps it
        addon.payload.forget_remembered()
        cal = payload.payload()["calendar"]
        self.assertEqual(cal["gone"], [[5, 1, 2]])  # 5 days ago: one of its two cards is gone
        self.assertEqual(cal["days"][0], 2)  # and still counted in that day's reviews
        self.assertEqual(payload.payload(10, highlight=True)["calendar"]["gone"], [])  # a deck holds no deleted cards

    def test_a_deck_screens_calendar_is_that_decks_own(self):
        reset(CARDS)
        cal = payload.payload(20, highlight=True)["calendar"]  # German: card 3, first studied 3 days ago
        self.assertEqual([i for i, n in enumerate(cal["days"]) if n], [0])
        self.assertEqual(cal["start"], addon.study_log.day_date(3, mw.col.sched.day_cutoff).isoformat())
        self.assertEqual(cal["animals"], [])  # the lit-up main forest's animals are not the deck's
        self.assertIsNotNone(payload.payload(10)["calendar"])  # beside a deck's own forest too

    def test_a_decks_heatmap_caches_are_kept_for_when_it_is_opened_again(self):
        reset(CARDS)
        payload.payload()  # (the deck list: the main forest and its caches)
        study_log = addon.study_log
        counts, free_days, answer_times, deck_days = (
            study_log.load_day_counts, study_log.load_free_days,
            study_log.load_day_answer_time, study_log.load_deck_days)
        whole, free, times, lit = [], [], [], []

        def count_counts(db, day_cutoff, dids, excluded=None, since=None, skip=None):
            if since is None:
                whole.append(tuple(dids or ()))
            return counts(db, day_cutoff, dids, excluded, since, skip)

        def count_free(*args, **kwargs):
            free.append(1)
            return free_days(*args, **kwargs)

        def count_times(*args, **kwargs):
            times.append(args[5] if len(args) > 5 else kwargs.get("since_ms", 0))
            return answer_times(*args, **kwargs)

        def count_lit(db, day_cutoff, dids, suspended=False, skip=None, first_last=None):
            lit.append(first_last is not None)
            return deck_days(db, day_cutoff, dids, suspended, skip, first_last=first_last)

        with mock.patch.object(study_log, "load_day_counts", count_counts), \
                mock.patch.object(study_log, "load_free_days", count_free), \
                mock.patch.object(study_log, "load_day_answer_time", count_times), \
                mock.patch.object(study_log, "load_deck_days", count_lit):
            first = payload.payload(10, highlight=True)
            payload.payload(20, highlight=True)
            self.assertEqual((len(whole), len(free), len(times), len(lit)), (2, 2, 2, 2))
            self.assertTrue(all(lit))  # (the lit days came from the main log's first answers)
            self.assertEqual(payload.payload(10, highlight=True)["litCount"], first["litCount"])
            payload.payload(20, highlight=True)
            self.assertEqual((len(whole), len(free), len(times), len(lit)), (2, 2, 2, 2))
            self.assertEqual(set(payload._answer_times), {(), (10, 11), (20,)})

    def test_a_review_after_another_deck_keeps_the_first_decks_past_heatmap_and_answer_times(self):
        reset(CARDS)
        payload.payload()
        payload.payload(10, highlight=True)
        payload.payload(20, highlight=True)
        study_log = addon.study_log
        counts, free_days, answer_times = (
            study_log.load_day_counts, study_log.load_free_days, study_log.load_day_answer_time)
        whole, free, times = [], [], []

        def count_counts(db, day_cutoff, dids, excluded=None, since=None, skip=None):
            if since is None:
                whole.append(tuple(dids or ()))
            return counts(db, day_cutoff, dids, excluded, since, skip)

        def count_free(*args, **kwargs):
            free.append(1)
            return free_days(*args, **kwargs)

        def count_times(*args, **kwargs):
            times.append(args[5] if len(args) > 5 else kwargs.get("since_ms", 0))
            return answer_times(*args, **kwargs)

        with mock.patch.object(study_log, "load_day_counts", count_counts), \
                mock.patch.object(study_log, "load_free_days", count_free), \
                mock.patch.object(study_log, "load_day_answer_time", count_times):
            mw.col.db.con.execute("insert into revlog (id, cid, ease, type, time) values (?, 3, 3, 1, 7000)",
                                  (ms(0, 15),))  # (German's card, reviewed today)
            p = payload.payload(10, highlight=True)  # (French again)
            self.assertEqual((p["calendar"]["days"][-1], p["calendar"]["time"][-1]), (0, 0))
            self.assertEqual(whole, [])  # (no full read of the log for its past days)
            self.assertEqual(free, [])  # (the free days stand until the cards change)
            self.assertEqual(len(times), 1)  # (only today's answer times read again)
            self.assertGreater(times[0], 0)
            self.assertEqual(set(payload._answer_times), {(), (10, 11), (20,)})

    def test_the_deck_list_gets_the_layout_and_a_deck_screen_keeps_them_stacked(self):
        reset(CARDS, {"layout": "beside", "layout_side": "left"})
        self.assertEqual(payload.payload()["layout"], {"forest": "left", "heatmap": "left", "first": "forest"})
        self.assertEqual(payload.payload(20, highlight=True)["layout"], {"forest": "below", "heatmap": "below", "first": "forest"})
        reset(CARDS, {"layout": "above", "layout_first": "heatmap"})
        self.assertEqual(payload.payload()["layout"], {"forest": "below", "heatmap": "above", "first": "heatmap"})
        self.assertEqual(payload.payload(10)["layout"], {"forest": "below", "heatmap": "below", "first": "heatmap"})  # (a deck screen keeps the order)
        reset(CARDS)
        self.assertEqual(payload.payload()["layout"], {"forest": "below", "heatmap": "below", "first": "forest"})

    def test_the_calendar_follows_its_settings(self):
        reset(CARDS, {"calendar": "by_year"})
        self.assertEqual(payload.payload()["calendar"]["view"], "by_year")
        reset(CARDS, {"calendar": "nonsense"})
        self.assertEqual(payload.payload()["calendar"]["view"], "timeline")
        reset(CARDS, {"calendar_main": False})
        self.assertIsNone(payload.payload()["calendar"])
        self.assertIsNotNone(payload.payload(20, highlight=True)["calendar"])
        reset(CARDS, {"calendar_decks": False})
        self.assertIsNone(payload.payload(20, highlight=True)["calendar"])
        self.assertIsNotNone(payload.payload()["calendar"])

    def test_a_day_marked_important_is_on_the_calendar_until_unmarked(self):
        reset(CARDS)
        self.assertEqual(payload.payload()["calendar"]["marks"], [])
        addon.marks.set_mark(mw.col, "2026-11-02")
        self.assertEqual(payload.payload()["calendar"]["marks"], [{"day": "2026-11-02", "icon": "pin", "name": ""}])
        addon.marks.set_mark(mw.col, "2026-11-02", "exam", "  Final\nexam  ")  # renamed, one line
        addon.marks.set_mark(mw.col, "2026-10-30", "rocket", "x" * 99)  # an icon it doesn't know: a pin
        self.assertEqual(payload.payload()["calendar"]["marks"], [
            {"day": "2026-10-30", "icon": "pin", "name": "x" * addon.marks.NAME_MAX},
            {"day": "2026-11-02", "icon": "exam", "name": "Final exam"}])
        addon.marks.unmark(mw.col, "2026-11-02")
        addon.marks.unmark(mw.col, "2026-10-30")
        self.assertEqual(payload.payload()["calendar"]["marks"], [])
        with self.assertRaises(ValueError):
            addon.marks.set_mark(mw.col, "not a day")
        # a hand edit, or an older version's bare dates
        mw.col.set_config(addon.marks.KEY, ["2026-11-03", 7, "nonsense", {"day": "2026-11-04", "icon": "trip", "name": "Rome"}])
        self.assertEqual(addon.marks.important_days(mw.col), [{"day": "2026-11-03", "icon": "pin", "name": ""},
                                                              {"day": "2026-11-04", "icon": "trip", "name": "Rome"}])

    def test_the_calendar_s_weeks_start_on_the_chosen_day_or_the_system_s(self):
        reset(CARDS, {"calendar_week_start": "sunday"})
        self.assertEqual(payload.payload()["calendar"]["weekStart"], 0)
        reset(CARDS, {"calendar_week_start": "saturday"})
        self.assertEqual(payload.payload()["calendar"]["weekStart"], 6)
        reset(CARDS, {"calendar_week_start": "nonsense"})  # the system's: here, with no Qt, Monday
        self.assertIn(payload.payload()["calendar"]["weekStart"], range(7))

    def test_the_test_forests_calendar_counts_as_many_days_as_its_streak(self):
        reset(CARDS, {"test_forest": True, "test_trees": 30, "debug": True})
        p = payload.payload()
        days = p["calendar"]["days"]
        streak = 0
        while streak < len(days) and days[-1 - streak]:
            streak += 1
        self.assertEqual(streak, p["stats"]["streak"])
        self.assertFalse(p["calendar"]["browse"])  # a made-up day has no cards to open

    def test_the_test_forest_draws_with_its_heatmap_switched_off(self):
        reset(CARDS, {"test_forest": True, "test_trees": 30, "debug": True, "calendar_main": False})
        p = payload.payload()
        self.assertIsNone(p["calendar"])
        self.assertIn("streak", p["stats"])

    def test_the_test_forests_days_have_a_made_up_time(self):
        # (so Reviews | Time, which hides with no time kept, can be tried on it)
        reset(CARDS, {"test_forest": True, "test_trees": 30, "debug": True})
        cal = payload.payload()["calendar"]
        self.assertEqual(len(cal["time"]), len(cal["days"]))
        for n, secs in zip(cal["days"], cal["time"]):
            self.assertEqual(secs > 0, n > 0)
            lo, hi = payload.TEST_SECS_PER_REVIEW
            if n:
                self.assertTrue(lo * n <= secs <= hi * n)
        self.assertEqual(payload.payload()["calendar"]["time"], cal["time"])  # (the same each time)

    def test_the_test_forest_shows_days_off_however_lately_they_were_chosen(self):
        reset(CARDS, {"test_forest": True, "test_trees": 30, "debug": True, "streak_week": 5, "streak_week_since": "2099-01-01"})
        p = payload.payload()
        off, days = p["calendar"]["daysOff"], p["calendar"]["days"]
        self.assertTrue(off)
        self.assertTrue(all(not days[-1 - ago] for ago in off))  # only missed days
        self.assertGreater(p["stats"]["streak"], 0)
        self.assertEqual(p["stats"]["streak_week"], 5)
        reset(CARDS, {"test_forest": True, "test_trees": 30, "debug": True})
        self.assertEqual(payload.payload()["calendar"]["daysOff"], [])  # every day: none

    def test_zooming_is_held_back_but_while_debugging(self):
        reset(CARDS, {"debug": False})
        self.assertEqual(payload.payload()["zoom"], payload.ZOOM_RELEASED)
        reset(CARDS, {"debug": True})
        self.assertTrue(payload.payload()["zoom"])
        reset(CARDS, {"debug": True, "debug_edition": "base"})  # the Debug tab pretending to be a release
        self.assertEqual(payload.payload()["zoom"], payload.ZOOM_RELEASED)

    def test_the_1_8_animals_wait_and_the_page_gets_nothing_of_them(self):
        # (held back for 1.8.0, milestones.ANIMALS_RELEASED: no field guide, no 1.8 data, 1.7's ten;
        # on while debugging as this copy itself, as zoom is)
        milestones = payload.milestones
        self.assertIs(milestones.ANIMALS_RELEASED, False)
        extra = ("moreVisitors", "allVisitors", "busyVisitors", "hiddenVisitors", "guide")
        for cfg in ({"debug": False}, {"debug": True, "debug_edition": "base"}, {"debug": True, "debug_edition": "plus"}):
            reset(CARDS, cfg)
            page = payload.payload()
            self.assertFalse([k for k in extra if k in page], cfg)
            self.assertFalse([v for v in page["visitors"] if v["key"] not in milestones._v17.NAMES], cfg)
        import release_notes
        v18 = next(v for v in release_notes.load() if v["version"] == "1.8.0")
        lines = [e if isinstance(e, str) else e["text"] for e in release_notes.items(v18)] + [v18.get("summary", "")]
        self.assertFalse([t for t in lines if "field guide" in t.lower() or "animal" in t.lower() or "cabin" in t.lower()])

    def test_zooming_waits_for_1_8_and_nothing_tells_of_it(self):
        # (held back for 1.8.0: off for everyone but while debugging, and no release note nor the
        # docs tell of it yet)
        import release_notes
        self.assertIs(payload.ZOOM_RELEASED, False)
        reset(CARDS, {"debug": False})
        self.assertIs(payload.payload()["zoom"], False)
        reset(CARDS, {"debug": True, "debug_edition": "plus"})
        self.assertIs(payload.payload()["zoom"], False)
        lines = [e if isinstance(e, str) else e["text"] for v in release_notes.load() for e in release_notes.items(v)]
        self.assertFalse([t for t in lines if "zoom" in t.lower()])
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for doc in ("README.md", os.path.join("docs", "ankiweb.html")):
            with open(os.path.join(here, doc), encoding="utf-8") as f:
                self.assertNotIn("Zoom into your forest", f.read(), doc)

    def test_a_left_out_deck_plants_nothing(self):
        reset(CARDS, {"excluded_decks": [10]})
        self.assertEqual([(t["ago"], t["n"]) for t in payload.payload()["trees"]], [(3, 1)])

    def test_the_test_forest_needs_debug_on(self):
        reset(CARDS, {"test_forest": True, "test_trees": 30, "debug": False})
        self.assertFalse(payload.payload()["testForest"])
        reset(CARDS, {"test_forest": True, "test_trees": 30, "debug": True})
        p = payload.payload()
        self.assertTrue(p["testForest"])
        self.assertEqual(p["stats"]["trees"], 30)

    def test_the_deep_forest_s_trees_are_kept_for_a_zoom_to_ask_for(self):
        reset(CARDS, {"test_forest": True, "test_trees": 1000, "debug": True})
        p = payload.payload()
        deep = payload.deep_trees("")
        self.assertEqual(len(p["trees"]) + len(deep), 1000)
        self.assertEqual(p["merged"]["count"], len(deep))
        self.assertGreater(deep[0]["ago"], deep[-1]["ago"])  # oldest first
        self.assertGreater(deep[-1]["ago"], p["trees"][0]["ago"])  # all older than the trees drawn
        self.assertFalse(set(payload.PAGE_LEAVES_OUT) & set(deep[0]))
        planted = dict(p["calendar"]["planted"])
        self.assertEqual(len(planted), 1000)
        self.assertEqual(planted[deep[0]["ago"]], deep[0]["n"])
        self.assertEqual(planted[p["trees"][-1]["ago"]], p["trees"][-1]["n"])
        self.assertEqual(payload.deep_trees("12345"), [])  # a forest never sent: nothing

    def test_the_forest_is_built_once_until_the_study_data_changes(self):
        reset(CARDS)
        first = payload._forest()
        self.assertIs(payload._forest(), first)
        mw.col.mod += 1  # the collection changed, but not what the forest grows from (a deck picked, say)
        self.assertIs(payload._forest(), first)
        mw.col.db.con.execute("insert into revlog (id, cid, ease, type) values (?, 1, 3, 1)", (ms(0, 15),))  # a review
        second = payload._forest()
        self.assertIsNot(second, first)
        mw.col.db.con.execute("update cards set mod = 5 where id = 1")  # a card suspended or moved
        self.assertIsNot(payload._forest(), second)

    def test_a_redraw_after_one_review_reads_no_whole_log(self):
        # (a review session adds a few rows to a log of hundreds of thousands: what it changes is
        # read by the newest review or today, never the whole log again)
        reset(CARDS)
        payload.payload()
        whole, real = [], mw.col.db.all

        def spy(sql, *args):
            if "revlog" in sql and "id >" not in sql:  # (a read not bounded by the newest review or today)
                whole.append(sql)
            return real(sql, *args)
        mw.col.db.all = spy
        mw.col.db.con.execute("insert into revlog (id, cid, ease, type, time) values (?, 1, 3, 1, 7000)", (ms(0, 15),))
        p = payload.payload()
        self.assertEqual(whole, [])
        self.assertEqual(p["stats"]["today_reviews"], 1)
        self.assertEqual((p["calendar"]["days"][-1], p["calendar"]["time"][-1]), (1, 7))  # (and still counted)

    def test_the_deck_list_keeps_the_last_deck_s_forest(self):
        reset(CARDS)
        deck = payload._forest(10)
        payload._forest()  # back on the deck list: the whole collection's is built beside it
        self.assertIn(10, payload._logs)
        self.assertIs(payload._forest(10), deck)  # and the deck opened again reads nothing afresh
        payload._forest(20)  # another deck: only the latest deck's is kept
        self.assertEqual(set(payload._forest_cache), {None, 20})
        self.assertEqual(set(payload._logs), {None, 20})

    def test_a_collection_put_in_place_of_the_last_is_read_afresh(self):
        reset(CARDS)
        mw.col.path = "/profile/collection.anki2"
        self.assertEqual(len(payload._forest()["trees"]), 2)
        # a backup restored (or a .colpkg imported): the same path, and a review older than
        # any the review log has read, which reading on from where it stopped never sees
        mw.col = Col()
        mw.col.path = "/profile/collection.anki2"
        for cid, did, days in CARDS[:3] + [(9, 10, 7)]:
            mw.col.db.con.execute("insert into cards (id, nid, did, odid, type, queue, ivl, data, due) values (?, ?, ?, 0, 2, 2, 30, '{}', ?)",
                                  (cid, cid, did, mw.col.sched.today + 30))
            mw.col.db.con.execute("insert into revlog (id, cid, ease, type) values (?, ?, 3, 0)", (ms(days), cid))
            mw.col.db.con.execute("insert into notes (id, tags) values (?, '')", (cid,))
        self.assertIn(payload.collection_loaded, list(hooks.collection_did_load))
        for hook in hooks.collection_did_load:
            hook(mw.col)
        self.assertEqual([t["ago"] for t in payload._forest()["trees"]], [7, 5, 3])

    def test_a_tree_turned_ancient_is_no_news_once_a_start_date_leaves_it_out(self):
        reset([(1, 10, 500), (2, 10, 0)])
        payload.payload()  # the first look: nothing ancient yet
        mw.col.db.con.execute("update cards set ivl = 400, mod = 5 where id = 1")  # the old tree turns ancient today
        self.assertIn("ancient", payload.payload()["journal"])
        mw.addonManager.config["ignore_before"] = "2026-09-19"  # the forest starts today
        p = payload.payload()
        self.assertEqual(p["stats"]["trees"], 1)
        self.assertNotIn("ancient", p["journal"])
        self.assertNotIn("new_ancient", p["events"])

    def test_unticking_a_start_date_announces_no_long_ancient_tree(self):
        reset([(1, 10, 500), (2, 10, 0)], {"ignore_before": "2026-09-01"})
        mw.col.db.con.execute("update cards set ivl = 400 where id = 1")  # ancient for months
        payload.payload()  # the first look, at the forest begun on 1 Sep: the old tree isn't in it
        with mock.patch.object(addon.state, "_settings_open", True):  # unticked in the dialog's preview
            mw.addonManager.config.pop("ignore_before")
            self.assertNotIn("ancient", payload.payload()["journal"])
        p = payload.payload()  # and saved
        self.assertNotIn("ancient", p["journal"])
        self.assertNotIn("new_ancient", p["events"])

    def test_kept_trees_from_before_the_start_date_bring_no_ponds_of_their_own(self):
        cards = [(1, 10, 40), (2, 10, 30), (3, 10, 5), (4, 10, 0)]  # away 9 days, then 24
        reset(cards)
        self.assertEqual([(t["ago"], t.get("gap")) for t in payload.payload()["trees"] if t.get("gap")], [(30, 33)])  # (one spell away: one pond)
        reset(cards, {"ignore_before": "2026-09-09", "keep_earlier_trees": True})  # 10 days ago
        p = payload.payload()
        self.assertEqual(p["stats"]["trees"], 4)  # every tree stays
        self.assertEqual(p["stats"]["ponds"], 0)  # the break before it is none, the one over it only 5 days
        self.assertEqual(p["calendar"]["ponds"], [])
        self.assertIsNone(p["calendar"]["forestStart"])  # nothing before it is dimmed: it has trees
        self.assertEqual(p["calendar"]["countsFrom"], "2026-09-09")
        self.assertEqual(len(p["calendar"]["days"]), 41)  # the heatmap from the first tree
        reset(cards, {"ignore_before": "2026-09-01", "keep_earlier_trees": True})  # 18 days ago: 13 days away from it
        p = payload.payload()
        self.assertEqual([t["ago"] for t in p["trees"] if t.get("gap")], [5])
        self.assertEqual(p["trees"][2]["gap"], 13)
        reset(cards, {"ignore_before": "", "keep_earlier_trees": True})  # without a start date it changes nothing
        self.assertEqual(payload.payload()["stats"]["ponds"], 1)

    def test_kept_trees_keep_their_animals(self):
        cards = [(i, 10, 120 - i) for i in range(1, 61)] + [(100, 10, 0)]  # 60 trees long ago, and today's
        reset(cards)
        self.assertIn("rabbit", [v["key"] for v in payload.payload()["visitors"]])
        reset(cards, {"ignore_before": "2026-09-01", "keep_earlier_trees": True})
        p = payload.payload()
        self.assertEqual(p["stats"]["trees"], 61)
        self.assertIn("rabbit", [v["key"] for v in p["visitors"]])  # the kept trees bring their animals with them

    @mock.patch.object(addon.milestones, "ANIMALS_RELEASED", True)  # (the 1.8 animals: held back)
    def test_with_a_start_date_the_heatmap_s_animals_come_on_the_forest_s_own_days(self):
        # a 40-day streak long ago, then the start date 50 days ago and a 32-day streak since
        days = list(range(160, 120, -1)) + list(range(31, -1, -1))
        reset([(i, 10, d) for i, d in enumerate(days, 1)], {"ignore_before": "2026-07-31"})
        cal = payload.payload()["calendar"]
        self.assertEqual(cal["forestStart"], "2026-07-31")  # the record before it shown
        came = {a["key"]: a["ago"] for a in cal["animals"]}
        self.assertEqual(came["deer"], 2)  # the 30th day since, not the old streak's
        self.assertEqual(came["butterflies"], 22)  # (and the tenth tree since)

    def test_keeping_the_trees_after_1_5_0_announces_no_animal(self):
        cards = [(i, 10, 120 - i) for i in range(1, 61)] + [(100, 10, 0)]  # 60 trees long ago, and today's
        reset(cards, {"ignore_before": "2026-09-01", "keep_earlier_trees": True})
        state = addon.state.load_state()
        addon.state.save_state(dict(state, animals={"from 2026-09-01 all": {}}))  # 1.5.0's, from the start date's one tree
        p = payload.payload()
        self.assertIn("rabbit", [v["key"] for v in p["visitors"]])
        self.assertFalse([v["key"] for v in p["visitors"] if v.get("new")])  # each had come long ago, not today
        self.assertNotIn("rabbit", p["journal"].lower())

    def test_the_first_week_s_glow_is_the_forest_s_own(self):
        def glows(p):
            return p["anniversaries"] == [len(p["trees"]) - 1]

        reset([(i, 10, 90 - i) for i in range(91)] + [(500, 20, 2), (501, 20, 0)])  # German begun this week
        self.assertTrue(glows(payload.payload(20)))  # its own forest is in its first week
        self.assertFalse(glows(payload.payload(20, highlight=True)))  # the main forest, German lit, is not
        reset([(i, 10, 60 - i) for i in range(61) if 60 - i != 3], {"nature": "merciless"})  # an asteroid 3 days ago
        self.assertFalse(glows(payload.payload()))
        reset([(1, 10, 2), (2, 10, 0)])  # a forest begun this week
        self.assertTrue(glows(payload.payload()))

    def test_a_hand_edited_width_stays_in_range(self):
        reset(CARDS, {"max_width": "wide"})
        self.assertEqual(payload.payload()["maxWidth"], addon.state.MAX_WIDTH_DEFAULT)
        reset(CARDS, {"max_width": 99999})
        self.assertEqual(payload.payload()["maxWidth"], addon.state.MAX_WIDTH_MAX)

    def test_no_city_means_no_live_weather(self):
        reset(CARDS, {"city": "", "weather": "auto"})
        self.assertEqual(addon.live_weather.for_config({"city": "", "weather": "auto"}), (None, None, ""))
        self.assertEqual(payload.payload()["weatherError"], "")


    def test_leeches_bring_crows_to_their_own_tree(self):
        reset([(1, 10, 30), (2, 10, 30), (3, 10, 20)], {"nature": "wild"}, leeches={2})
        mw.col.db.con.execute("insert into revlog (id, cid, ease, type) values (?, 2, 1, 1)", (ms(1),))  # studied lately
        trees = {t["ago"]: t for t in payload.payload()["trees"]}
        self.assertEqual((trees[30].get("leeches"), trees[20].get("leeches")), (1, None))

    def test_an_old_leech_brings_no_crow(self):
        reset([(1, 10, 90)], leeches={1})  # last studied three months ago: an abandoned deck
        self.assertIsNone(payload.payload()["trees"][0].get("leeches"))

    def test_the_cards_each_tree_knows_well_stay_on_this_side(self):
        reset(CARDS)
        self.assertTrue(all("mature" not in t for t in payload.payload()["trees"]))  # only for the animals' milestones


if __name__ == "__main__":
    unittest.main()
