"""A read-only view of the collection for a background forest warm.

The warm runs off Anki's collection executor, so it must not call mw.col or its backend from
the task thread. prepare_warm takes this snapshot on the GUI thread: the small metadata the
payload reads (decks, notetype headings, the scheduler's day and the collection config) and a
separate read-only SQLite connection for its queries. Modules that read collection data go
through current(), which gives the snapshot on a warm thread and mw.col everywhere else."""

from __future__ import annotations

import copy
import os
import sqlite3
import threading
import types
from contextlib import contextmanager
from pathlib import Path

from aqt import mw

from . import marks

_local = threading.local()


def current():
    """mw.col, or the snapshot a background warm is reading from on this thread."""
    view = getattr(_local, "view", None)
    return mw.col if view is None else view


@contextmanager
def using(view):
    """Use `view` for collection reads on this thread until the block leaves."""
    previous = getattr(_local, "view", None)
    _local.view = view
    try:
        yield view
    finally:
        _local.view = previous


class _SQLiteReader:
    """Anki db's read-only methods over a separate SQLite connection."""

    def __init__(self, con: sqlite3.Connection):
        self._con = con

    def all(self, sql, *args):
        return self._con.execute(sql, args).fetchall()

    def scalar(self, sql, *args):
        row = self._con.execute(sql, args).fetchone()
        return row[0] if row else None

    def list(self, sql, *args):
        return [row[0] for row in self._con.execute(sql, args).fetchall()]

    def first(self, sql, *args):
        return self._con.execute(sql, args).fetchone()

    def close(self) -> None:
        try:
            self._con.close()
        except sqlite3.Error:
            pass


class _ProxyReader:
    """A stand-in collection's in-memory DB, which has no file to open read-only."""

    def __init__(self, db):
        self._db = db

    def all(self, sql, *args):
        return self._db.all(sql, *args)

    def scalar(self, sql, *args):
        return self._db.scalar(sql, *args)

    def list(self, sql, *args):
        if hasattr(self._db, "list"):
            return self._db.list(sql, *args)
        return [row[0] for row in self._db.all(sql, *args)]

    def first(self, sql, *args):
        if hasattr(self._db, "first"):
            return self._db.first(sql, *args)
        rows = self._db.all(sql, *args)
        return rows[0] if rows else None

    def close(self) -> None:
        pass


def _read_only_connection(path: str) -> sqlite3.Connection:
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, check_same_thread=False, timeout=1.0, isolation_level=None)
    try:
        con.execute("pragma query_only = on")
        con.execute("pragma schema_version").fetchone()
    except Exception:
        con.close()
        raise
    return con


def _reader_for(col):
    path = getattr(col, "path", None)
    if isinstance(path, (str, os.PathLike)) and path and os.path.isfile(os.fspath(path)):
        return _SQLiteReader(_read_only_connection(os.fspath(path)))
    db = getattr(col, "db", None)
    raw = getattr(db, "con", None)
    if isinstance(raw, sqlite3.Connection):
        try:
            paths = [row[2] for row in raw.execute("pragma database_list").fetchall()]
        except sqlite3.Error:
            paths = []
        if not any(paths):  # (a test stand-in's in-memory database)
            return _ProxyReader(db)
    raise OSError("collection database is not readable from a snapshot")


def _name_ids(items):
    found = []
    for item in items:
        if isinstance(item, dict):
            item_id, item_name = item["id"], item["name"]
        else:
            item_id, item_name = item.id, item.name
        found.append(types.SimpleNamespace(id=int(item_id), name=str(item_name)))
    return tuple(found)


class _DecksView:
    def __init__(self, all_decks, real_ids):
        self._all = all_decks
        self._by_id = {deck.id: deck.name for deck in all_decks}
        self._by_name = {}
        for deck in all_decks:
            self._by_name.setdefault(deck.name, deck.id)
        self._real_ids = frozenset(real_ids)

    def all_names_and_ids(self, include_filtered: bool = True):
        if include_filtered:
            return self._all
        return tuple(deck for deck in self._all if deck.id in self._real_ids)

    def id_for_name(self, name: str):
        return self._by_name.get(name)

    def name_if_exists(self, did):
        try:
            return self._by_id.get(int(did))
        except (TypeError, ValueError):
            return None

    def deck_and_child_ids(self, did):
        did = int(did)
        name = self._by_id[did]  # (a KeyError if the deck is gone, as Anki raises)
        prefix = name + "::"
        return [deck.id for deck in self._all if deck.name == name or deck.name.startswith(prefix)]


class _ModelsView:
    def __init__(self, names):
        self._names = names
        self._by_name = {}
        for model in names:
            self._by_name.setdefault(model.name, model.id)

    def all_names_and_ids(self):
        return self._names

    def by_name(self, name: str):
        model_id = self._by_name.get(name)
        return {"id": model_id} if model_id is not None else None


def _decks_snapshot(col):
    decks = getattr(col, "decks", None)
    if decks is None:
        raise AttributeError("collection has no decks")
    all_decks = _name_ids(decks.all_names_and_ids(include_filtered=True))
    real_ids = {int(deck.id) for deck in decks.all_names_and_ids(include_filtered=False)}
    return _DecksView(all_decks, real_ids)


def _models_snapshot(col):
    models = getattr(col, "models", None)
    if models is None:
        return None
    try:
        return _ModelsView(_name_ids(models.all_names_and_ids()))
    except AttributeError:  # (an older Anki with only all())
        try:
            return _ModelsView(_name_ids(models.all()))
        except Exception:
            return None


def _sched_snapshot(col):
    sched = getattr(col, "sched", None)
    attrs = {}
    if sched is not None:
        if hasattr(sched, "today"):
            attrs["today"] = sched.today
        if hasattr(sched, "day_cutoff"):
            attrs["day_cutoff"] = sched.day_cutoff
        elif hasattr(sched, "dayCutoff"):
            attrs["dayCutoff"] = sched.dayCutoff
    return types.SimpleNamespace(**attrs)


def _config_snapshot(col):
    try:
        return {marks.KEY: copy.deepcopy(col.get_config(marks.KEY, []))}
    except Exception:
        return {marks.KEY: []}


class _Snapshot:
    def __init__(self, path, db, decks, models, sched, config):
        self.path = path
        self.db = db
        self.decks = decks
        self.models = models
        self.sched = sched
        self._config = config
        self._closed = False

    def get_config(self, key: str, default=None):
        if key in self._config:
            return copy.deepcopy(self._config[key])
        return copy.deepcopy(default)

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self.db.close()


def capture(col) -> _Snapshot:
    """Take the collection metadata and a separate read-only DB reader on the GUI thread."""
    db = None
    try:
        db = _reader_for(col)
        raw_path = getattr(col, "path", None)
        path = raw_path if raw_path else id(col)
        decks = _decks_snapshot(col)
        models = _models_snapshot(col)
        sched = _sched_snapshot(col)
        config = _config_snapshot(col)
    except Exception:
        if db is not None:
            db.close()
        raise
    return _Snapshot(path, db, decks, models, sched, config)
