"""The blackjack table's look, apart from the screen: the rules printed on the felt follow the rules the shoe in play
deals by (a change waits for the next shoe), a wager's chip color by its size, the shoe and discard-tray gauge (the
cut card coming up toward the front as the shoe is dealt), the shoe count the red/blue card backs alternate on, and
the dealers -- the rotation (a new one every session and six shoes, none twice in three), 'hire' and 'fire' -- and
the four spots: a bet takes one, side by side with the others, up to three.
(The table drawn in a terminal is in check_ui.py.)"""
import importlib

from _support import *  # noqa: F401,F403
import _support as S

check = S.Checker()

# =============================================================== the rules on the felt
s = S.make_session(decks=6)
check(ui.felt_rules(s) == "BLACKJACK PAYS 3 TO 2  ·  DEALER STANDS ON SOFT 17  ·  INSURANCE PAYS 2 TO 1",
      f"a 3:2, stand-on-soft-17 table: {ui.felt_rules(s)}")
commands.handle_command("bj65", s)
commands.handle_command("h17", s)
check("3 TO 2" in ui.felt_rules(s) and "STANDS" in ui.felt_rules(s),
      "changing the payout and soft 17 doesn't reprint the felt until the next shoe -- the rules in play haven't changed yet")
s.reset_shoe()
check(ui.felt_rules(s) == "BLACKJACK PAYS 6 TO 5  ·  DEALER HITS ON SOFT 17  ·  INSURANCE PAYS 2 TO 1",
      f"...and the next shoe's felt says so: {ui.felt_rules(s)}")

# =============================================================== the bars at the top
s = S.make_session(decks=6, table_min=25, table_max=5000)
for key in ("power_poker", "star21", "dealer_buster"):
    rule = getattr(s.rules, key)
    rule.enabled, rule.min_bet, rule.max_bet = True, 5, 100
check(ui.table_status_summary(s) == "TABLE: Min $25 – Max $5,000  •  All Side Bets are Min $5 – Max $100",
      f"the red bar: the table's limits, then the side bets' as one range when they share it: {ui.table_status_summary(s)}")
s.rules.dealer_buster.max_bet = 250
check(ui.table_status_summary(s).endswith("Power Poker Min $5 – Max $100  •  Star 21 Min $5 – Max $100  •  Dealer Buster Min $5 – Max $250"),
      "...bet by bet when they don't")
full = ui.table_status_summary(s)
short = ui.table_status_summary(s, len(full) - 1)
check(short == "TABLE: $25–$5,000  •  Power Poker $5–$100  •  Star 21 $5–$100  •  Dealer Buster $5–$250"
      and ui.table_status_summary(s, len(full)) == full,
      f"...and with too little room for the full wording, just the ranges: {short}")
s.rules.star21.enabled = s.rules.dealer_buster.enabled = False
check(ui.table_status_summary(s).endswith("Power Poker is Min $5 – Max $100"), "...just the ones in play")
s.rules.power_poker.enabled = False
check(ui.table_status_summary(s).endswith("No Side Bets"), "...or none")

# =============================================================== chip colors
chip_ui = importlib.import_module("casino.chip_ui")
chips_m = importlib.import_module("casino.chips")
expected = [
    (0.5, "blue"), (1, "blue"), (2, "blue"), (2.5, "pink"), (4.5, "pink"), (5, "red"), (24.5, "red"), (25, "green"),
    (99, "green"), (100, "black"), (499, "black"), (500, "purple"), (999, "purple"), (1000, "yellow"), (4999, "yellow"),
    (5000, "orange"), (24999.5, "orange"), (25000, "plaque"), (99999, "plaque"),
]
wrong = [(a, c) for a, c in expected if ui.chip_key(a) != c or ui.chip_pair(a) != chip_ui.CHIP_PAIR_BASE + chips_m.KEYS.index(c)]
check(not wrong and ui.chip_pair(0) is None and ui.chip_key(0) is None,
      f"a wager sits on the biggest chip it reaches, in the chip set's own colors (the chip chart's and the buy-in's): "
      f"blue $1, pink $2.50, red $5, green $25, black $100, purple $500, yellow $1,000, orange $5,000, plaque $25,000 {wrong}")

