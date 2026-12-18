# Baddie's Casino™

## The Casino Floor

Baddie's Casino opens onto the **casino floor**, a full-screen `curses` title
screen that every game is launched from:

```bash
python3 -m casino
```

### Shell aliases

To start the casino, or go straight to a game, from any folder, add the
`casino` and `blackjack` aliases to your shell:

```bash
python3 bin/install-aliases      # adds them to ~/.zshrc (--rc FILE for another shell's)
source ~/.zshrc                  # or open a new terminal
```

Then `casino` opens the casino floor, and `blackjack` sits you straight down
at the table. That's the same session the floor starts: logged and banked the
same way, every command working as usual, and `exit` taking you to the floor.
Both leave you in the folder you were in, so options mean what you'd expect
there (`blackjack --db practice.db` uses `practice.db` in that folder). The
aliases run `bin/casino` and `bin/blackjack`. They sit in one marked block in
the file, so running the installer again (after moving the repository, say)
updates that block in place, and the file is backed up beside itself first
whenever it changes.

### The Mac app

To start the casino with a click from your Applications folder (or Launchpad, Spotlight, or the Dock),
build the app once:

```bash
python3 bin/build-app      # /Applications/Baddie's Casino.app (--icon FILE, --dest FOLDER)
```

The app opens a Terminal window of its own and runs the casino floor in it,
the same as the `casino` alias, and that window closes when you quit the
casino (it stays open if the casino stops with an error, so you can read
it). The icon is `assets/app-icon.png`, a square 1024 × 1024 PNG. Save a new
one over it and build again to change it. Building again also updates the
app after the repository moves, and only ever replaces an app the builder
made.

A **marquee** runs round the very edge of the screen, like an old Vegas
sign: a light in every third outer cell (two dark cells between each),
alternating bright green and bright red, all chasing clockwise one cell at a
time. The corners stay dark, and so do a few cells beside them when the
window's size needs it, so the green/red pattern always comes round evenly.
The lights keep moving behind every window the floor opens.

Inside it, after a blank row, runs the **BADDIE'S CASINO** sign, on one line,
in lime-green block letters one and a half times their original size (the
half rows are drawn with half blocks, `▀` and `▄`). It always keeps some room
on either side: in a window that can't fit it, the letters move closer
together first, then the sign drops to its original size or smaller. Only a
very narrow window stacks it as BADDIE'S over CASINO. Below it is a
lime-green banner reading **Luxury Gaming & Amenities | Making Your Dreams
Come True One Bet At A Time** in black, with 3 inches clear on either side.
Under them sit the menus, the left one and the right pair each running from
an inch in from its side of the screen toward the middle, and down to where
the bottom 15% of the screen begins:

- **Games** (left) — every game in the casino (**Classic Blackjack**, for
  now). Picking one launches it exactly as `python3 -m blackjack` does.
- **Bank** (top right, just tall enough for its options) — **Account
  Summary** (your balance, what each game has won, and your total deposits and
  withdrawals), **Deposit**, **Withdraw** (up to your balance), and
  **Transactions** (every deposit and withdrawal, newest first).
- **Data** (below Bank) — **Historical Session Data**, **P/L Charts**, and
  **P/L by Dealer**. Each
  first asks which game (a short list, which scrolls once there are more
  games than fit), then opens a window over the floor:
  - **Historical Session Data**: the game's lifetime totals (sessions, hands,
    rounds, wagered, total P/L, EV), then a table of every session that had a
    hand in it, newest first — start, length, rounds, hands, W-L-P, wagered,
    main P/L, side-bet P/L, total P/L, EV. Enter (or a second click) on a
    session opens its full detail; for blackjack that adds who dealt it (in
    the order they took the table), surrenders,
    doubles, splits, blackjacks, dealer 21s and busts, the longest streaks,
    shoes played, the session's max drawdown, its biggest hand win and loss,
    and how it ended.
  - **P/L Charts**: a line chart of the game's running P/L (main and side
    bets together), round by round from $0 at its first recorded round,
    drawn in fine braille dots: dollar labels up the side, a dotted $0 line,
    round numbers and dates along the bottom, and the number of rounds, the
    dates covered, and the current, highest, and lowest P/L above it. Play
    an older version counted only as lifetime totals can't be charted round
    by round, so it's noted underneath instead (for blackjack, the imported
    pre-database P/L).
  - **P/L by Dealer**: for a game with dealers, a table of every dealer's
    results, best total P/L first — the sessions they dealt in, rounds,
    hands, W-L-P, wagered, main P/L, side-bet P/L, total P/L, EV — counted
    the way the sessions are, so a session's dealers add up to the session.
    Play from before dealers were recorded is left out, and noted under the
    table with its hands and P/L.

  These read each game's own history read-only, so they never change what's
  recorded, and a game open in another terminal carries on undisturbed.

The bottom of the screen holds your balance, the keys, and, on the row just
above the marquee, the intellectual-property notice on a purple strip the
length of its text (wrapped onto more lines only if the window is too narrow
for it). A terminal can't measure inches, so the floor
converts them to columns with `COLUMNS_PER_INCH` in `casino/floor.py`: 21,
for Monaco 10 pt on a 13-inch MacBook Pro at its default scaling. Change it
if you use a different font size or display scaling.

| Key / mouse | Does |
|---|---|
| ↑ / ↓ (also PgUp/PgDn, Home/End) | Move through a menu. The highlight stops at the first and last option, and a longer menu scrolls to keep it in view — except that ↓ on Bank's last option carries on into Data, and ↑ on Data's first back into Bank |
| ← / → | Switch sides: Games, or the Bank/Data menu you last used |
| Tab / Shift-Tab | Go round all three menus |
| Enter (or Space) | Pick the highlighted option |
| Click an option | Highlight it; click it again to pick it |
| Click anywhere off the menus (or Esc) | Clear the highlight. Any arrow key, or a click on an option, brings it back |
| Scroll wheel over a menu | Move its highlight |
| `q`, or click **q Exit Casino** | Leave the casino (the keys sit on the line under the menus, beside your bankroll, ending flush with the right-hand menus) |

Every game leaves the same two ways, both saving first and cashing your chips
back in: **`exit`** takes you back to the casino floor, and **`quit`** closes
Baddie's Casino entirely. Closing the Terminal window cashes them in too.
`exit` opens the floor even if you started the game on its own (`python3 -m
blackjack`); if you started it with `--db FILE`, blackjack picked from that
floor keeps using the same file.

## The Bank

Every game plays from one bankroll, held by the casino bank in
`~/.baddies-casino/bank.json` rather than in any one game's save. The bank
keeps two things apart: what the **games** have won or lost (a running total
per game), and what **you** have deposited or withdrawn (each one listed with
its date, amount, and the balance after it). Both go into the balance:

    balance        = deposited − withdrawn + what the games have won
    Total Bankroll = balance − the chips at the tables right now

Money moves in and out from the floor's Bank menu, or from inside blackjack
with its `bank` commands (`bank add N`, `bank N`, `bank reset`), each
recorded as a deposit or withdrawal. A game reports its results to the bank
every time it saves (after every round, and on quit).

**Chips: buying in and cashing out.** Every game opens on a buy-in window
(the game's name in gold on its top line, your bankroll above **Cancel** and
**Play**). Type an amount, in $5 steps, and it suggests a chip mix — a few
of the biggest chips that make sense for the table, then smaller ones — or
count chips out yourself (the amount adds itself up); either can be changed
before **Play**. ↑/↓ move between the fields, `+`/`-` step the highlighted
one, Enter on a field goes to Play and Enter again plays; Esc (or Cancel)
goes back to the floor without buying anything. The window takes clicks and
the scroll wheel too.

The buy-in moves from your **Total Bankroll** to a **seat** at the table, as
your **Session Balance**: the bank file lists each seat (which game, what
was bought in, the chips, its balance as of the last round). Wins and losses
settle against the Session Balance only — the Total Bankroll moves on
buy-ins, cash-outs, deposits, and withdrawals. When the game ends — `exit`,
`quit`, or the Terminal window closing — the Session Balance goes back into
the Total Bankroll and the seat closes. A seat whose game died without
leaving (killed, a power cut) is cashed out at its last saved balance the
next time any program opens the bank, which says so. The Transactions list
shows buy-ins and cash-outs alongside deposits and withdrawals.

| Chip | blue | pink | red | green | black | purple | yellow | orange | plaque (deep maroon) |
|---|---|---|---|---|---|---|---|---|---|
| Value | $1 | $2.50 | $5 | $25 | $100 | $500 | $1,000 | $5,000 | $25,000 |

At the table, `buyin 10000` buys the biggest chips that make the amount and
`buyin green8 red20 black2` exactly those chips (the ATM at the table); both
come out of the Total Bankroll. `colorup black5 purple` trades five blacks
for a purple — only ever up, and the Session Balance doesn't change.

A bet is made from the chips you hold. When they can't make it exactly, the
dealer makes change: the smallest chip bigger than what's needed is broken
into smaller ones (the message line says so). Winnings are paid in chips no
bigger than the bet that won them, so a $10 bet's 3:2 blackjack comes back
as reds and a pink; any odd cents (a 6:5 payout on an odd bet, say) are kept
as loose change and become a blue chip once they reach $1.

Every change is written to the bank file straight away (atomically, under a
lock), so two programs sharing it, such as the same game open in two
terminals, never undo each other's updates. A change that couldn't be
written (a full disk, say) is held and goes in with the next write that
works. A bank file that can't be read is set aside as
`bank.json.corrupt-<timestamp>`, never overwritten, and the casino says so.

**The first launch after upgrading** carries the bankroll blackjack used to
keep in `~/.cs-blackjack_state.json` into the bank. Your lifetime blackjack
P/L (imported pre-database play included) becomes blackjack's winnings, and
the rest of the balance counts as deposited, so the two add up to exactly the
bankroll you had. A brand-new player starts with a $10,000.00 opening
deposit. Until the bank's file exists, the state file keeps carrying the
bankroll, so it can't be lost.

## Blackjack

A full-screen, terminal-based blackjack game built for practicing real-money
play, card counting, and casino-accurate table procedure. It runs in a
`curses` TUI, deals against a configurable multi-deck shoe, mimics the order
and timing of a real table (dealing, prompts, and settlement all proceed
rightmost-spot-first, one card/decision at a time), and tracks a live Hi-Lo
running/true count so you can rehearse bet-spread strategy against a
realistic table.

### Highlights

**Table & dealing**

- **Full screen, on black.** On macOS's Terminal the casino puts its window
  into full screen when it starts and switches it to the black **Pro**
  profile (putting your own profile back when it closes); a window that
  leaves full screen gets "Baddie's Casino needs a full-screen terminal to
  play. Please return to full-screen." until it's back (Esc leaves the game
  instead). Entering full screen by itself takes the Accessibility permission
  for Terminal (System Settings › Privacy & Security › Accessibility);
  without it the window is zoomed as large as it goes and ⌃⌘F does the
  rest. Other terminals can't be asked, so there only the window's size is
  checked. `BADDIES_ALLOW_WINDOWED=1` turns all of it off. The whole table
  (cards, wagers, results, stats) re-centers around whatever size it gets.
