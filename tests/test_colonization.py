"""Territory auctions and payment use only deployable military strength."""

import pytest

from tta.cards.military.age_i import AGE_I_MILITARY_INVENTORY
from tta.cards.military.age_ii import AGE_II_MILITARY_INVENTORY
from tta.cards.civil.age_iii_mix import WONDER_POOL
from tta.cards.civil.age_ii_mix import WONDER_POOL as AGE_II_WONDERS
from tta.cards.civil.age_ii_mix import LEADER_POOL as AGE_II_LEADERS
from tta.cards.civil.age_i_mix import LEADER_POOL as AGE_I_LEADERS
from tta.cards.civil.age_iii_mix import LEADER_POOL as AGE_III_LEADERS
from tta.cards.civil.age_ii_technologies import CANNON
from tta.cards.models import CardInstance
from tta.engine.actions import (
    BidColony, ColonizeWithColumbus, ColonizeWithSuez, EndTurn, PassColony, PrepareEvent, SendColonists,
    SkipPoliticalAction, SubmitAttackChoice, SubmitEventChoice,
    action_from_data, action_to_data,
)
from tta.engine.game import IllegalAction, TTAGame
from tta.engine.player_board import TechnologyState


def ready_to_reveal(card_id: str, player_count: int = 2) -> TTAGame:
    territory = next(card for card, _ in AGE_I_MILITARY_INVENTORY
                     if card.id == card_id)
    game = TTAGame(player_count, age_i_military_cards=(territory,) * 32,
                   seed=19, _preordered=True)
    for _ in range(player_count):
        game.apply(game.current_player, EndTurn())
    for _ in range(player_count):
        actor = game.current_player
        game.apply(actor, SkipPoliticalAction())
        game.apply(actor, EndTurn())
    revealed = game.military_decks[1].pop(0)
    game.public_board.current_events.insert(0, revealed)
    action = next(action for action in game.legal_actions(0)
                  if isinstance(action, PrepareEvent))
    game.apply(0, action)
    assert game.phase == "colonization_bid"
    assert game.turn_owner_id == 0
    return game


def test_dietrich_one_artillery_forms_colonial_fortification_without_extra_unit():
    game = ready_to_reveal("developed_territory")
    player = game.players[0]
    leader = next(card for card in AGE_III_LEADERS if card.id == "marlene_dietrich")
    game.cards["dietrich-colony-test"] = CardInstance("dietrich-colony-test", leader)
    player.leader = "dietrich-colony-test"
    player.leader_card_id = leader.id
    tactic = next(card for card, _ in AGE_II_MILITARY_INVENTORY
                  if card.id == "fortifications")
    game.military_draw_cards["dietrich-fortifications"] = tactic
    game.current_tactics[0] = "dietrich-fortifications"
    player.technologies[CANNON.id] = TechnologyState(CANNON, workers=1)
    force = CANNON.strength + 5
    assert game._colony_force(0, ((CANNON.id, 1),), ()) == force
    assert BidColony(force) in game.legal_actions(0)
    game.apply(0, BidColony(force))
    game.apply(1, PassColony())
    plan = SendColonists(((CANNON.id, 1),), ())
    assert plan in game.legal_actions(0)
    game.apply(0, plan)
    assert game.last_colonization_result["force"] == force
    assert game.last_colonization_result["units"] == [[CANNON.id, 1]]
    assert player.technologies[CANNON.id].workers == 0


def ready_for_columbus(card_id: str) -> tuple[TTAGame, str]:
    game = TTAGame(2, seed=19, _preordered=True)
    for _ in range(2):
        game.apply(game.current_player, EndTurn())
    assert game.phase == "political_action" and game.current_player == 0
    leader = next(card for card in AGE_I_LEADERS if card.id == "christopher_columbus")
    game.cards["columbus-test"] = CardInstance("columbus-test", leader)
    player = game.players[0]
    player.leader = "columbus-test"
    player.leader_card_id = leader.id
    territory = next(card for card, _ in (*AGE_I_MILITARY_INVENTORY, *AGE_II_MILITARY_INVENTORY)
                     if card.id == card_id)
    instance_id = "columbus-territory-test"
    game.military_draw_cards[instance_id] = territory
    player.military_hand.append(instance_id)
    return game, instance_id


