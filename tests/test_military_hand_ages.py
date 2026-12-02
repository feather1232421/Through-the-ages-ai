"""Visible military card backs disclose ages, never card identities."""

import json

from tta.engine.game import TTAGame


def test_opponent_military_backs_reveal_only_age_counts():
    game = TTAGame(2, seed=97)
    cards = [game.military_decks[age].pop(0) for age in (3, 1, 2)]
    game.players[0].military_hand.extend(cards)

    opponent = game.observation(1)['players'][0]
    assert opponent['military_hand'] is None
    assert opponent['military_hand_count'] == 3
    assert opponent['military_hand_ages'] == [1, 2, 3]
    for card in cards:
        assert card not in json.dumps(game.observation(1))

    owner = game.observation(0)['players'][0]
    assert [card['age'] for card in owner['military_hand']] == [3, 1, 2]
    assert owner['military_hand_ages'] == [1, 2, 3]
