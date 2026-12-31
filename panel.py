"""The forest panel on the deck list and on a deck's own screen: its HTML, the scripts it
loads, and redrawing it in place when anything changes."""

from __future__ import annotations

import datetime as _dt
import inspect
import json
import os
import time
import traceback

from aqt import mw
from aqt.qt import QShortcut

from . import bars, heatmap_look, i18n, onigiri, panel_cache, payload as payload_module, snapshot as collection_snapshot
from .catalog import core_scripts, draft_scripts, scenery_files
from .edition import language, manifest
from .payload import payload
from .scope import changes, day_cutoff, excluded_decks
from .state import (
    MAX_WIDTH_DEFAULT,
    MAX_WIDTH_MAX,
    MAX_WIDTH_MIN,
    MODULE,
    _profile,
    calendar_fill,
    calendar_on,
    calendar_view,
    calendar_width,
    clamp_int,
    config,
    layout_first,
    layout_key,
    log,
    shows_on_deck_list,
    shows_on_finished,
)

WEB = f"/_addons/{MODULE}/web"
WEB_DIR = os.path.join(os.path.dirname(__file__), "web")
BOOT = "forest.js"  # mounts straight away, so it goes last of all
# the panel and its data are named after this add-on's folder, so a second copy of it
# (the public edition installed beside this one) draws its own forest, not over this one
ROOT = f"memory-forest-{MODULE}"
# the study calendar in a tile of its own on Onigiri's grid (on_deck_browser_calendar)
CALENDAR_ROOT = ROOT + "-calendar"


def _url(rel: str) -> str:
    """A file's address for the page, with its modification time on the end. Anki's web
    view caches add-on files by address, so without it an updated add-on keeps running
    yesterday's scripts next to today's."""
    try:
        stamp = int(os.path.getmtime(os.path.join(WEB_DIR, rel)))
    except OSError:
        stamp = 0
    return f"{WEB}/{rel}?v={stamp}"


def _main_panel() -> tuple | None:
    """What the deck list shows: (show the forest, show the study calendar), or None for no
    panel at all. Each is a setting of its own, so either may show without the other."""
    cfg = config()
    forest, calendar = shows_on_deck_list(cfg), calendar_on("main", cfg)
    return (forest, calendar) if forest or calendar else None


def _deck_panel(deck: dict) -> tuple | None:
    """What a deck's screen shows: (its deck id, the main forest with that deck lit rather than
    a forest of its own, show the forest), or None for no panel. A filtered deck has none, nor
    does one left out of the forest. With only the calendar showing, the panel is built as the
    lit-up kind: the main forest is kept built, so that costs nothing."""
    cfg = config()
    if deck.get("dyn") or deck["id"] in excluded_decks(cfg):
        return None
    mode = cfg.get("deck_forest_mode", "highlight")
    if mode not in ("highlight", "own", "off"):
        log(f"unknown deck_forest_mode {mode!r}; showing no deck forest")
        mode = "off"
    forest = mode != "off"
    if not forest and not calendar_on("decks", cfg):
        return None
    return deck["id"], mode != "own", forest


# Onigiri's two tiles in one drawing of the deck list: what the first worked out, handed to the
# second rather than worked out again (the whole forest, its events and its heatmap, twice a drawing).
# Taken once, and only a moment after: the next drawing works it out afresh
_shared: dict = {}
SHARE_S = 2.0


# background warm: the copies being worked out, by (deck id, highlight, show forest), and the
# data key each was last worked out for (payload.generation(), the study data, day and cutoff)
_warming: dict = {}
_warmed: dict = {}
_warm_counter = 0
_WARMED_KEPT = 16
_VERSION = manifest().get("human_version") or manifest().get("version")


def _clock() -> str:
    """The hour a payload was drawn in: the scenery follows the time of day, so a payload
    from an earlier hour is stale even when the study data has not moved."""
    return _dt.datetime.now().strftime("%Y-%m-%d %H")