# =============================================================== the shoe and the tray
total, cut_left = 312, 78                                              # six decks, cut at 75%
stack, cut = ui.shoe_gauge(total, total, cut_left)
check(stack == ui.SHOE_W and cut == round(ui.SHOE_W * (total - cut_left) / total),
      f"a full shoe fills its box, the cut card three-quarters of the way back ({cut} of {ui.SHOE_W})")
stacks, cuts = [], []
for remaining in range(total, 0, -1):
    st, c = ui.shoe_gauge(total, remaining, cut_left)
    stacks.append(st)
    cuts.append(c)
ahead = [c for c in cuts if c is not None]
check(all(a >= b for a, b in zip(stacks, stacks[1:])) and min(stacks) >= 1,
      "as the shoe is dealt its stack only ever shrinks -- and shows while a card's left")
check(all(a >= b for a, b in zip(ahead, ahead[1:])) and cuts[total - cut_left] is None and all(c is None for c in cuts[total - cut_left:]),
      "...while the cut card comes up toward the front, gone once it's reached")
check(all(c is None or c < st for st, c in zip(stacks, cuts)), "...always inside the stack")
check(ui.shoe_gauge(total, 0, cut_left) == (0, None), "an empty shoe is empty")

# =============================================================== red and blue decks, shoe by shoe
s = S.make_session(decks=6)
first = s.shoe_number
s.reset_shoe()
s.reset_shoe()
check(first >= 1 and s.shoe_number == first + 2, f"the session counts its shoes ({first} -> {s.shoe_number}), which the card backs alternate on")

# =============================================================== the dealers
import random  # noqa: E402

from blackjack import dealers  # noqa: E402
from blackjack.rules import Rules  # noqa: E402

check(Rules().dealers == ["Aster", "Barret", "Dong", "Kayla", "Matt", "Oswego", "Raysha", "Steve", "Thi", "Xiang"],
      "the table starts with ten dealers: Aster, Barret, Dong, Kayla, Matt, Oswego, Raysha, Steve, Thi, Xiang")
dealers._rng.seed(10)  # the same rotation every run, so 'all ten over 50 shifts' can't miss one by chance
s = S.make_session(decks=6)
check(s.dealer in s.rules.dealers and s.rules.recent_dealers[-1:] == [s.dealer] and s.dealer_announced,
      f"a session opens with a dealer from the roster ({s.dealer}) -- no NEW DEALER flash, just there")
on_duty, changes = [s.dealer], []
for shoe in range(2, 6 * 50 + 2):
    s.reset_shoe()
    if not s.dealer_announced:
        changes.append(shoe)
        s.dealer_announced = True
    on_duty.append(s.dealer)
check(changes == list(range(7, 6 * 50 + 2, 6)), f"a new dealer takes over every six shoes: at shoes {changes[:4]}...")
shifts = on_duty[::6]
check(all(len({a, b, c}) == 3 for a, b, c in zip(shifts, shifts[1:], shifts[2:])) and set(shifts) == set(s.rules.dealers),
      f"...never one who dealt either of the last two shifts -- so no one twice in three -- and over 50 shifts, all ten: {shifts[:8]}...")
s.reset_shoe()
leaving = s.dealer
s.reset_session()
check(s.dealer != leaving and not s.dealer_announced, f"a new session brings a new dealer at once ({leaving} -> {s.dealer}), to be announced")
s.dealer_announced = True
for _ in range(5):
    s.reset_shoe()
check(s.dealer_announced, "...and the six shoes count from there")
saved = Rules.from_dict(s.rules.to_dict())
check(saved.dealers == s.rules.dealers and saved.recent_dealers == s.rules.recent_dealers,
      "the roster and the last two dealers are saved with the rules...")
