"""The deck list's last payload and the payload caches, for drawing a panel at once and
working out the fresh one in the background (issue #22).

The first draw of a session (or after a change) shows the payload kept from last time,
if it is for the same profile, collection, config and language, while payload.prepare_warm
and payload.run_warm read the collection afresh on a task thread; when that is done the
panel is swapped to it. The main deck list's payload is also kept in
user_files/panel.json between sessions."""

from __future__ import annotations

import hashlib
import json
import os

from . import state
from .state import log
from .store import load_json, save_json

# bump when the payload's shape changes in a way an old file cannot be read as
SCHEMA = 1
# the entries drawn this session, by (deck id, highlight, show forest)
_entries: dict = {}
# the persisted main-deck-list entry, read once; None until then: {"missing": True} if none/useless
_disk: dict | None = None
_save_failed = False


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


def _read_disk() -> dict | None:
    global _disk
    if _disk is None:
        whole = load_json(state.PANEL_PATH)
        if (whole.get("schema") == SCHEMA and isinstance(whole.get("compat"), str)
                and isinstance(whole.get("fresh"), str) and isinstance(whole.get("payload"), dict)
                and _valid_args(whole.get("args"))):
            _disk = {"schema": SCHEMA, "compat": whole["compat"], "fresh": whole["fresh"],
                     "payload": whole["payload"], "args": tuple(whole["args"]), "from_disk": True}
        else:
            _disk = {"missing": True}
    return None if _disk.get("missing") else _disk


def lookup(args: tuple, compat: str) -> dict | None:
    """The entry for `args` if its collection/config/language match `compat`; its `fresh`
    says whether it is up to date (a persisted one is always stale: the page has a session
    to catch up on), and `from_disk` that it came from panel.json."""
    kept = _entries.get(args)
    if kept is not None and kept["compat"] == compat:
        return kept
    disk = _read_disk()
    if disk is not None and disk["args"] == args and disk["compat"] == compat:
        _entries[args] = disk
        return disk
    return None


def save(args: tuple, compat: str, fresh: str, payload: dict, persist: bool = False) -> None:
    """Keep `payload` for the next draw, and the main deck list's in panel.json."""
    global _disk, _save_failed
    entry = {"schema": SCHEMA, "compat": compat, "fresh": fresh, "payload": payload, "args": tuple(args)}
    _entries[entry["args"]] = entry
    if not persist:
        return
    try:
        save_json(state.PANEL_PATH, entry)
    except OSError:
        if not _save_failed:
            _save_failed = True
            log(f"could not save {state.PANEL_PATH}")
    else:
        _save_failed = False
        _disk = {"missing": True}  # (the memory entry is the current one; no need to read it back)


def forget(remove_file: bool = False) -> None:
    """Let every entry (and the persisted one, when `remove_file`) go: a collection opened in
    place of the one before may have the same profile and path."""
    global _disk, _save_failed
    _entries.clear()
    _disk = None
    _save_failed = False
    if remove_file:
        try:
            os.remove(state.PANEL_PATH)
        except OSError:
            pass