def _collection_identity(col) -> dict:
    """What makes the collection the one a payload was drawn from: stable across ordinary
    startups, different when the collection file is replaced (a backup restored or a .colpkg
    imported over the same path) or its creation time changes."""
    path = getattr(col, "path", None) or id(col)
    file_id = None
    if isinstance(path, (str, os.PathLike)):
        try:
            info = os.stat(path)
            file_id = [info.st_dev, info.st_ino]
        except OSError:  # (a test collection without a file, say)
            pass
    try:
        created = getattr(col, "crt", None)
    except Exception:
        created = None
    return {"path": path, "file": file_id, "created": created}


def _panel_keys(cfg: dict, col, changed) -> tuple[str, str, str]:
    """(compat, data, fresh): `compat` says a cached payload is for this profile, collection,
    config and language; `data` also says it was worked out from the current study data, day
    and cutoff; `fresh` adds the hour it was drawn in. `changed` is scope.changes(), read by
    the caller so a render reads it once."""
    compat = panel_cache.stamp({
        "schema": panel_cache.SCHEMA,
        "module": MODULE,
        "version": _VERSION,
        "profile": _profile(),
        "collection": _collection_identity(col),
        "config": cfg,
        "language": language(cfg) or i18n.anki_lang(),
    })
    data = panel_cache.stamp({
        "compat": compat,
        "generation": payload_module.generation(),
        "changed": changed,
        "cutoff": day_cutoff(col),
        "today": _dt.date.today().isoformat(),
    })
    fresh = panel_cache.stamp({"data": data, "hour": _clock()})
    return compat, data, fresh


def _store_payload(args: tuple, compat: str, data: str, info: dict) -> None:
    """Keep a payload worked out just now for the next drawing of this panel; the main deck
    list's full payload also goes to panel.json and a deck screen's to panel_decks.json for
    the next session."""
    fresh = panel_cache.stamp({"data": data, "hour": _clock()})
    persist = "main" if args == (None, False, True) else ("deck" if args[0] is not None else False)
    panel_cache.save(args, compat, fresh, info, persist=persist)
    _warmed.pop(args, None)  # (it was just worked out in full: no need to do it again)


def _schedule_warm(did: int | None, highlight: bool, show_forest: bool, cfg: dict,
                   compat: str, data: str, changed) -> bool:
    """Read the collection afresh and work out the payload into copies on a task thread.
    Returns whether a task is now running (or already was for this data); False when it could
    not start, so the caller builds synchronously instead. The database is copied in a short
    collection task first (Anki's own connection is exclusively locked), then the heavy warm
    runs off the collection executor against that copy."""
    global _warm_counter
    key = (did, bool(highlight), bool(show_forest))
    current = _warming.get(key)
    if current is not None and current["compat"] == compat and current["data"] == data:
        return True
    # (a different screen's warm is not waited for: opening a deck while the deck list is
    # still reading a cold cache starts the deck's own warm at once, off its own copy, so the
    # deck does not wait behind the whole main forest's calendar queries)
    _warm_counter += 1
    token = _warm_counter
    try:
        prepared = payload_module.prepare_warm(did, key[1], key[2], cfg, changed)
    except Exception:
        log("could not prepare the forest in the background:\n" + traceback.format_exc())
        return False
    _warming[key] = {"token": token, "compat": compat, "data": data}

    def copy_task():
        return collection_snapshot.copy_to_temp(prepared["source"])

    def copy_done(future) -> None:
        now = _warming.get(key)
        if now is None or now["token"] != token:
            try:
                directory, _path = future.result()
            except Exception:
                return
            collection_snapshot.cleanup_copy(directory)
            return
        try:
            directory, db_path = future.result()
        except Exception:
            _warming.pop(key, None)
            payload_module.discard_warm(prepared)
            log("could not copy the collection for the forest in the background:\n" + traceback.format_exc())
            return
        try:
            payload_module.attach_snapshot(prepared, db_path, directory)
        except Exception:
            _warming.pop(key, None)
            payload_module.discard_warm(prepared)
            log("could not open the collection copy for the forest in the background:\n" + traceback.format_exc())
            return

        def task():
            return payload_module.run_warm(prepared)

        def done(finished) -> None:
            _warm_done(key, token, compat, data, finished)

        try:
            # (Anki's collection executor is single-worker: the heavy warm reads its own copy
            # and runs off it, so it never blocks the first deck click behind it.)
            extra = ({"uses_collection": False}
                     if "uses_collection" in inspect.signature(mw.taskman.run_in_background).parameters else {})
            mw.taskman.run_in_background(task, done, **extra)
        except Exception:
            _warming.pop(key, None)
            payload_module.discard_warm(prepared)
            log("could not start preparing the forest in the background:\n" + traceback.format_exc())

    try:
        mw.taskman.run_in_background(copy_task, copy_done)
    except Exception:
        _warming.pop(key, None)
        payload_module.discard_warm(prepared)
        log("could not start copying the collection for the forest in the background:\n" + traceback.format_exc())
        return False
    return True


