"""Fire-and-forget sound effects.

Drop the matching audio files into blackjack/sounds/ (next to this
module -- create the folder if it doesn't exist yet) and they play
automatically the next time the game runs; nothing needs to change in
code. Expected filenames:

    card-deal.mp3           a card being dealt to any hand (initial deal,
                            hit, double, split, dealer hit) or turned face
                            up (dealer hole card, a face-down double/RSA
                            card) -- including the dealer's own busting
                            card, just ~10% louder instead of bust-sound
    sidebet-normal-win.wav  a side-bet win paying 49:1 or lower
    sidebet-big-win.wav     a side-bet win paying 50:1 or higher
    wager-win.wav           a round with a positive net return overall
    bust-sound.wav          a player hand busting (hit or a face-up
                            double), a doubled hand losing even without
                            busting, or a confirmed dealer blackjack
                            (whatever any one spot does about it -- push,
                            loss, or taking even money). NOT the dealer's
                            own bust -- see card-deal.mp3 above.

A plain main-wager loss, push, or surrender (no double, no bust) stays
silent -- only a win, a bust, a losing double, or a dealer blackjack gets
a sound beyond the ordinary card-deal ones.

On a Mac, every sound goes through one small player that stays running
for the whole game (macOS's own NSSound, driven from a JavaScript-for-
Automation script, see _HELPER_JS): each file is loaded once, and playing
one is a line written down a pipe. Starting a fresh `afplay` process per
sound -- how it used to work -- made fast play lag (each one takes a moment
to start and decode) and, with a dozen of them opening the audio device at
once, made the Mac's other sounds crackle too. The player keeps at most
MAX_VOICES copies of any one sound going, cutting the oldest short, so a
burst of cards never piles up.

Anywhere else -- or if the player can't be started -- a command-line
player already on the system is used (afplay/paplay/aplay/ffplay/mpg123),
one process per sound but never more than MAX_VOICES at a time. There's no
bundled audio backend, so nothing plays until both a file and a player are
present. Every failure mode (file missing, no player installed, playback
error) is silently swallowed: sound is a layer of polish, never something
that should crash or stall a round.
"""

from __future__ import annotations

import atexit
import os
import shutil
import subprocess
import sys
import threading

SOUNDS_DIR = os.path.join(os.path.dirname(__file__), "sounds")

CARD_DEAL = "card-deal.mp3"
SIDEBET_NORMAL_WIN = "sidebet-normal-win.wav"
SIDEBET_BIG_WIN = "sidebet-big-win.wav"
WAGER_WIN = "wager-win.wav"
BUST = "bust-sound.wav"

# Big enough odds to feel like a jackpot rather than a routine side-bet
# win -- 50:1 and up gets the bigger sting, per spec.
BIG_WIN_ODDS_THRESHOLD = 50.0

# The dealer's own busting card plays card-deal.mp3 a bit louder instead of
# the bust-sound -- the win sound (for the player hand(s) it just decided)
# already covers the "something happened" cue.
DEALER_BUST_CARD_VOLUME = 1.1
MAX_VOICES = 4  # copies of one sound playing at once (Mac player), or players running at once (fallback)
# NSSound can't play louder than the file, so on the Mac player everything
# plays at 1/1.1 of full volume and the dealer's bust card at full: the same
# 10% apart.
_MAC_SCALE = 1 / DEALER_BUST_CARD_VOLUME

_HELPER_JS = r"""
ObjC.import("AppKit");
ObjC.import("Foundation");
function run(argv) {
  var dir = argv[0], max = parseInt(argv[1], 10), sounds = {};
  var stdin = $.NSFileHandle.fileHandleWithStandardInput;
  function voice(name) {
    var pool = sounds[name] || (sounds[name] = []);
    for (var i = 0; i < pool.length; i++) { if (!pool[i].isPlaying) return pool[i]; }
    if (pool.length >= max) { var oldest = pool.shift(); oldest.stop; pool.push(oldest); return oldest; }
    var s = $.NSSound.alloc.initWithContentsOfFileByReference(dir + "/" + name, false);
    if (!s || s.isNil()) return null;
    pool.push(s);
    return s;
  }
  var buf = "";
  while (true) {
    var data = stdin.availableData;
    if (data.length == 0) break;
    buf += $.NSString.alloc.initWithDataEncoding(data, $.NSUTF8StringEncoding).js;
    var lines = buf.split("\n");
    buf = lines.pop();
    for (var k = 0; k < lines.length; k++) {
      var parts = lines[k].split("\t");
      if (parts[0] === "load") { voice(parts[1]); }
      else if (parts[0] === "play") {
        var v = voice(parts[1]);
        if (v) { v.volume = parseFloat(parts[2]); v.currentTime = 0; v.play; }
      }
    }
  }
}
"""

