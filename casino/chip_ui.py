"""Chips on screen: the session buy-in window every game opens with, the
small chip chart a table shows in its top-right corner, and the dealer's
chip rack.

The buy-in window takes either a dollar amount -- and suggests a mix of
chips for it (casino/chips.py's suggested_stack) -- or a count of each chip,
added up into the amount; either can be changed until the player picks Play.

Colors live in pairs CHIP_PAIR_BASE and up, clear of the floor's (1-9) and
blackjack's (1-90) -- init_pairs() sets them up on whichever screen is
showing. Blackjack's wager chips use the same pairs, so a chip is one color
everywhere.
"""
from __future__ import annotations

import curses
from typing import Dict, List, Optional, Tuple

from . import chips as chips_m
from . import tui
from .chips import CHIPS, Stack

CHIP_PAIR_BASE = 100  # one pair per chip: 100-108
GOLD, TEXT, DIM, FIELD, FIELD_FOCUS, BUTTON, BUTTON_FOCUS, ERROR, FRAME = range(110, 119)
GOLD_256 = 178  # #d7af00 -- the table's rail
JET_BLACK = 16  # #000000 in the 256-color palette (COLOR_BLACK can be a theme's dark gray)
MAX_AMOUNT_DIGITS = 9
MAX_COUNT_DIGITS = 5
STEP = 5.0  # buy-ins go in $5 steps


def rich() -> bool:
    return curses.has_colors() and curses.COLORS >= 256


def black() -> int:
    return JET_BLACK if rich() else curses.COLOR_BLACK


def init_pairs() -> None:
    """The chip and buy-in window colors, on a jet-black background."""
    if not curses.has_colors():
        return
    bg = black()
    for i, chip in enumerate(CHIPS):
        fg, chip_bg = chip.rich if rich() else chip.basic
        if not rich() and fg == chip_bg:
            fg = curses.COLOR_WHITE
        curses.init_pair(CHIP_PAIR_BASE + i, fg, chip_bg)
    _rack_pairs.clear()
    gold = GOLD_256 if rich() else curses.COLOR_YELLOW
    curses.init_pair(GOLD, gold, bg)
    curses.init_pair(FRAME, gold, bg)
    curses.init_pair(TEXT, 231 if rich() else curses.COLOR_WHITE, bg)
    curses.init_pair(DIM, 244 if rich() else curses.COLOR_WHITE, bg)
    curses.init_pair(FIELD, 231 if rich() else curses.COLOR_WHITE, 236 if rich() else curses.COLOR_BLUE)
    curses.init_pair(FIELD_FOCUS, JET_BLACK if rich() else curses.COLOR_BLACK, 231 if rich() else curses.COLOR_WHITE)
    curses.init_pair(BUTTON, 231 if rich() else curses.COLOR_WHITE, 238 if rich() else curses.COLOR_BLUE)
    curses.init_pair(BUTTON_FOCUS, JET_BLACK if rich() else curses.COLOR_BLACK, gold)
    curses.init_pair(ERROR, 203 if rich() else curses.COLOR_RED, bg)


def pair(n: int) -> int:
    return curses.color_pair(n) if curses.has_colors() else 0


def chip_attr(key: str) -> int:
    index = chips_m.KEYS.index(key)
    return pair(CHIP_PAIR_BASE + index) | curses.A_BOLD


def _put(win, y: int, x: int, text: str, attr: int = 0) -> None:
    max_y, max_x = win.getmaxyx()
    if y < 0 or y >= max_y or x >= max_x - 1:
        return
    if x < 0:
        text, x = text[-x:], 0
    try:
        win.addstr(y, x, text[: max_x - 1 - x], tui.with_base(attr))
    except curses.error:
        pass


# --------------------------------------------------------------------------
# The chip rack chart (a table's top-right corner)
# --------------------------------------------------------------------------

CHART_SLOT_W = 5  # each chip: a 4-wide swatch and a space


def chart_width() -> int:
    return CHART_SLOT_W * len(CHIPS) - 1


def chart_swatch_left(right_x: int, key: str) -> int:
    """The column a chip's swatch starts at, in a chip chart ending at
    `right_x` (see draw_chip_chart) -- for lining things up with it."""
    return right_x - chart_width() + 1 + chips_m.KEYS.index(key) * CHART_SLOT_W


