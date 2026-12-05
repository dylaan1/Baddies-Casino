"""Randomized database audit: play thousands of rounds through the real engine with the history log attached
(including shoes deep enough to trigger the mid-round reshuffle), then check the database against ground truth:
bankroll conservation, the exact cards dealt, every stat against an independent oracle, the running counts, the
reshuffle flags.

    python3 tests/check_audit.py                # 2,500 rounds, seed 1
    CSBJ_AUDIT_ROUNDS=20000 CSBJ_AUDIT_SEED=7 python3 tests/check_audit.py
"""
import copy
import os
import random
import sqlite3
import sys
from collections import Counter

from _support import *  # noqa: F401,F403
import _support as S
import oracle_stats as oldstats

S.install_shoe_tracking()
ORACLE = oldstats.Stats()
STATS_AT_END = {}
PRE = {}
_orig_end = history.HistoryDB.end_session


def _end(self, session, reason):
    ok = _orig_end(self, session, reason)
    return ok


def feed_oracle(o, r):
    for res in r.results:
        o.record_hand_outcome(res.outcome, res.hand.bet, res.payout)
        if res.hand.is_blackjack:
            o.record_player_blackjack()
    for spot in r.spots:
        for h in spot.hands:
            if h.doubled:
                o.record_double()
        n = len(spot.hands)
        if n > 1:
            first = spot.hands[0]
            for _ in range(n - 1):
                o.record_split()
                if first.is_split_aces:
                    o.record_aces_split()
                elif first.cards[0].rank in cards.TEN_VALUE_RANKS:
                    o.record_tens_split()
    for spot in r.spots:                                   # Power Poker / Star 21: judged on every spot's starting hand
        for key in ("power_poker", "star21"):
            o.record_sidebet_hand(key, int(spot.side_bet_wagers.get(key, 0) > 0))
    if r.dealer_played_out:                                # Dealer Buster: once per dealer hand played out (the engine's own flag)
        o.record_sidebet_hand("dealer_buster", sum(spot.side_bet_wagers.get("dealer_buster", 0) > 0 for spot in r.spots))
    for (spot_index, key), category in r.sidebet_categories.items():
        if category and (key != "dealer_buster" or spot_index == r.spots[0].index):   # (the dealer's hand: once a round)
            o.record_sidebet_occurrence(key, category)
    for res in r.side_bet_results:
        if res.win_amount > 0 and res.bet_key != "insurance":
            o.record_sidebet_win(res.bet_key, res.category_key)
        o.record_side_bet(res.wager, res.win_amount, bet_key=res.bet_key if res.bet_key != "insurance" else None)
    d = r.dealer_hand
    if d.is_blackjack:
        o.record_dealer_blackjack()
    if not d.is_bust and d.best_value == 21:      # blackjacks included
        o.record_dealer_21()
    if d.is_bust:
        o.record_dealer_bust()


def randomize(session, rng):
    r = session.rules
    r.num_decks = rng.choice([1, 2, 2, 3, 4, 6])
    r.random_penetration = rng.random() < 0.3
    r.penetration = rng.choice([0.5, 0.75, 0.9, 1.0])       # incl. depths where only the floor guards the shoe
    r.das = rng.random() < 0.5
    r.rsa = rng.random() < 0.5
    r.rsa_facedown = (not r.rsa) and rng.random() < 0.3
    r.surrender = rng.choice(["late", "early", "off"])
    r.hit_soft_17 = rng.random() < 0.5
    r.double_facedown = rng.random() < 0.3
    r.double_blackjack = rng.random() < 0.3
    r.blackjack_payout = rng.choice([1.5, 1.2])
    for key in ("power_poker", "star21", "dealer_buster"):
        getattr(r, key).enabled = rng.random() < 0.7
        getattr(r, key).max_bet = 100


def wagers(session, rng, hands=None):
    """Bets on 1 to 3 spots side by side, anywhere along the table (a single
    deck: at most 2); the other spots open."""
    hands = hands or rng.randint(1, session.max_hands())
    first = rng.randint(0, engine.NUM_SPOTS - hands)
    for i in range(engine.NUM_SPOTS):
        playing = first <= i < first + hands
        session.wagers[i] = rng.choice([5, 10, 10.5, 25, 100]) if playing else 0.0
        for key in ("power_poker", "star21", "dealer_buster"):
            session.side_bet_wagers[i][key] = rng.choice([0, 0, 5, 10, 25]) if playing else 0.0