# Tried in order; the first one found on PATH is used for every play() call
# this run (checked once, not per call, so a missing player doesn't retry
# shutil.which() every time a card is dealt). Each entry also carries how to
# spell a volume-scale flag for that player, for play()'s `volume` argument
# -- None means the player has no simple per-invocation volume control, so a
# non-default volume is silently ignored for it (falls back to 100%).
_PLAYERS = (
    ("afplay", ["afplay"], lambda v: ["-v", str(v)]),
    ("paplay", ["paplay"], lambda v: [f"--volume={round(65536 * v)}"]),
    ("aplay", ["aplay", "-q"], None),
    ("ffplay", ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"], lambda v: ["-af", f"volume={v}"]),
    ("mpg123", ["mpg123", "-q"], lambda v: ["-f", str(round(32768 * v))]),
)

_player: tuple = None  # (cmd, volume_flag_fn) once resolved
_player_checked = False
_check_lock = threading.Lock()


def _find_player():
    global _player, _player_checked
    if not _player_checked:
        with _check_lock:
            if not _player_checked:
                for _name, cmd, volume_flag_fn in _PLAYERS:
                    if shutil.which(cmd[0]):
                        _player = (cmd, volume_flag_fn)
                        break
                _player_checked = True
    return _player


_helper: "subprocess.Popen | None" = None
_helper_failed = False
_running: list = []  # the fallback's player processes still going, oldest first
_lock = threading.Lock()


def _mac_helper():
    """The running Mac player, started (with every sound loaded) the first
    time it's needed -- or None where there isn't one."""
    global _helper, _helper_failed
    if _helper is not None and _helper.poll() is None:
        return _helper
    if _helper_failed or sys.platform != "darwin" or not shutil.which("osascript"):
        return None
    try:
        _helper = subprocess.Popen(
            ["osascript", "-l", "JavaScript", "-e", _HELPER_JS, SOUNDS_DIR, str(MAX_VOICES)],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True, bufsize=1,
        )
        for name in (CARD_DEAL, SIDEBET_NORMAL_WIN, SIDEBET_BIG_WIN, WAGER_WIN, BUST):
            if os.path.isfile(os.path.join(SOUNDS_DIR, name)):
                _helper.stdin.write(f"load\t{name}\n")
        _helper.stdin.flush()
        atexit.register(stop)
    except (OSError, ValueError):
        _helper, _helper_failed = None, True
    return _helper


def stop() -> None:
    """Close the Mac player (it ends when its input does)."""
    global _helper
    if _helper is not None:
        try:
            _helper.stdin.close()
        except (OSError, ValueError):
            pass
        _helper = None


def play(filename: str, volume: float = 1.0) -> None:
    """volume=1.0 is the file's/system's normal level; e.g. 1.1 plays it
    ~10% louder. Ignored (plays at normal volume) on a player that has no
    simple way to scale a single invocation's volume."""
    path = os.path.join(SOUNDS_DIR, filename)
    if not os.path.isfile(path):
        return
    with _lock:
        helper = _mac_helper()
        if helper is not None:
            try:
                helper.stdin.write(f"play\t{filename}\t{min(1.0, volume * _MAC_SCALE):.3f}\n")
                helper.stdin.flush()
                return
            except (OSError, ValueError):
                _give_up_on_helper()
        _play_with_command(path, volume)


def _give_up_on_helper() -> None:
    global _helper, _helper_failed
    _helper, _helper_failed = None, True


def _play_with_command(path: str, volume: float) -> None:
    """One player process for this sound, never more than MAX_VOICES at once
    (the oldest is cut short to make room)."""
    found = _find_player()
    if not found:
        return
    cmd, volume_flag_fn = found
    extra = volume_flag_fn(volume) if (volume_flag_fn and volume != 1.0) else []
    _running[:] = [p for p in _running if p.poll() is None]
    while len(_running) >= MAX_VOICES:
        oldest = _running.pop(0)
        try:
            oldest.kill()
        except OSError:
            pass
    try:
        _running.append(subprocess.Popen([*cmd, *extra, path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    except OSError:
        pass


def play_sidebet_win(payout_multiplier: float) -> None:
    play(SIDEBET_BIG_WIN if payout_multiplier >= BIG_WIN_ODDS_THRESHOLD else SIDEBET_NORMAL_WIN)
