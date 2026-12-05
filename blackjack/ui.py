from __future__ import annotations

import atexit
import curses
import signal
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

from . import commands, persist, sound
from .bank import open_bank
from .cards import Card
from .engine import (
    BANK_GAME_KEY,
    GAME_NAME,
    OUTCOME_LABELS,
    NUM_SPOTS,
    SIDE_BET_LABELS,
    SPOT_SCREEN_ORDER,
    GameSession,
    Phase,
    Round,
    Spot,
    initial_deal_sequence,
    try_start_round,
)
from .dealers import REST_ROTATIONS, SHOES_PER_DEALER
from .hand import Hand
from .history import HistoryDB
from .rules import (
    DOUBLE_DECK_MAX_PENETRATION,
    MULTI_DECK_MIN_CARDS_BASE,
    MULTI_DECK_MIN_CARDS_PER_HAND,
    SINGLE_DECK_MAX_HANDS,
    SINGLE_DECK_MAX_SPLIT_HANDS,
    SINGLE_DECK_MIN_CARDS,
    format_blackjack_payout,
    min_cards_to_deal,
)
from .sidebets import (
    BUSTER_CATEGORIES,
    POWER_POKER_CATEGORIES,
    STAR21_DOUBLE_CATEGORIES,
    STAR21_STANDARD_CATEGORIES,
    buster_table_key,
    categories_for_table,
    format_odds,
    side_bet_allowed,
    star21_table_key,
)
from .stats import Stats
from casino import chip_ui
from casino import chips as chips_m
from casino import terminal
from casino import tui as casino_tui
from casino.bank import new_seat_id
from casino.floor import sign_rows
from casino.chips import Rack

# ---- Card art / hand-stacking geometry ----
# Only one hand per spot is ever shown at full size (see the "active hand"
# logic below), so a hand can afford real 7x5 cards fanned with a
# horizontal overlap in a single row, up to a 12-card visual limit. A 13th+
# card (all but statistically impossible without busting first) falls back
# to a rolling ticker of compact colored rank+suit chips on the line right
# below -- a backup path, not something expected to ever actually show up
# in practice.
CARD_H = 5
CARD_W = 7
FAN_OFFSET = 3  # horizontal step between cards within the row
MAX_CARDS_IN_GRID = 12  # visual limit; cards beyond this go to the overflow ticker

# The dealer's own 2-card (up-card + hole-card) stack, drawn differently
# from every other hand -- see draw_dealer_cards(). DX matches FAN_OFFSET
# so the existing 2-card _card_block_width() math (used to center the
# dealer's row) needs no special case; DY is the one row the hole card
# pokes out below the up-card's own footprint, which is why the dealer's
# card row reserves CARD_BLOCK_HEIGHT + DEALER_STACK_DY, not just
# CARD_BLOCK_HEIGHT (see CONTENT_HEIGHT below).
DEALER_STACK_DY = 1
DEALER_STACK_DX = FAN_OFFSET
CARD_ROW_WIDTH = CARD_W + FAN_OFFSET * (MAX_CARDS_IN_GRID - 1)
CARD_BLOCK_HEIGHT = CARD_H

# ---- Table geometry ----
MARGIN_COLS = 6  # ~0.5in left/right margin, assuming a typical ~8px/char terminal font at 96dpi
NUM_SPOT_COLUMNS = NUM_SPOTS  # every spot is always on screen and navigable, open or taken
DIVIDER_COLS = NUM_SPOT_COLUMNS - 1  # one reserved column per gap, for the ▓ divider between spots

# SPOT_SCREEN_ORDER (spot index -> its on-screen column slot) lives in
# engine.py, imported above: spot 0, first base, is the dealer's left -- the
# screen's right -- and dealing and play go spot 0 onward.

# ---- Wager cell boxes ----
MAIN_WAGER_BOX_W = 13  # matches SIDEBET_BOX_W so the main wager box isn't a column shorter
SIDEBET_BOX_W = 13  # fits "Power Poker" (11 chars), the longest side-bet title, exactly
SIDEBET_BOX_GAP = 2
SIDEBET_GROUP_W = SIDEBET_BOX_W * 3 + SIDEBET_BOX_GAP * 2

MIN_COL_WIDTH = max(CARD_ROW_WIDTH, SIDEBET_GROUP_W, MAIN_WAGER_BOX_W)

# ---- Stats panel ----
STATS_SESSION_ROWS = 9  # per sub-column (2 sub-columns) -- full Session Stats table, Main UI and Stats screen alike
STATS_LIFETIME_ROWS = 8  # first sub-column (the second gets the rest) -- full Lifetime Stats table, Main UI and Stats screen alike
STATS_MAX_ROWS = max(STATS_SESSION_ROWS, STATS_LIFETIME_ROWS)  # Main-UI row budget (session vs. lifetime blocks)

# Side-bet paytables shown inline on the Main UI, built live from the
# player-adjustable session.rules.payouts dict (see payout_tables_for()
# below) -- not a hardcoded display copy -- so a "<sidebet> <category>
# <payout>" command is reflected here immediately, the same as in the
# actual payout math. Titled with the compact (no-space) form of each
# bet's name -- these run narrower than the wager-cell boxes, which use
# SIDEBET_LABELS below instead.
#
# Star 21 and Buster each have a deck-count-dependent table variant (see
# star21_table_key/buster_table_key in sidebets.py): Star 21 swaps to its
# own double-deck-only table at exactly 2 decks in the live shoe, and
# Buster's 8+ card row pays more at exactly 1 deck.


def _fold_diamonds(label: str) -> str:
    """"...Diamonds" -> "...♦", e.g. "Suited 7-7-7 Diamonds" -> "Suited 7-7-7♦"."""
    return label.replace(" Diamonds", "♦")


def payout_tables_for(
    payouts: Dict[str, Dict[str, float]], num_decks: int
) -> List[Tuple[str, List[Tuple[str, str]]]]:
    star21_title = "Star 21 (2-Deck)" if num_decks == 2 else "Star 21"
    star21_table = star21_table_key(num_decks)
    buster_table = buster_table_key(num_decks)

    def rows_for(table_key: str) -> List[Tuple[str, str]]:
        table = payouts[table_key]
        return [(_fold_diamonds(label), format_odds(table[key])) for key, label in categories_for_table(table_key)]

    return [
        ("Power Poker", rows_for("power_poker")),
        (star21_title, rows_for(star21_table)),
        ("Buster", rows_for(buster_table)),
    ]


PAYOUT_COL_W = 23  # label + right-aligned odds, per mini table
PAYOUT_GAP = 2
# The worst case across every deck-count variant -- fixed at import time so
# the layout's vertical budget (CONTENT_HEIGHT/MIN_LINES below) never shifts
# at runtime just because the player changed the deck count.
PAYOUT_MAX_ROWS = max(
    len(POWER_POKER_CATEGORIES),
    len(STAR21_STANDARD_CATEGORIES),
    len(STAR21_DOUBLE_CATEGORIES),
    len(BUSTER_CATEGORIES),
)
STATS_BLOCK_ROWS = max(STATS_MAX_ROWS, PAYOUT_MAX_ROWS)  # shared row budget for the two side-by-side blocks

# The payout tables + session/lifetime stats row needs its own width floor,
# independent of the per-spot-column floor above -- it's what actually goes
# illegible first on a narrow terminal (labels/values get hard-clipped, not
# overlapped, but truncate into gibberish well before the card/wager rows
# would ever collide).
STATS_MIN_COL_W = 25  # per stats sub-column (4 sub-columns: session x2, lifetime x2)
STATS_INNER_GAP = 1  # buffer between Session's own 2 sub-columns, and between Lifetime's own 2
STATS_TABLE_GAP = 2  # extra buffer between Session's table and Lifetime's, beyond their own headers
# The full-screen 'stats' command has room to spare, so its Lifetime/Session
# tables space out more: name-to-value, sub-column to sub-column, and table
# to table.
STATS_SCREEN_VALUE_GAP = 3
STATS_SCREEN_SUBCOLUMN_GAP = 4
STATS_SCREEN_TABLE_GAP = 8
STATS_ROW_MIN_WIDTH = (
    (PAYOUT_COL_W * 3 + PAYOUT_GAP * 2) + 4 + STATS_MIN_COL_W * 4 + STATS_INNER_GAP * 2 + STATS_TABLE_GAP
)
# The header bars' text and everything below the table (the CLI, the stats
# panel) run out toward the rail: this many columns in from the screen's edge
# (the rail, then two columns of breathing room). The table keeps MARGIN_COLS.
EDGE_PAD = 3
MIN_COLS = max(
    2 * MARGIN_COLS + MIN_COL_WIDTH * NUM_SPOT_COLUMNS + DIVIDER_COLS,
    2 * EDGE_PAD + STATS_ROW_MIN_WIDTH,
)

# ---- Vertical content budget ----
# The title, set into the rail along the bottom of the window.
TITLE = "Baddie's Casino™ | Classic Blackjack"
# Above the dealer's crease, on the felt: the Total Bankroll (top right),
# the Session Balance under it, and under that the chip chart's two rows;
# top left, the table's limits, then the round's Net Return; and, over the
# crease's peek, the dealer's chip rack, as tall as all of them (and the
# spare row under them, when there is one).
TOP_ROWS = 4
# Rows the table opens up with when the window has them to spare, in the
# order they're given: one between the Session Balance and the chip chart
# (the chip rack grows into it), four between the rules banner and the
# players (around the logo on the felt), one between the move buttons and
# the side bets' results.
SPACER_ORDER = ("top", "middle", "middle", "bottom", "middle", "middle")
# The table, drawn on felt, top to bottom: the dealer's crease's top border
# (1) + a row of grain(1) + dealer cards(CARD_BLOCK_HEIGHT + DEALER_STACK_DY
# -- the extra row is the hole card's peek, past the up-card's own
# footprint, while it's still stacked pre-reveal) + dealer BUST/BLACKJACK
# banner(1) + the crease's bottom border(1) + the rules banner(1) + a row of
# felt(1) + split-hand chips row(1) + player cards(CARD_BLOCK_HEIGHT)
# + active value / prelim-prompt row(1) + main-bet settlement banner row(1)
# + main wager spot(3) + side-bet spots(1) (each bet's own name doubles as
# its header) + felt(1) + Hit/Stand(1) + felt(1) + Double/Split/Surrender(1)
# + felt(1, where a 13+-card hand's overflow goes) + side-bet results:
# winning label(s)(1) + combined total(1).
FELT_ROWS = (
    1 + 1 + CARD_BLOCK_HEIGHT + DEALER_STACK_DY + 1 + 1 + 1 + 1 + 1 + CARD_BLOCK_HEIGHT + 1 + 1
    + 3 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1
)
# The whole screen: title(2: "Baddie's Casino™" over "Blackjack") + gold
# divider(1) + rules-summary/card-count/bankroll banner(1) + table-status/
# running-true banner(1) + the felt(FELT_ROWS) + gold divider(1, closes out
# the table and puts the CLI in its own section below) + hint/message(1) +
# blank(1) + input(1) + blank(1) + stats/payout header(1) + stats/payout
# rows(STATS_BLOCK_ROWS).
CONTENT_HEIGHT = TOP_ROWS + FELT_ROWS + 1 + 1 + 1 + 1 + 1 + 1 + STATS_BLOCK_ROWS
# +2 reserves the top/bottom rows of the border frame around the whole
# window (see _draw_window_border) -- content is inset 1 row inside it.
MIN_LINES = CONTENT_HEIGHT + 2
ROOMY_LINES = MIN_LINES + len(SPACER_ORDER)  # every spacer open


def layout_spacers(max_y: int) -> Dict[str, int]:
    """How many spare rows open up the table where, in a window `max_y`
    rows tall (see SPACER_ORDER)."""
    spacers = {"top": 0, "middle": 0, "bottom": 0}
    for name in SPACER_ORDER[: max(0, max_y - MIN_LINES)]:
        spacers[name] += 1
    return spacers

RETURN_KEYS = {10, 13, curses.KEY_ENTER}
# How long getch() waits for a key before returning -1, so the main loop can
# redraw during idle time (see _main).
INPUT_TIMEOUT_MS = 200
RELEASE_WAIT = 0.4  # seconds a button waits for its click's release (see _await_release)
# What _read_key returns when the terminal reports that the game's window or
# tab has come to the front / gone to the back -- never a real key code.
KEY_FOCUS_IN = -2
KEY_FOCUS_OUT = -3
# The command line's placeholder, while nothing's typed there.
CLI_PLACEHOLDER = "Enter command here"
# What the dealer's banner says before a round, ready to deal (a click on it deals).
DEAL_BANNER = "Click or Press 'Return' to Deal"
# The casino's name, set into the felt between the rules banner and the
# players -- the title screen's lettering, in the rules banner's darker
# green -- where the cards are dealt over it.
FELT_LOGO = sign_rows("BADDIE'S", 2, 2, 2)
# The line over the command line says what the last command (or move) did --
# for MESSAGE_SECONDS (longer messages a little longer: MESSAGE_CHARS_PER_
# SECOND), then it's back to the hint for what to do next.
MESSAGE_SECONDS = 6.0
MESSAGE_CHARS_PER_SECOND = 15
# The dotted line between the Session and Lifetime stats.
STATS_DOTS = "┊"
ACTION_HINTS = [
    ("hit", "SPACE Hit"),
    ("stand", "RETURN Stand"),
    ("double", "D Double"),
    ("split", "P Split"),
    ("surrender", "X Surrender"),
]

# Betting-grid rows: index 0 is the main wager, 1-3 are the side bets, in the
# same left-to-right order they're drawn on screen (PP, S21, BUST).
ROW_KEYS = [None, "power_poker", "star21", "dealer_buster"]
# The dealer's bet's row in the betting grid: above the main wager (row 0).
DEALER_ROW = -1
DEALER_SPOT_W = 9  # the dealer's bet's little spot, centered over the main wager's


def _sidebet_cell_order(rows: List[int]) -> List[Tuple[int, int]]:
    """Flat screen-left-to-right order of (spot_index, bet_row) side-bet
    cells, spanning every spot as one continuous strip -- lets LEFT/RIGHT
    on a side-bet cell cross from one spot's side bets straight into the
    next spot's, instead of only moving within the current spot. `rows`
    is the enabled side-bet rows (1-3) in their fixed left-to-right order
    (see ROW_KEYS above); a disabled side bet is skipped entirely, same as
    the existing up/down navigation already does."""
    order: List[Tuple[int, int]] = []
    for screen_slot in range(NUM_SPOT_COLUMNS):
        spot = SPOT_SCREEN_ORDER[screen_slot]
        for r in rows:
            order.append((spot, r))
    return order
SIDEBET_LABELS = ["Power Poker", "Star 21", "Buster"]
BUSTER_CELL_PAIR = 19  # Buster's wager-cell theme: a neutral mid-orange, black text
WAGER_MAX_LEN = 8
SIDEBET_MAX_LEN = 5

# Every "New shoe shuffled in..." variant the CLI info line can show (see
# the newshoe/newsession confirmations and the post-settlement
# auto-reshuffle in _main) -- after 2s showing any of these, the line reverts
# to the default "[RETURN] to Deal" hint (see render()'s betting-screen hint).
NEW_SHOE_MESSAGE_PREFIXES = (
    "New shoe shuffled in",
    "Lifetime stats reset. New shoe shuffled in",
)
NEW_SHOE_MESSAGE_DISPLAY_SECONDS = 2.0

# A card is solid white, and a back a white-edged colored lattice, like a
# standard red- or blue-backed deck (the table alternates the two by shoe).
# A card's edge cells are split down the middle: the inner half is the card's
# white, the outer half its shadow -- so the face ends square, half a cell in,
# with the shadow right up against it (and between fanned cards).
CARD_EDGE_TOP = "▗" + "▄" * (CARD_W - 2) + "▖"
CARD_EDGE_BOTTOM = "▝" + "▀" * (CARD_W - 2) + "▘"
CARD_EDGE_LEFT, CARD_EDGE_RIGHT = "▐", "▌"
CARD_BACK_ROWS = ["╳" * (CARD_W - 2)] * (CARD_H - 2)

# The dealer's name plate and the rules banner across the middle of the
# table sit on a grass green darker than the felt, the banner's words in
# ochre, their ends rounded off into the felt (HIGHLIGHT_EDGE). The felt is
# xterm color 22, #005f00 -- the darkest green of the 256 -- so the darker
# one is made: palette slot HIGHLIGHT_SLOT (a grey nothing here uses) is
# redefined as HIGHLIGHT_RGB for as long as the game runs, and put back
# as it was on the way out (see restore_palette). A terminal that can't
# redefine colors gets HIGHLIGHT_FALLBACK instead.
FELT_COLOR = 22  # #005f00 -- the table's felt
HIGHLIGHT_SLOT = 239
HIGHLIGHT_SLOT_RGB = (0x4E, 0x4E, 0x4E)  # the slot's standard color, put back on the way out
HIGHLIGHT_RGB = (0x00, 0x48, 0x00)
HIGHLIGHT_FALLBACK = 16  # black
OCHRE = 172  # #d78700
HIGHLIGHT_EDGE = "▐", "▌"

# The dealer's crease: a ▓ border round a ░ felt-grain fill, with a clear
# strip of plain felt behind any text on it.
CREASE_EDGE = "▓"
CREASE_FILL = "░"
SPOT_DIVIDER = "▓"  # between the player spots' wager blocks, matching the crease's sides
TABLE_MARGIN = "▓"  # the felt either side of the table, out to the rail, matching the crease
# The dealer's peek, mid-way along the crease's top border: five cells of
# gray on an odd-width border, six on an even one -- the middle one or two
# darker -- so it sits dead center either way.
PEEK_SHADE, PEEK_DARK = "▒", "▓"


