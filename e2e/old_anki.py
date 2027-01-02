"""Open an old Anki version on a throwaway profile, with this add-on in it, to check it still works there.

    python3 e2e/old_anki.py                                # Anki 2.1.45, to look around by hand
    python3 e2e/old_anki.py 2.1.54-qt5                     # any Anki in ANKIS, or the path to an Anki.app
    python3 e2e/old_anki.py --keep                         # reuse the last throwaway profile
    python3 e2e/old_anki.py --check [ANKI ...]             # check it (built, as it ships) by itself, then quit
    python3 e2e/old_anki.py --check --all                  # in every Anki in RELEASE_ANKIS (what a release runs)
    python3 e2e/old_anki.py --check --all --package x.ankiaddon   # the built add-on rather than this folder
    python3 e2e/old_anki.py --check --show                 # with its windows in view (checks are headless by default)
    python3 e2e/old_anki.py --check --package plus.ankiaddon --sceneries natural,bamboo
                                                           # and each scenery named drawn with its heatmap, after the rest

An Anki named by its key in ANKIS is downloaded from Anki's GitHub releases the first time
and kept in CACHE. The Qt5 builds (every Anki before 2.1.50, and the builds for older
computers after it) are Intel-only and run under Rosetta; their web view is an old
Chromium (Qt 5.14's), the oldest any supported Anki draws the forest with.

To look around it copies this folder (without your meta.json, user_files or caches); a
check builds it first (dev/package.py, the base edition) or takes --package's .ankiaddon,
and unpacks that into a fresh base folder under the temp dir and starts that Anki
with -b, so your own collection and your dev config are never touched.

--check uses Qt's offscreen platform (no native windows or focus changes) by default.
--show opts into visible windows. The check needs no hands: the profile starts in English and the dark theme, with no update
check, and e2e/old_anki_check.py goes in beside the add-on. Once the profile is open it
fills the collection with made-up reviews, checks the forest built from them (a big
learning day's flowers too), measures the cog in the deck list, opens the settings, each of
their tabs and the scenery picker, picks another scenery and checks the forest was built
again, cancels the settings (from the cog, with Esc, across a theme switch), uses the gear
menu, the page's messages and the reviewer, and quits; this prints what went wrong, if anything
(a console error in the page counts, and so does any Python traceback, caught or printed), and
exits 1 then. Screenshots of the deck list are kept in RESULTS. Anki runs one
copy per user, so the check runs under a user name of its own and leaves an Anki you have
open alone.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from anki_builds import ANKIS, CACHE, RELEASES, executable, fetch, needs_window, no_first_run, resolve, windows_env  # noqa: F401

ADDON = os.path.dirname(HERE)
BASE = os.path.join(tempfile.gettempdir(), "memory-forest-try-anki")
RESULTS = os.path.join(tempfile.gettempdir(), "memory-forest-old-anki")  # screenshots, one folder per Anki
# what a release is checked in: the oldest Anki it claims (manifest.json's
# min_point_version), the oldest with Qt6 (PyQt6 and a new build), the Qt5 build a report
# came from (the oldest web view since 2.1.50), and the newest
RELEASE_ANKIS = ("2.1.45", "2.1.50", "2.1.54-qt5", "26.09.4")
DEFAULT_ANKI = "2.1.45"
SKIP = shutil.ignore_patterns("meta.json", "user_files", "__pycache__", "node_modules", "dist", "*.ankiaddon", ".*")
CHECK_ADDON = "0_memory_forest_check"  # Anki loads add-ons in folder order: this one first
CHECK_TIMEOUT_SECS = 180  # a first start under Rosetta translates the whole app
QUIT_GRACE_SECS = 20  # after the check reported: some old Ankis never quit by themselves
DARK = 2  # aqt.theme.Theme.DARK: where 2.1.50's own button styles squeezed the cog
# Anki's one-copy-per-user key comes from the user name (getpass, from these variables): a
# name of its own lets the check run beside the Anki you have open
CHECK_USER = "memory-forest-check"
OFFSCREEN_SCRIPT = """window.requestAnimationFrame = cb => setTimeout(() => cb(performance.now()), 16);
window.cancelAnimationFrame = clearTimeout;
window.requestIdleCallback = cb => setTimeout(() => cb({didTimeout:false,timeRemaining:()=>50}), 0);
window.cancelIdleCallback = clearTimeout;
"""


def install(package: str | None) -> str:
    """This folder, or the built `package`, into a fresh BASE; the add-on's folder name."""
    if os.path.exists(BASE):
        shutil.rmtree(BASE)
    if package:
        with zipfile.ZipFile(package) as z:
            folder = json.loads(z.read("manifest.json"))["package"]
            z.extractall(os.path.join(BASE, "addons21", folder))
    else:
        folder = os.path.basename(ADDON)
        shutil.copytree(ADDON, os.path.join(BASE, "addons21", folder), ignore=SKIP)
    return folder


