"""Casino chips: the denominations every table in Baddie's Casino plays with.

    $1 blue   $2.50 pink   $5 red   $25 green   $100 black   $500 purple
    $1,000 yellow   $5,000 orange   $25,000 plaque (deep maroon, for whales)

A player sits down with chips (a session buy-in, see casino/buyin.py), every
bet is made of chips they actually hold, and the dealer pays in chips. This
module is the arithmetic of it, apart from any screen:

  * a "stack" is a count of each chip, {"green": 8, "red": 20, ...};
  * parse_tokens() reads what a player types ("green8 red20 black2");
  * take() finds the chips in a stack that make an amount exactly -- the
    biggest chips first -- or says it can't be done;
  * high_stack() is the fewest chips for an amount (what the dealer pays in,
    and what 'buyin 500' hands over); suggested_stack() is a cashier's mix
    to play with -- several denominations, sized to the table.

Amounts no chip can make (the 50 cents of a 3:2 payout on a $1 bet, say)
are never lost: high_stack() hands back what's left over, and the table
keeps it as loose change until there's a chip's worth.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

Stack = Dict[str, int]


class ChipError(ValueError):
    """Something typed about chips that can't be done -- the message says why."""


@dataclass(frozen=True)
class Chip:
    key: str  # what a player types: "green8"
    value: float
    label: str  # "$2.50"
    short: str  # "$2.5" -- the chip rack's narrow columns
    rich: Tuple[int, int]  # (text, chip) colors in the 256-color palette
    basic: Tuple[int, int]  # the same on an 8-color terminal (curses color numbers)

    @property
    def name(self) -> str:
        return self.key.title()


# Lowest first. Colors: (text, chip) -- black text on the light chips.
_BLACK, _RED, _GREEN, _YELLOW, _BLUE, _MAGENTA, _CYAN, _WHITE = range(8)
CHIPS: Tuple[Chip, ...] = (
    Chip("blue", 1.0, "$1", "$1", (231, 26), (_WHITE, _BLUE)),  # #005fd7
    Chip("pink", 2.5, "$2.50", "$2.5", (16, 211), (_BLACK, _MAGENTA)),  # #ff87af
    Chip("red", 5.0, "$5", "$5", (231, 160), (_WHITE, _RED)),  # #d70000
    Chip("green", 25.0, "$25", "$25", (231, 34), (_BLACK, _GREEN)),  # #00af00
    Chip("black", 100.0, "$100", "$100", (231, 16), (_WHITE, _BLACK)),
    Chip("purple", 500.0, "$500", "$500", (231, 91), (_WHITE, _MAGENTA)),  # #8700af
    Chip("yellow", 1_000.0, "$1,000", "$1K", (16, 220), (_BLACK, _YELLOW)),  # #ffd700
    Chip("orange", 5_000.0, "$5,000", "$5K", (16, 208), (_BLACK, _YELLOW)),  # #ff8700
    Chip("plaque", 25_000.0, "$25,000", "$25K", (220, 88), (_YELLOW, _RED)),  # gold on #870000, deep maroon
)
BY_KEY: Dict[str, Chip] = {c.key: c for c in CHIPS}
KEYS: Tuple[str, ...] = tuple(c.key for c in CHIPS)
# Other words a player might type for a chip.
ALIASES = {"maroon": "plaque", "whale": "plaque", "plaques": "plaque", "white": "blue"}
for _c in CHIPS:
    ALIASES.setdefault(_c.key + "s", _c.key)

# The chips a cashier builds a playing stack from (the $2.50 pink is for
# paying blackjacks and halves, not for buying in with).
_STANDARD = tuple(c for c in CHIPS if c.key != "pink")


def empty() -> Stack:
    return {key: 0 for key in KEYS}


def normalized(stack: Optional[Dict[str, int]]) -> Stack:
    """Every chip present, counts as whole numbers >= 0 (unknown keys dropped)."""
    out = empty()
    for key, n in (stack or {}).items():
        if key in out:
            out[key] = max(0, int(n))
    return out


def value(stack: Dict[str, int]) -> float:
    return sum(BY_KEY[key].value * n for key, n in stack.items() if key in BY_KEY)


def count(stack: Dict[str, int]) -> int:
    return sum(n for key, n in stack.items() if key in BY_KEY)


def add(a: Dict[str, int], b: Dict[str, int]) -> Stack:
    out = normalized(a)
    for key, n in b.items():
        out[key] += n
    return out