nxt = S.make_session(decks=6)
nxt.rules = saved
nxt.reset_session()
check(nxt.dealer not in s.rules.recent_dealers, f"...so the next session's dealer isn't one who just dealt ({s.rules.recent_dealers} -> {nxt.dealer})")
check(Rules.from_dict({"dealers": "nobody", "recent_dealers": 7}).dealers == list(dealers.STARTING_DEALERS)
      and Rules.from_dict({"dealers": ["Kayla", "kayla", "x1", 5, "Bo"]}).dealers == ["Kayla", "Bo"],
      "a mangled roster in a save file is cleaned up, or the starting ten")
state = random.getstate()
for _ in range(20):
    s.rotate_dealer()
check(random.getstate() == state, "picking a dealer never moves the card shuffle along")
cycle = [dealers.next_dealer(["A", "B", "C"], recent) for recent in (["A", "B"], ["B", "C"], ["C", "A"])]
check(cycle == ["C", "A", "B"], f"with three dealers the rotation is forced: each sits out two shifts ({cycle})")
check(dealers.next_dealer(["A", "B"], ["A", "B"]) == "A" and dealers.next_dealer(["A"], ["A"]) == "A",
      "a roster too short for that (an edited save) still deals: just never the one on now, while there's a choice")

# hire and fire
s = S.make_session(decks=6)
hc = commands.handle_command
check(hc("hire mary jo", s) == "Hired Mary Jo: 11 dealers in the rotation." and hc("hire DeShawn", s).startswith("Hired DeShawn")
      and s.rules.dealers[-2:] == ["Mary Jo", "DeShawn"], "'hire' adds a dealer -- capitalized if typed all lower case, kept as typed otherwise")
check("already on the roster" in hc("hire MARY JO", s) and "12 characters at most" in hc("hire Bartholomewsen", s)
      and "isn't a name" in hc("hire R2D2", s) and hc("hire", s) == "Usage: hire NAME" and len(s.rules.dealers) == 12,
      "...but not twice, nor a name too long for the felt, nor one that isn't a name")
off_duty = next(n for n in s.rules.dealers if n != s.dealer)
check(hc(f"fire {off_duty.lower()}", s) == f"Fired {off_duty}: 11 dealers in the rotation." and off_duty not in s.rules.dealers
      and s.dealer_announced, "'fire' lets a dealer go (any capitalization)")
check(hc("fire Nobody", s).startswith("No dealer named 'Nobody'"), "...naming one who's on the roster")
dealing = s.dealer
check(hc(f"fire {dealing}", s, round_in_progress=True) == f"{dealing} is dealing this round -- finish it first."
      and s.dealer == dealing, "the dealer on duty can't be fired in the middle of a round...")
msg = hc(f"fire {dealing}", s)
check(msg == f"Fired {dealing}. {s.dealer} takes over the table." and s.dealer not in (dealing, None) and not s.dealer_announced,
      f"...but between rounds, the next dealer takes over at once, to be announced: {msg}")
while len(s.rules.dealers) > dealers.MIN_DEALERS:
    hc(f"fire {next(n for n in s.rules.dealers if n != s.dealer)}", s)
check("needs at least 3 dealers" in hc(f"fire {s.rules.dealers[0]}", s) and len(s.rules.dealers) == 3,
      "the rotation keeps at least three dealers")
check(hc("dealers", s).startswith(f"Dealers (3): {', '.join(s.rules.dealers)}.  Dealing: {s.dealer}."),
      f"'dealers' lists the roster and who's dealing: {hc('dealers', s)}")

# =============================================================== the spots: a bet takes one
s = S.make_session(decks=6)
s.rules.star21.enabled = True
check(engine.NUM_SPOTS == 4 and engine.SPOT_SCREEN_ORDER == [3, 2, 1, 0],
      "four spots, spot 0 (first base, the dealer's left) at the screen's right")
