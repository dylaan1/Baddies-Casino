"""The real game, in a pseudo-terminal: deck-size rules and their messages, no hand lock, a genuine mid-hand
reshuffle on screen, the data written when the game is quit or killed, and the casino floor (python3 -m casino)
-- its menus by keyboard and mouse, the bank options, and blackjack launched from it -- and both games started
from another folder through the shell aliases' launchers (bin/casino, bin/blackjack), the buy-in window every
game opens with and the chips it seats the player with, the table's look (rail, title, balances, chip chart,
felt, cards, spots, buttons, shoe and tray), and the smallest window it fits in. Needs `pyte`
(pip install pyte); skipped without it. Takes a few minutes -- it types at human speed so the curses screen
keeps up."""
import importlib.util
import json
import os
import re
import signal
import sqlite3
import sys
import tempfile
import time

missing = [m for m in ("pty", "pyte") if importlib.util.find_spec(m) is None]   # pty is Unix-only; pyte is a pip package
if missing:
    print(f"check_ui: SKIPPED ({missing[0]} not available -- pip install pyte)")
    sys.exit(0)

from ui_support import FORCED_LAUNCHER, LEFT, REPO, RIGHT, SEEDED_LAUNCHER, Game

sys.path.insert(0, str(REPO))
from blackjack import ui as bj_ui  # noqa: E402
from blackjack.dealers import STARTING_DEALERS  # noqa: E402
from casino import chip_ui  # noqa: E402
from casino import chips as chips_m  # noqa: E402

fails = []