def _showing(key: tuple) -> bool:
    """Whether the panel `key` (deck id, highlight, show forest) belongs to the screen showing."""
    try:
        if key[0] is None:
            return mw.state == "deckBrowser"
        if mw.state == "overview":
            current_deck = mw.col.decks.current()
            return bool(current_deck and current_deck.get("id") == key[0])
    except Exception:
        pass
    return False


def _warm_done(key: tuple, token: int, compat: str, data: str, future) -> None:
    """A background warm finished on the GUI thread: take up its caches if the collection,
    config, day and study data are still the ones it read for, then redraw the panel if it
    is showing. A clock-tick change (the hour) does not reject it: only the study data does."""
    current = _warming.get(key)
    if current is None or current["token"] != token:
        return  # superseded by a newer warm
    try:
        warmed = future.result()
    except Exception:
        _warming.pop(key, None)
        log("could not prepare the forest in the background:\n" + traceback.format_exc())
        return
    if mw.col is None:
        _warming.pop(key, None)
        return
    try:
        cfg = payload_module.effective_config()
        i18n.set_override(language(cfg))
        changed = changes()
        if changed is None:  # (cannot tell what the collection holds: never take the warm)
            _warming.pop(key, None)
            return
        compat_now, data_now, _fresh = _panel_keys(cfg, mw.col, changed)
    except Exception:
        _warming.pop(key, None)
        log("could not check the forest prepared in the background:\n" + traceback.format_exc())
        return
    if compat_now != compat or data_now != data:
        _warming.pop(key, None)  # the study data (or config, profile or day) moved on meanwhile
        _warmed.pop(key, None)
        if _showing(key):  # (still showing it: work out the current data instead)
            try:
                _schedule_warm(key[0], key[1], key[2], cfg, compat_now, data_now, changed)
            except Exception:
                log("could not prepare the forest in the background:\n" + traceback.format_exc())
        return
    try:
        payload_module.take_warm(warmed)
    except Exception:
        _warming.pop(key, None)
        log("could not take up the forest prepared in the background:\n" + traceback.format_exc())
        return
    _warmed[key] = data
    while len(_warmed) > _WARMED_KEPT:
        _warmed.pop(next(iter(_warmed)))
    _warming.pop(key, None)
    try:
        if _showing(key):
            refresh()
    except Exception:
        log("could not redraw the forest after preparing it:\n" + traceback.format_exc())


def prewarm_current_deck(*_args) -> None:
    """Start the landing screen's warm when a profile opens, in the background: the main
    deck list's forest when Anki opens on the deck browser (sharing the deck list's own
    warm), or the current deck screen's warm otherwise, without reading the collection on
    the GUI thread or waiting for another screen's warm."""
    try:
        if mw.col is None:
            return
        if mw.state == "deckBrowser":
            shows = _main_panel()
            if shows is None:
                return
            did, highlight, show_forest = None, False, shows[0]
        else:
            deck = mw.col.decks.current()
            if not deck:
                return
            shows = _deck_panel(deck)
            if shows is None:
                return
            did, highlight, show_forest = shows
        cfg = payload_module.effective_config()
        changed = changes()
        if changed is None:
            return
        compat, data, _fresh = _panel_keys(cfg, mw.col, changed)
        key = (did, bool(highlight), bool(show_forest))
        if _warmed.get(key) == data:
            return
        _schedule_warm(did, highlight, show_forest, cfg, compat, data, changed)
    except Exception:
        log("could not prepare the deck forest at startup:\n" + traceback.format_exc())


