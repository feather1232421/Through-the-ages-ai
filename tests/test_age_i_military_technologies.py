from phase_helpers import finish_turn, enter_action_phase
"""Age I military-unit technologies in the shared action loop."""

from random import Random

from tta.cards.civil.age_a_mix import select_age_a
from tta.cards.civil.age_i_mix import BASE_DECK
from tta.engine.actions import (
    BuildMilitaryUnit,
    DevelopTechnology,
    EndTurn,
    IncreasePopulation,
    UpgradeMilitaryUnit,
)
from tta.engine.game import TTAGame


def enter_first_civil_phase(game: TTAGame) -> None:
    while game.phase == "opening":
        finish_turn(game, game.current_player)


def test_research_uses_white_but_military_units_remain_legal_without_white():
    game = TTAGame(2, seed=53)
    enter_first_civil_phase(game)
    player = game.players[0]
    swordsmen_instance = next(
        key for key, instance in game.cards.items()
        if instance.card.id == "swordsmen"
    )
    for collection in (game.public_board.civil_row,
                       game.public_board.civil_deck):
        if swordsmen_instance in collection:
            collection.remove(swordsmen_instance)
    player.civil_hand.append(swordsmen_instance)
    player.science = 4
    player.technologies["bronze"].blue_tokens = 5
    player.blue_bank = 11

    game.apply(0, DevelopTechnology("swordsmen"))
    player.available_civil_actions = 0

    legal = game.legal_actions(0)
    upgrade = next(
        action for action in legal
        if isinstance(action, UpgradeMilitaryUnit)
    )
    game.apply(0, upgrade)
    build = next(
        action for action in game.legal_actions(0)
        if isinstance(action, BuildMilitaryUnit)
        and action.technology_id == "swordsmen"
    )
    game.apply(0, build)

    assert player.available_civil_actions == 0
    assert player.available_military_actions == 0
    assert player.technologies["warriors"].workers == 0
    assert player.technologies["swordsmen"].workers == 2
    assert player.base_strength == 4


def test_no_red_actions_does_not_hide_legal_civil_actions():
    game = TTAGame(2, seed=59)
    enter_first_civil_phase(game)
    player = game.players[0]
    player.available_military_actions = 0

    legal = game.legal_actions(0)

    assert any(isinstance(action, IncreasePopulation) for action in legal)
    assert not any(isinstance(action, (BuildMilitaryUnit, UpgradeMilitaryUnit))
                   for action in legal)


def test_natural_military_build_round_trips_through_jsonl():
    opening = select_age_a(2, Random(61)).cards[:13]
    first_swordsmen = next(card for card in BASE_DECK
                           if card.id == "swordsmen")
    age_i_cards = (
        first_swordsmen,
        *(card for card in BASE_DECK if card is not first_swordsmen),
    )
    game = TTAGame(
        2,
        opening,
        age_i_cards=age_i_cards,
        seed=61,
        _preordered=True,
    )
    enter_first_civil_phase(game)
    swordsmen_slot = next(
        slot for slot, instance_id in enumerate(game.public_board.civil_row)
        if instance_id is not None
        and game.cards[instance_id].card.id == "swordsmen"
    )
    take_swordsmen = next(
        action for action in game.legal_actions(0)
        if getattr(action, "slot", None) == swordsmen_slot
    )
    game.apply(0, take_swordsmen)

    while game.players[0].science < 4:
        finish_turn(game, game.current_player)
    if game.current_player != 0:
        finish_turn(game, game.current_player)
    game.apply(0, DevelopTechnology("swordsmen"))
    build = next(
        action for action in game.legal_actions(0)
        if isinstance(action, BuildMilitaryUnit)
        and action.technology_id == "swordsmen"
    )
    game.apply(0, build)

    replay = TTAGame.from_jsonl(game.to_jsonl())
    assert replay.observation(0) == game.observation(0)
    assert replay.to_jsonl() == game.to_jsonl()