def check(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


def db(home):
    c = sqlite3.connect(os.path.join(home, ".cs-blackjack", "blackjack.db"))
    c.row_factory = sqlite3.Row
    return c


def bank_file(home):
    with open(os.path.join(home, ".baddies-casino", "bank.json")) as fh:
        return json.load(fh)


def quit_game(g):
    g.send("\x1b", 1.3)
    g.command("quit", 1.5)
    return g.wait_exit()


def table_rules(g):
    """(decks, penetration) as the Game Rules window lists them -- the rules bar that used to show them is gone.
    Opens it with 'gamerules', closes it with Esc."""
    g.command("gamerules", 1.0)
    text = g.text()
    decks, pen = re.search(r"Decks:\s+(\d+)", text), re.search(r"Penetration:\s+(\d+%)", text)
    g.send("\x1b", 0.5)
    return (int(decks.group(1)) if decks else None, pen.group(1) if pen else None)


def click(g, y, x):
    """A left click at a screen cell: an X10 mouse report (the encoding this terminal type's ncurses reads),
    press then release."""
    g.send(b"\x1b[M" + bytes([32, 33 + x, 33 + y]), 0.15)
    g.send(b"\x1b[M" + bytes([35, 33 + x, 33 + y]), 0.6)


def find(g, text):
    for y, line in enumerate(g.text().splitlines()):
        if text in line:
            return y, line.index(text)
    return None


# =============================================================== A. deck-size rules through the UI
home = tempfile.mkdtemp(prefix="csbj-ui-")
g = Game(home)
check(g.sit_down(bet=None), "the game opens on the buy-in window; Enter, Enter takes its default and sits down at the table")
check(g.wager_row() == ("0", "0", "0", "0") and bj_ui.DEAL_BANNER not in g.text() and g.line_with("Bet on any open spot to play") is not None,
      f"...an open table: four spots, none bet on, nothing to deal, a hint saying how to take one ({g.wager_row()})")
g.send("\r", 1.0)
check(g.line_with("Put a bet on a spot to deal.") is not None, "RETURN with nothing bet says so instead of dealing")
g.send("10", 0.4)
g.send("\r", 0.8)
check(g.wager_row() == ("0", "10", "0", "0") and bj_ui.DEAL_BANNER in g.text() and "[RETURN] to Deal" in g.text(),
      f"a bet takes the spot the cursor's on, and the dealer's banner offers to deal ({g.wager_row()})")
check(table_rules(g) == (6, "75%"), "starts as the default 6-deck, 75% game")

g.command("decks 1")
msg = g.line_with("single-deck limits")
check(msg is not None and "24 cards" in msg and "at most 2 spots" in msg, f"'decks 1' explains the limits: {msg[:120] if msg else None}")
g.command("newshoe", 0.5)
g.send("\r", 3.0)
check(table_rules(g) == (1, "54%"), "single-deck: Game Rules shows the real cut depth, 54%")
g.command("hands 3")
check(g.line_with("no 'hands' command") is not None, "there's no 'hands' command any more -- it says to bet on the spots instead")

# a bet on the spot beside it -> 2 spots; play a round; then back to 1 spot mid-shoe, and 2 again
g.send("\x1b", 1.3)
g.send(LEFT, 0.4); g.send("10", 0.4); g.send("\r", 0.8)
check(g.wager_row() == ("10", "10", "0", "0"), f"a bet on the open spot beside it takes that one too: {g.wager_row()}")
g.send("\r", 4.0)
g.to_idle()
g.send("\x1b", 1.3)
g.send("0", 0.4); g.send("\r", 0.8)                     # (the cursor is still on that spot)
check(g.wager_row() == ("0", "10", "0", "0") and g.line_with("locked") is None,
      f"AFTER a round on this shoe, giving the spot up again is accepted (there is no lock): {g.wager_row()}")
g.send("\r", 4.0)
g.to_idle()
g.send("\x1b", 1.3)
g.send("10", 0.4); g.send("\r", 0.8)
check(g.wager_row() == ("10", "10", "0", "0"), "...and back to 2 spots, mid-shoe")
g.send("\r", 4.0)
g.to_idle()
g.send("\x1b", 1.3)
g.send(RIGHT, 0.4); g.send(RIGHT, 0.4); g.send("10", 0.4); g.send("\r", 0.8)
check(g.line_with("You can play up to 2 spots at once on a single deck.") is not None and g.wager_row() == ("10", "10", "0", "0"),
      "...but a third spot is refused on a single deck")
g.send(LEFT, 0.4); g.send(LEFT, 0.4); g.send("0", 0.4); g.send("\r", 0.8)
check(g.wager_row() == ("0", "10", "0", "0"), f"back to one spot: {g.wager_row()}")

g.command("gamerules", 1.0)
scr = g.text()
check("SINGLE-DECK LIMITS" in scr and "at least 24 cards left" in scr and "RUNNING OUT OF CARDS" in scr
      and "locked at" not in scr and "until the next shuffle" not in scr and "up to 2, side by side" in scr,
      "gamerules: shows the 24-card minimum and the failsafe note, and no hand-lock text (only the side-bet deck locks remain)")
rule_rows = [l for l in g.screen.display if "SINGLE-DECK LIMITS" in l or "Decks:" in l]
box = [y for y, l in enumerate(g.screen.display) if "GAME RULES -- Classic Blackjack" in l]
walls = [[x for x, ch in enumerate(l) if ch == "║" and 0 < x < g.cols - 1] for l in rule_rows]
check(box and rule_rows and all(len(w) == 2 and w == walls[0] and w[1] - w[0] < g.cols - 40 for w in walls),
      f"...in a bordered window sized to what's in it, not the whole screen (walls at {walls[:1]})")
g.send(" ", 0.4)
click(g, g.screen.display.index(rule_rows[0]) if rule_rows else 5, 60)
check("SINGLE-DECK LIMITS" in g.text(), "Space, or a click inside it, leaves Game Rules open")
g.send("\x1b", 0.8)
check("SINGLE-DECK LIMITS" not in g.text(), "...Esc closes it")

g.command("decks 2", 0.5)
g.command("newshoe", 0.5)
g.send("\r", 3.0)
check(table_rules(g) == (2, "75%"), "two decks at the default deckpen: 75%")
g.command("deckpen 0.95")
msg = g.line_with("Deck penetration set")
check(msg is not None and "capped at 0.80" in msg, f"'deckpen 0.95' on two decks: {msg}")
g.command("newshoe", 0.5)
g.send("\r", 3.0)
check(table_rules(g) == (2, "80%"), "...and Game Rules shows the 80% cap")

# three or more decks: the floor scales with the hands in play
g.command("decks 6", 0.5)
g.command("newshoe", 0.5)
g.send("\r", 3.0)
g.command("deckpen 0.99")
msg = g.line_with("Deck penetration set")
check(msg is not None and "fewer than 28 cards" in msg, f"'deckpen 0.99' on six decks with 1 hand names the 28-card floor: {msg}")
g.send("\x1b", 1.3)
g.send(LEFT, 0.4); g.send("10", 0.4); g.send("\r", 0.8)
g.command("deckpen 0.99")
msg = g.line_with("Deck penetration set")
check(msg is not None and "fewer than 40 cards" in msg, f"...and with 2 spots bet on, 40: {msg}")
g.command("newshoe", 0.5)
g.send("\r", 3.0)
check(table_rules(g) == (6, "87%"), "Game Rules shows the depth that actually applies at 2 hands (1 - 40/312 = 87%)")
g.command("gamerules", 1.0)
scr = g.text()
check("MINIMUM CARDS" in scr and "28 / 40 / 52 for 1 / 2 / 3 hands" in scr and "RUNNING OUT OF CARDS" in scr, "gamerules: shows the per-hand floors (28 / 40 / 52) and the failsafe note")
g.send("\x1b", 0.8)

check(b"\x1b]4;239;rgb:00/4" in g.raw, "the table's dark-green highlight is a palette color redefined for the game (slot 239)")
check(quit_game(g), "clean exit")
check(g.raw.rfind(b"\x1b]4;239;rgb:4e/4e/4e\x1b\\") > g.raw.rfind(b"\x1b]4;239;rgb:00/4"), "...and put back as it was on the way out")
c = db(home)
check(c.execute("pragma integrity_check").fetchone()[0] == "ok" and c.execute("pragma user_version").fetchone()[0] == 7, "database intact, schema v7")
rows = c.execute("select card_order, retired_at from shoes").fetchall()
check(all("|" in r[0] and r[1] for r in rows), f"every shoe retired with its '|' marker ({len(rows)} shoes)")
check(c.execute("select count(*) from hands").fetchone()[0] >= 3 and c.execute("select count(*) from hands where reshuffled_mid_round=1").fetchone()[0] == 0,
      "rounds were logged, none flagged as reshuffled (nothing ran out)")
spots = [r[0] for r in c.execute("select count(distinct spot_number) from hands group by round_id")]
numbers = {r[0] for r in c.execute("select distinct spot_number from hands")}
check(1 in spots and 2 in spots and numbers == {3, 4},
      f"the rounds alternated between 1 and 2 spots on the same single-deck shoe ({sorted(set(spots))}), "
      f"numbered from first base -- the spots played were the 3rd and 4th ({sorted(numbers)})")
c.close()

# =============================================================== B. a real mid-hand reshuffle on screen
home = tempfile.mkdtemp(prefix="csbj-ui-rs-")
g = Game(home, cmd=[sys.executable, str(FORCED_LAUNCHER)])
check(g.sit_down() and g.alive(), "launched with a five-card first shoe")
g.send("\r", 4.0)                                  # deal 2♣ / 9♦ / 3♣ / 8♦
check("SPACE Hit" in g.text(), "the round is in the player's turn")
g.send(" ", 1.5)                                   # hit: takes the spare 4♥ (player 9); the shoe is now empty
check("mid-hand" not in g.text(), "after the first hit the shoe is empty but nothing has happened yet")
os.write(g.fd, b" ")                               # hit again: needs a card that isn't there
seen = None
t_end = time.time() + 8
while time.time() < t_end and seen is None:
    g.pump(0.25)
    seen = g.line_with("mid-hand")
check(seen is not None and "reshuffled" in seen, f"the player is told what happened: {seen}")
check(b"Traceback" not in g.raw and g.alive(), "no crash: the game is still running")
g.send("\r", 3.0)                                  # stand
g.to_idle()
check("[RETURN] to Deal" in g.text(), "the round finished normally and the game is back at the betting screen")
check(quit_game(g), "clean exit")
c = db(home)
flagged = c.execute("select count(*), min(shoe_id) from hands where reshuffled_mid_round=1").fetchone()
mid = c.execute("select shoe_id, cut_reason from shoes where cut_reason='mid_round'").fetchall()
check(flagged[0] >= 1 and len(mid) == 1, f"the database flagged the round ({flagged[0]} hand row(s)) and opened one mid_round shoe (id {mid[0][0] if mid else None})")
check(mid and flagged[1] == mid[0][0] - 1, "...and that round's rows point at the shoe it started on, not the new one")
old = c.execute("select card_order from shoes where shoe_id=?", (flagged[1],)).fetchone()[0]
check(old.endswith("|"), "the exhausted shoe was closed off with its '|' marker and an empty never-dealt tail")
check(c.execute("select count(*) from shoes where retired_at is null").fetchone()[0] == 0, "every shoe is retired after quit")
c.close()

# =============================================================== C. what survives being closed or killed
for label, sig in (("SIGTERM (kill)", signal.SIGTERM), ("SIGHUP (terminal window closed)", signal.SIGHUP)):
    home = tempfile.mkdtemp(prefix="csbj-ui-sig-")
    g = Game(home)
    g.sit_down()
    g.send("\r", 4.0)
    g.to_idle()
    g.send("\r", 4.0)                                   # a second round, so cards have been dealt
    g.kill(sig)
    check(g.wait_exit(10), f"{label}: the game exits")
    c = db(home)
    shoe = c.execute("select * from shoes order by shoe_id desc limit 1").fetchone()
    dealt, bar, tail = shoe["card_order"].partition("|")
    check(bool(bar) and len(dealt) == 2 * shoe["cards_dealt"] and len(tail) > 0 and shoe["retired_at"] is not None,
          f"{label}: the shoe is retired with its dealt cards, '|', and the never-dealt tail ({len(dealt) // 2} + {len(tail) // 2} cards)")
    check(len(dealt + tail) == 2 * 312, f"{label}: dealt + never-dealt account for all 312 cards")
    check(c.execute("select count(*) from sessions where ended_at is null").fetchone()[0] == 0, f"{label}: the session was closed")
    check(c.execute("select count(*) from hands").fetchone()[0] >= 1, f"{label}: the rounds played were kept")
    table_pl = c.execute("select sum(total_pl) from hands").fetchone()[0]
    check(abs(bank_file(home)["balance"] - (10_000 + table_pl)) < 1e-6, f"{label}: the casino bank was told about every round ({table_pl:+.2f})")
    bank = bank_file(home)
    cashed = c.execute("select buy_in, cash_out from sessions").fetchone()
    check(not bank["seats"] and bank["transactions"][-1]["kind"] == "cashout" and abs(bank["bankroll"] - bank["balance"]) < 1e-6
          and cashed["buy_in"] == 1_000 and abs(cashed["cash_out"] - (1_000 + table_pl)) < 1e-6,
          f"{label}: the Session Balance went back into the Total Bankroll, and the session logged its buy-in and cash-out")
    c.close()

# =============================================================== D. --db starts from a clean slate
home = tempfile.mkdtemp(prefix="csbj-ui-db-")
fresh = os.path.join(home, "practice.db")
g = Game(home, args=("--db", fresh))
g.sit_down()
g.send("\r", 4.0)
g.to_idle()
check(quit_game(g), "--db: clean exit")
check(os.path.exists(fresh) and not os.path.exists(os.path.join(home, ".cs-blackjack", "blackjack.db")), "--db FILE: history goes to that file, and the default database was not created")
c = sqlite3.connect(fresh)
check(c.execute("select count(*) from hands").fetchone()[0] >= 1, "...and it holds the rounds played")
c.close()

# =============================================================== E. the casino floor
DOWN = "\x1bOB"


def lit(g):
    """The highlighted menu line, box characters and the marquee's edge columns left out."""
    for line in g.screen.display:
        if "▶" in line[1:-1]:
            return re.sub(r"[│┌┐└┘─]", "", line[1:-1]).strip()
    return ""
BULB = {"00ff00": "G", "ff0000": "R"}


def edge(g, cells):
    """The marquee along `cells`, as G / R / . -- None if the snapshot was taken mid-redraw (spacing or colors off)."""
    run = "".join(BULB.get(g.screen.buffer[y][x].fg, "?") if g.screen.buffer[y][x].data == "█" else "." for y, x in cells)
    lit = [i for i, ch in enumerate(run) if ch != "."]
    ok = "?" not in run and all(b - a == 3 for a, b in zip(lit, lit[1:])) and all(run[a] != run[b] for a, b in zip(lit, lit[1:]))
    return run if ok and len(lit) > 4 else None


def steady(g, cells):
    """A snapshot of the marquee along `cells` that isn't caught mid-redraw (a few tries)."""
    for _ in range(10):
        run = edge(g, cells)
        if run:
            return run
        g.pump(0.05)
    return None


def moved(g, cells):
    """How many cells the lights along `cells` moved between two snapshots (forward along `cells`), or None."""
    for _ in range(8):
        before = edge(g, cells)
        g.pump(0.2)
        after = edge(g, cells)
        if before and after and before != after:
            for k in range(1, 6):
                if after[k:] == before[:-k]:
                    return k
    return None


home = tempfile.mkdtemp(prefix="csbj-ui-floor-")
g = Game(home, rows=60, cols=238, cmd=[sys.executable, "-m", "casino"])
g.pump(2.5)
screen = g.text()
lines = g.screen.display
check(screen.count("█") > 500 and "GAMES" in screen and "BANK" in screen and "Bankroll: $10,000.00" in screen,
      "the casino floor: the block-letter sign, the GAMES and BANK menus, and a new player's $10,000.00 bankroll")
check(lit(g).startswith("▶ Classic Blackjack") and "q Exit Casino" in screen and "Leave Casino" not in screen,
      "Classic Blackjack starts highlighted; the keys end 'q Exit Casino' (no separate Leave Casino tag)")
inner = lambda line: line[1:-1]
sign_x = inner(lines[2]).index("█") + 1
check(inner(lines[1]).strip() == "" and g.screen.buffer[2][sign_x].fg == "87ff00" and "▀" in lines[9] and inner(lines[10]).strip() == "",
      "inside the marquee, a blank row, then the sign (one line, 8 rows) in lime green")
check(sign_x >= 4 and max(i for i, ch in enumerate(lines[2]) if ch == "█" and 0 < i < 237) <= 238 - 5, "...with room on either side")
banner_y, banner_x = find(g, "Luxury Gaming & Amenities | Making Your Dreams Come True One Bet At A Time")
lime = [x for x in range(238) if g.screen.buffer[banner_y][x].bg == "87ff00"]
check(banner_y == 11 and inner(lines[banner_y - 1]).strip() == "" and lime and (lime[0], lime[-1]) == (63, 174)
      and g.screen.buffer[banner_y][banner_x].fg == "000000",
      f"a blank row, then the lime-green banner in black, 3 inches (63 columns) clear on either side: {lime[:1]}..{lime[-1:]}")
games_y, games_x = find(g, "┌─ GAMES")
bank_y, bank_x = find(g, "┌─ BANK")
data_y, data_x = find(g, "┌─ DATA")
right_edge = max(x for x, ch in enumerate(lines[games_y]) if ch == "┐")
check(games_y == bank_y == banner_y + 2 and games_x == 21 and right_edge == 238 - 21 - 1, "the menus run from 1 inch (21 columns) in from each side")
check("Transactions" in lines[bank_y + 4] and lines[bank_y + 5][bank_x] == "└" and data_y == bank_y + 7 and data_x == bank_x
      and "Historical Session Data" in lines[data_y + 1] and "P/L Charts" in lines[data_y + 2] and "P/L by Dealer" in lines[data_y + 3],
      "BANK ends right after Transactions; DATA starts below it: Historical Session Data, P/L Charts, P/L by Dealer")
games_bottom = next(y for y in range(games_y + 1, 60) if lines[y][games_x] == "└")
check(games_bottom == 50 and lines[50][data_x] == "└", "GAMES and DATA end level, where the bottom 15% begins")
check(not any(ch in line for line in lines[51:] for ch in "┌┐└┘│"), "the bottom 15% of the screen (the last 9 rows) holds no tables")
status = lines[51][:237].rstrip()
check(status[games_x + 1:].startswith("Bankroll: $10,000.00") and status.endswith("q Exit Casino") and len(status) - 1 == right_edge,
      "the line under the menus: the bankroll on the left, the keys on the right ending flush with the right-hand menus' border")
notice = inner(lines[58]).strip()
notice_x = lines[58].index("Intellectual")
purple = [x for x in range(1, 237) if g.screen.buffer[58][x].bg == "8700af"]
check(notice.startswith("Intellectual Property of Dylan Behseresht, 2026.") and notice.endswith("expressly prohibited.")
      and purple and purple[0] == notice_x - 1 and purple[-1] == notice_x + len(notice),
      "the notice sits on the row above the marquee, on a purple strip the length of its text")
check(set(inner(lines[59])) <= {" ", "█"} and set(inner(lines[0])) <= {" ", "█"}, "the top and bottom rows hold nothing but the marquee")
top_row = [(0, x) for x in range(1, 237)]
left_column = [(y, 0) for y in range(58, 0, -1)]                       # read bottom to top
right_column = [(y, 237) for y in range(1, 59)]                        # read top to bottom
check(steady(g, top_row) is not None and steady(g, left_column) is not None,
      "the marquee lights every third outer cell, alternating bright green and red")
k_top, k_right, k_left = moved(g, top_row), moved(g, right_column), moved(g, left_column)
check(k_top and k_right and k_left, f"...and they chase clockwise: right along the top, down the right, up the left ({k_top}, {k_right}, {k_left} cells)")

g.send("\r", 2.0)
popup = g.text()
title_at = find(g, "Classic Blackjack")
check("Enter a session buy-in amount:" in popup and "Bankroll: $10,000" in popup and "Cancel" in popup and "Play" in popup
      and title_at and g.screen.buffer[title_at[0]][title_at[1]].fg == "d7af00" and g.screen.buffer[title_at[0] - 1][title_at[1]].data == "═",
      "Enter on Classic Blackjack opens the buy-in window: the game's name in gold on its top line, the bankroll, Cancel and Play")
g.send("\x1b", 1.5)
check("Luxury Gaming & Amenities" in g.text() and not bank_file(home).get("seats") and len(bank_file(home)["transactions"]) == 1,
      "Esc (Cancel) goes back to the floor, nothing bought in")
g.send("\r", 2.0)
g.send("2500", 0.4)
mix = chips_m.suggested_stack(2_500, 0, 5_000)
shown = all(re.search(rf"{k.title()}\s+\$[\d,.]+\s+{n:,}\s", g.line_with(f" {k.title()} ") or "") for k, n in mix.items() if n)
check("2,500" in (g.line_with("Enter a session buy-in amount:") or "") and shown,
      f"typing an amount suggests a chip mix for it ({chips_m.describe(mix)})")
g.send("\r", 0.4)
g.send("\r", 2.5)
check("Total Bankroll: $7,500" in g.text() and "Session Balance: $2,500" in g.text(),
      "Enter, Enter sits down with $2,500: the Total Bankroll and the Session Balance, top right")
g.send("10", 0.4)
g.send("\r", 0.8)
g.send("\r", 4.0)
g.to_idle()
g.send("\x1b", 1.3)
g.command("exit", 3.0)
c = db(home)
table_pl = c.execute("select sum(total_pl) from hands").fetchone()[0]
c.close()
bank = bank_file(home)
check("Back on the floor from Classic Blackjack." in g.text() and g.alive(), "'exit' in blackjack comes back to the floor")
check(abs(bank["game_winnings"].get("blackjack", 0.0) - table_pl) < 1e-6 and not bank["seats"] and f"Bankroll: ${bank['balance']:,.2f}" in g.text()
      and [t["kind"] for t in bank["transactions"]][-2:] == ["buyin", "cashout"],
      f"...where the chips have been cashed back in: the bankroll shows what was won or lost at the table ({table_pl:+.2f})")

g.send(RIGHT, 0.4)
check(lit(g).endswith("▶ Account Summary"), "Right moves the highlight into the BANK menu")
g.send("\r", 0.8)
check("ACCOUNT SUMMARY" in g.text() and g.line_with("Blackjack") is not None, "Account Summary opens, listing blackjack's winnings")
g.send("x", 0.6)
g.send(DOWN, 0.4)
g.send("\r", 0.6)
g.send("1,000", 0.4)
g.send("\r", 0.8)
check("Deposited $1,000.00" in g.text() and abs(bank_file(home)["deposited"] - 11_000) < 1e-9, "Deposit takes an amount and puts it in the bank")

at = find(g, "Withdraw")
click(g, *at)
check(lit(g).endswith("▶ Withdraw"), "a click highlights an option")
click(g, 1, 1)
check(lit(g) == "", "a click off the menus clears the highlight")
click(g, *at)
click(g, *at)
check("WITHDRAW" in g.text() and "Amount:" in g.text(), "a second click on the highlighted option picks it")
g.send("999999", 0.3)
g.send("\r", 0.6)
check(g.line_with("You can withdraw at most") is not None, "a withdrawal over the balance is refused, with the most you can take")
for _ in range(6):
    g.send("\x7f", 0.1)
g.send("400", 0.3)
g.send("\r", 0.8)
check("Withdrew $400.00" in g.text() and abs(bank_file(home)["withdrawn"] - 400) < 1e-9, "...and an amount within it comes out")

g.send(DOWN, 0.4)
g.send("\r", 0.8)
rows = g.text()
listing = rows[rows.index("TRANSACTIONS"):] if "TRANSACTIONS" in rows else ""
check(listing and listing.index("Withdrawal") < listing.index("Deposit") < listing.index("Opening"), "Transactions lists them, newest first")
g.send("q", 0.6)
check("TRANSACTIONS" not in g.text(), "q closes the list")

g.send(DOWN, 0.4)
check(lit(g).endswith("▶ Historical Session Data"), "Down from Transactions carries on into DATA")
g.send("\r", 0.8)
check("HISTORICAL SESSION DATA" in g.text() and g.line_with("▶ Classic Blackjack") is not None, "Historical Session Data asks which game, listing them")
g.send("\r", 1.2)
table = g.text()
check("CLASSIC BLACKJACK — HISTORICAL SESSION DATA" in table and "1 session" in table and g.line_with("Main P/L") is not None,
      "...then shows that game's sessions: the totals and the table")
header = g.line_with("W-L-P-X") or ""
check(all(h in header for h in ("Game", "W-L-P-X", "Buy-in", "Cash-out")) and g.line_with("$2,500.00") is not None,
      "...with the game played, the W-L-P-X scoreline, and the buy-in and cash-out")
g.send("\r", 0.8)
dealt_line = g.line_with("Dealt by")
dealt_by = dealt_line.split("Dealt by", 1)[1].split()[0].strip(",") if dealt_line else None
check(g.line_with("SESSION #") is not None and g.line_with("Max drawdown") is not None and g.line_with("Dealer busts") is not None
      and dealt_by in STARTING_DEALERS,
      f"Enter on a session opens its detail, with who dealt it ({dealt_by})")
g.send("\x1b", 0.6)
g.send("\x1b", 0.8)
check("Exit Casino" in g.text() and "SESSION" not in g.text(), "Esc closes the detail, then the table")
g.send(DOWN, 0.4)
g.send("\r", 0.8)
check("P/L CHARTS" in g.text(), "P/L Charts asks which game too")
g.send("\r", 1.5)
chart = g.text()
check("CLASSIC BLACKJACK — LIFETIME P/L" in chart and "round 1" in chart and "now " in chart
      and any(0x2800 < ord(ch) <= 0x28FF for ch in chart) and ("┈" in chart or abs(table_pl) < 1e-9),
      f"...then draws its P/L line, the $0 line (covered by the line itself if the round pushed: {table_pl:+.2f}), and the round axis")
g.send("\x1b", 0.8)
check("Exit Casino" in g.text(), "Esc goes back to the floor")
g.send(DOWN, 0.4)
g.send("\r", 0.8)
check("P/L BY DEALER" in g.text(), "P/L by Dealer asks which game too")
g.send("\r", 1.2)
board = g.text()
row = g.line_with(f"  {dealt_by}  ") if dealt_by else None
check("CLASSIC BLACKJACK — P/L BY DEALER" in board and "1 dealer" in board and g.line_with("Sessions") is not None
      and row is not None and row.count("$") == 5 and "Tips" in (g.line_with("Sessions") or ""),
      f"...then that game's results dealer by dealer, Tips among them ({row})")
g.send("\x1b", 0.8)
check("Exit Casino" in g.text(), "Esc goes back to the floor")
g.send(LEFT, 0.4)
g.send("\r", 1.0)
check(g.sit_down(), "back into Classic Blackjack")
g.command("quit", 3.0)
check(g.wait_exit() and os.WEXITSTATUS(g.exit_status) == 0, "'quit' in a game closes Baddie's Casino entirely, cleanly")

# =============================================================== F. 'exit' from blackjack started on its own
home = tempfile.mkdtemp(prefix="csbj-ui-exit-")
practice = os.path.join(home, "practice.db")
g = Game(home, rows=60, cols=238, args=("--db", practice))
g.sit_down()
g.send("\r", 4.0)
g.to_idle()
g.command("exit", 3.0)
check("Luxury Gaming & Amenities" in g.text() and g.alive(), "'exit' from blackjack started on its own (python3 -m blackjack) opens the casino floor")
g.send("\r", 1.0)
g.sit_down()
g.send("\r", 4.0)
g.to_idle()
g.command("exit", 3.0)
check("Back on the floor from Classic Blackjack." in g.text(), "...and blackjack picked there comes back to it on 'exit' too")
g.send("q", 1.0)
check(g.wait_exit() and os.WEXITSTATUS(g.exit_status) == 0, "q on the floor closes the casino")
c = sqlite3.connect(practice)
sessions = c.execute("select count(*) from sessions where ended_at is not null").fetchone()[0]
c.close()
check(sessions == 2 and not os.path.exists(os.path.join(home, ".cs-blackjack", "blackjack.db")),
      "both visits played on the --db file (2 closed sessions there), never the default database")

# =============================================================== G. the shell aliases' launchers, from another folder
home = tempfile.mkdtemp(prefix="csbj-ui-alias-")
here = tempfile.mkdtemp(prefix="csbj-ui-cwd-")
g = Game(home, rows=60, cols=238, cmd=[sys.executable, str(REPO / "bin" / "blackjack"), "--db", "practice.db"], cwd=here)
check(g.sit_down() and "Total Bankroll: $9,000" in g.text(), "`blackjack` (bin/blackjack) from another folder goes straight to the buy-in and the table")
g.send("\r", 4.0)
g.to_idle()
g.command("bank add 100", 1.0)
check(g.line_with("Total Bankroll +$100.00") is not None, "...where in-game commands work as usual")
g.command("exit", 3.0)
check("Luxury Gaming & Amenities" in g.text(), "...and 'exit' goes to the casino floor")
g.send("q", 1.0)
check(g.wait_exit() and os.WEXITSTATUS(g.exit_status) == 0, "...which q closes")
c = sqlite3.connect(os.path.join(here, "practice.db"))
hands, table_pl = c.execute("select count(*), coalesce(sum(total_pl), 0) from hands").fetchone()
ended = c.execute("select count(*) from sessions where ended_at is not null").fetchone()[0]
c.close()
check(hands >= 1 and ended == 1, "the session is logged as usual -- and the relative --db path meant the folder it was started in")
bank = bank_file(home)
check(abs(bank["game_winnings"].get("blackjack", 0.0) - table_pl) < 1e-6 and abs(bank["deposited"] - 10_100) < 1e-9,
      "the bank has the table's results as blackjack's winnings, and 'bank add 100' as a deposit")

g = Game(home, rows=60, cols=238, cmd=[sys.executable, str(REPO / "bin" / "casino")], cwd=here)
g.pump(2.5)
check("Luxury Gaming & Amenities" in g.text() and f"Bankroll: ${bank['balance']:,.2f}" in g.text(),
      "`casino` (bin/casino) from another folder opens the floor, on the same bank")
g.send("\r", 1.0)
check(g.sit_down(), "...where Classic Blackjack starts as usual")
g.command("quit", 3.0)
check(g.wait_exit() and os.WEXITSTATUS(g.exit_status) == 0, "...and 'quit' closes everything")

# =============================================================== H. the table: felt, crease, cards
FELT, WHITE, BLUE_BACK, RED_BACK = "005f00", "ffffff", "005faf", "af0000"


def cells(g):
    return [(y, x, g.screen.buffer[y][x]) for y in range(g.rows) for x in range(g.cols)]


home = tempfile.mkdtemp(prefix="csbj-ui-felt-")
g = Game(home, rows=60, cols=238, cmd=[sys.executable, str(SEEDED_LAUNCHER)])   # the same hands every run
g.sit_down()
GOLD = "d7af00"
HL = "4e4e4e"   # palette slot 239, as pyte knows it -- the game redefines it as a green darker than the felt
lines = g.screen.display
check(g.screen.buffer[0][0].data == "╔" and g.screen.buffer[0][0].fg == GOLD and g.screen.buffer[59][1].data == "═",
      "the window's border is a gold double-line rail")
title_x = lines[59].find(bj_ui.TITLE)
check(bj_ui.TITLE == "Baddie's Casino™ | Classic Blackjack" and title_x > 0 and abs(title_x - (238 - title_x - len(bj_ui.TITLE))) <= 1
      and g.screen.buffer[59][title_x].fg == GOLD and "Baddie's Casino™" not in "".join(lines[:59]),
      "the title sits centered in the bottom rail, in gold: Baddie's Casino™ | Classic Blackjack")
screen = g.text()
check(not any(t in screen for t in ("Cards Left", "DECK  •", "LATE SURRENDER  •  DAS"))
      and not any(g.screen.buffer[y][x].bg in ("blue", "red") for y in range(g.rows) for x in (1, 236)),
      "no blue or red bars: no rules summary, no Cards Left")
golds = [y for y in range(g.rows) if g.screen.buffer[y][0].data == "╠"]
felt_rows = [y for y in range(g.rows) if g.screen.buffer[y][1].bg == FELT and g.screen.buffer[y][1].data != "═"]   # (the rail sits on felt too)
check(felt_rows[:1] == [1] and golds == [felt_rows[-1] + 1] and lines[golds[0]][1:] == "═" * 236 + "╣",
      f"the felt runs from the top gold border down to the one gold line under the side bets ({felt_rows[:1]}..{felt_rows[-1:]}, {golds})")
check(golds and {g.screen.buffer[0][x].bg for x in range(238)} == {FELT} == {g.screen.buffer[golds[0]][x].bg for x in range(238)}
      and all(g.screen.buffer[y][x].bg == FELT for y in range(golds[0] + 1) for x in (0, 237))
      and g.screen.buffer[golds[0] + 1][0].bg != FELT,
      "the gold rail round the felt -- along the top, down the sides, and the gold line under it -- sits on the felt's green; below, on black")
below = [lines[y][1:237] for y in range(golds[0] + 1, g.rows - 1)] if golds else []
used = [x for row in below for x, ch in enumerate(row, 1) if ch != " "]
check(used and min(used) == 3 and max(used) >= 225 and not any(d in row for row in below for d in ("──", "- -", "╌", "┄")),
      f"below it the CLI and stats run out to the rail, no dashed line between (columns {min(used) if used else None}-{max(used) if used else None})")


def ends(y, text):
    x = lines[y].find(text)
    return x + len(text) - 1 if x >= 0 else None


top_end, session_end = ends(1, "Total Bankroll: $9,000"), ends(2, "Session Balance: $1,000")
label_x = lines[2].find("Session Balance:")
value = g.screen.buffer[2][session_end] if session_end else None
check(top_end and top_end == session_end and top_end >= 228 and g.screen.buffer[1][lines[1].find("Total Bankroll")].fg == GOLD
      and g.screen.buffer[1][top_end].fg == GOLD and g.screen.buffer[2][label_x].fg == "afaf5f"
      and value.fg in ("default", "white", "ffffff") and value.bold,
      "top right: the Total Bankroll in gold, the Session Balance under it (a dim yellow label, a white figure), right-aligned together")
chart_y = next((y for y in range(1, 12) if chips_m.CHIPS[-1].short in lines[y]), 0)
counts = lines[chart_y + 1][: top_end + 1].split()[-len(chips_m.CHIPS):] if top_end else []
expected = [f"{n:,}" if n else "·" for n in (chips_m.suggested_stack(1_000, 0, 5_000)[c.key] for c in chips_m.CHIPS)]
check(chart_y == 4 and ends(chart_y, chips_m.CHIPS[-1].short) == top_end and all(c.short in lines[chart_y] for c in chips_m.CHIPS) and counts == expected,
      f"under them, a row down, the chip chart: each chip's color and value, and how many the player holds ({' '.join(counts)})")
top = next(y for y in range(1, 30) if "▓" * 10 in lines[y][6:232])                # the crease's top border
sides = [x for x in range(6, 232) if g.screen.buffer[top + 1][x].data == "▓"]
box_left, box_right = (sides[0], sides[-1]) if sides else (0, 0)
peek_dx, peek = bj_ui.peek_cells(box_right - box_left + 1)
px = box_left + peek_dx
bottom = next(y for y in range(top + 2, 40) if "▓" * 10 in lines[y][6:232])          # ...and its bottom border
limits_y = next(y for y in range(g.rows) if "TABLE: Min" in lines[y])
limits_x = lines[limits_y].index("TABLE: Min")
limits = re.match(r"TABLE: .*?(?=\s{3}|$)", lines[limits_y][limits_x:]).group(0)
rack_x = lines[1].find("▄" * chip_ui.rack_width())
check(limits_y == 1 and limits_x == 7 and g.screen.buffer[limits_y][limits_x].fg == GOLD
      and limits_x + len(limits) < rack_x - 1 and "TABLE" not in "".join(lines[2:]),
      f"the limits, in gold, in the top-left corner, clear of the dealer's chip rack: '{limits}'")

spacers = [bj_ui.layout_spacers(bj_ui.MIN_LINES + k) for k in range(8)]
check([sum(sp.values()) for sp in spacers] == [0, 1, 2, 3, 4, 5, 6, 6] and spacers[6] == {"top": 1, "middle": 4, "bottom": 1}
      and bj_ui.MIN_LINES == 52,
      "the 6 freed rows open as the window allows: 1 above the crease, 4 between the dealer and the players, 1 above the side bets' results")
grid = cells(g)
frames = [c for _, _, c in grid if c.data in "▗▖▝▘" and c.fg == "8a8a8a"]
check(len(frames) == 8, f"the shoe and the tray sit in thin gray frames ({len(frames)} corners)")
felt_band = range(1, golds[0]) if golds else range(0)
beige = [c for _, _, c in grid if c.data in "░▒" and c.fg == "ffffd7"]
borders = [(y, x) for y, x, c in grid if y in felt_band and c.data in "╭╮╰╯()" and c.bg != "87d7ff"]   # (not the deal banner's)
check(len(beige) > 60 and all(c.bg in (FELT, "008700") for c in beige) and not borders,
      f"the betting spots are shaded patches of felt -- the main wager's beige -- with no borders ({len(beige)} cells, {borders[:3]})")
zeros = [(y, x) for y, x, c in grid if c.data == "▼"]
check(len(zeros) == 3 and len({y for y, _ in zeros}) == 1 and g.wager_row() == ("0", "10", "0", "0"),
      f"a $0 wager shows ▼ in its spot, not 0 ({zeros}, {g.wager_row()})")
spots = [["".join(g.screen.buffer[y][x].data for x in range(zx - 6, zx + 7)) for y in (zy - 1, zy, zy + 1)] for zy, zx in zeros]
check(spots and all(top == bottom == "▒" * 13 and mid[0] == mid[-1] == "▒" and mid[1:-1].strip("░") == " ▼ " for top, mid, bottom in spots),
      f"...in a rectangle: mid shade round the edge, light shade along the middle round the chip {spots[:1]}")
idle_rules_y = next(y for y, l in enumerate(g.screen.display) if "BLACKJACK PAYS" in l)
LOGO_CELLS = sum(row.count("█") for row in bj_ui.FELT_LOGO)


def felt_logo():
    """The logo's cells: the darker green, between the rules banner and the hands' totals over the wagers."""
    return [(y, x) for y in range(idle_rules_y + 1, zeros[0][0] - 3) for x in range(6, 232)
            if g.screen.buffer[y][x].bg == HL and g.screen.buffer[y][x].data == " "]


idle_logo = felt_logo()
logo_ys, logo_xs = sorted({y for y, _ in idle_logo}), sorted({x for _, x in idle_logo})
above, below_logo = (logo_ys[0] - idle_rules_y - 1, zeros[0][0] - 4 - logo_ys[-1]) if idle_logo else (0, 9)
check(len(idle_logo) == LOGO_CELLS and len(logo_ys) == len(bj_ui.FELT_LOGO) == 5 and len(logo_xs) and
      logo_xs[-1] - logo_xs[0] + 1 == len(bj_ui.FELT_LOGO[0]) == 82 and abs((logo_xs[0] + logo_xs[-1]) / 2 - (box_left + box_right) / 2) <= 1
      and abs(above - below_logo) <= 1,
      f"between the rules and the spots, the casino's BADDIE'S logo, 82x5, built like the title screen's -- in a green darker "
      f"than the felt, centered ({above} rows above it, {below_logo} below)")
box_tops = [x for x in range(6, 232) if g.screen.display[zeros[0][0] - 1].startswith("▒" * 13, x)
            and g.screen.display[zeros[0][0] - 1][x - 1] != "▒"]
dealer_spots = [(g.screen.display[zeros[0][0] - 2][x + 2:x + 11], {g.screen.buffer[zeros[0][0] - 2][x + k].bg for k in range(2, 11)},
                 g.screen.buffer[zeros[0][0] - 2][x + 1].bg, g.screen.buffer[zeros[0][0] - 2][x + 11].bg) for x in box_tops]
check(len(dealer_spots) == 4 and all(text == "  Dealer " and len(bgs) == 1 and bgs <= {GOLD, "af8700"} and left == right == FELT
                                     for text, bgs, left, right in dealer_spots)
      and [b for _, b, _, _ in dealer_spots] == [{"af8700"}, {GOLD}, {"af8700"}, {"af8700"}],
      f"over every wager, on the line above it, the dealer's bet: a little gold spot, 9 wide and centered, saying Dealer -- "
      f"a darker gold over the spots not bet on {dealer_spots}")
shoe_y = next(y for y, l in enumerate(g.screen.display) if "SHOE  312 cards · 6.0 decks" in l)
cut = [x for x in range(238) if g.screen.buffer[shoe_y + 2][x].bg == "ffd700"]
check("DISCARDS  0 cards · 0.0 decks" in g.screen.display[shoe_y] and len(cut) == 1,
      "a full shoe beside the dealer, its yellow cut card in place, and an empty discard tray")
tray_left = lines[shoe_y + 1].index("▗")
tray_right = lines[shoe_y + 1].index("▖", tray_left)
shoe_left = lines[shoe_y + 1].index("▗", tray_right)
shoe_right = lines[shoe_y + 1].index("▖", shoe_left)
orange = [x for x in range(238) if g.screen.buffer[chart_y][x].bg == "ff8700"]
blue = [x for x in range(rack_x + chip_ui.rack_width(), 238) if g.screen.buffer[chart_y][x].bg == "005fd7"]   # (past the rack's blues)
check(orange and shoe_right == orange[-1] and tray_left == 237 - shoe_right,
      f"the shoe's right edge lines up with the chip chart's $5K chip ({shoe_right}/{orange[-1:]}), the tray as far in from the "
      f"left rail ({tray_left})")
check(blue and box_right == blue[0] and shoe_left - box_right - 1 == box_left - tray_right - 1 > 0,
      f"...and the crease runs between them, its right edge under the left edge of the chart's $1 chip ({box_right}/{blue[:1]}), "
      f"as far from the tray as from the shoe ({box_left - tray_right - 1}, {shoe_left - box_right - 1})")
counts_y = next(y for y in range(g.rows) if "Running:" in lines[y])
counts_text = re.search(r"Running: \S+\s+True: \S+", lines[counts_y]).group(0)
counts_x = lines[counts_y].index("Running:")
check(lines[counts_y - 1][tray_left] == "▝" and abs((counts_x + len(counts_text) / 2) - (tray_left + (tray_right - tray_left + 1) / 2)) <= 1,
      f"the counts sit on the line under the discard tray, centered: '{counts_text}'")
col_w = (238 - 2 * bj_ui.MARGIN_COLS - 3) // 4
col1 = bj_ui.MARGIN_COLS + col_w + 1                                       # the second spot from the left
deal_at = find(g, bj_ui.DEAL_BANNER)
deal_fill = [x for x in range(238) if deal_at and g.screen.buffer[deal_at[0]][x].bg == "87d7ff"]
check(deal_at and deal_at[0] == bottom - 1 and deal_fill and len(deal_fill) == col_w and deal_fill == list(range(deal_fill[0], deal_fill[-1] + 1))
      and abs((deal_fill[0] + deal_fill[-1]) / 2 - (box_left + box_right) / 2) <= 1 and "Deal (Return)" not in g.text()
      and "[RETURN] to Deal" in g.text(),
      f"before the deal, the dealer's banner -- light blue, centered in the crease -- says {bj_ui.DEAL_BANNER!r} ({deal_at})")
click(g, deal_at[0], deal_fill[0] + 2) if deal_at else None
g.pump(4.5)
check(bj_ui.DEAL_BANNER not in g.text() and "SPACE Hit" in g.text(), "a click on it deals -- and it's gone, the round's moves on the table")
net_x = g.screen.display[limits_y + 1].find("Net Return: -$10.00")
check(net_x == limits_x and g.screen.buffer[limits_y + 1][net_x].fg == "afaf5f",
      "...the round's Net Return on the line under the limits, top left")
dealt_logo = felt_logo()
check(0 < len(dealt_logo) < LOGO_CELLS and set(dealt_logo) < set(idle_logo),
      f"...the cards dealt over the logo, covering it where they lie ({len(dealt_logo)} of its {LOGO_CELLS} cells showing)")
grid = cells(g)
chip_cells = [(y, x) for y, x, c in grid if c.bg == "d70000" and zeros and y == zeros[0][0]]   # on the wagers' row
chip = "".join(g.screen.buffer[y][x].data for y, x in chip_cells)
y0, x0 = chip_cells[0] if chip_cells else (0, 0)
around = (g.screen.buffer[y0][x0 - 1], g.screen.buffer[y0][x0 + len(chip)])
check(chip == " 10 " and all(c.data == "░" and c.fg == "ffffd7" for c in around),
      f"the $10 wager sits on a red chip, the spot's shading right up around it: '{chip}'")
swatch_x = g.screen.display[chart_y].find("$5 ", 150)                    # the chip chart, top right
check(swatch_x > 0 and g.screen.buffer[chart_y][swatch_x].bg == g.screen.buffer[y0][x0].bg == "d70000"
      and g.screen.buffer[chart_y][swatch_x].fg == g.screen.buffer[y0][x0].fg,
      "...the very red of the chip chart's $5 chip: a chip is one color everywhere")
felt_rows = [y for y in range(g.rows) if g.screen.buffer[y][1].bg == FELT and g.screen.buffer[y][1].data != "═"]
check(len(felt_rows) >= 25 and felt_rows == list(range(1, felt_rows[-1] + 1)),
      f"the table sits on dark-green felt, wall to wall: {len(felt_rows)} rows from {felt_rows[:1]}")
off_margin = [(y, x) for y in felt_rows for x in [*range(1, 6), *range(232, 237)]
              if (g.screen.buffer[y][x].data, g.screen.buffer[y][x].fg) != ("▓", "008700")]
check(not off_margin and not any(g.screen.buffer[y][x].data == "▓" for y in felt_rows for x in (6, 231)),
      f"the table's margins, out to the rail either side, are the crease's ▓ {off_margin[:3]}")
drawn = [(g.screen.buffer[top][x].data, g.screen.buffer[top][x].fg) for x in range(px, px + len(peek))]
check("".join(ch for ch, _ in drawn) == peek and set(drawn) == {("▒", "626262"), ("▓", "3a3a3a")}
      and px - box_left == box_right + 1 - (px + len(peek)) and len(peek) == (5 if (box_right - box_left + 1) % 2 else 6),
      f"the dealer's peek sits dead center on the crease's top border: {peek} in gray, darker in the middle")




def beside_peek(left):
    """The text on the crease's top border left (or right) of the peek -- the span of cells that aren't the border's
    ▓ -- and how far off the middle of that half of the border it sits."""
    lo, hi = (box_left + 1, px - 1) if left else (px + len(peek), box_right - 1)
    xs = [x for x in range(lo, hi + 1) if g.screen.buffer[top][x].data != "▓"]
    if not xs:
        return "", 99, []
    return g.screen.display[top][xs[0]:xs[-1] + 1].strip(" ▐▌"), abs((xs[0] + xs[-1]) / 2 - (lo + hi) / 2), xs


def dealer_plate():
    return beside_peek(True)[0]


name, off, xs = beside_peek(True)
plain = xs and not any(g.screen.buffer[top][x].bg == HL or g.screen.buffer[top][x].data in "▐▌" for x in xs) \
    and all(g.screen.buffer[top][x].bg == FELT for x in xs) and g.screen.buffer[top][xs[0] + 2].bold
check(name in STARTING_DEALERS and off <= 1 and plain and name not in "".join(lines[1:top]),
      f"on the crease's top border, left of the peek, the dealer's name in bold on the felt -- no plate: '{name}' ({off} off)")
total, off, _ = beside_peek(False)
shown = g.screen.display
check(re.fullmatch(r"\*\*\* .+ \*\*\*", total) is not None and off <= 1 and "***" not in "".join(shown[1:top] + shown[top + 1:top + 3]),
      f"...and right of the peek, the dealer's total: '{total}' ({off} off center)")
# The dealer's chip rack, on the felt over the crease.
RACK = {"border": "303030", "inside": "444444"}
tubes = [rack_x + 1 + t * (chip_ui.RACK_TUBE_W + 1) for t in range(len(chip_ui.RACK_TUBES))]
rack_rows = range(2, top - 1)
colors = {"blue": "005fd7", "pink": "ff87af", "red": "d70000", "green": "00af00", "black": "000000", "purple": "8700af",
          "yellow": "ffd700", "orange": "ff8700"}                         # each chip's own color, as on the chip chart
tube_colors = [[g.screen.buffer[y][x].bg for y in rack_rows] for x in tubes]
check(rack_x > 0 and abs(rack_x + chip_ui.rack_width() // 2 - (px + len(peek) // 2)) <= 0
      and lines[top - 1][rack_x:rack_x + chip_ui.rack_width()] == "▄" * chip_ui.rack_width()
      and len(rack_rows) == 3,
      f"over the crease, centered on the peek, the dealer's chip rack fills the felt from the rail down ({rack_x}, rows 1-{top - 1})")
half = ["blue", "pink", "red", "red", "green", "green", "black", "black", "purple", "yellow"]
check([col[0] for col in tube_colors] == [colors[k] for k in half + ["orange"] + half[::-1]]
      and all(len(set(col)) == 1 for col in tube_colors)
      and rack_x >= box_left and rack_x + chip_ui.rack_width() <= box_right + 1,
      "...its 21 tubes: the $5,000s in the middle, then $1,000s, $500s, two of $100s, two of $25s, two of reds, a pink and a "
      "blue out either side -- no wider than the dealer's box")
walls = {g.screen.buffer[y][rack_x + t * (chip_ui.RACK_TUBE_W + 1)].bg for y in rack_rows for t in range(len(tubes) + 1)}
empty = {g.screen.buffer[rack_rows[-1]][x].fg for x in tubes}
frame = {g.screen.buffer[1][x].fg for x in range(rack_x, rack_x + chip_ui.rack_width())}
peek_grays = {c for _, c in drawn}
check(walls == frame == {RACK["border"]} and empty == {RACK["inside"]} and not peek_grays & walls
      and all(int(RACK["border"][:2], 16) < int(gr[:2], 16) for gr in peek_grays) and int(RACK["border"], 16) < int(RACK["inside"], 16),
      f"...always full but for the bottom of each tube, in a gray frame darker than that empty gray and than the peek ({walls}, {empty})")
holes = [(y, x) for y in felt_rows for x in range(1, 237)
         if g.screen.buffer[y][x].bg == "default" and g.screen.buffer[y][x].data != " "]
check(not holes, f"nothing on the felt punches a hole in it (text keeps the felt behind it): {holes[:3]}")
crease = [c for _, _, c in grid if c.data == "▓"]
grain = [c for _, _, c in grid if c.data == "░" and c.fg == "008700"]
check(len(crease) > 60 and len(grain) > 300 and all(c.bg == FELT for c in crease + grain),
      "the dealer's crease: a ▓ border round a ░ grain, on the felt")
faces = [c for _, _, c in grid if c.bg == WHITE and c.data in "♠♣♥♦"]
check(faces and {c.fg for c in faces} <= {"000000", "d70000"},
      "cards have white faces, their suits in black or red")
SHADE = "303030"
rims = [c for _, _, c in grid if c.data in "▗▄▖▐▌▝▀▘" and c.fg == WHITE and c.bg == SHADE]
check(len(rims) > 30 and sum(c.data in "▗▖▝▘" for c in rims) >= 8,
      f"...squared off half a cell in, their dark shadow right up against the white ({len(rims)} edge cells)")
face_cells = {(y, x) for y, x, c in grid if c.bg == WHITE and c.fg in ("000000", "d70000")}
on_card = (WHITE, SHADE, BLUE_BACK, RED_BACK)
bare = [(y, x) for y, x in face_cells for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1))
        if g.screen.buffer[ny][nx].bg not in on_card]