- **A felt table inside a gold rail**: the window's border is a gold
  double-line rail, and the whole playing area — from the dealer's crease
  down through the betting spots — sits on dark-green felt, wall to wall,
  with every value, prompt, and spot on top of it. The table's margins, out
  to the rail on either side, are filled with the crease's `▓`, and the rail
  itself — along the top, down the sides, and the gold line under the spots —
  sits on the felt's green. The spot being played
  (the hand whose turn it is, or the one being asked Insurance? / Even
  Money? / Surrender? / Double?) sits on brighter felt.
- **The top of the table**: the felt runs right up to the gold rail. Top
  right, right-aligned together: your **Total Bankroll** in gold, the
  **Session Balance** under it (a dim yellow label, a white figure), and
  under that a small **chip chart** — each chip's color and value over how
  many you hold (a dim dot for none). In the middle, over the dealer's
  crease, the **dealer's chip rack**: 21 tubes of chips side by side in a
  gray frame, no wider than the crease — the $5,000s in the middle, then
  out to either side the $1,000s, $500s, two tubes each of $100s, $25s and
  reds, a pink and a blue — always full, but for the empty bottom of each
  tube, as on a real table. (It's drawn in solid colors, with a seam under
  each chip, so it reads the same whatever font the terminal uses.) On the
  crease's top border, either side of the peek, the **dealer's name** in
  bold and, once there's a hand, the **dealer's total**. Top left, in gold,
  the table's limits — **TABLE: Min $25 – Max $5,000 • All Side Bets are
  Min $5 – Max $100** (bet by bet when the side bets' limits differ,
  shortened to "$5–$100" if that's too long for the room left of the rack,
  or split over two lines, the table's then the side bets'). Under them,
  the round's **Net Return** while a round is on, and **\* Rule Changes
  Pending \*** under that while a rule change waits for the next shoe. The running/true count sits on the
  line under the discard tray, centered. The deck count, penetration and
  the other rules are on the `gamerules` window. The title, **Baddie's
  Casino™ | Classic Blackjack**, sits centered in the bottom rail.
- **Room to breathe**: on a window taller than the 52 rows the table needs,
  up to six spare rows open up — one between the Session Balance and the
  chip chart (the chip rack grows into it), four between the dealer's felt
  and the players' hands, one between the move buttons and the side bets'
  results.
- **The rules printed on the felt**, in ochre on a banner of grass green
  darker than the felt, on the line right under the dealer's crease — like
  the insurance line on a real table — as the shoe in play deals them: **BLACKJACK PAYS 3
  TO 2** (or **6 TO 5**) · **DEALER STANDS** (or **HITS**) **ON SOFT 17** ·
  **INSURANCE PAYS 2 TO 1**. A change to either rule shows once it takes
  effect, with the next shoe.
