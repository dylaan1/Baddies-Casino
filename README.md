<h1 align="center"><b>Baddie's Casino™</b></h1>

<p align="center"><b>Luxury Gaming &amp; Amenities | Making Your Dreams Come True One Bet At A Time</b></p>

<p align="center">
A full-screen casino for your terminal: walk onto the casino floor, pick a game, and play from one shared bankroll.<br>
<b>Version 1.1.3</b> · <a href="https://github.com/dylaan1/Baddies-Casino/releases">Releases</a> · <a href="BLACKJACK.md">Full guide</a>
</p>

---

## Contents

- [Quick start](#quick-start)
- [How the casino works](#how-the-casino-works)
  - [The casino floor](#the-casino-floor)
  - [The bank](#the-bank)
  - [Your records](#your-records)
  - [Coming and going](#coming-and-going)
- [The games](#the-games)
  - [Classic Blackjack](#classic-blackjack)
- [Installation](#installation)
- [Where your data lives](#where-your-data-lives)
- [Project layout](#project-layout)
- [Testing](#testing)
- [What's new](#whats-new)
- [License](#license)

## Quick start

```bash
git clone https://github.com/dylaan1/Baddies-Casino.git
cd Baddies-Casino
python3 -m casino
```

That opens the casino floor. There's nothing to `pip install`: the casino runs on Python's standard library.
To walk in from any folder, add the shell aliases once (see [Installation](#installation)):

```bash
casino       # the casino floor
blackjack    # straight to the blackjack table
```

On a Mac you can also build an app to click on instead, in your Applications folder with all your others
(see [Installation](#installation)):

```bash
python3 bin/build-app    # builds /Applications/Baddie's Casino.app
```

## How the casino works

Baddie's Casino is laid out like a real one. You come in through the **casino floor**, sit down at a
**game** with chips bought from the same **bank** every game shares, and cash them back in when you leave.
Every round is written down, so the floor can show you how you've done.

```
                 ┌──────────────────────────┐
  casino ──────► │       Casino floor       │ ◄────── exit
                 │  Games  ·  Bank  ·  Data │
                 └────────────┬─────────────┘
                              │ pick a game
                              ▼
  blackjack ───► ┌──────────────────────────┐
                 │    Classic Blackjack     │ ─────── quit ──► closes the casino
                 │  (plays from your chips) │
                 └────────────┬─────────────┘
              buy-in ▲        │ cash-out when you leave
                     │        ▼
                 ┌──────────────────────────┐
                 │  The bank (your Total    │
                 │  Bankroll, every game)   │
                 └──────────────────────────┘
```

### The casino floor

The floor is the casino's title screen and lobby. A marquee of green and red lights chases clockwise round the
edge of the screen, under the **BADDIE'S CASINO** sign, and three menus sit below it:

| Menu | What's in it |
|---|---|
| **Games** | Every game in the casino. Pick one to sit down at it. |
| **Bank** | **Account Summary** (your bankroll, any chips still at a table, what each game has won, your deposits and withdrawals), **Deposit**, **Withdraw**, and **Transactions**. |
| **Data** | **Historical Session Data**, **P/L Charts**, and **P/L by Dealer** for each game (see [Your records](#your-records)). |

Move with the arrow keys (←/→ or Tab to switch menus), pick with Enter, or click an option and click it again.
Your bankroll sits on the line under the menus, with the keys beside it; `q` (or a click on **q Exit Casino**)
leaves the casino.

### The bank

Every game plays from **one bankroll**, kept by the casino bank rather than by any one game. The bank keeps two
things apart: what the **games** have won or lost (a running total per game), and what **you** have put in or
taken out (each deposit and withdrawal listed with its date and the balance after it).

```
balance = deposited − withdrawn + what the games have won
Total Bankroll = balance − whatever's at the tables right now
```

Move money from the floor's Bank menu, or from inside a game (blackjack's `bank add N`, for example). Each
change is written straight away and safely, so two games open at once never undo each other. A new player
starts with a $10,000.00 opening deposit.

**Chips.** Every game opens on a **buy-in** window: type an amount (in $5 steps) and it suggests a mix of
chips, or count out the chips yourself, then **Play**. The buy-in moves from your **Total Bankroll** to the
table as your **Session Balance**; wins and losses settle against the Session Balance only, and when you
leave (exit, quit, or just close the Terminal window) it goes back into the Total Bankroll. A game that dies
without leaving (a crash, a power cut) has its chips cashed back in the next time the bank is opened.

| Chip | blue | pink | red | green | black | purple | yellow | orange | plaque |
|---|---|---|---|---|---|---|---|---|---|
| Value | $1 | $2.50 | $5 | $25 | $100 | $500 | $1,000 | $5,000 | $25,000 |

### Your records

Every game logs its play, and the floor's **Data** menu reads it back without changing anything:

- **Historical Session Data**: the game's lifetime totals, then a table of every session (newest first) with
  the game, its length, hands, W-L-P-X (won, lost, pushed, surrendered), buy-in and cash-out, amount wagered,
  P/L, and EV. Open a session for its full detail, including who dealt it. (Sessions from before chips show
  no buy-in or cash-out.)
- **P/L Charts**: a line chart of the game's running profit and loss, round by round from $0, with its
  current, highest, and lowest points.
- **P/L by Dealer**: how you've done against each dealer, best first: sessions, rounds, hands, W-L-P-X,
  wagered, P/L, and EV.

### Coming and going

Every game leaves the same two ways, and both save first and cash your chips back in:

| Command | Does |
|---|---|
| `exit` | Back to the casino floor, however you started the game |
| `quit` | Close Baddie's Casino entirely |

## The games

### Classic Blackjack

A full casino blackjack table built for practicing real-money play and card counting, run the way a real
table runs: cards dealt one at a time from the dealer's left (the rightmost spot as you see it), with the
dealer's peek, insurance and even money, and surrender.

- **A real table on screen.** Green felt inside a gold rail, the rules printed on the felt, cards with their
  shadows, wagers on chips in casino colors, a shoe that empties (watch the cut card come up) and a discard
  tray that fills. Your Total Bankroll, Session Balance, and chips sit top right.
- **Real chips.** Bets are made from the chips you hold (the dealer makes change when you need it);
  `buyin` buys more at the table and `colorup` trades small chips for bigger ones.
- **Buttons.** Hit, Stand, Double, Split, and Surrender appear under the hand you're playing, and before a
  round the dealer's banner says "Click or Press 'Return' to Deal"; click them or use their keys. Every menu
  and window takes clicks.
- **Dealers on rotation.** Ten dealers to start (Aster, Barret, Dong, Kayla, Matt, Oswego, Raysha, Steve, Thi,
  Xiang), named on the felt. A new one takes the table every session and every six shoes, and none deals
  twice in three rotations. `hire` and `fire` change the roster.
- **Your rules, live.** 1–12 decks, fixed or random penetration, 3:2 or 6:5, H17 or S17, late, early, or no
  surrender, double after split, resplitting aces, table limits, and more, all changeable mid-session.
- **Four spots.** Bet on any open spot to play it, and on the spots beside it for up to three hands at once,
  with splits, resplits, and doubles (face-down options included).
- **Side bets**: Power Poker, Star 21, and Dealer Buster, with adjustable payouts.
- **Card counting**: a live Hi-Lo running and true count (hide it to practice blind) and a bet spread
  reference.
- **Every hand on record** in a SQLite database: lifetime and session stats, exports to CSV, JSON, or MySQL,
  and backups you can restore.

| In a hand | Key |
|---|---|
| Hit / Stand | `SPACE` / `RETURN` |
| Double / Split / Surrender | `D` / `P` / `X` |
| Insurance or even money | `SPACE` yes, `RETURN` no |
| Type a command | `/` (or click the command line), then e.g. `help`, `gamerules`, `dealers` |
| Buy more chips / color up | `buyin 500`, `buyin green8 red20`, `colorup black5 purple` |

Set wagers with the arrow keys (or a click) and digits on the betting grid, then `RETURN` (or click Deal) to
deal. The
complete guide to every rule, command, and screen is in **[BLACKJACK.md](BLACKJACK.md)**.

## Installation

**Requirements**

- Python 3.9 or later (`python3`)
- macOS or Linux, where Python's `curses` and `sqlite3` modules come built in (on Windows,
  `pip install windows-curses` first)
- A full-screen terminal window. On macOS's Terminal the casino puts its window into full screen and switches
  it to the black **Pro** profile when it starts (putting your profile back when it closes), and asks for full
  screen again if you leave it. Entering full screen by itself needs Terminal to have the Accessibility
  permission (System Settings › Privacy & Security › Accessibility); without it the window is zoomed instead
  and you press ⌃⌘F. `BADDIES_ALLOW_WINDOWED=1` turns all of this off. Blackjack needs at least **187 × 52**
  characters.

**Shell aliases** (optional): to start the casino, or go straight to a game, from any folder:

```bash
python3 bin/install-aliases      # adds `casino` and `blackjack` to ~/.zshrc (--rc FILE for another shell's)
source ~/.zshrc                  # or open a new terminal
```

Running the installer again (after moving the folder, say) updates the aliases in place, and your shell file
is backed up first whenever it changes.

**Mac app** (optional): to start the casino with a click, from your Applications folder like any other app
(or from Launchpad, Spotlight, or the Dock):

```bash
python3 bin/build-app                              # builds /Applications/Baddie's Casino.app
python3 bin/build-app --icon ~/Desktop/logo.png    # with another icon, leaving assets/app-icon.png alone
python3 bin/build-app --dest ~/Desktop             # in another folder
```

The app opens a Terminal window of its own and starts the casino floor in it, just as typing `casino` does, so
everything above about full screen still applies. When you quit the casino, the window closes. If the casino
stops with an error, the window stays open so you can read it. Drag the app onto the Dock to keep it there.

The icon is `assets/app-icon.png`. To change it, save a square PNG over that file (1024 × 1024, with a
transparent background) and run `python3 bin/build-app` again. For the standard macOS shape, keep the artwork
inside a rounded square about 824 × 824, centered, with the corners rounded about 185 pixels. Rebuilding also
updates the app after you move the project folder, and only ever replaces an app the builder made. If the Dock
still shows the old icon after a rebuild, take the app off the Dock and drag it back on.

**Other ways to start**

```bash
python3 -m casino                       # the casino floor
python3 -m blackjack                    # straight to the table
python3 -m blackjack --db practice.db   # play into a separate history file, leaving your main one untouched
```

## Where your data lives

Nothing is kept inside the project folder, so updating the code never touches your money or your history.

| File | Holds |
|---|---|
| `~/.baddies-casino/bank.json` | The casino bank: your balance, deposits, withdrawals, and each game's winnings |
| `~/.cs-blackjack/blackjack.db` | Blackjack's history: every session, shoe, and hand (all its stats come from here) |
| `~/.cs-blackjack_state.json` | Blackjack's table: your rules, wagers, and dealer roster |
| `~/.cs-blackjack/exports/`, `~/.cs-blackjack/backups/` | What blackjack's `export` and `backup` commands write |

(Blackjack's files keep the game's earlier name, `cs-blackjack`, so older saves carry straight on.)

## Project layout

```
Baddies-Casino/
├── casino/         the casino floor, its marquee and Data windows, and the bank
├── blackjack/      Classic Blackjack: the rules engine, the table on screen, history and stats
├── bin/            the launchers behind the `casino` and `blackjack` aliases, their installer, and the Mac app's builder
├── assets/         the Mac app's icon (app-icon.png)
├── tests/          the test suite and analysis tools
├── BLACKJACK.md    the full guide: the floor, the bank, and every blackjack rule and command
└── README.md
```

## Testing

```bash
python3 -m unittest discover -s tests -v    # the whole suite
python3 tests/check_table.py                # or any one check on its own
```

The checks drive the real game code against known answers, each in a throwaway home folder, so they never
touch your bank or history. The on-screen checks play the real game in a pseudo-terminal and need one extra
package (`pip install pyte`); without it they're skipped. [BLACKJACK.md](BLACKJACK.md#testing) lists what
each check proves.

## What's new

### 1.1.3

- **Chips.** A buy-in window opens every game; you play from a Session Balance of real chips (nine colors,
  $1 to the $25,000 plaque), cashed back into your Total Bankroll when you leave. `buyin` and `colorup` at
  the table; Historical Session Data logs each session's game, buy-in, and cash-out.
- **Full screen, on black.** The casino enters macOS full screen in the Pro profile and asks you back if you
  leave it.
- **Four spots.** Bet on any open spot to take it, and on the spots beside it for up to three hands; the
  `hands` command is gone. Before a round, the dealer's banner says "Click or Press 'Return' to Deal".
- **A cleaner table.** The felt runs to the top rail, which sits on the felt's green; balances and a chip chart
  top right; the table's limits and the round's Net Return top left; the dealer's 21-tube chip rack over the
  crease; the dealer's name left of the peek, their total right of it; a longer crease between the tray and the
  shoe; the rules on a dark-green banner in ochre right under it; the casino's **BADDIE'S** logo in darker green
  on the felt between the dealer and the players, under the cards as they're dealt; the counts under the discard
  tray; the title in the bottom rail.
- **Side bets on one line** under each wager, in their own colors. The move buttons sit in two rows under
  them (Hit and Stand, then Double, Split, and Surrender), and the side bets' results sit along the felt's
  last rows: during the hand, a side bet that wins on the deal flashes there while you play; once the round's
  over, each result gets a banner of its own, stacked over the side bets' total.
- **The dealer's bet.** A little gold spot over each wager takes a tip for the dealer, from $1 up to the spot's
  bet, for one round. It rides on the hand, and a split or a double matches it when your Session Balance covers
  it: a win pays it at the hand's odds and the dealer takes it all ("MATT TAKES $20"), a loss leaves it with the
  house, a push hands it back. Every tip is recorded with its hand and dealer, and shows as **Dealer Tips** in
  the stats and the floor's Data views.
- **The command line** says "Enter command here" in gray until you type, and the message over it clears
  after a few seconds. The payout tables and stats under it are centered, with a dotted line between the
  Session and Lifetime stats.
- **Buttons** for every move, and clicks everywhere. Help, Stats, and Game Rules are scrolling windows that
  only Esc closes.
- **W-L-P-X** scorelines (surrenders counted), for past sessions too.
- **Smoother sound**: one long-lived player instead of a new process per sound.

### 1.1.2

- **P/L by Dealer**: a new Data menu view of how you've done against each dealer, best first.
- **Who dealt each session**, at the top of its detail in Historical Session Data.
- **Every shoe and hand records its dealer** in blackjack's history. Shoes dealt since 1.1.1 get theirs
  filled in automatically the first time 1.1.2 opens your history.

### 1.1.1

- **Baddie's Casino** (formerly CasinoSimulations): a casino floor to launch every game from, with a marquee,
  and Games, Bank, and Data menus.
- **One bankroll for every game**, kept by the casino bank, with deposits and withdrawals on record.
- **Your records on the floor**: historical session data and P/L charts.
- **`casino` and `blackjack` shell aliases**, from any folder.
- **A new blackjack table**: felt and a gold rail, squared cards with shadows, chips in casino colors, the
  shoe and discard tray, the dealer's peek, and dealers on rotation (`hire` and `fire`).
- **Side bet payouts repriced**, with odds shown as casinos print them (3:2, 5:2).

## License

Intellectual Property of Dylan Behseresht, 2026. Any unauthorized redistribution of this software without
express written consent is expressly prohibited.
