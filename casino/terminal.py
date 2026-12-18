"""Full screen, the "Pro" look, and knowing when the player has left full
screen -- for macOS's Terminal, the one terminal that can be asked.

Baddie's Casino plays full screen. On launch (the floor or a game) it asks
Terminal to put its window into macOS full screen -- which takes the
Accessibility permission (System Settings > Privacy & Security >
Accessibility > Terminal); without it the window is zoomed as large as it
goes instead -- and to switch the tab to the "Pro" profile (black, put back
as it was on the way out). While it plays, a window that isn't full screen
gets a message asking for it back, whatever size it is.

Whether the window is full screen is asked of macOS itself (the window's
AXFullScreen, through System Events -- the same permission). Where that
can't be asked (no permission, or the casino's tab isn't the one showing),
the window's size is compared with the screen's -- allowing for the tab
bar a full-screen window keeps across its top when it has more than one tab
(Terminal's tabs are macOS window tabs, so 1440x900 full screen is 1440x872
with tabs), and for a notch.

Every question to Terminal goes through osascript and takes a fraction of
a second, so they're only asked at launch and when the window changes size.
Other terminals can't be asked: there the only check is the window's size.
BADDIES_ALLOW_WINDOWED=1 in the environment turns all of it off.

When the Baddie's Casino app opened the window (bin/build-app), the window
closes itself once the casino quits: see close_window_after_exit.
"""
from __future__ import annotations

import curses
import json
import os
import subprocess
import sys
import time
from typing import Callable, Optional

from . import tui

PROFILE = "Pro"
MESSAGE = "Baddie's Casino needs a full-screen terminal to play. Please return to full-screen."
HOW_TO = "View ▸ Enter Full Screen  (⌃⌘F)        Esc: leave"
OSASCRIPT_TIMEOUT = 3.0
# How much shorter than the screen a full-screen window can be when it's
# only measured: a window-tabs bar (28 points) under a notch (~38).
FULL_SCREEN_SLACK = 80

# The window this program's tty is in (Terminal lists each tab as a window
# of its own, all with the same frame), the screens' sizes, and -- with
# "ax" -- what macOS says about that window's full screen, if it's the one
# showing (System Events lists only the selected tab of each window, on the
# current Space, under the same title as Terminal gives it).
_STATE_JS = r"""
ObjC.import("AppKit");
function run(argv) {
  var tty = argv[0], askAX = argv[1] === "ax";
  var T = Application("Terminal");
  var out = {found: false};
  var wins = T.windows();
  for (var i = 0; i < wins.length && !out.found; i++) {
    var tabs = wins[i].tabs();
    for (var j = 0; j < tabs.length; j++) {
      if (tabs[j].tty() === tty) {
        var b = wins[i].bounds();
        out = {found: true, id: wins[i].id(), name: wins[i].name(), w: b.width, h: b.height,
               profile: tabs[j].currentSettings().name()};
        break;
      }
    }
  }
  if (!out.found) { return JSON.stringify(out); }
  out.screens = [];
  var screens = $.NSScreen.screens;
  for (var k = 0; k < screens.count; k++) {
    var f = screens.objectAtIndex(k).frame;
    out.screens.push([f.size.width, f.size.height]);
  }
  if (askAX) {
    try {
      var axw = Application("System Events").processes.byName("Terminal").windows();
      for (var m = 0; m < axw.length; m++) {
        if (axw[m].name() === out.name) { out.ax = axw[m].attributes.byName("AXFullScreen").value(); break; }
      }
    } catch (e) { out.axError = String(e); }
  }
  return JSON.stringify(out);
}
"""

# Whether System Events answers (the Automation consent and Accessibility
# permission): None until asked, then True or False for the rest of the run
# -- so a refusal (or a consent dialog still waiting for an answer, which
# makes every ask wait out OSASCRIPT_TIMEOUT) is only paid for once.
_ax = {"ok": None}


def judge_full(state: dict) -> bool:
    """Full screen, from a window_state: macOS's own answer if there is one,
    otherwise the window's size against each screen's -- as wide, and as
    tall less at most FULL_SCREEN_SLACK (a tab bar, a notch)."""
    if isinstance(state.get("ax"), bool):
        return state["ax"]
    w, h = state.get("w", 0), state.get("h", 0)
    return any(
        abs(sw - w) < 2 and sh - FULL_SCREEN_SLACK <= h <= sh + 2
        for sw, sh in state.get("screens", [])
    )


def enabled() -> bool:
    """True where Terminal can be asked about (and told to change) the window."""
    return (
        sys.platform == "darwin"
        and os.environ.get("TERM_PROGRAM") == "Apple_Terminal"
        and not os.environ.get("BADDIES_ALLOW_WINDOWED")
    )


def _tty() -> Optional[str]:
    for fd in (0, 1, 2):
        try:
            return os.ttyname(fd)
        except OSError:
            continue
    return None


def window_state() -> Optional[dict]:
    """{"found", "full", "id", "name", "w", "h", "profile", ...} for the
    Terminal window this program runs in, or None if that can't be found
    out."""
    tty = _tty()
    if not enabled() or tty is None:
        return None
    ask_ax = _ax["ok"] is not False
    try:
        done = subprocess.run(["osascript", "-l", "JavaScript", "-e", _STATE_JS, tty] + (["ax"] if ask_ax else []),
                              capture_output=True, text=True, timeout=OSASCRIPT_TIMEOUT)
    except subprocess.TimeoutExpired:
        if not ask_ax:
            return None
        _ax["ok"] = False  # System Events kept it waiting: ask again without it
        return window_state()
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    try:
        state = json.loads(done.stdout.strip())
    except ValueError:
        return None
    if not state.get("found"):
        return None
    if ask_ax:
        _ax["ok"] = "axError" not in state
    state["full"] = judge_full(state)
    return state