def chart_swatch_right(right_x: int, key: str) -> int:
    """The column a chip's swatch ends at (see chart_swatch_left)."""
    return chart_swatch_left(right_x, key) + CHART_SLOT_W - 2


def draw_chip_chart(win, y: int, right_x: int, stack: Dict[str, int], count_attr: int, zero_attr: int) -> Tuple[int, int, int, int]:
    """Two rows ending at column `right_x` (inclusive): each chip's color
    swatch with its value, and under it how many the player holds (a dim
    dot for none). Returns the chart's (y, x, height, width)."""
    width = chart_width()
    x0 = right_x - width + 1
    for i, chip in enumerate(CHIPS):
        x = x0 + i * CHART_SLOT_W
        _put(win, y, x, chip.short.center(4), chip_attr(chip.key))
        n = stack.get(chip.key, 0)
        text = (f"{n:,}" if n < 10_000 else f"{n // 1000}k") if n else "·"
        _put(win, y + 1, x, text.center(4)[:4], count_attr if n else zero_attr)
    return y, x0, 2, width


# --------------------------------------------------------------------------
# The dealer's chip rack (over a table's dealer)
# --------------------------------------------------------------------------

# The rack's tubes, left to right, as a real one holds them: the $5,000s in
# the middle, then out to either side the $1,000s, the $500s, two tubes each
# of the $100s, $25s and reds -- the chips that go round most -- then the
# pinks, and the blues at either end.
_HALF_RACK = ["blue", "pink", "red", "red", "green", "green", "black", "black", "purple", "yellow"]
RACK_TUBES: List[str] = _HALF_RACK + ["orange"] + _HALF_RACK[::-1]
RACK_TUBE_W = 3  # columns inside a tube
# Each chip's color and a darker shade of it for the seam between two chips
# (black's is a lighter gray).
RACK_SHADES: Dict[str, Tuple[int, int]] = {
    "blue": (26, 18), "pink": (211, 168), "red": (160, 88), "green": (34, 28),
    "black": (16, 240), "purple": (91, 54), "yellow": (220, 136), "orange": (208, 130),
}
RACK_BORDER = 236  # #303030 -- darker than the dealer's peek (#626262 / #3a3a3a)
RACK_INSIDE = 238  # #444444 -- the empty bottom of the tubes, a shade lighter than the frame
RACK_PAIR_BASE = 200  # pairs from here up, made as the rack needs them
_rack_pairs: Dict[Tuple[int, int], int] = {}


def rack_width() -> int:
    """Columns across the rack: its tubes, the dividers between them, and its sides."""
    return len(RACK_TUBES) * (RACK_TUBE_W + 1) + 1


def _rack_pair(fg: int, bg: int) -> int:
    if (fg, bg) not in _rack_pairs:
        n = RACK_PAIR_BASE + len(_rack_pairs)
        if n >= curses.COLOR_PAIRS:
            return 0
        curses.init_pair(n, fg, bg)
        _rack_pairs[(fg, bg)] = n
    return curses.color_pair(_rack_pairs[(fg, bg)])


def draw_chip_rack(win, top: int, bottom: int, center_x: int, felt: int) -> Optional[Tuple[int, int, int, int]]:
    """The dealer's rack of chips, rows `top` to `bottom` (inclusive), its
    middle at column `center_x`: a gray frame, a divider between each tube,
    and the tubes full -- a chip a row, a darker seam under each -- but for
    the bottom of the last row, the tube's empty gray. Only on a 256-color
    terminal; returns its (y, x, height, width), or None if not drawn.

    Solid color is a space on a background, not a block character: a block
    like "█" or "▀" fills its cell in some terminals' fonts and only a band
    across the middle in others (Terminal's Monaco, say). The half blocks
    used are all "▄", which sits along the cell's bottom either way: the
    frame's top edge, each chip's seam, and the felt under the frame."""
    if not rich() or bottom - top < 2:
        return None
    width = rack_width()
    x0 = center_x - width // 2
    rows = bottom - top - 1
    wall = _rack_pair(RACK_BORDER, RACK_BORDER)
    _put(win, top, x0, "▄" * width, _rack_pair(RACK_BORDER, felt))
    _put(win, bottom, x0, "▄" * width, _rack_pair(felt, RACK_BORDER))
    for t, key in enumerate(RACK_TUBES):
        x = x0 + 1 + t * (RACK_TUBE_W + 1)
        color, seam = RACK_SHADES[key]
        for r in range(rows):
            _put(win, top + 1 + r, x, "▄" * RACK_TUBE_W, _rack_pair(RACK_INSIDE if r == rows - 1 else seam, color))
    for r in range(rows):
        for t in range(len(RACK_TUBES) + 1):
            _put(win, top + 1 + r, x0 + t * (RACK_TUBE_W + 1), " ", wall)
    return top, x0, bottom - top + 1, width