check(face_cells and not bare, f"...so no white ever meets the felt: the shadow runs all round, and between fanned cards {bare[:3]}")
backs = {c.bg for _, _, c in grid if c.data == "╳"}
check(backs == {BLUE_BACK}, f"the dealer's hole card shows this shoe's back: a blue lattice ({backs})")
rules_y, rules_x = next((y, l.index("BLACKJACK PAYS")) for y, l in enumerate(g.screen.display) if "BLACKJACK PAYS" in l)
rules_hl = [x for x in range(238) if g.screen.buffer[rules_y][x].bg == HL]
check("BLACKJACK PAYS 3 TO 2  ·  DEALER STANDS ON SOFT 17  ·  INSURANCE PAYS 2 TO 1" in g.screen.display[rules_y]
      and g.screen.buffer[rules_y][rules_x].fg == "d78700" and g.screen.buffer[rules_y][rules_x].bg == HL
      and rules_hl and rules_hl[0] < rules_x and g.screen.display[rules_y][rules_hl[0] - 1] == "▐"
      and "─" not in g.screen.display[rules_y] and rules_y == bottom + 1 < zeros[0][0],
      "the rules, in ochre on a dark-green banner on the line under the dealer's box -- no gold line")
bright = sum(1 for _, _, c in grid if c.bg == "008700")
check(bright > 500, f"the spot being played sits on brighter felt ({bright} cells)")
hit, stand = find(g, "Hit (Space)"), find(g, "Stand (Return)")
small = [find(g, b) for b in ("Double (D)", "Split (P)", "Surrender (X)")]
sidebet_y = zeros[0][0] + 2                                                 # the side bets' row, right under the wager
check(hit and stand and hit[0] == stand[0] == sidebet_y + 2 and all(b and b[0] == hit[0] + 2 for b in small)
      and col1 <= hit[1] < stand[1] and stand[1] + len("Stand (Return)") <= col1 + col_w and "SPACE Hit" in g.text(),
      "the moves as buttons under the spot being played, a row clear of its side bets: Hit and Stand, then -- a row "
      "further down -- the smaller Double, Split and Surrender")