- **The casino's logo** — **BADDIE'S**, 82 columns by 5 rows, built like the
  title screen's sign — sits in that darker green in the middle of the felt
  between the rules and the players' spots. The cards are dealt right over
  it, covering it where they lie, and it shows whole again once they're
  cleared away. (A terminal that can't redefine its colors leaves it off.)
- **Cards that look like cards**: solid white, with the rank and suit in
  black or red, their edges squared off half a cell in, with a dark shadow
  right up against them all round — where cards fan out over each other (or
  the dealer's up-card lies over the hole card), the top card's shadow on
  the one beneath divides them. Face-down cards (the dealer's hole card, a
  face-down double or split-ace card) show a white-edged lattice back, and
  like a casino, the table alternates decks shoe by shoe: blue backs on the
  first shoe, red on the next, and so on.
- **The shoe and the discard tray**, either side of the dealer's crease as
  you'd see them across a casino table: the shoe on the right — its right
  edge in line with the chip chart's $5K chip, the tray as far in from the
  left rail — its stack of
  cards (in this shoe's back color) emptying as it's dealt, with the yellow
  **cut card** in the stack coming up toward the front — when it reaches the
  front, the shoe is done; the tray on the left, filling as each round's
  cards are cleared away. Each sits in a thin gray frame and shows its count
  in cards and decks, so between them they're a penetration gauge to
  practice your true count against.
- **Betting spots and chips**: the main wager's spot is a patch of shaded
  felt with no border, a beige rectangle — mid shade `▒` round its edge,
  light shade `░` along the middle where the chip sits. A main wager of $0
  shows a `▼` where its chip would be. A main wager sits on the biggest chip it reaches, in
  the same colors as your chips in the chip chart and the buy-in window —
  blue $1, pink $2.50, red $5, green $25, black $100, purple $500, yellow
  $1,000, orange $5,000, the maroon plaque $25,000. Right under it, the
  side bets, each a single line of solid color — Power Poker magenta,
  Star 21 green, Dealer Buster orange — with the bet's name in full, or
  its amount once it's bet, and "Off" in gray for a side bet the table
  isn't offering. A spot that's sitting out the round is dimmed, its side
  bets going muted shades of their colors (the terminal's dim only fades
  the words, not the color behind them).
- **Four spots, always on screen** — separated by `▓` dividers matching the
  dealer's crease, evenly spaced with any leftover width left unused on the
  far right. A session sits down at an open table: a bet on a spot is what
  makes it yours, and you can start on any of the four. For more hands, bet
  on an open spot next to one you're playing — up to three, side by side
  (two on a single deck); a bet of 0 gives a spot up again, from either end
  of yours (its side bets go with it). Spots are numbered from first base,
  the dealer's left — the right as you see it — as the history log records
  them.
- **Dealing**: once a spot's bet on, the dealer's banner — the line in the
  crease where DEALER BUST shows — turns light blue and says **Click or
  Press 'Return' to Deal**: click it, or press RETURN. The move buttons
  (Hit and Stand, then a row down Double, Split and Surrender) show under
  the hand being played once the round's on.
- **Real-table dealing order**: cards are dealt, and prompts/actions are
  taken, from the dealer's left to right — the rightmost spot you're playing
  first, working left (mirroring how a live dealer works around a table),
  not left-to-right. The initial deal animates one card at a time
  (250ms/card) in that same order.
- **Dealer card stack**: before the hole card is revealed, the dealer's two
  cards render as a real stack — the up-card fully visible on top, the hole
  card's back peeking out just below and to the right of it — instead of
  sitting side by side. Once revealed (or during the dealer's own turn), it
  switches to the same fanned row every other hand uses.
- **Dealer's crease**: a `▓`-bordered panel of `░` felt grain frames the
  dealer's hand, running between the discard tray and the shoe — its right
  edge under the left edge of the chip chart's $1 chip, and as far from the
  tray as that is from the shoe; its bottom border is its own row just past the
  dealer's banner line. Dead center on the top border sits the **dealer's
  peek**: five gray `▒` cells (six on an even-width border), the middle one
  or two a darker `▓`, like the peek window on a real table — with the
  dealer's name left of it and total right of it (see **The top of the
  table**). Inside
  the crease, top to bottom: a row of grain, the cards lying on the felt,
  then (one line clear of the revealed cards) a centered
  **DEALER BLACKJACK** (white on maroon) or **DEALER BUST** (yellow on
  bright red) banner when either happens — and, before a round, the
  light-blue banner to deal. On the rare hand big enough to
  spill past it, the cards simply draw over the border rather than getting
  clipped or hidden. Each player column's own `▓` divider, by contrast, only
  starts at the settlement-banner row right above the wager box — it
  doesn't run up alongside the cards, so it reads as bordering just the
  wager area, not the whole spot.
- **Player column order, top to bottom**: any already-completed split
  hands' collapsed values, directly above the cards (no gap) — cards —
  the current hand's value (doubling as the Early Surrender?/Insurance?/
  Even Money?/Double? prompt when one applies) directly below the cards,
  no gap — the main settlement banner (until the hand settles, that line
  holds the **dealer's bet**: a little gold spot centered over the wager)
  — the wager box — the side bets, one
  line right under it — a row of felt — Hit and Stand — a row of felt —
  Double, Split and Surrender — a row of felt (where the rare 13+-card
  overflow ticker goes) — and, along the felt's last two rows, the side
  bets' results: the winning label(s) taking turns on one banner, then the
  combined total. So the buttons never cover a result, and a side bet that
  wins on the deal shows while you play the hand. Once the round's over and
  the buttons are gone, the results spread out into that space: a banner
  each, stacked up from the felt's last row — the dealer's bet (**MATT
  TAKES $20** in gold when the hand won; **DEALER'S BET RETURNED** on a
  push; **DEALER'S BET LOST**), then each side bet that won, by name
  (**STAR 21: ANY 20**), and Insurance, then the side bets' total under them. A
  split-ace spot is the one exception to the "collapsed values above the
  cards" convention above: since every ace-split hand is shown in full at
  once (see **Multi-hand play & splits** below), each hand's own value
  sits directly below its own cards, the same relative spot every other
  hand's value occupies — never collapsed above.
- **A gold double-line divider closes out the table**, just under the side
  bets: below it, the command-line section (the hint/message line and the
  input line) and then the stats/payout panel run the full width of the
  window, out near the rail — only the table keeps its margins. The command
  line reads "Enter command here" in gray until you type. The payout tables
  and the Session and Lifetime stats under it sit centered, as much room
  left of them as right. The line over it says what your last command or
  move did for a few seconds (a long message a little longer), then goes
  back to the hint for what to do next, so nothing stale sits there.

**Configurable table rules** (all changeable live via commands, no restart
required)

- Number of decks (1–12) and penetration (fraction of the shoe dealt before
  a reshuffle) — either a fixed value (`deckpen 0.NN`) or randomized
  (`deckpen rand`), which re-rolls somewhere in 0.65–0.80 every time a
  fresh shoe is actually cut, so the cut isn't the exact same depth every
  single shoe. A single deck is cut once fewer than 24 cards would be left,
  and a two-deck shoe is never cut deeper than 80% — see **Deck-size limits
  and running out of cards** below
- Double after split (DAS)
- Resplit aces (RSA), with a configurable max resulting hands (2–4), and an
  optional face-down deal for split-ace cards (only while RSA itself is off)
- Blackjack payout: 3:2 or 6:5
- Surrender mode: late, early (Ace up-card only, and never offered on a
  player blackjack — that's an even-money decision instead), or off
- Dealer hits or stands on soft 17 (H17/S17)
- Whether the running/true count displays at all (`hilo on/off` — it's
  still tracked internally either way, just visible or not)

Deck count, penetration, blackjack payout, and dealer soft-17 behavior —
the first four settings on the blue rules-summary line — only ever take
effect at the *next* shuffle, so you never play through one shoe under two
different rulesets. Change one mid-shoe and a "\* Rule Changes Pending \*"
flag lights up next to the card count until the next reshuffle (`newshoe`,
or the automatic one when the shoe runs low) actually applies it; until
then, the blue line and the rules on the felt keep showing what's really in
effect, not what's queued up. Every other rule (surrender, DAS, RSA — the
rest of the blue line — table limits, double options, side bets) applies
immediately.
- Max hands from splitting non-ace pairs (1–8; 2 on a single-deck shoe)
- Table min/max wagers
- Optional face-down double-down card (revealed only at the dealer's
  reveal/settlement step)
- Optional **"double on a natural blackjack"** rule (see below)

**Multi-hand play & splits**

- Bet and play 1–3 spots per round, side by side, of the table's four (1–2
  on a single-deck shoe — see **Deck-size limits and running out of cards** below).
- Splits (up to the configured max, including resplit aces) are tracked
  independently per hand, each playing out in turn in table order.
- A split spot's settlement banner tallies its hands in words — e.g.
  "2 Wins/1 Loss". A hand that was both split *and* doubled down is its own
  DDWin/DDLoss category rather than folded into the plain Win/Loss counts —
  e.g. splitting a pair, doubling one hand to a win while the other also
  wins, reads "1 DDWin/1 Win", not "2 Wins", since only one of those two
  hands actually had twice the money riding on it.
- **Split aces** always stand on the single hard total they're actually
  standing on once resolved — a hand that drew a ten-value card after
  splitting aces shows "\*21\*", never a lingering soft "\*11/21\*". Every
  ace-split hand (up to 4, with RSA) is shown in full at once, each in its
  own equal slice of the spot's column, its value directly below its own
  cards — never collapsed into the above-the-cards chip row non-ace splits
  use.

**Deck-size limits and running out of cards**

A round can run out of cards part-way through — the dealer's hand included —
if a shoe is cut too deep for the hands in play. Two layers keep that from
happening, and from mattering if it does.

*Prevention.* A round only starts if the shoe has enough cards left for the
most a round is likely to use, and the small shoes have tighter rules:

- **A single deck** only starts a round with at least **24 cards left**, so
  no new round starts once more than 28 cards (about 54%) have been dealt —
  the shoe is reshuffled first — whatever `deckpen` says (a shallower
  `deckpen` still applies). It's also held to **at most 2 spots** per round —
  1 or 2, and you can change it any time between rounds by betting on a
  spot or giving one up in the wager grid; a bet on a third spot is
  refused — and to **one split per hand**: a spot splits into at most 2
  hands, so `splitmax` and `rsa on maxsplit` are held to 2 (aces can be split
  once but never resplit). Your own `splitmax`/`rsa` settings aren't
  overwritten; they apply again on any multi-deck shoe.
- **Two decks** are never cut deeper than **80%**, whatever `deckpen` says
  (the command tells you when it caps your setting), and never with fewer
  than 15 cards left.
- **Three or more decks** need **16 cards plus 12 for every hand you're
  playing** left when a round starts: 28 for 1 hand, 40 for 2, 52 for 3. The
  shoe is cut early if a deeper `deckpen` would go past that, and a bet on
  another spot between rounds reshuffles right away if the shoe is now too
  short for that many hands, before you size a bet against its count. The
  floors come from measurement: over 200,000 rounds per row, one round never
  drew more than 25 cards with 1 hand, 37 with 2, or 44 with 3 — even for a
  player who splits and hits at every chance — so each floor clears the worst
  round seen.

The blue rules-summary line and `gamerules` show the depth a shoe is really
cut at, and the history log records it. Switching to one deck while
playing 3 spots (`decks 1`, then the next shuffle) gives up the one dealt
last automatically.

*The failsafe.* If a shoe runs out in the middle of a round anyway, the game
does what a dealer does: **the discards are shuffled back in and the round
carries on.** Every card already on the table stays put; everything else —
including cards from earlier rounds — is shuffled into a fresh order, with the
table cards counted as already dealt from it. That means the count starts
over: the running count becomes the Hi-Lo total of the cards on the table, and
the true count and the shoe's count follow from the new shuffle. A "\*\* NEW SHOE
\*\*" flash and a message tell you it happened. Rules queued for the next
shuffle are not applied mid-round. In the history log the exhausted shoe closes
with every card dealt, a new shoe row is opened (`cut_reason` `mid_round`),
and the round's hands are flagged — see **Data storage**.

*How often it matters.* Simulated in 96,000 rounds per configuration, three
play styles each (basic strategy, random legal moves, and split-and-hit
everything). Under the previous rules a round could run out of cards in a real
crash — 2 decks cut at 95% with 3 hands, for instance, about once per 12,000
rounds under basic strategy, and 3 to 8 decks at deep cuts once per 14,000 to
48,000. Now there are **no crashes anywhere**, and the failsafe itself almost
never has a job to do:

- **Single deck:** it never fires, and no line of play at all can even reach it
  — checked against every legal decision sequence on 40,000 shuffles at the
  deepest legal start.
- **Three or more decks:** it never fired in 3, 4, 6 or 8 decks × 1, 2 or 3
  hands, whatever the play style; the same exhaustive search over every line of
  play found none that needs it at the floors above (a few very branchy
  shuffles hit the search's size limit rather than being proven).
- **Two decks:** it fires only for a player who splits every pair and hits every
  hand (about 1 round in 200).

When it does fire, the round just finishes.

**Player actions**

- `Hit`, `Stand`, `Double`, `Split`, `Surrender` (late surrender only, when
  enabled), each hinted on screen for whatever's legal on the current hand.
- **Double down**: doubles the wager, draws exactly one card. With "double
  facedown" on, that card is dealt face down *only* on a hand with little
  or no bust risk — a soft total, or a hard total of 11 or fewer — computed
  from the hand's original two cards before the double card is drawn; a
  hard 12+ always deals its double card face up, so an immediate bust stays
  visible. It only flips up at the dealer's reveal step when it was dealt
  face down at all. A double that busts settles immediately either way.
- **Double on a natural blackjack** (`double blackjack on`): instead of an
  automatic 3:2 payout, a dealt blackjack prompts `Double?` (`D` accepts,
  `RETURN` declines) — a natural can never bust when doubled (Ace forced to
  1 plus any single card is always ≤21), so an accepted double just becomes
  an ordinary, still-live 3-card hand. On a dealer Ace up-card, this is only
  offered *after* even money is declined *and* the peek confirms the dealer
  does **not** also have blackjack; declining keeps the ordinary instant
  blackjack settlement.
- **Late surrender** settles immediately mid-turn — half the wager returns
  right away, posted to the settlement banner on the spot.

**Insurance, even money & the dealer peek**

- American-style peek: the dealer checks the hole card for blackjack
  whenever the up-card is an Ace or any ten-value card. A ten-value peek is
  silent (no side bet offered) — it just protects you from playing,
  doubling, or splitting into an already-decided dealer blackjack.
- On an Ace up-card only: a player blackjack is offered **even money**
  instead of insurance; every other hand is offered **insurance**, sized to
  exactly half its main wager. Insurance pays 2:1 (a 3x return) if the
  dealer has blackjack, and settles into the *same* side-bet banner as
  Power Poker/Star 21/Buster ("Side Bets Total"), not a banner of its own.
- **Early surrender** (when enabled) is offered before the peek, Ace
  up-cards only, and is never offered on a player blackjack.

**Settlement — timing and banner colors**

Every settlement type posts to its banner *as soon as it's decided*, not
all at once at the end of the round:

| Event | When it settles | Banner text | Color |
|---|---|---|---|
| Power Poker / Star 21 | Immediately after the deal (both only need the first 2 cards + dealer up-card) | side-bet label, e.g. "STRAIGHT FLUSH" | bet-specific accent |
| Insurance | The instant the dealer's hole card is peeked | "INSURANCE" (row 1), folded into "Side Bets Total" (row 2) | beige / black |
| Player blackjack (unbeaten) | Immediately, once the dealer is confirmed clean | "BLACKJACK" | yellow on dark purple |
| Dealer blackjack | Immediately, at the peek | "DEALER BLACKJACK" under the dealer's cards; each losing spot shows an ordinary "Lose – $0.00 returned" | white on maroon (dealer) |
| Dealer bust | As the busting card lands | "DEALER BUST" under the dealer's cards; each spot still standing shows its ordinary "Win"/"Double Down Win" | yellow on bright red (dealer) |
| Even money | Immediately, on acceptance | "EVEN MONEY" | white on dark green |
| Early/late surrender | Late: immediately on the action. Early: recorded up front, credited with the round | "Surrender"/"Surrendered" | white on dark green |
| Bust (hit or double) | Immediately, the instant it busts | "BUST" | white on deep red |
| Double down win/loss | With the rest of the round (needs the dealer's final hand) | "Double Down Win"/"Double Down Loss" | white on dark green |
| Ordinary win/loss/push | With the rest of the round | "Win"/"Lose"/"Push" | white on dark green |
| Dealer Buster | With the rest of the round (needs the dealer's full hand) | "N Card Bust" / "8+ Card Bust" | bet-specific accent |

**Side bets**

Three optional side bets, each with its own paytable shown live in the
stats bar, its own themed wager cell, and its own min/max bet. Every
payout figure below is just the shipped default — any of them can be
adjusted live via `powerpoker`/`star21`/`buster <category> <payout>` (see
**Command reference**), and the inline paytable updates immediately to
match, no restart needed.

- **Power Poker** — your first two cards plus the dealer's up-card, scored
  as a 3-card poker hand:

  | Hand | Pays |
  |---|---|
  | Royal Flush | 100:1 |
  | Straight Flush | 40:1 |
  | Trips | 30:1 |
  | Straight | 10:1 |
  | Flush | 5:1 |

  Requires **3+ decks** in the live shoe — firmly disabled below that (the
  odds swing too far in the player's favor with fewer decks in play).

- **Star 21** — the same three cards summed like a 21 total. Requires **2+
  decks**; the paytable itself depends on exactly how many:

  | Hand | Payout (Standard) | Payout (Double Deck) |
  |---|---|---|
  | Suited 7-7-7♦ | 2000:1 | –– |
  | Suited 7-7-7 | 500:1 | –– |
  | Suited 6-7-8 | 100:1 | 100:1 |
  | Unsuited 7-7-7 | 50:1 | –– |
  | Unsuited 6-7-8 | 30:1 | 30:1 |
  | Suited 21 | 25:1 | 25:1 |
  | Unsuited 21 | 4:1 | 4:1 |
  | Any 20 | 3:1 | 3:1 |
  | Any 19 | 2:1 | 2:1 |

- **Dealer Buster** — pays out when the dealer busts, scaled by how many
  cards it took. No deck-count restriction, but an 8+ card bust pays out
  higher on a single-deck shoe:

  | # of Cards | Payout (2+ decks) | Payout (Single Deck) |
  |---|---|---|
  | 8+ | 250:1 | **500:1** |
  | 7 | 50:1 | 50:1 |
  | 6 | 12:1 | 12:1 |
  | 5 | 4:1 | 4:1 |
  | 4 | 3:1 | 3:1 |
  | 3 | 3:2 | 3:2 |

  Whenever a shoe is cut (session start, `newshoe`, or the automatic
  post-round reshuffle) that no longer supports an enabled Power Poker or
  Star 21 bet, it's force-disabled automatically — the `gamerules` screen
  and the wager grid both reflect a locked bet as "off".

**Card counting**

- Running count and true count (Hi-Lo) are visible in the header by
  default — toggle them off with `hilo off` to practice counting blind
  (the count is still tracked internally either way, just not displayed)
  and `hilo on` to bring them back.
- The displayed count only ever reflects cards you've actually seen: it
  climbs one card at a time as the deal animates, never jumps ahead to the
  round's final value early, and excludes the dealer's hole card (and any
  face-down double-down/resplit-aces card) until it's actually revealed —
  so nothing about the count can tip you off to an outcome before the
  table shows it to you.
- The shoe reshuffle is deliberately deferred until you're back at the
  betting screen between rounds (never mid-round), so a count you bet off
  of is never invalidated partway through a hand.
- A "** NEW SHOE **" flash lights up the command-line input the instant a
  fresh shoe cuts in, so it's hard to miss even mid-focus.

**Bet spread reference**

A full-screen `betspread` table with $10/$25/$100 minimum-table variants,
each showing 1:10, 1:12, and 1:15 spreads by true count, as a quick
reference while you play.

**Sound effects**

Optional audio cues. On macOS one small player (macOS's own `NSSound`,
through `osascript`) starts with the game, loads every sound once, and plays
each cue the moment it's asked — no new process per sound, and at most four
copies of a sound at once (the oldest is cut off), so a fast deal stays
crisp and doesn't stutter the Mac's other audio. Elsewhere (or on a Mac
where that player can't start) they play through whichever of `afplay`/
`paplay`/`aplay`/`ffplay`/`mpg123` is on your system `PATH` (at most four at
once); the game runs completely fine with no sound at all
if none of those are found. Drop the
matching file into `blackjack/sounds/` (see that folder's own
`README.md`) and it plays automatically, no restart or config needed:

| File | Plays when |
|---|---|
| `card-deal.mp3` | Each card dealt to any hand — the initial deal, a player hit/double/split, or a dealer hit — and each face-down card (the dealer's hole card, a face-down double/RSA card) turning face up. The dealer's own busting card plays this same file, just ~10% louder, instead of `bust-sound.wav`. |
| `sidebet-normal-win.wav` | A side-bet win paying 49:1 or lower, **and** any unbeaten player blackjack, the instant its "BLACKJACK" banner shows (an even-money take shows its own "EVEN MONEY" banner instead and doesn't get this). |
| `sidebet-big-win.wav` | A side-bet win paying 50:1 or higher. |
| `wager-win.wav` | A round that settles with a positive net return overall — except when you're only playing one hand and that hand is the blackjack that just played `sidebet-normal-win.wav`: it alone marks the win then, so this one is skipped rather than doubling up on the same event. Playing more than one hand always gets both, since the win sound there is about the round's overall result, not just the one blackjack hand. |
| `bust-sound.wav` | A player hand busting (a hit, or a face-up double-down), a doubled hand that loses without busting, or a confirmed dealer blackjack (once per round, regardless of push/loss/even-money on any one spot) — not the dealer's own bust. |

A plain main-wager loss, push, or surrender (no double, no bust) stays
silent; only a win, a bust, a losing double, a player or dealer blackjack
adds a sound beyond the ordinary card-deal ones.

**Bankroll and statistics**

- A **lifetime** panel and a **session** panel, side by side (a dotted line between them), both read
  straight from the history database (see **Data storage**) — the Main UI
  shows both in full (2 sub-columns apiece); the full-screen `stats` command shows the same two tables, plus
  a dedicated payout/occurrence table per side bet underneath them (see
  below). Every table follows the same convention throughout: names
  left-aligned, values right-aligned, columns fixed-width so nothing
  staggers row to row.
- **Lifetime**: EV % (on main wagers only), total lifetime/main-bet/
  side-bet P/L $, Power Poker P/L $, Star 21 P/L $, Dealer Buster P/L $,
  total dealer tips $ (what your dealer's bets have cost you — see
  **Dealers**), sessions played, total hands dealt, wins/losses/pushes/surrenders.
- **Session**: player/dealer wins, pushes, surrenders, doubles, splits,
  player/dealer blackjacks, Dealer 21s (every round the dealer's hand made
  21, blackjacks included), shoes played (in quarter shoes, from 0.00 at
  the start of a session: each shoe counts by how far it's been played
  toward its cut card, so it reads 0.25 → 0.50 → 0.75 → 1.00 → 1.25 … as
  you play; a shoe replaced early with `newshoe` counts only the part
  played), hands dealt, session/main/side-bet P/L $, dealer tips $ (the
  session's, as above), aces / tens split on one row (the number of times you split a pair of
  aces, not the number of aces involved; the same for ten-value
  pairs), dealer busts, and your **current streak** — "W2"/"L3"/"P1"-style,
  a run of consecutive hands with the same result (win, loss, or push). A
  different result starts a fresh streak; a surrender doesn't touch it.
- On the full-screen `stats` screen, each column of the two tables is
  sized to fit: names left-aligned, values right-aligned, with a fixed gap
  between the longest name and the longest value.
- **Side-bet tables** (full-screen `stats` only): Power Poker, Star 21,
  and Buster each get their own table, titled with that bet's lifetime
  P/L (e.g. `STAR 21 -- P/L: +$925.00`), sorted lowest payout to highest,
  showing every category's current payout, how many times it's been
  *dealt* (occurred at all, wagered on or not), and how many times it's
  actually *won* (occurred **and** you had a wager on it that round). That
  data exists to help gauge whether a payout (adjustable live — see
  **Side bets**) is priced the way you want it, not just to show off a
  big number — so under each title a **Tracked** line says exactly what
  the counts are out of: *Dealt* ÷ hands and *Won* ÷ bets are true rates.
  Power Poker and Star 21 are judged on every spot's starting hand;
  Buster on every dealer hand played out (the dealer plays out whenever a
  hand is still live or a Buster bet is riding — otherwise it can't bust,
  so those rounds aren't counted). All of it comes from the hands the
  history database recorded; the side-bet counts an older version of the
  game kept aren't added in, because they began partway through its play
  and nothing records how many hands they cover (they're kept, as
  imported, in `imported_stats`). Star 21 always shows its full 9-category standard table
  and Buster its 6-category multi-deck table here, regardless of the
  shoe's live deck count, so this history reads the same no matter what
  the table's playing right now — only the *live* inline payout table on
  the Main UI tracks the deck-count-specific variant actually in effect.
- Both panels hold their pre-round numbers for the whole round and only
  catch up to the real values once it's fully settled — even though some
  outcomes (an immediate blackjack, a side bet win) are internally decided
  well before that. Without this, those numbers ticking up early would be
  its own tell, well before the deal animation or a settlement banner
  actually shows you the result.
- **Every number on both panels is computed from the history database** —
  nothing in the game keeps its own running totals. Lifetime means
  everything in the database (plus any lifetime numbers from before the
  database existed, imported once — see **Data storage**); session means the
  current session's hands. There is no command to zero the lifetime numbers,
  because that would mean erasing data: to start over with a clean slate,
  launch with a different database file (`python3 -m blackjack --db
  ~/fresh.db`) and the old one stays exactly as it is.
- **Net Return**: a running "Net Return: -$X.XX" figure at the top left of
  the felt, under the table's limits, tracking this round's cumulative result
  across all your spots' main wagers, side bets, insurance, and dealer's
  bets combined.
  It starts as the negative of everything wagered (a debit) the instant
  your wagers are dealt, and climbs back toward — and past — zero as
  results settle in, same as the stats panel: nothing updates ahead of an
  animation or a settlement banner actually showing it to you. It
  disappears once you press RETURN to move past a settled round, and
  reappears the moment your next round's wagers are dealt.

**Dealers**

- A dealer runs the table, named on the crease's top border left of the
  peek. A new one takes over at the start of every session and after every
  six shoes within one, picked at random from the roster — never one who
  dealt either of the last two shifts, so no one deals twice in any three
  rotations in a row (that holds across sessions too). The CLI flashes
  **NEW DEALER** the way it flashes **NEW SHOE**, alternating the two when
  both happen at once; a session's first dealer is simply there when it
  opens.
- The roster starts with ten: Aster, Barret, Dong, Kayla, Matt, Oswego,
  Raysha, Steve, Thi, and Xiang. `hire NAME` adds a dealer (up to 12
  characters; typed all in lower case, it's capitalized), `fire NAME` lets
  one go — at least three stay, the minimum the rotation needs. Firing the
  dealer on duty brings the next one in at once (between rounds only).
  `dealers` lists the roster, who's dealing, and who's sitting out; the
  `gamerules` screen shows the same. The roster and the last two dealers are
  saved with your table rules, and the history database records who dealt
  every shoe and every hand (`dealer_name` — see **Data storage**): the
  floor's **Data** menu shows it as **P/L by Dealer**, and as who dealt each
  session in its detail.
- **The dealer's bet** — a tip, played the way it often is on a real
  table: a bet for the dealer riding on your hand. The little gold spot over
  each wager says *Dealer* until there's one on it; click it (or press UP
  from the wager) and type an amount — from $1 up to that spot's own bet,
  in chips. It comes out of your Session Balance with the hand's bet when
  the round's dealt, and it's for that round only: the spot is clear again
  for the next. It rides on the hand, and keeps up with it: **split**, the
  new hand gets a dealer's bet of the same size, and **doubled**, the
  hand's dealer's bet doubles too — each only if your Session Balance
  covers it on top of the split or double; if it doesn't, the split or
  double still goes ahead (if you can cover that), just without the extra
  tip. Each hand's tip goes the way of the hand: if the hand wins, the tip
  wins at the hand's odds (even money, 3:2 on a blackjack) and the dealer
  takes the tip and its winnings; if it loses, the house keeps it; if it
  pushes, it comes back to you. Lowering the spot's bet under it brings it
  down too. Every tip is recorded with its hand and its dealer
  (`dealer_bet`, `dealer_bet_pl`, `dealer_take` — see **Data storage**) and
  counts in your P/L as **Dealer Tips** — what your tips cost you: a row of
  its own in the Session Stats and (as **Total Dealer Tips**) the Lifetime
  Stats, so Main Bet, Side Bet and Dealer Tips add up to the P/L; a
  **Tips** column in the floor's Historical Session Data and P/L by Dealer;
  and a line in each session's detail.

**Shoe/session management**

- `newshoe` and `newsession` (each with a RETURN confirmation) reshuffle
  the shoe, or reshuffle plus reset session stats. Neither one touches
  your bankroll; after `newsession` the chips you hold carry over as the new
  session's buy-in.
- `bank reset` (RETURN confirms) resets just the Total Bankroll to its default,
  independent of the shoe or any stats. The casino bank records it as a
  deposit or withdrawal of the difference.
- `newsession` ends the current session in the history log and starts a new
  one, so the session panel starts over; nothing is ever erased.

**Data keeping**

- **A SQLite history log** at `~/.cs-blackjack/blackjack.db` records every
  settled hand (cards, bets, outcome, P/L, side bets, insurance, and the
  Hi-Lo running/true count and shoe depth the round started at), every
  session, and every shoe — readable from any SQLite tool without launching
  the game. See **Data storage** for the schema.
- **Every shuffle is recorded exactly**: each shoe gets a `shoe_id`, its
  deck count, its penetration setting, and its full card order as run-together
  tokens (`K♣T♦3♠…`), so any past hand can be replayed against the cards
  that were actually coming. The order is held only in memory while the shoe
  is in play — the database gets each round's dealt cards as the round ends,
  and the never-dealt remainder, marked off after a `|`, when the shoe is
  retired (including when you quit, press Ctrl-C, or close the window) — so
  it can't be peeked at mid-shoe.
- **New tracked metrics**, kept per session and all-time: max drawdown,
  longest win/loss/push streaks, biggest hand win and loss, and results by
  hand type (hard / soft / pairs / blackjacks / doubled / split), shown in a
  new block at the bottom of the `stats` screen. **Max drawdown** is the
  lowest your running blackjack P/L (main wagers and side bets, round by
  round) has ever been: all time, counted from $0 at the first hand in the
  history database; this session, from $0 at the session's first hand. It
  reads $0.00 if you've never been below even. (The stats screen shows no
  bankroll figures: the bankroll is the casino bank's, and deposits and
  withdrawals would muddy them.) The Main UI's panels are unchanged.
- **`export`, `backup`, `backups`, `restore`** — CSV/JSON export, an
  `export mysql` script that recreates the whole database in MySQL/MariaDB,
  and validated snapshots that can be restored (with an automatic safety
  backup first). Pandas reads the database directly — see **Analyzing with
  pandas**.
- **Safer saves**: atomic writes, a schema version, and a corrupt save file is
  set aside instead of overwritten.
- A round you quit in the middle of (or Ctrl-C out of) is logged with its
  unsettled hands as `abandoned`, wager forfeited — matching what your saved
  bankroll actually does. Nothing in the game erases the history log.

**Mouse or keyboard**

- The betting grid's wager and side-bet cells can be clicked directly, in
  addition to arrow-key navigation.
- **Arrow-key navigation is direction-relative**, matching the cells'
  actual on-screen layout instead of a fixed left/right-for-spots,
  up/down-for-bet-type scheme: `LEFT`/`RIGHT` on a main wager cell moves
  between spots as before; `DOWN` from a main wager cell drops onto that
  spot's side-bet row, landing on Star 21 (the enabled bet closest to
  center) or whichever enabled side bet is closest to it; `LEFT`/`RIGHT`
  on a side-bet cell moves across the whole side-bet row as one continuous
  strip, crossing straight from one spot's Buster cell into the next
  spot's Power Poker cell at the boundary; `UP` from any side-bet cell
  returns to that same spot's own main wager cell. A disabled side bet is
  skipped entirely, same as before.
- The command line can be focused either by clicking it or by pressing `/`
  — typing never lands in the command line any other way, so a stray
  keystroke mid-round can't silently start building a command behind your
  back.
- Clicking anywhere that isn't a wager cell, a side-bet cell, or the
  command line clears whatever's currently highlighted; clicking a real
  cell (or using the arrow keys, or `/`) highlights it again as normal.
- Keyboard input queued up while a settlement banner is still cycling is
  discarded before the next hand starts, so a stray extra RETURN press
  can't accidentally fire an action on the next deal.

**Reference windows**

`help`/`?` for the command list, `gamerules` for the active table rules
(including any side bet currently deck-locked), `stats` for the full
lifetime/session numbers (plus the history-database block), `backups` for
saved backups, and `betspread` for the bet-spread reference tables — all
one keypress away, no need to memorize anything up front. Each opens as a
bordered window over the table, sized to what's in it (up to the screen),
with a little room inside the border. ↑/↓, PgUp/PgDn, Home/End and the
scroll wheel scroll one that's taller than the screen (▲/▼ mark more above
or below); on `stats`, ←/→ turn between games' pages. Clicks and other keys
leave it open: **Esc** is the only way out.

### Requirements

- Python 3.9 or later
- The standard library `curses` module — this ships with Python on Linux
  and macOS; on Windows you'll need to `pip install windows-curses` first
- The standard library `sqlite3` module (ships with Python) for the history
  database
- A full-screen terminal window (see **Full screen, on black** above) at least
  **187x52** — below that size it shows "The table doesn't fit in this
  window." with the size it needs, instead of the table

No third-party packages are required to run the game itself.

### Download & Install

```bash
git clone <repo-url>
cd Baddies-Casino
```

That's it — `blackjack` is pure standard library, so there's nothing to
`pip install`.

### Launch

Run it as a module from the repository root:

```bash
python3 -m blackjack
```

from any folder with the `blackjack` shell alias (see **Shell aliases**), or
pick it from the casino floor (`python3 -m casino`, or `casino`; see **The
Casino Floor**). `exit` takes you to the floor, however you started; `quit`
closes everything. The game goes full screen on launch, then asks for your
buy-in (see **The Bank**). Your
wagers and table rules are saved to `~/.cs-blackjack_state.json` and reloaded
automatically the next time you launch; your bankroll is the casino bank's
(see **The Bank**). (Your data keeps the game's earlier
name, `cs-blackjack`, so existing saves and history carry straight on.)
Every hand, session, and shoe is
logged to a SQLite database at `~/.cs-blackjack/blackjack.db`, and all of
the game's lifetime and session stats are computed from it — see **Data
storage** below.

To start with a clean slate without deleting anything, point the game at a
different database file (it's created if it doesn't exist):

```bash
python3 -m blackjack --db ~/blackjack-2027.db
```

The original database is left exactly as it was, and you can go back to it
any time by launching without `--db`.

### Playing

- **Betting grid**: arrow keys (or a mouse click) move between the wager
  cells for each spot (main wager plus the three side bets); type digits to
  set an amount for the highlighted cell, then RETURN to confirm it (or to
  deal, once your wagers are set). The command line reads "`[RETURN] to
  Deal`" by default; after a new shoe/session message shows there instead,
  it reverts back to that default 2 seconds later.
- **Half-dollar wagers**: the main wager cell (not the side bets, which
  stay whole-dollar) also accepts a decimal point — type e.g. `25.5` and
  it commits rounded to the nearest 50 cents, same [table min, table max]
  check as any other wager. That's what lets a $25 bet actually collect
  its full 3:2 blackjack payout ($37.50) instead of losing the odd fifty
  cents to a whole-dollar-only bankroll.
- **In a hand**: `SPACE` Hit, `RETURN` Stand, `D` Double, `P` Split, `X`
  Surrender — or click the buttons under the hand being played: **Hit
  (Space)** and **Stand (Return)** on top, the smaller **Double (D)**,
  **Split (P)** and **Surrender (X)** under them. A move that isn't allowed
  right now shows grayed out and does nothing. The prelim questions get
  buttons too (Insurance / Even Money and No, Surrender and Continue, Double
  and No). Buttons only show while a hand is being played; once it's over,
  the spot's result banners take that space back.
- **Prelim prompts** (shown with their own key hints on screen): early
  surrender (`X` surrender, `RETURN` continue), insurance/even money
  (`SPACE` yes, `RETURN` no), and — with `double blackjack on` — the
  natural-blackjack double offer (`D` double, `RETURN` decline).
- **Commands**: click the input line (or press `/`) and type at the bottom
  of the screen. Run `help` at any time for the full, up-to-date command
  reference — it covers every rule toggle, bankroll/table-setup command,
  side bet configuration, and shoe/session control.

### Command reference

**Rules**

| Command | Effect |
|---|---|
| `das on/off` | Double after split |
| `rsa on/off [maxsplit N]` | Resplit aces (max resulting hands, up to 4; single deck: aces can't be resplit) |
| `rsa facedown on/off` | Deal split-ace cards face down (RSA off only) |
| `bj32` / `bj65` | Blackjack pays 3:2 or 6:5 (next shuffle) |
| `surr late/early/off` | Surrender mode |
| `h17` / `s17` | Dealer hits / stands on soft 17 (next shuffle) |
| `decks N` | Number of decks, 1–12 (next shuffle); a single deck allows 2 hands max and one split per hand |
| `deckpen 0.NN` | Deck penetration before reshuffle (next shuffle); a single deck is cut when fewer than 24 cards would be left, two decks max 0.80, 3+ decks when fewer than 16 + 12 per hand would be left |
| `deckpen rand` | Random penetration, 0.65–0.80, re-rolled on every new shoe (next shuffle) |
| `splitmax N` | Max hands from splitting non-ace pairs (single deck: 2 — one split per hand) |
| `tablemin N` / `tablemax N` | Table wager limits |
| `double facedown on/off` | Deal the double-down card face down |
| `double blackjack on/off` | Offer a double instead of an automatic 3:2 payout on a natural |
| `hilo on/off` | Show/hide the running and true count (still tracked either way) |

**Bankroll**

| Command | Effect |
|---|---|
| `bank N` | Set the Total Bankroll to N |
| `bank add N` | Add N to the Total Bankroll |
| `bank reset` | Reset the Total Bankroll to its default (RETURN confirms) |
| `bank default N` | Set the bankroll `bank reset` resets to |

The Total Bankroll is the casino bank's, shared by every game: `bank N`,
`bank add N` and `bank reset` are recorded there as deposits or withdrawals
(see **The Bank**), and leave the chips on the table as they are.
`bank default` is a blackjack setting.

**Chips**

| Command | Effect |
|---|---|
| `buyin N` | Buy N dollars of chips (in $5 steps), the biggest chips that make it, from the Total Bankroll |
| `buyin green8 red20 black2` | Buy exactly those chips (`8green`, `greenx8`, `greens8`, and `maroon` for the plaque work too) |
| `colorup black5 purple` | Trade five blacks for a purple (up only; the Session Balance doesn't change) |

**Spots**

There's no command for how many hands to play: a bet on a spot takes it.
Arrow keys (or a click) move around the betting grid, digits set the
highlighted cell, and RETURN confirms it (or deals, when nothing's pending
— or click **Deal**). Start on any open spot; for more hands, bet on the
open spot beside one you're playing, up to 3 side by side (2 on a single
deck). A bet of 0 gives a spot, and its side bets, up again, from either
end of yours. Side bets need a bet on their spot.

**Side bets**

| Command | Effect |
|---|---|
| `powerpoker on/off [minbet N] [maxbet N]` | Requires 3+ decks in the live shoe |
| `star21 on/off [minbet N] [maxbet N]` | Requires 2+ decks (2 decks uses its own paytable) |
| `buster on/off [minbet N] [maxbet N]` | No deck restriction; single deck pays 500:1 on an 8+ card bust |
| `powerpoker <category> <payout>` | Adjust a Power Poker payout, e.g. `powerpoker royalflush 60` |
| `star21 <category> <payout>` | Adjust a Star 21 payout, e.g. `star21 suited777d 3000` or `star21 unsuited21 9` |
| `buster <category> <payout>` | Adjust a Dealer Buster payout, e.g. `buster 8+ 300` or `buster 7 50` |

A payout change applies to every table variant that shares that category
key — e.g. `star21 unsuited21 9` updates both the standard and the
double-deck Star 21 tables at once, so the odds stay consistent
regardless of how the deck count changes later. Payouts persist to disk
like everything else, so they carry over between sessions.

A payout is typed as the multiplier it pays (`N` to 1), and one that isn't
a whole number is shown as the fraction it equals: `buster 3 1.5` reads
**3:2** on every payout table, `buster 3 2.5` reads **5:2**.

**Shoe / session**

| Command | Effect |
|---|---|
| `newshoe` | Reshuffle a fresh shoe (RETURN confirms) |
| `newsession` | Start a new session on a new shoe (session panel starts over, bankroll untouched; RETURN confirms) |

**Dealers**

| Command | Effect |
|---|---|
| `dealers` | List the roster: who's dealing, who's sitting out |
| `hire NAME` | Add a dealer to the rotation |
| `fire NAME` | Let a dealer go (at least 3 stay; the dealer on duty can only go between rounds) |

**Data & backups** (see **Data storage** below)

| Command | Effect |
|---|---|
| `export [hands\|sessions\|shoes\|stats\|all] [csv\|json]` | Write history (or the stats counters) to `~/.cs-blackjack/exports/` |
| `export mysql` | Write the whole database as a MySQL/MariaDB `.sql` script to `~/.cs-blackjack/exports/` |
| `backup` | Snapshot the history database + live state to `~/.cs-blackjack/backups/` |
| `backups` | List saved backups |
| `restore <name>` | Replace all blackjack data with a backup (type `confirm`; a safety backup is taken first; your casino bank balance is kept) |

**Reference**

| Command | Effect |
|---|---|
| `betspread` | Show the $10/$25/$100 bet spread reference tables |
| `help` / `?` | Show the full command list |
| `gamerules` | Show the full table-rules screen |
| `stats` | Show the lifetime/session stats screen |
| `exit` | Save and go back to the casino floor (it opens even if you launched blackjack on its own) |
| `quit` | Save and close Baddie's Casino |

Side bet payout odds are always shown live in the stats bar below the
table, so there's no separate command to look them up.

### Round flow

1. **Wager** — set your main wager(s) and any side bets, then RETURN to
   deal.
2. **Deal** — each active spot gets two cards, then the dealer, twice —
   rightmost spot first, animated one card at a time.
3. **Side bet settlement** — Power Poker and Star 21 settle and pay out
   immediately; nothing about them waits on the peek or your play.
4. **Peek / insurance / even money / early surrender** — only on an Ace or
   ten-value dealer up-card. Insurance settles the instant the peek
   happens.
5. **Blackjack settlement** — any player and/or dealer blackjack settles
   here (or, with `double blackjack on`, offers a double instead of an
   automatic payout once a dealer blackjack is ruled out).
6. **Play** — each live hand plays in turn, in table order; a surrender or
   a bust on that hand settles immediately, right there, rather than
   waiting for the rest of the round.
7. **Dealer's hand** — drawn according to the configured S17/H17 rule.
8. **Main wager + Buster settlement** — every hand not already settled pays
   or forfeits here, and Dealer Buster (which needed the dealer's complete
   hand) settles alongside it.

### Project structure

| File | Responsibility |
|---|---|
| `../bin/casino`, `../bin/blackjack` | Launchers the `casino` / `blackjack` shell aliases run: each game from any folder, without changing it |
| `../bin/install-aliases` | Adds those aliases to `~/.zshrc` (or `--rc FILE`), in one marked, backed-up block |
| `../bin/build-app` | Builds the Mac app, `Baddie's Casino.app`, with its icon from `../assets/app-icon.png`: it opens the casino in a Terminal window of its own, which closes when the casino quits |
| `../casino/floor.py` | The casino floor (`python3 -m casino`, via `../casino/__main__.py`): the sign, the banner, the Games / Bank / Data menus, launching a game |
| `../casino/marquee.py` | The marquee lights chasing clockwise round the screen's edge |
| `../casino/data_views.py` | The Data windows: choosing a game, its Historical Session Data (table and session detail), its P/L Chart |
| `../casino/charts.py` | Braille line charts (pure text) |
| `../casino/records.py` | What a game hands the Data menu: its sessions, and its P/L round by round |
| `../casino/tui.py` | The floor's shared curses pieces: colors, boxes, scrolling lists, waiting for a key while the marquee moves |
| `records.py` | Blackjack's sessions and round-by-round P/L for the Data menu, read-only from the history database |
| `../casino/bank.py` | The casino bank: the shared bankroll in `~/.baddies-casino/bank.json` (atomic, locked writes; deposits, withdrawals, and winnings per game) |
| `bank.py` | Blackjack's link to the casino bank: opening it, and carrying blackjack's old bankroll into it the first time |
| `cards.py` | `Card`, `Shoe` (shuffling, drawing, Hi-Lo running/true count) |
| `hand.py` | `Hand` — cards, totals (soft/hard), blackjack/bust/split/double state |
| `dealer.py` | Dealer drawing logic (S17/H17) |
| `dealers.py` | The dealer roster and rotation: the starting ten, who deals next, `hire`/`fire` name rules |
| `sidebets.py` | Power Poker / Star 21 (standard + double-deck) / Dealer Buster evaluators and their deck-count gating |
| `rules.py` | `Rules`/`SideBetRules` — every configurable table rule, with JSON (de)serialization |
| `stats.py` | `Stats` — the lifetime/session numbers the panels show (a read-only snapshot of what the database says) |
| `persist.py` | Load/save the live game state (rules, wagers) to `~/.cs-blackjack_state.json` (atomic writes, schema version, corrupt-file quarantine) |
| `history.py` | The SQLite history log (`sessions`/`shoes`/`hands` in `~/.cs-blackjack/blackjack.db`), every stat query, plus `export` (CSV/JSON/MySQL), `backup`, and `restore` |
| `commands.py` | Parses and applies every CLI command |
| `engine.py` | `GameSession`/`Round` — the full round state machine: dealing order, prelim prompts, player actions, settlement timing |
| `ui.py` | The `curses` TUI: layout, rendering, animation, input handling |
| `sound.py` | Fire-and-forget sound-effect playback (see `sounds/README.md`) |
| `__main__.py` | `python3 -m blackjack` entry point (`--db FILE` picks a different history database) |
| `tests/` | The test suite and analysis tools — see **Testing** |

### Testing

The `tests/` folder holds checks that drive the real game code (not copies of
it) against known answers. It uses only the standard library, apart from one
optional package for the on-screen tests, and every script runs with its own
throwaway home folder, so **it never touches `~/.cs-blackjack` or your saved
game**.

```bash
python3 -m unittest discover -s tests -v      # everything (about 3–4 minutes)
python3 tests/check_failsafe.py               # or any one check on its own
CSBJ_FULL=1 python3 -m unittest discover -s tests   # also the mutation check and a longer audit
```

| Script | What it proves |
|---|---|
| `check_failsafe.py` | The mid-round reshuffle: every draw path (deal, hit, double, both split draws, the dealer), the cards on the table stay put, the count and card accounting stay exact, and the prevention limits and their messages |
| `check_split_cap.py` | One split per hand on a single deck, and only there |
| `check_history_reshuffle.py` | How the log records a round that ran the shoe dry (start shoe, the `reshuffled_mid_round` flag, the exact cards of both shoes), the dealer of every shoe and hand (one let go mid-shoe included), and upgrades of older database versions (the dealers filled in where the saved rules show them; an upgrade that fails part-way leaving the database as it was) |
| `check_stats_and_import.py` | Every lifetime and session figure comes from the database; the one-time import of an older game's stats (including negative figures); `newsession`, `bank reset`, and `--db` |
| `check_launchers.py` | The shell aliases: the launchers from another folder (a same-named module there isn't picked up instead), and the installer (added once, updated in place, backed up, written through a symlink, the rest of the file untouched, the aliases working in zsh). On macOS, the Mac app's builder: the app's Info.plist, version and notice, its launcher and the command it has Terminal open (the casino with `--app`, a path with spaces quoted), the icon in all ten sizes, a rebuild replacing only its own app, and an icon that isn't square refused, a small one noted, a missing one reported |
| `check_table.py` | The table's look apart from the screen: the rules on the felt follow the rules in play (a change waits for the next shoe), the limits line (as one range, bet by bet, shortened when tight, on two lines when tighter still), the dealer's bet (its limits, cleared after each round, matched on a split and a double when the Session Balance covers it, what a win, a blackjack, a push and a loss do with it, recorded with each hand, and the Dealer Tips stats), chip colors by wager, the shoe/tray gauge (the cut card coming up toward the front), the shoe count the card backs alternate on, the dealer rotation (every session and six shoes, none twice in three, carried across sessions), `hire`/`fire`, and the peek's size |
| `check_casino.py` | The casino bank (the balance rule, two programs sharing it, a failed write, a corrupt file), chips (a buy-in's seat, wins and losses settling against the Session Balance only, `buyin`/`colorup`, cash-out on leaving, a dead game's seat cashed in, the buy-in window's rules), the session log's game/buy-in/cash-out and W-L-P-X, blackjack's old bankroll moving in exactly once and never being lost, blackjack's bank commands and results landing in the right column, the floor's layout, menus (Bank flowing into Data), focus, clicks, and bank options, the marquee (a light every third outer cell at every window size, alternating with no seam, moving clockwise), the line chart, and blackjack's records read back exactly and read-only (each session's dealers, and P/L by Dealer adding up to the sessions) |
| `check_data_safety.py` | `export`, `backup`, `restore` (and rejecting bad backups), crash recovery, corrupt or newer files, atomic saves, and playing on with no database |
| `check_locked_db.py` | Another program holding the database: nothing is dropped or mis-attributed, and it all lands, in order, once the lock lifts |
| `check_audit.py` | Thousands of random rounds with the log attached, checked against ground truth: bankroll conservation, the casino bank getting exactly the table's P/L, the exact cards dealt, every stat against an independent implementation, the running counts |
| `check_ui.py` | The real screen in a pseudo-terminal: the buy-in window (and Cancel), the balances and chip chart top right, the limits and Net Return top left, the counts under the tray, the title in the bottom rail, the dealer's chip rack, the move buttons in two rows (a click on Stand) and the light-blue banner to deal (a click on it), the Game Rules window (bordered, sized to fit, only Esc closes it), the table's gold rail and divider, felt and its `▓` margins, crease, the dealer's peek, name and total, rules line under the crease, the BADDIE'S logo on the felt (and the cards dealt over it), the dealer's bet spots, the main wager's rectangle and `▼`, the NEW DEALER flash, shaded betting spots and chips, shoe and tray, the brighter felt under the spot being played, and cards (white faces squared off half a cell in, the shadow round them and between fanned cards, the back alternating blue/red by shoe), the one-line side bets (the idle Power Poker spot's muted magenta), the centered stats, the deck rules and their messages, a mid-hand reshuffle on screen, what's saved on quit / `SIGTERM` / `SIGHUP`, the casino floor by keyboard and mouse (its colors and margins, the marquee lit and chasing clockwise, blackjack launched from it, the bank options, all three Data windows), both games started from another folder through the aliases' launchers, the smallest window the table fits in (the size it asks for, exactly), and a dealer's bet played through (UP from the wager, the round's results stacked once it's over, the hand's row in the history). Needs `pip install pyte`; skipped without it |
| `tools/mutation_check.py` | Injects known bugs and confirms the checks above fail for each — a check that can't fail proves nothing |
| `tools/consumption.py`, `tools/montecarlo.py`, `tools/adversary.py` | The measurements behind the minimum-cards floors: cards used per round, crash / failsafe rates per configuration over millions of rounds, and a search over every legal line of play (run them directly; `--help`-style usage is in each file's docstring) |

Runs are repeatable: the game's shuffles use a fixed seed unless you set
`CSBJ_SEED=n`.

### Data storage

The casino and the game keep three kinds of data: the bankroll, the live
game state, and the history log.

| Where | What |
|---|---|
| `~/.baddies-casino/bank.json` | The casino bank: your bankroll, shared by every game, with what each game has won, every deposit, withdrawal, buy-in and cash-out, and a seat for each game being played right now (see **The Bank**). Written the moment anything changes. |
| `~/.cs-blackjack_state.json` | Blackjack's *live* game state: table rules, side-bet payouts, and wagers. Written after every round and on quit. |
| `~/.cs-blackjack/blackjack.db` | The *history log*: a SQLite database with every hand, session, and shoe ever played, and the source of every stat the game displays. Append-only — nothing in the game erases it. |
| `~/.cs-blackjack/exports/` | Files written by `export`. |
| `~/.cs-blackjack/backups/` | Snapshots made by `backup` (and the automatic safety backup before a `restore`). |

Delete `~/.cs-blackjack_state.json` to reset the live state back to
defaults (your bankroll, in the bank, is unaffected). To start over with fresh stats, launch with `--db <file>` (see
**Launch**) rather than deleting anything; deleting `~/.cs-blackjack/` erases
the history for good.

**Stats come from the database.** The lifetime and session panels are
computed from the `hands`, `sessions` and `shoes` tables after every round.
Hand tallies count settled hands; the money figures also include the
forfeited wager of a hand still unsettled when the game was quit. Before the
database existed, the game counted lifetime numbers itself and kept them in
the state file: the first launch that finds them imports them into the
database's `imported_stats` table (only the part the database doesn't
already hold), and from then on the state file no longer carries any stats.
Figures come across with their sign (a losing side bet stays a loss). The
older side-bet dealt/won counts are stored too, but not shown in the
side-bet tables (see **Bankroll and statistics**). Until
that import succeeds they stay in the state file untouched, so they can never
be lost. (They go into the first database the game opens after the
upgrade — if that's a fresh `--db` file rather than your usual one, that's
where they land.)

**Safer saves.** The state file is written to a temporary file and renamed
into place, so a crash or full disk mid-save can't leave a truncated file,
and it carries a `schema_version`. If the file ever can't be read, it's
renamed aside to `~/.cs-blackjack_state.json.corrupt-<timestamp>` (and the
game says so on launch) rather than being silently overwritten by the next
save. The history database is versioned with SQLite's `user_version` and
upgrades itself on launch. If the database can't be opened at all, the game
tells you at launch and plays on without logging — history problems never
stop a hand.

**If another program has the database locked** (a SQLite browser sitting on an
open edit, say), the game keeps playing and holds what it couldn't write — every
round, and every shoe change (a shoe closing, the next one being cut, including
a mid-round reshuffle) — in memory, in order, and the stats screen notes how
many rounds are waiting. The next successful write, or the game quitting, saves
them all, each attached to the right shoe and session. Only if the lock is still
there when the game closes do those waiting rounds go unsaved; whatever was
already written is untouched, and a `newsession` or `restore` requested while
the database is busy is declined or carried on in the current session rather
than half-done.

#### The history database

Open it with any SQLite tool, **without launching the game** — the `sqlite3`
command line, [DB Browser for SQLite](https://sqlitebrowser.org/), DBeaver,
DataGrip, TablePlus, pandas (`pd.read_sql`), and so on:

```bash
sqlite3 -header -column ~/.cs-blackjack/blackjack.db \
  "SELECT session_id, started_at, hands_played, net_pl, max_drawdown FROM sessions ORDER BY session_id DESC LIMIT 5"
```

> It's a **SQLite** database, not a MySQL server, so a MySQL client such as
> MySQL Workbench can't open the file directly. To use it from MySQL, run
> `export mysql` in the game (see **Using it from MySQL** below) — it writes
> a script that recreates every table, row and view.

Conventions: timestamps are UTC ISO-8601 text (`2026-09-29T15:04:05Z`; use
`datetime(col, 'localtime')` in SQLite to convert); booleans are `0`/`1`;
money is dollars. A **card** is a two-character token — rank (`T` = ten)
then suit glyph, e.g. `T♦`, `K♣`, `3♠` — and a **card sequence** is those
tokens run together, e.g. `K♣T♦3♠`, so it splits cleanly every two
characters.

**`sessions`** — one row per session. A session runs from launch (or from
`newsession`) until the next of those or quit. If the game is killed rather
than quit, the leftover session is closed as `abandoned` the next time it
launches. The row is updated after every round, so it's always current.

| Columns | Meaning |
|---|---|
| `session_id`, `started_at`, `ended_at`, `end_reason` | `end_reason`: `quit`, `newsession`, `restore`, or `abandoned` (databases from older versions of the game may also contain `hardreset`); `ended_at` is `NULL` while running |
| `game` | The game played: `Classic Blackjack` (every session from before schema v6 is too) |
| `buy_in`, `cash_out` | What the session bought in (its opening buy-in plus any `buyin` at the table, or the chips carried over by `newsession`) and what it cashed out. `NULL` for sessions from before chips (schema v6) |
| `starting_bankroll`, `ending_bankroll`, `peak_bankroll`, `lowest_bankroll` | The Session Balance (before chips: the bankroll) as observed at round boundaries |
| `max_drawdown` | Largest peak-to-trough fall in cumulative session P/L (a `bank add` can't distort it). The `stats` screen's Max Drawdown is a different figure, computed from the `hands` rows: the lowest the running P/L has been |
| `rounds_played`, `hands_played`, `hands_won`, `hands_lost`, `hands_pushed`, `hands_surrendered` | Tallies (a round cut off by quitting isn't counted as played) |
| `doubles`, `splits`, `aces_split`, `tens_split`, `player_blackjacks`, `dealer_blackjacks`, `dealer_21s`, `dealer_busts` | Same definitions as the in-game Session Stats (`dealer_21s` was `dealer_pulled_21s`, non-blackjack 21s only, before schema v4) |
| `shoes_played` | `REAL`, in quarter shoes: each of the session's shoes counts by how far it was played toward its cut card (a whole 1.0 once it reached it), totalled and rounded down to the quarter. Before schema v4 it was a whole number of shoes cut, starting at 1 |
| `main_wagered`, `main_pl`, `sidebet_pl`, `dealer_bet_pl`, `net_pl` | Summed from the session's own `hands` rows (`sidebet_pl` includes insurance; `dealer_bet_pl`, since schema v7, is the Dealer Tips — what the dealer's bets cost; `net_pl` is all three) |
| `longest_win_streak`, `longest_loss_streak`, `longest_push_streak` | Consecutive hands with the same result; a different result ends the streak, a surrender neither extends nor ends it (recomputed this way for every session when the database was upgraded to schema v4) |

**`shoes`** — one row per unique shuffle.

| Columns | Meaning |
|---|---|
| `shoe_id`, `session_id` | The shoe's ID, and the session it was cut in |
| `cut_at`, `retired_at`, `cut_reason` | `cut_reason`: `start`, `penetration` (cut card or minimum-cards rule reached), `newshoe`, `newsession`, `mid_round` (the shoe ran out during a round and the discards were reshuffled), `restore` (older databases may also contain `hardreset`) |
| `num_decks`, `penetration`, `total_cards`, `cards_dealt` | Deck count; the depth the shoe is really cut at (with `deckpen rand`, the value that was rolled; a two-deck shoe is at most 0.80; a single deck is cut by card count, so at most 28/52 ≈ 0.54); cards actually dealt from it |
| `blackjack_payout`, `hit_soft_17`, `rules_json` | Table rules as of the cut, including every side-bet payout |
| `dealer_name` | The dealer who opened the shoe (see **Dealers**). `NULL` for shoes logged before the dealers arrived; shoes cut since then but logged before schema v5 had it filled in from `rules_json` when the database was upgraded |
| `card_order` | **The exact order of the whole shuffle, first card dealt first**, with the never-dealt cards marked off after a `\|` — e.g. `K♣T♦3♠\|7♥A♠…` reads *dealt* `\|` *never dealt* (624 characters plus the `\|` for six decks) |

**How `card_order` gets written.** The shuffle exists only in the game's
memory while the shoe is in play, so the file never holds cards that haven't
been dealt yet — no peeking mid-shoe. After each round, the cards dealt so
far are written (no `|` yet, which means "still in play"). When the shoe is
retired — a reshuffle, `newshoe`, `newsession`, `quit`, Ctrl-C, or closing the
terminal window (SIGHUP/SIGTERM are handled the same way) — the rest of the
shuffle is appended after a `|`, so every retired shoe shows exactly which
cards were dealt and which never were. Split it in SQL or pandas with
`substr`/`split('|')`. The one thing that can still lose a tail is the
process being killed outright (`kill -9`, power loss): that shoe keeps its
dealt cards but has no `|`.

**A shoe that runs out mid-round.** The exhausted shoe is retired on the spot
with all of its cards dealt and nothing after the `|` (`…|`). The new shoe's row
(`cut_reason` `mid_round`) starts with the cards that were on the table, in the
order they were drawn, as its dealt part — they count as dealt from the new
shuffle — followed by everything drawn after the reshuffle.

**`hands`** — one row per player hand (a spot that splits logs one row per
resulting hand; `round_id` groups the hands dealt together, and
`bankroll_before`/`bankroll_after`, the count columns, and the dealer's
columns repeat on every hand of a round).

| Columns | Meaning |
|---|---|
| `hand_id`, `round_id`, `session_id`, `shoe_id`, `played_at` | Keys and time; `hand_id` order is settlement order. `shoe_id` is the shoe the round **started** on |
| `reshuffled_mid_round` | `1` on every hand of a round during which the shoe ran out and the discards were reshuffled, else `0`. Such a round straddles two shoes: `shoe_id` and the `running_count_before` / `true_count_before` / `cards_dealt_before` columns describe the shoe it started on, while the cards drawn after the reshuffle came from the next shoe row (`cut_reason` `mid_round`). For strict count-versus-bet analysis, leave these rounds out (`WHERE reshuffled_mid_round = 0`) |
| `spot_number`, `hand_number` | The spot, 1–4 from first base (the dealer's left) since v1.1.3 — before that, the on-screen "Hand #" (1–3) — and the hand's position within its spot after splits |
| `initial_bet`, `final_bet` | Wager before and after any double |
| `hand_type`, `initial_total` | From the first two cards: `blackjack`, `pair` (anything splittable, so two different ten-value cards count), `soft`, or `hard`; and their total |
| `player_cards`, `player_total`, `player_soft`, `player_bust`, `player_blackjack` | The final hand |
| `is_split`, `is_split_aces`, `doubled`, `surrendered`, `even_money` | How it was played |
| `dealer_up`, `dealer_cards`, `dealer_total`, `dealer_bust`, `dealer_blackjack` | The dealer's hand |
| `dealer_name` | The dealer who dealt the round: the shoe's own dealer, unless the one on duty was let go (`fire`) part-way through the shoe and the next one dealt the rest. `NULL` for hands from before the dealers arrived |
| `outcome` | `win`, `loss`, `push`, `surrender`, or `abandoned` (a hand still unsettled when the game was quit; its wager is forfeited, as it is in your saved bankroll) |
| `payout`, `main_pl` | Total returned for the hand, and `payout − final_bet` |
| `insurance_*`, `power_poker_*`, `star21_*`, `dealer_buster_*` | `_wager`, `_pl`, and (for the three side bets) `_category` — which payout category the cards made, recorded whether or not you wagered on it, which is what you want for judging a payout |
| `dealer_bet`, `dealer_bet_pl`, `dealer_take` | The dealer's bet on the hand (see **Dealers**; a split hand's own, a double's doubled): what was bet, what it cost you (`−dealer_bet`, or `0` when the hand pushed and it came back), and what the dealer took (the bet and its winnings, when the hand won). `0` for hands from before schema v7 |
| `sidebet_pl`, `total_pl` | All side bets + insurance; and `main_pl + sidebet_pl + dealer_bet_pl` |
| `running_count_before`, `true_count_before`, `cards_dealt_before` | The Hi-Lo count and shoe depth the round started at — i.e. what your bet was sized against |
| `bankroll_before`, `bankroll_after` | Bankroll around the whole round |

Side bets and insurance belong to a spot, not to one of its split hands, so
they're recorded on the spot's **first** hand (`hand_number = 1`) and are
`0`/`NULL` on its other hands — summing any column across hands never
double-counts. For every settled round, `bankroll_after − bankroll_before`
equals the sum of `total_pl` over that round's hands.

Two read-only views summarize the results: **`hand_type_summary`** (results
by `hand_type`) and **`bet_size_summary`** (results and average true count
by `initial_bet`). For example, results by bet size:

```sql
SELECT * FROM bet_size_summary ORDER BY initial_bet;
```

or your win rate by true count (`true_count_before` is already stored in exact
half-steps, so it groups cleanly with no casting — and this exact query gives
the same answer in SQLite and MySQL):

```sql
SELECT true_count_before AS tc, COUNT(*) AS hands,
       ROUND(SUM(main_pl) / SUM(final_bet) * 100, 2) AS ev_pct
FROM hands WHERE outcome <> 'abandoned' AND reshuffled_mid_round = 0
GROUP BY true_count_before ORDER BY true_count_before;
```

or how you've done against each dealer:

```sql
SELECT dealer_name, COUNT(*) AS hands, ROUND(SUM(total_pl), 2) AS total_pl,
       ROUND(SUM(main_pl) / SUM(final_bet) * 100, 2) AS ev_pct
FROM hands WHERE outcome <> 'abandoned' AND dealer_name IS NOT NULL
GROUP BY dealer_name ORDER BY total_pl DESC;
```

#### Export, backup, and restore

- **`export [hands|sessions|shoes|stats|all] [csv|json]`** — writes to
  `~/.cs-blackjack/exports/<table>-<timestamp>.<csv|json>` (default: all
  three history tables as CSV). `export stats` writes the lifetime/session
  counters shown on the `stats` screen.
- **`export mysql`** — writes `~/.cs-blackjack/exports/mysql-<timestamp>.sql`,
  the whole database as a MySQL/MariaDB script (see **Using it from MySQL**).
- **`backup`** — saves a consistent snapshot of the history database plus the
  live state to `~/.cs-blackjack/backups/<timestamp>/`. Not available in the
  middle of a round.
- **`backups`** — lists them.
- **`restore <name>`** — replaces *all* of blackjack's data (history, rules,
  stats) with a backup, after you type `confirm`. Your bankroll isn't
  blackjack's to restore: it's the casino bank's, shared by every game, so a
  restore leaves it as it is (and ignores a bankroll an older backup still
  carries). A blackjack backup doesn't include the bank file. A prefix of the
  name is enough. The backup is validated first, and a
  `<timestamp>-pre-restore` safety backup of what you're replacing is taken
  before anything is touched — so a restore can itself be undone with
  another `restore`.

#### Analyzing with pandas

pandas reads the database directly — no export step and no extra packages
beyond pandas itself. Reading while the game is running is fine (open it
read-only with `sqlite3.connect("file:<path>?mode=ro", uri=True)` if you
want to be sure you can't change anything). If another program does hold the
database when a round ends — a long query, or a GUI tool left with an
uncommitted edit — the game waits up to two seconds, then keeps that round
queued (the message line and the `stats` screen say so) and writes it, in
order, along with the next round once the database is free; when you quit it
tries again before giving up. Nothing is dropped, but closing analysis tools
or working from an `export`/`backup` keeps things simple:

```python
from pathlib import Path
import sqlite3
import pandas as pd

con = sqlite3.connect(Path.home() / ".cs-blackjack" / "blackjack.db")

hands    = pd.read_sql_query("SELECT * FROM hands",    con, parse_dates=["played_at"])
sessions = pd.read_sql_query("SELECT * FROM sessions", con, parse_dates=["started_at", "ended_at"])
shoes    = pd.read_sql_query("SELECT * FROM shoes",    con, parse_dates=["cut_at", "retired_at"])

# Timestamps come back as UTC; convert to your own time zone if you like:
hands["played_at"] = hands["played_at"].dt.tz_convert("America/Los_Angeles")
```

Flags (`doubled`, `is_split`, …) load as `0`/`1` integers — add `.astype(bool)`
if you'd rather have booleans. A few things worth trying:

```python
import numpy as np, re

# (rounds where the shoe ran out mid-hand straddle two shoes, so their count
# columns don't apply cleanly -- leave them out of count-versus-bet work)
settled = hands[(hands["outcome"] != "abandoned") & (hands["reshuffled_mid_round"] == 0)].copy()

# Your edge by true count (buckets of one count):
settled["tc"] = np.floor(settled["true_count_before"]).astype(int)
by_tc = settled.groupby("tc").agg(hands=("hand_id", "count"),
                                  wagered=("final_bet", "sum"), pl=("main_pl", "sum"))
by_tc["ev_pct"] = by_tc["pl"] / by_tc["wagered"] * 100

# Results by bet size, with the average count you bet it at:
by_bet = settled.groupby("initial_bet").agg(hands=("hand_id", "count"),
                                            pl=("main_pl", "sum"),
                                            avg_tc=("true_count_before", "mean"))

# Bankroll after every round:
curve = hands.groupby("round_id").agg(played_at=("played_at", "first"),
                                      bankroll=("bankroll_after", "first"))

# Card strings are two characters per card, so re.findall splits them:
hands["player_cards"].map(lambda c: re.findall(r".{2}", c))

# Each shoe's dealt cards vs the cards that were never dealt (a shoe still in
# play has no "|" yet, so its undealt part comes back empty):
parts = shoes["card_order"].str.split("|", n=1, expand=True)
shoes["dealt"]   = parts[0].map(lambda o: re.findall(r".{2}", o))
shoes["undealt"] = parts[1].map(lambda o: re.findall(r".{2}", o) if isinstance(o, str) else None)

# Join hands to the shoe they were dealt from:
hands.merge(shoes[["shoe_id", "num_decks", "penetration"]], on="shoe_id")

# The summary views load like any table:
pd.read_sql_query("SELECT * FROM hand_type_summary", con)
```

#### Using it from MySQL

SQLite files can't be opened by a MySQL server or MySQL Workbench directly, so
`export mysql` writes a script that recreates the whole database — every table,
every row, the two views, and the foreign keys and indexes — in MySQL or
MariaDB. Load it into an **empty schema you've chosen** (the script drops and
recreates these tables, so don't point it at a schema holding anything else
under those names):

```bash
mysql -u root -p -e "CREATE DATABASE blackjack CHARACTER SET utf8mb4"
mysql -u root -p blackjack < ~/.cs-blackjack/exports/mysql-20260929-131943.sql
```

or, in MySQL Workbench: pick the schema, then **Server → Data Import → Import
from Self-Contained File**. The script is safe to re-run; it rebuilds the tables
from the file each time, so re-export and re-import whenever you want the
MySQL copy brought up to date (it's a snapshot, not a live sync).

Things to know on the MySQL side:

- Timestamps become `DATETIME` columns holding UTC; use
  `CONVERT_TZ(played_at, '+00:00', 'America/Los_Angeles')` (or `'-07:00'`) to
  see local time. The card glyphs (`♠♥♦♣`) need the `utf8mb4` character set,
  which the script sets for the session and for every table.
- `CAST(x AS SIGNED)` **rounds** in MySQL where SQLite's `CAST(x AS INTEGER)`
  **truncates**, so don't bucket the count by casting — group by
  `true_count_before` itself (as above), or use `FLOOR()`.
- The script's table definitions are generated from the live SQLite schema, so
  they track any columns added in later versions of the game.
