from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .rules import Rules

STATE_PATH = Path.home() / ".cs-blackjack_state.json"
SIDE_BET_KEYS = ("power_poker", "star21", "dealer_buster")

# Bumped whenever the shape of the saved JSON changes in a way an older copy
# of the game couldn't read. Version 1 files (everything written before this
# key existed) simply lack it -- load_state() treats a missing key as 1.
# Version 3 stopped saving lifetime/session stats here: they live in the
# history database now. A `stats` block found in an older file is carried
# along untouched until the database has imported it (see legacy stats below).
# Version 4 stopped saving the bankroll: it lives in the casino bank now
# (casino/bank.py). A `bankroll` found in an older file is likewise carried
# along until the bank exists (see legacy bankroll below).
# Version 5 (v1.1.3) has four betting spots, numbered from first base (see
# engine.NUM_SPOTS): a spot with a wager is one the player is playing, so
# `rules.num_hands` no longer picks them. Older files' three spots move over
# in migrate_spots().
STATE_SCHEMA_VERSION = 5
NUM_SPOTS = 4
# Where an older file's three spots sit at the four-spot table. They were
# 0 = the middle, 1 = the left, 2 = the right, and the first `num_hands` of
# them were played; on the new table those three keep their places on screen
# -- left, middle, right -- as spots 2, 1 and 0 (first base on the right).
OLD_SPOT_TO_NEW = {0: 1, 1: 2, 2: 0}

State = Tuple[Rules, List[float], List[Dict[str, float]]]

_load_warning: Optional[str] = None
# The `stats` block of an older state file that the history database hasn't
# imported yet. Kept and written back on every save until then, so that
# lifetime numbers from before the database existed can never be lost just
# because the database was unavailable for a launch.
_pending_legacy_stats: Optional[dict] = None
# The same for the bankroll an older state file kept, before the casino bank
# existed: written back on every save until the bank's own file has it (see
# blackjack/bank.py), so it can't be lost if the bank couldn't be created.
_pending_legacy_bankroll: Optional[float] = None


def take_load_warning() -> Optional[str]:
    """A one-time note about anything load_state() had to work around (a
    corrupt save file set aside), for the UI to show once; None otherwise."""
    global _load_warning
    warning, _load_warning = _load_warning, None
    return warning


def _default_wagers(default_bet: float) -> List[float]:
    return [default_bet] + [0.0] * (NUM_SPOTS - 1)


def _default_side_bet_wagers() -> List[Dict[str, float]]:
    return [{key: 0.0 for key in SIDE_BET_KEYS} for _ in range(NUM_SPOTS)]


def migrate_spots(wagers: List[float], side_bet_wagers: List[Dict[str, float]],
                  num_hands: int) -> Tuple[List[float], List[Dict[str, float]]]:
    """An older (three-spot) file's wagers on the four-spot table: the spots
    it played (its first `num_hands`) move to their new places
    (OLD_SPOT_TO_NEW); the ones it left out of play are dropped, now that a
    wager is what puts a spot in play. Should that leave a gap, only the
    spots up to it (from first base) are kept."""
    new_wagers = [0.0] * NUM_SPOTS
    new_side = [{key: 0.0 for key in SIDE_BET_KEYS} for _ in range(NUM_SPOTS)]
    for old in range(min(max(num_hands, 1), 3, len(wagers))):
        if wagers[old] > 0:
            new = OLD_SPOT_TO_NEW[old]
            new_wagers[new] = wagers[old]
            new_side[new] = dict(side_bet_wagers[old])
    taken = [i for i, w in enumerate(new_wagers) if w > 0]
    for a, b in zip(taken, taken[1:]):
        if b - a > 1:
            for gone in taken[taken.index(b):]:
                new_wagers[gone] = 0.0
                new_side[gone] = {key: 0.0 for key in SIDE_BET_KEYS}
            break
    return new_wagers, new_side


def _default_state() -> State:
    rules = Rules()
    return (
        rules,
        _default_wagers(rules.default_bet),
        _default_side_bet_wagers(),
    )


def pending_legacy_stats() -> Optional[dict]:
    return _pending_legacy_stats


def set_legacy_stats(block: Optional[dict]) -> None:
    global _pending_legacy_stats
    _pending_legacy_stats = block or None


def clear_legacy_stats() -> None:
    """Called once the history database has imported the legacy stats."""
    set_legacy_stats(None)


def pending_legacy_bankroll() -> Optional[float]:
    return _pending_legacy_bankroll


def set_legacy_bankroll(amount: Optional[float]) -> None:
    global _pending_legacy_bankroll
    _pending_legacy_bankroll = amount