shown = g.screen.display
gaps = [shown[y][col1:col1 + col_w].strip() for y in (sidebet_y + 1, hit[0] + 1, hit[0] + 3)] if hit else ["?"]
check(gaps == ["", "", ""] and golds[0] - 2 > hit[0] + 3,
      f"...with felt between the rows -- no colored line under Hit and Stand -- and the felt's last two rows left for the side bets' results {gaps}")
click(g, stand[0], stand[1] + 3) if stand else None
g.pump(3.0)
check("Hit (Space)" not in g.text() and g.alive(),
      "a click on Stand stands -- the first click since the deal banner's, which mustn't be lost -- and with the hand over, the buttons go")
g.to_idle()
tray = re.search(r"DISCARDS  (\d+) cards", g.text())
check(tray and int(tray.group(1)) > 0, f"once the round's cleared away, its cards are in the discard tray ({tray.group(1) if tray else None})")
cli_y, cli_x = find(g, "> Enter command here") or (0, 0)
under = [x for x in range(238) if g.screen.buffer[cli_y][x].underscore]
check(cli_y > golds[0] and cli_x == 3 and not under,
      f"the command line, two columns clear of the rail, says what it's for -- no underline ({under[:3]})")
g.send("/", 0.3)
g.send("ban", 0.5)
check(g.line_with("> ban") is not None and "Enter command here" not in g.text(), "...which goes as soon as anything's typed")
for _ in range(3):
    g.send("\x7f", 0.15)