def _payload_for(did: int | None, highlight: bool, show_forest: bool, stale: bool) -> dict | None:
    """payload(), or the cached one for `stale` while a task thread works out the fresh one.
    None when a deck screen has no payload yet and one is being worked out in the background."""
    highlight, show_forest = bool(highlight), bool(show_forest)
    cfg = payload_module.effective_config()
    i18n.set_override(language(cfg))
    col = mw.col
    if col is None:
        return payload(did, highlight, show_forest)
    args = (did, highlight, show_forest)
    changed = changes()
    if changed is None:  # (the collection cannot say: never keep an answer that may be stale)
        return payload(did, highlight, show_forest, _cfg=cfg, _changed=None)
    compat, data, fresh = _panel_keys(cfg, col, changed)
    if not stale:  # an explicit redraw (refresh): work it out now, as it always did
        info = payload(did, highlight, show_forest, _cfg=cfg, _changed=changed)
        _store_payload(args, compat, data, info)
        return info
    entry = panel_cache.lookup(args, compat)
    if entry is None:  # first time, or another profile/config/collection
        if did is not None and _warmed.get(args) != data:
            # A deck screen opens now, without building its forest on the GUI thread; while its
            # own payload warms in the background, show a neutral skeleton (see _panel_html)
            # rather than the main forest and heatmap, which belong to the deck list. The warm
            # redraws it with the deck's own data when it is ready. (A deck screen with no task
            # thread still builds below, as the deck list's first draw always has.)
            if _schedule_warm(did, highlight, show_forest, cfg, compat, data, changed):
                return None
        info = payload(did, highlight, show_forest, _cfg=cfg, _changed=changed)
        _store_payload(args, compat, data, info)
        return info
    if entry.get("fresh") == fresh and not entry.get("from_disk"):
        return entry["payload"]
    if _warmed.get(args) == data:  # its collection reads are already warm: work it out now, cheaply
        info = payload(did, highlight, show_forest, _cfg=cfg, _changed=changed)
        _store_payload(args, compat, data, info)
        return info
    if _schedule_warm(did, highlight, show_forest, cfg, compat, data, changed):
        return entry["payload"]
    info = payload(did, highlight, show_forest, _cfg=cfg, _changed=changed)  # (no task thread: build now)
    _store_payload(args, compat, data, info)
    return info


def _info(did: int | None, highlight: bool, show_forest: bool, share: bool, stale: bool = False) -> dict | None:
    """payload(); with `share`, the other tile drawn in the same pass takes what this one worked out.
    With `stale`, the panel can be drawn from the last payload at once while a task thread works
    out the fresh one (see _payload_for). None when the panel is waiting for a first warm."""
    kept = _shared.pop((did, highlight), None)
    if kept and time.monotonic() - kept[0] < SHARE_S:
        info = kept[1]
    else:
        info = _payload_for(did, highlight, show_forest or share, stale)
        if info is not None and share:
            _shared[(did, highlight)] = (time.monotonic(), info)
    if info is None:
        return None
    # (as payload() has it for the heatmap alone: no forest, and no what's-new note on it; and, with the
    # forest in the tile beside it, no way into the year's recap either: the forest's corner has its card,
    # and a second link here stayed after the card was answered, and opened a second dialog over the first)
    return info if show_forest or info.get("showForest") is False else dict(info, showForest=False, news=None, recap=None)


def _panel_parts(did: int | None = None, highlight: bool = False, show_forest: bool = True,
                 show_calendar: bool = True, root: str = ROOT, share: bool = False,
                 stale: bool = False) -> tuple | None:
    """(element id, data as JSON, scripts before the boot script) for one forest panel; without
    its study calendar when that has a tile of its own (_split); `share`, _info; `stale`, use
    the cached payload first (the render hooks) rather than working out a fresh one now.
    None when a deck screen's first warm is still running."""
    info = _info(did, highlight, show_forest, share, stale)
    if info is None:
        return None
    if not show_calendar:
        info = dict(info, calendar=None)
    mood = info["mood"]
    data = json.dumps(info, ensure_ascii=False).replace("</", "<\\/")
    # only the pieces this scene actually needs are loaded, and each lives in one file of its own
    # (and those the heatmap's look needs: a scenery's own tile style, heatmap_look.page_look)
    look = (info.get("calendar") or {}).get("look") or {}
    srcs = ([_url(s) for s in core_scripts() + draft_scripts()] + [_url(rel) for rel in scenery_files(mood)]
            + [_url(rel) for rel in look.get("files") or [] if rel not in scenery_files(mood) + list(draft_scripts())] + [_url(BOOT)])
    srcs.pop()  # the boot script: the page adds it last, and a swap has no need of it
    return root, data, srcs


