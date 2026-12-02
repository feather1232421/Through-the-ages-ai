from phase_helpers import finish_turn, enter_action_phase
"""Age I governments and special technologies in the civil-action loop."""

import unittest
from random import Random

from tta.cards.civil.age_a_mix import select_age_a
from tta.cards.civil.age_i_mix import BASE_DECK
from tta.cards.civil.age_i_technologies import (
    CARTOGRAPHY,
    CODE_OF_LAWS,
    MASONRY,
    MONARCHY,
    THEOCRACY,
    WARFARE,
)
from tta.cards.models import TechnologyKind
from tta.engine.actions import ChangeGovernment, DevelopTechnology, EndTurn
from tta.engine.game import TTAGame
from tta.engine.player_board import TechnologyState


def enter_first_civil_phase(game: TTAGame) -> None:
    while game.phase == "opening":
        finish_turn(game, game.current_player)


def put_in_hand(game: TTAGame, player_id: int, card_id: str) -> str:
    instance_id = next(
        key for key, instance in game.cards.items()
        if instance.card.id == card_id
    )
    for collection in (
        game.public_board.civil_row,
        game.public_board.civil_deck,
        *game.public_board.future_civil_decks.values(),
    ):
        if instance_id in collection:
            collection.remove(instance_id)
    game.players[player_id].civil_hand.append(instance_id)
    return instance_id


