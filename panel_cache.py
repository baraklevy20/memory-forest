"""The deck list's last payload and the payload caches, for drawing a panel at once and
working out the fresh one in the background (issue #22).

The first draw of a session (or after a change) shows the payload kept from last time,
if it is for the same profile, collection, config and language, while payload.prepare_warm
and payload.run_warm read the collection afresh on a task thread; when that is done the
panel is swapped to it. The main deck list's payload is kept in user_files/panel.json
between sessions, and the most recent deck screens' in user_files/panel_decks.json."""

from __future__ import annotations

import hashlib
import json
import os

from . import state
from .state import log
from .store import load_json, save_json

# bump when the payload's shape changes in a way an old file cannot be read as
SCHEMA = 1
# how many recent deck screens' payloads panel_decks.json keeps (the oldest goes first)
DECKS_KEPT = 6
# the entries drawn this session, by (deck id, highlight, show forest)
_entries: dict = {}
# the persisted main-deck-list entry, read once; None until then: {"missing": True} if none/useless
_disk: dict | None = None
# the persisted deck-screen entries, read once: {args: entry}; None until then
_decks_disk: dict | None = None
_save_failed = False
_deck_save_failed = False


def stamp(value) -> str:
    """A short digest of a key, so two payloads' keys can be compared as strings."""
    data = json.dumps(value, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _valid_args(args) -> bool:
    if not isinstance(args, (list, tuple)) or len(args) != 3:
        return False
    did, highlight, show_forest = args
    return ((did is None or (isinstance(did, int) and not isinstance(did, bool)))
            and isinstance(highlight, bool) and isinstance(show_forest, bool))


def _entry_from_disk(raw) -> dict | None:
    if (isinstance(raw, dict) and raw.get("schema") == SCHEMA and isinstance(raw.get("compat"), str)
            and isinstance(raw.get("fresh"), str) and isinstance(raw.get("payload"), dict)
            and _valid_args(raw.get("args"))):
        return {"schema": SCHEMA, "compat": raw["compat"], "fresh": raw["fresh"],
                "payload": raw["payload"], "args": tuple(raw["args"]), "from_disk": True}
    return None


def _for_disk(entry: dict) -> dict:
    return {"schema": SCHEMA, "compat": entry["compat"], "fresh": entry["fresh"],
            "payload": entry["payload"], "args": list(entry["args"])}


def _read_disk() -> dict | None:
    global _disk
    if _disk is None:
        entry = _entry_from_disk(load_json(state.PANEL_PATH))
        _disk = entry if entry is not None else {"missing": True}
    return None if _disk.get("missing") else _disk


def _read_decks_disk() -> dict:
    global _decks_disk
    if _decks_disk is None:
        whole = load_json(state.PANEL_DECKS_PATH)
        found = {}
        if whole.get("schema") == SCHEMA and isinstance(whole.get("entries"), list):
            for raw in whole["entries"]:
                entry = _entry_from_disk(raw)
                if entry is not None and entry["args"][0] is not None:
                    found.pop(entry["args"], None)
                    found[entry["args"]] = entry
        _decks_disk = found
    return _decks_disk


def lookup(args: tuple, compat: str) -> dict | None:
    """The entry for `args` if its collection/config/language match `compat`; its `fresh`
    says whether it is up to date (a persisted one is always stale: the page has a session
    to catch up on), and `from_disk` that it came from panel.json or panel_decks.json."""
    kept = _entries.get(args)
    if kept is not None and kept["compat"] == compat:
        return kept
    disk = _read_disk()
    if disk is not None and disk["args"] == args and disk["compat"] == compat:
        _entries[args] = disk
        return disk
    if args[0] is not None:
        deck = _read_decks_disk().get(args)
        if deck is not None and deck["compat"] == compat:
            _entries[args] = deck
            return deck
    return None


def save(args: tuple, compat: str, fresh: str, payload: dict, persist=False) -> None:
    """Keep `payload` for the next draw; `persist` True or "main" also writes the main deck
    list's panel.json, and "deck" the recent deck screens' panel_decks.json."""
    global _disk, _decks_disk, _save_failed, _deck_save_failed
    entry = {"schema": SCHEMA, "compat": compat, "fresh": fresh, "payload": payload, "args": tuple(args)}
    _entries[entry["args"]] = entry
    if persist is True or persist == "main":
        try:
            save_json(state.PANEL_PATH, _for_disk(entry))
        except OSError:
            if not _save_failed:
                _save_failed = True
                log(f"could not save {state.PANEL_PATH}")
        else:
            _save_failed = False
            _disk = {"missing": True}  # (the memory entry is the current one; no need to read it back)
    elif persist == "deck" and entry["args"][0] is not None:
        kept = dict(_read_decks_disk())
        kept.pop(entry["args"], None)
        kept[entry["args"]] = entry
        while len(kept) > DECKS_KEPT:
            kept.pop(next(iter(kept)))
        try:
            save_json(state.PANEL_DECKS_PATH, {"schema": SCHEMA, "entries": [_for_disk(e) for e in kept.values()]})
        except OSError:
            if not _deck_save_failed:
                _deck_save_failed = True
                log(f"could not save {state.PANEL_DECKS_PATH}")
        else:
            _deck_save_failed = False
            _decks_disk = {a: dict(e, from_disk=True) for a, e in kept.items()}


def forget(remove_file: bool = False) -> None:
    """Let every entry (and the persisted ones, when `remove_file`) go: a collection opened in
    place of the one before may have the same profile and path."""
    global _disk, _decks_disk, _save_failed, _deck_save_failed
    _entries.clear()
    _disk = None
    _decks_disk = None
    _save_failed = False
    _deck_save_failed = False
    if remove_file:
        for path in (state.PANEL_PATH, state.PANEL_DECKS_PATH):
            try:
                os.remove(path)
            except OSError:
                pass