def test_columbus_colonizes_hand_territory_in_one_political_action():
    game, territory = ready_for_columbus("historic_territory")
    player = game.players[0]
    workers_before = player.technologies["warriors"].workers
    culture_before = player.culture
    action = ColonizeWithColumbus(territory)
    assert action in game.legal_actions(0)
    assert action_to_data(action) == {"type": "colonize_with_columbus", "instance_id": territory}
    assert action_from_data(action_to_data(action)) == action
    with pytest.raises(IllegalAction):
        game.apply(0, ColonizeWithColumbus("missing-territory"))
    assert player.leader == "columbus-test" and territory in player.military_hand
    game.apply(0, action)
    assert game.phase == "civil_action"
    assert player.leader is None and "columbus-test" in game.public_board.discarded_civil
    assert territory not in player.military_hand and territory in player.colonies
    assert territory not in game.public_board.past_events
    assert player.technologies["warriors"].workers == workers_before
    assert player.culture == culture_before + 6
    assert game.last_colonization_result["columbus"] is True
    assert game.observation(1)["last_colonization_result"]["card"]["id"] == "historic_territory"


def test_columbus_autonomous_territory_keeps_reward_choice_pending():
    game, territory = ready_for_columbus("autonomous_territory")
    game.apply(0, ColonizeWithColumbus(territory))
    assert game.phase == "colonization_reward"
    assert game.pending_colonization["instance_id"] == territory
    game.apply(0, next(action for action in game.legal_actions(0)
                       if action.kind == "culture"))
    assert game.phase == "civil_action"
    assert game.last_colonization_result["columbus"] is True


def test_suez_autonomous_territory_keeps_reward_choice_pending():
    game, territory = ready_for_columbus("autonomous_territory")
    game.apply(0, SkipPoliticalAction())
    wonder = next(card for card in AGE_II_WONDERS if card.id == "suez_canal")
    game.cards["suez-test"] = CardInstance("suez-test", wonder)
    game._complete_wonder(game.players[0], "suez-test", None)
    assert game.phase == "suez_colonization"
    game.apply(0, ColonizeWithSuez(territory))
    assert game.phase == "colonization_reward"
    assert game.pending_colonization["instance_id"] == territory
    game.apply(0, next(action for action in game.legal_actions(0)
                       if action.kind == "culture"))
    assert game.phase == "civil_action"
    assert game.last_colonization_result["suez"] is True
    assert game.players[0].leader_card_id == "christopher_columbus"


def test_all_pass_leaves_territory_unclaimed():
    game = ready_to_reveal("wealthy_territory", 3)
    revealed = game.pending_colonization["instance_id"]
    for seat in (0, 1, 2):
        game.apply(seat, PassColony())
    assert game.phase == "civil_action"
    assert not any(player.colonies for player in game.players)
    assert game.last_colonization_result["winner_id"] is None
    assert revealed in game.public_board.past_events
    assert revealed not in game.discarded_military
    assert game.observation(0)["latest_revealed_event"]["instance_id"] == revealed


def test_bid_requires_unit_and_sacrifices_it_to_yellow_bank():
    game = ready_to_reveal("wealthy_territory")
    player = game.players[0]
    player.leader = "caesar-test"
    player.leader_card_id = "julius_caesar"  # Standing strength is excluded.
    assert game.military_strength(0) > game._maximum_colony_bid(0)
    assert BidColony(2) not in game.legal_actions(0)
    with pytest.raises(IllegalAction):
        game.apply(0, BidColony(2))
    game.apply(0, BidColony(1))
    game.apply(1, PassColony())
    assert game.phase == "colonization_send"
    with pytest.raises(IllegalAction):
        game.apply(0, SendColonists((), ()))
    with pytest.raises(IllegalAction):
        game.apply(0, SendColonists((("warriors", 2),)))
    with pytest.raises(IllegalAction):
        game.apply(0, SendColonists((("warriors", 1),), ("forged-card",)))
    before_yellow = player.yellow_bank
    before_blue = player.blue_bank
    before_ore = player.ore
    plan = SendColonists((("warriors", 1),))
    assert plan in game.legal_actions(0)
    game.apply(0, plan)
    assert game.phase == "political_action"  # Caesar may perform a second political action.
    game.apply(0, SkipPoliticalAction())
    assert game.phase == "civil_action"
    assert player.technologies["warriors"].workers == 0
    assert player.yellow_bank == before_yellow + 1
    assert player.blue_bank == before_blue + 3 - 6
    assert player.ore == before_ore + 6
    assert len(player.colonies) == 1
    assert game.last_colonization_result["force"] == 1