class AgeIGovernmentAndSpecialTests(unittest.TestCase):
    def setUp(self):
        self.game = TTAGame(2, seed=41)
        enter_first_civil_phase(self.game)
        self.player = self.game.players[0]

    def test_code_of_laws_adds_an_immediately_available_civil_action(self):
        instance_id = put_in_hand(self.game, 0, "code_of_laws")
        self.player.science = 6
        action = DevelopTechnology("code_of_laws")
        self.assertIn(action, self.game.legal_actions(0))

        self.game.apply(0, action)

        self.assertEqual(self.player.base_civil_actions, 5)
        self.assertEqual(self.player.available_civil_actions, 4)
        self.assertEqual(self.player.science, 0)
        self.assertEqual(
            self.player.technologies["code_of_laws"].source_card_instance,
            instance_id,
        )

    def test_military_and_colonization_specials_are_continuous(self):
        self.player.technologies[WARFARE.id] = TechnologyState(WARFARE)
        self.player.technologies[CARTOGRAPHY.id] = TechnologyState(CARTOGRAPHY)
        self.assertEqual(self.player.base_strength, 3)
        self.assertEqual(self.player.base_military_actions, 3)
        self.assertEqual(self.player.colonization_bonus, 2)

    def test_masonry_reduces_advanced_urban_cost_but_not_age_a(self):
        self.player.technologies[MASONRY.id] = TechnologyState(MASONRY)
        self.assertEqual(
            self.player.effective_build_cost(
                self.player.technologies["religion"].card,
            ),
            3,
        )
        # Theology is an Age I urban building with printed cost 5.
        from tta.cards.civil.age_i_technologies import THEOLOGY
        self.assertEqual(self.player.effective_build_cost(THEOLOGY), 4)
        self.assertEqual(self.player.wonder_stages_per_action, 2)

    def test_played_masonry_exposes_its_card_effects_and_rules(self):
        put_in_hand(self.game, 0, MASONRY.id)
        self.player.science = MASONRY.research_cost
        self.game.apply(0, DevelopTechnology(MASONRY.id))

        face = self.game.observation(0)["players"][0]["technologies"][MASONRY.id]["card_face"]
        self.assertEqual(face["card_id"], MASONRY.id)
        self.assertIn("A/I/II/III 城市建筑费用减免：0/1/1/1", face["rules_zh"])
        self.assertEqual(face["effect_badges"], [
            {"kind": "wonder_stages", "value": 2},
            {"kind": "construction_discount", "value": "0/1/1/1"},
        ])

    def test_peaceful_monarchy_adjusts_available_actions_immediately(self):
        instance_id = put_in_hand(self.game, 0, "monarchy")
        self.player.science = 8
        peaceful = ChangeGovernment("monarchy")
        revolution = ChangeGovernment("monarchy", revolution=True)
        self.assertIn(peaceful, self.game.legal_actions(0))
        self.assertIn(revolution, self.game.legal_actions(0))

        self.game.apply(0, peaceful)

        self.assertEqual(self.player.government, MONARCHY)
        self.assertEqual(self.player.government_source_card_instance, instance_id)
        self.assertEqual((self.player.science,
                          self.player.available_civil_actions,
                          self.player.available_military_actions), (0, 4, 3))
        self.assertEqual((self.player.base_civil_actions,
                          self.player.base_military_actions), (5, 3))
        self.assertEqual(self.player.government.urban_building_limit, 3)
        observed = self.game.observation(0)["players"][0]
        self.assertEqual(observed["government_card_face"]["card_id"], "monarchy")
        self.assertEqual(observed["government_card_face"]["urban_building_limit"], 3)

    def test_revolution_requires_all_civil_actions_and_uses_new_white_action(self):
        put_in_hand(self.game, 0, "monarchy")
        self.player.science = 2
        revolution = ChangeGovernment("monarchy", revolution=True)
        self.assertIn(revolution, self.game.legal_actions(0))

        self.game.apply(0, revolution)

        self.assertEqual((self.player.science,
                          self.player.available_civil_actions,
                          self.player.available_military_actions), (0, 0, 3))
        self.assertEqual(self.player.base_civil_actions, 5)

    def test_revolution_is_not_legal_after_spending_a_civil_action(self):
        put_in_hand(self.game, 0, "theocracy")
        self.player.science = 6
        self.player.available_civil_actions -= 1
        self.assertNotIn(
            ChangeGovernment("theocracy", revolution=True),
            self.game.legal_actions(0),
        )
        self.assertIn(ChangeGovernment("theocracy"), self.game.legal_actions(0))

    def test_theocracy_flat_bonuses(self):
        put_in_hand(self.game, 0, "theocracy")
        self.player.science = 6
        self.game.apply(0, ChangeGovernment("theocracy"))
        self.assertEqual(self.player.government, THEOCRACY)
        self.assertEqual((self.player.base_strength,
                          self.player.base_happiness,
                          self.player.base_culture_production), (2, 1, 1))
        details = self.game.observation(0)["players"][0]["government_details"]
        self.assertEqual(details, {
            "id": "theocracy",
            "name_en": "Theocracy",
            "name_zh": "神权政体",
            "age": 1,
            "civil_actions": 4,
            "military_actions": 3,
            "urban_building_limit": 3,
            "strength": 1,
            "happiness": 1,
            "science_production": 0,
            "culture_production": 1,
        })
        culture_before = self.player.culture
        finish_turn(self.game, 0)
        self.assertEqual(self.player.culture, culture_before + 1)

    def test_special_technology_is_exposed_in_observation(self):
        self.player.technologies[CARTOGRAPHY.id] = TechnologyState(CARTOGRAPHY)
        view = self.game.observation(0)["players"][0]
        self.assertEqual(view["strength"], 2)
        self.assertEqual(view["colonization_bonus"], 2)

    def test_natural_revolution_round_trips_through_jsonl(self):
        opening = select_age_a(2, Random(17)).cards[:13]
        game = TTAGame(
            2,
            opening,
            age_i_cards=BASE_DECK,
            seed=17,
            _preordered=True,
        )
        enter_first_civil_phase(game)
        monarchy_slot = next(
            slot for slot, instance_id in enumerate(game.public_board.civil_row)
            if instance_id is not None
            and game.cards[instance_id].card.id == "monarchy"
        )
        take_monarchy = next(
            action for action in game.legal_actions(0)
            if getattr(action, "slot", None) == monarchy_slot
        )
        game.apply(0, take_monarchy)
        finish_turn(game, 0)
        finish_turn(game, 1)
        revolution = ChangeGovernment("monarchy", revolution=True)
        self.assertIn(revolution, game.legal_actions(0))
        game.apply(0, revolution)

        replay = TTAGame.from_jsonl(game.to_jsonl())
        self.assertEqual(replay.observation(0), game.observation(0))
        self.assertEqual(replay.to_jsonl(), game.to_jsonl())


if __name__ == "__main__":
    unittest.main()