g.pump(0.4)
check("> Enter command here" in g.text(), "...and comes back once it's empty again")
g.send("\x1b", 1.3)
g.command("hands 2", 0.9)
said = g.line_with("no 'hands' command")
g.pump(bj_ui.message_lasts(said or "") + 1.5)
check(said is not None and g.line_with("no 'hands' command") is None and "[RETURN] to Deal" in g.text(),
      "a command's message stays a few seconds, then the line goes back to the hint -- nothing stale left there")
stats_y = find(g, "SESSION STATS")[0]
dots = [x for x in range(238) if all(g.screen.display[y][x] == "┊" for y in range(stats_y, stats_y + 10))]
life_x = g.screen.display[stats_y].index("LIFETIME STATS")
check(len(dots) == 1 and g.screen.display[stats_y].index("SESSION STATS") < dots[0] < life_x and life_x - dots[0] <= 3,
      f"a dotted line between the Session and Lifetime stats ({dots})")
block = [x for y in range(stats_y, stats_y + 10) for x in range(1, 237) if g.screen.display[y][x] != " "]
left_pad, right_pad = min(block) - 1, 236 - max(block)
check(block and abs(left_pad - right_pad) <= 1,
      f"the payout tables and the stats sit centered under the command line: as much room either side ({left_pad}, {right_pad})")