def subtract(a: Dict[str, int], b: Dict[str, int]) -> Stack:
    out = normalized(a)
    for key, n in b.items():
        out[key] -= n
        if out[key] < 0:
            raise ChipError(f"Not enough {key} chips.")
    return out


def money(x: float) -> str:
    """$1,234 for whole dollars, $1,234.50 otherwise."""
    sign = "-" if x < 0 else ""
    x = abs(x)
    return f"{sign}${x:,.0f}" if abs(x - round(x)) < 1e-9 else f"{sign}${x:,.2f}"


def describe(stack: Dict[str, int]) -> str:
    """'2 black, 8 green and 20 red' -- highest first; 'no chips' for none."""
    parts = [f"{stack[c.key]} {c.key}" for c in reversed(CHIPS) if stack.get(c.key, 0)]
    if not parts:
        return "no chips"
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


# --------------------------------------------------------------------------
# Reading what's typed
# --------------------------------------------------------------------------

_TOKEN = re.compile(r"^(?:([a-z]+?)[x*×]?(\d+)|(\d+)[x*×]?([a-z]+)|([a-z]+))$")


def chip_key(word: str) -> Optional[str]:
    word = word.lower()
    return word if word in BY_KEY else ALIASES.get(word)


def parse_token(token: str) -> Tuple[str, Optional[int]]:
    """'green8' (or '8green', 'green x8') -> ('green', 8); a bare 'purple' ->
    ('purple', None). Raises ChipError for anything else."""
    m = _TOKEN.match(token.lower().strip())
    if not m:
        raise ChipError(f"'{token}' isn't a chip -- try e.g. green8 (eight $25 greens).")
    word = m.group(1) or m.group(4) or m.group(5)
    digits = m.group(2) or m.group(3)
    key = chip_key(word)
    if key is None:
        raise ChipError(f"There's no '{word}' chip -- the chips are {', '.join(KEYS)}.")
    return key, (int(digits) if digits is not None else None)


def parse_tokens(tokens: Iterable[str], bare_means: int = 1) -> Stack:
    """'green8 red20 black2' -> a stack; a chip named twice adds up. A bare
    color counts as `bare_means` chips."""
    stack = empty()
    seen = False
    for token in tokens:
        key, n = parse_token(token)
        n = bare_means if n is None else n
        if n <= 0:
            raise ChipError(f"'{token}': a chip count has to be at least 1.")
        stack[key] += n
        seen = True
    if not seen:
        raise ChipError("Name some chips, e.g. green8 red20 black2.")
    return stack


def parse_amount(text: str) -> Optional[float]:
    """A typed dollar amount ("1,500", "$250"), or None if it isn't one."""
    try:
        amount = float(text.replace(",", "").replace("$", "").strip())
    except ValueError:
        return None
    return amount if amount == amount and amount not in (float("inf"), float("-inf")) else None


# --------------------------------------------------------------------------
# Making amounts out of chips
# --------------------------------------------------------------------------


def _half_dollars(amount: float) -> Optional[int]:
    """`amount` in half dollars, if it's a whole number of them."""
    units = round(amount * 2)
    return units if abs(units - amount * 2) < 1e-6 else None