def peek_cells(border_w: int) -> Tuple[int, str]:
    """Where the peek starts along a border `border_w` cells wide, and its
    cells: '▒▒▓▒▒' (odd) or '▒▒▓▓▒▒' (even)."""
    width, dark = (5, 1) if border_w % 2 else (6, 2)
    side = PEEK_SHADE * ((width - dark) // 2)
    return (border_w - width) // 2, side + PEEK_DARK * dark + side


# (true count, 1:10 spread, 1:12 spread, 1:15 spread) reference tables.
BET_SPREAD_TABLES: List[Tuple[str, List[Tuple[str, str, str, str]]]] = [
    ("$10 Table", [
        ("< +1", "$10", "$10", "$10"),
        ("+1", "$20", "$20", "$20"),
        ("+2", "$40", "$40", "$40"),
        ("+3", "$60", "$60", "$80"),
        ("+4", "$80", "$90", "$120"),
        ("> +5", "$100", "$120", "$150"),
    ]),
    ("$25 Table", [
        ("< +1", "$25", "$25", "$25"),
        ("+1", "$50", "$50", "$50"),
        ("+2", "$100", "$100", "$100"),
        ("+3", "$150", "$150", "$200"),
        ("+4", "$200", "$225", "$300"),
        ("> +5", "$250", "$300", "$375"),
    ]),
    ("$100 Table", [
        ("< +1", "$100", "$100", "$100"),
        ("+1", "$200", "$200", "$200"),
        ("+2", "$400", "$400", "$400"),
        ("+3", "$600", "$600", "$800"),
        ("+4", "$800", "$900", "$1200"),
        ("> +5", "$1000", "$1200", "$1500"),
    ]),
]

# (row, col) -> (y, x, height, width) for the currently-drawn wager cells,
# used to hit-test mouse clicks. Populated by the most recent render() call.
CellRects = Dict[Union[str, Tuple[int, int]], Tuple[int, int, int, int]]


# Where this frame's felt is -- (top row, bottom row, left column, right
# column), inclusive -- and the card backs' color, both set by render().
# Anything drawn on the felt in a color with no background of its own (plain
# text, red/white/blue) gets that color's felt twin instead (FELT_TWINS, set
# up in init_colors), so it sits on the felt rather than punching a hole in it.
_felt: Optional[Tuple[int, int, int, int]] = None
# The spot being played sits on brighter felt -- a region inside _felt, with
# its own twins (BRIGHT_TWINS).
_bright: Optional[Tuple[int, int, int, int]] = None
_card_back_pair = 0
# The last frame render() drew, (args, kwargs) -- what an overlay redraws
# under itself after the window changes size.
_LAST_FRAME = None
FELT_TWINS: Dict[int, int] = {}
BRIGHT_TWINS: Dict[int, int] = {}


def _within(rect: Optional[Tuple[int, int, int, int]], y: int, x: int) -> bool:
    return rect is not None and rect[0] <= y <= rect[1] and rect[2] <= x <= rect[3]


def _on_felt(y: int, x: int, attr: int) -> int:
    twins = BRIGHT_TWINS if _within(_bright, y, x) else (FELT_TWINS if _within(_felt, y, x) else None)
    if twins:
        twin = twins.get(curses.pair_number(attr & curses.A_COLOR))
        if twin is not None:
            return (attr & ~curses.A_COLOR) | curses.color_pair(twin)
    return attr


def _safe_addstr(win, y: int, x: int, text: str, attr: int = 0) -> None:
    max_y, max_x = win.getmaxyx()
    if y < 0 or y >= max_y or x >= max_x:
        return
    available = max_x - x - 1  # curses can't write into the very last cell
    if available <= 0:
        return
    try:
        win.addstr(y, x, text[:available], casino_tui.with_base(_on_felt(y, x, attr)))
    except curses.error:
        pass


def _center_x(text: str, width: int, origin: int = 0) -> int:
    return origin + max(0, (width - len(text)) // 2)


def _center_x_right_bias(text: str, width: int, origin: int = 0) -> int:
    """Like _center_x, but when the text can't sit perfectly centered (an
    odd leftover gap), the extra column goes on the left, staggering the
    text one column right instead of left. Used for wager cell values."""
    pad = max(0, width - len(text))
    return origin + (pad + 1) // 2


def _draw_window_border(win, max_y: int, max_x: int, title: str = "", felt_through: int = 0) -> None:
    """The table's rail: a gold double-line frame around the whole window,
    with `title` set into it, centered, along the bottom. Along the felt --
    its top, and its sides down through row `felt_through` -- the rail sits
    on the felt's green; below that, on the screen's black. The bottom-right
    corner cell is the one spot curses refuses a normal addstr() into (it
    can't advance the cursor past it), so that one character goes in with
    insstr() instead, which writes without moving the cursor."""
    if max_y < 2 or max_x < 2:
        return
    rail = curses.color_pair(RAIL_PAIR) | curses.A_BOLD
    on_felt = curses.color_pair(RAIL_FELT_PAIR) | curses.A_BOLD
    try:
        win.addstr(0, 0, "╔" + "═" * (max_x - 2) + "╗", on_felt if felt_through > 0 else rail)
    except curses.error:
        pass
    for row in range(1, max_y - 1):
        attr = on_felt if row <= felt_through else rail
        try:
            win.addstr(row, 0, "║", attr)
        except curses.error:
            pass
        try:
            win.insstr(row, max_x - 1, "║", attr)
        except curses.error:
            pass
    try:
        win.addstr(max_y - 1, 0, "╚" + "═" * (max_x - 2), rail)
    except curses.error:
        pass
    try:
        win.insstr(max_y - 1, max_x - 1, "╝", rail)
    except curses.error:
        pass
    if title and len(title) + 4 < max_x:
        _safe_addstr(win, max_y - 1, (max_x - len(title) - 2) // 2, f" {title} ", rail)


def _draw_gold_divider(win, y: int, max_x: int) -> None:
    """A gold double line across the window, joined to the rail at both ends
    -- the felt's bottom edge, so on the felt's green."""
    rail = curses.color_pair(RAIL_FELT_PAIR) | curses.A_BOLD
    try:
        win.addstr(y, 0, "╠" + "═" * (max_x - 2), rail)
    except curses.error:
        pass
    try:
        win.insstr(y, max_x - 1, "╣", rail)
    except curses.error:
        pass


_felt_logo = {"on": False}  # set by init_colors: whether the felt logo's green could be made


def _draw_felt_logo(win, y: int, x: int) -> None:
    """FELT_LOGO with its top left at (y, x): each filled cell solid dark
    green -- a colored space, which every terminal font fills edge to edge,
    where a block character like "█" may only fill a band across the cell."""
    if not _felt_logo["on"]:
        return
    attr = curses.color_pair(FELT_LOGO_PAIR)
    for dy, row in enumerate(FELT_LOGO):
        for start, run in _runs(row, "█"):
            _safe_addstr(win, y + dy, x + start, " " * run, attr)


def _runs(row: str, ch: str) -> List[Tuple[int, int]]:
    """(start, length) of each run of `ch` in `row`."""
    out: List[Tuple[int, int]] = []
    i = 0
    while i < len(row):
        if row[i] == ch:
            j = i
            while j < len(row) and row[j] == ch:
                j += 1
            out.append((i, j - i))
            i = j
        else:
            i += 1
    return out


def _draw_highlight(win, y: int, x: int, text: str, attr: int) -> None:
    """`text` on its dark-green highlight (see HIGHLIGHT_BG), its ends
    shaded off into the felt (HIGHLIGHT_EDGE) -- the rules banner."""
    left, right = HIGHLIGHT_EDGE
    edge = curses.color_pair(HIGHLIGHT_EDGE_PAIR)
    if left:
        _safe_addstr(win, y, x - len(left), left, edge)
    _safe_addstr(win, y, x, text, attr)
    if right:
        _safe_addstr(win, y, x + len(text), right, edge)


def _draw_filled_banner(win, y: int, x: int, width: int, text: str, attr: int) -> None:
    """A full-width color-filled bar (not just colored text on an
    otherwise blank row) with the given text centered on top of it."""
    _safe_addstr(win, y, x, " " * width, attr)
    _safe_addstr(win, y, _center_x(text, width, x), text, attr)


def _emph(text: str) -> str:
    return f"*** {text} ***"


def _emph_compact(text: str) -> str:
    """Single-asterisk emphasis for a collapsed (already-completed) split
    hand's value, and for the live value of a spot that has any splits --
    distinguishes them from the '*** N ***' treatment an unsplit hand gets."""
    return f"*{text}*"


def _display_label(label: str) -> str:
    """ALL CAPS, with a spelled-out suit folded into its glyph
    ("...Diamonds" -> "...♦"), e.g. "Suited 7-7-7 Diamonds" -> "SUITED 7-7-7♦"."""
    return label.upper().replace(" DIAMONDS", "♦")


def _card_color(card: Card) -> int:
    return curses.color_pair(1) if card.is_red else curses.color_pair(2)


def draw_card(win, y: int, x: int, card: Optional[Card], face_down: bool = False) -> None:
    """One card, CARD_W x CARD_H: a white face (black or red rank and suit)
    or a back (this shoe's red or blue lattice, white-edged), squared off
    half a cell in from its footprint, its dark shadow in the outer half (see
    CARD_EDGE_TOP). A card fanned over another casts that shadow on it: a
    dark line between the two."""
    edge = curses.color_pair(CARD_EDGE_PAIR)
    if face_down or card is None:
        rows, face = CARD_BACK_ROWS, curses.color_pair(_card_back_pair)
    else:
        tag = f"{card.short_rank}{card.glyph}"
        inner = CARD_W - 2
        rows = [f"{tag:<{inner}}", f"{card.glyph:^{inner}}", f"{tag:>{inner}}"]
        face = curses.color_pair(CARD_RED_PAIR if card.is_red else CARD_BLACK_PAIR) | curses.A_BOLD
    _safe_addstr(win, y, x, CARD_EDGE_TOP, edge)
    for i, row in enumerate(rows, start=1):
        _safe_addstr(win, y + i, x, CARD_EDGE_LEFT, edge)
        _safe_addstr(win, y + i, x + 1, row, face)
        _safe_addstr(win, y + i, x + CARD_W - 1, CARD_EDGE_RIGHT, edge)
    _safe_addstr(win, y + CARD_H - 1, x, CARD_EDGE_BOTTOM, edge)


def _card_block_width(hand: Hand, max_cards: Optional[int] = MAX_CARDS_IN_GRID) -> int:
    """Actual on-screen width of a hand's fanned card row as currently
    drawn -- i.e. draw_hand()'s footprint for however many cards it has
    right now (capped at max_cards, same as draw_hand itself), not a
    worst-case width. Used to keep a hand's cards centered on their
    actual width as it grows, rather than left-biased inside a slot
    sized for the maximum possible hand. max_cards=None means uncapped
    (the dealer's row -- it has no overflow ticker to fall back on, so
    its whole hand is always shown, however long it gets)."""
    n = len(hand.cards) if max_cards is None else min(len(hand.cards), max_cards)
    if n <= 0:
        return 0
    return CARD_W + FAN_OFFSET * (n - 1)


def draw_dealer_cards(
    win, base_y: int, x: int, hand: Hand, hide_hole: bool, max_cards: Optional[int] = None,
) -> None:
    """The dealer's hand renders differently from every other hand at the
    table: while the hole card is still hidden (an ordinary 2-card hand,
    pre-peek/pre-reveal -- including mid-animation, where max_cards caps
    how many of those 2 cards have actually been "dealt" on screen so
    far), it's drawn as a stack -- the up-card fully visible on top, the
    hole card nudged down-and-right just enough to peek out from behind it
    -- instead of the side-by-side fan every other hand uses. Once
    revealed (dealer_revealed), or if the dealer somehow already has more
    than 2 cards while still flagged hidden (shouldn't happen), this falls
    back to the ordinary fanned row -- covers the dealer's later hits
    during their own turn, animated exactly as before (draw_hand)."""
    if hide_hole and len(hand.cards) <= 2:
        shown = len(hand.cards) if max_cards is None else min(len(hand.cards), max_cards)
        if shown >= 2:
            draw_card(win, base_y + DEALER_STACK_DY, x + DEALER_STACK_DX, None, face_down=True)
        if shown >= 1:
            draw_card(win, base_y, x, hand.cards[0], face_down=False)
        return
    draw_hand(win, base_y, x, hand, hide_hole=hide_hole, max_cards=max_cards)


def draw_hand(
    win, base_y: int, x: int, hand: Hand, hide_hole: bool = False, hide_last: bool = False,
    max_cards: Optional[int] = MAX_CARDS_IN_GRID,
) -> None:
    last_index = len(hand.cards) - 1
    for i, card in enumerate(hand.cards):
        if max_cards is not None and i >= max_cards:
            break  # rendered separately as an overflow-ticker chip -- see _draw_overflow_chips
        face_down = (hide_hole and i == 1) or (hide_last and i == last_index)
        draw_card(win, base_y, x + i * FAN_OFFSET, card, face_down=face_down)


def _draw_overflow_chips(win, y: int, x: int, width: int, hand: Hand, hide_last: bool = False) -> None:
    """Cards past the 12-card visual limit (all but statistically
    impossible in real play without busting first -- a backup path, not
    something expected to actually appear) as a rolling ticker of compact
    colored rank+suit chips: as more cards are pulled, older ones scroll
    out of view to the left to make room, with a '+N' counter for however
    many are currently off-screen."""
    if len(hand.cards) <= MAX_CARDS_IN_GRID:
        return
    overflow = list(enumerate(hand.cards[MAX_CARDS_IN_GRID:], start=MAX_CARDS_IN_GRID))
    last_index = len(hand.cards) - 1
    chip_w = 3  # 2-char rank+suit tag, plus a 1-col gap
    max_fit = max(1, width // chip_w)
    visible = overflow[-max_fit:]
    hidden = len(overflow) - len(visible)

    cx = x
    if hidden > 0:
        marker = f"+{hidden} "
        if cx + len(marker) <= x + width:
            _safe_addstr(win, y, cx, marker, curses.A_DIM)
            cx += len(marker)
    for i, card in visible:
        tag = "??" if (hide_last and i == last_index) else f"{card.short_rank}{card.glyph}"
        if cx + len(tag) > x + width:
            break
        _safe_addstr(win, y, cx, tag, _card_color(card))
        cx += len(tag) + 1


def hand_value_label(hand: Hand, hide_hole: bool = False, resolved: bool = False) -> str:
    if hide_hole and len(hand.cards) >= 1:
        return str(hand.cards[0].value)

    if hand.double_hidden and hand.cards:
        # The double-down card is face down -- show the total for just the
        # original two cards, with a placeholder for the hidden one.
        visible = Hand(cards=hand.cards[:-1])
        if visible.is_blackjack:
            return "21"
        if visible.is_soft:
            return f"{visible.best_value - 10}/{visible.best_value} + ??"
        return f"{visible.best_value} + ??"

    if hand.is_bust:
        # No "BUST" suffix here -- the hand's own banner already says it.
        return str(hand.best_value)
    if hand.is_blackjack:
        return "21"
    if hand.is_soft and not resolved:
        # e.g. "6/16" -- shows both totals for as long as the Ace could
        # still count as either 1 or 11. Once the hand is done being played
        # (stood, doubled, dealer stopped drawing, ...) it collapses to the
        # single value it's actually standing on.
        return f"{hand.best_value - 10}/{hand.best_value}"
    return str(hand.best_value)


def hand_status_text(hand: Hand, spot: Spot, round_: Round) -> str:
    """Text for the line above a hand's cards -- interactive prompts only.
    The hand's actual result (Win/Lose/Push/Surrendered/BLACKJACK/BUST) is
    NOT shown here; that lives only in the spot's settlement banner below
    the wager box, so a hand's outcome is never announced twice in two
    different spots on screen."""
    if round_ is None:
        return ""
    if round_.phase == Phase.EARLY_SURRENDER and round_.current_prelim_spot() is spot:
        return "Early Surrender?"
    if round_.phase == Phase.INSURANCE and round_.current_prelim_spot() is spot:
        kind = round_.insurance_prompt_kind(spot)
        return "Even Money?" if kind == "even_money" else "Insurance?"
    if round_.phase == Phase.DOUBLE_BLACKJACK and round_.current_prelim_spot() is spot:
        return "Double?"
    return ""


def _dealer_banner(round_: Optional[Round]) -> Tuple[str, int]:
    """The banner on the line below the dealer's cards, (text, curses attr):
    only a dealer blackjack or a dealer bust gets one -- ("", 0) otherwise.
    Each player spot's own banner then just shows that hand's ordinary
    result (a loss to the blackjack is a plain "Lose")."""
    if round_ is None or not round_.dealer_revealed:
        return "", 0
    if round_.dealer_has_blackjack:
        return "DEALER BLACKJACK", curses.color_pair(DEALER_BJ_PAIR) | curses.A_BOLD
    if round_.dealer_hand.is_bust:
        return "DEALER BUST", curses.color_pair(DEALER_BUST_PAIR) | curses.A_BOLD
    return "", 0


def money(x: float) -> str:
    return f"${x:,.2f}"


def _wager_text(amount: float) -> str:
    """Whole-dollar wagers show with no decimals, same as before; a
    half-dollar main wager shows its one decimal ("25.5"), never trailing
    zeros -- side-bet wagers never reach this since they stay whole-dollar."""
    return f"{amount:,.0f}" if amount == int(amount) else f"{amount:,.1f}"


def rules_summary(session: GameSession) -> str:
    # Every field on this line is next-shuffle-only -- shows the shoe/rules
    # actually in effect right now (shoe.num_decks/penetration, session.
    # active_rules), never a change the player has already queued up for
    # the *next* shoe (session.rules may already differ -- see
    # GameSession.has_pending_rule_changes and the "* Rule Changes
    # Pending *" flag drawn alongside this line in render()).
    # The payout and soft-17 rules are printed in full on the felt (see
    # felt_rules), so this line just tags them: 3:2 or 6:5, S17 or H17. The
    # surrender, DAS and RSA rules apply as soon as they're changed.
    shoe = session.shoe
    active = session.active_rules
    r = session.rules
    soft17 = "H17" if active.hit_soft_17 else "S17"
    surr = {"off": "NO SURRENDER", "early": "EARLY SURRENDER", "late": "LATE SURRENDER"}[r.surrender]
    das = "DAS" if r.das else "NO DAS"
    rsa = "RSA" if r.rsa else "NO RSA"
    return (
        f"{shoe.num_decks} DECK  •  {shoe.effective_penetration:.0%}  •  "
        f"{format_blackjack_payout(active.blackjack_payout)}  •  {soft17}  •  {surr}  •  {das}  •  {rsa}"
    )


def _bet_range(lo: float, hi: float) -> str:
    return f"Min ${lo:,.0f} – Max ${hi:,.0f}"


def _bet_range_short(lo: float, hi: float) -> str:
    return f"${lo:,.0f}–${hi:,.0f}"


def table_status_summary(session: GameSession, width: Optional[int] = None) -> str:
    """The table's limits: the main bet's, then the side bets' -- as one
    range when every side bet in play shares it, else bet by bet. Given a
    `width` the full wording doesn't fit in, the ranges shorten to
    "$5–$100"."""
    text = ""
    for rng in (_bet_range, _bet_range_short):
        text = "  •  ".join(_limits_parts(session, rng))
        if width is None or len(text) <= width:
            break
    return text


def _limits_parts(session: GameSession, rng) -> Tuple[str, str]:
    """The main bet's limits and the side bets', each worded with `rng`."""
    r = session.rules
    bets = [(SIDE_BET_LABELS[k], getattr(r, k)) for k in ("power_poker", "star21", "dealer_buster") if getattr(r, k).enabled]
    table = f"TABLE: {rng(r.table_min, r.table_max)}"
    if not bets:
        side = "No Side Bets"
    elif len({(b.min_bet, b.max_bet) for _, b in bets}) == 1:
        names = " & ".join(name for name, _ in bets)
        who = "All Side Bets are" if len(bets) == 3 else f"{names} {'is' if len(bets) == 1 else 'are'}"
        side = f"{who} {rng(bets[0][1].min_bet, bets[0][1].max_bet)}"
    else:
        side = "  •  ".join(f"{name} {rng(b.min_bet, b.max_bet)}" for name, b in bets)
    return table, side


def limits_lines(session: GameSession, width: int) -> List[str]:
    """The table's limits as they fit in `width` columns: on one line if they
    can (see table_status_summary), else the main bet's over the side bets'
    -- each line in the fullest wording that fits, and cut short only as a
    last resort."""
    one = table_status_summary(session, width)
    if len(one) <= width:
        return [one]
    lines = []
    for part in range(2):
        full, short = _limits_parts(session, _bet_range)[part], _limits_parts(session, _bet_range_short)[part]
        lines.append(full if len(full) <= width else short[: max(0, width)])
    return lines


def _net_return(round_: Round) -> float:
    """Net amount this round has returned to the player so far, across all
    spots' main wagers, side bets, and insurance combined: negative
    (a debit) for whatever's still at risk, offset by whatever's already
    been credited back as results settle. Right after the deal, with
    nothing settled yet, this is simply -(everything wagered); once the
    round is fully settled, it's the round's true net win/loss."""
    total_wagered = sum(hand.bet for spot in round_.spots for hand in spot.hands)
    total_wagered += sum(spot.insurance_wager for spot in round_.spots)
    total_wagered += sum(sum(spot.side_bet_wagers.values()) for spot in round_.spots)
    total_wagered += sum(spot.dealer_bets_total for spot in round_.spots)
    total_returned = sum(r.payout for r in round_.results)
    total_returned += sum(r.win_amount for r in round_.side_bet_results)
    total_returned += sum(spot.dealer_returned_total for spot in round_.spots)
    return total_returned - total_wagered


def _display_stats(session: GameSession, round_: Optional[Round], animating: bool = False) -> Stats:
    """The Stats snapshot to actually show on screen -- session.stats
    itself whenever it's safe to reveal (no round in progress, or the
    active round has fully settled AND the deal animation isn't still
    playing), otherwise round_.stats_before, a snapshot frozen from just
    before the round began. Without this, a sharp player could read
    outcomes (an immediate blackjack, a side bet win) off the stats
    panel's numbers ticking up before the deal animation or settlement
    banners ever reveal them -- the `animating` check matters on its own
    here: a single-hand round with an instant blackjack against a non-peek
    up-card fully settles (Phase.SETTLED) inside Round.__init__, well
    before _animate_deal even starts, so phase alone isn't enough."""
    if round_ is None or (round_.phase == Phase.SETTLED and not animating):
        return session.stats
    return round_.stats_before


def _signed_money(x: float) -> str:
    return f"{'+' if x >= 0 else ''}{money(x)}"


def _streak_text(s: Stats) -> str:
    """"W2" / "L3" / "P1", or "-" before the session's first result."""
    return f"{s.current_streak_kind}{s.current_streak}" if s.current_streak else "-"


def lifetime_stats_columns(s: Stats) -> Tuple[List[Tuple[str, str]], List[Tuple[str, str]]]:
    """The full Lifetime Stats table (8 + 6 rows), shown unabridged on both the
    Main UI and the 'stats' full-screen command -- overall P/L and hand
    tallies only. Per-category side-bet occurrence/win data lives in its
    own dedicated per-bet tables instead -- see sidebet_stats_tables()."""
    ev = s.ev_percent()
    rows = [
        ("EV %", f"{ev:+.2f}%" if ev is not None else "N/A"),
        ("Total Lifetime P/L $", _signed_money(s.total_lifetime_pl())),
        ("Total Main Bet P/L $", _signed_money(s.lifetime_main_pl)),
        ("Total Side Bet P/L $", _signed_money(s.lifetime_sidebet_pl)),
        ("Power Poker P/L $", _signed_money(s.lifetime_power_poker_pl)),
        ("Star 21 P/L $", _signed_money(s.lifetime_star21_pl)),
        ("Dealer Buster P/L $", _signed_money(s.lifetime_dealer_buster_pl)),
        # What the dealer's bets cost (a push's came back), so Main, Side
        # Bet and Dealer Tips add up to the Total Lifetime P/L.
        ("Total Dealer Tips $", _signed_money(s.lifetime_dealer_bet_pl)),
        ("Sessions Played", str(s.sessions_played)),
        ("Total Hands Dealt", str(s.hands_lifetime)),
        ("Player Wins", str(s.player_wins)),
        ("Dealer Wins", str(s.dealer_wins)),
        ("Pushes", str(s.pushes)),
        ("Surrenders", str(s.surrenders_lifetime)),
    ]
    return rows[:STATS_LIFETIME_ROWS], rows[STATS_LIFETIME_ROWS:]


def session_stats_columns(s: Stats) -> Tuple[List[Tuple[str, str]], List[Tuple[str, str]]]:
    """The full Session Stats table (2x9), shown unabridged on both the
    Main UI and the 'stats' full-screen command."""
    col1 = [
        ("Player Wins", str(s.session_player_wins)),
        ("Dealer Wins", str(s.session_dealer_wins)),
        ("Pushes", str(s.session_pushes)),
        ("Surrenders", str(s.surrenders)),
        ("Doubles", str(s.doubles)),
        ("Splits", str(s.splits)),
        ("Player Blackjacks", str(s.player_blackjacks)),
        ("Dealer Blackjacks", str(s.dealer_blackjacks)),
        ("Dealer 21s", str(s.dealer_21s)),
    ]
    col2 = [
        ("Shoes Played", f"{s.shoes_played:.2f}"),
        ("Hands Dealt", str(s.hands_this_session)),
        ("Session P/L $", _signed_money(s.session_pl())),
        ("Main Bet P/L $", _signed_money(s.session_main_pl)),
        ("Side Bet P/L $", _signed_money(s.session_sidebet_pl)),
        ("Dealer Tips $", _signed_money(s.session_dealer_bet_pl)),  # Main + Side + Tips = Session P/L
        ("Aces / Tens Split", f"{s.aces_split} / {s.tens_split}"),
        ("Dealer Busts", str(s.dealer_busts)),
        ("Current Streak", _streak_text(s)),
    ]
    return col1, col2


# One dedicated table per side bet on the 'stats' screen: category name,
# payout, how many times it's been dealt (occurred at all, wagered or
# not), and how many times it actually won (occurred *and* the player had
# a wager riding on it). Star 21 always shows its full 9-category standard
# table and Buster its 6-category multi-deck table, regardless of the
# shoe's live deck count, so this lifetime history reads the same no
# matter what the table's playing right now -- only the *live* inline
# payout tables (see payout_tables_for) track the deck-count-specific
# variant actually in effect.
SIDEBET_STATS_TABLES = (
    ("power_poker", "power_poker", "POWER POKER"),
    ("star21", "star21_standard", "STAR 21"),
    ("dealer_buster", "buster_multi", "BUSTER"),
)


def _sidebet_lifetime_pl(s: Stats, bet_key: str) -> float:
    return {
        "power_poker": s.lifetime_power_poker_pl,
        "star21": s.lifetime_star21_pl,
        "dealer_buster": s.lifetime_dealer_buster_pl,
    }[bet_key]


def sidebet_stats_tables(
    payouts: Dict[str, Dict[str, float]], s: Stats
) -> List[Tuple[str, List[Tuple[str, str, str, str]]]]:
    """Returns [(title, rows)] for the 3 side bets, each row a (category,
    payout, dealt, won) tuple, sorted lowest payout to highest."""
    tables: List[Tuple[str, List[Tuple[str, str, str, str]]]] = []
    for bet_key, table_key, title in SIDEBET_STATS_TABLES:
        table_payouts = payouts[table_key]
        raw = [
            (
                _fold_diamonds(label),
                table_payouts[key],
                s.sidebet_occurrence_count(bet_key, key),
                s.sidebet_win_count(bet_key, key),
            )
            for key, label in categories_for_table(table_key)
        ]
        raw.sort(key=lambda row: row[1])
        rows = [(name, format_odds(payout), str(dealt), str(won)) for name, payout, dealt, won in raw]
        tables.append((title, rows))
    return tables


def felt_rules(session: GameSession) -> str:
    """The rules printed on the felt, as the shoe in play deals them (a
    change made for the next shoe shows once it's cut)."""
    active = session.active_rules
    payout = format_blackjack_payout(active.blackjack_payout).replace(":", " TO ")
    soft17 = "HITS" if active.hit_soft_17 else "STANDS"
    return f"BLACKJACK PAYS {payout}  ·  DEALER {soft17} ON SOFT 17  ·  INSURANCE PAYS 2 TO 1"


SHOE_W = 30  # the shoe's and the tray's inside, in columns
SHOE_ROWS = 2  # ... and in rows


def shoe_gauge(total: int, remaining: int, cut_remaining: int, width: int = SHOE_W) -> Tuple[int, Optional[int]]:
    """How the shoe looks across `width` columns, front (the dealer's end)
    first: how many columns its remaining cards fill, and the column the cut
    card sits at -- the cards in front of it are what's left to deal before
    the shuffle (None once it's been reached)."""
    stack = round(width * remaining / total) if total else 0
    if remaining == 0:
        stack = 0
    elif stack == 0:
        stack = 1
    ahead = remaining - cut_remaining
    if ahead <= 0:
        return stack, None
    return stack, min(stack - 1, max(0, round(width * ahead / total)))


def _draw_card_box(win, y: int, x: int, title: str, fill: int, cut: Optional[int], front_left: bool) -> None:
    """A shoe or discard tray: a dark box with a stack of cards in this
    shoe's back color (each column a card edge), filled `fill` columns from
    its front -- the left on the shoe, the right on the tray, the ends
    nearest the dealer -- with a yellow cut card at column `cut`."""
    # (the frame: a gray half-cell band hugging the box, its corners rounded
    # with quarter blocks)
    frame = curses.color_pair(SHOE_EDGE_PAIR)
    _safe_addstr(win, y, x + 1, title, curses.color_pair(SHOE_FRAME_PAIR) | curses.A_BOLD)
    _safe_addstr(win, y + 1, x, "▗" + "▄" * SHOE_W + "▖", frame)
    for row in range(SHOE_ROWS):
        line_y = y + 2 + row
        _safe_addstr(win, line_y, x, "▐", frame)
        _safe_addstr(win, line_y, x + 1, " " * SHOE_W, curses.color_pair(SHOE_EMPTY_PAIR))
        start = x + 1 if front_left else x + 1 + SHOE_W - fill
        _safe_addstr(win, line_y, start, "│" * fill, curses.color_pair(_card_back_pair))
        if cut is not None:
            cut_x = x + 1 + cut if front_left else x + SHOE_W - cut
            _safe_addstr(win, line_y, cut_x, "█", curses.color_pair(CUT_CARD_PAIR))
        _safe_addstr(win, line_y, x + SHOE_W + 1, "▌", frame)
    _safe_addstr(win, y + 2 + SHOE_ROWS, x, "▝" + "▀" * SHOE_W + "▘", frame)


def draw_shoe_and_tray(win, session: GameSession, round_: Optional[Round], y: int, tray_x: int, shoe_x: int) -> None:
    """The dealing shoe at the dealer's side of the table -- the right, as
    the players see it -- emptying as it's dealt, its yellow cut card coming
    up toward the front, and the discard tray on the left, filling as each
    round is cleared away: between them, how far into the shoe the game is."""
    shoe = session.shoe
    total = shoe.total_cards
    on_table = len(round_.drawn) if round_ is not None else 0
    discards = max(0, shoe.cards_dealt - on_table)
    cut_remaining = total - round(shoe.effective_penetration * total)
    stack, cut = shoe_gauge(total, shoe.cards_remaining, cut_remaining)
    _draw_card_box(win, y, shoe_x, f"SHOE  {shoe.cards_remaining} cards · {shoe.cards_remaining / 52:.1f} decks",
                   stack, cut, front_left=True)
    tray = round(SHOE_W * discards / total) if total else 0
    _draw_card_box(win, y, tray_x, f"DISCARDS  {discards} cards · {discards / 52:.1f} decks",
                   tray if discards == 0 or tray else 1, None, front_left=False)


WAGER_EDGE = "▒"  # the main wager's spot: a rectangle, mid shade round its edge...
WAGER_FILL = "░"  # ...and light shade inside, round the chip
ZERO_WAGER = "▼"  # a main wager of 0, in place of "0"


def _draw_wager_spot(win, y: int, x: int, width: int, shade_attr: int) -> None:
    """The main wager's spot: a three-row rectangle of the spot's color, mid
    shade all round its edge and light shade along the middle, where the
    chip sits."""
    _safe_addstr(win, y, x, WAGER_EDGE * width, shade_attr)
    _safe_addstr(win, y + 1, x, WAGER_EDGE + WAGER_FILL * (width - 2) + WAGER_EDGE, shade_attr)
    _safe_addstr(win, y + 2, x, WAGER_EDGE * width, shade_attr)


def _chip_text(text: str, width: int) -> str:
    """Text as it sits on its chip: a space either side, where there's room."""
    return f" {text} " if len(text) + 2 <= width else text


def chip_key(amount: float) -> Optional[str]:
    """The chip a wager's shown on: the biggest one it reaches (blue for
    anything under $1), or None for $0."""
    if amount <= 0:
        return None
    key = chips_m.CHIPS[0].key
    for chip in chips_m.CHIPS:
        if amount >= chip.value:
            key = chip.key
    return key


def chip_pair(amount: float) -> Optional[int]:
    """The color pair of the chip an amount's shown on, or None for $0 --
    the very pair the chip chart and the buy-in window color that chip with
    (casino/chip_ui.py), so a chip is one color everywhere."""
    key = chip_key(amount)
    return None if key is None else chip_ui.CHIP_PAIR_BASE + chips_m.KEYS.index(key)


def _draw_wager_cell(
    win,
    box_y: int,
    box_x: int,
    col: int,
    session: GameSession,
    round_: Optional[Round],
    betting: bool,
    bet_row: int,
    bet_col: int,
    bet_edit_buffer: str,
    input_focus: str,
    dim: bool = False,
) -> None:
    is_focused = betting and input_focus == "wager" and bet_row == 0 and bet_col == col
    spot = round_.spot_at(col) if round_ is not None else None
    if spot is not None:
        amount = sum(h.bet for h in spot.hands)
    elif round_ is not None:
        amount = 0.0  # (a spot left out of this round shows open)
    else:
        amount = session.wagers[col]
    if is_focused and bet_edit_buffer:
        text = bet_edit_buffer
    else:
        text = _wager_text(amount) if amount else ZERO_WAGER
    _draw_wager_spot(win, box_y, box_x, MAIN_WAGER_BOX_W, curses.color_pair(SPOT_PAIRS["main"]) | (curses.A_DIM if dim else 0))
    if is_focused:
        attr = curses.A_REVERSE
    else:
        # The amount sits on a chip in the casino color for its size (on the
        # felt, black and dark colors only read as a chip, not as text).
        pair = chip_pair(amount)
        attr = (curses.color_pair(pair) | curses.A_BOLD if pair is not None else 0) | (curses.A_DIM if dim else 0)
    text = _chip_text(text, MAIN_WAGER_BOX_W)
    _safe_addstr(win, box_y + 1, _center_x_right_bias(text, MAIN_WAGER_BOX_W, box_x), text, attr)


# Each side bet's wager cell is permanently tinted in its own color, the
# same pairs used for that bet's plain (non-jackpot) win banner -- already
# white/black text, never the gold accent reserved for a bet's rarest hit.
SIDEBET_CELL_PAIR = {"power_poker": 8, "star21": 10, "dealer_buster": BUSTER_CELL_PAIR}


def _draw_sidebet_amounts(
    win,
    box_y: int,
    x: int,
    col: int,
    session: GameSession,
    round_: Optional[Round],
    betting: bool,
    bet_row: int,
    bet_col: int,
    bet_edit_buffer: str,
    input_focus: str,
    dim: bool = False,
) -> CellRects:
    rects: CellRects = {}
    for slot, row in enumerate((1, 2, 3)):
        key = ROW_KEYS[row]
        rule = getattr(session.rules, key)
        sub_x = x + slot * (SIDEBET_BOX_W + SIDEBET_BOX_GAP)
        is_focused = betting and input_focus == "wager" and bet_row == row and bet_col == col
        if not rule.enabled:
            # Greyed out and, per enabled_rows() in _main, simply never
            # reachable by the row scroller (or a mouse click) --
            # unselectable, not just styled.
            _draw_sidebet_banner(win, box_y, sub_x, "Off", curses.color_pair(BUTTON_PAIRS["off"]))
            continue
        spot = round_.spot_at(col) if round_ is not None else None
        if spot is not None:
            wager = spot.side_bet_wagers.get(key, 0.0)
        elif round_ is not None:
            wager = 0.0
        else:
            wager = session.side_bet_wagers[col].get(key, 0.0)
        if is_focused and bet_edit_buffer:
            text = bet_edit_buffer
        elif wager > 0:
            text = f"{wager:,.0f}"
        else:
            # No wager on this bet yet -- the bet's own name fills the
            # cell in place of a bare "0", doubling as the zero value.
            text = SIDEBET_LABELS[slot]
        # The bet's own color, the whole width of the spot (reversed while
        # it has the focus). A spot sitting out goes a muted shade of it:
        # the terminal's dim would only fade the words, not the color.
        if dim and key in SPOT_IDLE_PAIRS:
            cell_attr = curses.color_pair(SPOT_IDLE_PAIRS[key])
        else:
            cell_attr = curses.color_pair(SIDEBET_CELL_PAIR[key]) | (curses.A_DIM if dim else 0)
        _draw_sidebet_banner(win, box_y, sub_x, text, (cell_attr | curses.A_REVERSE) if is_focused else cell_attr)
        rects[(row, col)] = (box_y, sub_x, 1, SIDEBET_BOX_W)
    return rects


def _draw_sidebet_banner(win, y: int, x: int, text: str, attr: int) -> None:
    """A side bet's spot: one line, SIDEBET_BOX_W wide, solid in its color,
    with the bet's name (or its wager) in the middle."""
    _safe_addstr(win, y, x, " " * SIDEBET_BOX_W, attr)
    _safe_addstr(win, y, _center_x_right_bias(text, SIDEBET_BOX_W, x), text[:SIDEBET_BOX_W], attr)


# (singular, plural) word forms for the split-hand tally, keyed by outcome.
_OUTCOME_WORDS = {
    "player_win": ("Win", "Wins"),
    "dealer_win": ("Loss", "Losses"),
    "push": ("Push", "Pushes"),
    "surrender": ("Surrender", "Surrenders"),
    "dd_win": ("DDWin", "DDWins"),
    "dd_loss": ("DDLoss", "DDLosses"),
}


def _spot_settlement_banner(round_: Optional[Round], spot_index: int) -> Tuple[str, int]:
    """Main-bet settlement banner: (text, curses attr). Shown as soon as
    this spot has at least one settled hand -- which can be well before
    the whole round reaches Phase.SETTLED, since a lone player blackjack
    or an accepted even money offer settles immediately (see engine.py's
    _settle_immediate_blackjacks/_record_settlement), independent of
    whatever the rest of the round is still doing.

    Most outcomes get the standard "Win/Lose/Push/Surrendered -
    $X returned" treatment (dark grass green) -- including a hand beaten
    by a dealer blackjack, or won on a dealer bust: those events get their
    own banner under the dealer's cards (see _dealer_banner), so each spot
    just reports what its hand did. A couple of specific outcomes read as
    a different *kind* of event and get their own color: an immediate
    player blackjack (yellow on dark purple) and a player bust (white on
    deep red); an accepted even money offer is still the standard green,
    per spec, just its own distinct label. A
    doubled hand's win/loss also keeps the standard green, just labeled
    "Double Down Win"/"Double Down Loss" instead of the plain Win/Lose.

    A single hand shows its full result word; a split spot's multiple
    hands instead tally spelled-out counts, e.g. "1 DDWin/2 Wins/1 Loss"
    (DDWin/Win/DDLoss/Loss/Push/Surrender, in that fixed order). A doubled
    hand's win or loss is its own DDWin/DDLoss category rather than folded
    into the plain Win/Loss counts -- reporting it as an ordinary win/loss
    would misstate how many hands actually won or lost, since twice the
    money was riding on that one hand. A split hand can never itself be a
    blackjack or have taken even money (see Hand.is_blackjack), so the
    tally is always the standard color."""
    if round_ is None:
        return "", 0
    results = [r for r in round_.results if r.spot_index == spot_index]
    if not results:
        return "", 0
    total = sum(r.payout for r in results)
    standard_attr = curses.color_pair(STANDARD_SETTLEMENT_PAIR) | curses.A_BOLD

    if len(results) == 1:
        r = results[0]
        hand = r.hand
        if hand.even_money_taken:
            text, attr = "EVEN MONEY", standard_attr
        elif hand.is_blackjack and r.outcome == "player_win":
            text, attr = "BLACKJACK", curses.color_pair(PLAYER_BJ_PAIR) | curses.A_BOLD
        elif hand.is_bust:
            text, attr = "BUST", curses.color_pair(BUST_PAIR) | curses.A_BOLD
        elif hand.doubled and r.outcome == "player_win":
            text, attr = "Double Down Win", standard_attr
        elif hand.doubled and r.outcome == "dealer_win":
            text, attr = "Double Down Loss", standard_attr
        else:
            text, attr = OUTCOME_LABELS[r.outcome], standard_attr
    else:
        counts: Dict[str, int] = {}
        for r in results:
            # A doubled hand's win/loss is tallied as its own DDWin/DDLoss
            # category, never folded into the plain Win/Loss counts -- see
            # the docstring above.
            if r.hand.doubled and r.outcome == "player_win":
                key = "dd_win"
            elif r.hand.doubled and r.outcome == "dealer_win":
                key = "dd_loss"
            else:
                key = r.outcome
            counts[key] = counts.get(key, 0) + 1
        parts = []
        for outcome in ("dd_win", "player_win", "dd_loss", "dealer_win", "push", "surrender"):
            if outcome not in counts:
                continue
            n = counts[outcome]
            singular, plural = _OUTCOME_WORDS[outcome]
            parts.append(f"{n} {singular if n == 1 else plural}")
        text = "/".join(parts)
        attr = standard_attr

    return f"{text} – ${total:,.2f} returned", attr


_SIDEBET_KEYS_ORDERED = ("power_poker", "star21", "dealer_buster")
_BANNER_FRAME_MS = 1500
_DEFAULT_BANNER_ATTR = curses.A_BOLD


def _buster_stage(label: str) -> int:
    """3-card bust -> 0, 4 -> 1, ... 7 -> 4, 8+ -> 5."""
    if label.startswith("8+"):
        return 5
    try:
        n = int(label.split()[0])
    except (ValueError, IndexError):
        return 0
    return max(0, min(5, n - 3))


def _sidebet_banner_attr(key: str, label: str) -> int:
    """Color for one side bet's win banner frame, by which side bet and
    which specific outcome it is (some outcomes get their own accent
    color within the side bet's base color)."""
    if key == "power_poker":
        if label == "Royal Flush":
            return curses.color_pair(9) | curses.A_BOLD
        return curses.color_pair(8) | curses.A_BOLD
    if key == "star21":
        if label == "Suited 7-7-7 Diamonds":
            return curses.color_pair(11) | curses.A_BOLD
        return curses.color_pair(10) | curses.A_BOLD
    if key == "dealer_buster":
        return curses.color_pair(BUSTER_PAIR_BASE + _buster_stage(label)) | curses.A_BOLD
    return _DEFAULT_BANNER_ATTR


def _spot_sidebet_wins(round_: Round, spot: Spot) -> List[Tuple[str, str, float]]:
    """[(key, label, win_amount), ...] for this spot's Power Poker/Star 21/
    Buster wins settled so far this round, in PP/S21/BUST order. Each
    settles at a different point (Power Poker and Star 21 immediately
    after the deal, Buster only once the dealer's hand is fully played
    out), so this list can grow over the course of the round rather than
    only appearing once everything is done."""
    wins: List[Tuple[str, str, float]] = []
    for key in _SIDEBET_KEYS_ORDERED:
        display_name = SIDE_BET_LABELS[key]
        for sb in round_.side_bet_results:
            if sb.spot_index == spot.index and sb.name == display_name and sb.win_amount > 0:
                wins.append((key, sb.label or display_name, sb.win_amount))
    return wins


def _spot_insurance_result(round_: Round, spot: Spot):
    """This spot's settled Insurance SideBetResult, if it placed one --
    None before the dealer's hole card is peeked, since Insurance can't
    resolve (win OR lose) any earlier than that."""
    for sb in round_.side_bet_results:
        if sb.spot_index == spot.index and sb.name == "Insurance":
            return sb
    return None


def _sidebet_banner_lines(round_: Optional[Round], spot: Spot) -> Tuple[Tuple[str, int], Tuple[str, int]]:
    """The side-bet banner's two rows, built as a list of paired frames
    that cycle together on a wall clock, one frame at a time, repeating --
    driven by _main's idle-timeout redraws, not a counter, so it keeps
    animating even with no keypress. Every frame pairs its own row-1 label
    with the SAME row 2: the combined "Side Bets Total" (dark gray),
    everything settled so far, Insurance's contribution included.
    Insurance gets its own row-1 frame -- "INSURANCE" in beige -- shown
    whether it won or lost, since taking insurance is worth confirming
    either way, not just when it pays off; unlike Power Poker/Star 21/
    Buster, it never gets its own row-2 total, just the shared one.

    Power Poker, Star 21, and Insurance each settle immediately (right
    after the deal, and right after the dealer's peek, respectively), so
    their frames can appear well before the round is fully settled;
    Dealer Buster can't resolve until the dealer's hand is fully played
    out, so its frame only ever shows up once everything else is done."""
    empty = ("", _DEFAULT_BANNER_ATTR)
    if round_ is None:
        return empty, empty

    wins = _spot_sidebet_wins(round_, spot)
    insurance = _spot_insurance_result(round_, spot)
    total = sum(amount for _, _, amount in wins) + (insurance.win_amount if insurance else 0.0)
    gray_line = (f"Side Bets Total: ${total:,.2f} returned", curses.color_pair(SIDEBET_TOTAL_PAIR) | curses.A_BOLD)

    frames: List[Tuple[Tuple[str, int], Tuple[str, int]]] = [
        ((_display_label(label), _sidebet_banner_attr(key, label)), gray_line) for key, label, _ in wins
    ]
    if insurance is not None:
        frames.append((("INSURANCE", curses.color_pair(INSURANCE_PAIR) | curses.A_BOLD), gray_line))

    if not frames:
        return empty, empty
    frame = int(time.monotonic() * 1000 // _BANNER_FRAME_MS) % len(frames)
    return frames[frame]


def _settled_result_lines(round_: Round, spot: Spot, dealer: Optional[str]) -> List[Tuple[str, int]]:
    """The spot's results once the round's over, a banner each, top to
    bottom: its dealer's bet, then each side bet that won (by name) and
    Insurance, then -- under those -- the side bets' gray total."""
    lines: List[Tuple[str, int]] = []
    tipped = [h for h in spot.hands if h.dealer_bet > 0 and h.dealer_bet_outcome]
    if tipped:
        # Over all the spot's hands (split, they each had one): what the
        # dealer took, what came back on pushes -- or, if neither, lost.
        gray = curses.color_pair(SIDEBET_TOTAL_PAIR) | curses.A_BOLD
        taken, returned = spot.dealer_take_total, spot.dealer_returned_total
        if taken > 0:
            who = (dealer or "Dealer").upper()
            lines.append((f"{who} TAKES {chips_m.money(taken)}", curses.color_pair(DEALER_TAKES_PAIR) | curses.A_BOLD))
        if returned > 0:
            lines.append((f"DEALER'S BET RETURNED: {chips_m.money(returned)}", gray))
        if taken <= 0 and returned <= 0:
            lines.append(("DEALER'S BET LOST", gray))
    wins = _spot_sidebet_wins(round_, spot)
    insurance = _spot_insurance_result(round_, spot)
    side = [(f"{SIDE_BET_LABELS[key].upper()}: {_display_label(label)}", _sidebet_banner_attr(key, label))
            for key, label, _ in wins]
    if insurance is not None:
        side.append(("INSURANCE", curses.color_pair(INSURANCE_PAIR) | curses.A_BOLD))
    if side:
        total = sum(amount for _, _, amount in wins) + (insurance.win_amount if insurance else 0.0)
        side.append((f"Side Bets Total: ${total:,.2f} returned", curses.color_pair(SIDEBET_TOTAL_PAIR) | curses.A_BOLD))
    return lines + side


def _draw_dealer_spot(win, y: int, x: int, col: int, session: GameSession, round_: Optional[Round],
                      betting: bool, bet_row: int, bet_col: int, bet_edit_buffer: str, input_focus: str,
                      dim: bool) -> None:
    """The dealer's bet's little spot (see engine.Spot.dealer_bet): "Dealer"
    until there's a bet, then the bet -- in gold, a darker gold where the
    spot's sitting out, reversed while it has the focus."""
    spot = round_.spot_at(col) if round_ is not None else None
    if spot is not None:
        amount = spot.dealer_bets_total  # (a split hand's tip, a double's, added in)
    elif round_ is not None:
        amount = 0.0
    else:
        amount = session.dealer_bets[col]
    focused = betting and input_focus == "wager" and bet_row == DEALER_ROW and bet_col == col
    if focused and bet_edit_buffer:
        text = bet_edit_buffer
    else:
        text = chips_m.money(amount)[1:] if amount > 0 else "Dealer"
    attr = curses.color_pair(DEALER_SPOT_IDLE_PAIR if dim else DEALER_SPOT_PAIR) | curses.A_BOLD
    if focused:
        attr |= curses.A_REVERSE
    _safe_addstr(win, y, x, " " * DEALER_SPOT_W, attr)
    _safe_addstr(win, y, _center_x_right_bias(text, DEALER_SPOT_W, x), text[:DEALER_SPOT_W], attr)


def _active_hand_index(spot: Spot, round_: Round) -> int:
    """Index of the one hand in this spot whose cards should currently be
    on screen: the first not-yet-finished hand (played to completion in
    order, one at a time, same as the engine's own turn order), or the
    last hand once every hand in the spot is done -- its cards then stay
    up through the dealer's turn and settlement."""
    for i, hand in enumerate(spot.hands):
        if round_.legal_actions(spot, hand):
            return i
    return len(spot.hands) - 1


def _draw_player_spot(
    win,
    chips_y: int,
    cards_y: int,
    overflow_y: int,
    value_y: int,
    cx: int,
    col_width: int,
    spot: Spot,
    round_: Round,
    active: Optional[Tuple[Spot, Hand]],
    deal_reveal: Optional[int] = None,
) -> None:
    """Draws a non-split-aces spot: any earlier completed split hands'
    values collapse to a compact chips row directly above the cards (no
    gap between them), kept visually apart from the current hand's own
    value, which sits directly below the cards. That same row doubles as
    the Early Surrender?/Insurance?/Even Money?/Double? prelim-decision
    prompt (reverse-video) whenever one applies to this spot -- those are
    always resolved before any split can happen, so they never actually
    compete with a real hand value for the row.

    deal_reveal, when set (only during the initial deal animation -- no
    split can have happened yet), draws just the spot's cards, capped to
    however many of its first two have been "dealt" so far on screen;
    the value/prompt/chips text -- which would spoil or misdescribe a
    still-incomplete hand -- is skipped entirely."""
    if deal_reveal is not None:
        hand = spot.hands[0]
        hand_x = cx + max(0, (col_width - _card_block_width(hand)) // 2)
        draw_hand(win, cards_y, hand_x, hand, max_cards=deal_reveal)
        return

    active_index = _active_hand_index(spot, round_)
    hand = spot.hands[active_index]
    is_active = active is not None and active[1] is hand

    hand_x = cx + max(0, (col_width - _card_block_width(hand)) // 2)
    draw_hand(win, cards_y, hand_x, hand, hide_last=hand.double_hidden)
    _draw_overflow_chips(win, overflow_y, hand_x, CARD_ROW_WIDTH, hand, hide_last=hand.double_hidden)

    if active_index > 0:
        chips_text = "   ".join(
            _emph_compact(hand_value_label(spot.hands[j], resolved=True)) for j in range(active_index)
        )
        _safe_addstr(win, chips_y, _center_x(chips_text, col_width, cx), chips_text, curses.A_BOLD)

    status = hand_status_text(hand, spot, round_)
    if status:
        _safe_addstr(win, value_y, _center_x(status, col_width, cx), status, curses.A_REVERSE)
    else:
        emph = _emph if len(spot.hands) == 1 else _emph_compact
        value_text = emph(hand_value_label(hand, resolved=hand.is_resolved))
        _safe_addstr(win, value_y, _center_x(value_text, col_width, cx), value_text, curses.A_REVERSE if is_active else curses.A_BOLD)


SPLIT_ACE_GAP = 2  # columns of breathing room between adjacent split-ace hands


def _draw_split_ace_hands(
    win,
    cards_y: int,
    overflow_y: int,
    value_y: int,
    cx: int,
    col_width: int,
    spot: Spot,
    round_: Round,
    active: Optional[Tuple[Spot, Hand]],
) -> None:
    """Split aces get exactly one card each and are never collapsed to a
    chip -- every hand in an ace-split spot (up to 4, with RSA) is shown
    at once, each in its own equal, gap-separated slice of the spot's
    column, cards centered in that slice with its own total directly
    below them -- the same relative position every other hand's value
    sits in, not above the cards. (No prelim-decision prompt ever applies
    here -- Early Surrender/Insurance/Even Money/Double? are all resolved
    before any split can happen, and the chips row above the cards -- where
    a completed hand's collapsed value sits for an ordinary split -- goes
    unused, since every hand here is already shown in full at once.)"""
    n = max(1, len(spot.hands))
    # The gap closes up to a column where four hands' cards wouldn't fit
    # otherwise (four spots in a narrow window).
    widest = max(_card_block_width(hand) for hand in spot.hands) if spot.hands else 0
    gap = SPLIT_ACE_GAP if (col_width - (n - 1) * SPLIT_ACE_GAP) // n >= widest else 1
    sub_w = max(1, (col_width - (n - 1) * gap) // n)
    for idx, hand in enumerate(spot.hands):
        sub_x = cx + idx * (sub_w + gap)
        is_active = active is not None and active[1] is hand

        hand_x = sub_x + max(0, (sub_w - _card_block_width(hand)) // 2)
        draw_hand(win, cards_y, hand_x, hand, hide_last=hand.double_hidden)
        _draw_overflow_chips(win, overflow_y, hand_x, CARD_ROW_WIDTH, hand, hide_last=hand.double_hidden)

        value_text = _emph_compact(hand_value_label(hand, resolved=hand.is_resolved))
        vx = _center_x(value_text, sub_w, sub_x)
        _safe_addstr(win, value_y, vx, value_text, curses.A_REVERSE if is_active else curses.A_BOLD)


def _deal_reveal_counts(round_: Round, progress: int) -> Tuple[Dict[int, int], int]:
    """From how many steps of the round's initial deal sequence (see
    engine.initial_deal_sequence) have played so far, how many of each
    spot's -- and the dealer's -- first two cards should already be
    visible on screen."""
    seq = initial_deal_sequence(round_.play_order)  # (positions in round_.spots)
    spot_counts = {spot.index: 0 for spot in round_.spots}
    dealer_count = 0
    for target in seq[:progress]:
        if target is None:
            dealer_count += 1
        else:
            spot_counts[round_.spots[target].index] += 1
    return spot_counts, dealer_count


# ---- Action buttons: under the hand being played, in the three rows the
# side-bet banners use once it's done -- Hit and Stand big on top (a label
# row, and a half-block "▀" row under it so they stand taller), Double, Split
# and Surrender smaller beneath. A click does exactly what the key does (the
# key is fed back in -- see _main), so a move that isn't allowed is refused
# the same way, with the same message; those buttons are dimmed. ----
BUTTON_KEYS = {  # what each button presses
    "hit": ord(" "), "stand": 10, "double": ord("d"), "split": ord("p"), "surrender": ord("x"),
    "yes": ord(" "), "no": 10, "continue": 10,
}
BIG_BUTTON_W = 18
BUTTON_GAP = 2


def ready_to_deal(session: GameSession) -> bool:
    """Whether a round can be dealt (the dealer's banner says how, before
    one): a spot's bet on, and RETURN wouldn't answer a question instead (a
    confirmation)."""
    if session.pending_confirmation or session.pending_restore:
        return False
    return any(w > 0 for w in session.wagers) and not session.spot_problem()


def action_buttons(round_: Optional[Round], active) -> Tuple[List[Tuple[str, str, bool]], List[Tuple[str, str, bool]]]:
    """The buttons to show right now: (big row, small row), each a list of
    (name, label, allowed) -- empty when no hand is being played."""
    if round_ is None:
        return [], []
    if round_.phase == Phase.PLAYER_TURN and active:
        legal = round_.legal_actions(*active)
        big = [("hit", "Hit (Space)", "hit" in legal), ("stand", "Stand (Return)", "stand" in legal)]
        small = [("double", "Double (D)", "double" in legal), ("split", "Split (P)", "split" in legal),
                 ("surrender", "Surrender (X)", "surrender" in legal)]
        return big, small
    if round_.current_prelim_spot() is None:
        return [], []
    if round_.phase == Phase.INSURANCE:
        hand = round_.current_prelim_spot().hands[0]
        what = "Even Money" if hand.is_blackjack else "Insurance"
        return [("yes", f"{what} (Space)", True), ("no", "No (Return)", True)], []
    if round_.phase == Phase.EARLY_SURRENDER:
        return [("surrender", "Surrender (X)", True), ("continue", "Continue (Return)", True)], []
    if round_.phase == Phase.DOUBLE_BLACKJACK:
        return [("double", "Double (D)", True), ("no", "No (Return)", True)], []
    return [], []


def _draw_action_buttons(win, rows: Tuple[int, int], cx: int, width: int, big, small) -> CellRects:
    """The moves as buttons, centered in a spot's column: the big ones (Hit,
    Stand -- or Yes/No, Continue) on rows[0], the small ones (Double, Split,
    Surrender) on rows[1]."""
    rects: CellRects = {}
    big_w = 0
    if big:
        # BIG_BUTTON_W, or wider for a long label -- but never wider than the
        # spot's column holds (four spots leave a narrow window less room).
        big_w = max(BIG_BUTTON_W, *(len(label) + 4 for _, label, _ in big))
        fit = (width - (len(big) - 1) * BUTTON_GAP) // len(big)
        big_w = max(min(big_w, fit), *(len(label) + 2 for _, label, _ in big))
    x = cx + max(0, (width - (len(big) * big_w + (len(big) - 1) * BUTTON_GAP)) // 2)
    for name, label, allowed in big:
        pair_ = BUTTON_PAIRS[name if allowed else "off"]
        _safe_addstr(win, rows[0], x, label.center(big_w), curses.color_pair(pair_) | curses.A_BOLD)
        rects[f"btn:{name}"] = (rows[0], x, 1, big_w)
        x += big_w + BUTTON_GAP
    widths = [len(label) + 2 for _, label, _ in small]
    x = cx + max(0, (width - (sum(widths) + (len(small) - 1) * BUTTON_GAP)) // 2)
    for (name, label, allowed), w in zip(small, widths):
        pair_ = BUTTON_PAIRS[name if allowed else "off"]
        _safe_addstr(win, rows[1], x, label.center(w), curses.color_pair(pair_) | (curses.A_BOLD if allowed else 0))
        rects[f"btn:{name}"] = (rows[1], x, 1, w)
        x += w + BUTTON_GAP
    return rects


def render(
    stdscr,
    session: GameSession,
    round_: Optional[Round],
    buffer: str,
    message: str,
    bet_row: int = 0,
    bet_col: int = 0,
    bet_edit_buffer: str = "",
    input_focus: str = "wager",
    deal_progress: Optional[int] = None,
) -> CellRects:
    global _felt, _bright, _card_back_pair, _LAST_FRAME
    _LAST_FRAME = ((stdscr, session, round_, buffer, message, bet_row, bet_col, bet_edit_buffer, input_focus, deal_progress), {})
    _felt = _bright = None
    casino_tui.clear(stdscr)
    win = stdscr
    betting = round_ is None
    max_y, max_x = win.getmaxyx()

    # deal_progress, when set, is a step count into engine.initial_deal_
    # sequence(round_.play_order) -- how many of the round's already-dealt
    # initial cards should be visible on screen so far. Everything that
    # would spoil the round's outcome (dealer status/value, settlement
    # banners, the phase hint) stays blank while animating; only the cards
    # themselves reveal progressively -- see _animate_deal.
    animating = round_ is not None and deal_progress is not None
    spot_reveal: Optional[Dict[int, int]] = None
    dealer_reveal: Optional[int] = None
    if animating:
        spot_reveal, dealer_reveal = _deal_reveal_counts(round_, deal_progress)

    # The felt runs from the rail at the top of the window down through the
    # player spots; the title sits in the rail at the bottom (see
    # _draw_window_border). Horizontally, a fixed margin (MARGIN_COLS) either
    # side, the table stretching to fill the space between. Spare rows, when
    # the window has them, open up the table (see layout_spacers).
    left_margin = MARGIN_COLS
    usable_width = max(0, max_x - 2 * MARGIN_COLS)
    spacers = layout_spacers(max_y)
    right_edge = left_margin + usable_width
    # One column is reserved between each pair of adjacent spots for a
    # decorative ▓ divider (see divider_x below); any leftover width from
    # the integer division falls unused at the far right of the screen,
    # past the last spot column, rather than skewing any one column wider.
    col_width = max(1, (usable_width - DIVIDER_COLS) // NUM_SPOT_COLUMNS)
    col_x = [left_margin + i * (col_width + 1) for i in range(NUM_SPOT_COLUMNS)]
    divider_x = [col_x[i] + col_width for i in range(NUM_SPOT_COLUMNS - 1)]

    cell_rects: CellRects = {}

    # ---- The felt: from just under the rail down through the player
    # spots' overflow row (and the spacer below it), wall to wall inside the
    # rail -- everything drawn on it sits on dark green (see _on_felt), and
    # cards lie on top of it. The rail round it sits on the same green. ----
    shoe = session.shoe
    top_y = 1
    chart_y = top_y + 2 + spacers["top"]  # the chip chart, top right
    dash_row_y = top_y + TOP_ROWS + spacers["top"]  # the dealer's crease's top border
    felt_bottom = dash_row_y + FELT_ROWS - 1 + spacers["middle"] + spacers["bottom"]
    _draw_window_border(win, max_y, max_x, TITLE, felt_through=felt_bottom + 1)
    _felt = (top_y, felt_bottom, 1, max_x - 2)
    _card_back_pair = CARD_BACK_BLUE_PAIR if session.shoe_number % 2 else CARD_BACK_RED_PAIR
    for fy in range(_felt[0], _felt[1] + 1):
        _safe_addstr(win, fy, 1, " " * (max_x - 2), curses.color_pair(FELT_PAIR))
        # the table's margins, out to the rail either side, in the crease's ▓
        _safe_addstr(win, fy, 1, TABLE_MARGIN * (left_margin - 1), curses.color_pair(CREASE_EDGE_PAIR))
        _safe_addstr(win, fy, right_edge, TABLE_MARGIN * (max_x - 1 - right_edge), curses.color_pair(CREASE_EDGE_PAIR))

    # ---- Top right: the Total Bankroll (gold), the Session Balance under
    # it, then the chips in front of the player. (Top left and in between --
    # see the chip rack, below.) ----
    balance_right = right_edge - 2  # (one column of felt in from the table's margin)
    gold = curses.color_pair(RULES_PAIR) | curses.A_BOLD
    total_text = f"Total Bankroll: {chips_m.money(session.total_bankroll)}"
    _safe_addstr(win, top_y, balance_right - len(total_text) + 1, total_text, gold)
    cell_rects["total_bankroll"] = (top_y, balance_right - len(total_text) + 1, 1, len(total_text))
    session_value = chips_m.money(session.bankroll)
    session_text = f"Session Balance: {session_value}"
    session_x = balance_right - len(session_text) + 1
    _safe_addstr(win, top_y + 1, session_x, "Session Balance:", curses.color_pair(SESSION_LABEL_PAIR))
    _safe_addstr(win, top_y + 1, balance_right - len(session_value) + 1, session_value, curses.A_BOLD)
    cell_rects["session_balance"] = (top_y + 1, session_x, 1, len(session_text))
    if session.rack is not None:
        chart = chip_ui.draw_chip_chart(win, chart_y, balance_right, session.rack.chips,
                                        curses.A_BOLD, curses.color_pair(CHIP_ZERO_PAIR))
        cell_rects["chips"] = chart

    # ---- The shoe -- on the dealer's left, the right as the players see it
    # -- and the discard tray on the other side, level with the dealer's
    # cards: the shoe's right edge lines up with the right edge of the chip
    # chart's $5K chip, and the tray sits as far in from the left rail as the
    # shoe does from the right. The dealer's crease runs between them: its
    # right edge under the left edge of the chart's $1 chip, its left edge as
    # far from the tray. ----
    shoe_right = chip_ui.chart_swatch_right(balance_right, "orange")
    shoe_x = shoe_right - (SHOE_W + 1)
    tray_x = (max_x - 1) - shoe_right
    box_right = chip_ui.chart_swatch_left(balance_right, "blue")
    box_left = tray_x + SHOE_W + 1 + (shoe_x - box_right)
    box_w = box_right - box_left + 1
    deal_ready = betting and not animating and ready_to_deal(session)

    y = dash_row_y + 1  # the crease's top border row: the peek

    # ---- DEALER: a row of grain under the border, then the cards, then the
    # BUST/BLACKJACK banner on the line after the card block (see
    # dealer_banner_y) ----
    hide_hole = round_ is not None and not round_.dealer_revealed
    dealer_hand = round_.dealer_hand if round_ else Hand()
    dealer_resolved = round_ is not None and round_.dealer_revealed and round_.phase != Phase.DEALER_TURN
    y += 1

    dealer_cards_base_y = y
    # The card block's last row is the hole card's peek, blank once it's
    # revealed -- so the banner sits one line clear of the revealed cards,
    # just as a player's banner sits below its value line.
    dealer_banner_y = dealer_cards_base_y + CARD_BLOCK_HEIGHT + DEALER_STACK_DY
    dealer_box_bottom_y = dealer_banner_y + 1

    # ---- Dealer's crease: a ▓ border -- along the felt's top row, down
    # either side, and along a row of its own after the dealer's card block
    # -- round a ░ felt-grain fill. Drawn *before* the dealer's cards, which
    # lie on top of it (a rare oversized hand simply draws over the
    # border). ----
    edge_attr = curses.color_pair(CREASE_EDGE_PAIR)
    grain_attr = curses.color_pair(FELT_GRAIN_PAIR)
    _safe_addstr(win, dash_row_y, box_left, CREASE_EDGE * box_w, edge_attr)
    for dy in range(dash_row_y + 1, dealer_box_bottom_y):
        _safe_addstr(win, dy, box_left, CREASE_EDGE, edge_attr)
        _safe_addstr(win, dy, box_left + 1, CREASE_FILL * max(0, box_w - 2), grain_attr)
        _safe_addstr(win, dy, box_right, CREASE_EDGE, edge_attr)
    _safe_addstr(win, dealer_box_bottom_y, box_left, CREASE_EDGE * box_w, edge_attr)
    # The peek, mid-way along the top border. Left of it, the dealer's name;
    # right of it, once there's a hand, the dealer's total -- each on a clear
    # strip of felt, centered in its half of the border.
    peek_dx, peek = peek_cells(box_w)
    peek_x = box_left + peek_dx
    for i, ch in enumerate(peek):
        _safe_addstr(win, dash_row_y, peek_x + i, ch, curses.color_pair(PEEK_DARK_PAIR if ch == PEEK_DARK else PEEK_PAIR))
    name_left, name_w = box_left + 1, peek_x - box_left - 1
    total_left, total_w = peek_x + len(peek), box_right - (peek_x + len(peek))
    if session.dealer:
        strip = f"  {session.dealer}  "[:name_w]
        strip_x = name_left + max(0, (name_w - len(strip)) // 2)
        _safe_addstr(win, dash_row_y, strip_x, strip, curses.A_BOLD)
        cell_rects["dealer"] = (dash_row_y, strip_x, 1, len(strip))
    if round_ and not animating:
        value_text = _emph(hand_value_label(dealer_hand, hide_hole=hide_hole, resolved=dealer_resolved))
        strip = f"  {value_text}  "[:total_w]
        _safe_addstr(win, dash_row_y, total_left + max(0, (total_w - len(strip)) // 2), strip, curses.A_BOLD)

    # ---- The dealer's chip rack, on the felt over the crease, centered
    # over the peek: always full (see chip_ui.draw_chip_rack). Top left,
    # beside it: the table's limits (gold), then -- while a round is on --
    # its Net Return, and a flag for rule changes waiting on the next shoe.
    # The limits take a second line when the window's too narrow for one
    # beside the rack. ----
    rack = chip_ui.draw_chip_rack(win, top_y, dash_row_y - 1, peek_x + len(peek) // 2, FELT_COLOR)
    flag_x = left_margin + 1
    room = (rack[1] - 2 if rack else box_left - 1) - flag_x + 1
    line_y = top_y
    for text in limits_lines(session, room):
        _safe_addstr(win, line_y, flag_x, text, gold)
        cell_rects["limits" if line_y == top_y else "limits2"] = (line_y, flag_x, 1, len(text))
        line_y += 1
    if round_ is not None and not animating:
        net = _net_return(round_)
        net_return_value = f"{'-' if net < 0 else '+'}${abs(net):,.2f}"
        _safe_addstr(win, line_y, flag_x, "Net Return:", curses.color_pair(SESSION_LABEL_PAIR))
        _safe_addstr(win, line_y, flag_x + len("Net Return: "), net_return_value, curses.A_BOLD)
    if session.has_pending_rule_changes:
        _safe_addstr(win, line_y + 1, flag_x, "* Rule Changes Pending *", curses.color_pair(SESSION_LABEL_PAIR) | curses.A_BOLD)

    # Center on the dealer's actual card count as it grows (not a slot
    # sized for the worst-case 12-card hand), so the row stays centered
    # under the dealer's value line -- and the screen -- as they draw,
    # instead of sitting left-biased inside a too-wide fixed slot. The
    # dealer's hand is never capped/overflowed -- it has its own row with
    # room to spare, unlike a player spot, so the whole hand always shows.
    dealer_x = left_margin + max(0, (usable_width - _card_block_width(dealer_hand, max_cards=None)) // 2)
    banner_w = min(col_width, max(1, box_w - 2))
    banner_x = box_left + 1 + (box_w - 2 - banner_w) // 2
    if round_:
        if animating:
            # Always hidden during the deal animation, even if the round
            # already resolved (e.g. an instant dealer blackjack) before
            # the animation even started -- the hole card only appears at
            # its own step in the sequence, never sooner.
            draw_dealer_cards(win, dealer_cards_base_y, dealer_x, dealer_hand, hide_hole=True, max_cards=dealer_reveal)
        else:
            draw_dealer_cards(win, dealer_cards_base_y, dealer_x, dealer_hand, hide_hole=hide_hole, max_cards=None)
            # Centered in the crease, as wide as a player's banner.
            dealer_banner_text, dealer_banner_attr = _dealer_banner(round_)
            if dealer_banner_text:
                _draw_filled_banner(win, dealer_banner_y, banner_x, banner_w, dealer_banner_text, dealer_banner_attr)
    elif deal_ready:
        # Before a round, the same place says how to deal -- and a click on
        # it deals.
        _draw_filled_banner(win, dealer_banner_y, banner_x, banner_w, DEAL_BANNER,
                            curses.color_pair(BUTTON_PAIRS["deal"]) | curses.A_BOLD)
        cell_rects["btn:deal"] = (dealer_banner_y, banner_x, 1, banner_w)

    shoe_y = dealer_cards_base_y
    draw_shoe_and_tray(win, session, round_, shoe_y, tray_x, shoe_x)
    # The running and true counts, centered on the line under the tray.
    if session.rules.show_hilo:
        if round_ is not None:
            running_count, true_count = round_.visible_counts(deal_progress)
        else:
            running_count, true_count = shoe.running_count, shoe.true_count
        counts_text = f"Running: {running_count:+d}   True: {true_count:+.1f}"
        counts_y = shoe_y + SHOE_ROWS + 3
        _safe_addstr(win, counts_y, _center_x(counts_text, SHOE_W + 2, tray_x), counts_text, curses.A_BOLD)
        cell_rects["counts"] = (counts_y, _center_x(counts_text, SHOE_W + 2, tray_x), 1, len(counts_text))

    # ---- On the line under the crease, the rules, on a banner across the
    # felt; then the felt between the dealer and the players, the casino's
    # logo set into it (drawn below, under the players' cards). ----
    rules_y = dealer_box_bottom_y + 1
    rules_text = f"   {felt_rules(session)}   "
    _draw_highlight(win, rules_y, _center_x(rules_text, usable_width, left_margin), rules_text,
                    curses.color_pair(RULES_BANNER_PAIR) | curses.A_BOLD)
    cell_rects["rules"] = (rules_y, _center_x(rules_text, usable_width, left_margin), 1, len(rules_text))

    y = rules_y + 1 + spacers["middle"]

    # ---- PLAYER: collapsed chips for any already-completed split hands
    # directly above the cards (no gap) -> cards -> the CURRENT hand's own
    # value (also doubles as the prelim-decision prompt line -- see
    # _draw_player_spot) directly below the cards, no gap. ----
    y += 1  # felt between the rules banner and the split-hand totals row
    chips_y = y
    y += 1
    player_cards_base_y = y
    y += CARD_BLOCK_HEIGHT
    active_value_y = y
    y += 1

    # ---- Per-spot wager block: the main settlement banner sits right
    # above the wager box, then the wager box itself, then the side bets on
    # one line (each bet's own name doubles as its zero-wager placeholder),
    # a row of felt, Hit and Stand, a row of felt, Double / Split /
    # Surrender, a row of felt (where a rare 13+-card hand's overflow goes)
    # and any spare rows, then -- along the felt's last two rows, clear of
    # the buttons -- the side bets' results: winning label(s) cycling, then
    # the combined total. ----
    settlement_row_y = y
    y += 1
    wager_box_y = y
    y += 3
    sidebet_y = y
    y += 2
    button_row1_y = y
    y += 2
    button_row2_y = y
    y += 1
    player_overflow_y = y
    y += 1 + spacers["bottom"]
    banner_row1_y = y
    y += 1
    banner_row2_y = y

    active = round_.current_player_hand() if round_ else None

    # ---- The spot being played -- the hand whose turn it is, or the one
    # being asked Insurance?/Even Money?/Surrender?/Double? -- sits on
    # brighter felt, from its chips row down through its side bets. ----
    playing = None
    if round_ is not None and not animating:
        if round_.phase == Phase.PLAYER_TURN and active is not None:
            playing = active[0].index
        elif round_.current_prelim_spot() is not None:
            playing = round_.current_prelim_spot().index
    if playing is not None:
        bx = col_x[SPOT_SCREEN_ORDER[playing]]
        _bright = (chips_y, _felt[1], bx, bx + col_width - 1)
        for fy in range(_bright[0], _bright[1] + 1):
            _safe_addstr(win, fy, bx, " " * col_width, curses.color_pair(FELT_BRIGHT_PAIR))

    # ---- The logo, centered in the felt between the rules banner and the
    # players' wagers -- under their cards, which are dealt over it. ----
    logo_y = rules_y + 1 + max(0, (active_value_y - rules_y - len(FELT_LOGO)) // 2)
    logo_x = left_margin + max(0, (usable_width - len(FELT_LOGO[0])) // 2)
    _draw_felt_logo(win, logo_y, logo_x)

    big_buttons, small_buttons = action_buttons(round_, active) if not animating else ([], [])
    for i in range(NUM_SPOT_COLUMNS):
        cx = col_x[SPOT_SCREEN_ORDER[i]]
        spot = round_.spot_at(i) if round_ is not None else None
        in_play = spot is not None

        if in_play:
            if animating:
                # No split can have happened yet this early -- every spot
                # is still its single, freshly-dealt hand -- so the deal
                # animation only ever needs the plain (non-split-aces) path.
                _draw_player_spot(
                    win, chips_y, player_cards_base_y, player_overflow_y, active_value_y,
                    cx, col_width, spot, round_, active, deal_reveal=spot_reveal.get(spot.index, 0),
                )
            elif spot.hands and spot.hands[0].is_split_aces:
                _draw_split_ace_hands(
                    win, player_cards_base_y, player_overflow_y, active_value_y,
                    cx, col_width, spot, round_, active,
                )
            else:
                _draw_player_spot(
                    win, chips_y, player_cards_base_y, player_overflow_y, active_value_y,
                    cx, col_width, spot, round_, active,
                )

        # Wager grid: always drawn for every spot, open or taken, so wagers
        # stay visible, editable and clickable ahead of time; an open spot
        # (and, during a round, any spot not in it) is dimmed.
        dim = not in_play if round_ is not None else session.wagers[i] <= 0
        wager_box_x = cx + max(0, (col_width - MAIN_WAGER_BOX_W) // 2)
        _draw_wager_cell(win, wager_box_y, wager_box_x, i, session, round_, betting, bet_row, bet_col, bet_edit_buffer, input_focus, dim)
        cell_rects[(0, i)] = (wager_box_y, wager_box_x, 3, MAIN_WAGER_BOX_W)
        # Over it, the dealer's bet -- until the hand's settled and its
        # banner takes the row.
        dealer_spot_x = wager_box_x + (MAIN_WAGER_BOX_W - DEALER_SPOT_W) // 2
        _draw_dealer_spot(win, settlement_row_y, dealer_spot_x, i, session, round_, betting, bet_row, bet_col,
                          bet_edit_buffer, input_focus, dim)
        cell_rects[(DEALER_ROW, i)] = (settlement_row_y, dealer_spot_x, 1, DEALER_SPOT_W)

        sidebet_group_x = cx + max(0, (col_width - SIDEBET_GROUP_W) // 2)
        sb_rects = _draw_sidebet_amounts(win, sidebet_y, sidebet_group_x, i, session, round_, betting, bet_row, bet_col, bet_edit_buffer, input_focus, dim)
        cell_rects.update(sb_rects)

        if in_play and not animating:
            settlement_text, settlement_attr = _spot_settlement_banner(round_, i)
            if settlement_text:
                _draw_filled_banner(win, settlement_row_y, cx, col_width, settlement_text, settlement_attr)
            if i == playing and (big_buttons or small_buttons):
                cell_rects.update(_draw_action_buttons(win, (button_row1_y, button_row2_y), cx, col_width,
                                                       big_buttons, small_buttons))
            if round_.phase == Phase.SETTLED:
                # The round's over and the buttons gone: a banner for each
                # result, stacked up from the felt's last row.
                lines = _settled_result_lines(round_, spot, session.dealer)
                for k, (text, attr) in enumerate(lines):
                    _draw_filled_banner(win, banner_row2_y - len(lines) + 1 + k, cx, col_width, text, attr)
            else:
                # During the round, the side bets' wins take turns on one
                # banner, over their total.
                line1, line2 = _sidebet_banner_lines(round_, spot)
                banner1_text, banner1_attr = line1
                banner2_text, banner2_attr = line2
                if banner1_text:
                    _draw_filled_banner(win, banner_row1_y, cx, col_width, banner1_text, banner1_attr)
                if banner2_text:
                    _draw_filled_banner(win, banner_row2_y, cx, col_width, banner2_text, banner2_attr)

    # ---- Decorative ▓ dividers between the spot columns, one column
    # wide apiece (see divider_x above), spanning only the wager/side-bet/
    # banner block (from the settlement row down) -- cut off well below
    # the dealer's own box above so they don't run up alongside the
    # cards/value rows, which would visually read as surrounding the whole
    # spot instead of just its wager area. ----
    for dx in divider_x:
        for dy in range(settlement_row_y, banner_row2_y + 1):
            _safe_addstr(win, dy, dx, SPOT_DIVIDER, curses.color_pair(CREASE_EDGE_PAIR))

    # ---- Divider separating the table (dealer/player/wagers/side bets)
    # from the CLI section below (hint/message + command input) -- mirrors
    # the divider further down that separates the CLI section from the
    # stats/payout panel, so the screen reads as three clearly bounded
    # sections stacked top to bottom. ----
    table_divider_y = banner_row2_y + 1
    _draw_gold_divider(win, table_divider_y, max_x)
    # Everything below the table runs out to EDGE_PAD columns from the screen's edge.
    low_x, low_w = EDGE_PAD, max(1, max_x - 2 * EDGE_PAD)

    # ---- Hint / message line (shows the active message in place of the
    # contextual hint when there is one) ----
    hint_y = table_divider_y + 1
    hint = ""
    if animating:
        hint = "Dealing..."
    elif round_ is None:
        hint = ("[RETURN] to Deal" if deal_ready
                else "Bet on any open spot to play: click it (or ←→), type the amount, RETURN")
    elif round_.phase == Phase.EARLY_SURRENDER:
        hint = "X Surrender    RETURN Continue"
    elif round_.phase == Phase.INSURANCE:
        hint = "SPACE Yes    RETURN No"
    elif round_.phase == Phase.DOUBLE_BLACKJACK:
        hint = "D Double    RETURN No"
    elif round_.phase == Phase.PLAYER_TURN and active:
        legal = round_.legal_actions(*active)
        hint = "   ".join(label for key, label in ACTION_HINTS if key in legal)
    elif round_.phase == Phase.DEALER_TURN:
        hint = "Dealer is drawing..."
    elif round_.phase == Phase.REVEAL:
        hint = "Revealing double down card(s)..."
    elif round_.phase == Phase.SETTLED:
        hint = "[RETURN] Continue"
    if round_ is None or round_.phase == Phase.SETTLED:
        cell_rects["hint"] = (hint_y, low_x, 1, max(len(hint), len(message)) if not animating else 0)
    if message:
        _safe_addstr(win, hint_y, low_x, message, curses.A_BOLD)
    else:
        # "Dealing..." reads the same bold white as "Dealer is drawing..."
        # (passed in via `message` from _main) -- every other contextual
        # hint stays dim.
        hint_attr = curses.A_BOLD if hint == "Dealing..." else curses.A_DIM
        _safe_addstr(win, hint_y, low_x, hint, hint_attr)

    # ---- Command input -- clickable; typing a command requires clicking
    # here first, the same way typing a wager requires clicking that cell
    # (or navigating to it with arrows) -- see input_focus in _main.
    # Empty, it says what it's for, in gray. ----
    input_y = hint_y + 2
    cli_focused = betting and input_focus == "cli"
    field = curses.A_REVERSE if cli_focused else 0
    _safe_addstr(win, input_y, low_x, " " * low_w, field)
    _safe_addstr(win, input_y, low_x, "> ", field)
    if buffer:
        _safe_addstr(win, input_y, low_x + 2, buffer, field)
    else:
        _safe_addstr(win, input_y, low_x + 2, CLI_PLACEHOLDER, field | curses.A_DIM)
    cell_rects["cli"] = (input_y, low_x, 1, low_w)

    # ---- Stats panel: the 3 side-bet payout tables side by side on the
    # left, Session (2x9) and Lifetime (2x6) stats sharing the rest -- the
    # per-category side-bet occurrence/win data (its own dedicated tables)
    # is only on the full-screen 'stats' command, not here. Every column
    # here follows the same convention: name left-aligned, value
    # right-aligned, so long $ P/L figures never crowd the label. ----
    stats_y = input_y + 2

    # The whole block -- payouts, Session, Lifetime -- is centered between
    # the rails: as much room left of the payouts as right of the Lifetime
    # stats.
    payout_region_w = PAYOUT_COL_W * 3 + PAYOUT_GAP * 2
    stats_region_w = max(1, low_w - (payout_region_w + 4))
    stats_col_w = max(1, (stats_region_w - 2 * STATS_INNER_GAP - STATS_TABLE_GAP) // 4)
    row_w = max(0, stats_col_w - 1)
    used_w = payout_region_w + 4 + 3 * stats_col_w + 2 * STATS_INNER_GAP + STATS_TABLE_GAP + row_w
    payout_x0 = low_x + max(0, (low_w - used_w) // 2)
    divider_x = payout_x0 + payout_region_w + 1
    stats_x0 = divider_x + 3

    payout_value_w = 7  # fits "5000:1", the widest odds figure, plus a pad column
    payout_label_w = PAYOUT_COL_W - payout_value_w
    for slot, (title, rows) in enumerate(payout_tables_for(session.rules.payouts, session.shoe.num_decks)):
        tx = payout_x0 + slot * (PAYOUT_COL_W + PAYOUT_GAP)
        _safe_addstr(win, stats_y, tx, title, curses.A_BOLD | curses.A_UNDERLINE)
        for i, (label, odds) in enumerate(rows):
            line = f"{label[:payout_label_w]:<{payout_label_w}}{odds:>{payout_value_w}}"
            _safe_addstr(win, stats_y + 1 + i, tx, line)

    for dy in range(STATS_BLOCK_ROWS + 1):
        _safe_addstr(win, stats_y + dy, divider_x, "│", curses.A_DIM)

    display_stats = _display_stats(session, round_, animating)
    sess_a, sess_b = session_stats_columns(display_stats)
    life_a, life_b = lifetime_stats_columns(display_stats)

    # A single-column gap sits between each table's own two sub-columns
    # (session's names+values vs. its second names+values, and likewise
    # for lifetime); a wider, double-column gap separates the two tables
    # themselves, beyond their own SESSION/LIFETIME STATS headers.
    sess_a_x = stats_x0
    sess_b_x = sess_a_x + stats_col_w + STATS_INNER_GAP
    life_a_x = sess_b_x + stats_col_w + STATS_TABLE_GAP
    life_b_x = life_a_x + stats_col_w + STATS_INNER_GAP

    _safe_addstr(win, stats_y, sess_a_x, "SESSION STATS", curses.A_BOLD | curses.A_UNDERLINE)
    _safe_addstr(win, stats_y, life_a_x, "LIFETIME STATS", curses.A_BOLD | curses.A_UNDERLINE)
    # A dotted line between the two tables, in the middle of the gap between
    # Session's last column (its last cell left blank) and Lifetime's first.
    dots_x = sess_b_x + stats_col_w
    for dy in range(STATS_BLOCK_ROWS + 1):
        _safe_addstr(win, stats_y + dy, dots_x, STATS_DOTS, curses.A_DIM)

    # The row is hard-clipped to the column's width (row_w) so a long value
    # can never bleed into the next column even in a narrower terminal.
    label_value_gap = 2  # breathing room so the longest labels (e.g. "Dealer Blackjacks") never butt up against the value
    for col_x_, rows in ((sess_a_x, sess_a), (sess_b_x, sess_b), (life_a_x, life_a), (life_b_x, life_b)):
        # Wide enough for the column's longest value, so money is never cut
        # short ("+$10,520.00", not "+$10,520.0"); the label truncates first
        # if space is tight.
        value_w = max(10, max(len(value) for _label, value in rows))
        label_w = max(4, row_w - value_w - label_value_gap)
        for i, (label, value) in enumerate(rows):
            line = f"{label[:label_w]:<{label_w}}{'':<{label_value_gap}}{value:>{value_w}}"
            _safe_addstr(win, stats_y + 1 + i, col_x_, line[:row_w])

    _felt = _bright = None  # (nothing drawn after this frame -- overlays, the new-shoe flash -- is on the felt)
    win.refresh()
    return cell_rects


def render_too_small(stdscr, full_screen: bool = True) -> None:
    """The window isn't full screen, or is too small for the table even so."""
    lines, cols = stdscr.getmaxyx()
    if not full_screen:
        terminal.draw_message(stdscr)
        return
    terminal.draw_message(
        stdscr,
        f"It needs at least {MIN_COLS}x{MIN_LINES} -- this window is {cols}x{lines}. A smaller font (⌘ -) makes room.   Esc: leave",
        headline="The table doesn't fit in this window.",
    )


def _read_key(stdscr) -> int:
    """stdscr.getch(), except that the terminal's focus reports -- ESC [ I
    when the game's window or tab comes back to the front, ESC [ O when it
    goes to the back (switched on in run()) -- come back as KEY_FOCUS_IN /
    KEY_FOCUS_OUT instead of three separate keys. A real Esc press is
    returned as 27, as before."""
    ch = stdscr.getch()
    if ch != 27:
        return ch
    # The rest of a focus report arrives together with its ESC, so it's
    # already waiting; don't block for more.
    stdscr.timeout(0)
    try:
        nxt = stdscr.getch()
        if nxt == ord("["):
            last = stdscr.getch()
            if last == ord("I"):
                return KEY_FOCUS_IN
            if last == ord("O"):
                return KEY_FOCUS_OUT
            if last != -1:
                curses.ungetch(last)
        if nxt != -1:
            curses.ungetch(nxt)  # (pushed back after `last`, so it's read first)
        return 27
    finally:
        stdscr.timeout(INPUT_TIMEOUT_MS)


OVERLAY_PAD_X = 2  # blank columns inside the border, either side
OVERLAY_PAD_Y = 1  # blank rows inside the border, above and below


def _overlay_rect(stdscr, title: str, lines: List[str]) -> Tuple[int, int, int, int]:
    """(y, x, height, width) of an overlay window sized to its contents --
    as tall as its lines and as wide as the longest, plus the padding and
    the border -- centered, and never bigger than the screen allows."""
    max_y, max_x = stdscr.getmaxyx()
    content_w = max([len(line.rstrip()) for line in lines] + [len(title) + 6, 44])
    width = min(max_x - 4, content_w + 2 * OVERLAY_PAD_X + 2)
    height = min(max_y - 2, len(lines) + 2 * OVERLAY_PAD_Y + 2)
    return max(1, (max_y - height) // 2), max(2, (max_x - width) // 2), max(5, height), max(20, width)


def _render_overlay_lines(stdscr, title: str, lines: List[str], pages: Optional[List[Tuple[str, List[str]]]] = None) -> None:
    """A bordered window over the table, sized to what's in it: arrows,
    PgUp/PgDn, Home/End and the mouse wheel scroll it; with more than one
    of `pages` ((name, lines) each -- e.g. a game's stats), Left/Right flip
    between them. Esc is the only way out -- nothing else typed or clicked
    closes it -- so it closes the moment it's pressed."""
    with casino_tui.quick_escape():
        _overlay_loop(stdscr, title, lines, pages)


def _overlay_loop(stdscr, title: str, lines: List[str], pages: Optional[List[Tuple[str, List[str]]]]) -> None:
    pages = pages or [(title, lines)]
    page = 0
    top = 0
    rail = curses.color_pair(RAIL_PAIR) | curses.A_BOLD
    redraw_backdrop = False
    while True:
        name, body = pages[page]
        page_title = title if len(pages) == 1 else f"{title}  ◀ {name} ▶  ({page + 1}/{len(pages)})"
        all_lines = [line for _, page_lines in pages for line in page_lines]  # one size for every page
        y, x, h, w = _overlay_rect(stdscr, page_title, all_lines)
        rows = h - 2 - 2 * OVERLAY_PAD_Y
        top = max(0, min(top, max(0, len(body) - rows)))
        if redraw_backdrop and _LAST_FRAME is not None:
            render(*_LAST_FRAME[0], **_LAST_FRAME[1])
            redraw_backdrop = False
        inner = w - 2
        _safe_addstr(stdscr, y, x, "╔" + "═" * inner + "╗", rail)
        for row in range(1, h - 1):
            _safe_addstr(stdscr, y + row, x, "║", rail)
            _safe_addstr(stdscr, y + row, x + 1, " " * inner)
            _safe_addstr(stdscr, y + row, x + w - 1, "║", rail)
        _safe_addstr(stdscr, y + h - 1, x, "╚" + "═" * inner + "╝", rail)
        heading = f" {page_title} "[:inner]
        _safe_addstr(stdscr, y, x + 1 + (inner - len(heading)) // 2, heading, rail)
        text_w = inner - 2 * OVERLAY_PAD_X
        for i, line in enumerate(body[top : top + rows]):
            is_header = bool(line) and not line.startswith(" ")
            _safe_addstr(stdscr, y + 1 + OVERLAY_PAD_Y + i, x + 1 + OVERLAY_PAD_X, line[:text_w],
                         curses.A_BOLD if is_header else curses.A_NORMAL)
        more_above, more_below = top > 0, top + rows < len(body)
        if more_above:
            _safe_addstr(stdscr, y, x + w - 4, " ▲ ", rail)
        if more_below:
            _safe_addstr(stdscr, y + h - 1, x + w - 4, " ▼ ", rail)
        keys = ("↑↓ PgUp PgDn scroll  ·  " if more_above or more_below else "") + ("←→ game  ·  " if len(pages) > 1 else "") + "Esc close"
        _safe_addstr(stdscr, y + h - 1, x + 1 + (inner - len(keys) - 2) // 2, f" {keys} ", rail)
        stdscr.refresh()

        ch = _read_key(stdscr)
        if ch == 27:
            break
        if ch in (curses.KEY_RESIZE, KEY_FOCUS_IN):
            stdscr.clearok(True)
            redraw_backdrop = True
            continue
        step = {curses.KEY_UP: -1, curses.KEY_DOWN: 1, curses.KEY_PPAGE: -max(1, rows - 1),
                curses.KEY_NPAGE: max(1, rows - 1), curses.KEY_HOME: -len(body), curses.KEY_END: len(body)}.get(ch)
        if ch == curses.KEY_MOUSE:
            try:
                _, _mx, _my, _, bstate = curses.getmouse()
            except curses.error:
                continue
            if bstate & curses.BUTTON4_PRESSED:
                step = -3
            elif bstate & getattr(curses, "BUTTON5_PRESSED", 0):
                step = 3
        if step:
            top += step
        elif ch in (curses.KEY_LEFT, curses.KEY_RIGHT) and len(pages) > 1:
            page = (page + (1 if ch == curses.KEY_RIGHT else -1)) % len(pages)
            top = 0
    # Nothing of the overlay may survive it: the game's next frame is painted
    # from scratch, not just where curses thinks it differs from the overlay
    # -- if the terminal moved the overlay's text while it was up, curses
    # wouldn't know where to erase it.
    stdscr.clearok(True)


def render_help_screen(stdscr) -> None:
    _render_overlay_lines(stdscr, "HELP -- Classic Blackjack Commands", commands.HELP_LINES)


def render_gamerules_screen(stdscr, session: GameSession) -> None:
    r = session.rules
    shoe = session.shoe
    active = session.active_rules
    table_range = f"${r.table_min:,.0f}-${r.table_max:,.0f}" if r.table_min > 0 else f"${r.table_max:,.0f} max"
    pen_suffix = "  (random, re-rolled every new shoe)" if r.random_penetration else ""
    lines = [
        "GAME RULES",
        f"  Decks:               {shoe.num_decks}",
        f"  Penetration:         {shoe.effective_penetration:.0%}{pen_suffix}",
        f"  Blackjack pays:      {format_blackjack_payout(active.blackjack_payout)}",
        f"  Dealer Soft 17:      {'Hits' if active.hit_soft_17 else 'Stands'}",
        f"  Double After Split:  {'ON' if r.das else 'OFF'}",
        f"  Resplit Aces:        {('ON (max ' + str(session.rsa_hand_limit()) + ' hands)') if r.rsa else 'OFF'}",
        f"  RSA Facedown:        {'ON' if r.rsa_facedown else 'OFF'}",
        f"  Surrender:           {r.surrender.title()}",
        f"  Split Max Hands:     {session.split_hand_limit()}",
        f"  Table Limits:        {table_range}",
        f"  Double Facedown:     {'ON' if r.double_facedown else 'OFF'}",
        f"  Double Blackjack:    {'ON' if r.double_blackjack else 'OFF'}",
        f"  Hi-Lo Count Shown:   {'ON' if r.show_hilo else 'OFF'}",
    ]
    if session.has_pending_rule_changes:
        lines.append("  * Rule Changes Pending -- takes effect at the next shuffle *")
    lines += [
        "",
        "SIDE BETS",
    ]
    num_decks = session.shoe.num_decks
    for key, label, req in (
        ("power_poker", "Power Poker", "3+"),
        ("star21", "Star 21", "2+"),
        ("dealer_buster", "Dealer Buster", None),
    ):
        rule = getattr(r, key)
        if rule.enabled:
            state = f"ON  (min ${rule.min_bet:,.0f}, max ${rule.max_bet:,.0f})"
            if key == "star21" and num_decks == 2:
                state += "  [2-Deck paytable]"
        elif req is not None and not side_bet_allowed(key, num_decks):
            state = f"off (locked -- requires {req} decks, shoe has {num_decks})"
        else:
            state = "off"
        lines.append(f"  {label:<16} {state}")
    if num_decks == 1:
        lines.append("  (single-deck Buster: 8+ card bust pays 500:1)")
        lines += [
            "",
            "SINGLE-DECK LIMITS",
            f"  Spots per Round:     up to {SINGLE_DECK_MAX_HANDS}, side by side (now: {r.num_hands})",
            f"  Splits:              one per hand (a spot splits into at most {SINGLE_DECK_MAX_SPLIT_HANDS} hands)",
            f"  Minimum Cards:       a round only starts with at least {SINGLE_DECK_MIN_CARDS} cards left",
        ]
    elif num_decks == 2:
        lines += ["", "TWO-DECK LIMIT", f"  Max Penetration:     {DOUBLE_DECK_MAX_PENETRATION:.0%}"]
    else:
        floors = " / ".join(str(min_cards_to_deal(num_decks, h)) for h in (1, 2, 3))
        lines += [
            "",
            "MINIMUM CARDS",
            f"  A round only starts with at least {MULTI_DECK_MIN_CARDS_BASE} + {MULTI_DECK_MIN_CARDS_PER_HAND} per hand cards left:",
            f"  {floors} for 1 / 2 / 3 hands  (now: {min_cards_to_deal(num_decks, r.num_hands)} for {r.num_hands})",
        ]
    lines += [
        "",
        "RUNNING OUT OF CARDS",
        "  If a shoe ever runs out in the middle of a round, the discards are",
        "  shuffled back in and the round carries on (the count starts over).",
    ]
    resting = [n for n in r.recent_dealers if n != session.dealer and n in r.dealers]
    lines += [
        "",
        "DEALERS",
        f"  Dealing:             {session.dealer or '-'}",
        f"  Sitting out:         {', '.join(resting) or '-'}",
        f"  {f'Roster ({len(r.dealers)}):':<21}{', '.join(r.dealers)}",
        f"  A new dealer every session and every {SHOES_PER_DEALER} shoes; none deals twice in {REST_ROTATIONS + 1} rotations.",
    ]
    _render_overlay_lines(stdscr, "GAME RULES -- Classic Blackjack", lines)


def render_stats_screen(stdscr, session: GameSession, round_: Optional[Round]) -> None:
    """Lifetime Stats and Session Stats side by side on top (each its own
    2-sub-column table, a wider gap between the two tables than within
    one); Power Poker/Star 21/Buster side by side beneath that, each its own
    4-column (category/payout/dealt/won) table titled with that bet's
    lifetime P/L, over a line saying what its Dealt and Won counts are out
    of (hands dealt, bets placed). Every column has names left-aligned and values
    right-aligned, the same convention throughout -- nothing staggers row
    to row. The top tables' columns are sized to what's in them: each one
    as wide as its longest name, a fixed gap, and its longest value, so a
    long money figure never pushes its row out of line."""
    display_stats = _display_stats(session, round_)
    table_gap = " " * STATS_TABLE_GAP

    lines: List[str] = []

    # ---- Lifetime Stats | Session Stats, side by side ----
    def stat_column(rows: List[Tuple[str, str]]) -> List[str]:
        label_w = max(len(label) for label, _value in rows)
        value_w = max(len(value) for _label, value in rows)
        return [f"{label:<{label_w}}{' ' * STATS_SCREEN_VALUE_GAP}{value:>{value_w}}" for label, value in rows]

    life_a, life_b = lifetime_stats_columns(display_stats)
    sess_a, sess_b = session_stats_columns(display_stats)
    columns = [stat_column(rows) for rows in (life_a, life_b, sess_a, sess_b)]
    widths = [len(col[0]) for col in columns]
    sub_gap = " " * STATS_SCREEN_SUBCOLUMN_GAP
    stats_table_gap = " " * STATS_SCREEN_TABLE_GAP
    # The SESSION STATS header sits 2 columns left of its rows, the same
    # outdent LIFETIME STATS has over the row indent ("  ") below.
    session_header_x = widths[0] + len(sub_gap) + widths[1] + len(stats_table_gap)
    lines.append(f"{'LIFETIME STATS':<{session_header_x}}SESSION STATS")
    for i in range(max(len(col) for col in columns)):
        a, b, c, d = (col[i] if i < len(col) else " " * w for col, w in zip(columns, widths))
        lines.append(("  " + a + sub_gap + b + stats_table_gap + c + sub_gap + d).rstrip())

    lines.append("")
    lines.append("")

    # ---- Power Poker | Star 21 | Buster, side by side by side, each its
    # own category/payout/dealt/won table sorted lowest payout to highest ----
    name_w, payout_w, dealt_w, won_w = 20, 8, 7, 7
    sb_table_w = name_w + payout_w + dealt_w + won_w

    def sb_cell(row_: Tuple[str, str, str, str]) -> str:
        name, payout, dealt, won = row_
        return f"{name:<{name_w}}{payout:>{payout_w}}{dealt:>{dealt_w}}{won:>{won_w}}"

    sidebet_tables = sidebet_stats_tables(session.rules.payouts, display_stats)
    titles = [
        f"{title} -- P/L: {_signed_money(_sidebet_lifetime_pl(display_stats, bet_key))}"
        for (bet_key, _table_key, _title), (title, _rows) in zip(SIDEBET_STATS_TABLES, sidebet_tables)
    ]
    lines.append(table_gap.join(f"{title:<{sb_table_w}}" for title in titles).rstrip())
    # What each table's Dealt and Won columns are out of: the hands (for
    # Buster, the dealer hands played out) and the bets placed since the
    # history database began recording them -- see Stats.sidebet_hands.
    tracked = [
        f"Tracked: {display_stats.sidebet_hands.get(bet_key, 0):,} "
        f"{'dealer hands' if bet_key == 'dealer_buster' else 'hands'}, {display_stats.sidebet_bets.get(bet_key, 0):,} bets"
        for bet_key, _table_key, _title in SIDEBET_STATS_TABLES
    ]
    lines.append("  " + table_gap.join(f"{text:<{sb_table_w}}" for text in tracked).rstrip())
    lines.append(
        "  "
        + table_gap.join(f"{'Category':<{name_w}}{'Payout':>{payout_w}}{'Dealt':>{dealt_w}}{'Won':>{won_w}}" for _ in sidebet_tables)
    )
    max_rows = max(len(rows) for _title, rows in sidebet_tables)
    for i in range(max_rows):
        cells = []
        for _title, rows in sidebet_tables:
            cells.append(sb_cell(rows[i]) if i < len(rows) else " " * sb_table_w)
        lines.append("  " + table_gap.join(cells))

    lines.extend(_history_stats_lines(session))
    _render_overlay_lines(stdscr, "STATS", lines, pages=[(GAME_NAME, lines)])


def _history_stats_lines(session: GameSession) -> List[str]:
    """The stats screen's bottom block, read from the history database:
    max drawdown, streaks and best/worst hand (this session | all time),
    next to results by hand type. (The panels above it come from
    the same database; this block just goes further than they do.)"""
    history = session.history
    overview = history.overview() if history is not None else None
    lines: List[str] = ["", ""]
    if overview is None:
        why = f": {history.error}" if history is not None and history.error else ""
        lines.append(f"HISTORY DATABASE unavailable{why}")
        return lines

    counts = overview["counts"]
    lines.append(
        f"HISTORY DATABASE  {overview['path'].replace(str(Path.home()), '~')}  --  "
        f"{counts['hands']:,} hands, {counts['sessions']:,} sessions, {counts['shoes']:,} shoes"
    )
    if history.pending_rounds:
        lines.append(f"  ({history.pending_rounds} round(s) waiting to be written -- the database is locked by another program)")
    if history.error:
        lines.append(f"  (last write problem: {history.error})")

    sess, alltime = overview["session"] or {}, overview["all_time"]

    def streak(kind: str, n: int) -> str:
        return f"{kind}{n}" if n else "-"

    metric_rows = [
        ("Max Drawdown", money(sess["max_drawdown"]) if sess else "-", money(alltime["max_drawdown"])),
        ("Longest Win Streak", streak("W", sess["longest_win_streak"]) if sess else "-", streak("W", alltime["longest_win_streak"])),
        ("Longest Loss Streak", streak("L", sess["longest_loss_streak"]) if sess else "-", streak("L", alltime["longest_loss_streak"])),
        ("Longest Push Streak", streak("P", sess["longest_push_streak"]) if sess else "-", streak("P", alltime["longest_push_streak"])),
        ("Biggest Hand Win", money(sess["biggest_win"]) if sess else "-", money(alltime["biggest_win"])),
        ("Biggest Hand Loss", money(sess["biggest_loss"]) if sess else "-", money(alltime["biggest_loss"])),
    ]
    label_w, num_w = 22, 14
    type_w, small_w, pl_w = 14, 8, 14
    left_header = f"{'':<{label_w}}{'This Session':>{num_w}}{'All Time':>{num_w}}"
    right_header = f"{'Hand Type':<{type_w}}{'Hands':>{small_w}}{'Won':>{small_w}}{'Lost':>{small_w}}{'Push':>{small_w}}{'P/L $':>{pl_w}}"
    lines.append("  " + left_header + "    " + right_header)
    for i in range(max(len(metric_rows), len(overview["hand_types"]))):
        left = " " * len(left_header)
        if i < len(metric_rows):
            name, a, b = metric_rows[i]
            left = f"{name:<{label_w}}{a:>{num_w}}{b:>{num_w}}"
        right = ""
        if i < len(overview["hand_types"]):
            label, n, won, lost, push, pl = overview["hand_types"][i]
            right = f"{label:<{type_w}}{n:>{small_w}}{won:>{small_w}}{lost:>{small_w}}{push:>{small_w}}{_signed_money(pl):>{pl_w}}"
        lines.append("  " + left + "    " + right)
    lines.append("  (hand types overlap: a doubled or split hand is also counted under its own type)")
    return lines


def render_backups_screen(stdscr, session: GameSession) -> None:
    backups = session.history.list_backups() if session.history is not None else []
    lines = [f"  {'Backup name':<40}{'Database':>12}  State saved"]
    for b in backups:
        lines.append(f"  {b['name']:<40}{b['db_bytes'] / 1024:>9,.0f} KB  {'yes' if b['has_state'] else 'NO'}")
    if not backups:
        lines.append("  (none yet -- 'backup' makes one)")
    lines.extend(["", "  restore <name>   replaces ALL blackjack data with that backup -- the bank is kept (a prefix of the name is enough)"])
    _render_overlay_lines(stdscr, "Blackjack -- Backups  (~/.cs-blackjack/backups/)", lines)


def render_betspread_screen(stdscr) -> None:
    col_w = (16, 14, 14, 14)
    header = f"  {'True Count':<{col_w[0]}}{'1:10 Spread':<{col_w[1]}}{'1:12 Spread':<{col_w[2]}}{'1:15 Spread':<{col_w[3]}}"
    lines: List[str] = []
    for i, (title, rows) in enumerate(BET_SPREAD_TABLES):
        if i:
            lines.append("")
        lines.append(title)
        lines.append(header)
        for tc, a, b, c in rows:
            lines.append(f"  {tc:<{col_w[0]}}{a:<{col_w[1]}}{b:<{col_w[2]}}{c:<{col_w[3]}}")
    _render_overlay_lines(stdscr, "Blackjack -- Bet Spread", lines)


def _blink_new_shoe(stdscr, session: GameSession, round_: Optional[Round], new_shoe: bool = True) -> None:
    """Flashes over the CLI input line -- white background, black text --
    so a fresh shoe is unmistakable even if the player's eyes are on
    their cards or wager, not the header's small "Cards Left" cell (easy
    to miss entirely when focused on play). A new dealer taking over (see
    GameSession.rotate_dealer) is flashed the same way -- alternating with
    NEW SHOE when the two come together."""
    messages = []
    if not session.dealer_announced:
        messages.append("** NEW DEALER **")
        session.dealer_announced = True
    if new_shoe:
        messages.append("** NEW SHOE **")
    if not messages:
        return
    attr = curses.color_pair(7) | curses.A_BOLD
    flashes = 3 if len(messages) == 1 else 4  # each message twice, when it's both
    for i in range(2 * flashes):
        cell_rects = render(stdscr, session, round_, "", "")
        if i % 2 == 0:
            msg = messages[(i // 2) % len(messages)]
            y, x, _h, w = cell_rects.get("cli", (0, 0, 1, 0))
            width = max(w, *(len(m) for m in messages))
            _safe_addstr(stdscr, y, x, " " * width, attr)
            _safe_addstr(stdscr, y, x, msg, attr)
            stdscr.refresh()
        curses.napms(220)


BUSTER_PAIR_BASE = 12  # 6 pairs, one per bust-length stage (3,4,5,6,7,8+ cards)
SIDEBET_TOTAL_PAIR = 18  # "Side Bets Total" summary frame: dark gray

# Main-bet settlement banner colors. STANDARD covers the ordinary outcomes
# (Win/Lose/Push/Surrendered, and multi-hand tallies) plus Even Money, which
# is explicitly the same color by spec -- it's just another "money settled,
# nothing unusual" result. The other three each mark a specific kind of
# event the player should notice at a glance, so they get their own colors
# entirely distinct from STANDARD and from each other.
STANDARD_SETTLEMENT_PAIR = 20  # standard win/lose/push/surrender/even-money: dark grass green
PLAYER_BJ_PAIR = 21  # an immediate, unbeaten player blackjack: yellow on dark purple
DEALER_BJ_PAIR = 22  # the dealer's DEALER BLACKJACK banner: white on maroon
BUST_PAIR = 23  # a player bust: white on deep red
INSURANCE_PAIR = 24  # a settled Insurance side bet, win or lose: black on beige
NET_RETURN_LABEL_PAIR = 25  # (unused since v1.1.3: the red bar's "Net Return:" label)
DEALER_BUST_PAIR = 26  # the dealer's DEALER BUST banner: yellow on bright red
# The table's felt, and the cards on it.
FELT_PAIR = 30  # plain felt: the terminal's own text color on dark green
FELT_GRAIN_PAIR = 31  # the crease's ░ grain: a lighter green on the felt
CREASE_EDGE_PAIR = 32  # the crease's ▓ border (and the dividers between spots)
CARD_EDGE_PAIR = 33  # a card's edge: its white, then its dark shadow
CARD_BLACK_PAIR = 34  # a black card's face: black on white
CARD_RED_PAIR = 35  # a red card's face: red on white
CARD_BACK_BLUE_PAIR = 36  # a blue deck's back: white lattice on blue
CARD_BACK_RED_PAIR = 37  # a red deck's back: white lattice on red
FELT_TWIN_BASE = 38  # pair N's twin on the felt is FELT_TWIN_BASE + N (for pairs 1-3: red, white, blue text)
RULES_PAIR = 42  # the table's limits printed on the felt: gold
RAIL_PAIR = 43  # the gold rail round the window
RAIL_FELT_PAIR = 44  # ... where it runs along the felt: gold on the felt's green
FELT_LOGO_PAIR = 45  # the logo set into the felt: solid dark green
RULES_BANNER_PAIR = 46  # the rules banner across the middle of the table: ochre on dark green
HIGHLIGHT_EDGE_PAIR = 47  # the dark green's edge, shaded into the felt
# (Pairs 48-50 were the wager chips' own colors; a wager's chip now uses the
# chip set's pairs, chip_ui.CHIP_PAIR_BASE and up -- see chip_pair().)
SHOE_FRAME_PAIR = 51  # the shoe's and the tray's frame and labels
SHOE_EMPTY_PAIR = 52  # inside an empty shoe/tray: near black
CUT_CARD_PAIR = 53  # the shoe's yellow cut card
FELT_BRIGHT_PAIR = 54  # the brighter felt under the spot being played
BRIGHT_TWIN_BASE = 54  # ... and its twins of pairs 1-3: 55-57
# Betting spots: light shade in each spot's color (and twins on the brighter felt).
SPOT_PAIRS = {name: 58 + i for i, name in enumerate(("main", "power_poker", "star21", "dealer_buster", "off"))}
SPOT_BRIGHT_BASE = 63  # SPOT_PAIRS[name] + 5 is its twin on the brighter felt: 63-67
SHOE_EDGE_PAIR = 68  # the shoe's and tray's gray frame
# A spot not in play this round is dimmed -- but the terminal's dim only
# fades the words, not the solid color behind them, so each side bet's spot
# gets a muted shade of its own color instead (where the palette has them).
SPOT_IDLE_PAIRS: Dict[str, int] = {}
POWER_POKER_IDLE_PAIR = 69
STAR21_IDLE_PAIR = 82
BUSTER_IDLE_PAIR = 83
DEALER_SPOT_PAIR = 84  # the dealer's bet's spot: black on gold
DEALER_SPOT_IDLE_PAIR = 85  # ... on a darker gold where the spot's sitting out
DEALER_TAKES_PAIR = 86  # the round's-end line when the dealer takes their bet's winnings
PEEK_PAIR = 70  # the dealer's peek: mid-dark gray...
PEEK_DARK_PAIR = 71  # ...darker in the middle
SESSION_LABEL_PAIR = 72  # "Session Balance:" (and "Net Return:"): dim yellow on felt
CHIP_ZERO_PAIR = 73  # the chip chart's dot for a chip the player has none of
BASE_PAIR = 74  # the screen's own background: jet black
# The action buttons (see action_buttons): one pair per button and one for a
# move that isn't allowed (or a side bet that's off); "deal" is the dealer's
# banner before a round, ready to deal.
BUTTON_PAIRS = {"hit": 75, "stand": 76, "double": 77, "split": 78, "surrender": 79, "off": 80,
                "yes": 75, "no": 76, "continue": 76, "deal": 81}


_palette_changed = {"done": False}


def _rgb_1000(rgb: Tuple[int, int, int]) -> Tuple[int, int, int]:
    return tuple(round(c * 1000 / 255) for c in rgb)


def _make_highlight() -> Optional[int]:
    """Redefine HIGHLIGHT_SLOT as the highlight's darker green, if the
    terminal lets colors be redefined; the slot, or None."""
    try:
        if not curses.can_change_color():
            return None
        curses.init_color(HIGHLIGHT_SLOT, *_rgb_1000(HIGHLIGHT_RGB))
    except curses.error:
        return None
    if not _palette_changed["done"]:
        _palette_changed["done"] = True
        atexit.register(restore_palette)  # (a crash, too -- anything short of a kill)
    return HIGHLIGHT_SLOT


def restore_palette() -> None:
    """Put the palette slot the highlight borrowed back as it was -- in the
    player's terminal, after the game. Safe to call any time; once is enough."""
    if not _palette_changed["done"]:
        return
    _palette_changed["done"] = False
    r, g, b = HIGHLIGHT_SLOT_RGB
    try:
        with open("/dev/tty", "w") as tty:
            tty.write(f"\x1b]4;{HIGHLIGHT_SLOT};rgb:{r:02x}/{g:02x}/{b:02x}\x1b\\")
    except OSError:
        pass


def init_colors() -> None:
    curses.start_color()
    # The screen is always jet black, whatever the terminal's own background
    # (a theme's "black" can be a dark gray, or see-through); text keeps the
    # terminal's own color where it can.
    try:
        curses.use_default_colors()
        default_ok = True
    except curses.error:
        default_ok = False
    bg = chip_ui.JET_BLACK if curses.COLORS >= 256 else curses.COLOR_BLACK
    curses.init_pair(1, curses.COLOR_RED, bg)
    curses.init_pair(2, curses.COLOR_WHITE, bg)
    curses.init_pair(3, curses.COLOR_BLUE, bg)
    curses.init_pair(4, curses.COLOR_WHITE, curses.COLOR_BLUE)  # top rules line: white on blue
    curses.init_pair(5, curses.COLOR_WHITE, curses.COLOR_RED)  # table-status banner: white on red
    curses.init_pair(6, curses.COLOR_YELLOW, curses.COLOR_BLUE)  # header "Bankroll:" text
    curses.init_pair(7, curses.COLOR_BLACK, curses.COLOR_WHITE)  # new-shoe flash: black on white
    curses.init_pair(8, curses.COLOR_BLACK, curses.COLOR_MAGENTA)  # Power Poker win
    curses.init_pair(9, curses.COLOR_YELLOW, curses.COLOR_MAGENTA)  # Power Poker: Royal Flush
    curses.init_pair(10, curses.COLOR_BLACK, curses.COLOR_GREEN)  # Star 21 win -- black text reads easiest on green
    curses.init_pair(11, curses.COLOR_BLACK, curses.COLOR_GREEN)  # Star 21: Suited 7-7-7 Diamonds -- same treatment

    # Dealer Buster: a light-to-deep orange ramp, one pair per bust length
    # (3 cards through 8+), with text color flipping from black to white
    # to gold as the background darkens. True orange needs the extended
    # palette; on a basic 8-color terminal, approximate the ramp with
    # yellow (light stages) shading into red (deep stages) instead.
    if curses.COLORS >= 256:
        oranges = [230, 223, 216, 209, 208, 202]  # xterm-256: light -> deep orange
        texts = [
            curses.COLOR_BLACK, curses.COLOR_BLACK, curses.COLOR_BLACK,
            curses.COLOR_WHITE, curses.COLOR_WHITE, curses.COLOR_YELLOW,
        ]
    else:
        oranges = [
            curses.COLOR_YELLOW, curses.COLOR_YELLOW, curses.COLOR_YELLOW,
            curses.COLOR_RED, curses.COLOR_RED, curses.COLOR_RED,
        ]
        texts = [
            curses.COLOR_BLACK, curses.COLOR_BLACK, curses.COLOR_BLACK,
            curses.COLOR_WHITE, curses.COLOR_WHITE, curses.COLOR_YELLOW,
        ]
    for stage, (bg_color, fg_color) in enumerate(zip(oranges, texts)):
        curses.init_pair(BUSTER_PAIR_BASE + stage, fg_color, bg_color)

    # "Side Bets Total" frame: a neutral dark gray, distinct from any
    # individual side bet's own color, since it's a summary line rather
    # than a specific bet's result. True gray needs the extended palette;
    # on a basic 8-color terminal, black is the closest approximation.
    gray_bg = 238 if curses.COLORS >= 256 else curses.COLOR_BLACK
    curses.init_pair(SIDEBET_TOTAL_PAIR, curses.COLOR_WHITE, gray_bg)

    # Buster's wager-cell theme -- a mid-tone orange (matching the lighter
    # half of the bust-length ramp above) with black text, so its idle
    # wager cell reads as "orange" without borrowing a specific bust-length
    # stage's exact shade.
    buster_cell_bg = 216 if curses.COLORS >= 256 else curses.COLOR_YELLOW
    curses.init_pair(BUSTER_CELL_PAIR, curses.COLOR_BLACK, buster_cell_bg)

    # Standard main-bet settlement: a "grass" green distinctly darker than
    # Star 21's own green (pair 10) so the two never read as the same color
    # side by side. True dark green needs the extended palette; on a basic
    # 8-color terminal there's no darker shade available, so it falls back
    # to plain green (still correct, just less differentiated from Star 21).
    # (A shade brighter than the table's own felt, so the banner still reads
    # as a banner on it.)
    dark_green = 28 if curses.COLORS >= 256 else curses.COLOR_GREEN
    curses.init_pair(STANDARD_SETTLEMENT_PAIR, curses.COLOR_WHITE, dark_green)

    # An immediate player blackjack: dark purple background (distinct from
    # every other banner on screen) with yellow text. True dark purple
    # needs the extended palette; on a basic 8-color terminal, magenta is
    # the closest available approximation.
    dark_purple = 54 if curses.COLORS >= 256 else curses.COLOR_MAGENTA
    curses.init_pair(PLAYER_BJ_PAIR, curses.COLOR_YELLOW, dark_purple)

    # Player bust: a deep red, distinctly darker than the table-status
    # banner's own red (pair 5) so the two "red" banners don't blur
    # together. Falls back to plain red on a basic 8-color terminal.
    deep_red = 88 if curses.COLORS >= 256 else curses.COLOR_RED
    curses.init_pair(BUST_PAIR, curses.COLOR_WHITE, deep_red)

    # The dealer's DEALER BLACKJACK banner: maroon, darker still
    # than both the top status bar's red (pair 5) and the bust deep-red
    # above, with white text -- red-on-purple read poorly, white is a
    # clean, unambiguous swap. Falls back to plain red on a basic
    # 8-color terminal (no darker red is available there).
    maroon = 52 if curses.COLORS >= 256 else curses.COLOR_RED
    curses.init_pair(DEALER_BJ_PAIR, curses.COLOR_WHITE, maroon)

    # Insurance: a beige background with black text, distinct from every
    # other side-bet color -- shown whether it wins or loses, so it reads
    # as its own neutral "this is what insurance did" notice rather than
    # borrowing a win/loss color. True beige needs the extended palette;
    # on a basic 8-color terminal, white is the closest approximation.
    beige = 230 if curses.COLORS >= 256 else curses.COLOR_WHITE
    curses.init_pair(INSURANCE_PAIR, curses.COLOR_BLACK, beige)

    curses.init_pair(NET_RETURN_LABEL_PAIR, curses.COLOR_YELLOW, curses.COLOR_RED)

    # The dealer's DEALER BUST banner: a bright red, brighter than every
    # other red on screen (the status bar, a player bust, the dealer
    # blackjack's maroon), with bright yellow text. Falls back to plain
    # yellow on red on a basic 8-color terminal.
    bright_red = 196 if curses.COLORS >= 256 else curses.COLOR_RED
    bright_yellow = 226 if curses.COLORS >= 256 else curses.COLOR_YELLOW
    curses.init_pair(DEALER_BUST_PAIR, bright_yellow, bright_red)

    # The felt and the cards. True felt green, card white, and deck-back
    # blue/red need the extended palette; a basic 8-color terminal gets the
    # nearest of its own.
    rich = curses.COLORS >= 256
    felt = FELT_COLOR if rich else curses.COLOR_GREEN
    text = -1 if default_ok else curses.COLOR_WHITE
    white = 231 if rich else curses.COLOR_WHITE
    curses.init_pair(FELT_PAIR, text, felt)
    curses.init_pair(FELT_GRAIN_PAIR, 28 if rich else curses.COLOR_BLACK, felt)  # #008700
    curses.init_pair(CREASE_EDGE_PAIR, 28 if rich else curses.COLOR_BLACK, felt)  # #008700 -- ▓ shows it far more than ░ does
    shade = 236 if rich else curses.COLOR_BLACK  # #303030 -- a card's shadow
    curses.init_pair(CARD_EDGE_PAIR, white, shade)
    curses.init_pair(CARD_BLACK_PAIR, 16 if rich else curses.COLOR_BLACK, white)
    curses.init_pair(CARD_RED_PAIR, 160 if rich else curses.COLOR_RED, white)  # #d70000
    curses.init_pair(CARD_BACK_BLUE_PAIR, white, 25 if rich else curses.COLOR_BLUE)  # #005faf
    curses.init_pair(CARD_BACK_RED_PAIR, white, 124 if rich else curses.COLOR_RED)  # #af0000
    bright_felt = 28 if rich else curses.COLOR_GREEN  # #008700
    curses.init_pair(FELT_BRIGHT_PAIR, text, bright_felt)
    FELT_TWINS.clear()
    BRIGHT_TWINS.clear()
    FELT_TWINS[0] = FELT_PAIR
    BRIGHT_TWINS[0] = FELT_BRIGHT_PAIR
    for pair, fg in ((1, curses.COLOR_RED), (2, curses.COLOR_WHITE), (3, curses.COLOR_BLUE)):
        curses.init_pair(FELT_TWIN_BASE + pair, fg, felt)
        FELT_TWINS[pair] = FELT_TWIN_BASE + pair
        curses.init_pair(BRIGHT_TWIN_BASE + pair, fg, bright_felt)
        BRIGHT_TWINS[pair] = BRIGHT_TWIN_BASE + pair

    # Pairs past the terminal's limit (64 on a basic 8-color terminal) are
    # left undefined -- those touches just show in the default colors there.
    def pair(n: int, fg: int, bg_: int) -> None:
        if n < curses.COLOR_PAIRS:
            curses.init_pair(n, fg, bg_)

    spot_colors = {  # light shade of each spot's color
        "main": 230 if rich else curses.COLOR_YELLOW,  # #ffffd7 beige
        "power_poker": curses.COLOR_MAGENTA,
        "star21": curses.COLOR_GREEN,
        "dealer_buster": 216 if rich else curses.COLOR_YELLOW,  # #ffaf87, the Buster cells' orange
        "off": 240 if rich else curses.COLOR_WHITE,  # gray
    }
    for name, fg in spot_colors.items():
        pair(SPOT_PAIRS[name], fg, felt)
        pair(SPOT_PAIRS[name] + 5, fg, bright_felt)
        BRIGHT_TWINS[SPOT_PAIRS[name]] = SPOT_PAIRS[name] + 5
    pair(SHOE_EDGE_PAIR, 245 if rich else curses.COLOR_WHITE, felt)  # mid gray
    pair(PEEK_PAIR, 241 if rich else curses.COLOR_WHITE, felt)  # #626262
    pair(PEEK_DARK_PAIR, 237 if rich else curses.COLOR_BLACK, felt)  # #3a3a3a
    SPOT_IDLE_PAIRS.clear()
    for key, idle_pair, idle_bg in (("power_poker", POWER_POKER_IDLE_PAIR, 133),  # #af5faf
                                    ("star21", STAR21_IDLE_PAIR, 65),  # #5f875f
                                    ("dealer_buster", BUSTER_IDLE_PAIR, 137)):  # #af875f
        if rich and idle_pair < curses.COLOR_PAIRS:
            curses.init_pair(idle_pair, 16, idle_bg)  # black on a muted shade: sitting out, not faded out
            SPOT_IDLE_PAIRS[key] = idle_pair

    gold = 178 if rich else curses.COLOR_YELLOW  # #d7af00
    curses.init_pair(DEALER_SPOT_PAIR, 16 if rich else curses.COLOR_BLACK, gold)
    curses.init_pair(DEALER_SPOT_IDLE_PAIR, 16 if rich else curses.COLOR_BLACK, 136 if rich else curses.COLOR_YELLOW)  # #af8700
    curses.init_pair(DEALER_TAKES_PAIR, 16 if rich else curses.COLOR_BLACK, gold)
    curses.init_pair(RULES_PAIR, gold, felt)
    curses.init_pair(RAIL_PAIR, gold, bg)
    curses.init_pair(RAIL_FELT_PAIR, gold, felt)
    # The rules banner and the logo on the felt: a green darker than the
    # felt (see HIGHLIGHT_SLOT), the banner's words in ochre. Where the
    # palette can't make that green, there's no logo -- a stand-in black
    # would shout, not sit quietly in the felt.
    made = _make_highlight() if rich else None
    dark = made or (HIGHLIGHT_FALLBACK if rich else curses.COLOR_BLACK)
    _felt_logo["on"] = made is not None
    curses.init_pair(FELT_LOGO_PAIR, dark, dark)
    curses.init_pair(RULES_BANNER_PAIR, OCHRE if rich else curses.COLOR_YELLOW, dark)
    curses.init_pair(HIGHLIGHT_EDGE_PAIR, dark, felt)
    curses.init_pair(SHOE_FRAME_PAIR, 250 if rich else curses.COLOR_WHITE, felt)  # light gray
    curses.init_pair(SHOE_EMPTY_PAIR, text, 234 if rich else curses.COLOR_BLACK)  # #1c1c1c
    curses.init_pair(CUT_CARD_PAIR, 220 if rich else curses.COLOR_YELLOW, 220 if rich else curses.COLOR_YELLOW)
    pair(BASE_PAIR, text, bg)
    buttons = {  # (text, button)
        "hit": (16, 77) if rich else (curses.COLOR_BLACK, curses.COLOR_GREEN),  # #5fd75f
        "stand": (231, 160) if rich else (curses.COLOR_WHITE, curses.COLOR_RED),  # #d70000
        "double": (16, 178) if rich else (curses.COLOR_BLACK, curses.COLOR_YELLOW),  # gold
        "split": (231, 25) if rich else (curses.COLOR_WHITE, curses.COLOR_BLUE),  # #005faf
        "surrender": (16, 250) if rich else (curses.COLOR_BLACK, curses.COLOR_WHITE),  # light gray
        "off": (244, 236) if rich else (curses.COLOR_WHITE, curses.COLOR_BLACK),  # dimmed
    }
    for name, (fg, button) in buttons.items():
        pair(BUTTON_PAIRS[name], fg, button)
    deal_fg, deal_button = (16, 117) if rich else (curses.COLOR_BLACK, curses.COLOR_CYAN)  # #87d7ff
    pair(BUTTON_PAIRS["deal"], deal_fg, deal_button)
    pair(SESSION_LABEL_PAIR, 143 if rich else curses.COLOR_YELLOW, felt)  # #afaf5f
    pair(CHIP_ZERO_PAIR, 65 if rich else curses.COLOR_BLACK, felt)  # #5f875f, a shade off the felt
    chip_ui.init_pairs()


DEAL_FRAME_MS = 250  # pause between each card of the initial deal animation


def _animate_deal(stdscr, session: GameSession, round_: Round) -> None:
    """Reveals the round's already-dealt initial cards one at a time, in
    the same traditional table order they were actually drawn from the
    shoe in (rightmost active spot first, working left, dealer last each
    pass -- see engine.table_order/initial_deal_sequence), instead of the
    whole table appearing at once. The round's outcome (peek results,
    even any instant blackjack settlement) is already fully decided by
    this point -- this is purely a progressive reveal of it on screen."""
    total_steps = len(initial_deal_sequence(round_.play_order))
    for step in range(1, total_steps + 1):
        render(stdscr, session, round_, "", "", deal_progress=step)
        sound.play(sound.CARD_DEAL)
        curses.napms(DEAL_FRAME_MS)


def _announce_mid_round_reshuffle(round_: Optional[Round], session: GameSession, stdscr) -> Optional[str]:
    """If the shoe ran out mid-round since the last look, flash the new-shoe
    banner once and return the message explaining it; None otherwise."""
    if round_ is None or not round_.reshuffled_mid_round or round_.reshuffle_announced:
        return None
    round_.reshuffle_announced = True
    _blink_new_shoe(stdscr, session, round_)
    return "New shoe shuffled in mid-hand: the shoe ran out, so the discards were reshuffled and the hand continues."


def _after_engine_change(round_: Optional[Round], session: GameSession, stdscr) -> Optional[str]:
    reshuffle_note = _announce_mid_round_reshuffle(round_, session, stdscr)  # e.g. a hit that emptied the shoe
    dealer_bust_announced = False
    while round_ is not None and round_.phase == Phase.DEALER_TURN:
        # Covers both the dealer's hole card turning face up (the loop's
        # first pass, even when the dealer draws no further cards at all)
        # and each additional hit card after it. No separate bust-sound
        # for the dealer -- this render is the first one showing the bust
        # (the busting card was actually drawn at the end of the *previous*
        # iteration's step_dealer() call), so that one card-deal just plays
        # a bit louder instead; the player-hand win sound that follows
        # shortly already carries the "something happened" cue.
        if round_.dealer_hand.is_bust and not dealer_bust_announced:
            sound.play(sound.CARD_DEAL, volume=sound.DEALER_BUST_CARD_VOLUME)
            dealer_bust_announced = True
        else:
            sound.play(sound.CARD_DEAL)
        render(stdscr, session, round_, "", "Dealer is drawing...")
        curses.napms(450)
        round_.step_dealer()
        reshuffle_note = _announce_mid_round_reshuffle(round_, session, stdscr) or reshuffle_note
    if round_ is not None and round_.phase == Phase.REVEAL:
        render(stdscr, session, round_, "", "Revealing double down card(s)...")
        sound.play(sound.CARD_DEAL)  # face-down double/RSA cards turning face up
        curses.napms(700)
        round_.reveal_doubles()
    if round_ is not None and round_.phase == Phase.SETTLED:
        if session.history is not None:
            session.history.record_round(session, round_)
        save_game(session)
        # A single-hand round's own blackjack already got its highlight
        # sound (sidebet-normal-win.wav) the moment its BLACKJACK banner
        # showed -- see announce_new_settlement_sounds. Playing wager-win.wav
        # too would double up on what's really one event; a multi-hand round
        # still gets both, since the win sound there is about the round's
        # overall result, not just the one blackjack hand. An even-money
        # take shows its own "EVEN MONEY" banner instead (never "BLACKJACK"),
        # so it's excluded here too -- wager-win.wav is the only win sound
        # for that outcome, same as before.
        single_hand_blackjack = len(round_.spots) == 1 and any(
            r.hand.is_blackjack and r.outcome == "player_win" and not r.hand.even_money_taken
            for r in round_.results
        )
        if _net_return(round_) > 0 and not single_hand_blackjack:
            sound.play(sound.WAGER_WIN)
        # No summary text needed here -- the per-spot settlement/side-bet
        # banner rows already show every hand's outcome, and _main's own
        # idle-timeout redraws keep the side-bet label(s) cycling from
        # here on (see _sidebet_banner_lines) without any forced pause.
        # The one exception: rounds the history log couldn't write yet.
        waiting = session.history.pending_rounds if session.history is not None else 0
        if waiting:
            return f"History database is busy (locked by another program) -- {waiting} round(s) waiting to be saved."
        return reshuffle_note or ""
    return reshuffle_note


def _dispatch_command(raw: str, session: GameSession, round_: Optional[Round], stdscr) -> str:
    stripped = raw.strip().lower()
    if session.pending_restore:
        name, session.pending_restore = session.pending_restore, None
        if stripped != "confirm":
            return "Restore cancelled."
        if round_ is not None:
            return "Finish the current round before restoring."
        err = session.restore_backup(name)
        if err:
            return err
        _blink_new_shoe(stdscr, session, None)
        return f"Restored backup '{name}'. New shoe shuffled in; session stats reset."
    if stripped in ("help", "?"):
        render_help_screen(stdscr)
        return ""
    if stripped == "backups":
        render_backups_screen(stdscr, session)
        return ""
    if stripped == "gamerules":
        render_gamerules_screen(stdscr, session)
        return ""
    if stripped == "betspread":
        render_betspread_screen(stdscr)
        return ""
    if stripped == "stats":
        render_stats_screen(stdscr, session, round_)
        return ""
    round_in_progress = round_ is not None and round_.phase != Phase.SETTLED
    shoe_before = session.shoe_number
    result = commands.handle_command(raw, session, round_in_progress, round_open=round_ is not None)
    if not session.dealer_announced:  # e.g. 'fire' for the dealer on duty
        _blink_new_shoe(stdscr, session, round_, new_shoe=session.shoe_number != shoe_before)
    return result


def _await_release(stdscr, wait: float = RELEASE_WAIT) -> None:
    """After the press of a click that sets something going -- a deal, a
    move -- take the button's release off the queue (for up to `wait`
    seconds) before it's done. The animations that follow throw away input
    queued meanwhile; a release thrown away leaves curses thinking the
    button's still down, and it reads the next click as a drag. Anything
    else that comes in first is left for the main loop."""
    end = time.time() + wait
    stdscr.timeout(20)
    try:
        while time.time() < end:
            ch = stdscr.getch()
            if ch == -1:
                continue
            if ch != curses.KEY_MOUSE:
                curses.ungetch(ch)
                return
            try:
                bstate = curses.getmouse()[4]
            except curses.error:
                continue
            if bstate & curses.BUTTON1_RELEASED:
                return
    finally:
        stdscr.timeout(INPUT_TIMEOUT_MS)


def _hit_test_cell(cell_rects: CellRects, my: int, mx: int) -> Optional[Union[str, Tuple[int, int]]]:
    for key, (y, x, h, w) in cell_rects.items():
        if y <= my < y + h and x <= mx < x + w:
            return key
    return None


def _main(stdscr, db_path: Optional[Path] = None) -> str:
    curses.curs_set(0)
    stdscr.keypad(True)
    # Non-blocking-with-timeout getch() so the loop wakes up on its own to
    # redraw during genuine idle time (e.g. the side-bet win banner's flash
    # animation), not only when the player presses a key. getch() returns
    # -1 on timeout; every branch below that only acts on specific keys
    # already ignores -1, and it's bailed out of immediately besides.
    init_colors()
    casino_tui.set_base(curses.color_pair(BASE_PAIR) if curses.has_colors() else 0)
    try:
        curses.mousemask(curses.ALL_MOUSE_EVENTS)
        curses.mouseinterval(0)
    except curses.error:
        pass

    rules, wagers, side_bet_wagers = persist.load_state()
    history = HistoryDB.open(db_path)
    # Lifetime stats an older version kept in the state file move into the
    # database (once); until they have, they stay in the state file untouched.
    history.import_pending_legacy_stats()
    # The bankroll is the casino bank's (the first time, it's carried over
    # from the state file -- which needs the lifetime P/L just imported).
    bank = open_bank(history)
    # Sitting down: the session buy-in comes off the Total Bankroll as chips.
    # Cancel goes back to the casino floor without a session being started.
    if not terminal.wait_for_full_screen(stdscr):
        history.close_unused()
        return "quit"
    stack = chip_ui.ask_buy_in(stdscr, GAME_NAME, bank.bankroll, rules.table_min, rules.table_max,
                               default=default_buy_in(rules))
    if stack is None:
        history.close_unused()
        return "floor"
    seat = new_seat_id()
    bank.buy_in(seat, BANK_GAME_KEY, GAME_NAME, chips_m.value(stack), stack, 0.0)
    stdscr.timeout(INPUT_TIMEOUT_MS)
    # A new session sits down at an open table: every spot free to bet on
    # (the spots taken last time aren't kept -- see engine.NUM_SPOTS).
    session = GameSession(0.0, rules, [0.0] * NUM_SPOTS, None, history=history, bank=bank, rack=Rack(stack), seat=seat)
    session.ensure_shoe_ready()  # validate the session's very first shoe (silently -- nothing to blink about yet)

    round_: Optional[Round] = None
    buffer = ""
    message = persist.take_load_warning() or bank.warning or (
        f"History database unavailable -- this session won't be logged ({history.error})" if history.error else ""
    ) or (f"Bank file couldn't be saved ({bank.error})" if bank.error else "")
    # The message on screen and since when: it's cleared once it's been up
    # long enough (see message_lasts), so the line goes back to the hint
    # for what to do next -- no individual call site needs to manage it.
    message_shown: Tuple[str, float] = ("", 0.0)
    cell_rects: CellRects = {}
    # How many of round_.side_bet_results / round_.results have already had
    # their sound played -- both reset to 0 whenever a new round starts
    # (both lists are append-only within a round, so anything past these
    # slices is new).
    sound_side_bets_announced = 0
    sound_results_announced = 0
    sound_dealer_bj_announced = False

    def announce_new_settlement_sounds() -> None:
        nonlocal sound_side_bets_announced, sound_results_announced, sound_dealer_bj_announced
        if round_ is None:
            return
        for result in round_.side_bet_results[sound_side_bets_announced:]:
            if result.win_amount > 0:
                sound.play_sidebet_win(result.payout_multiplier)
        sound_side_bets_announced = len(round_.side_bet_results)
        # A player hand that busted on a hit or a face-up double (a
        # face-down double is always bust-proof by design -- see
        # _apply_double) settles immediately, same as here -- and so does a
        # doubled hand that loses without busting (twice the money lost is
        # still worth the same sting).
        for result in round_.results[sound_results_announced:]:
            if result.hand.is_bust or (result.hand.doubled and result.outcome == "dealer_win"):
                sound.play(sound.BUST)
            # Highlights a player blackjack the instant its own "BLACKJACK"
            # settlement banner shows (see _spot_settlement_banner) -- an
            # even-money take shows "EVEN MONEY" there instead, so it's
            # deliberately excluded here too. On a single-hand round, this
            # sound alone marks the win; _after_engine_change's SETTLED
            # handling skips wager-win.wav in that specific case so the two
            # sounds don't double up on what's really one highlighted event.
            if result.hand.is_blackjack and result.outcome == "player_win" and not result.hand.even_money_taken:
                sound.play(sound.SIDEBET_NORMAL_WIN)
        sound_results_announced = len(round_.results)
        # Fires once per round, the instant the peek confirms the dealer's
        # blackjack -- independent of what any individual spot does with it
        # (push, loss, or even money accepted all still get this).
        if round_.dealer_has_blackjack and not sound_dealer_bj_announced:
            sound.play(sound.BUST)
            sound_dealer_bj_announced = True

    bet_row = 0
    bet_col = SPOT_SCREEN_ORDER[1]  # the cursor starts on a spot near the middle of the table
    bet_edit_buffer = ""
    # Typing a command requires clicking the CLI input line first, the same
    # way typing a wager requires clicking (or arrow-navigating to) a wager
    # cell -- disambiguates which one digits/letters and RETURN apply to.
    # "wager" is the default so keyboard-only play works exactly as before.
    input_focus = "wager"

    def enabled_rows() -> List[int]:
        rows = [0]
        for i in range(1, 4):
            if getattr(session.rules, ROW_KEYS[i]).enabled:
                rows.append(i)
        return rows

    def closest_sidebet_row(target: int = 2) -> Optional[int]:
        # target=2 is Star 21, the middle of the 3 side-bet cells -- directly
        # below the (centered) main wager cell, so that's where DOWN lands
        # by default; if it's disabled, the nearest enabled one instead.
        rows = [r for r in enabled_rows() if r != 0]
        return min(rows, key=lambda r: abs(r - target)) if rows else None

    def commit_bet_cell() -> bool:
        """Set the amount typed into the highlighted cell, if any. False if
        it was refused (the message says why)."""
        nonlocal bet_edit_buffer, message
        if not bet_edit_buffer:
            return True
        message = ""
        amount = float(bet_edit_buffer)
        if bet_row == 0:
            # Main wager only -- half-dollar increments, so a typed "25.3"
            # or "25.7" both land on the nearest half dollar rather than
            # requiring the player to type the fraction exactly. A bet is
            # all it takes to play a spot (0 gives it up); the engine holds
            # the player to spots side by side, up to its limit.
            amount = round(amount * 2) / 2
            err = session.try_set_wager(bet_col, amount)
            if not err and round_ is None and session.ensure_shoe_ready():
                # More hands need more cards; a shoe with fewer than that
                # left is reshuffled now, before a wager is sized against it.
                _blink_new_shoe(stdscr, session, None)
                message = "New shoe shuffled in: the old one was too short for that many hands."
        elif bet_row == DEALER_ROW:
            err = session.try_set_dealer_bet(bet_col, round(amount * 2) / 2)
        else:
            err = session.try_set_side_bet_wager(bet_col, ROW_KEYS[bet_row], amount)
        if err:
            message = err
        bet_edit_buffer = ""
        return not err

    def deal() -> None:
        """Deal a round from the spots bet on (RETURN, or a click on the dealer's banner)."""
        nonlocal round_, message, sound_side_bets_announced, sound_results_announced, sound_dealer_bj_announced
        new_round, err = try_start_round(session)
        if err:
            message = err
            return
        round_ = new_round
        sound_side_bets_announced = 0  # fresh round -- nothing announced yet
        sound_results_announced = 0
        sound_dealer_bj_announced = False
        message = ""
        curses.flushinp()  # a queued key shouldn't fire mid-animation as an early action
        _animate_deal(stdscr, session, round_)
        msg = _after_engine_change(round_, session, stdscr)
        if msg is not None:
            message = msg
        announce_new_settlement_sounds()
        curses.flushinp()  # ...or land as a snap decision the instant the deal finishes

    full_screen = True  # as of the last time the window changed size (see casino/terminal.py)
    try:
        while not session.quit_requested:
            lines, cols = stdscr.getmaxyx()
            if lines < MIN_LINES or cols < MIN_COLS or not full_screen:
                render_too_small(stdscr, full_screen)
                ch = _read_key(stdscr)
                if ch == 27:
                    session.request_exit()
                    break
                if ch in (ord("q"), ord("Q")):
                    session.request_quit()
                    break
                if ch in (-1, curses.KEY_RESIZE, KEY_FOCUS_IN):
                    full_screen = terminal.is_full_screen(force=ch != -1)
                if ch == KEY_FOCUS_IN:
                    stdscr.clearok(True)
                continue

            bet_col = min(max(bet_col, 0), NUM_SPOT_COLUMNS - 1)
            if bet_row not in enabled_rows() and bet_row != DEALER_ROW:
                bet_row = 0

            if message != message_shown[0]:
                message_shown = (message, time.time())
            elif message and not (session.pending_confirmation or session.pending_restore):
                # (a question waiting on its answer stays up until it's answered)
                if time.time() - message_shown[1] >= message_lasts(message):
                    message = ""

            cell_rects = render(stdscr, session, round_, buffer, message, bet_row, bet_col, bet_edit_buffer, input_focus)
            ch = _read_key(stdscr)

            if ch in (-1, KEY_FOCUS_OUT):  # idle timeout tick (or the window going to the back), no real key -- just loop back and redraw
                continue

            if ch == KEY_FOCUS_IN:
                # The game's window/tab is back in front. While it was behind,
                # the terminal may have moved what's on screen without telling
                # the game (Terminal.app shifts a background tab's text up when
                # the window shrinks, e.g. on leaving full screen) -- curses,
                # which only redraws what it thinks has changed, would then
                # leave stale cards and text in place. Repaint all of it.
                stdscr.clearok(True)
                continue

            if ch == curses.KEY_RESIZE:
                full_screen = terminal.is_full_screen(force=True)
                continue

            if ch == curses.KEY_MOUSE:
                try:
                    _, mx, my, _, bstate = curses.getmouse()
                except curses.error:
                    continue
                clickish = bstate & (
                    curses.BUTTON1_CLICKED | curses.BUTTON1_PRESSED | curses.BUTTON1_RELEASED
                )
                # A button, or the "RETURN to Deal / Continue" line: does
                # what its key does (fed back in as that key). Only the press
                # counts -- a click's release must not press it again.
                pressed = bstate & (curses.BUTTON1_CLICKED | curses.BUTTON1_PRESSED)
                target = _hit_test_cell(cell_rects, my, mx) if pressed else None
                if bstate & curses.BUTTON1_PRESSED and (target == "hint" or (isinstance(target, str) and target.startswith("btn:"))):
                    _await_release(stdscr)
                if target == "btn:deal" and round_ is None:
                    input_focus = "wager"
                    if commit_bet_cell():  # (a bet refused: the message says why, rather than dealing)
                        deal()
                    continue
                if isinstance(target, str) and target.startswith("btn:") and round_ is not None:
                    curses.ungetch(BUTTON_KEYS[target[4:]])
                    continue
                if target == "hint" and (round_ is None or round_.phase == Phase.SETTLED) and not buffer:
                    commit_bet_cell()
                    input_focus = "wager"
                    curses.ungetch(10)
                    continue
                if round_ is None and clickish:
                    hit = _hit_test_cell(cell_rects, my, mx)
                    if hit == "cli":
                        commit_bet_cell()
                        input_focus = "cli"
                    elif isinstance(hit, tuple):  # a betting cell (other named rects, e.g. "cards_dealt", aren't clickable)
                        commit_bet_cell()
                        bet_row, bet_col = hit
                        input_focus = "wager"
                    else:
                        # Clicked somewhere that isn't a wager cell, a
                        # side-bet cell, or the CLI line -- unhighlight
                        # everything rather than leaving the previous
                        # selection lit for no reason. Clicking a real cell
                        # (or arrow-navigating, or '/') re-highlights as
                        # normal afterward.
                        commit_bet_cell()
                        input_focus = "none"
                continue

            if session.pending_confirmation:
                kind = session.pending_confirmation
                session.pending_confirmation = None
                if ch in RETURN_KEYS:
                    if kind == "bank_reset":
                        session.reset_bankroll()
                        what = "Total Bankroll" if session.rack is not None else "Bankroll"
                        message = f"{what} reset to ${session.rules.default_bankroll:,.2f}."
                    elif round_ is not None:
                        message = "Finish the current round before resetting the shoe."
                    elif kind == "newshoe":
                        session.reset_shoe()
                        _blink_new_shoe(stdscr, session, round_)
                        message = "New shoe shuffled in."
                    else:
                        session.reset_session()
                        _blink_new_shoe(stdscr, session, round_)
                        message = "New shoe shuffled in. Session stats reset."
                else:
                    message = "Cancelled."
                continue

            if round_ is not None and round_.phase == Phase.EARLY_SURRENDER and buffer == "":
                handled = True
                if ch in RETURN_KEYS:
                    message = ""
                    round_.respond_early_surrender(False)
                elif ch in (ord("x"), ord("X")):
                    message = ""
                    round_.respond_early_surrender(True)
                else:
                    handled = False
                if handled:
                    msg = _after_engine_change(round_, session, stdscr)
                    if msg is not None:
                        message = msg
                    announce_new_settlement_sounds()
                    curses.flushinp()  # discard any keys queued up during the response/animation above
                    continue

            elif round_ is not None and round_.phase == Phase.INSURANCE and buffer == "":
                handled = True
                if ch == ord(" "):
                    message = ""
                    round_.respond_insurance(True)
                elif ch in RETURN_KEYS:
                    message = ""
                    round_.respond_insurance(False)
                else:
                    handled = False
                if handled:
                    msg = _after_engine_change(round_, session, stdscr)
                    if msg is not None:
                        message = msg
                    announce_new_settlement_sounds()
                    curses.flushinp()  # discard any keys queued up during the response/animation above
                    continue

            elif round_ is not None and round_.phase == Phase.DOUBLE_BLACKJACK and buffer == "":
                handled = True
                if ch in (ord("d"), ord("D")):
                    message = ""
                    # respond_double_blackjack silently no-ops (no card
                    # drawn) if the double turns out to be unaffordable --
                    # capture the hand first so the sound only fires when
                    # a card is actually dealt.
                    prelim_spot = round_.current_prelim_spot()
                    prelim_hand = prelim_spot.hands[0] if prelim_spot else None
                    round_.respond_double_blackjack(True)
                    if prelim_hand is not None and prelim_hand.doubled:
                        sound.play(sound.CARD_DEAL)
                elif ch in RETURN_KEYS:
                    message = ""
                    round_.respond_double_blackjack(False)
                else:
                    handled = False
                if handled:
                    msg = _after_engine_change(round_, session, stdscr)
                    if msg is not None:
                        message = msg
                    announce_new_settlement_sounds()
                    curses.flushinp()  # discard any keys queued up during the response/animation above
                    continue

            elif round_ is not None and round_.phase == Phase.PLAYER_TURN and buffer == "":
                action = None
                if ch == ord(" "):
                    action = "hit"
                elif ch in RETURN_KEYS:
                    action = "stand"
                elif ch in (ord("d"), ord("D")):
                    action = "double"
                elif ch in (ord("p"), ord("P")):
                    action = "split"
                elif ch in (ord("x"), ord("X")):
                    action = "surrender"
                if action is not None:
                    message = ""
                    err = round_.perform_action(action)
                    if err:
                        message = err
                    else:
                        # A card is actually dealt for hit (1) and double
                        # (1); a split deals one to *each* of the two
                        # resulting hands (2) -- the sound is tied to the
                        # cards landing, not to the split action itself.
                        # Stand/surrender deal nothing, so stay silent.
                        if action in ("hit", "double"):
                            sound.play(sound.CARD_DEAL)
                        elif action == "split":
                            sound.play(sound.CARD_DEAL)
                            sound.play(sound.CARD_DEAL)
                        msg = _after_engine_change(round_, session, stdscr)
                        if msg is not None:
                            message = msg
                        announce_new_settlement_sounds()
                        curses.flushinp()  # discard any keys queued up during the action/animation above
                    continue

            elif round_ is not None and round_.phase == Phase.SETTLED and buffer == "" and ch in RETURN_KEYS:
                round_ = None
                if session.ensure_shoe_ready():
                    _blink_new_shoe(stdscr, session, None)
                    message = "New shoe shuffled in. Ready for the next round."
                else:
                    message = ""
                # Discard any further RETURNs/clicks queued up while the
                # settlement banners were cycling -- otherwise a player who
                # multi-pressed RETURN to be sure can end up instantly
                # re-dealing (or even acting on) the *next* round from
                # keys that were only ever meant for this one.
                curses.flushinp()
                continue

            elif round_ is None:
                if ch == ord("/") and input_focus != "cli":
                    # Same effect as clicking the CLI line: commit whatever
                    # wager edit was in progress, then hand focus to the
                    # command input -- a keyboard-only equivalent of the click.
                    commit_bet_cell()
                    input_focus = "cli"
                    continue
                if ch == curses.KEY_LEFT:
                    commit_bet_cell()
                    if bet_row in (0, DEALER_ROW):
                        # Step by actual screen position, not raw spot index
                        # -- spot 0 (first base) sits at the screen's right,
                        # so a plain bet_col-1 would jump the wrong way.
                        screen_slot = max(0, SPOT_SCREEN_ORDER[bet_col] - 1)
                        bet_col = SPOT_SCREEN_ORDER[screen_slot]
                    else:
                        cells = _sidebet_cell_order([r for r in enabled_rows() if r != 0])
                        idx = cells.index((bet_col, bet_row)) if (bet_col, bet_row) in cells else 0
                        bet_col, bet_row = cells[max(0, idx - 1)]
                    input_focus = "wager"
                    continue
                if ch == curses.KEY_RIGHT:
                    commit_bet_cell()
                    if bet_row in (0, DEALER_ROW):
                        screen_slot = min(NUM_SPOT_COLUMNS - 1, SPOT_SCREEN_ORDER[bet_col] + 1)
                        bet_col = SPOT_SCREEN_ORDER[screen_slot]
                    else:
                        cells = _sidebet_cell_order([r for r in enabled_rows() if r != 0])
                        idx = cells.index((bet_col, bet_row)) if (bet_col, bet_row) in cells else 0
                        bet_col, bet_row = cells[min(len(cells) - 1, idx + 1)]
                    input_focus = "wager"
                    continue
                if ch == curses.KEY_UP:
                    # A side-bet cell's own spot column sits directly below
                    # that spot's main wager cell -- UP always returns to it;
                    # from the main wager, UP goes on to the dealer's bet
                    # over it (and no further).
                    commit_bet_cell()
                    bet_row = DEALER_ROW if bet_row in (0, DEALER_ROW) else 0
                    input_focus = "wager"
                    continue
                if ch == curses.KEY_DOWN:
                    # From the main wager cell, DOWN lands on the (roughly
                    # centered-below) side-bet cell closest to Star 21; a
                    # side-bet cell has nothing below it, so it's a no-op.
                    commit_bet_cell()
                    if bet_row == DEALER_ROW:
                        bet_row = 0
                    elif bet_row == 0:
                        target = closest_sidebet_row()
                        if target is not None:
                            bet_row = target
                    input_focus = "wager"
                    continue
                max_len = WAGER_MAX_LEN if bet_row in (0, DEALER_ROW) else SIDEBET_MAX_LEN
                if input_focus == "wager" and ord("0") <= ch <= ord("9") and len(bet_edit_buffer) < max_len:
                    bet_edit_buffer += chr(ch)
                    continue
                # Half-dollar increments are only meaningful on the main
                # wager (side bets always settle in whole dollars) -- one
                # decimal point, typed anywhere after at least one digit;
                # commit_bet_cell() rounds the final amount to the nearest
                # 0.5 either way, so this is just about letting "." register
                # as a keystroke, not about validating the fraction itself.
                if (
                    input_focus == "wager"
                    and bet_row in (0, DEALER_ROW)
                    and ch == ord(".")
                    and bet_edit_buffer
                    and "." not in bet_edit_buffer
                    and len(bet_edit_buffer) < max_len
                ):
                    bet_edit_buffer += "."
                    continue
                if input_focus == "wager" and ch in (curses.KEY_BACKSPACE, 127, 8) and bet_edit_buffer:
                    bet_edit_buffer = bet_edit_buffer[:-1]
                    continue
                if ch in RETURN_KEYS:
                    if input_focus == "wager" and bet_edit_buffer:
                        commit_bet_cell()
                        continue
                    if buffer.strip():
                        message = _dispatch_command(buffer, session, round_, stdscr)
                        buffer = ""
                        if session.quit_requested:
                            break
                        continue
                    deal()
                    continue
                if input_focus != "cli" and 32 <= ch < 127:
                    # Not focused on the CLI -- typing a command needs a
                    # click there first (see input_focus above), so a
                    # stray letter/digit here (nothing else claimed it,
                    # e.g. the wager cell is already full) is just dropped
                    # rather than leaking into the command buffer.
                    continue

            # Fall through: command-line editing
            if ch in RETURN_KEYS:
                if buffer.strip():
                    message = _dispatch_command(buffer, session, round_, stdscr)
                    buffer = ""
                    if session.quit_requested:
                        break
                continue
            if ch in (curses.KEY_BACKSPACE, 127, 8):
                buffer = buffer[:-1]
                continue
            if ch == 27:  # ESC
                buffer = ""
                bet_edit_buffer = ""
                input_focus = "wager"
                continue
            if input_focus == "cli" and 32 <= ch < 127 and not (ch == 32 and buffer == ""):
                # Only append into the command buffer while the CLI is
                # actually focused ('/' or a click on it) -- otherwise a
                # stray keystroke (e.g. mashed mid-round, or before
                # anything's been focused at all) must never silently
                # start building a command behind the player's back.
                buffer += chr(ch)
                continue
    finally:
        # A round cut off by quitting (or Ctrl-C) never reached the SETTLED
        # hook above; its wager is already off the bankroll being saved
        # below, so the log records its unsettled hands as abandoned.
        # record_round is a no-op for a round it already logged.
        if round_ is not None:
            history.record_round(session, round_)
        save_game(session)
        # Leaving the table, however it happens: the chips go back to the
        # Total Bankroll (and the session's log notes what it cashed out).
        history.close(session)
        session.cash_out()
    return session.leave_to or "quit"


def message_lasts(message: str) -> float:
    """How long a message stays on the line over the command line."""
    if message.startswith(NEW_SHOE_MESSAGE_PREFIXES):
        return NEW_SHOE_MESSAGE_DISPLAY_SECONDS
    return max(MESSAGE_SECONDS, len(message) / MESSAGE_CHARS_PER_SECOND)


def default_buy_in(rules) -> float:
    """What the buy-in window starts at: a hundred of the usual bet."""
    return max(chip_ui.STEP, round(rules.default_bet * 100 / chip_ui.STEP) * chip_ui.STEP)


def save_game(session: GameSession) -> None:
    """Save the game: tell the casino bank what the table won or lost, then
    write the state file. While the bank's file can't be written, the state
    file carries the bankroll too, so it can't be lost."""
    session.sync_bank()
    if session.bank is not None:
        persist.set_legacy_bankroll(None if session.bank.on_disk else session.bankroll)
    persist.save_state(session.rules, session.wagers, session.side_bet_wagers)


def _exit_on_signal(signum, _frame) -> None:
    raise SystemExit(128 + signum)


def run(db_path: Optional[Path] = None) -> str:
    """Launch the game. db_path picks a different history database file
    (created if it doesn't exist) -- the way to start fresh without deleting
    anything. Returns how the player left: "floor" ('exit' -- back to the
    casino floor) or "quit" (close Baddie's Casino)."""
    # Closing the terminal window (SIGHUP) or a plain `kill` (SIGTERM) would
    # otherwise end the process on the spot; turn them into an ordinary exit
    # so _main's cleanup runs -- it saves the game and writes the shoe's
    # never-dealt cards to the history log. (SIGKILL and power loss can't be
    # caught by anything.)
    for name in ("SIGHUP", "SIGTERM"):
        sig = getattr(signal, name, None)
        if sig is not None:
            signal.signal(sig, _exit_on_signal)
    # Best-effort request to maximize/fullscreen the terminal (xterm and many
    # compatible emulators honor this control sequence; unsupported terminals
    # simply ignore it). Sent before curses takes over the screen so an
    # unsupported terminal has nothing visible to leak. Then: ask to be told
    # when the window/tab gains or loses focus (see _read_key), so the screen
    # can be repainted when the player comes back to it.
    # Full screen, in the "Pro" look, where the terminal can be asked (see
    # casino/terminal.py) -- the casino floor has usually done it already.
    _write_terminal("\x1b[9;1t\x1b[?1004h")
    window = terminal.Session()
    window.start()
    try:
        return curses.wrapper(_main, db_path)
    finally:
        # Focus reporting outlives the program unless it's switched off: the
        # shell would print ^[[I / ^[[O every time the window changed focus.
        _write_terminal("\x1b[?1004l")
        window.finish()


def _write_terminal(sequence: str) -> None:
    """Send a control sequence straight to the terminal, outside curses."""
    try:
        sys.stdout.write(sequence)
        sys.stdout.flush()
    except Exception:
        pass