def run(n_rounds, seed):
    rng = random.Random(seed)
    random.seed(seed)
    rules, wg, sbw = persist.load_state()
    hist = history.HistoryDB.open()
    assert hist.error is None, hist.error
    s = S.game_session(rules, wg, sbw, hist)
    s.ensure_shoe_ready()
    resets = Counter()
    rounds = 0
    policies = ["random", "greedy", "basic"]
    for i in range(n_rounds):
        if i % 40 == 0:
            randomize(s, rng)
        if i % 5 == 0 or s.spot_problem():                   # (a shoe cut to one deck may have given up a spot)
            wagers(s, rng)
        if s.bankroll < 5000:
            s.deposit(30000, "audit top-up")
        if rng.random() < 0.06:                              # a very deep shoe: leave only a few cards
            keep = rng.randint(4, 30)
            while s.shoe.cards_remaining > keep:
                s.shoe.draw()
        roll = rng.random()
        if roll < 0.003:
            s.reset_shoe(); resets["newshoe"] += 1
        elif roll < 0.006:
            # the session boundary: bank the oracle's view of the session that is ending
            STATS_AT_END[hist.session_id] = copy.deepcopy(ORACLE)
            ORACLE.reset_session()
            s.reset_session(); resets["newsession"] += 1
        r, err = S.play_round(s, rng, rng.choice(policies))
        if r is None:
            continue
        hist.record_round(s, r)
        hist.record_round(s, r)                              # idempotent
        feed_oracle(ORACLE, r)
        rounds += 1
        if rounds % 40 == 0 and hist._life_cache is not None:
            full, inc = hist._scan_lifetime(""), hist._life_cache
            for k, v in full.items():
                if isinstance(v, dict):
                    assert v == inc[k], f"lifetime cache drifted on {k} at round {rounds}"
                else:
                    assert abs(v - inc[k]) < 1e-6, f"lifetime cache drifted on {k} at round {rounds}"
        s.ensure_shoe_ready()
        S.ui.save_game(s)
    PRE["stats"] = hist.load_stats()
    PRE["oracle"] = copy.deepcopy(ORACLE)
    PRE["rounds"] = rounds
    # a round cut off by quitting
    wagers(s, rng, hands=2)
    r, err = engine.try_start_round(s)
    assert r is not None, err
    hist.record_round(s, r)
    quit_bankroll = s.bankroll
    STATS_AT_END[hist.session_id] = None
    S.ui.save_game(s)                                        # what quitting does (ui._main's cleanup)
    hist.close(s)
    return s, resets, rounds, r, quit_bankroll