check(s.try_set_wager(0, 0) is None and s.wagers == [0.0] * 4, "an open table: every spot free")
r, err = engine.try_start_round(s)
check(r is None and err == "Put a bet on a spot to deal.", f"...with nothing bet, nothing's dealt: {err}")
check(not ui.ready_to_deal(s), "...and the dealer's banner doesn't offer to deal")
check(s.try_set_wager(3, 10) is None and s.rules.num_hands == 1, "any open spot can be the first -- even the far end")
check(s.try_set_wager(1, 10) == "Take a spot next to one you're playing: your spots sit side by side." and s.wagers[1] == 0,
      "a second spot that isn't next to it is refused")
check(s.try_set_wager(2, 10) is None and s.try_set_wager(1, 25) is None and s.rules.num_hands == 3,
      "spots next to the ones taken make more hands")
check(s.try_set_wager(0, 10) == "You can play up to 3 spots at once." and s.wagers[0] == 0, "...up to three")
check(s.try_set_wager(2, 0) == "Give up a spot at either end first: your spots sit side by side." and s.wagers[2] == 10,
      "the middle spot can't be given up while both ends are played")
check(s.try_set_wager(2, 15) is None and s.wagers[2] == 15, "...though its bet can change")
check(s.try_set_side_bet_wager(0, "star21", 5) == "Bet on the spot first: side bets ride along with a hand.",
      "a side bet needs its spot bet on")
check(s.try_set_side_bet_wager(3, "star21", 5) is None and s.try_set_wager(3, 0) is None
      and s.side_bet_wagers[3]["star21"] == 0 and s.rules.num_hands == 2,
      "an end spot given up takes its side bets with it")
check(s.try_set_wager(3, 10) is None and ui.ready_to_deal(s), "with spots bet on, the dealer's banner offers to deal")
r, err = engine.try_start_round(s)
check(r is not None and [spot.index for spot in r.spots] == [1, 2, 3] and r.spot_at(0) is None and r.spot_at(2) is r.spots[1],
      "a round deals the spots bet on, first base onward")
first = engine.initial_deal_sequence(r.play_order)[0]
check(r.spots[first].index == 1 and engine.SPOT_SCREEN_ORDER[1] > engine.SPOT_SCREEN_ORDER[3],
      "the first card goes to the dealer's leftmost hand -- the one furthest right on screen")
S.finish_round(r)
s1 = S.make_session(decks=1, hands=2)
check(s1.try_set_wager(2, 10) == "You can play up to 2 spots at once on a single deck.", "a single deck: two spots at most")
s1 = S.make_session(decks=6, hands=3)
commands.handle_command("decks 1", s1)
s1.reset_shoe()
check(s1.wagers == [10.0, 10.0, 0.0, 0.0] and s1.rules.num_hands == 2, "a single-deck shoe cut under three spots gives up the third")

# =============================================================== the dealer's bet: a tip that rides on the hand
s = S.make_session(decks=6, hands=1)
check(engine.DEALER_BET_MIN == 1 and s.dealer_bets == [0.0] * 4, "no spot starts with a dealer's bet")
check(s.try_set_dealer_bet(1, 5) == "Bet on the spot first: the dealer's bet rides along with a hand." and s.dealer_bets[1] == 0,
      "a dealer's bet needs its spot bet on")
check(s.try_set_dealer_bet(0, 0.5) == "Min Bet 1" and s.try_set_dealer_bet(0, -1) == "Wager cannot be negative.",
      "...a dollar at least")
check(s.try_set_dealer_bet(0, 10.5) == "The dealer's bet can't be more than the spot's own bet." and s.dealer_bets[0] == 0,
      "...and no more than the spot's own bet")
check(s.try_set_dealer_bet(0, 10) is None and s.try_set_wager(0, 6) is None and s.dealer_bets[0] == 6,
      "the spot's bet lowered under it brings the dealer's bet down with it")
check(s.try_set_wager(0, 0) is None and s.dealer_bets[0] == 0, "...and a spot given up takes it along")


