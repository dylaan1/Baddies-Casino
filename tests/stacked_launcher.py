"""Launch the real game with every shoe opening on the cards given as the first argument, comma-separated in dealing
order (player, dealer, player, dealer hole, then whatever's drawn next) -- the rest of the shoe shuffled as usual.
E.g. "5♣,9♦,6♣,8♦,T♥": the player's 5-6 (a Star 21 'Any 20' against the dealer's 9) hits to 21 over the dealer's 17.
Used by check_ui.py; runs as its own process."""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
cards = importlib.import_module("blackjack.cards")
ui = importlib.import_module("blackjack.ui")

_orig = cards.Shoe.shuffle
_lead_tokens = sys.argv.pop(1).split(",")


def _card(tok):
    rank = "10" if tok[0] == "T" else tok[0]
    return cards.Card(rank, {"♠": "spades", "♥": "hearts", "♦": "diamonds", "♣": "clubs"}[tok[1]])


def shuffle(self):
    _orig(self)
    lead = [_card(t) for t in _lead_tokens]
    rest = list(self._initial_order)
    for c in lead:
        rest.remove(c)                     # the same cards, moved to the front: the shoe still holds its decks
    self._initial_order = lead + rest
    self._cards = self._initial_order[::-1]


cards.Shoe.shuffle = shuffle
ui.run()