def test_colony_bid_is_public_but_force_plan_remains_private_until_sent():
    game = ready_to_reveal("historic_territory", 3)
    game.apply(0, BidColony(1))
    view = game.observation(1)
    assert view["pending_colonization"]["bid"] == 1
    assert view["pending_colonization"]["winner_id"] == 0
    assert "units" not in view["pending_colonization"]
    game.apply(1, PassColony())
    game.apply(2, PassColony())
    game.apply(0, SendColonists((("warriors", 1),)))
    assert game.players[0].culture >= 6
    assert game.players[0].base_happiness >= 1
    assert game.observation(1)["players"][0]["colonies"][0]["id"] == "historic_territory"


def test_colony_actions_roundtrip():
    for action in (BidColony(3), PassColony(),
                   SendColonists((("warriors", 1),), ("military-1-bonus-0",)),
                   SendColonists((("warriors", 1),), (), 3),
                   SendColonists((("warriors", 1),), ("bonus",), 0, ("hidden",))):
        assert action_from_data(action_to_data(action)) == action


def test_cook_may_send_two_hidden_non_bonus_cards_alongside_public_bonus():
    game = ready_to_reveal("historic_territory")
    player = game.players[0]
    game.cards["test-cook"] = CardInstance(
        "test-cook", next(card for card in AGE_II_LEADERS if card.id == "james_cook"))
    player.leader = "test-cook"
    player.leader_card_id = "james_cook"
    for key, card_id in (("cook-tactic", "legion"),
                         ("cook-aggression", "plunder"),
                         ("cook-bonus", "military_bonus_i")):
        game.military_draw_cards[key] = next(card for card, _ in AGE_I_MILITARY_INVENTORY
                                             if card.id == card_id)
        player.military_hand.append(key)
    assert game._maximum_colony_bid(0) == 4
    game.apply(0, BidColony(4))
    game.apply(1, PassColony())
    plan = SendColonists((("warriors", 1),), ("cook-bonus",), 0,
                         ("cook-tactic", "cook-aggression"))
    assert plan in game.legal_actions(0)
    game.apply(0, plan)
    assert game.last_colonization_result["force"] == 4
    assert game.last_colonization_result["cook_card_count"] == 2
    assert set(plan.bonus_cards + plan.cook_cards).issubset(game.discarded_military)
    assert set(plan.cook_cards).issubset(game.hidden_military_discards)
    assert "cook-bonus" not in game.hidden_military_discards
    rival_view = game.observation(1)
    assert rival_view["last_colonization_result"]["cook_card_count"] == 2
    assert "cook-tactic" not in str(rival_view)
    assert "cook-aggression" not in str(rival_view)
    assert "cook-bonus" in str(rival_view["last_colonization_result"])


def test_cook_cannot_discard_three_or_discard_without_leader():
    game = ready_to_reveal("historic_territory")
    player = game.players[0]
    for index, card_id in enumerate(("legion", "plunder", "barbarians")):
        key = f"cook-{index}"
        game.military_draw_cards[key] = next(card for card, _ in AGE_I_MILITARY_INVENTORY
                                             if card.id == card_id)
        player.military_hand.append(key)
    assert game._maximum_colony_bid(0) == 1
    player.leader = "test-cook"
    player.leader_card_id = "james_cook"
    assert game._maximum_colony_bid(0) == 3
    game.apply(0, BidColony(3))
    game.apply(1, PassColony())
    assert all(len(action.cook_cards) <= 2 for action in game.legal_actions(0)
               if isinstance(action, SendColonists))
    with pytest.raises(IllegalAction):
        game.apply(0, SendColonists((("warriors", 1),), (), 0,
                                    ("cook-0", "cook-1", "cook-2")))


@pytest.mark.parametrize(("ore_cost", "bonus"), ((0, 0), (1, 1), (3, 2), (6, 3)))
def test_isabella_pays_for_colony_only_when_sending(ore_cost, bonus):
    game = ready_to_reveal("historic_territory")
    player = game.players[0]
    game.cards["isabella-test"] = CardInstance(
        "isabella-test", next(card for card in AGE_I_LEADERS
                              if card.id == "isabella_of_castile"))
    player.leader = "isabella-test"
    player.leader_card_id = "isabella_of_castile"
    player.technologies["bronze"].blue_tokens = 6
    player.blue_bank -= 6
    assert game._maximum_colony_bid(0) == 4
    bid = 1 + bonus
    game.apply(0, BidColony(bid))
    assert player.ore == 6  # Bidding does not commit resources or expose a plan.
    game.apply(1, PassColony())
    plan = SendColonists((("warriors", 1),), (), ore_cost)
    assert plan in game.legal_actions(0)
    game.apply(0, plan)
    assert player.ore == 6 - ore_cost
    assert game.last_colonization_result["force"] == bid
    assert game.last_colonization_result["isabella_ore"] == ore_cost
    assert game.observation(1)["last_colonization_result"]["isabella_ore"] == ore_cost


