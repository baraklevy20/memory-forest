"""What is read from the collection: deck filters, suspended cards, the start date, and
the searches behind a tree."""

from __future__ import annotations

import datetime as dt
import json
import unittest

from helpers import CUTOFF, DAY, TODAY, card, ms, rows

import forest_data as fd
import study_log
import tree_rule


class DeckFilterTests(unittest.TestCase):
    def test_deck_forest_only_counts_that_decks_cards_and_reviews(self):
        import sqlite3
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        con.executescript("""
            create table cards (id integer, nid integer, did integer, odid integer, type integer, queue integer, ivl integer, data text, due integer);
            create table revlog (id integer, cid integer, ease integer, type integer, time integer default 0, ivl integer default 1, lastIvl integer default 0, factor integer default 2500);
            create table notes (id integer, tags text);
        """)
        # cid, current deck, home deck (odid != 0 means a filtered deck borrowed it), day
        for cid, did, odid, days in ((1, 10, 0, 5), (2, 10, 0, 5), (3, 20, 0, 3), (4, 99, 10, 5)):
            con.execute("insert into cards values (?, ?, ?, ?, 2, 2, ?, '{}', 0)", (cid, cid, did, odid, 5 if cid == 3 else 30))
            con.execute("insert into notes values (?, ?)", (cid, " leech " if cid == 3 else ""))
            con.execute("insert into revlog (id, cid, ease, type) values (?, ?, 3, 0)", (ms(days), cid))

        class DB:
            def all(self, q, *a): return con.execute(q, a).fetchall()
            def scalar(self, q, *a): return con.execute(q, a).fetchone()[0]

        whole = fd.build_forest(study_log.load_rows(DB(), CUTOFF), CUTOFF, TODAY)
        deck = fd.build_forest(study_log.load_rows(DB(), CUTOFF, [10]), CUTOFF, TODAY)
        self.assertEqual([t["n"] for t in whole["trees"]], [3, 1])
        # the card a filtered deck borrowed still belongs to its home deck's forest
        self.assertEqual([(t["ago"], t["n"]) for t in deck["trees"]], [(5, 3)])
        self.assertEqual(deck["stats"]["reviews"], 3)
        self.assertEqual(study_log.load_deck_days(DB(), CUTOFF, [10]), {5})
        # the leech (card 3, in deck 20) brings a crow to its own day's tree, and not to deck 10's forest
        self.assertEqual([(t["ago"], t.get("leeches", 0)) for t in whole["trees"]], [(5, 0), (3, 1)])
        self.assertFalse(any(t.get("leeches") for t in deck["trees"]))


class SuspendedTests(unittest.TestCase):
    """Suspended cards keep their trees, frozen as they were: size and stage, but no
    struggling and no recall."""

    @staticmethod
    def suspended(cid, ctype=2, s=60):
        return (cid, ctype, -1, 30, json.dumps({"s": s}))

    def test_a_tree_of_suspended_cards_stands_as_it_was(self):
        # suspended while relearning: it would otherwise yellow the tree for good
        cards = [self.suspended(1, ctype=3), self.suspended(2), self.suspended(3)]
        fl = {i: (ms(40), ms(30)) for i in (1, 2, 3)}
        tree = fd.build_forest(rows(cards, fl, lapses={2}), CUTOFF, TODAY)["trees"][0]
        self.assertEqual((tree["n"], tree["stage"], tree["health"], tree["struggling"]), (3, fd.MATURE, 0, 0))
        self.assertEqual(tree["suspended"], 3)
        self.assertFalse(tree["measured"])

    def test_health_and_recall_only_weigh_the_cards_still_studied(self):
        active = [card(i, s=60) for i in range(1, 5)]
        cards = active + [self.suspended(i) for i in range(5, 21)]
        fl = {i: (ms(40), ms(2)) for i in range(1, 21)}
        tree = fd.build_forest(rows(cards, fl, lapses={1, 2}), CUTOFF, TODAY)["trees"][0]
        # 2 of the 4 studied cards lapsed: half, not a tenth of all 20
        self.assertEqual((tree["n"], tree["suspended"], tree["health"]), (20, 16, 3))
        self.assertTrue(tree["measured"])

    def test_the_loader_only_brings_them_when_asked(self):
        import sqlite3
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        con.executescript("""
            create table cards (id integer, nid integer, did integer, odid integer, type integer, queue integer, ivl integer, data text, due integer);
            create table revlog (id integer, cid integer, ease integer, type integer, time integer default 0, ivl integer default 1, lastIvl integer default 0, factor integer default 2500);
            create table notes (id integer, tags text);
        """)
        for cid, queue in ((1, 2), (2, -1)):
            con.execute("insert into cards values (?, ?, 10, 0, 2, ?, 30, '{}', 0)", (cid, cid, queue))
            con.execute("insert into revlog (id, cid, ease, type) values (?, ?, 3, 0)", (ms(5), cid))

        class DB:
            def all(self, q, *a): return con.execute(q, a).fetchall()
            def scalar(self, q, *a): return con.execute(q, a).fetchone()[0]
        self.assertEqual([c[0] for c in study_log.load_rows(DB(), CUTOFF).cards], [1])
        self.assertEqual(sorted(c[0] for c in study_log.load_rows(DB(), CUTOFF, suspended=True).cards), [1, 2])
        con.execute("update cards set queue = -1")
        self.assertEqual(study_log.load_deck_days(DB(), CUTOFF, [10]), set())
        self.assertEqual(study_log.load_deck_days(DB(), CUTOFF, [10], suspended=True), {5})