def progress() -> str:
    """e2e/old_anki_check.py's log of how far it got."""
    path = os.path.join(BASE, "check.log")
    return ("check.log:\n" + open(path, encoding="utf-8").read()) if os.path.exists(path) else "(no check.log: the check add-on never loaded)\n"


def run_check(binary: str, folder: str) -> tuple:
    """Run Anki with the check add-on until it reports, or CHECK_TIMEOUT_SECS go by:
    (what it reported or None, Anki's own output, whether Anki quit by itself)."""
    no_first_run(BASE)
    dest = os.path.join(BASE, "addons21", CHECK_ADDON)
    os.makedirs(dest, exist_ok=True)
    shutil.copy(os.path.join(HERE, "old_anki_check.py"), os.path.join(dest, "__init__.py"))
    with open(os.path.join(dest, "offscreen.js"), "w", encoding="utf-8") as f:
        f.write(OFFSCREEN_SCRIPT)
    out, log = os.path.join(BASE, "check.json"), os.path.join(BASE, "anki.log")
    env = dict(os.environ, MEMORY_FOREST_FOLDER=folder, USER=CHECK_USER, LOGNAME=CHECK_USER)
    env["ADDON_GOATS_OFFLINE"] = "1"  # (the About tab shows the shipped goats: a check never fetches them)
    if needs_window(binary):
        env["MEMORY_FOREST_SHOW"] = "1"
    if env.get("MEMORY_FOREST_SHOW") != "1":
        # Qt's offscreen platform creates no native windows and cannot activate an
        # application. Never steal focus and then try to hand it back with `open`.
        env["QT_QPA_PLATFORM"] = "offscreen"
        # Use a consistent style without native macOS window decorations.
        env["QT_STYLE_OVERRIDE"] = "Fusion"
        flags = "--disable-gpu --disable-renderer-backgrounding --disable-backgrounding-occluded-windows --disable-background-timer-throttling"
        env["QTWEBENGINE_CHROMIUM_FLAGS"] = (env.get("QTWEBENGINE_CHROMIUM_FLAGS", "") + " " + flags).strip()
    windows_env(env)
    with open(log, "w") as f:
        anki = subprocess.Popen([binary, "-b", BASE, "-l", "en"], env=env, stdout=f, stderr=subprocess.STDOUT)
    started = time.time()
    deadline, reported = time.time() + CHECK_TIMEOUT_SECS, None
    while anki.poll() is None and time.time() < deadline:
        if reported is None and os.path.exists(out):
            reported = time.time()
        if reported and time.time() > reported + QUIT_GRACE_SECS:
            break
        time.sleep(0.5)
    quit_by_itself = anki.poll() is not None
    print(f"Anki {'quit with code ' + str(anki.returncode) if quit_by_itself else 'was still running'} after {time.time() - started:.0f} s", flush=True)
    if not quit_by_itself:
        anki.kill()
        anki.wait()
    with open(log, encoding="utf-8", errors="replace") as f:
        text = f.read()
    if not os.path.exists(out):
        return None, text, quit_by_itself
    with open(out, encoding="utf-8") as f:
        return json.load(f), text, quit_by_itself


TRACEBACK = "Traceback (most recent call last)"
CHAINED = ("During handling of the above exception", "The above exception was the direct cause")


def unhandled(log: str) -> list:
    """Each traceback in Anki's output that the add-on did not log itself (state.log's
    "[anki_forest] ..." lines, reported as LOGGED): one Python printed for an error nothing
    caught. A chained one ("During handling of the above exception") is part of the one before."""
    lines, out = log.splitlines(), []
    for i, line in enumerate(lines):
        if TRACEBACK not in line:
            continue
        before = [b for b in lines[max(0, i - 3):i] if b.strip()]
        if before and (before[-1].startswith("[anki_forest] ") or any(c in before[-1] for c in CHAINED)):
            continue
        end = next((j for j in range(i + 1, len(lines)) if lines[j] and not lines[j].startswith(" ")), len(lines) - 1)
        out.append("\n".join(lines[i:end + 1]))
    return out