g.command("powerpoker on", 0.6)
g.command("bj65", 0.6)
g.command("h17", 0.6)
g.command("newshoe", 0.6)
g.send("\r", 3.0)
g.send("\r", 4.5)
grid = cells(g)
poker = [(y, x, c.bg) for y, x, c in grid if c.bg in ("magenta", "af5faf")]
poker_rows = {y for y, _, _ in poker}
names = g.screen.display[min(poker_rows)].count("Power Poker") if poker_rows else 0
check(len(poker_rows) == 1 and min(poker_rows) == sidebet_y and names == 4
      and sum(bg == "magenta" for _, _, bg in poker) == bj_ui.SIDEBET_BOX_W and sum(bg == "af5faf" for _, _, bg in poker) == 3 * bj_ui.SIDEBET_BOX_W
      and not any(c.data == "░" and c.fg in ("magenta", "af5faf") for _, _, c in grid),
      f"Power Poker's spot is one line, its name in full on solid magenta in play, a muted magenta where the spot's sitting out "
      f"-- not dimmed into the felt ({len(poker)} cells on {sorted(poker_rows)})")
shoe_y, shoe_x = next((y, l.index("SHOE  ")) for y, l in enumerate(g.screen.display) if "SHOE  " in l)
stack = {g.screen.buffer[shoe_y + 2][x].bg for x in range(shoe_x, shoe_x + 30) if g.screen.buffer[shoe_y + 2][x].data == "│"}
check(stack == {RED_BACK}, f"the next shoe's deck has red backs -- its cards in the shoe show red ({stack})")
check(g.line_with("BLACKJACK PAYS 6 TO 5  ·  DEALER HITS ON SOFT 17  ·  INSURANCE PAYS 2 TO 1") is not None,
      "a 6:5, hit-soft-17 shoe says so on the felt")