class HistoryFilterTests(unittest.TestCase):
    """The History tab: decks left out of the forest, and a day it starts from."""

    def setUp(self):
        import sqlite3
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        con.executescript("""
            create table cards (id integer, nid integer, did integer, odid integer, type integer, queue integer, ivl integer, data text, due integer);
            create table revlog (id integer, cid integer, ease integer, type integer, time integer default 0, ivl integer default 1, lastIvl integer default 0, factor integer default 2500);
            create table notes (id integer, tags text);
        """)
        # cid, current deck, home deck, the days it was reviewed on (first one first)
        for cid, did, odid, days in ((1, 10, 0, (9, 2)), (2, 20, 0, (5,)), (3, 99, 20, (5,)), (4, 10, 0, (3, 1))):
            con.execute("insert into cards values (?, ?, ?, ?, 2, 2, 30, '{}', 0)", (cid, cid, did, odid))
            con.execute("insert into notes values (?, '')", (cid,))
            for d in days:
                con.execute("insert into revlog (id, cid, ease, type) values (?, ?, 3, 0)", (ms(d), cid))
        # a deleted card's review: no card left to say which deck it was in
        con.execute("insert into revlog (id, cid, ease, type) values (?, 7, 3, 0)", (ms(4),))

        class DB:
            def all(self, q, *a): return con.execute(q, a).fetchall()
            def scalar(self, q, *a): return con.execute(q, a).fetchone()[0]
        self.db = DB()

    def test_a_left_out_deck_plants_nothing_and_its_reviews_dont_count(self):
        rows = study_log.load_rows(self.db, CUTOFF, excluded=[20])
        # card 3 sits in a filtered deck, but its home is deck 20, so it goes too
        self.assertEqual(sorted(c[0] for c in rows.cards), [1, 4])
        self.assertNotIn(5, rows.review_days)
        # the deleted card's review stays: 4 reviews of decks 10, and that one
        self.assertEqual(rows.total_reviews, 5)
        self.assertIn(4, rows.review_days)

    def test_new_cards_left_only_in_the_decks_that_count(self):
        self.assertFalse(study_log.has_new_cards(self.db))  # every card studied
        # a new card borrowed by a filtered deck, its home deck 20
        self.db.all("insert into cards values (50, 50, 99, 20, 0, 0, 0, '{}', 1)")
        self.assertTrue(study_log.has_new_cards(self.db))
        self.assertFalse(study_log.has_new_cards(self.db, excluded=[20]))
        self.assertFalse(study_log.has_new_cards(self.db, skip=[50]))
        self.db.all("update cards set queue = -1 where id = 50")  # suspended: not to learn
        self.assertFalse(study_log.has_new_cards(self.db))
        self.db.all("update cards set queue = -2 where id = 50")  # buried: back tomorrow
        self.assertTrue(study_log.has_new_cards(self.db))

    def test_the_review_log_kept_between_reads_adds_up_as_reading_it_whole(self):
        log = study_log.ReviewLog()
        same = lambda **kw: self.assertEqual(  # noqa: E731
            vars(study_log.load_rows(self.db, CUTOFF, log=log, **kw)), vars(study_log.load_rows(self.db, CUTOFF, **kw)))
        same(excluded=[20], since=ms(8) // 1000)
        # reviews come in: a new card's, one of a left-out deck's, and a manual reschedule
        for rid, cid, ease, rtype in ((ms(0, 9), 4, 3, 1), (ms(0, 10), 2, 3, 1), (ms(0, 11), 1, 0, 4), (ms(0, 12), 8, 3, 0)):
            self.db.all("insert into revlog (id, cid, ease, type) values (?, ?, ?, ?)", rid, cid, ease, rtype)
        same(excluded=[20], since=ms(8) // 1000)
        self.assertEqual(log.newest, ms(0, 12))
        # an undo takes the newest review away: read whole again
        self.db.all("delete from revlog where id = ?", ms(0, 12))
        same(excluded=[20], since=ms(8) // 1000)
        # an undo, then another answer before the next read: the newest is newer, but the one
        # read last is gone, so the log is read whole again rather than counting it twice
        self.db.all("insert into revlog (id, cid, ease, type) values (?, 4, 3, 1)", ms(0, 13))
        same(excluded=[20], since=ms(8) // 1000)
        self.db.all("delete from revlog where id = ?", ms(0, 13))
        self.db.all("insert into revlog (id, cid, ease, type) values (?, 4, 3, 1)", ms(0, 14))
        same(excluded=[20], since=ms(8) // 1000)
        # another choice of decks: read whole again
        same(dids=[10])

    def test_nothing_before_the_start_date_counts(self):
        rows = study_log.load_rows(self.db, CUTOFF, since=ms(4, hour=4) // 1000)
        # card 1 was first studied 9 days ago, so its tree would stand before the forest
        self.assertEqual(sorted(c[0] for c in rows.cards), [4])
        # ... but a review of it since then still counts as a day of study
        self.assertEqual(rows.review_days, {1, 2, 3, 4})
        self.assertEqual(rows.total_reviews, 4)
        # the cards that remain are dated by their whole history, not from the start date
        tree = fd.build_forest(rows, CUTOFF, TODAY)["trees"]
        self.assertEqual([t["ago"] for t in tree], [3])

    def test_the_start_date_begins_at_the_rollover_hour(self):
        today = study_log.day_date(0, CUTOFF)
        self.assertEqual(study_log.day_start(today, CUTOFF), CUTOFF - DAY)
        self.assertEqual(study_log.day_start(today - dt.timedelta(days=3), CUTOFF), CUTOFF - 4 * DAY)


class TreeCountTests(unittest.TestCase):
    """The History tab's tree counts: one query, then the same trees the forest would grow
    for any choice of decks, start date and suspended cards."""

    def setUp(self):
        import sqlite3
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        con.executescript("""
            create table cards (id integer, nid integer, did integer, odid integer, type integer, queue integer, ivl integer, data text, due integer);
            create table revlog (id integer, cid integer, ease integer, type integer, time integer default 0, ivl integer default 1, lastIvl integer default 0, factor integer default 2500);
            create table notes (id integer, tags text);
        """)
        # cid, current deck, home deck, type, queue (-1 suspended), the days it was reviewed on
        for cid, did, odid, ctype, queue, days in (
                (1, 10, 0, 2, 2, (9, 2)), (2, 20, 0, 2, 2, (5,)), (3, 99, 20, 2, 2, (6,)),
                (4, 10, 0, 2, -1, (3, 1)), (5, 10, 0, 2, 2, (3,)), (6, 20, 0, 2, -1, (7,)),
                (7, 10, 0, 0, 0, ()), (8, 30, 0, 2, 2, (8,)), (9, 30, 0, 2, 2, (4,))):
            con.execute("insert into cards values (?, ?, ?, ?, ?, ?, 30, '{}', 0)", (cid, cid, did, odid, ctype, queue))
            con.execute("insert into notes values (?, '')", (cid,))
            for d in days:
                con.execute("insert into revlog (id, cid, ease, type) values (?, ?, 3, 0)", (ms(d), cid))
        # a reschedule is not study, so it never dates a card
        con.execute("insert into revlog (id, cid, ease, type) values (?, 5, 0, 4)", (ms(12),))

        class DB:
            def all(self, q, *a): return con.execute(q, a).fetchall()
            def scalar(self, q, *a): return con.execute(q, a).fetchone()[0]
        self.db = DB()

    def test_the_counts_match_the_forest(self):
        days = study_log.load_tree_days(self.db, CUTOFF, skip=[9])
        # card 3 counts for its home deck, 20, not the filtered deck it sits in; 9 is skipped
        self.assertEqual(days, {10: {9: True, 3: True}, 20: {5: True, 6: True, 7: False}, 30: {8: True}})
        for excluded in ([], [20], [10, 30]):
            for since_ago in (None, 6):
                for suspended in (False, True):
                    since = study_log.day_start(study_log.day_date(since_ago, CUTOFF), CUTOFF) if since_ago is not None else None
                    rows = study_log.load_rows(self.db, CUTOFF, excluded=excluded, since=since, suspended=suspended, skip=[9])
                    forest = {t["ago"] for t in fd.build_forest(rows, CUTOFF, TODAY)["trees"]}
                    counted = [d for d in (10, 20, 30) if d not in excluded]
                    with self.subTest(excluded=excluded, since=since_ago, suspended=suspended):
                        self.assertEqual(study_log.tree_days(days, counted, since_ago, suspended), forest)


class SearchTests(unittest.TestCase):
    """What clicking a tree asks Anki for. When the forest skips suspended cards the
    search must too, or the tooltip's count and the browser's list disagree."""

    def test_one_day_is_the_difference_of_two_introduced_terms(self):
        self.assertEqual(study_log.day_search(5), ["introduced:6", "-is:suspended", "-introduced:5"])

    def test_today_needs_no_lower_bound(self):
        self.assertEqual(study_log.day_search(0), ["introduced:1", "-is:suspended"])

    def test_a_range_spans_from_the_oldest_day_to_the_newest(self):
        terms = study_log.day_search(1200, 420)
        self.assertEqual(terms, ["introduced:1201", "-is:suspended", "-introduced:420"])

    def test_a_one_day_range_is_the_same_as_that_day(self):
        self.assertEqual(study_log.day_search(30, 30), study_log.day_search(30))

    def test_a_forest_that_keeps_suspended_cards_finds_them_too(self):
        self.assertEqual(study_log.day_search(5, suspended=True), ["introduced:6", "-introduced:5"])


class FreeDayTests(unittest.TestCase):
    """The days with nothing due, rebuilt from the review log (study_log.load_free_days)."""

    def free(self, reviews, queue=2, card=True, others=()):
        """One card's `reviews` - (days ago, ivl[, hour answered]) - and the free days that leaves
        (with a second card, new and suspended, answered on the `others` days)."""
        import sqlite3
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        con.executescript("""
            create table cards (id integer, nid integer, did integer, odid integer, type integer, queue integer, ivl integer, data text,
                                due integer, odue integer);
            create table revlog (id integer, cid integer, ease integer, type integer, ivl integer, lastIvl integer, factor integer default 2500);
        """)
        if card:
            con.execute("insert into cards values (1, 1, 10, 0, 2, ?, 30, '{}', 0, 0)", (queue,))
        for days, ivl, *hour in reviews:
            con.execute("insert into revlog (id, cid, ease, type, ivl, lastIvl) values (?, 1, 3, 1, ?, 0)", (ms(days, *hour), ivl))
        if others:
            con.execute("insert into cards values (2, 2, 10, 0, 0, -1, 0, '{}', 0, 0)")
        for days in others:
            con.execute("insert into revlog (id, cid, ease, type, ivl, lastIvl) values (?, 2, 3, 1, 0, 0)", (ms(days),))

        class DB:
            def all(self, q, *a): return con.execute(q, a).fetchall()
        return study_log.load_free_days(DB(), CUTOFF, None)

    def test_a_card_is_due_from_its_interval_s_end_to_its_next_review(self):
        # answered 10 days ago (due again 8 days ago, answered late 6 days ago), then due in a month
        self.assertEqual(self.free([(10, 2), (6, 30)]), [[9, 9], [5, 0]])

    def test_answered_on_time_nothing_was_due_between(self):
        # due again 6 days ago, the day it was answered; then due today
        self.assertEqual(self.free([(10, 4), (6, 6)]), [[9, 7], [5, 1]])  # (today it is due)

    def test_a_card_suspended_buried_or_reset_since_is_due_until_the_next_day_studied(self):
        overdue = [(10, 2)]  # due 8 days ago, never answered again
        self.assertEqual(self.free(overdue), [[9, 9]])
        for queue in (-1, -2, -3, 0):  # (suspending it today never turns the days missed into free ones)
            self.assertEqual(self.free(overdue, queue=queue), [[9, 9]])
            # another card studied 3 days ago: due until then, as a deleted card is, free after
            self.assertEqual(self.free(overdue, queue=queue, others=[3]), [[9, 9], [2, 0]])

    def test_a_deleted_card_is_due_until_the_next_day_studied(self):
        # due 8 days ago, deleted some day after: due on to today with nothing studied since
        self.assertEqual(self.free([(10, 2)], card=False), [[9, 9]])
        # another card studied 3 days ago: the deleted one is due until then, free after
        self.assertEqual(self.free([(10, 2)], card=False, others=[3]), [[9, 9], [2, 0]])
        # studied on its due day: nothing more of it
        self.assertEqual(self.free([(10, 2)], card=False, others=[8]), [[9, 9], [7, 0]])

    def test_a_reset_to_new_is_due_nowhere(self):
        self.assertEqual(self.free([(10, 0)]), [[9, 0]])

    def test_a_learning_step_is_due_by_the_clock(self):
        # a 36-hour step (ivl in seconds) answered at 20:00 falls due two days on, at 08:00: answered
        # that day, nothing was due the day between (dating the step by whole days would say it was)
        self.assertEqual(self.free([(10, -36 * 3600, 20), (8, 30)]), [[9, 9], [7, 0]])
        # a 10-minute step at noon is due the same day, and never answered again: due on to today
        self.assertEqual(self.free([(10, -600)], queue=1), [])


class SurpriseDayTests(unittest.TestCase):
    """The days the 1.8 surprises go by (study_log.load_surprise_days)."""

    def surprises(self, reviews, today=False):
        """`reviews`: (days ago, hour, ease, ivl) on card 1, due again ivl days on"""
        import sqlite3
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        con.executescript("""
            create table cards (id integer, nid integer, did integer, odid integer, type integer, queue integer, ivl integer, data text,
                                due integer, odue integer);
            create table revlog (id integer, cid integer, ease integer, type integer, ivl integer, lastIvl integer, factor integer default 2500, time integer default 0);
            insert into cards values (1, 1, 10, 0, 2, 2, 30, '{}', 0, 0);
        """)
        for n, (days, hour, ease, ivl) in enumerate(reviews):
            con.execute("insert into revlog (id, cid, ease, type, ivl, lastIvl) values (?, 1, ?, 1, ?, 0)", (ms(days, hour) + n, ease, ivl))

        class DB:
            def all(self, q, *a): return con.execute(q, a).fetchall()
        return study_log.load_surprise_days(DB(), CUTOFF, today=today)

    def test_by_the_clock(self):
        got = self.surprises([(5, 8, 3, 30), (4, 21, 3, 30), (3, 2, 3, 30), (2, 12, 3, 30), (0, 9, 3, 30)])
        self.assertEqual(got["morning"], {5})  # (today's is read on its own)
        self.assertEqual(got["evening"], {4})  # (21:00, and 2:00 the night after: still that day)
        self.assertEqual(self.surprises([(0, 9, 3, 30), (0, 22, 3, 30)], today=True)["morning"], {0})

    def test_a_day_with_no_again_and_twenty_reviews(self):
        got = self.surprises([(6, 12, 3, 1)] * 20 + [(5, 12, 3, 1)] * 19 + [(4, 12, 1, 1)] + [(4, 12, 3, 1)] * 20)
        self.assertEqual(got["clean"], {6})

    def test_a_day_that_finished_everything_due(self):
        # due 6 days ago and answered then (due in 2), answered late 3 days ago: 4 days ago it was left due
        got = self.surprises([(8, 12, 3, 2), (6, 12, 3, 2), (3, 12, 3, 30)])
        self.assertEqual(got["cleared"], {6, 3})
        # a day of a card answered before it fell due is no day of all done
        self.assertEqual(self.surprises([(8, 12, 3, 30), (6, 12, 3, 30)])["cleared"], set())


class DayTimeTests(unittest.TestCase):
    """The time each day's reviews took (study_log.load_day_time)."""

    def test_a_day_s_answers_add_up_and_new_cards_seen_but_not_answered_do_not(self):
        import sqlite3
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        con.executescript("""
            create table cards (id integer, did integer, odid integer);
            create table revlog (id integer, cid integer, ease integer, type integer, time integer, ivl integer default 1, lastIvl integer default 0, factor integer default 2500);
        """)
        con.execute("insert into cards values (1, 10, 0)")
        for days, ease, rtype, ms_taken in ((3, 3, 1, 40000), (3, 1, 1, 20000), (3, 0, 4, 9000), (1, 3, 0, 5500)):
            con.execute("insert into revlog (id, cid, ease, type, time) values (?, 1, ?, ?, ?)", (ms(days) + ms_taken, ease, rtype, ms_taken))

        class DB:
            def all(self, q, *a): return con.execute(q, a).fetchall()
        self.assertEqual(study_log.load_day_time(DB(), CUTOFF, None), {3: 60, 1: 5})
        self.assertEqual(study_log.load_day_answer_time(DB(), CUTOFF, None), {3: 30, 1: 5.5})
        con.execute("insert into revlog (id, cid, ease, type, time) values (?, 1, 3, 2, 120000)", (ms(3) + 120000,))
        self.assertEqual(study_log.load_day_answer_time(DB(), CUTOFF, [10])[3], 40)
        self.assertEqual(study_log.day_answer_times(DB(), CUTOFF, -3), {1: 40000})
        con.execute("insert into revlog (id, cid, ease, type, time) values (?, 1, 3, 1, 1500)", (ms(3) + 130000,))
        self.assertEqual(study_log.day_answer_times(DB(), CUTOFF, -3), {1: 30000})
        self.assertEqual(study_log.day_card_totals(DB(), CUTOFF, -3, "reviews"), {1: 4})
        self.assertEqual(study_log.day_card_totals(DB(), CUTOFF, -3, "time"), {1: 181500})
        self.assertEqual(study_log.day_card_totals(DB(), CUTOFF, -2, "reviews"), {})
        self.assertEqual(study_log.day_card_totals(DB(), CUTOFF, -1, "time"), {1: 5500})
        self.assertEqual(study_log.day_answer_times(DB(), CUTOFF, -2), {})
        self.assertEqual(study_log.load_day_answer_time(DB(), CUTOFF, None, [10]), {})
        self.assertEqual(study_log.load_day_answer_time(DB(), CUTOFF, None, skip=[1]), {})
        con.execute("insert into revlog (id, cid, ease, type, time) values (?, 1, 3, 1, 0)", (ms(1) + 1,))
        self.assertEqual(study_log.load_day_answer_time(DB(), CUTOFF, None)[1], 2.75)
        self.assertEqual(study_log.day_answer_times(DB(), CUTOFF, -1), {1: 2750})
        # days picked on the heatmap: their answers together, a stretch or days apart; searched by day
        self.assertEqual(study_log.calendar_days_search([(-5, 0)]), ["prop:rated>=-5"])
        self.assertEqual(study_log.calendar_days_search([(0, 0)]), ["rated:1"])
        self.assertEqual(study_log.calendar_days_search([(-9, -8), (-2, 0)]), ["(prop:rated=-9 OR prop:rated=-8 OR prop:rated>=-2)"])
        # (three years picked, a day left out: nested, no group of more than OR_FLAT, every day once)
        long = study_log.calendar_days_search([(-1200, -600), (-598, -1)])[0]
        self.assertEqual(long.count("prop:rated="), 1199)
        depth = width = 0
        for part in long.replace("(", " ( ").replace(")", " ) ").split():
            depth += part == "("
            depth -= part == ")"
            width = max(width, depth)
        self.assertLessEqual(width, 3)
        self.assertTrue(all(len(g.split(" OR ")) <= study_log.OR_FLAT for g in long.replace("(", ")").split(")")))
        self.assertEqual(study_log.days_card_totals(DB(), CUTOFF, [(-3, -1)], "reviews"), {1: 6})
        self.assertEqual(study_log.days_card_totals(DB(), CUTOFF, [(-2, -1)], "reviews"), {1: 2})
        self.assertEqual(study_log.days_card_totals(DB(), CUTOFF, [(-3, -3), (-1, -1)], "reviews"), {1: 6})
        self.assertEqual(study_log.days_card_totals(DB(), CUTOFF, [(-3, -3), (-2, -2)], "reviews"), {1: 4})
        self.assertEqual(study_log.days_answer_times(DB(), CUTOFF, [(-3, -1)]), {1: 12750})
        # (days apart and their time: the days between left out; a day with none of its answers, none)
        self.assertEqual(study_log.days_card_totals(DB(), CUTOFF, [(-3, -3), (-1, -1)], "time"), {1: 181500 + 5500})
        self.assertEqual(study_log.days_card_totals(DB(), CUTOFF, [(-2, -2), (-5, -4)], "time"), {})
        self.assertEqual(study_log.days_answer_times(DB(), CUTOFF, [(-3, -3), (-1, -1)]), study_log.days_answer_times(DB(), CUTOFF, [(-3, -1)]))
        self.assertEqual(study_log.days_answer_times(DB(), CUTOFF, [(-2, -2)]), {})

    def test_a_long_pick_s_search_stays_within_sqlite_s_depth(self):
        """A flat chain of a thousand OR'd terms is a tree a thousand deep, past SQLite's limit:
        the days picked are nested in groups (calendar_days_search), so three years still search."""
        import re
        import sqlite3
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        con.execute("create table revlog (id integer, cid integer)")
        terms = study_log.calendar_days_search([(-1200, -600), (-598, -1)])[0]
        # (as Anki writes each term: a subquery on the review log)
        sql = re.sub(r"prop:rated=(-?\d+)", r"(cid in (select cid from revlog where id = \1))", terms).replace(" OR ", " or ")
        self.assertEqual(con.execute(f"select count() from revlog where {sql}").fetchone(), (0,))
        flat = " or ".join(["(cid in (select cid from revlog where id = 1))"] * 1199)
        with self.assertRaises(sqlite3.OperationalError):  # (what the flat chain did)
            con.execute(f"select count() from revlog where {flat}")
        # (and the review log's own query over them: a thousand days picked apart, nested too)
        con.execute("create table cards (id integer)")
        con.execute("alter table revlog add column ease integer")
        con.execute("alter table revlog add column type integer")
        con.execute("alter table revlog add column time integer")
        con.execute("alter table revlog add column lastIvl integer default 0")
        con.execute("insert into revlog (id, cid, ease, type, time) values (?, 1, 3, 1, 4000)", (ms(4),))
        con.execute("insert into revlog (id, cid, ease, type, time) values (?, 1, 3, 1, 6000)", (ms(5),))  # (a day between two picked)

        class DB:
            def all(self, q, *a): return con.execute(q, a).fetchall()
        apart = [(-2 * i, -2 * i) for i in range(1, 1001)]
        self.assertEqual(study_log.days_card_totals(DB(), CUTOFF, apart, "reviews"), {1: 1})
        self.assertEqual(study_log.days_answer_times(DB(), CUTOFF, apart), {1: 4000})
        flat = "(" + " or ".join(["(id >= ? and id < ?)"] * 1000) + ")"
        with self.assertRaises(sqlite3.OperationalError):  # (what the flat chain did)
            con.execute(f"select count() from revlog where {flat}", study_log._days_where(CUTOFF, apart)[1])
        # (a stretch up to today stays one term; days ahead are not this search's: actions.browse_calendar_days)
        self.assertEqual(study_log.calendar_days_search([(-400, 0)]), ["prop:rated>=-400"])
        self.assertEqual(study_log.calendar_days_search([]), [])

    def test_answer_times_kept_read_only_the_days_added_to(self):
        import sqlite3
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        con.executescript("""
            create table cards (id integer, did integer, odid integer);
            create table revlog (id integer, cid integer, ease integer, type integer, time integer, ivl integer default 1, lastIvl integer default 0, factor integer default 2500);
        """)
        con.execute("insert into cards values (1, 10, 0)")
        for days, ms_taken in ((3, 4000), (3, 8000), (1, 2000)):
            con.execute("insert into revlog (id, cid, ease, type, time) values (?, 1, 3, 1, ?)", (ms(days) + ms_taken, ms_taken))
        reads = []

        class DB:
            def all(self, q, *a):
                reads.append(q)
                return con.execute(q, a).fetchall()

            def scalar(self, q, *a): return con.execute(q, a).fetchone()[0]
        times = study_log.AnswerTimes()
        self.assertEqual(times.read(DB(), CUTOFF, None), {3: 6, 1: 2})
        self.assertEqual(times.read(DB(), CUTOFF, None), {3: 6, 1: 2})
        self.assertEqual(len(reads), 1)  # (nothing new: nothing read)
        con.execute("insert into revlog (id, cid, ease, type, time) values (?, 1, 3, 1, 6000)", (ms(1) + 9000,))
        self.assertEqual(times.read(DB(), CUTOFF, None), {3: 6, 1: 4})
        self.assertIn(f"id >= {(CUTOFF - 2 * study_log.DAY_SECS) * 1000}", reads[-1])  # (yesterday's on)
        con.execute("delete from revlog where time = 6000")  # (an undo: read whole again)
        self.assertEqual(times.read(DB(), CUTOFF, None), {3: 6, 1: 2})
        before = len(reads)
        con.execute("update cards set did = 20")  # (moved out of deck 10, no review since)
        self.assertEqual(times.read(DB(), CUTOFF, [10], cards=(1, 5)), {})
        self.assertEqual(times.read(DB(), CUTOFF, [10], cards=(1, 5)), {})
        con.execute("update cards set did = 10")  # (and back: the cards changed, so read whole again)
        self.assertEqual(times.read(DB(), CUTOFF, [10], cards=(2, 5)), {3: 6, 1: 2})
        self.assertEqual(len(reads), before + 2)



class EventQueryTests(unittest.TestCase):
    """What the events read on their own: the backlog, and the leeches cured."""

    def db(self):
        import sqlite3
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        con.executescript("""
            create table cards (id integer, nid integer, did integer, odid integer, type integer, queue integer, ivl integer, data text,
                                due integer, odue integer);
            create table revlog (id integer, cid integer, ease integer, type integer, ivl integer, lastIvl integer, factor integer default 2500);
            create table notes (id integer, tags text);
        """)

        class DB:
            def all(self, q, *a): return con.execute(q, a).fetchall()
            def scalar(self, q, *a): return con.execute(q, a).fetchone()[0]
        return con, DB()

    def test_the_backlog_counts_reviews_due_before_today_in_their_home_decks(self):
        con, db = self.db()
        # cid, deck, home deck, queue, due, home deck's due
        for row in ((1, 10, 0, 2, TODAY - 3, 0), (2, 10, 0, 2, TODAY, 0), (3, 10, 0, 0, 5, 0),
                    (4, 30, 10, 2, 9, TODAY - 1), (5, 20, 0, 3, TODAY - 1, 0), (6, 20, 0, -1, TODAY - 9, 0)):
            con.execute("insert into cards values (?, ?, ?, ?, 2, ?, 30, '{}', ?, ?)", (row[0], row[0], *row[1:]))
        for days, n in ((1, 4), (2, 6), (0, 50), (40, 99)):  # today's, and those before the window, don't count
            for i in range(n):
                con.execute("insert into revlog (id, cid, ease, type, ivl, lastIvl) values (?, 1, 3, 1, 30, 30)", (ms(days) + i,))
        # due before today: 1, the filtered deck's 4 (by its home deck's due) and 5 (relearning)
        overdue, counts = study_log.load_backlog(db, TODAY, CUTOFF, 30)
        self.assertEqual((overdue, sorted(counts)), (3, [4, 6]))
        self.assertEqual(study_log.load_backlog(db, TODAY, CUTOFF, 30, excluded=[20])[0], 2)

    def test_the_calendar_counts_the_cards_due_each_day_ahead(self):
        con, db = self.db()
        # cid, deck, home deck, queue, due, home deck's due
        for row in ((1, 10, 0, 2, TODAY - 3, 0), (2, 10, 0, 2, TODAY, 0), (3, 10, 0, 1, 1790000000, 0),
                    (4, 30, 10, 2, 9, TODAY + 2), (5, 20, 0, 3, TODAY + 1, 0), (6, 20, 0, -1, TODAY + 1, 0),
                    (7, 10, 0, -2, TODAY + 1, 0), (8, 10, 0, 2, TODAY + 9, 0)):
            con.execute("insert into cards values (?, ?, ?, ?, 2, ?, 30, '{}', ?, ?)", (row[0], row[0], *row[1:]))
        # today: the overdue 1, 2 and the learning 3; then 5 (day learning) and 4 (by its home deck's
        # due); suspended 6 and buried 7 nowhere, and 8 past the days asked for
        self.assertEqual(study_log.load_due(db, TODAY, 5), [3, 1, 1, 0, 0])
        self.assertEqual(study_log.load_due(db, TODAY, 5, excluded=[20]), [3, 0, 1, 0, 0])

    def test_a_decks_calendar_counts_its_own_reviews(self):
        con, db = self.db()
        for cid, deck in ((1, 10), (2, 20), (3, 30)):  # 3 is in a filtered deck, borrowed from 10
            con.execute("insert into cards values (?, ?, ?, ?, 2, 2, 30, '{}', ?, 0)", (cid, cid, deck, 10 if deck == 30 else 0, TODAY + 1))
        for cid, days in ((1, 2), (1, 0), (2, 2), (3, 2)):
            con.execute("insert into revlog (id, cid, ease, type, ivl, lastIvl) values (?, ?, 3, 1, 30, 30)", (ms(days) + cid, cid))
        self.assertEqual(study_log.load_day_reviews(db, CUTOFF, [10]), {2: 2, 0: 1})
        self.assertEqual(study_log.load_due(db, TODAY, 3, dids=[10]), [0, 2, 0])  # 1, and 3 by its home deck

    def test_a_calendar_day_searches_its_reviews_or_what_falls_due(self):
        con, db = self.db()
        for row in ((1, 10, 0, TODAY + 5, 0), (2, 30, 10, 9, TODAY + 5), (3, 30, 10, 9, TODAY + 6)):  # 2 and 3 borrowed
            con.execute("insert into cards values (?, ?, ?, ?, 2, 2, 30, '{}', ?, ?)", (row[0], row[0], *row[1:]))
        search = lambda offset: study_log.calendar_search(db, offset, TODAY)  # noqa: E731
        self.assertEqual(search(0), ["rated:1"])
        self.assertEqual(search(-3), ["prop:rated=-3"])  # (not rated:4 -rated:3, which leaves out a card studied since)
        self.assertEqual(search(5), ["(prop:due=5 OR cid:2)"])  # and the card borrowed, by its home deck's due
        self.assertEqual(search(7), ["prop:due=7"])
        # is:due would list the borrowed 2 and 3 too (their due in the filtered deck is long past),
        # which the tile doesn't count: not due at home yet
        today_due = ["is:due -deck:filtered", "-is:suspended", "-is:buried"]
        self.assertEqual(study_log.calendar_search(db, 0, TODAY, due=True), today_due)
        # learning by the clock counts as today's (load_due), a relearning step of days doesn't
        con.execute("insert into cards values (4, 4, 10, 0, 3, 1, 0, '{}', 0, 0)")
        con.execute("insert into cards values (5, 5, 10, 0, 3, 3, 0, '{}', ?, 0)", (TODAY + 2,))
        self.assertEqual(study_log.calendar_search(db, 0, TODAY, due=True), ["((is:due -deck:filtered) OR cid:4)", *today_due[1:]])
        # a borrowed card overdue at home is due today, as load_due counts it
        con.execute("insert into cards values (6, 6, 30, 10, 2, 2, 30, '{}', 9, ?)", (TODAY - 1,))
        self.assertEqual(study_log.load_due(db, TODAY, 2)[0], 2)  # (4 and 6)
        self.assertEqual(study_log.calendar_search(db, 0, TODAY, due=True), ["((is:due -deck:filtered) OR cid:4,6)", *today_due[1:]])

    def test_a_leech_is_cured_once_it_grows_mature_and_stays_so(self):
        con, db = self.db()
        # cid, interval now, tagged, when it grew mature (days ago)
        for cid, ivl, tagged, matured in ((1, 25, True, 2), (2, 25, True, 30), (3, 25, False, 2), (4, 8, True, 2)):
            con.execute("insert into cards values (?, ?, 10, 0, 2, 2, ?, '{}', 0, 0)", (cid, cid, ivl))
            con.execute("insert into notes values (?, ?)", (cid, " leech " if tagged else ""))
            con.execute("insert into revlog (id, cid, ease, type, ivl, lastIvl) values (?, ?, 3, 0, 1, 0)", (ms(40 + cid), cid))  # first studied
            con.execute("insert into revlog (id, cid, ease, type, ivl, lastIvl) values (?, ?, 3, 1, 25, 12)", (ms(matured), cid))
        # only card 1: card 2 was cured a month ago, 3 was never a leech, 4 has lapsed again since
        self.assertEqual(study_log.load_cured(db, CUTOFF, 7), {41: 1})


class PreviewTests(unittest.TestCase):
    """Answers in a filtered deck that doesn't reschedule, logged as Anki 26.09.3 logs them: type 3
    and factor 0, with the preview's delay in lastIvl. An early review with rescheduling on is type 3
    as well, with the card's interval there and its ease in factor."""

    def setUp(self):
        import sqlite3
        con = self.con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        con.executescript("""
            create table cards (id integer, nid integer, did integer, odid integer, type integer, queue integer, ivl integer, data text,
                                due integer, odue integer);
            create table revlog (id integer, cid integer, ease integer, type integer, ivl integer, lastIvl integer, time integer default 0, factor integer default 2500);
            create table notes (id integer, tags text);
        """)

        class DB:
            def all(self, q, *a): return con.execute(q, a).fetchall()
            def scalar(self, q, *a): return con.execute(q, a).fetchone()[0]
        self.db = DB()

    def card(self, cid, did=10, odid=0, ctype=2, queue=2, due=0, odue=0):
        self.con.execute("insert into cards values (?, ?, ?, ?, ?, ?, 30, '{}', ?, ?)", (cid, cid, did, odid, ctype, queue, due, odue))
        self.con.execute("insert into notes values (?, '')", (cid,))

    def answer(self, cid, days, rtype=1, ivl=30, last=30, at=0, factor=2500):
        self.con.execute("insert into revlog (id, cid, ease, type, ivl, lastIvl, time, factor) values (?, ?, 3, ?, ?, ?, 5000, ?)", (ms(days) + at, cid, rtype, ivl, last, factor))

    def preview(self, cid, days, at=0, last=-60):
        self.answer(cid, days, 3, 0, last, at, factor=0)

    def test_a_preview_is_a_review_on_the_heatmap_and_the_streak(self):
        self.card(1)
        self.preview(1, 3)
        self.answer(1, 2, 3, 40, 30)  # early, rescheduling on
        self.assertEqual(study_log.load_review_days(self.db, CUTOFF), {2, 3})
        self.assertEqual(study_log.load_day_reviews(self.db, CUTOFF, None), {2: 1, 3: 1})
        self.assertEqual(study_log.load_day_time(self.db, CUTOFF, None), {2: 5, 3: 5})
        self.assertEqual(study_log.days_card_totals(self.db, CUTOFF, [(-3, -3)], "reviews"), {1: 1})

    def test_the_review_log_kept_between_reads_dates_by_the_real_answers_only(self):
        self.card(1)
        self.preview(1, 9)
        log = study_log.ReviewLog()
        self.answer(1, 2, 0, 1, 0)
        self.preview(1, 1)
        rows = study_log.load_rows(self.db, CUTOFF, log=log)
        for _again in range(2):
            self.assertEqual(rows.first_last[1], (ms(2), ms(2)))
            self.assertEqual(rows.day_reviews, {1: 1, 2: 1, 9: 1})
            rows = study_log.load_rows(self.db, CUTOFF, log=log)
        self.preview(1, 0)  # (read since: added to what the log kept)
        rows = study_log.load_rows(self.db, CUTOFF, log=log)
        self.assertEqual(rows.first_last[1], (ms(2), ms(2)))
        self.assertEqual(rows.day_reviews[0], 1)

    def test_a_preview_dates_no_tree(self):
        self.card(1)
        self.preview(1, 9)
        self.answer(1, 2, 0, 1, 0)
        self.assertEqual(study_log.load_tree_days(self.db, CUTOFF), {10: {2: True}})
        self.assertEqual(study_log.load_deck_days(self.db, CUTOFF, [10]), {2})

    def test_a_preview_with_no_again_delay_or_one_past_the_rollover_plants_and_dates_no_tree(self):
        # (a 0-second delay logs lastIvl 0; one that runs past the rollover, a number of days)
        for last in (0, 1):
            with self.subTest(lastIvl=last):
                self.con.execute("delete from revlog")
                self.con.execute("delete from cards")
                self.card(1)
                self.preview(1, 9, last=last)
                self.assertFalse(study_log.first_study(self.db, 1))
                self.assertEqual(study_log.load_review_days(self.db, CUTOFF), {9})  # (still a review)
                self.answer(1, 2, 0, 1, 0)
                self.assertTrue(study_log.first_study(self.db, 1))
                self.assertEqual(study_log.load_tree_days(self.db, CUTOFF), {10: {2: True}})  # (not day 9's preview)

    def test_an_early_review_that_reschedules_still_dates_its_tree(self):
        self.card(1)
        self.answer(1, 2, 3, 40, 30, factor=2500)
        self.assertEqual(study_log.load_tree_days(self.db, CUTOFF), {10: {2: True}})

    def test_a_preview_leaves_a_card_due_and_its_own_day_is_no_free_day(self):
        self.card(1, due=TODAY - 10)
        self.answer(1, 20, 1, 10, 0)
        self.assertEqual(study_log.load_free_days(self.db, CUTOFF, [10]), [[19, 11]])
        self.preview(1, 15)
        # nothing is free after the card fell due, preview or not; the preview's day was studied
        self.assertEqual(study_log.load_free_days(self.db, CUTOFF, [10]), [[19, 16], [14, 11]])

    def test_only_the_first_answer_that_counts_plants(self):
        self.card(1, ctype=0, queue=0)
        self.preview(1, 3)
        self.assertFalse(study_log.first_study(self.db, 1))
        self.answer(1, 2, 0, 1, 0)
        self.assertTrue(study_log.first_study(self.db, 1))
        self.preview(1, 1)  # still its one real answer, but this one is not it
        self.assertFalse(study_log.first_study(self.db, 1))
        self.answer(1, 0, 1, 3, 1)
        self.assertFalse(study_log.first_study(self.db, 1))

    def test_a_new_card_in_a_filter_is_neither_due_nor_overdue(self):
        # queue 2, its place among the new cards in odue; in queue 4 after Again
        self.card(1, did=30, odid=10, ctype=0, queue=2, due=-100000, odue=80)
        self.card(2, did=30, odid=10, ctype=0, queue=4, due=99, odue=81)
        self.assertEqual(study_log.load_backlog(self.db, TODAY, CUTOFF, 30)[0], 0)
        self.assertEqual(study_log.load_due(self.db, TODAY, 5), [0] * 5)
        self.assertEqual(study_log.calendar_search(self.db, 0, TODAY, True)[0], "is:due -deck:filtered")
        self.assertTrue(study_log.has_new_cards(self.db))

    def test_a_review_card_previewed_keeps_its_home_due_day(self):
        self.card(1, did=30, odid=10, queue=2, due=-100000, odue=TODAY - 2)
        self.card(2, did=30, odid=10, queue=4, due=99, odue=TODAY - 1)  # answered Again in the preview
        self.card(3, did=30, odid=10, queue=4, due=99, odue=TODAY + 2)
        self.card(4, did=30, odid=10, ctype=1, queue=2, due=-99999, odue=2_000_000_000)  # a learning step
        self.assertEqual(study_log.load_backlog(self.db, TODAY, CUTOFF, 30)[0], 2)
        self.assertEqual(study_log.load_due(self.db, TODAY, 4), [3, 0, 1, 0])
        self.assertEqual(study_log.calendar_search(self.db, 2, TODAY), ["(prop:due=2 OR cid:3)"])
        self.assertEqual(study_log.calendar_search(self.db, 0, TODAY, True)[0], "((is:due -deck:filtered) OR cid:1,2,4)")

    def test_a_day_ahead_leaves_out_a_new_card_whose_place_reads_as_that_day(self):
        self.card(1, did=30, odid=10, ctype=0, queue=2, due=-100000, odue=TODAY + 5)
        self.assertEqual(study_log.load_due(self.db, TODAY, 6)[5], 0)
        self.assertEqual(study_log.calendar_search(self.db, 5, TODAY), ["prop:due=5", "-cid:1"])


class ResetTests(unittest.TestCase):
    """A card reset to new (Forget) and learned again is new again, as Anki counts it: it belongs to
    the day of its first answer since, not its first ever (an AnkiWeb review, 2027-01-02: "did 100 new
    words in a day, only 23 show up on the tree"). Anki logs the reset as a manual entry: type 4, ease
    0, no interval; Set due date's has one."""

    card, answer = PreviewTests.card, PreviewTests.answer  # (its collection, not its tests)

    def reset(self, cid, days, at=0):
        self.con.execute("insert into revlog (id, cid, ease, type, ivl, lastIvl, time, factor) values (?, ?, 0, 4, 0, 30, 0, 0)", (ms(days) + at, cid))

    def due_date(self, cid, days, at=0):
        self.con.execute("insert into revlog (id, cid, ease, type, ivl, lastIvl, time, factor) values (?, ?, 0, 4, 3, 30, 0, 2500)", (ms(days) + at, cid))

    def setUp(self):
        PreviewTests.setUp(self)
        self.card(1)  # learned 30 days ago, reset 10 days ago, learned again 2 days ago
        self.answer(1, 30, 0, 1, 0)
        self.answer(1, 29)
        self.reset(1, 10)
        self.answer(1, 2, 0, 1, 0)
        self.card(2)  # learned 30 days ago, given a due date since: still that day's
        self.answer(2, 30, 0, 1, 0)
        self.due_date(2, 10)
        self.card(3, ctype=0, queue=0)  # learned 30 days ago, reset 10 days ago, new since
        self.answer(3, 30, 0, 1, 0)
        self.reset(3, 10)

    def trees(self, rows):
        return {t["ago"]: t["n"] for t in fd.build_forest(rows, CUTOFF, TODAY)["trees"]}

    def test_its_tree_is_the_day_it_was_learned_again(self):
        rows = study_log.load_rows(self.db, CUTOFF)
        self.assertEqual(rows.first_last[1], (ms(2), ms(2)))
        self.assertNotIn(3, rows.first_last)  # (new again, and not learned since: no day of its own)
        self.assertEqual(self.trees(rows), {30: 1, 2: 1})
        self.assertEqual(study_log.load_tree_days(self.db, CUTOFF), {10: {30: True, 2: True}})
        self.assertEqual(study_log.load_deck_days(self.db, CUTOFF, [10]), {30, 2})

    def test_the_review_log_kept_between_reads_dates_it_afresh_after_a_reset(self):
        log = study_log.ReviewLog()
        self.answer(4, 5, 0, 1, 0)
        self.card(4)
        study_log.load_rows(self.db, CUTOFF, log=log)
        self.reset(4, 1)
        self.assertNotIn(4, study_log.load_rows(self.db, CUTOFF, log=log).first_last)
        self.answer(4, 0, 0, 1, 0)
        rows = study_log.load_rows(self.db, CUTOFF, log=log)
        self.assertEqual(rows.first_last[4], (ms(0), ms(0)))
        self.assertEqual(rows.first_last, study_log.load_rows(self.db, CUTOFF).first_last)
        self.assertEqual(rows.day_reviews, study_log.load_rows(self.db, CUTOFF).day_reviews)

    def test_it_counts_as_a_new_card_of_that_day(self):
        self.assertEqual(study_log.load_day_amounts(self.db, CUTOFF, tree_rule.Rule("every", 50, "new")), {30: 1, 2: 1})
        self.assertEqual({a: d.new for a, d in study_log.load_study_days(self.db, CUTOFF)[10].items() if d.new}, {30: 1, 2: 1})
        self.assertEqual(study_log.load_today_amount(self.db, CUTOFF, tree_rule.Rule("study", 10, "new")), 0)
        self.reset(1, 0)
        self.answer(1, 0, 0, 1, 0, at=1)
        self.assertEqual(study_log.load_today_amount(self.db, CUTOFF, tree_rule.Rule("study", 10, "new")), 1)
        self.assertTrue(study_log.first_study(self.db, 1))
        self.answer(1, 0, 1, 1, 1, at=2)
        self.assertFalse(study_log.first_study(self.db, 1))

    def test_a_year_s_finished_deck_counts_it_as_learned_again(self):
        since = (CUTOFF - 5 * DAY) * 1000
        self.assertEqual(study_log.load_deck_firsts(self.db), [(10, 3, 1, ms(2))])
        self.assertEqual(study_log.load_deck_firsts(self.db, since=since), [(10, 3, 1, ms(2))])

    def test_clicking_a_tree_finds_it_on_the_day_it_was_learned_again(self):
        resets = study_log.load_resets(self.db, CUTOFF)
        self.assertEqual(resets, {1: 2, 3: None})
        self.assertEqual(study_log.day_search(2, resets=resets),
                         ["(introduced:3 -introduced:2 -cid:1,3 OR cid:1)", "-is:suspended"])
        self.assertEqual(study_log.day_search(30, resets=resets),
                         ["introduced:31", "-is:suspended", "-introduced:30", "-cid:1,3"])
        self.assertEqual(study_log.day_search(30, resets={}), study_log.day_search(30))


class DeckFirstsTests(unittest.TestCase):
    """Each deck's cards, the new ones left and its last first answer: what the year's finished
    decks are worked out from (recap.finished)."""

    def test_a_decks_cards_new_ones_left_and_last_first_answer(self):
        import sqlite3
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        con.executescript("""
            create table cards (id integer, did integer, odid integer, type integer, queue integer);
            create table revlog (id integer, cid integer, ease integer, type integer, ivl integer default 1, lastIvl integer default 0, factor integer default 2500);
        """)
        # deck 10: two learned (one borrowed by filtered deck 99), deck 20: one learned, one new, one
        # suspended never studied (left out), deck 30: excluded
        for cid, did, odid, ctype, queue in ((1, 10, 0, 2, 2), (2, 99, 10, 2, 2), (3, 20, 0, 2, 2), (4, 20, 0, 0, 0), (5, 20, 0, 0, -1), (6, 30, 0, 2, 2)):
            con.execute("insert into cards values (?, ?, ?, ?, ?)", (cid, did, odid, ctype, queue))
        for rid, cid in ((100, 1), (300, 1), (200, 2), (150, 3), (400, 6)):
            con.execute("insert into revlog (id, cid, ease, type) values (?, ?, 3, 1)", (rid, cid))

        class DB:
            def all(self, q, *a): return con.execute(q, a).fetchall()

        got = sorted(study_log.load_deck_firsts(DB(), {30}))
        self.assertEqual(got, [(10, 2, 0, 200), (20, 2, 1, 150)])