def _skeleton_calendar(cfg: dict, cal_width: str, forest_w: int) -> tuple[str, str]:
    """The skeleton calendar's wrapper width and block height: close to what the study calendar
    takes on a deck screen (web/calendar/size.js AF.calendarHeight), from the settings alone.
    The history is not read for the skeleton: Streak view's earlier rows are left out (its last
    row is kept) until the warm draws the real calendar."""
    cell = 9 + (heatmap_look.tile_gap(cfg) or 1)  # (base.js TILE + GAP)
    view = calendar_view(cfg)
    bigger = calendar_fill(cfg) == "bigger"
    width_of = (53 if view in ("by_year", "streak") else 54) * cell + 1
    row_k = 14 + 7 * cell  # (monthsRoom + weeks, by k)
    day_k = 1.25  # (DAY_K)
    if cal_width == "fixed":
        width_style = "width:680px;max-width:100%"
        w = 680.0
    elif cal_width == "forest":
        width_style = "width:85%;max-width:100%"
        w = 0.85 * forest_w
    else:  # full: the panel takes the window's width, so the calendar's height follows it
        width_style = "width:85%;max-width:100%"
        w = None
    if view == "timeline" and not bigger:
        # (More months: Timeline keeps its days at DAY_K, so the row stays about the same height)
        return width_style, f"height:{round(45 + row_k * day_k)}px"
    if w is None:
        if view == "timeline" or view == "by_year":
            # (ten months / a year stretched over the width: height = 45px + row_k * width / W)
            ratio = row_k / width_of * 100
            return width_style, f"height:0;padding-bottom:calc({ratio:.2f}% + 45px)"
        # (Streak's weeks per row follow the width, as Timeline's: one row about DAY_K tall)
        return width_style, f"height:{round(45 + row_k * day_k)}px"
    if view == "timeline":  # (Bigger days: ten months, fewer where ten would not stay crisp)
        count = 10 if w / width_of >= 1.5 else max(3, int(10 * w / (width_of * 1.5)))
        k = w / (width_of * count / 10)
    elif view == "by_year":
        k = w / width_of
    else:  # streak
        weeks = 53 if bigger else max(53, int((w / day_k - 1) / cell))
        k = w / (1 + weeks * cell)
    return width_style, f"height:{round(45 + row_k * k)}px"


def _skeleton_html(root: str, show_forest: bool, show_calendar: bool, cfg: dict | None = None) -> str:
    """A neutral placeholder for a deck screen while its first warm runs: the panel's space, in
    blocks, sized from the settings (Forest width, heatmap Width, view and order) without the deck
    list's forest and heatmap (which belong to another screen)."""
    cfg = cfg if cfg is not None else config()
    cal = bool(show_calendar) and calendar_on("decks", cfg)
    forest_w = clamp_int(cfg.get("max_width"), MAX_WIDTH_DEFAULT, MAX_WIDTH_MIN, MAX_WIDTH_MAX)
    cw = calendar_width(cfg) if cal else None
    if cal and cw == "full":
        max_w = "none"
    else:
        max_w = f"{max(forest_w, 680 if cw == 'fixed' else 0) + 24}px"  # (core.js AF.panelWidth: PANEL_PAD 24)
    behind = layout_key(cfg) == "behind"
    cal_first = bool(show_forest and cal and not behind and layout_first(cfg) == "heatmap")
    cal_only = bool(cal and not show_forest and not behind)
    classes = "af-panel af-skeleton" + (" af-cal-first" if cal_first else "") \
        + (" af-skeleton-cal-only" if cal_only else "") + (" af-skeleton-empty" if behind and not cal else "")
    blocks = []
    if behind and show_forest:
        blocks.append('<div class="af-skeleton-behind" aria-hidden="true"></div>')
    if show_forest and not behind:
        blocks.append('<div class="af-skeleton-forest"><div class="af-skeleton-block af-skeleton-scene"></div>'
                      '<div class="af-skeleton-caption"></div></div>')
    if cal:
        width_style, height_style = _skeleton_calendar(cfg, cw, forest_w)
        cal_html = (f'<div class="af-skeleton-cal-wrap" style="{width_style}">'
                    f'<div class="af-skeleton-block af-skeleton-cal" style="{height_style}"></div></div>')
        if cal_first:
            blocks.insert(0, cal_html)
        else:
            blocks.append(cal_html)
    return (
        f'<link rel="stylesheet" href="{_url("forest.css")}">'
        + f'<div id="{root}" class="{classes}" style="max-width:{max_w};--af-forest-w:{forest_w}px" aria-busy="true">'
        + "".join(blocks) + '</div>'
    )