g.to_idle()
counts_at = find(g, "Running:")
click(g, counts_at[0], counts_at[1] + 3)
click(g, top, box_left + 3)
click(g, 1, find(g, "Total Bankroll")[1] + 2)
check(g.alive() and b"Traceback" not in g.raw and "[RETURN] to Deal" in g.text(),
      "a click on the counts, the felt, or the balances is just ignored")
before = dealer_plate()
mark = len(g.raw)
g.command("newsession", 0.6)
g.send("\r", 3.5)
flashed, after = g.raw[mark:], dealer_plate()
check(after in STARTING_DEALERS and after != before and b"** NEW DEALER **" in flashed and b"SHOE **" in flashed,
      f"a new session brings a new dealer ({before} -> {after}), the CLI flashing NEW DEALER and NEW SHOE in turn")
mark = len(g.raw)
g.command(f"fire {after}", 3.0)
flashed, now = g.raw[mark:], dealer_plate()
check(now in STARTING_DEALERS and now not in (before, after) and f"Fired {after}. {now} takes over the table." in g.text()
      and b"** NEW DEALER **" in flashed and b"SHOE **" not in flashed,
      f"firing the dealer on duty brings the next one in, flashing NEW DEALER alone ({after} -> {now})")
g.kill()

# =============================================================== I. the smallest window the table fits in
W, H = bj_ui.MIN_COLS, bj_ui.MIN_LINES
g = Game(tempfile.mkdtemp(prefix="csbj-ui-min-"), rows=H, cols=W)
g.sit_down()
lines = g.screen.display
check(lines[0] == "╔" + "═" * (W - 2) + "╗" and lines[-1].startswith("╚═") and lines[-1].endswith("═╝") and bj_ui.TITLE in lines[-1]
      and "Total Bankroll:" in lines[1] and "Any 19" in lines[-2],
      f"at the smallest size it asks for ({W}x{H}) the table fills the window exactly, the rail untouched all round")
