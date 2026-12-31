"""The forest panel's payload cache and background warm (panel.py, panel_cache.py): a panel
drawn at once from the last payload while a task thread reads the collection afresh, and the
main deck list's and recent deck screens' payloads kept in user_files between sessions."""

from __future__ import annotations

import json
import os
import re
import threading
import types
import unittest
from contextlib import nullcontext
from concurrent.futures import Future
from unittest import mock

from fake_anki import Web, addon, mw, reset
from helpers import TODAY, ms

panel = addon.panel
panel_cache = addon.panel_cache
payload_module = addon.payload
scope = addon.scope
state = addon.state
i18n = payload_module.i18n

CARDS = [(1, 10, 5), (2, 20, 3)]


def shown(html: str) -> dict:
    return json.loads(re.search(r'-data">(.*?)</script>', html, re.S).group(1))


def swap_data(js: str) -> dict:
    at = js.index("r.afSwap(") + len("r.afSwap(")
    return json.JSONDecoder().raw_decode(js, at)[0]


def read_bytes(path: str):
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return f.read()


def add_card(cid: int, days_ago: int, did: int = 10) -> None:
    con = mw.col.db.con
    con.execute("insert into cards (id, nid, did, odid, type, queue, ivl, data, due) values (?, ?, ?, 0, 2, 2, 30, '{}', ?)",
                (cid, cid, did, TODAY + 30))
    con.execute("insert into notes (id, tags) values (?, '')", (cid,))
    con.execute("insert into revlog (id, cid, ease, type) values (?, ?, 3, 0)", (ms(days_ago), cid))
    con.commit()


class Task:
    def __init__(self, task, done, uses_collection=True):
        self.task, self.done, self.uses_collection = task, done, uses_collection
        self.future = Future()
        self.errors: list = []

    def run_task(self):
        try:
            self.future.set_result(self.task())
        except BaseException as e:  # (the future hands it to done, as Anki's does)
            self.future.set_exception(e)

    def run(self, threaded: bool = False):
        if threaded:
            thread = threading.Thread(target=self.run_task)
            thread.start()
            thread.join()
        else:
            self.run_task()

    def finish(self):
        self.done(self.future)


class Taskman:
    """Taskman.run_in_background: holds each task until a test runs it (and its done callback on
    the main thread), or run one on a real thread to check it touches no shared state."""

    def __init__(self):
        self.pending: list[Task] = []

    def run_in_background(self, task, done, uses_collection=True):
        self.pending.append(Task(task, done, uses_collection))


class CacheTestCase(unittest.TestCase):
    def setUp(self):
        reset(CARDS)
        self.runner = Taskman()
        old = mw.taskman
        mw.taskman = self.runner
        self.addCleanup(setattr, mw, "taskman", old)
        self.addCleanup(i18n.set_override, None)
        self.list_web, self.overview_web = Web(), Web()
        mw.deckBrowser = types.SimpleNamespace(web=self.list_web, refresh=lambda: setattr(self.list_web, "reloads", self.list_web.reloads + 1))
        mw.overview = types.SimpleNamespace(web=self.overview_web, refresh=lambda: setattr(self.overview_web, "reloads", self.overview_web.reloads + 1))

    def render_list(self) -> dict:
        content = types.SimpleNamespace(stats="")
        panel.on_deck_browser(None, content)
        return shown(content.stats)

    def finish_copy_task(self, threaded: bool = False):
        task = self.runner.pending.pop(0)
        self.assertTrue(task.uses_collection)  # (the short database copy)
        task.run(threaded=threaded)
        self.assertIsNone(task.future.exception())
        task.finish()
        return task

    def finish_warm_tasks(self, threaded: bool = True):
        self.finish_copy_task()
        task = self.runner.pending.pop(0)
        self.assertFalse(task.uses_collection)  # (the warm reads its own copy)
        task.run(threaded=threaded)
        self.assertIsNone(task.future.exception())
        task.finish()
        return task

    def prepared_warm(self, *args):
        prepared = payload_module.prepare_warm(*args)
        try:
            directory, db_path = addon.snapshot.copy_to_temp(prepared["source"])
            payload_module.attach_snapshot(prepared, db_path, directory)
        except BaseException:
            payload_module.discard_warm(prepared)
            raise
        return prepared