def _panel_html(did: int | None = None, highlight: bool = False, show_forest: bool = True,
                show_calendar: bool = True, root: str = ROOT, share: bool = False,
                stale: bool = False) -> str:
    parts = _panel_parts(did, highlight, show_forest, show_calendar, root, share, stale)
    if parts is None:
        return _skeleton_html(root, show_forest, show_calendar, config())
    root, data, srcs = parts
    boot = _url(BOOT)
    return (
        f'<link rel="stylesheet" href="{_url("forest.css")}">'
        + f'<div id="{root}" class="af-panel"></div>'
        + f'<script type="application/json" id="{root}-data">{data}</script>'
        + "".join(f'<script src="{src}"></script>' for src in srcs)
        + f'<script src="{boot}" data-root="{root}"></script>'
    )


def on_deck_browser(deck_browser, content) -> None:
    """The panel under the deck list. Its name is kept: Onigiri, which draws the deck list as a
    grid of widgets, lists each callback there as a widget named after the add-on and keeps a
    placed one by its module and name. There it is the forest's tile, with the study calendar
    under it until the calendar's own tile is on the grid too (on_deck_browser_calendar)."""
    release_shortcuts()  # (first: a mark being named is gone with the page, whatever fails below)
    shows = _main_panel()
    if shows is None:  # both switched off: only the deck screens have one
        return
    split = _split()
    if split and not shows[0]:  # (the calendar alone, in its own tile: this one is left out)
        return
    try:
        # content.tree renders inside a <table>, so a block there would be hoisted above
        # the decks; the start of the stats section sits directly below the deck list.
        content.stats = _panel_html(show_forest=shows[0], show_calendar=not split, share=_both_tiles(shows), stale=True) + content.stats
    except Exception:
        log("could not render the forest:\n" + traceback.format_exc())


def on_deck_browser_calendar(deck_browser, content) -> None:
    """The study calendar's own tile on Onigiri's grid, Memory Forest Heatmap there
    (CALENDAR_TILE). Once on the grid it draws the calendar, and the forest's tile no longer
    does; until then, and on Anki's own deck list, it adds nothing."""
    if not _split():
        return
    shows = _main_panel()
    if shows is None or not shows[1]:
        return
    try:
        content.stats = _panel_html(show_forest=False, root=CALENDAR_ROOT, share=_both_tiles(shows), stale=True) + content.stats
    except Exception:
        log("could not render the study calendar:\n" + traceback.format_exc())


# Onigiri names a widget after the first part of its callback's module, which Anki takes for an
# add-on's folder: a folder of this name has none, so Anki names it by the folder, and the gallery
# lists the calendar's tile under a name of its own, beside Memory Forest, rather than as a second
# Memory Forest (offered only once the first was placed). The name is kept: a placed tile is kept
# by it ("<module>.<name>"). (no " - " in it: Onigiri's gallery takes a name up to one as the
# add-on's, and offers one of each.) Only Onigiri reads it; the callback is still this module's.
# Named after this copy's edition, Memory Forest Plus Heatmap beside Memory Forest Plus: with both
# editions installed, one name for both was one tile, which Onigiri gave the last one loaded


def tile_name(name: str | None) -> str:
    """The calendar's tile name for an edition named `name` (its manifest's)."""
    return f"{name or 'Memory Forest'} Heatmap"