def _applescript(script: str) -> bool:
    try:
        done = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=OSASCRIPT_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


class Session:
    """The terminal as the casino found it, and what it changed: call
    start() before curses takes the screen and finish() after."""

    def __init__(self) -> None:
        self.state: Optional[dict] = None
        self.old_profile: Optional[str] = None

    def start(self) -> None:
        self.state = window_state()
        if self.state is None:
            return
        tty = _tty()
        if self.state.get("profile") != PROFILE and _applescript(
            f'tell application "Terminal" to set current settings of (first tab of window id {self.state["id"]} '
            f'whose tty is "{tty}") to settings set "{PROFILE}"'
        ):
            self.old_profile = self.state.get("profile")
        if not self.state.get("full"):
            enter_full_screen(self.state["id"])

    def finish(self) -> None:
        if self.old_profile and self.state is not None:
            _applescript(
                f'tell application "Terminal" to set current settings of (first tab of window id {self.state["id"]} '
                f'whose tty is "{_tty()}") to settings set "{self.old_profile}"'
            )
            self.old_profile = None


def enter_full_screen(window_id: int) -> bool:
    """Ask for macOS full screen (Accessibility permission needed); failing
    that, zoom the window. True if full screen was asked for successfully."""
    ok = _ax["ok"] is not False and _applescript(
        f'tell application "Terminal" to set index of window id {window_id} to 1\n'
        'tell application "System Events" to tell process "Terminal" to '
        'set value of attribute "AXFullScreen" of window 1 to true'
    )
    if ok:
        time.sleep(0.9)  # the full-screen animation, so the first frame is drawn at the final size
        return True
    _applescript(f'tell application "Terminal" to set zoomed of window id {window_id} to true')
    return False


# Closes the Terminal window (in Terminal, each tab is a window of its own)
# whose tab is on the tty given -- once nothing runs in it any more, so Terminal
# never asks whether to stop what's running. Gives up, leaving the window be,
# after CLOSE_WAIT seconds, or if the window somehow holds other tabs too.
CLOSE_WAIT = 15
_CLOSE_JS = r"""
function run(argv) {
  var tty = argv[0], wait = Number(argv[1]);
  var T = Application("Terminal");
  for (var waited = 0; waited <= wait; waited += 0.25) {
    var win = null, tab = null;
    var wins = T.windows();
    for (var i = 0; i < wins.length && !tab; i++) {
      var tabs = wins[i].tabs();
      for (var j = 0; j < tabs.length; j++) {
        if (tabs[j].tty() === tty) { win = wins[i]; tab = tabs[j]; break; }
      }
    }
    if (!tab) { return "gone"; }
    if (tab.processes().length === 0) {
      if (win.tabs().length !== 1) { return "shared"; }
      win.close();
      return "closed";
    }
    delay(0.25);
  }
  return "busy";
}
"""


def close_window_after_exit() -> bool:
    """For the Baddie's Casino app: have Terminal close this window once the
    shell in it has finished, after the casino quits. The window can't close
    while anything still runs in it -- this program included -- without
    Terminal asking first, so the closing is left to a process of its own,
    cut off from the window (a new session, no tty), which waits for the
    window to go quiet. True if that process was started."""
    tty = _tty()
    if sys.platform != "darwin" or os.environ.get("TERM_PROGRAM") != "Apple_Terminal" or tty is None:
        return False
    try:
        subprocess.Popen(
            ["osascript", "-l", "JavaScript", "-e", _CLOSE_JS, tty, str(CLOSE_WAIT)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        return False
    return True


_last_check = {"at": 0.0, "full": True}


def is_full_screen(force: bool = False) -> bool:
    """True if the window is full screen -- or it can't be told (then the
    window's size is all that's checked). Cached for a second unless forced."""
    now = time.monotonic()
    if not force and now - _last_check["at"] < 1.0:
        return _last_check["full"]
    state = window_state()
    full = True if state is None else bool(state.get("full"))
    _last_check.update(at=now, full=full)
    return full


def draw_message(win, too_small: Optional[str] = None, headline: Optional[str] = None) -> None:
    """The full-screen message, centered on black -- or, given a `headline`,
    that instead (for a window that's full screen but still too small)."""
    tui.clear(win)
    height, width = win.getmaxyx()
    lines = [headline or MESSAGE, "", too_small or HOW_TO]
    top = max(0, (height - len(lines)) // 2)
    for i, line in enumerate(lines):
        x = max(0, (width - len(line)) // 2)
        try:
            win.addstr(top + i, x, line[: max(0, width - x - 1)], tui.with_base(curses.A_BOLD if i == 0 else curses.A_DIM))
        except curses.error:
            pass
    win.refresh()


def wait_for_full_screen(win, big_enough: Optional[Callable[[], bool]] = None) -> bool:
    """Block on the message until the window is full screen (and, if given,
    big_enough()); returns False if the player pressed Esc to leave instead."""
    def ok() -> bool:
        return is_full_screen(force=True) and (big_enough is None or big_enough())

    if ok():
        return True
    old_timeout = 1000
    win.timeout(old_timeout)
    try:
        while True:
            draw_message(win)
            ch = win.getch()
            if ch == 27:
                return False
            if ch in (curses.KEY_RESIZE, -1) and ok():
                return True
    finally:
        win.timeout(-1)