def tipped(tokens, tip, policy=None, bankroll=1e12):
    """A round on one $10 spot with a `tip` dealer's bet, dealt `tokens`: (round, its spot, the bankroll's change)."""
    s = S.stacked(6, tokens, bankroll=bankroll)
    check(s.try_set_dealer_bet(0, tip) is None, f"a ${tip} dealer's bet on the $10 spot")
    before = s.bankroll
    r, err = engine.try_start_round(s)
    assert r is not None, err
    spot = r.spot_at(0)
    check(spot.dealer_bet == spot.hands[0].dealer_bet == tip and s.dealer_bets[0] == 0
          and (r.phase == engine.Phase.SETTLED or abs(s.bankroll - (before - 10 - tip)) < 1e-9),
          "dealing takes the dealer's bet from the Session Balance with the hand's, onto the hand -- and off the spot for the next round")
    S.finish_round(r, policy)
    return r, spot, s.bankroll - before


def doubling(r, sp, h, legal):
    return "double" if "double" in legal else "stand"


def splitting(r, sp, h, legal):
    return "split" if "split" in legal else "stand"


def tips(spot):
    return [(h.dealer_bet, h.dealer_bet_outcome, h.dealer_take) for h in spot.hands]


r, spot, change = tipped(["T♠", "9♦", "Q♣", "8♦"], 5)                    # 20 against 17
check(tips(spot) == [(5, "win", 10)] and abs(change - 5) < 1e-9,
      f"the hand wins: the dealer's bet wins even money with it and the dealer takes it all ($10), the player only the hand's (+$5 all told: {change})")
check(abs(ui._net_return(r) - change) < 1e-9, f"...the Net Return counts it ({ui._net_return(r)})")
r, spot, change = tipped(["A♠", "9♦", "K♣", "8♦"], 4)                    # a blackjack
check(tips(spot) == [(4, "win", 10)] and abs(change - 11) < 1e-9,
      f"a blackjack pays the dealer's bet 3:2 too: $4 brings the dealer $10 ({tips(spot)})")
r, spot, change = tipped(["5♠", "9♦", "6♣", "8♦", "T♥"], 5, doubling)   # doubled to 21
check(tips(spot) == [(10, "win", 20)] and spot.dealer_bets_total == 10 and abs(change - 10) < 1e-9 and abs(ui._net_return(r) - change) < 1e-9,
      f"a double doubles the dealer's bet with the hand's, and the dealer takes the $10 and its even money ({tips(spot)}, {change:+})")
r, spot, change = tipped(["5♠", "9♦", "6♣", "8♦", "T♥"], 5, doubling, bankroll=25)
check(spot.hands[0].doubled and tips(spot) == [(5, "win", 10)] and abs(change - 15) < 1e-9,
      f"...but short of the $15 that takes ($10 left), the double goes ahead on its own, the dealer's bet as it was ({tips(spot)}, {change:+})")
r, spot, change = tipped(["8♠", "9♦", "8♣", "8♦", "T♠", "T♥"], 5, splitting)   # 8s split into two 18s
check(len(spot.hands) == 2 and tips(spot) == [(5, "win", 10), (5, "win", 10)] and abs(change - 10) < 1e-9
      and abs(ui._net_return(r) - change) < 1e-9,
      f"a split gives the new hand a dealer's bet of its own, each going the way of its hand ({tips(spot)}, {change:+})")
r, spot, change = tipped(["8♠", "9♦", "8♣", "8♦", "T♠", "T♥"], 5, splitting, bankroll=25)
check(len(spot.hands) == 2 and tips(spot) == [(5, "win", 10), (0, None, 0)] and abs(change - 15) < 1e-9,
      f"...but short of the $15 that takes ($10 left), the split goes ahead without one ({tips(spot)}, {change:+})")
r, spot, change = tipped(["T♠", "9♦", "7♣", "8♦"], 5)                    # 17 against 17
check(tips(spot) == [(5, "push", 0)] and abs(change) < 1e-9 and abs(ui._net_return(r)) < 1e-9,
      f"a push hands the dealer's bet back with the hand's ({change})")