# --------------------------------------------------------------------------
# The buy-in window
# --------------------------------------------------------------------------

BOX_W = 64
FIELDS = ["amount"] + list(chips_m.KEYS) + ["buttons"]
BUTTONS = ("Cancel", "Play")


class BuyInForm:
    """What the buy-in window holds, apart from drawing it: the amount, the
    chip counts, which field has the focus, and the checks on Play."""

    def __init__(self, bankroll: float, table_min: float = 0.0, table_max: Optional[float] = None,
                 default: Optional[float] = None):
        self.bankroll = bankroll
        self.table_min = table_min
        self.table_max = table_max
        self.focus = 0
        self.button = 1  # Play
        self.fresh = True  # the next digit typed replaces the field rather than adding to it
        self.message = ""
        start = default if default is not None else 1_000.0
        start = min(start, (bankroll // STEP) * STEP)
        self.amount = max(0.0, start)
        self.counts: Stack = chips_m.empty()
        self._suggest()

    # ---- the figures ----

    def _suggest(self) -> None:
        self.counts = chips_m.suggested_stack(self.amount, self.table_min, self.table_max) if self.amount > 0 else chips_m.empty()

    @property
    def total(self) -> float:
        return chips_m.value(self.counts)

    def problem(self) -> Optional[str]:
        """Why Play can't go ahead, or None."""
        total = self.total
        if self.bankroll < STEP:
            return f"Your Total Bankroll is {chips_m.money(self.bankroll)} -- deposit more on the casino floor (BANK)."
        if total <= 0:
            return "Enter an amount, or some chips."
        steps = total / STEP
        if abs(steps - round(steps)) > 1e-9:
            return f"Buy-ins go in ${STEP:,.0f} steps -- {chips_m.money(total)} isn't one."
        if total > self.bankroll + 1e-9:
            return f"That's more than your Total Bankroll ({chips_m.money(self.bankroll)})."
        return None

    # ---- editing ----

    @property
    def field(self) -> str:
        return FIELDS[self.focus]

    def move(self, delta: int) -> None:
        self.focus = max(0, min(len(FIELDS) - 1, self.focus + delta))
        self.fresh = True

    def focus_on(self, name: str) -> None:
        self.focus = FIELDS.index(name)
        self.fresh = True

    def digit(self, d: str) -> None:
        field = self.field
        if field == "buttons":
            return
        if field == "amount":
            text = "" if self.fresh else _plain(self.amount)
            text = (text + d).lstrip("0") or "0"
            if len(text) > MAX_AMOUNT_DIGITS:
                return
            self.amount = float(text)
            self._suggest()
        else:
            text = "" if self.fresh else str(self.counts[field])
            text = (text + d).lstrip("0") or "0"
            if len(text) > MAX_COUNT_DIGITS:
                return
            self.counts[field] = int(text)
            self.amount = self.total
        self.fresh = False
        self.message = ""

    def backspace(self) -> None:
        field = self.field
        if field == "amount":
            text = _plain(self.amount)[:-1]
            self.amount = float(text) if text else 0.0
            self._suggest()
        elif field != "buttons":
            text = str(self.counts[field])[:-1]
            self.counts[field] = int(text) if text else 0
            self.amount = self.total
        self.fresh = False
        self.message = ""

    def step(self, direction: int) -> None:
        """+/- (or the mouse wheel): the amount by $5, a chip count by one."""
        field = self.field
        if field == "amount":
            base = (self.amount // STEP) * STEP if direction > 0 else -(-self.amount // STEP) * STEP
            self.amount = max(0.0, base + direction * STEP)
            self._suggest()
        elif field != "buttons":
            self.counts[field] = max(0, self.counts[field] + direction)
            self.amount = self.total
        self.fresh = True
        self.message = ""

    def play(self) -> Optional[Stack]:
        """The chips to sit down with, or None (with .message saying why)."""
        problem = self.problem()
        if problem:
            self.message = problem
            return None
        return {k: n for k, n in self.counts.items() if n}


def _plain(amount: float) -> str:
    return f"{amount:.0f}" if abs(amount - round(amount)) < 1e-9 else f"{amount:.2f}".rstrip("0").rstrip(".")


class _Layout:
    def __init__(self, win):
        height, width = win.getmaxyx()
        self.w = min(BOX_W, max(30, width - 2))
        self.h = 6 + len(CHIPS) + 5
        self.y = max(0, (height - self.h) // 2)
        self.x = max(0, (width - self.w) // 2)
        self.amount_y = self.y + 3
        self.field_x = self.x + 36  # the amount field and the count column line up
        self.value_x = self.field_x + 14  # each chip row's worth, after its count
        self.chip_y = self.y + 6
        self.message_y = self.chip_y + len(CHIPS) + 1
        self.bankroll_y = self.message_y + 1
        self.buttons_y = self.bankroll_y + 1
        self.button_w = 12
        gap = 6
        left = self.x + (self.w - (2 * self.button_w + gap)) // 2
        self.button_x = (left, left + self.button_w + gap)

    def hit(self, my: int, mx: int) -> Optional[Tuple[str, int]]:
        """What a click at (my, mx) landed on: ("field", index) or ("button", index)."""
        if my == self.amount_y and self.x < mx < self.x + self.w - 1:
            return "field", 0
        if self.chip_y <= my < self.chip_y + len(CHIPS) and self.x < mx < self.x + self.w - 1:
            return "field", 1 + my - self.chip_y
        if my == self.buttons_y:
            for i, bx in enumerate(self.button_x):
                if bx <= mx < bx + self.button_w:
                    return "button", i
        return None


def draw_buy_in(win, form: BuyInForm, title: str) -> _Layout:
    lay = _Layout(win)
    frame, gold, text, dim = pair(FRAME) | curses.A_BOLD, pair(GOLD) | curses.A_BOLD, pair(TEXT), pair(DIM)
    inner = lay.w - 2
    _put(win, lay.y, lay.x, "╔" + "═" * inner + "╗", frame)
    for row in range(1, lay.h - 1):
        _put(win, lay.y + row, lay.x, "║", frame)
        _put(win, lay.y + row, lay.x + 1, " " * inner, text)
        _put(win, lay.y + row, lay.x + lay.w - 1, "║", frame)
    _put(win, lay.y + lay.h - 1, lay.x, "╚" + "═" * inner + "╝", frame)
    _put(win, lay.y + 1, lay.x + 1 + (inner - len(title)) // 2, title, gold)

    def field(y: int, value: str, name: str, width: int) -> None:
        focused = form.field == name
        attr = pair(FIELD_FOCUS if focused else FIELD) | (curses.A_BOLD if focused else 0)
        _put(win, y, lay.field_x, f" {value:>{width}} ", attr)

    _put(win, lay.amount_y, lay.x + 3, "Enter a session buy-in amount:", text | curses.A_BOLD)
    _put(win, lay.amount_y, lay.field_x - 1, "$", text | curses.A_BOLD)
    field(lay.amount_y, f"{form.amount:,.2f}".replace(".00", ""), "amount", 11)
    _put(win, lay.amount_y + 1, lay.x + 3, "...or count out chips:", dim)
    _put(win, lay.chip_y - 1, lay.x + 4, "Chip", dim)
    _put(win, lay.chip_y - 1, lay.x + 21, "Worth", dim)
    value_w = lay.x + lay.w - 3 - lay.value_x
    _put(win, lay.chip_y - 1, lay.field_x + 7, "Count", dim)
    _put(win, lay.chip_y - 1, lay.value_x, "Value".rjust(value_w), dim)
    for i, chip in enumerate(CHIPS):
        y = lay.chip_y + i
        _put(win, y, lay.x + 3, f" {chip.short:^5}", chip_attr(chip.key))
        _put(win, y, lay.x + 10, chip.name, text)
        _put(win, y, lay.x + 21, chip.label, text)
        field(y, f"{form.counts[chip.key]:,}", chip.key, 11)
        n = form.counts[chip.key]
        if n:
            _put(win, y, lay.value_x, chips_m.money(n * chip.value).rjust(value_w)[:value_w], dim)
    problem = form.message or (form.problem() if form.total else "")
    if problem:
        _put(win, lay.message_y, lay.x + 1 + max(0, (inner - len(problem)) // 2), problem[:inner], pair(ERROR) | curses.A_BOLD)
    else:
        hint = "↑↓ move · type or +/- $5 · Enter twice plays · Esc cancels"
        _put(win, lay.message_y, lay.x + 1 + max(0, (inner - len(hint)) // 2), hint[:inner], dim)
    bank_text = f"Bankroll: {chips_m.money(form.bankroll)}"
    _put(win, lay.bankroll_y, lay.x + 1 + (inner - len(bank_text)) // 2, bank_text, gold)
    for i, label in enumerate(BUTTONS):
        chosen = form.field == "buttons" and form.button == i
        attr = pair(BUTTON_FOCUS if chosen else BUTTON) | curses.A_BOLD
        _put(win, lay.buttons_y, lay.button_x[i], label.center(lay.button_w), attr)
    return lay


def ask_buy_in(win, title: str, bankroll: float, table_min: float = 0.0, table_max: Optional[float] = None,
               default: Optional[float] = None, backdrop=None) -> Optional[Stack]:
    """Show the buy-in window until the player picks Play (returns the chips)
    or Cancel / Esc (None). `backdrop()`, if given, redraws whatever the
    window sits on (else the screen is cleared to black). Esc acts at once."""
    with tui.quick_escape():
        return _ask_buy_in(win, title, bankroll, table_min, table_max, default, backdrop)


def _ask_buy_in(win, title: str, bankroll: float, table_min: float, table_max: Optional[float],
                default: Optional[float], backdrop) -> Optional[Stack]:
    init_pairs()
    form = BuyInForm(bankroll, table_min, table_max, default)
    win.timeout(-1)
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    while True:
        if backdrop is not None:
            backdrop()
        else:
            tui.clear(win)
        lay = draw_buy_in(win, form, title)
        win.refresh()
        ch = win.getch()
        if ch in (27,):
            return None
        if ch == curses.KEY_RESIZE:
            continue
        if ch == curses.KEY_MOUSE:
            try:
                _, mx, my, _, bstate = curses.getmouse()
            except curses.error:
                continue
            hit = lay.hit(my, mx)
            wheel = -1 if bstate & curses.BUTTON4_PRESSED else (1 if bstate & getattr(curses, "BUTTON5_PRESSED", 0) else 0)
            if hit and hit[0] == "field":
                form.focus = hit[1]
                form.fresh = True
                if wheel:
                    form.step(-wheel)
            elif hit and hit[0] == "button" and bstate & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED):
                form.focus_on("buttons")
                form.button = hit[1]
                if hit[1] == 0:
                    return None
                stack = form.play()
                if stack is not None:
                    return stack
            continue
        if ch in (curses.KEY_UP, curses.KEY_BTAB):
            form.move(-1)
        elif ch in (curses.KEY_DOWN, 9):
            form.move(1)
        elif ch in (curses.KEY_LEFT, curses.KEY_RIGHT) and form.field == "buttons":
            form.button = 1 - form.button
        elif ch in (curses.KEY_LEFT,):
            form.focus_on("buttons")
            form.button = 0
        elif ch in (curses.KEY_RIGHT,):
            form.focus_on("buttons")
            form.button = 1
        elif ch in (ord("+"), ord("=")):
            form.step(1)
        elif ch in (ord("-"), ord("_")):
            form.step(-1)
        elif ch in (curses.KEY_BACKSPACE, 127, 8):
            form.backspace()
        elif 48 <= ch <= 57:
            form.digit(chr(ch))
        elif ch in (10, 13, curses.KEY_ENTER):
            if form.field != "buttons":
                form.focus_on("buttons")
                form.button = 1
                continue
            if form.button == 0:
                return None
            stack = form.play()
            if stack is not None:
                return stack