class PanelCacheTests(CacheTestCase):
    def test_a_panel_is_cached_until_its_study_data_changes(self):
        with mock.patch.object(panel, "payload", wraps=panel.payload) as made:
            first, second = self.render_list(), self.render_list()
            self.assertEqual(made.call_count, 1)
        self.assertEqual((first["stats"]["trees"], second["stats"]["trees"]), (2, 2))
        self.assertFalse(self.runner.pending)

    def test_a_change_draws_the_last_payload_at_once_and_swaps_in_the_fresh_one(self):
        self.assertEqual(self.render_list()["stats"]["trees"], 2)
        add_card(3, 2)
        with mock.patch.object(panel, "payload", wraps=panel.payload) as made:
            stale = self.render_list()
            self.assertEqual(stale["stats"]["trees"], 2)  # (the old one, at once)
            self.assertEqual(made.call_count, 0)
            self.assertEqual(len(self.runner.pending), 1)
            self.finish_warm_tasks()  # (copies the collection, warms off its executor, redraws)
            self.assertEqual(made.call_count, 1)
        self.assertTrue(self.list_web.evaluated)
        self.assertEqual(swap_data(self.list_web.evaluated[-1])["stats"]["trees"], 3)
        self.assertEqual(self.render_list()["stats"]["trees"], 3)
        self.assertFalse(self.runner.pending)

    def test_the_last_main_payload_is_kept_between_sessions_in_panel_json(self):
        self.render_list()
        self.assertTrue(os.path.exists(state.PANEL_PATH))
        with open(state.PANEL_PATH, encoding="utf-8") as f:
            kept = json.load(f)
        self.assertEqual((kept["schema"], kept["args"], kept["payload"]["stats"]["trees"]), (panel_cache.SCHEMA, [None, False, True], 2))
        add_card(3, 2)
        # as a fresh process: the module caches are empty, only panel.json is left
        panel_cache.forget()
        payload_module._forest_cache.clear()
        payload_module._logs.clear()
        payload_module._answer_times.clear()
        payload_module._finished_cache.clear()
        payload_module._deep.clear()
        payload_module.forget_remembered()
        panel._shared.clear()
        panel._warming.clear()
        panel._warmed.clear()
        with mock.patch.object(panel, "payload", wraps=panel.payload) as made:
            stale = self.render_list()
            self.assertEqual(stale["stats"]["trees"], 2)
            self.assertEqual(made.call_count, 0)
            self.assertEqual(len(self.runner.pending), 1)
            self.finish_warm_tasks()
            self.assertEqual(made.call_count, 1)
        with open(state.PANEL_PATH, encoding="utf-8") as f:
            kept = json.load(f)
        self.assertEqual(kept["payload"]["stats"]["trees"], 3)
        self.assertEqual(self.render_list()["stats"]["trees"], 3)

    def test_a_warm_is_not_run_twice_for_the_same_data_and_a_superseded_result_is_dropped(self):
        self.render_list()
        add_card(3, 2)
        with mock.patch.object(panel, "payload", wraps=panel.payload) as made:
            self.assertEqual(self.render_list()["stats"]["trees"], 2)
            self.assertEqual(self.render_list()["stats"]["trees"], 2)
            self.assertEqual(len(self.runner.pending), 1)  # (not one per drawing)
            self.finish_copy_task()
            task = self.runner.pending.pop(0)
            self.assertFalse(task.uses_collection)
            task.run(threaded=True)  # works out the three-tree forest
            add_card(4, 1)  # the study data moves on before the task finishes
            task.finish()
            self.assertEqual(self.list_web.evaluated, [])  # nothing taken up, no redraw
            self.assertEqual(panel._warmed, {})
            self.assertEqual(made.call_count, 0)
            self.assertEqual(len(payload_module._forest_cache[None][1]["trees"]), 2)  # (old forest kept)
            # the current data is worked out afresh, and the next drawing does not start another
            self.assertEqual(len(self.runner.pending), 1)
            self.assertEqual(self.render_list()["stats"]["trees"], 2)
            self.assertEqual(len(self.runner.pending), 1)
            self.finish_warm_tasks()
            self.assertEqual(made.call_count, 1)
        self.assertEqual(self.render_list()["stats"]["trees"], 4)

    def test_a_warm_that_cannot_start_builds_synchronously_instead(self):
        self.render_list()
        add_card(3, 2)

        class BrokenTaskman:
            def run_in_background(self, *args, **kwargs):
                raise RuntimeError("no task thread")

        mw.taskman = BrokenTaskman()
        with mock.patch.object(panel, "payload", wraps=panel.payload) as made, mock.patch.object(panel, "log") as logged:
            data = self.render_list()
        self.assertEqual(data["stats"]["trees"], 3)
        self.assertEqual(made.call_count, 1)
        self.assertTrue(logged.called)
        self.assertEqual(panel._warming, {})

    def test_when_the_collection_cannot_say_what_changed_the_cache_is_bypassed(self):
        self.render_list()
        add_card(3, 2)
        with mock.patch.object(panel, "changes", return_value=None), \
                mock.patch.object(panel, "payload", wraps=panel.payload) as made:
            data = self.render_list()
        self.assertEqual(data["stats"]["trees"], 3)
        self.assertEqual(made.call_count, 1)
        self.assertFalse(self.runner.pending)

    def test_profile_config_collection_and_language_are_each_part_of_the_cache_key(self):
        def fresh_build(kind):
            reset(CARDS)
            self.runner.pending.clear()
            self.render_list()
            context = nullcontext()
            if kind == "profile":
                context = mock.patch.object(mw.pm, "name", "Other profile")
            elif kind == "collection":
                context = mock.patch.object(mw.col, "path", "/fake/another-collection.anki2")
            elif kind == "config":
                mw.addonManager.config = dict(mw.addonManager.config, calendar_main=False)
            elif kind == "language":
                mw.addonManager.config = dict(mw.addonManager.config, language="de")
            with context, mock.patch.object(panel, "payload", wraps=panel.payload) as made:
                data = self.render_list()
            self.assertEqual(made.call_count, 1, kind)
            self.assertFalse(self.runner.pending, kind)
            if kind == "config":
                self.assertIsNone(data["calendar"])
            elif kind == "language":
                self.assertEqual(data["i18n"]["lang"], "de")
            i18n.set_override(None)

        for kind in ("profile", "collection", "config", "language"):
            with self.subTest(kind=kind):
                fresh_build(kind)

    def test_a_sync_invalidates_the_key_and_collection_load_keeps_the_persisted_payload(self):
        self.render_list()
        self.assertTrue(os.path.exists(state.PANEL_PATH))
        generation = payload_module.generation()
        payload_module.after_sync()
        self.assertGreater(payload_module.generation(), generation)
        with mock.patch.object(panel, "payload", wraps=panel.payload) as made:
            self.assertEqual(self.render_list()["stats"]["trees"], 2)
            self.assertEqual(made.call_count, 0)  # (shows the old one while warming afresh)
            self.assertEqual(len(self.runner.pending), 1)
        self.runner.pending.clear()
        panel._warming.clear()
        payload_module.collection_loaded()
        self.assertTrue(os.path.exists(state.PANEL_PATH))
        self.assertIsNone(panel_cache.lookup((None, False, True), "anything"))
        with mock.patch.object(panel, "payload", wraps=panel.payload) as made:
            self.assertEqual(self.render_list()["stats"]["trees"], 2)
            self.assertEqual(made.call_count, 0)  # (draws panel.json at once, then warms)
            self.assertEqual(len(self.runner.pending), 1)
            self.finish_copy_task()
            task = self.runner.pending.pop(0)
            self.assertFalse(task.uses_collection)
            task.run(threaded=True)
            task.finish()
        self.assertEqual(made.call_count, 1)

    def test_a_persisted_payload_is_not_used_for_a_replaced_collection_or_changed_config(self):
        mw.col.crt = 111
        self.render_list()
        self.assertTrue(os.path.exists(state.PANEL_PATH))
        # (an ordinary fresh process: memory empty, panel.json left)
        panel_cache.forget()
        payload_module.collection_loaded()
        mw.col.crt = 222
        with mock.patch.object(panel, "payload", wraps=panel.payload) as made:
            self.assertEqual(self.render_list()["stats"]["trees"], 2)
            self.assertEqual(made.call_count, 1)  # (a different collection builds now)
        self.assertFalse(self.runner.pending)
        # (and a changed config likewise does not reuse it)
        panel_cache.forget()
        mw.addonManager.config = dict(mw.addonManager.config, calendar_main=False)
        with mock.patch.object(panel, "payload", wraps=panel.payload) as made:
            data = self.render_list()
            self.assertEqual(data["stats"]["trees"], 2)
            self.assertEqual(made.call_count, 1)
            self.assertIsNone(data["calendar"])
        self.assertFalse(self.runner.pending)

    def test_a_warm_reads_its_snapshot_not_the_live_collection(self):
        self.assertEqual(self.render_list()["stats"]["trees"], 2)
        add_card(3, 2)
        with mock.patch.object(panel, "payload", wraps=panel.payload) as made:
            self.assertEqual(self.render_list()["stats"]["trees"], 2)
            self.assertEqual(made.call_count, 0)
            self.finish_copy_task(threaded=True)  # (the short collection-op copy)
            self.assertFalse(self.runner.pending[0].uses_collection)

            class MainThreadOnly:
                """The stand-in's live DB/decks/sched: only the GUI thread may touch them."""
                def __init__(self, target):
                    self._target = target

                def __getattr__(self, name):
                    if threading.current_thread() is not threading.main_thread():
                        raise AssertionError(f"warm read live collection.{name} on its task thread")
                    return getattr(self._target, name)

            mw.col.db = MainThreadOnly(mw.col.db)
            mw.col.decks = MainThreadOnly(mw.col.decks)
            mw.col.sched = MainThreadOnly(mw.col.sched)
            task = self.runner.pending.pop(0)
            task.run(threaded=True)
            self.assertIsNone(task.future.exception())
            task.finish()
            self.assertEqual(made.call_count, 1)
        self.assertEqual(self.render_list()["stats"]["trees"], 3)

    def test_an_older_taskman_without_uses_collection_is_still_used(self):
        self.render_list()
        add_card(3, 2)
        calls = []

        class OldTaskman:
            def run_in_background(self, task, done):
                calls.append((task, done))

        mw.taskman = OldTaskman()
        with mock.patch.object(panel, "payload", wraps=panel.payload) as made:
            self.assertEqual(self.render_list()["stats"]["trees"], 2)
            self.assertEqual(made.call_count, 0)
            copy_task, copy_done = calls.pop(0)
            copied = Future()
            copied.set_result(copy_task())
            copy_done(copied)
            self.assertEqual(len(calls), 1)  # (the warm follows the copy)
            warm_task, _warm_done = calls.pop(0)
            warmed = Future()
            warmed.set_result(warm_task())
        self.assertIsNone(warmed.exception())
        self.assertEqual(made.call_count, 0)
        payload_module.take_warm(warmed.result())
        self.assertEqual(len(payload_module._forest_cache[None][1]["trees"]), 3)

    def test_a_warm_finishing_away_from_the_deck_list_waits_to_be_used(self):
        self.render_list()
        add_card(3, 2)
        mw.state = "review"
        with mock.patch.object(panel, "payload", wraps=panel.payload) as made:
            self.assertEqual(self.render_list()["stats"]["trees"], 2)
            self.finish_copy_task()
            task = self.runner.pending.pop(0)
            self.assertFalse(task.uses_collection)
            task.run(threaded=True)
            task.finish()
            self.assertEqual(made.call_count, 0)  # (not on the deck list: no redraw)
            self.assertEqual(self.list_web.evaluated, [])
            self.assertEqual(len(panel._warmed), 1)
            mw.state = "deckBrowser"
            self.assertEqual(self.render_list()["stats"]["trees"], 3)  # (cheaply, from warm caches)
            self.assertEqual(made.call_count, 1)
            self.assertFalse(self.runner.pending)

    def test_a_calendar_tile_drawn_before_the_forest_still_keeps_the_main_payload(self):
        html = panel._panel_html(show_forest=False, root=panel.CALENDAR_ROOT, share=True, stale=True)
        self.assertFalse(shown(html)["showForest"])  # (the calendar tile's view)
        with open(state.PANEL_PATH, encoding="utf-8") as f:
            kept = json.load(f)
        self.assertEqual((kept["args"], kept["payload"]["showForest"]), ([None, False, True], True))

    def test_a_deck_s_panel_warms_before_drawing_and_is_persisted_among_recent_decks(self):
        reset(CARDS, current_deck=10)
        mw.state = "overview"
        with mock.patch.object(panel, "payload", wraps=panel.payload) as made:
            first = types.SimpleNamespace(table="")
            panel.on_overview(None, first)
            self.assertIn("af-skeleton", first.table)  # (a neutral placeholder at once; no forest built on the GUI thread)
            self.assertNotIn("-data", first.table)
            self.assertEqual(made.call_count, 0)
            self.assertEqual(len(self.runner.pending), 1)
            self.finish_warm_tasks()
            self.assertEqual(made.call_count, 1)  # (from the warm caches, as the redraw swaps it in)
            self.assertTrue(self.overview_web.evaluated)
            second = types.SimpleNamespace(table="")
            panel.on_overview(None, second)
            self.assertEqual(made.call_count, 1)
        self.assertEqual((shown(second.table)["deckId"], shown(second.table)["highlight"]), (10, True))
        self.assertFalse(os.path.exists(state.PANEL_PATH))
        self.assertTrue(os.path.exists(state.PANEL_DECKS_PATH))
        with open(state.PANEL_DECKS_PATH, encoding="utf-8") as f:
            kept = json.load(f)
        self.assertEqual(kept["schema"], panel_cache.SCHEMA)
        self.assertEqual([e["args"] for e in kept["entries"]], [[10, True, True]])
        self.assertEqual(kept["entries"][0]["payload"]["deckId"], 10)

    def test_a_recent_deck_payload_is_drawn_at_once_next_session(self):
        reset(CARDS, current_deck=10)
        mw.state = "overview"
        panel.on_overview(None, types.SimpleNamespace(table=""))
        self.finish_warm_tasks()
        # (a fresh process: memory empty, panel_decks.json left)
        panel_cache.forget()
        payload_module._forest_cache.clear()
        payload_module._logs.clear()
        payload_module._answer_times.clear()
        payload_module._finished_cache.clear()
        payload_module._deep.clear()
        payload_module.forget_remembered()
        panel._shared.clear()
        panel._warming.clear()
        panel._warmed.clear()
        with mock.patch.object(panel, "payload", wraps=panel.payload) as made:
            content = types.SimpleNamespace(table="")
            panel.on_overview(None, content)
            self.assertNotIn("af-skeleton", content.table)  # (the persisted deck payload at once)
            self.assertEqual(shown(content.table)["deckId"], 10)
            self.assertEqual(made.call_count, 0)
            self.assertEqual(len(self.runner.pending), 1)  # (and a fresh warm in the background)
            self.finish_warm_tasks()
            self.assertEqual(made.call_count, 1)
        self.assertTrue(self.overview_web.evaluated)

    def test_prewarm_current_deck_warms_in_the_background_for_the_opened_deck(self):
        reset(CARDS, current_deck=10)
        mw.state = "review"
        with mock.patch.object(panel, "payload", wraps=panel.payload) as made:
            panel.prewarm_current_deck()
            self.assertEqual(made.call_count, 0)
            self.assertEqual(len(self.runner.pending), 1)
            panel.prewarm_current_deck()  # (a second profile signal does not start a second warm)
            self.assertEqual(len(self.runner.pending), 1)
            self.finish_warm_tasks()
            self.assertEqual(made.call_count, 0)  # (not showing the deck screen: no redraw)
            self.assertEqual(len(panel._warmed), 1)
            mw.state = "overview"
            content = types.SimpleNamespace(table="")
            panel.on_overview(None, content)
            self.assertNotIn("af-skeleton", content.table)
            self.assertEqual(shown(content.table)["deckId"], 10)
            self.assertEqual(made.call_count, 1)  # (built cheaply from the warm caches)
            self.assertFalse(self.runner.pending)

    def test_prewarm_on_the_deck_list_coalesces_with_the_main_warm(self):
        reset(CARDS, current_deck=10)
        self.render_list()
        # (a fresh process: the last session's main payload on disk, the caches empty)
        panel_cache.forget()
        payload_module._forest_cache.clear()
        payload_module._logs.clear()
        payload_module._answer_times.clear()
        payload_module._finished_cache.clear()
        payload_module._deep.clear()
        payload_module.forget_remembered()
        panel._shared.clear()
        panel._warming.clear()
        panel._warmed.clear()
        with mock.patch.object(panel, "payload", wraps=panel.payload) as made:
            panel.prewarm_current_deck()
            self.assertEqual(list(panel._warming), [(None, False, True)])
            self.assertEqual(len(self.runner.pending), 1)
            stale = self.render_list()
            self.assertEqual(stale["stats"]["trees"], 2)
            self.assertEqual(len(self.runner.pending), 1)  # (the deck list reuses the same warm)
            self.assertEqual(made.call_count, 0)
            self.finish_warm_tasks()
            self.assertEqual(made.call_count, 1)
        self.assertEqual(list(panel._warming), [])
        self.assertFalse(self.runner.pending)

    def test_prewarm_skips_a_filtered_deck(self):
        reset(CARDS, current_deck=30)
        mw.state = "review"
        panel.prewarm_current_deck()
        self.assertFalse(self.runner.pending)

    def test_a_deck_screen_opened_during_a_warm_starts_its_own_warm_at_once(self):
        self.render_list()
        add_card(3, 2)
        # (a fresh process: the last session's main payload on disk, the caches empty)
        panel_cache.forget()
        payload_module._forest_cache.clear()
        payload_module._logs.clear()
        payload_module._answer_times.clear()
        payload_module._finished_cache.clear()
        payload_module._deep.clear()
        payload_module.forget_remembered()
        panel._shared.clear()
        panel._warming.clear()
        panel._warmed.clear()
        reads, builds = [], []
        read_all = payload_module.study_log.ReviewLog._read_all
        build_forest = payload_module.forest_data.build_forest

        def count_reads(log_, *args, **kwargs):
            reads.append(1)
            return read_all(log_, *args, **kwargs)

        def count_builds(*args, **kwargs):
            builds.append(1)
            return build_forest(*args, **kwargs)

        with mock.patch.object(payload_module.study_log.ReviewLog, "_read_all", count_reads), \
                mock.patch.object(payload_module.forest_data, "build_forest", count_builds), \
                mock.patch.object(panel, "payload", wraps=panel.payload) as made:
            # (the main deck list's warm starts reading the cold caches)
            self.assertEqual(self.render_list()["stats"]["trees"], 2)
            self.assertEqual(len(self.runner.pending), 1)
            # deck 10 opens while that warm is still running: it starts its own copy and warm
            # at once (not waiting for the whole main forest's calendar queries), drawing a
            # neutral skeleton meanwhile rather than the main forest's data
            mw.state = "overview"
            mw.col.decks.current_id = 10
            content = types.SimpleNamespace(table="")
            panel.on_overview(None, content)
            self.assertIn("af-skeleton", content.table)
            self.assertNotIn("-data", content.table)
            self.assertEqual(len(self.runner.pending), 2)
            # (the deck's warm finishes first, off its own copy, while the main warm is pending)
            deck_copy = self.runner.pending.pop(1)
            self.assertTrue(deck_copy.uses_collection)
            deck_copy.run(threaded=True)
            self.assertIsNone(deck_copy.future.exception())
            deck_copy.finish()
            deck_warm = self.runner.pending.pop(1)
            self.assertFalse(deck_warm.uses_collection)
            deck_warm.run(threaded=True)
            self.assertIsNone(deck_warm.future.exception())
            deck_warm.finish()
            self.assertEqual(made.call_count, 1)  # (the redraw, from the deck's warm caches)
            self.assertTrue(self.overview_web.evaluated)
            again = types.SimpleNamespace(table="")
            panel.on_overview(None, again)
            self.assertEqual(shown(again.table)["deckId"], 10)
            self.assertEqual(made.call_count, 1)
            # (the main deck list's warm is still running and finishes on its own)
            self.assertEqual(len(self.runner.pending), 1)
            self.finish_warm_tasks()
            self.assertEqual(len(self.runner.pending), 0)
        self.assertEqual((len(reads), len(builds)), (2, 2))  # (one cold read for each warm)

    def test_a_deck_screen_shows_a_neutral_skeleton_while_it_warms_in_the_background(self):
        mw.addonManager.config = dict(mw.addonManager.config, layout="one_beside")
        self.render_list()
        add_card(3, 2)
        # (a fresh process: the last session's main payload on disk, the caches empty)
        panel_cache.forget()
        payload_module._forest_cache.clear()
        payload_module._logs.clear()
        payload_module._answer_times.clear()
        payload_module._finished_cache.clear()
        payload_module._deep.clear()
        payload_module.forget_remembered()
        panel._shared.clear()
        panel._warming.clear()
        panel._warmed.clear()
        self.render_list()  # (draws panel.json, starts the main deck list's warm)
        self.finish_warm_tasks()  # (the main deck list's copy and warm)
        self.assertFalse(self.runner.pending)
        mw.state = "overview"
        mw.col.decks.current_id = 10
        with mock.patch.object(panel, "payload", wraps=panel.payload) as made, \
                mock.patch.object(payload_module.forest_data, "build_forest", side_effect=AssertionError("built synchronously")):
            content = types.SimpleNamespace(table="")
            panel.on_overview(None, content)
            self.assertEqual(made.call_count, 0)  # (no deck build on the GUI thread)
            self.assertEqual(len(self.runner.pending), 1)  # (its own warm starts in the background)
            self.assertIn('class="af-panel af-skeleton"', content.table)
            self.assertNotIn("-data", content.table)  # (never the main panel's forest or heatmap)
            self.assertEqual(content.table.count("af-skeleton-block"), 2)
            self.assertIn("af-skeleton-scene", content.table)
            self.assertIn("af-skeleton-cal", content.table)
            self.finish_warm_tasks()  # (deck 10's copy and warm)
            self.assertEqual(made.call_count, 1)
            self.assertTrue(self.overview_web.evaluated)
            again = types.SimpleNamespace(table="")
            panel.on_overview(None, again)
            self.assertEqual(shown(again.table)["deckId"], 10)
            self.assertTrue(shown(again.table)["highlight"])

    def test_a_deck_skeleton_takes_the_panel_and_calendar_sizes_from_the_settings(self):
        # (no collection reads: the panel width, forest 2:1, calendar width/height and order all
        # come from the settings, as core.js AF.panelWidth and web/calendar/size.js lay them out)
        html = panel._skeleton_html("r", True, True, {})
        self.assertIn('class="af-panel af-skeleton"', html)
        self.assertIn("max-width:824px;--af-forest-w:800px", html)  # (Forest width 800 + 24px padding)
        self.assertIn("width:85%", html)
        self.assertIn("height:150px", html)  # (Timeline, More months)
        self.assertLess(html.index("af-skeleton-forest"), html.index("af-skeleton-cal-wrap"))
        fixed = panel._skeleton_html("r", True, True, {"max_width": 600, "calendar_width": "fixed"})
        self.assertIn("max-width:704px;--af-forest-w:600px", fixed)  # (Fixed 680 + padding)
        self.assertIn("width:680px", fixed)
        full = panel._skeleton_html("r", True, True, {"calendar_width": "full", "calendar": "by_year"})
        self.assertIn("max-width:none", full)
        self.assertIn("padding-bottom:calc(15.82% + 45px)", full)  # (By year stretches with the width)
        heat_first = panel._skeleton_html("r", True, True, {"layout_first": "heatmap"})
        self.assertIn("af-cal-first", heat_first)
        self.assertLess(heat_first.index("af-skeleton-cal-wrap"), heat_first.index("af-skeleton-forest"))
        cal_only = panel._skeleton_html("r", False, True, {})
        self.assertIn("af-skeleton-cal-only", cal_only)
        self.assertNotIn("af-skeleton-forest", cal_only)
        no_cal = panel._skeleton_html("r", True, True, {"calendar_decks": False})
        self.assertNotIn("af-skeleton-cal-wrap", no_cal)
        behind = panel._skeleton_html("r", True, True, {"layout": "behind"})
        self.assertIn("af-skeleton-behind", behind)
        self.assertNotIn("af-skeleton-forest", behind)

    def test_a_dry_warm_leaves_state_news_and_collection_config_alone(self):
        # (the first draw normally makes news.json, saves state and logs today's scenery)
        self.assertFalse(os.path.exists(state.STATE_PATH))
        self.assertFalse(os.path.exists(addon.news.NEWS_PATH))
        self.assertEqual(mw.col.conf, {})
        cfg, changed = payload_module.effective_config(), scope.changes()
        prepared = self.prepared_warm(None, False, True, cfg, changed)
        result, errors = {}, []

        def work():
            try:
                result["warmed"] = payload_module.run_warm(prepared)
            except BaseException as e:
                errors.append(e)

        thread = threading.Thread(target=work)
        thread.start()
        thread.join()
        self.assertEqual(errors, [])
        self.assertTrue(result["warmed"]["layers"])
        self.assertFalse(os.path.exists(state.STATE_PATH))
        self.assertFalse(os.path.exists(addon.news.NEWS_PATH))
        self.assertFalse(os.path.exists(state.PANEL_PATH))
        self.assertFalse(os.path.exists(state.PANEL_DECKS_PATH))
        self.assertEqual(mw.col.conf, {})
        self.assertEqual(payload_module._forest_cache, {})
        self.assertEqual(state.snapshot_remembered(), {})

    def test_a_warm_builds_in_copies_and_take_warm_is_what_updates_the_caches(self):
        payload_module.payload()  # fill the ordinary caches and remembered answers
        forest_before = list(payload_module._forest_cache.items())
        logs_before = list(payload_module._logs.items())
        times_before = list(payload_module._answer_times.items())
        finished_before = list(payload_module._finished_cache.items())
        remembered_before = state.snapshot_remembered()
        strikes_before = dict(addon.events_state._strikes)
        state_bytes = read_bytes(state.STATE_PATH)
        news_bytes = read_bytes(addon.news.NEWS_PATH)
        conf_before = dict(mw.col.conf)
        add_card(3, 2)
        prepared = self.prepared_warm(None, False, True, payload_module.effective_config(), scope.changes())
        result, errors = {}, []

        def work():
            try:
                result["warmed"] = payload_module.run_warm(prepared)
            except BaseException as e:
                errors.append(e)

        thread = threading.Thread(target=work)
        thread.start()
        thread.join()
        self.assertEqual(errors, [])
        # the warm read and built into its own copies; the GUI thread's caches are untouched
        self.assertEqual(list(payload_module._forest_cache.items()), forest_before)
        self.assertEqual(list(payload_module._logs.items()), logs_before)
        self.assertEqual(list(payload_module._answer_times.items()), times_before)
        self.assertEqual(list(payload_module._finished_cache.items()), finished_before)
        self.assertEqual(state.snapshot_remembered(), remembered_before)
        self.assertEqual(addon.events_state._strikes, strikes_before)
        self.assertEqual(read_bytes(state.STATE_PATH), state_bytes)
        self.assertEqual(read_bytes(addon.news.NEWS_PATH), news_bytes)
        self.assertEqual(mw.col.conf, conf_before)
        self.assertEqual(len(payload_module._forest_cache[None][1]["trees"]), 2)
        self.assertEqual(len(result["warmed"]["layers"]["forest"][None][1]["trees"]), 3)
        # and taking it up gives the GUI thread the warmed caches
        payload_module.take_warm(result["warmed"])
        self.assertEqual(len(payload_module._forest_cache[None][1]["trees"]), 3)