def high_stack(amount: float) -> Tuple[Stack, float]:
    """The fewest chips that make `amount` -- the biggest first, as a dealer
    pays and as 'buyin 500' hands them over -- and whatever's left that no
    chip can make (the 50 cents of $1.50, say; 0.0 when it all goes)."""
    stack = empty()
    cents = max(0, round(amount * 100))
    if cents % 100 >= 50 and cents >= 250:  # a half dollar goes on a $2.50 pink
        stack["pink"] = 1
        cents -= 250
    whole = cents // 100
    for chip in reversed(_STANDARD):
        n = int(whole // chip.value)
        if n:
            stack[chip.key] += n
            whole -= int(n * chip.value)
    return stack, (cents % 100) / 100


def take(have: Dict[str, int], amount: float) -> Optional[Stack]:
    """The chips in `have` that make `amount` exactly, using the biggest chips
    it can -- or None if no combination of them does.

    Every chip from the $2.50 pink up is a whole number of the one below it
    (in half dollars: 5, 10, 50, 200, ...), so from the pink up, taking as
    many of each chip as fit, biggest first, always finds a combination if
    there is one. Only the $1 blue breaks that chain, so each possible number
    of blues is tried in turn -- the fewest first -- with the rest made that way.
    """
    units = _half_dollars(amount)
    if units is None or units < 0:
        return None
    if units == 0:
        return {}
    blues = max(0, int(have.get("blue", 0)))
    chain = [c for c in reversed(CHIPS) if c.key != "blue"]
    # every chip in the chain is a multiple of 5 half dollars, so the blues
    # must leave a multiple of 5: 2b = units (mod 5), i.e. b = 3 * units (mod 5)
    for b in range((3 * units) % 5, min(blues, units // 2) + 1, 5):
        rest = units - 2 * b
        picked: Stack = {}
        for chip in chain:
            size = round(chip.value * 2)
            n = min(max(0, int(have.get(chip.key, 0))), rest // size)
            if n:
                picked[chip.key] = n
                rest -= n * size
        if rest == 0:
            if b:
                picked["blue"] = b
            return picked
    return None


def take_each(have: Dict[str, int], amounts: List[float]) -> Optional[List[Stack]]:
    """Chips for several bets at once, each its own exact stack (the biggest
    bet's first) -- or None if they can't all be made from `have`."""
    left = normalized(have)
    out: List[Optional[Stack]] = [None] * len(amounts)
    for i in sorted(range(len(amounts)), key=lambda j: -amounts[j]):
        if amounts[i] <= 0:
            out[i] = {}
            continue
        picked = take(left, amounts[i])
        if picked is None:
            return None
        left = subtract(left, picked)
        out[i] = picked
    return [s or {} for s in out]


def suggested_stack(amount: float, table_min: float = 0.0, table_max: Optional[float] = None) -> Stack:
    """A cashier's mix for a buy-in of `amount`: chips to play with, not just
    the fewest. The biggest chip is the largest that's no more than a
    quarter of the buy-in (and no bigger than the table's maximum bet); the
    mix runs down from it through up to four denominations, no lower than
    the chip a minimum bet is made of -- 40/30/20/10% of the buy-in -- and
    anything left over goes in the smallest chips that make it. So $100 at
    a $5 table is 2 green and 10 red; $1,000 is 5 black, 12 green and 40 red."""
    if amount <= 0:
        return empty()
    floor_bet = max(table_min, 5.0)
    unit = max((c for c in _STANDARD if c.value <= floor_bet), key=lambda c: c.value)
    usable = [c for c in _STANDARD if c.value >= unit.value and (table_max is None or c.value <= max(table_max, unit.value))]
    fits = [c for c in usable if c.value * 4 <= amount]
    if not fits:
        stack, _ = high_stack(amount)
        return stack
    top = max(fits, key=lambda c: c.value)
    tiers = [c for c in reversed(usable) if c.value <= top.value][:4]
    weights = {1: (1.0,), 2: (0.6, 0.4), 3: (0.5, 0.3, 0.2), 4: (0.4, 0.3, 0.2, 0.1)}[len(tiers)]
    stack = empty()
    left = amount
    for chip, share in zip(tiers[:-1], weights[:-1]):
        n = int(min(amount * share, left) // chip.value)
        stack[chip.key] += n
        left -= n * chip.value
    last = tiers[-1]
    n = int(left // last.value)
    stack[last.key] += n
    left -= n * last.value
    rest, _ = high_stack(left)
    return add(stack, rest)


def color_up(have: Dict[str, int], give: Dict[str, int], target: str, target_count: Optional[int]) -> Stack:
    """Exchange the chips in `give` for higher-value `target` chips; returns
    the new stack. Raises ChipError when the player doesn't have them, a
    chip given isn't worth less than the target, or they don't add up to a
    whole number of target chips."""
    want = BY_KEY[target]
    for key, n in give.items():
        if n and BY_KEY[key].value >= want.value:
            raise ChipError(f"colorup trades smaller chips for bigger ones -- {key} isn't smaller than {target}.")
        if n > have.get(key, 0):
            raise ChipError(f"You have {have.get(key, 0)} {key} -- not {n}.")
    worth = value(give)
    if worth <= 0:
        raise ChipError("Name the chips to color up, e.g. colorup black5 purple.")
    exact = worth / want.value
    if abs(exact - round(exact)) > 1e-9 or round(exact) < 1:
        raise ChipError(f"{describe(give)} is {money(worth)} -- not a whole number of {target} ({want.label}) chips.")
    n = int(round(exact))
    if target_count is not None and target_count != n:
        raise ChipError(f"{describe(give)} is {money(worth)}: {n} {target}, not {target_count}.")
    return add(subtract(have, give), {target: n})


def makeable(amount: float) -> bool:
    """True if some pile of chips is worth exactly `amount`: whole dollars,
    or a half dollar from $3.50 up ($2.50 pink + $1 blues) -- never 50 cents
    or $1.50."""
    units = _half_dollars(amount)
    return units is not None and units >= 0 and units not in (1, 3)


def _cap_chips(size: Optional[float]) -> List[Chip]:
    """The standard chips no bigger than the biggest one in a bet of `size`
    (all of them when size is None) -- what a dealer pays that bet in."""
    if size is None:
        return list(_STANDARD)
    top = max((c.value for c in _STANDARD if c.value <= size + 1e-9), default=1.0)
    return [c for c in _STANDARD if c.value <= top]


class Rack:
    """The chips in front of a player at a table, and any loose change --
    the cents of a payout no chip makes (a 3:2 blackjack on a $1 bet pays
    $1.50: a blue and 50 cents). Change can't be bet; it's paid out with
    the chips when the player leaves, and whole dollars of it become blue
    chips as soon as there are any."""

    def __init__(self, stack: Optional[Dict[str, int]] = None, change: float = 0.0):
        self.chips: Stack = normalized(stack)
        self.change = round(max(change, 0.0), 2)
        self._settle_change()

    @property
    def value(self) -> float:
        return value(self.chips) + self.change

    @property
    def chip_value(self) -> float:
        return value(self.chips)

    def snapshot(self) -> Tuple[Stack, float]:
        return dict(self.chips), self.change

    def can_cover(self, amount: float) -> bool:
        """True if this rack's chips can make `amount` -- making change from a
        bigger chip if it has to (see take)."""
        return makeable(amount) and self.chip_value >= amount - 1e-9

    def take(self, amount: float) -> Optional[Tuple[str, Stack]]:
        """Take chips worth exactly `amount` off the rack (a wager). Exact
        chips are used if the rack has them; if not, the dealer makes change:
        the chips that fit go out, and the smallest chip bigger than what's
        still owed is broken -- the rest of its worth comes back in smaller
        chips. Returns what was broken, (chip, chips given back), or None.
        Raises ChipError if the chips can't cover it at all."""
        if amount <= 0:
            return None
        if not self.can_cover(amount):
            raise ChipError(f"Your chips ({money(self.chip_value)}) can't make {money(amount)}.")
        exact = take(self.chips, amount)
        if exact is not None:
            self.chips = subtract(self.chips, exact)
            return None
        owed = round(amount * 100)
        for chip in reversed(CHIPS):
            size = round(chip.value * 100)
            n = min(self.chips[chip.key], owed // size)
            self.chips[chip.key] -= n
            owed -= n * size
        broken = min((c for c in CHIPS if self.chips[c.key] and round(c.value * 100) > owed), key=lambda c: c.value)
        self.chips[broken.key] -= 1
        back, cents = high_stack((round(broken.value * 100) - owed) / 100)
        self.chips = add(self.chips, back)
        self.change = round(self.change + cents, 2)
        self._settle_change()
        return broken.key, {k: n for k, n in back.items() if n}

    def pay(self, amount: float, size: Optional[float] = None) -> None:
        """The dealer pays `amount` onto the rack, in chips no bigger than the
        bet it's for (`size`): a $10 bet's $20 comes back as four reds, not a
        green and a blue... A half dollar comes as a pink; cents no chip
        makes go to the change."""
        if amount <= 0:
            return
        cents = round(amount * 100)
        if cents % 100 >= 50 and cents >= 250 and (size is None or size >= 2.5):
            self.chips["pink"] += 1
            cents -= 250
        whole = cents // 100
        for chip in reversed(_cap_chips(size)):
            n = int(whole // chip.value)
            self.chips[chip.key] += n
            whole -= int(n * chip.value)
        self.change = round(self.change + (cents % 100) / 100, 2)
        self._settle_change()

    def add(self, stack: Dict[str, int]) -> None:
        self.chips = add(self.chips, stack)

    def color_up(self, give: Dict[str, int], target: str, target_count: Optional[int] = None) -> int:
        """Trade `give` for `target` chips (see color_up); returns how many."""
        before = self.chips[target]
        self.chips = color_up(self.chips, give, target, target_count)
        return self.chips[target] - before

    def _settle_change(self) -> None:
        if self.change >= 1.0 - 1e-9:
            dollars = int(self.change + 1e-9)
            self.chips["blue"] += dollars
            self.change = round(self.change - dollars, 2)