def test_isabella_cannot_overbid_or_buy_without_resources_or_leader():
    ordinary = ready_to_reveal("historic_territory")
    assert ordinary._maximum_colony_bid(0) == 1
    ordinary.apply(0, BidColony(1))
    ordinary.apply(1, PassColony())
    assert all(action.isabella_ore == 0 for action in ordinary.legal_actions(0)
               if isinstance(action, SendColonists))

    game = ready_to_reveal("historic_territory")
    player = game.players[0]
    game.cards["isabella-test"] = CardInstance(
        "isabella-test", next(card for card in AGE_I_LEADERS
                              if card.id == "isabella_of_castile"))
    player.leader = "isabella-test"
    player.leader_card_id = "isabella_of_castile"
    player.technologies["bronze"].blue_tokens = 1
    player.blue_bank -= 1
    assert game._maximum_colony_bid(0) == 2
    assert BidColony(3) not in game.legal_actions(0)
    with pytest.raises(IllegalAction):
        game.apply(0, BidColony(3))
    game.apply(0, BidColony(2))
    game.apply(1, PassColony())
    assert SendColonists((("warriors", 1),), (), 3) not in game.legal_actions(0)
    with pytest.raises(IllegalAction):
        game.apply(0, SendColonists((("warriors", 1),), (), 3))
    assert player.ore == 1
    game.apply(0, SendColonists((("warriors", 1),), (), 1))
    assert game.last_colonization_result["force"] == 2


def test_clockwise_overbids_and_tactic_bonus_are_counted_only_on_sent_units():
    game = ready_to_reveal("developed_territory", 3)
    player = game.players[1]
    player.technologies["warriors"].workers = 3
    player.yellow_bank -= 2
    tactic = next(card for card, _ in AGE_I_MILITARY_INVENTORY if card.id == "legion")
    bonus = next(card for card, _ in AGE_I_MILITARY_INVENTORY
                 if card.id == "military_bonus_i")
    game.military_draw_cards["test-legion"] = tactic
    game.military_draw_cards["test-bonus"] = bonus
    game.current_tactics[1] = "test-legion"
    player.military_hand.append("test-bonus")
    player.pact_colonization_bonus = 1
    assert game._maximum_colony_bid(1) == 7  # 3 units + 2 tactic + 1 ship + 1 card.
    game.apply(0, BidColony(1))
    game.apply(1, BidColony(7))
    game.apply(2, PassColony())
    game.apply(0, PassColony())
    assert game.phase == "colonization_send"
    game.apply(1, SendColonists((("warriors", 3),), ("test-bonus",)))
    assert game.last_colonization_result["force"] == 7
    assert "test-bonus" in game.discarded_military
    assert player.pact_colonization_bonus == 1
    assert player.technologies["warriors"].workers == 0
    assert game.observation(0)["last_colonization_result"]["bonus_card_faces"][0]["bonus_colonization"] == 1


def test_vast_territory_returns_blue_before_immediate_food_reward():
    game = ready_to_reveal("vast_territory")
    player = game.players[0]
    player.blue_bank = 0
    player.technologies["agriculture"].blue_tokens = 2
    game.apply(0, BidColony(1))
    game.apply(1, PassColony())
    game.apply(0, SendColonists((("warriors", 1),)))
    assert game.phase == "blue_token_return"
    loss = game.legal_actions(0)[0]
    game.apply(0, loss)
    assert game.phase == "civil_action"
    assert player.blue_bank >= 0
    assert len(player.colonies) == 1