def clear_legacy_bankroll() -> None:
    """Called once the casino bank's own file holds the bankroll."""
    set_legacy_bankroll(None)


def read_legacy_bankroll(path: Path) -> Optional[float]:
    """The bankroll a state file from before the casino bank kept, else
    None. Never raises."""
    try:
        amount = json.loads(path.read_text(encoding="utf8")).get("bankroll")
        return None if amount is None else float(amount)
    except (ValueError, TypeError, OSError, AttributeError):
        return None


def read_legacy_stats(path: Path) -> Optional[dict]:
    """The `stats` block of a state file if it holds any play history at
    all, else None. Never raises."""
    try:
        block = json.loads(path.read_text(encoding="utf8")).get("stats")
    except (ValueError, OSError, AttributeError):
        return None
    if isinstance(block, dict) and any(block.values()):
        return block
    return None


def read_state_file(path: Path) -> State:
    """Parse one saved-state file. Raises ValueError/TypeError/KeyError/
    AttributeError/OSError if it's unreadable or malformed -- callers decide
    whether that's fatal (a backup restore) or just falls back to defaults
    (load_state)."""
    data = json.loads(path.read_text(encoding="utf8"))
    # data["schema_version"] (absent = 1): version 2 only added the key
    # itself, and the parts versions 3 and 4 moved out (stats, bankroll) are
    # read separately -- read_legacy_stats/read_legacy_bankroll. Version 5's
    # four spots are moved into below.
    rules = Rules.from_dict(data.get("rules", {})) if data.get("rules") else Rules()
    version = data.get("schema_version", 1)
    spots = NUM_SPOTS if version >= 5 else 3

    wagers = data.get("wagers")
    raw_sb = data.get("side_bet_wagers")
    if not (wagers and len(wagers) == spots):
        return rules, _default_wagers(rules.default_bet), _default_side_bet_wagers()
    wagers = [float(w) for w in wagers]
    if raw_sb and len(raw_sb) == spots:
        side_bet_wagers = [{key: float(d.get(key, 0.0)) for key in SIDE_BET_KEYS} for d in raw_sb]
    else:
        side_bet_wagers = [{key: 0.0 for key in SIDE_BET_KEYS} for _ in range(spots)]
    if version < 5:
        wagers, side_bet_wagers = migrate_spots(wagers, side_bet_wagers, rules.num_hands)

    return rules, wagers, side_bet_wagers


def load_state() -> State:
    """Return (rules, wagers, side_bet_wagers). (The bankroll is the casino
    bank's -- see blackjack/bank.py.)

    Falls back to fresh defaults on any missing or corrupt state file
    rather than crashing the game. A corrupt file is renamed aside first
    (never left in place to be silently overwritten by the next save), and
    take_load_warning() reports where it went.
    """
    global _load_warning
    if STATE_PATH.exists():
        try:
            state = read_state_file(STATE_PATH)
            set_legacy_stats(read_legacy_stats(STATE_PATH))
            set_legacy_bankroll(read_legacy_bankroll(STATE_PATH))
            return state
        except (ValueError, TypeError, KeyError, AttributeError, OSError):
            aside = STATE_PATH.with_name(f"{STATE_PATH.name}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}")
            try:
                os.replace(STATE_PATH, aside)
                _load_warning = f"Saved state was unreadable -- set aside as {aside.name}; starting fresh."
            except OSError:
                _load_warning = "Saved state was unreadable; starting fresh."
    return _default_state()


def atomic_write_text(path: Path, text: str) -> None:
    """Write via a temp file in the same directory, then rename over the
    target -- a crash or full disk mid-write leaves the previous file
    intact instead of a truncated one."""
    tmp = path.with_name(path.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def save_state(
    rules: Rules,
    wagers: List[float],
    side_bet_wagers: List[Dict[str, float]],
) -> bool:
    """Persist everything; returns False (rather than raising) if the write
    failed, so a read-only disk never takes the game down with it."""
    data = {
        "schema_version": STATE_SCHEMA_VERSION,
        "rules": rules.to_dict(),
        "wagers": list(wagers),
        "side_bet_wagers": [dict(d) for d in side_bet_wagers],
    }
    if _pending_legacy_stats:
        data["stats"] = _pending_legacy_stats  # not imported into the database yet -- keep it safe
    if _pending_legacy_bankroll is not None:
        data["bankroll"] = _pending_legacy_bankroll  # not in the casino bank's file yet -- keep it safe
    try:
        atomic_write_text(STATE_PATH, json.dumps(data, indent=2))
    except OSError:
        return False
    return True