g.kill()
g = Game(tempfile.mkdtemp(prefix="csbj-ui-min-"), rows=H - 1, cols=W)
g.sit_down()
check("The table doesn't fit in this window." in g.text() and f"at least {W}x{H} -- this window is {W}x{H - 1}" in g.text()
      and "Total Bankroll:" not in g.text(),
      "...and a row short of it, it says so instead of drawing the table")
g.kill()

# =============================================================== J. the dealer's bet, and the round's results one by one
STACKED_LAUNCHER = REPO / "tests" / "stacked_launcher.py"
home = tempfile.mkdtemp(prefix="csbj-ui-tip-")
# Every shoe opens on the player's 5-6 (Star 21 'Any 20' with the dealer's 9), a hit of 10 for 21 over the dealer's 17.
g = Game(home, rows=55, cols=238, cmd=[sys.executable, str(STACKED_LAUNCHER), "5♣,9♦,6♣,8♦,T♥"])
g.sit_down()
g.command("star21 on", 0.6)
g.command("newshoe", 0.6)
g.send("\r", 3.0)
lines = g.screen.display
star_y = next(y for y in range(25, 40) if "Star 21" in lines[y])
star_xs = [x for x in range(238) if lines[star_y].startswith("Star 21", x)]
click(g, star_y, star_xs[1] + 2)                                          # the spot bet on: the second from the left
g.send("5", 0.3)
g.send("\r", 0.8)
tip_y, tip_x = star_y - 4, star_xs[1] + 3                                # the line over the $10 wager, the spot's middle
g.send("\x1bOA", 0.3)                                                    # UP: the main wager
g.send("\x1bOA", 0.3)                                                    # ...and on up to the dealer's bet
g.send("20", 0.3)
g.send("\r", 0.8)
check("The dealer's bet can't be more than the spot's own bet." in g.text(),
      "UP from the wager goes to the dealer's bet, which can't be more than the spot's own bet")
g.send("5", 0.3)
g.send("\r", 0.8)
tip = g.screen.display[tip_y][tip_x - 4:tip_x + 5]
check(tip.strip() == "5" and g.screen.buffer[tip_y][tip_x].reverse and g.screen.buffer[tip_y][tip_x].bg == GOLD,
      f"...and takes $5, shown on its spot while it has the focus, reversed ({tip!r})")
g.send("\r", 5.0)
lines = g.screen.display
felt_end = next(y for y in range(g.rows) if g.screen.buffer[y][0].data == "╠") - 1
check(g.screen.display[tip_y][tip_x - 4:tip_x + 5].strip() == "5" and "Net Return: $0.00" in lines[2].replace("+$", "$"),
      f"dealt, it rides over the hand -- the Net Return counting it with the wager and the side bet: $20 out, the Star 21's "
      f"$20 back ({lines[2][7:30].strip()})")
in_round = [lines[y][tip_x - 27:tip_x + 28].strip() for y in range(star_y + 2, felt_end + 1)]
check(in_round[-2:] == ["ANY 20", "Side Bets Total: $20.00 returned"] and not any("TAKES" in t for t in in_round),
      f"while the moves are on the table, the side bets' wins take turns on the one banner, over their total {in_round[-2:]}")
g.send(" ", 1.5)                                                          # hit: 21, which stands, and the dealer's 17 loses
g.pump(5.0)
lines = g.screen.display
stack = [lines[y][tip_x - 27:tip_x + 28].strip() for y in range(felt_end - 2, felt_end + 1)]
takes_x = lines[felt_end - 2].find("TAKES")
check(re.fullmatch(r"[A-Z]+ TAKES \$10", stack[0] or "") is not None and stack[1:] == ["STAR 21: ANY 20", "Side Bets Total: $20.00 returned"]
      and takes_x > 0 and g.screen.buffer[felt_end - 2][takes_x].bg == GOLD and g.screen.buffer[felt_end - 2][takes_x].fg == "000000",
      f"the round over and the moves gone, a banner for each result, stacked up from the felt's last row: what the dealer took "
      f"(the $5 and its even money -- in gold), each side bet won by name, then their total {stack}")
check("Win – $20.00 returned" in lines[tip_y] and "Net Return: +$20.00" in lines[2],
      "...the hand's own result over its wager, where the dealer's bet was, and the Net Return the round's true net (+$20)")
row = db(home).execute("select dealer_bet, dealer_bet_pl, dealer_take, main_pl, sidebet_pl, total_pl, dealer_name from hands").fetchone()
check(row is not None and tuple(row)[:6] == (5, -5, 10, 10, 15, 20) and row["dealer_name"].upper() in stack[0],
      f"...and the history records the dealer's bet with the hand: $5 bet, -$5 to the player, $10 to {row['dealer_name'] if row else '?'}")
tips_shown = re.findall(r"(Total Dealer Tips \$|Dealer Tips \$)\s+(\S+)", g.text())
check(sorted(tips_shown) == [("Dealer Tips $", bj_ui._signed_money(-5)), ("Total Dealer Tips $", bj_ui._signed_money(-5))],
      f"the stats under the table count it: Dealer Tips in the Session Stats, Total Dealer Tips in the Lifetime ({tips_shown})")
g.send("\r", 2.0)
check("[RETURN] to Deal" in g.text() and g.screen.display[tip_y][tip_x - 4:tip_x + 5] == "  Dealer "
      and g.screen.display[tip_y + 2][tip_x - 6:tip_x + 7].strip("▒░ ") == "10",
      "the next round's bets start from the last, but for the dealer's bet: it was for the one round, and its spot is clear")
g.kill()

print()
print("check_ui: FAILED" if fails else "check_ui: ALL UI CHECKS PASSED", *fails, sep="\n  - " if fails else "")
sys.exit(1 if fails else 0)