CALENDAR_TILE = tile_name(manifest().get("name"))
on_deck_browser_calendar.__module__ = CALENDAR_TILE


def _split() -> bool:
    """Whether the study calendar has a tile of its own on Onigiri's grid."""
    return onigiri.is_placed(on_deck_browser_calendar)


def _both_tiles(shows: tuple) -> bool:
    """Whether Onigiri draws both tiles, the forest's and the calendar's, in each drawing (_info)."""
    return bool(shows[0] and shows[1]) and _split() and onigiri.is_placed(on_deck_browser)


def on_overview(overview, content) -> None:
    """A forest on a deck's own screen: grown from that deck and its subdecks, or the main
    forest with that deck's trees lit (the Deck screens setting), and the deck's own study
    calendar under it (or on its own)."""
    release_shortcuts()  # (first, as on_deck_browser)
    try:
        shows = _deck_panel(mw.col.decks.current())
        if shows is None:
            return
        content.table += _panel_html(*shows, stale=True)
    except Exception:
        log("could not render the deck forest:\n" + traceback.format_exc())


def on_page_loaded(web) -> None:
    """A deck's screen once you have finished it: Anki shows its congratulations page in the
    overview's place, a page of its own that never asks overview_will_render_content, so the
    panel is added to it once it has loaded, as on_overview adds it to the usual screen (and
    is only added where there is none: the usual screen has one already)."""
    if web is not getattr(mw.overview, "web", None):
        return
    # a page of the main window loaded afresh (the congratulations page after a sync, or after
    # an unbury) takes a mark being named with it, and no render hook says so (release_shortcuts)
    release_shortcuts()
    if mw.state != "overview" or mw.col is None:
        return
    if not _on_congrats(web):  # (the usual screen, with its panel already: nothing to build)
        return
    try:
        shows = _deck_panel(mw.col.decks.current()) if shows_on_finished() else None
        if shows is None:  # (and no forest behind it: Anki's own bars, bars.py)
            bars.tint([])
            return
        parts = _panel_parts(*shows, stale=True)
        if parts is None:
            return  # (the first warm will redraw this page)
        root, data, srcs = parts
    except Exception:
        log("could not render the finished deck's forest:\n" + traceback.format_exc())
        return
    # the panel's pieces put in by hand, in order (scripts added this way run in the order
    # they were added only when not async), the boot script last, as _panel_html has them
    js = (f"(function () {{ if (document.getElementById({json.dumps(root)})) return;"
          f" const box = document.createElement('div'); box.className = 'af-finished';"
          f" const css = document.createElement('link'); css.rel = 'stylesheet'; css.href = {json.dumps(_url('forest.css'))};"
          f" const el = document.createElement('div'); el.id = {json.dumps(root)}; el.className = 'af-panel';"
          f" const d = document.createElement('script'); d.type = 'application/json'; d.id = {json.dumps(root + '-data')};"
          f" d.textContent = JSON.stringify({data});"
          f" box.append(css, el, d); document.body.append(box);"
          f" for (const src of {json.dumps(srcs + [_url(BOOT)])}) {{ const s = document.createElement('script');"
          f" s.src = src; s.async = false; if (src.indexOf({json.dumps(BOOT)}) >= 0) s.dataset.root = {json.dumps(root)};"
          f" box.append(s); }} }})()")
    web.eval(js)


def _on_congrats(web) -> bool:
    """Whether the overview shows Anki's congratulations page (a finished deck) rather than
    its own screen."""
    try:
        return "congrats" in web.url().toString()
    except Exception:
        return False


_held: list = []  # the main window's shortcuts switched off while a name is typed (hold_shortcuts)


def hold_shortcuts(hold: bool) -> None:
    """Switch the main window's shortcuts off while a mark's name is typed on the deck list (its
    one-key ones, d, s, a, b, t and y, would act on every letter typed), and back on after."""
    if hold and not _held:
        _held.extend(s for s in mw.findChildren(QShortcut) if s.isEnabled())
        for s in _held:
            s.setEnabled(False)
    elif not hold:
        for s in _held:
            try:
                s.setEnabled(True)
            except RuntimeError:  # (one Anki has dropped since, on a change of screen)
                pass
        _held.clear()