def check(label: str, app: str, package: str | None) -> bool:
    """Check the add-on in one Anki; prints what it found, and whether it all went well."""
    binary = executable(app)
    if not os.path.exists(binary):
        sys.exit(f"no Anki at {app}")
    folder = install(package)
    print(f"== Anki {label} ({app}), {os.path.basename(package) if package else 'this folder'}")
    r, log, quit_by_itself = run_check(binary, folder)
    if "Already running" in log:
        sys.exit("another check's Anki is still open: close it and run this again")
    if r is None:
        print(f"FAILED: the check never reported back ({'Anki quit' if quit_by_itself else 'stopped Anki'})\n{progress()}{log[-3000:]}")
        return False
    shots = os.path.join(RESULTS, label)
    shutil.rmtree(shots, ignore_errors=True)
    os.makedirs(shots)
    for name in os.listdir(BASE):
        if name.endswith(".png") or name == "check.log":
            shutil.copy(os.path.join(BASE, name), shots)
    with open(os.path.join(shots, "anki.log"), "w", encoding="utf-8") as f:  # (Anki's own output, uploaded by CI too)
        f.write(log)
    deck = r.get("deck_list") or {}
    print(f"Anki {r.get('anki')}, Qt {r.get('qt')} ({r.get('platform', 'unknown platform')}), {deck.get('agent', 'no web view')}")
    print("  " + ", ".join(r["steps"]))
    print(f"  forest: {deck.get('trees')} trees, {deck.get('painted')}% painted; screenshots in {shots}")
    if not quit_by_itself:
        print(f"  (Anki did not quit within {QUIT_GRACE_SECS} s of reporting: stopped)")
    for line in r.get("console", []):
        print("  console: " + line)
    for problem in r["problems"]:
        print("  PROBLEM " + problem)
    for error in r["errors"]:
        print("  ERROR " + error)
    # what the add-on caught and only printed (state.log): the forest's own failures, which
    # leave no trace in the page or in a dialog
    logged = [chunk.split("\n\n")[0] for chunk in log.split("[anki_forest] ")[1:] if "Traceback" in chunk]
    for chunk in dict.fromkeys(logged):
        print("  LOGGED " + chunk.strip().replace("\n", "\n    "))
    # and any other traceback in Anki's output (one the check's own watch on stderr missed)
    loose = unhandled(log)
    for chunk in loose:
        print("  TRACEBACK " + chunk.strip().replace("\n", "\n    "))
    ok = not (r["problems"] or r["errors"] or logged or loose)
    print("  ok" if ok else "  FAILED")
    return ok


def built() -> str:
    """This folder built the way it ships (minified, for the oldest browser): what is checked
    when no --package is given, since the readable source is never what anyone runs."""
    out = os.path.join(tempfile.gettempdir(), "memory-forest-check.ankiaddon")
    edition = ["--edition", "base"] if os.path.exists(os.path.join(ADDON, "editions.json")) else []
    subprocess.run([sys.executable, os.path.join(ADDON, "dev", "package.py"), *edition, out], check=True, stdout=subprocess.DEVNULL)
    return out


def main() -> None:
    args = sys.argv[1:]
    keep, checking, every = "--keep" in args, "--check" in args, "--all" in args
    if "--show" in args:
        os.environ["MEMORY_FOREST_SHOW"] = "1"
    package = None
    if "--package" in args:
        i = args.index("--package")
        package = os.path.abspath(args[i + 1]) if i + 1 < len(args) else sys.exit("--package needs a .ankiaddon")
        del args[i:i + 2]
    if "--sceneries" in args:
        # (e2e/old_anki_check.py sceneries: each one's forest and heatmap, a screenshot each; a
        # Plus scenery needs a Plus build, --package)
        i = args.index("--sceneries")
        os.environ["MEMORY_FOREST_SCENERIES"] = args[i + 1] if i + 1 < len(args) else sys.exit("--sceneries needs keys, comma separated")
        del args[i:i + 2]
    names = [a for a in args if a not in ("--keep", "--check", "--all", "--show")]
    if every:
        names = list(RELEASE_ANKIS)
    names = names or [DEFAULT_ANKI]
    if checking:
        package = package or built()
        failed = [name for name in names if not check(*resolve(name), package)]
        if failed:
            sys.exit(f"\nfailed in Anki {', '.join(failed)}")
        print(f"\nok in Anki {', '.join(names)}")
        return
    if len(names) > 1:
        sys.exit("name one Anki to open")
    label, app = resolve(names[0])
    if keep and os.path.exists(BASE):
        folder = os.path.basename(ADDON)
        dest = os.path.join(BASE, "addons21", folder)
        shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(ADDON, dest, ignore=SKIP)
    else:
        install(package)
    print(f"Anki {label} ({app}) on {BASE}")
    subprocess.run([executable(app), "-b", BASE])


if __name__ == "__main__":
    main()