def test_autonomous_territory_chooses_one_reward_and_keeps_extra_actions():
    game = ready_to_reveal("developed_territory")
    territory = next(card for card, _ in AGE_II_MILITARY_INVENTORY
                     if card.id == "autonomous_territory")
    instance_id = "test-autonomous"
    game.military_draw_cards[instance_id] = territory
    game.players[0].colony_card_ids[instance_id] = territory.id
    game.public_board.past_events.remove(game.pending_colonization["instance_id"])
    game.pending_colonization["instance_id"] = instance_id
    game.public_board.past_events.append(instance_id)
    game.players[0].blue_bank = 3
    game.apply(0, BidColony(1))
    game.apply(1, PassColony())
    civil_before = game.players[0].base_civil_actions
    military_before = game.players[0].base_military_actions
    science_before = game.players[0].science
    game.apply(0, SendColonists((("warriors", 1),)))
    assert game.phase == "colonization_reward"
    game.apply(0, next(action for action in game.legal_actions(0)
                       if action.kind == "science"))
    assert game.players[0].science == science_before + 4
    assert game.players[0].base_civil_actions == civil_before + 1
    assert game.players[0].base_military_actions == military_before + 1
    assert game.players[0].blue_bank == 1


def test_independence_lets_weakest_owner_choose_colony_and_keeps_old_reward():
    game = ready_to_reveal("historic_territory")
    game.apply(0, BidColony(1))
    game.apply(1, PassColony())
    game.apply(0, SendColonists((("warriors", 1),)))
    colony = game.players[0].colonies[0]
    culture = game.players[0].culture
    event = next(card for card, _ in AGE_II_MILITARY_INVENTORY
                 if card.id == "independence_declaration")
    game.military_draw_cards["test-independence"] = event
    game.action_phase_started = False
    game.phase = "political_action"
    game._resolve_revealed_event("test-independence", 0)
    assert game.phase == "event_choice"
    game.apply(0, SubmitEventChoice("independence_declaration", "lose_colony",
                                     instance_id=colony))
    assert game.players[0].colonies == []
    assert game.players[0].culture == culture
    assert colony in game.discarded_military


def test_annex_transfers_permanent_effect_without_immediate_reward():
    game = ready_to_reveal("historic_territory")
    game.apply(0, BidColony(1))
    game.apply(1, PassColony())
    game.apply(0, SendColonists((("warriors", 1),)))
    colony = game.players[0].colonies[0]
    event = next(card for card, _ in AGE_II_MILITARY_INVENTORY
                 if card.id == "annex")
    game.military_draw_cards["test-annex"] = event
    game.last_aggression_result = {"instance_id": "test-annex",
                                   "attacker_id": 1, "defender_id": 0,
                                   "defended": False}
    game.current_player = 1
    game.action_phase_started = False
    assert game._resolve_aggression_effect({"instance_id": "test-annex",
                                             "attacker_id": 1, "defender_id": 0})
    assert SubmitAttackChoice("annex_colony", instance_id=colony) in game.legal_actions(1)
    game.apply(1, SubmitAttackChoice("annex_colony", instance_id=colony))
    assert colony not in game.players[0].colonies
    assert colony in game.players[1].colonies
    assert game.players[1].culture == 0
    assert game.players[1].base_happiness >= 1


def test_cook_suez_and_red_cross_use_actual_owned_colony_count():
    game = ready_to_reveal("historic_territory")
    game.apply(0, BidColony(1))
    game.apply(1, PassColony())
    game.apply(0, SendColonists((("warriors", 1),)))
    owner = game.players[0]
    owner.leader = "test-cook"
    owner.leader_card_id = "james_cook"
    culture_without_cook = owner.base_culture_production - 2
    assert owner.base_culture_production == culture_without_cook + 2
    second = next(card for card, _ in AGE_I_MILITARY_INVENTORY
                  if card.id == "wealthy_territory")
    game.military_draw_cards["second-colony"] = second
    owner.colonies.append("second-colony")
    assert owner.base_culture_production == culture_without_cook + 3
    game._remove_colony(0, game.last_colonization_result["instance_id"])
    assert owner.base_culture_production == culture_without_cook + 2
    owner.wonder_card_ids["test-suez"] = "suez_canal"
    owner.completed_wonders.append("test-suez")
    assert owner.base_ore_production >= 3
    red_cross = next(card for card in WONDER_POOL
                     if card.id == "international_red_cross")
    game.cards["test-red-cross"] = CardInstance("test-red-cross", red_cross)
    owner.wonder_card_ids["test-red-cross"] = red_cross.id
    owner.unfinished_wonder = "test-red-cross"
    culture_before = owner.culture
    game._complete_wonder(owner, "test-red-cross", None)
    assert owner.culture == culture_before + 1