class PanelCacheStoreTests(unittest.TestCase):
    def setUp(self):
        reset()
        panel_cache.forget(remove_file=True)
        self.addCleanup(panel_cache.forget)
        self.addCleanup(panel_cache.forget, True)

    def test_a_persisted_entry_loads_from_disk_and_must_match_args_and_compat(self):
        args = (None, False, True)
        panel_cache.save(args, "compat", "fresh", {"stats": {"trees": 2}}, persist=True)
        with open(state.PANEL_PATH, encoding="utf-8") as f:
            whole = json.load(f)
        self.assertEqual((whole["schema"], whole["args"], whole["compat"], whole["fresh"]), (panel_cache.SCHEMA, [None, False, True], "compat", "fresh"))
        panel_cache.forget()  # (the memory entry goes, the file stays)
        entry = panel_cache.lookup(args, "compat")
        self.assertEqual((entry["payload"]["stats"]["trees"], entry["fresh"], entry["from_disk"]), (2, "fresh", True))
        self.assertIsNone(panel_cache.lookup((10, True, True), "compat"))
        self.assertIsNone(panel_cache.lookup(args, "another"))

    def test_a_malformed_persisted_file_is_ignored(self):
        good = {"schema": panel_cache.SCHEMA, "compat": "c", "fresh": "f", "payload": {"a": 1}, "args": [None, False, True]}
        bad = [
            "[]", "not json", json.dumps(dict(good, schema=0)), json.dumps(dict(good, compat=3)),
            json.dumps(dict(good, payload=[])), json.dumps(dict(good, args=[None, "no", True])),
            json.dumps(dict(good, args=[True, False, True])), json.dumps(dict(good, args=[None, False])),
        ]
        for text in bad:
            with open(state.PANEL_PATH, "w", encoding="utf-8") as f:
                f.write(text)
            panel_cache.forget()
            self.assertIsNone(panel_cache.lookup((None, False, True), "c"), text)

    def test_recent_deck_entries_are_persisted_kept_to_the_cap_and_oldest_goes(self):
        for did in range(1, panel_cache.DECKS_KEPT + 2):
            panel_cache.save((did, True, True), "c", f"f{did}", {"deck": did}, persist="deck")
        self.assertFalse(os.path.exists(state.PANEL_PATH))
        with open(state.PANEL_DECKS_PATH, encoding="utf-8") as f:
            whole = json.load(f)
        self.assertEqual(whole["schema"], panel_cache.SCHEMA)
        self.assertEqual([e["args"][0] for e in whole["entries"]],
                         list(range(2, panel_cache.DECKS_KEPT + 2)))
        panel_cache.forget()  # (memory empty, the file left)
        self.assertIsNone(panel_cache.lookup((1, True, True), "c"))
        entry = panel_cache.lookup((2, True, True), "c")
        self.assertEqual((entry["payload"]["deck"], entry["fresh"], entry["from_disk"]), (2, "f2", True))
        self.assertIsNone(panel_cache.lookup((2, True, True), "another"))

    def test_a_malformed_deck_file_is_ignored(self):
        good = {"schema": panel_cache.SCHEMA, "compat": "c", "fresh": "f", "payload": {"a": 1}, "args": [10, True, True]}
        bad = [
            "[]", "not json", json.dumps({"schema": panel_cache.SCHEMA, "entries": "no"}),
            json.dumps({"schema": panel_cache.SCHEMA, "entries": [dict(good, schema=0)]}),
            json.dumps({"schema": panel_cache.SCHEMA, "entries": [dict(good, args=[None, False, True])]}),
            json.dumps({"schema": panel_cache.SCHEMA, "entries": [dict(good, payload=[])]}),
        ]
        for text in bad:
            with open(state.PANEL_DECKS_PATH, "w", encoding="utf-8") as f:
                f.write(text)
            panel_cache.forget()
            self.assertIsNone(panel_cache.lookup((10, True, True), "c"), text)

    def test_an_unwritable_deck_file_loses_only_the_persisted_copy_and_is_logged_once(self):
        args = (10, True, True)
        with mock.patch.object(panel_cache, "save_json", side_effect=OSError("read-only")) as save, \
                mock.patch.object(panel_cache, "log") as logged:
            panel_cache.save(args, "c", "f", {"deck": 1}, persist="deck")
            panel_cache.save(args, "c", "f", {"deck": 2}, persist="deck")
        self.assertEqual(save.call_count, 2)
        logged.assert_called_once()
        self.assertEqual(panel_cache.lookup(args, "c")["payload"], {"deck": 2})  # (memory still kept)

    def test_a_non_persisted_entry_stays_only_in_memory(self):
        args = (None, False, True)
        panel_cache.save(args, "compat", "fresh", {"a": 1}, persist=False)
        self.assertFalse(os.path.exists(state.PANEL_PATH))
        self.assertEqual(panel_cache.lookup(args, "compat")["payload"], {"a": 1})

    def test_an_unwritable_file_loses_only_the_persisted_copy_and_is_logged_once(self):
        args = (None, False, True)
        with mock.patch.object(panel_cache, "save_json", side_effect=OSError("read-only")) as save, \
                mock.patch.object(panel_cache, "log") as logged:
            panel_cache.save(args, "compat", "fresh", {"a": 1}, persist=True)
            panel_cache.save(args, "compat", "fresh", {"a": 2}, persist=True)
        self.assertEqual(save.call_count, 2)
        logged.assert_called_once()
        self.assertEqual(panel_cache.lookup(args, "compat")["payload"], {"a": 2})  # (memory still kept)

    def test_forgetting_with_remove_file_takes_the_persisted_ones_too(self):
        args = (None, False, True)
        panel_cache.save(args, "compat", "fresh", {"a": 1}, persist=True)
        panel_cache.save((10, True, True), "compat", "fresh", {"a": 2}, persist="deck")
        self.assertTrue(os.path.exists(state.PANEL_PATH))
        self.assertTrue(os.path.exists(state.PANEL_DECKS_PATH))
        panel_cache.forget(remove_file=True)
        self.assertFalse(os.path.exists(state.PANEL_PATH))
        self.assertFalse(os.path.exists(state.PANEL_DECKS_PATH))
        self.assertIsNone(panel_cache.lookup(args, "compat"))
        self.assertIsNone(panel_cache.lookup((10, True, True), "compat"))


if __name__ == "__main__":
    unittest.main()