r, spot, change = tipped(["T♠", "9♦", "6♣", "8♦"], 5)                    # 16 against 17
check(tips(spot) == [(5, "loss", 0)] and abs(change + 15) < 1e-9,
      f"a loss leaves it with the house ({change})")

h = history.HistoryDB.open(Path(HOME) / "tips.db")
for tokens, tip, policy in ((["T♠", "9♦", "Q♣", "8♦"], 5, None), (["T♠", "9♦", "7♣", "8♦"], 3, None),
                            (["T♠", "9♦", "6♣", "8♦"], 2, None), (["8♠", "9♦", "8♣", "8♦", "T♠", "T♥"], 5, splitting)):
    s = S.stacked(6, tokens, history_db=h)
    s.try_set_dealer_bet(0, tip)
    r, _ = engine.try_start_round(s)
    S.finish_round(r, policy)
    h.record_round(s, r)
rows = [tuple(x) for x in h.conn.execute("select outcome, dealer_bet, dealer_bet_pl, dealer_take, main_pl, total_pl from hands order by hand_id")]
check(rows == [("win", 5, -5, 10, 10, 5), ("push", 3, 0, 0, 0, 0), ("loss", 2, -2, 0, -10, -12), ("win", 5, -5, 10, 10, 5), ("win", 5, -5, 10, 10, 5)],
      f"each hand records its own dealer's bet -- a split's each of them -- what it cost the player and what the dealer took, in its total: {rows}")
st = h.load_stats()
check(st.lifetime_dealer_bet_pl == -17 and st.session_dealer_bet_pl == -10                    # (the split was its own session)
      and abs(st.total_lifetime_pl() - (st.lifetime_main_pl + st.lifetime_sidebet_pl - 17)) < 1e-9
      and abs(st.session_pl() - (st.session_main_pl + st.session_sidebet_pl - 10)) < 1e-9,
      "...and the session and lifetime P/L count them")
life_rows, sess_rows = sum(ui.lifetime_stats_columns(st), []), sum(ui.session_stats_columns(st), [])
check(("Total Dealer Tips $", ui._signed_money(-17)) in life_rows and ("Dealer Tips $", ui._signed_money(-10)) in sess_rows
      and ("Aces / Tens Split", f"{st.aces_split} / {st.tens_split}") in sess_rows
      and all(len(col) <= ui.STATS_BLOCK_ROWS == 9 for col in ui.lifetime_stats_columns(st) + ui.session_stats_columns(st)),
      "the stats show them -- Dealer Tips in the Session Stats, Total Dealer Tips in the Lifetime -- so Main, Side Bet and Dealer "
      "Tips add up to the P/L, the tables no taller (Aces and Tens Split share a row)")
h.conn.close()

s = S.make_session(decks=6)
check(ui.limits_lines(s, 200) == [ui.table_status_summary(s)], f"the limits fit the top-left corner on one line: {ui.limits_lines(s, 200)}")
s.rules.star21.enabled, s.rules.star21.min_bet, s.rules.star21.max_bet = True, 5, 100
whole = ui.table_status_summary(s)
short = ui.table_status_summary(s, len(whole) - 1)
narrow = ui.limits_lines(s, len(short) - 1)
check(ui.limits_lines(s, len(whole)) == [whole] and ui.limits_lines(s, len(short)) == [short],
      "...in the fullest wording that fits")
check(len(narrow) == 2 and narrow[0].startswith("TABLE: Min") and narrow[1].startswith("Star 21")
      and all(len(t) <= len(short) - 1 for t in narrow),
      f"...or, short of room for that, the table's on one line and the side bets' on the next: {narrow}")

# =============================================================== the dealer's peek
check(ui.peek_cells(75) == (35, "▒▒▓▒▒") and ui.peek_cells(76) == (35, "▒▒▓▓▒▒"),
      "the peek: five cells on an odd-width border, six on an even one, the middle one or two darker -- dead center either way")

check.finish("check_table")