def release_shortcuts(*_args) -> None:
    """The shortcuts back on when the page a mark's name was typed on goes (a redraw, a reload
    after a sync, another screen): that page never says it stopped typing (hold_shortcuts)."""
    hold_shortcuts(False)


def refresh() -> None:
    """Redraw the forest with the current config (no restart needed).

    The forest is swapped in place, inside the page that is already showing: reloading
    the whole deck list would blank the screen for a moment on every change. Only when
    there is no forest there to swap (or it should now be gone) does the page reload.
    """
    if mw.col is None:  # still starting up, or between profiles
        return
    release_shortcuts()  # (the swap takes a mark being named away without a word from the page)
    if mw.state == "deckBrowser":
        shows, web = _main_panel(), mw.deckBrowser.web
        if shows is not None and _split():
            # Onigiri's two tiles, each swapped on its own; one that should now be there, or gone,
            # draws the list again
            _swap_tiles(web, shows)
        elif shows is not None:
            _swap_or_reload(web, mw.deckBrowser.refresh, show_forest=shows[0])
        else:  # a forest just switched off is still on the page: draw the list again without it
            js = f"!!(document.getElementById({json.dumps(ROOT)}) || document.getElementById({json.dumps(CALENDAR_ROOT)}))"
            web.evalWithCallback(js, lambda there: mw.deckBrowser.refresh() if there else None)
    elif mw.state == "overview":
        shows = _deck_panel(mw.col.decks.current())
        web = mw.overview.web
        if shows is not None and _on_congrats(web):
            # a finished deck's page (on_page_loaded): the panel taken off it as it is, or swapped,
            # or put on it again, with no reload of Anki's own page
            if shows_on_finished():
                _swap_or_reload(web, lambda: on_page_loaded(web), *shows)
            else:
                web.eval("document.querySelectorAll('.af-finished').forEach(e => e.remove())")
        elif shows is not None:
            _swap_or_reload(web, mw.overview.refresh, *shows)
        else:  # no panel on this deck's screen: drawn again only if one is still on the page
            js = f"!!document.getElementById({json.dumps(ROOT)})"
            web.evalWithCallback(js, lambda there: mw.overview.refresh() if there else None)


def _swap_tiles(web, shows: tuple) -> None:
    """The deck list's forest and study calendar in Onigiri's tiles of their own (_split), each
    swapped in place; the list drawn again when one should come or go."""
    reload = mw.deckBrowser.refresh
    # (the forest's only where its tile is on the grid too: Onigiri draws no other, so one left off
    # it is never there to swap, and wanting it drew the whole list again on every change)
    want = {ROOT: shows[0] and onigiri.is_placed(on_deck_browser), CALENDAR_ROOT: shows[1]}
    js = f"[{json.dumps(ROOT)}, {json.dumps(CALENDAR_ROOT)}].map(id => !!document.getElementById(id))"

    def swap(there) -> None:
        if not isinstance(there, list) or [bool(t) for t in there] != list(want.values()):
            reload()
            return
        share = _both_tiles(shows)
        if want[ROOT]:
            _swap_or_reload(web, reload, show_forest=True, show_calendar=False, share=share)
        if shows[1]:
            _swap_or_reload(web, reload, show_forest=False, root=CALENDAR_ROOT, share=share)

    web.evalWithCallback(js, swap)


def _swap_or_reload(web, reload, did: int | None = None, highlight: bool = False, show_forest: bool = True,
                    show_calendar: bool = True, root: str = ROOT, share: bool = False) -> None:
    try:
        parts = _panel_parts(did, highlight, show_forest, show_calendar, root, share)
    except Exception:
        log("could not rebuild the forest:\n" + traceback.format_exc())
        return
    if parts is None:
        reload()
        return
    root, data, srcs = parts
    # through the panel itself: another copy of the add-on on the page has a swap of its own
    js = (f"(function () {{ const r = document.getElementById({json.dumps(root)}); "
          f"return r && r.afSwap ? r.afSwap({data}, {json.dumps(srcs)}) : false; }})()")
    web.evalWithCallback(js, lambda swapped: None if swapped else reload())