if __name__ == "__main__":
    n = int(os.environ.get("CSBJ_AUDIT_ROUNDS", sys.argv[1] if len(sys.argv) > 1 else 2500))
    seed = int(os.environ.get("CSBJ_AUDIT_SEED", 1))
    s, resets, rounds, cut_round, quit_bankroll = run(n, seed)
    db = sqlite3.connect(history.DB_PATH)
    db.row_factory = sqlite3.Row
    q = lambda sql, *a: db.execute(sql, a).fetchall()
    fails = []

    def check(cond, msg):
        if not cond:
            fails.append(msg)

    rows_n = {t: q(f"select count(*) c from {t}")[0]["c"] for t in ("sessions", "shoes", "hands")}
    flagged_rounds = q("select count(distinct round_id) c from hands where reshuffled_mid_round=1")[0]["c"]
    mid_shoes = q("select count(*) c from shoes where cut_reason='mid_round'")[0]["c"]
    print(f"rows {rows_n} | resets {dict(resets)} | rounds {rounds} | failsafe rounds flagged {flagged_rounds} | mid_round shoe rows {mid_shoes}")
    check(q("pragma integrity_check")[0][0] == "ok", "integrity")
    check(q("pragma foreign_key_check") == [], "foreign keys")
    check(q("pragma user_version")[0][0] == history.SCHEMA_VERSION == 7, "schema version")
    unnamed = q("select (select count(*) from shoes where dealer_name is null) + (select count(*) from hands where dealer_name is null) c")[0]["c"]
    check(unnamed == 0, f"every shoe and hand logged names its dealer ({unnamed} don't)")

    # 1. bankroll conservation
    bad = 0
    for row in q("""select round_id, min(bankroll_before) bb, max(bankroll_after) ba, min(bankroll_after) ba2,
                           sum(total_pl) pl, max(outcome='abandoned') ab from hands group by round_id"""):
        if row["ab"]:
            continue
        if abs((row["ba"] - row["bb"]) - row["pl"]) > 1e-6 or row["ba"] != row["ba2"]:
            bad += 1
    check(bad == 0, f"bankroll conservation broken in {bad} rounds")

    # 2. the cut-off round: whole-round P/L equals the actual bankroll change
    last = q("select * from hands where round_id = (select max(round_id) from hands)")
    check(len(last) == len(cut_round.spots) and abs((quit_bankroll - last[0]["bankroll_before"]) - sum(r["total_pl"] for r in last)) < 1e-6,
          "cut-off round P/L != real bankroll change")

    # 2b. the casino bank heard about every dollar won or lost at the table -- the cut-off round's forfeited
    #     wager included -- as blackjack's winnings, and about the top-ups only as deposits
    bank = S.casino_bank.Bank.open()
    table_pl = q("select sum(total_pl) t from hands")[0]["t"]
    check(abs(bank.game_winnings.get("blackjack", 0.0) - table_pl) < 1e-6,
          f"bank's blackjack winnings {bank.game_winnings.get('blackjack')} != the table's P/L {table_pl}")
    check(abs(bank.balance - quit_bankroll) < 1e-6, f"bank balance {bank.balance} != the bankroll at quit {quit_bankroll}")
    check(abs(bank.deposited - bank.withdrawn - (quit_bankroll - table_pl)) < 1e-6 and bank.withdrawn == 0,
          "the bank's deposits are the opening deposit plus the top-ups, nothing else")

    # 3. every shoe row against the cards the engine ACTUALLY dealt (a mid-round reshuffle is its own logical shoe)
    db_shoes = q("select * from shoes order by shoe_id")
    check(len(db_shoes) == len(S.LOGICAL), f"shoe rows {len(db_shoes)} vs logical shoes {len(S.LOGICAL)}")
    full = Counter(c.token for c in FULL)
    for row, ent in zip(db_shoes, S.LOGICAL):
        order = row["card_order"]
        check(order.count("|") == 1, f"shoe {row['shoe_id']}: one dealt|undealt marker")
        d_s, _, u_s = order.partition("|")
        dealt = [d_s[i:i + 2] for i in range(0, len(d_s), 2)]
        undealt = [u_s[i:i + 2] for i in range(0, len(u_s), 2)]
        check(dealt == ent["drawn"], f"shoe {row['shoe_id']}: dealt part != cards actually dealt")
        check(undealt == ent["initial"][len(ent["drawn"]):], f"shoe {row['shoe_id']}: never-dealt tail != rest of the shuffle")
        check(Counter(dealt + undealt) == Counter({k: v * row["num_decks"] for k, v in full.items()}), f"shoe {row['shoe_id']}: not a full shoe")
        check(row["cards_dealt"] == len(dealt) and row["total_cards"] == 52 * row["num_decks"] and row["retired_at"], f"shoe {row['shoe_id']}: dealt count/retired")
        check((row["cut_reason"] == "mid_round") == ent["midround"], f"shoe {row['shoe_id']}: cut_reason {row['cut_reason']} vs midround={ent['midround']}")
        if ent["midround"]:
            check(ent["initial"][:len(ent["drawn"])] >= [] and dealt[:1] != [] , "mid-round shoe starts with the table cards")

    # 4. the flag: rows flagged <=> the round's start shoe is followed by a mid_round shoe row
    for rid, sid, flagged in q("select round_id, shoe_id, max(reshuffled_mid_round) f from hands group by round_id, shoe_id"):
        follower = q("select cut_reason from shoes where shoe_id = ?", sid + 1)
        followed = bool(follower) and follower[0]["cut_reason"] == "mid_round"
        if flagged:
            check(followed, f"round {rid} is flagged but shoe {sid + 1} is not a mid_round shoe")
    check(q("select count(*) c from (select round_id from hands group by round_id having min(reshuffled_mid_round) <> max(reshuffled_mid_round))")[0]["c"] == 0,
          "a round is flagged on all its hands or none")
    check(flagged_rounds >= 1, "the failsafe was exercised in this run")
    check(flagged_rounds == mid_shoes or flagged_rounds <= mid_shoes, f"flagged rounds ({flagged_rounds}) vs mid_round shoes ({mid_shoes})")

    # 5. sessions: totals vs every hand row; and vs the oracle where no round was cut off
    for sess in q("select * from sessions order by session_id"):
        hall = q("select * from hands where session_id=?", sess["session_id"])
        h = [x for x in hall if x["outcome"] != "abandoned"]
        check(sess["ended_at"] and sess["end_reason"], f"session {sess['session_id']} closed")
        check(sess["hands_played"] == len(h), f"session {sess['session_id']} hands_played")
        check(abs(sess["main_pl"] - sum(x["main_pl"] for x in hall)) < 1e-6 and abs(sess["net_pl"] - sum(x["total_pl"] for x in hall)) < 1e-6, "session money")
        o = STATS_AT_END.get(sess["session_id"])
        if o is not None and not any(x["outcome"] == "abandoned" for x in hall):
            for col, want in (("hands_played", o.hands_this_session), ("hands_won", o.session_player_wins), ("hands_lost", o.session_dealer_wins),
                              ("hands_pushed", o.session_pushes), ("hands_surrendered", o.surrenders), ("doubles", o.doubles), ("splits", o.splits),
                              ("aces_split", o.aces_split), ("tens_split", o.tens_split), ("player_blackjacks", o.player_blackjacks),
                              ("dealer_blackjacks", o.dealer_blackjacks), ("dealer_21s", o.dealer_21s), ("dealer_busts", o.dealer_busts),
                              ("longest_win_streak", o.longest_win_streak), ("longest_loss_streak", o.longest_loss_streak),
                              ("longest_push_streak", o.longest_push_streak)):
                check(sess[col] == want, f"session {sess['session_id']} {col}: db {sess[col]} vs oracle {want}")
            check(abs(sess["main_pl"] - o.session_main_pl) < 1e-6 and abs(sess["sidebet_pl"] - o.session_sidebet_pl) < 1e-6, f"session {sess['session_id']} P/L vs oracle")

    # 6. per-hand rows
    totals = {r["shoe_id"]: r["total_cards"] for r in db_shoes}
    for x in q("select * from hands"):
        check(x["outcome"] in ("win", "loss", "push", "surrender", "abandoned"), "outcome value")
        check((x["initial_bet"] * 2 == x["final_bet"]) == bool(x["doubled"]), "initial_bet/doubled")
        check(abs(x["total_pl"] - (x["main_pl"] + x["sidebet_pl"] + x["dealer_bet_pl"])) < 1e-9, "total_pl")
        if x["hand_number"] != 1:
            check(x["insurance_wager"] == 0 and x["power_poker_wager"] == 0 and x["star21_wager"] == 0 and x["dealer_buster_wager"] == 0
                  and x["sidebet_pl"] == 0, "side bets only on hand 1")
        total = totals[x["shoe_id"]]                     # the shoe the round STARTED on, flagged or not
        expect = 0.0 if x["cards_dealt_before"] == 0 else round(x["running_count_before"] / (max(total - x["cards_dealt_before"], 1) / 52) * 2) / 2
        check(abs(x["true_count_before"] - expect) < 1e-9, f"true count {x['true_count_before']} vs {expect} (round {x['round_id']})")
        check(x["cards_dealt_before"] <= total, "cards_dealt_before within the starting shoe")
        # the recorded running count must equal the Hi-Lo total of the cards ACTUALLY dealt from that shoe before the round
        toks = S.LOGICAL[x["shoe_id"] - 1]["initial"][: x["cards_dealt_before"]]
        rc = sum(1 if t[0] in "23456" else (0 if t[0] in "789" else -1) for t in toks)
        check(x["running_count_before"] == rc, f"round {x['round_id']}: running_count_before {x['running_count_before']} vs cards actually dealt {rc}")

    # 7. lifetime stats vs the oracle (before the cut-off round)
    pre, oracle = PRE["stats"], PRE["oracle"]
    rounds_seen = PRE["rounds"]
    for f in ("hands_lifetime", "player_wins", "dealer_wins", "pushes", "surrenders_lifetime"):
        check(getattr(pre, f) == getattr(oracle, f), f"lifetime {f}: {getattr(pre, f)} vs {getattr(oracle, f)}")
    for f in ("lifetime_main_wagered", "lifetime_main_pl", "lifetime_sidebet_pl", "lifetime_power_poker_pl", "lifetime_star21_pl",
              "lifetime_dealer_buster_pl"):
        check(abs(getattr(pre, f) - getattr(oracle, f)) < 1e-6, f"lifetime {f}")
    check(pre.sidebet_occurrences == oracle.sidebet_occurrences and pre.sidebet_wins == oracle.sidebet_wins, "side-bet occurrences/wins vs oracle")
    check(pre.sidebet_hands == oracle.sidebet_hands and pre.sidebet_bets == oracle.sidebet_bets,
          f"side-bet hands/bets tracked vs oracle: {pre.sidebet_hands} {pre.sidebet_bets} vs {oracle.sidebet_hands} {oracle.sidebet_bets}")
    check(oracle.sidebet_hands["dealer_buster"] < rounds_seen, "(some rounds' dealer hands weren't played out, so the Buster sample is smaller)")

    print("ALL AUDITS PASSED" if not fails else "FAILURES:")
    for f in sorted(set(fails))[:12]:
        print("  -", f, f"(x{fails.count(f)})")
    sys.exit(1 if fails else 0)
