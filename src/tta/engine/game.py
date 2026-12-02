"""Core civil engine from the opening through the end of Age III."""

from collections import Counter
from copy import deepcopy
from dataclasses import replace
from itertools import combinations, product
import json
from random import Random

from tta.cards.civil.age_a_mix import select_age_a
from tta.cards.civil.age_a import STARTING_TECHNOLOGIES
from tta.cards.civil.age_i_mix import select_age_i
from tta.cards.civil.age_ii_mix import select_age_ii
from tta.cards.civil.age_iii_mix import select_age_iii
from tta.cards.civil.action_cards import (
    DEVELOPMENT_DISCOUNTS,
    IMMEDIATE_ACTION_CARD_IDS,
    POPULATION_FOOD_GAINS,
    RESERVE_GAINS,
    STORED_GOODS_GAINS,
    TECHNOLOGY_SCIENCE_GAINS,
    UPGRADE_DISCOUNTS,
    WONDER_STAGE_DISCOUNTS,
)
from tta.cards.civil.display import (
    civil_card_display,
    implementation_status,
)
from tta.cards.civil.technology_registry import (
    CIVIL_TECHNOLOGIES_BY_ID,
)
from tta.cards.military.age_a import AGE_A_EVENTS
from tta.cards.military.age_i import AGE_I_MILITARY_INVENTORY
from tta.cards.military.age_ii import AGE_II_MILITARY_INVENTORY
from tta.cards.military.age_iii import AGE_III_MILITARY_INVENTORY
from tta.cards.military import inventory_for_players
from tta.cards.military.catalog import BONUS_FACES, military_catalog
from tta.cards.military.colonies import COLONY_EFFECTS
from tta.cards.military.event_faces import TERRITORY_REWARDS
from tta.cards.military.red_actions import RED_ACTION_COUNTS
from tta.cards.military.treaty_faces import ASYMMETRIC_TREATY_IDS
from tta.cards.military.tactic_faces import TACTIC_FACES
from tta.cards.models import (
    CIVIL_WORKER_TECHNOLOGY_KINDS,
    MILITARY_UNIT_TECHNOLOGY_KINDS,
    SPECIAL_TECHNOLOGY_KINDS,
    URBAN_BUILDING_KINDS,
    CardInstance,
    CivilCard,
    CivilKind,
    MilitaryCard,
    MilitaryKind,
    TechnologyKind,
    civil_card_color,
    technology_color,
)
from tta.engine.actions import (
    ACTION_TYPES,
    Action,
    action_to_data,
    Build,
    BuildMilitaryUnit,
    RecruitWithBarbarossa,
    BuildWonder,
    ChangeGovernment,
    ChooseBoudicaReward,
    ChooseSaladinBonus,
    ChooseChurchillBenefit,
    UseWonderAbility,
    ExchangeWonderTokens,
    Destroy,
    DisbandMilitaryUnit,
    DevelopTechnology,
    EndTurn,
    DiscardMilitaryCard,
    PlayTactic,
    CopyTactic,
    SkipPoliticalAction,
    HoldOlympics,
    SkipOlympics,
    PeekFlemingHand,
    SkipFlemingPeek,
    RemoveAlexander,
    UseCatherineAbility,
    ColonizeWithColumbus,
    ColonizeWithSuez,
    SkipSuezColonization,
    RevealUnitedNationsEvent,
    SkipUnitedNationsEvent,
    PrepareEvent,
    BidColony,
    PassColony,
    SendColonists,
    ChooseColonyReward,
    SubmitEventChoice,
    DeclareAggression,
    DeclareWar,
    OfferPact,
    RespondPact,
    CancelPact,
    ExchangePactGoods,
    DefendAggression,
    ConcedeAggression,
    ChooseHimejiUnit,
    SubmitAttackChoice,
    SubmitTechnologyWar,
    IncreasePopulation,
    PlayActionCard,
    PlayBuildActionCard,
    PlayLeader,
    ReturnBlueTokens,
    PlayPopulationActionCard,
    PlayReserveActionCard,
    PlayStoredGoodsActionCard,
    PlayTechnologyActionCard,
    PlayUpgradeActionCard,
    PlayWonderActionCard,
    TakeCard,
    Upgrade,
    UpgradeMilitaryUnit,
)
from tta.engine.player_board import (
    COMPLETED_WONDER_EFFECTS, LEADER_EFFECTS, BlueTokenLoss, BoardRuleError, PlayerBoard, TokenGain, TokenPayment,
)
from tta.engine.public_board import PublicBoard
from tta.engine.tactics import tactical_result

WONDER_COMPARISON_COMPLETION_REWARDS = {
    "empire_state_building": {2: 7, 3: 8, 4: 9},
}


class IllegalAction(ValueError):
    pass


# Architecture discounted age-A urban buildings in unversioned schema-2 games.
_LEGACY_CIVIL_TECHNOLOGIES = {
    **CIVIL_TECHNOLOGIES_BY_ID,
    "architecture": replace(CIVIL_TECHNOLOGIES_BY_ID["architecture"],
                            urban_building_cost_reduction=(1, 1, 2, 2)),
}


class TTAGame:
    @property
    def _civil_technologies(self):
        if self._setup_record.get("rules_version", 1) == 1:
            return _LEGACY_CIVIL_TECHNOLOGIES
        return CIVIL_TECHNOLOGIES_BY_ID

    def __init__(self, player_count: int, opening_cards: tuple[CivilCard, ...] | None = None,
                 *, age_i_cards: tuple[CivilCard, ...] | None = None,
                 age_ii_cards: tuple[CivilCard, ...] | None = None,
                 age_iii_cards: tuple[CivilCard, ...] | None = None,
                 age_a_events: tuple[MilitaryCard, ...] = AGE_A_EVENTS,
                 age_i_military_cards: tuple[MilitaryCard, ...] | None = None,
                 age_ii_military_cards: tuple[MilitaryCard, ...] | None = None,
                 age_iii_military_cards: tuple[MilitaryCard, ...] | None = None,
                 seed: int = 0, starting_player: int = 0,
                 _preordered: bool = False):
        """Default to public mixes; explicit decks support tests and replay."""
        if type(player_count) is not int or player_count not in (2, 3, 4):
            raise ValueError("player_count must be 2, 3 or 4")
        if type(starting_player) is not int or not 0 <= starting_player < player_count:
            raise ValueError("invalid starting_player")
        rng = Random(seed)
        military_rng = Random(f"military:{seed}")
        self.age_a_mix = select_age_a(player_count, rng) if opening_cards is None else None
        if self.age_a_mix is not None:
            opening_cards = self.age_a_mix.cards
        self.age_i_mix = select_age_i(player_count, rng) if age_i_cards is None else None
        if self.age_i_mix is not None:
            age_i_cards = self.age_i_mix.cards
        self.age_ii_mix = select_age_ii(player_count, rng) if age_ii_cards is None else None
        if self.age_ii_mix is not None:
            age_ii_cards = self.age_ii_mix.cards
        self.age_iii_mix = (select_age_iii(player_count, rng)
                            if age_iii_cards is None else None)
        if self.age_iii_mix is not None:
            age_iii_cards = self.age_iii_mix.cards
        if len(opening_cards) < 13 or any(c.age != 0 for c in opening_cards):
            raise ValueError("opening deck requires at least 13 age A cards")
        if not age_i_cards or any(c.age != 1 for c in age_i_cards):
            raise ValueError("age I deck requires age I cards")
        if not age_ii_cards or any(c.age != 2 for c in age_ii_cards):
            raise ValueError("age II deck requires age II cards")
        if not age_iii_cards or any(c.age != 3 for c in age_iii_cards):
            raise ValueError("age III deck requires age III cards")
        if len(age_a_events) < player_count + 2 or any(c.age != 0 for c in age_a_events):
            raise ValueError("not enough age A events")
        self.players = [PlayerBoard.initial(i, turn_order=(i - starting_player) % player_count)
                        for i in range(player_count)]
        self.action_phase_started = False
        self.political_actions_used = 0
        self.olympics_used_this_game = False
        self.olympics_active_player_id: int | None = None
        self.joan_peek_available = False
        self.joan_peek_epoch = 0
        # Private snapshot of the last hand Fleming actually inspected.
        self.fleming_last_peek: dict[int, dict] = {}
        self.fleming_previous_target: dict[int, int] = {}
        self.fleming_peek_epoch = 0
        # Remember only events actually placed by opponents while this leader
        # was in office. Knowledge survives the leader and future-deck shuffle.
        self.nostradamus_seen_events: dict[int, list[str]] = {
            i: [] for i in range(player_count)
        }
        self.skip_next_political_action: set[int] = set()
        self.final_event_results: list[dict] = []
        self.united_nations_reveals: list[dict] = []
        self.nobel_prize_established = False
        self.boudica_pending_choice = False
        self.pending_blue_token_returns: list[dict] = []
        self.resume_after_blue_returns: tuple[int, str] | None = None
        self.cards: dict[str, CardInstance] = {}
        age_a_ids = self._add_civil_instances(opening_cards)
        age_i_ids = self._add_civil_instances(age_i_cards)
        age_ii_ids = self._add_civil_instances(age_ii_cards)
        age_iii_ids = self._add_civil_instances(age_iii_cards)
        wonder_card_ids = {
            instance_id: instance.card.id
            for instance_id, instance in self.cards.items()
            if instance.card.kind == CivilKind.WONDER
        }
        for player in self.players:
            player.wonder_card_ids = wonder_card_ids
        self.military_cards: dict[str, MilitaryCard] = {
            f"military-a-{card.id}": card for card in age_a_events
        }
        event_ids = list(self.military_cards)
        military_definitions = {
            1: age_i_military_cards, 2: age_ii_military_cards,
            3: age_iii_military_cards,
        }
        inventories = {
            1: AGE_I_MILITARY_INVENTORY, 2: AGE_II_MILITARY_INVENTORY,
            3: AGE_III_MILITARY_INVENTORY,
        }
        self.military_draw_cards: dict[str, MilitaryCard] = {}
        self.military_decks: dict[int, list[str]] = {}
        for age, definitions in military_definitions.items():
            if definitions is None:
                definitions = tuple(card for card, count in inventory_for_players(
                    inventories[age], player_count) for _ in range(count))
            if any(card.age != age for card in definitions):
                raise ValueError(f"age {age} military deck requires age {age} cards")
            counts: Counter[str] = Counter()
            deck = []
            for card in definitions:
                occurrence = counts[card.id]
                counts[card.id] += 1
                instance_id = f"military-{age}-{card.id}-{occurrence}"
                self.military_draw_cards[instance_id] = card
                deck.append(instance_id)
            self.military_decks[age] = deck
        self.common_tactics: list[str] = []
        self.private_tactics: dict[int, list[str]] = {i: [] for i in range(player_count)}
        self.current_tactics: dict[int, str | None] = {i: None for i in range(player_count)}
        self.tactic_used_this_turn: dict[int, bool] = {i: False for i in range(player_count)}
        self.sun_tzu_legacy_tactics: set[str] = set()
        # TODO(military-discard-refactor): Keep the current flat list stable for
        # now. Later extract `_discard_military(instance_id, hidden=False)` and
        # a matching refill interface, then evaluate age-bucketed storage such
        # as `dict[int, list[str]]`. That refactor must also cover hidden
        # information, observations, JSON saves, replay compatibility, and
        # related tests without changing discard, reshuffle, or draw order.
        # TODO(military-discard-refactor): Remove `retired_military` gradually
        # only after the age-bucket model and its compatibility path are proven.
        self.discarded_military: list[str] = []
        self.hidden_military_discards: set[str] = set()
        self.active_pacts: dict[int, dict] = {}
        self.pact_exchanges_used: set[tuple[int, str]] = set()
        self.pending_pact: dict | None = None
        self.last_pact_result: dict | None = None
        self.pending_wars: dict[int, dict] = {}
        self.pending_himeji_war: dict | None = None
        self.last_war_result: dict | None = None
        self.pending_aggression: dict | None = None
        self.pending_attack_choice: dict | None = None
        self.pending_technology_war: dict | None = None
        self.pending_event_choices: dict | None = None
        self.pending_colonization: dict | None = None
        self.last_colonization_result: dict | None = None
        self.latest_revealed_event_id: str | None = None
        self.last_event_choice_result: dict | None = None
        self.last_aggression_result: dict | None = None
        self.retired_military: list[str] = []
        self.public_removed_pacts: list[str] = []
        self._military_faces = {
            (card["age"], card["id"]): card
            for card in military_catalog(player_count)["cards"]
        }
        if not _preordered:
            rng.shuffle(age_a_ids)
            rng.shuffle(age_i_ids)
            rng.shuffle(age_ii_ids)
            rng.shuffle(age_iii_ids)
            rng.shuffle(event_ids)
            for deck in self.military_decks.values():
                military_rng.shuffle(deck)
        # Instance numbers follow draw order, so duplicate cards keep stable
        # identities when a recorded, preordered deck is reconstructed.
        reordered_military: dict[str, MilitaryCard] = {}
        for age, deck in self.military_decks.items():
            counts: Counter[str] = Counter()
            ordered_cards = [self.military_draw_cards[key] for key in deck]
            for index, card in enumerate(ordered_cards):
                instance_id = f"military-{age}-{card.id}-{counts[card.id]}"
                counts[card.id] += 1
                deck[index] = instance_id
                reordered_military[instance_id] = card
        self.military_draw_cards = reordered_military
        for player in self.players:
            player.colony_card_ids = {key: card.id for key, card in self.military_draw_cards.items()
                                      if card.kind == MilitaryKind.TERRITORY}
        self._refill_seed = rng.getrandbits(64)
        self._military_refill_seed = military_rng.getrandbits(64)
        self._military_refill_index = 0
        current_event_count = player_count + 2
        self.public_board = PublicBoard(
            civil_row=age_a_ids[:13],
            civil_deck=age_a_ids[13:],
            future_civil_decks={1: age_i_ids, 2: age_ii_ids, 3: age_iii_ids},
            discarded_civil=[],
            retired_age_a_civil=[],
            current_events=event_ids[:current_event_count],
            unused_age_a_events=event_ids[current_event_count:],
            future_events=[],
        )
        self.event_placement_sources: dict[str, int] = {}
        # Remember each seat's contributions at shuffle time, not their hidden
        # positions or whether a particular copy remains in the current pile.
        self.current_own_event_snapshot: dict[int, list[str]] = {}
        self.current_event_past_start = 0
        self.current_event_origin_snapshot: list[dict] = [{
            "source": "opening", "player_id": None, "age": 0,
            "count": current_event_count,
        }]
        self.starting_player = starting_player
        self.current_player = starting_player
        # The turn owner stays fixed while another player handles a response.
        # current_player is also used as the active decision seat in those phases.
        self.turn_owner_id = starting_player
        self.current_age = 0
        self.final_turns_remaining: int | None = None
        self.opening_turns_finished = 0
        self.phase = "opening"
        self.action_history: list[dict] = []
        self.random_results: dict[str, list[str]] = {}
        self._forced_refill_order: list[str] | None = None
        self._forced_military_refills: dict[str, list[str]] = {}
        self._event_promotion_index = 0
        self._forced_event_promotions: dict[str, list[str]] = {}
        self._setup_record = {
            "schema_version": 2,
            "rules_version": 2,
            "player_count": player_count,
            "starting_player": starting_player,
            "age_a_civil_order": [self._civil_data(self.cards[key].card)
                                  for key in age_a_ids],
            "age_i_civil_order": [self._civil_data(self.cards[key].card)
                                  for key in age_i_ids],
            "age_ii_civil_order": [self._civil_data(self.cards[key].card)
                                    for key in age_ii_ids],
            "age_iii_civil_order": [self._civil_data(self.cards[key].card)
                                     for key in age_iii_ids],
            "age_a_event_order": [self._military_data(self.military_cards[key])
                                  for key in event_ids],
            **{f"age_{age}_military_order": [
                self._military_data(self.military_draw_cards[key])
                for key in self.military_decks[age]] for age in (1, 2, 3)},
        }

    def _add_civil_instances(self, definitions: tuple[CivilCard, ...]) -> list[str]:
        counts: Counter[str] = Counter()
        ids: list[str] = []
        for card in definitions:
            occurrence = counts[card.id]
            counts[card.id] += 1
            instance_id = f"civil-{card.age}-{card.id}-{occurrence}"
            # Age-specific IDs are expected, but guard custom test fixtures too.
            while instance_id in self.cards:
                occurrence += 1
                instance_id = f"civil-{card.age}-{card.id}-{occurrence}"
            self.cards[instance_id] = CardInstance(instance_id, card)
            ids.append(instance_id)
        return ids

    @staticmethod
    def _civil_data(card: CivilCard) -> dict:
        return {"id": card.id, "name_en": card.name_en, "kind": card.kind.value,
                "age": card.age, "edition": card.edition,
                "minimum_players": card.minimum_players,
                "wonder_costs": list(card.wonder_costs),
                "wonder_cost_kind": card.wonder_cost_kind,
                "technology_kind": (card.technology_kind.value
                                    if card.technology_kind is not None else None)}

    @staticmethod
    def _military_data(card: MilitaryCard) -> dict:
        return {"id": card.id, "name_en": card.name_en, "kind": card.kind.value,
                "age": card.age, "edition": card.edition}

    @staticmethod
    def _civil_from_data(item: dict) -> CivilCard:
        return CivilCard(
            id=item["id"], name_en=item["name_en"], kind=CivilKind(item["kind"]),
            age=item["age"], edition=item["edition"],
            minimum_players=item["minimum_players"],
            wonder_costs=tuple(item.get("wonder_costs", ())),
            wonder_cost_kind=item.get("wonder_cost_kind", "ore"),
            technology_kind=(TechnologyKind(item["technology_kind"])
                             if item.get("technology_kind") is not None else None),
        )

    @staticmethod
    def _military_from_data(item: dict) -> MilitaryCard:
        return MilitaryCard(
            id=item["id"], name_en=item["name_en"],
            kind=MilitaryKind(item["kind"]), age=item["age"],
            edition=item["edition"],
        )

    def _attack_allowed(self, attacker_id: int, defender_id: int, *, war: bool) -> bool:
        """Apply pact prohibitions that affect whether an attack can be declared."""
        for pact in self.active_pacts.values():
            card_id = self.military_draw_cards[pact["instance_id"]].id
            parties = {pact["proposer_id"], pact["target_player_id"]}
            if (parties == {attacker_id, defender_id}
                    and card_id in {"peace_treaty", "acceptance_of_supremacy",
                                    "loss_of_sovereignty"}):
                return False
            if war and card_id == "loss_of_sovereignty" and defender_id == pact["b_player_id"]:
                return False
        return True

    def _open_borders_attack_bonus(self, attacker_id: int, defender_id: int) -> int:
        return 2 * sum(
            self.military_draw_cards[pact["instance_id"]].id == "open_borders_agreement"
            and {pact["a_player_id"], pact["b_player_id"]}
            == {attacker_id, defender_id}
            for pact in self.active_pacts.values()
        )

    def _end_pacts_on_attack(self, attacker_id: int, defender_id: int) -> None:
        """Attack declarations publicly end the two pacts printed with that condition."""
        for proposer_id, pact in list(self.active_pacts.items()):
            if {pact["proposer_id"], pact["target_player_id"]} != {attacker_id, defender_id}:
                continue
            card_id = self.military_draw_cards[pact["instance_id"]].id
            if card_id in {"promise_of_military_protection", "military_pact"}:
                del self.active_pacts[proposer_id]
                self.discarded_military.append(pact["instance_id"])
                self.public_removed_pacts.append(pact["instance_id"])
        self._sync_pact_effects()

    def _pact_modifiers(self, player_id: int) -> dict[str, int]:
        """Continuous treaty bonuses; roles live on the accepted pact."""
        result = {key: 0 for key in ("military_actions", "strength", "colonization",
                                      "blue_tokens", "food", "ore", "culture")}
        for pact in self.active_pacts.values():
            a, b = pact["a_player_id"], pact["b_player_id"]
            if player_id not in (a, b):
                continue
            card_id = self.military_draw_cards[pact["instance_id"]].id
            side_a = player_id == a
            if card_id == "open_borders_agreement":
                result["military_actions"] += 1
            elif card_id == "naval_trade_agreement":
                result["colonization"] += int(side_a)
                result["blue_tokens"] += -1 if side_a else 2
            elif card_id == "promise_of_military_protection":
                result["culture"] += 1 if side_a else -1
                result["strength"] += 0 if side_a else 4
            elif card_id == "international_trade_agreement":
                result["ore" if side_a else "food"] += 1
            elif card_id == "acceptance_of_supremacy":
                result["ore"] += 1 if side_a else -1
            elif card_id == "military_pact":
                result["strength"] += 3
            elif card_id == "international_tourism":
                other = b if side_a else a
                result["culture"] += len(self.players[other].completed_wonders)
            elif card_id == "peace_treaty":
                result["culture"] += 1
            elif card_id == "loss_of_sovereignty":
                result["culture"] += 2 if side_a else -1
        return result

    def _science_pact_partners(self, player_id: int) -> tuple[int, ...]:
        return tuple((pact["b_player_id"] if pact["a_player_id"] == player_id
                      else pact["a_player_id"])
                     for pact in self.active_pacts.values()
                     if (player_id in (pact["a_player_id"], pact["b_player_id"])
                         and self.military_draw_cards[pact["instance_id"]].id
                         == "scientific_cooperation"))

    def _science_pact_ready(self, player_id: int) -> bool:
        partners = Counter(self._science_pact_partners(player_id))
        return all(self.players[other].science >= amount
                   for other, amount in partners.items())

    def _pay_science_pact(self, player_id: int) -> None:
        for partner_id in self._science_pact_partners(player_id):
            self.players[partner_id].science -= 1

    def _sync_pact_effects(self) -> None:
        """Reconcile permanent action/strength/blue tokens when pacts change."""
        active_ids = {pact["instance_id"] for pact in self.active_pacts.values()}
        self.pact_exchanges_used = {key for key in self.pact_exchanges_used
                                    if key[1] in active_ids}
        for player in self.players:
            effect = self._pact_modifiers(player.player_id)
            delta = effect["military_actions"] - player.pact_military_actions
            player.available_military_actions = max(0, player.available_military_actions + delta)
            player.pact_military_actions = effect["military_actions"]
            player.pact_strength = effect["strength"]
            player.pact_colonization_bonus = effect["colonization"]
            blue_delta = effect["blue_tokens"] - player.pact_blue_tokens
            player.pact_blue_tokens = effect["blue_tokens"]
            if blue_delta >= 0:
                player.blue_bank += blue_delta
            elif player.blue_bank >= -blue_delta:
                player.apply_blue_token_loss(-blue_delta, BlueTokenLoss(-blue_delta))
            else:
                self.pending_blue_token_returns.append({
                    "player_id": player.player_id, "amount": -blue_delta,
                    "reason": "naval_trade_agreement",
                })

    def _enter_blue_token_return(self, *, start_turn_after: bool = False) -> None:
        if self.pending_blue_token_returns:
            self.resume_after_blue_returns = (
                self.current_player, "start_turn" if start_turn_after else self.phase)
            self.current_player = self.pending_blue_token_returns[0]["player_id"]
            self.phase = "blue_token_return"

    def decision_player_ids(self) -> tuple[int, ...]:
        if self.phase == "game_over":
            return ()
        if self.phase == "event_choice":
            assert self.pending_event_choices is not None
            pending = self.pending_event_choices
            return tuple(
                (pending["revealer_id"] + offset) % len(self.players)
                for offset in range(len(self.players))
                if ((pending["revealer_id"] + offset) % len(self.players)
                    in pending.get("participants", range(len(self.players)))
                    and (pending["revealer_id"] + offset) % len(self.players)
                    not in pending["choices"])
            )
        return (self.current_player,)

    def legal_actions(self, player_id: int) -> tuple[Action, ...]:
        if type(player_id) is not int or not 0 <= player_id < len(self.players):
            return ()
        if self.phase == "event_choice":
            if player_id not in self.decision_player_ids():
                return ()
            return self._event_choice_actions(player_id)
        if player_id != self.current_player:
            return ()
        if self.phase in {"colonization_bid", "colonization_send"}:
            return self._colonization_actions(player_id)
        if self.phase == "colonization_reward":
            return tuple(ChooseColonyReward(kind) for kind in
                         ("science", "ore", "food", "culture"))
        if self.phase == "suez_colonization":
            return (SkipSuezColonization(), *(
                ColonizeWithSuez(instance_id)
                for instance_id in self.players[player_id].military_hand
                if self.military_draw_cards[instance_id].kind == MilitaryKind.TERRITORY
            ))
        if self.phase == "united_nations_event":
            return (SkipUnitedNationsEvent(), *(
                RevealUnitedNationsEvent(instance_id)
                for instance_id in self.players[player_id].military_hand
                if (self.military_draw_cards[instance_id].age == 3
                    and self.military_draw_cards[instance_id].kind == MilitaryKind.EVENT)
            ))
        if self.phase == "attack_choice":
            return self._attack_choice_actions(player_id)
        if self.phase == "technology_war":
            return self._technology_war_actions(player_id)
        if self.phase == "opening":
            return self._opening_actions(player_id)
        if self.phase == "blue_token_return":
            amount = self.pending_blue_token_returns[0]["amount"]
            return tuple(ReturnBlueTokens(loss)
                         for loss in self.players[player_id].blue_token_loss_plans(amount))
        if self.phase == "saladin_choice":
            return (ChooseSaladinBonus("strength"), ChooseSaladinBonus("civil_actions"))
        if self.phase == "olympics_decision":
            return (HoldOlympics(), SkipOlympics())
        if self.phase == "fleming_peek":
            return (SkipFlemingPeek(), *(
                PeekFlemingHand(target.player_id)
                for target in self.players
                if (target.player_id != player_id
                    and target.player_id != self.fleming_previous_target.get(player_id))
            ))
        if self.phase == "political_action":
            player = self.players[player_id]
            actions: list[Action] = [SkipPoliticalAction()]
            if player.leader_card_id == "alexander":
                actions.append(RemoveAlexander())
            if (player.leader_card_id == "catherine_the_great"
                    and not player.catherine_used_this_game):
                actions.append(UseCatherineAbility())
            for instance_id in player.military_hand:
                card = self.military_draw_cards[instance_id]
                if card.kind in (MilitaryKind.EVENT, MilitaryKind.TERRITORY):
                    actions.append(PrepareEvent(instance_id))
                    if (card.kind == MilitaryKind.TERRITORY
                            and player.leader_card_id == "christopher_columbus"):
                        actions.append(ColonizeWithColumbus(instance_id))
                elif card.kind == MilitaryKind.TREATY and len(self.players) > 2:
                    for target in self.players:
                        if target.player_id != player_id:
                            choices = (True, False) if card.id in ASYMMETRIC_TREATY_IDS else (True,)
                            for proposer_is_a in choices:
                                actions.append(OfferPact(instance_id, target.player_id, proposer_is_a))
                elif (card.kind == MilitaryKind.WAR
                      and player.leader_card_id != "mahatma_gandhi"
                      and (self.final_turns_remaining is None
                           or self.final_turns_remaining > len(self.players))):
                    printed_cost = RED_ACTION_COUNTS.get(card.id)
                    if printed_cost is None:
                        continue
                    for target in self.players:
                        if (target.player_id == player_id
                                or not self._attack_allowed(player_id, target.player_id, war=True)):
                            continue
                        cost = printed_cost + 3 * (target.leader_card_id == "mahatma_gandhi")
                        if player.available_military_actions >= cost:
                            actions.append(DeclareWar(instance_id, target.player_id))
                elif card.kind == MilitaryKind.AGGRESSION and player.leader_card_id != "mahatma_gandhi":
                    printed_cost = RED_ACTION_COUNTS.get(card.id)
                    if printed_cost is None:
                        continue
                    for target in self.players:
                        if (target.player_id == player_id
                                or not self._attack_allowed(player_id, target.player_id, war=False)):
                            continue
                        if card.id == "kidnap" and not self._kidnap_legal_cards(player_id, target.player_id):
                            continue
                        if card.id == "annex" and not target.colonies:
                            continue
                        cost = printed_cost + 3 * (target.leader_card_id == "mahatma_gandhi")
                        if player.available_military_actions >= cost:
                            attack_strength = (self.military_strength(player_id)
                                               + self._open_borders_attack_bonus(
                                                   player_id, target.player_id))
                            defender_strength = self.military_strength(target.player_id)
                            if attack_strength > defender_strength:
                                actions.append(DeclareAggression(instance_id, target.player_id))
                            actions.extend(
                                DeclareAggression(instance_id, target.player_id, unit_id)
                                for unit_id in self._himeji_unit_choices(player_id)
                                if attack_strength + self._himeji_unit_strength(
                                    player_id, unit_id) > defender_strength)
                if (player.leader_card_id == "confucius"
                        and card.kind not in (MilitaryKind.EVENT, MilitaryKind.TERRITORY)):
                    actions.append(PrepareEvent(instance_id))
            for proposer_id, pact in self.active_pacts.items():
                if player_id in (proposer_id, pact["target_player_id"]):
                    actions.append(CancelPact(proposer_id))
            return tuple(actions)
        if self.phase == "pact_response":
            return (RespondPact(True), RespondPact(False))
        if self.phase == "aggression_defense":
            assert self.pending_aggression is not None
            defender = self.players[player_id]
            required = (self.pending_aggression["attacker_strength"]
                        - self.pending_aggression["defender_strength"])
            actions = [ConcedeAggression()]
            hand = defender.military_hand
            for size in range(0, min(defender.base_military_actions, len(hand)) + 1):
                for cards in combinations(hand, size):
                    bonus = sum(self._defense_card_strength(key) for key in cards)
                    if bonus >= required:
                        actions.append(DefendAggression(cards))
                    actions.extend(
                        DefendAggression(cards, unit_id)
                        for unit_id in self._himeji_unit_choices(player_id)
                        if bonus + self._himeji_unit_strength(player_id, unit_id) + 3
                        >= required)
            return tuple(actions)
        if self.phase == "war_himeji":
            return (ChooseHimejiUnit(), *(
                ChooseHimejiUnit(unit_id)
                for unit_id in self._himeji_unit_choices(player_id)))
        if self.phase == "military_discard":
            return tuple(DiscardMilitaryCard(instance_id)
                         for instance_id in self.players[player_id].military_hand)
        if self.phase == "civil_action":
            return self._civil_actions(player_id)
        return ()

    def _take_card_cost(self, player_id: int, slot: int) -> int:
        """Authoritative row price including wonder surcharge and discounts."""
        player = self.players[player_id]
        cost = self.public_board.row_cost(slot)
        instance_id = (self.public_board.civil_row[slot]
                       if slot < len(self.public_board.civil_row) else None)
        if instance_id is not None:
            card = self.cards[instance_id].card
            if card.kind == CivilKind.WONDER:
                cost += player.wonder_card_surcharge
                if card.id == "taj_mahal" and player.leader_replaced_this_turn:
                    cost = max(0, cost - 2)
            elif card.kind == CivilKind.TECHNOLOGY:
                cost = player.technology_take_card_cost(cost)
            elif card.id == "nelson_mandela" and player.discontent_workers == 0:
                cost += 3
        return cost

    def _take_card_actions(self, player_id: int) -> list[TakeCard]:
        player = self.players[player_id]
        actions: list[TakeCard] = []
        for slot, instance_id in enumerate(self.public_board.civil_row):
            if instance_id is None:
                continue
            card = self.cards[instance_id].card
            action_cost = self._take_card_cost(player_id, slot)
            if card.kind == CivilKind.WONDER:
                if player.unfinished_wonder is not None:
                    continue
            else:
                if len(player.civil_hand) >= player.civil_hand_limit:
                    continue
                if card.kind == CivilKind.LEADER and card.age in player.leader_ages_taken:
                    continue
                if card.kind == CivilKind.TECHNOLOGY:
                    held_ids = {self.cards[key].card.id for key in player.civil_hand}
                    if (card.id in held_ids or card.id in player.technologies
                            or card.id == player.government.id):
                        continue
            if player.can_pay_civil_actions(action_cost):
                actions.append(TakeCard(slot))
            if (self.phase == "civil_action" and card.kind == CivilKind.TECHNOLOGY
                    and player.can_use_gutenberg(card.technology_kind)
                    and player.can_pay_civil_actions(max(0, action_cost - 1))):
                actions.append(TakeCard(slot, use_gutenberg=True))
        return actions

    def _kidnap_legal_cards(self, attacker_id: int, defender_id: int) -> tuple[str, ...]:
        """Cards the attacker could take from the defender's civil hand."""
        attacker = self.players[attacker_id]
        if len(attacker.civil_hand) >= attacker.civil_hand_limit:
            return ()
        held_ids = {self.cards[key].card.id for key in attacker.civil_hand}
        result = []
        for instance_id in self.players[defender_id].civil_hand:
            card = self.cards[instance_id].card
            if card.kind == CivilKind.LEADER and card.age in attacker.leader_ages_taken:
                continue
            if card.kind == CivilKind.TECHNOLOGY and (
                    card.id in held_ids or card.id in attacker.technologies
                    or card.id == attacker.government.id):
                continue
            result.append(instance_id)
        return tuple(result)

    def _opening_actions(self, player_id: int) -> tuple[Action, ...]:
        actions: list[Action] = self._take_card_actions(player_id)
        return (*actions, EndTurn())

    @staticmethod
    def _wonder_completion_food_gains(
        player: PlayerBoard, wonder: CivilCard, progress: int, stages: int,
        payment: TokenPayment,
    ) -> tuple[TokenGain | None, ...]:
        if (wonder.id != "hanging_gardens"
                or progress + stages != len(wonder.wonder_costs)):
            return (None,)
        mine_tokens_before = sum(
            state.blue_tokens for state in player.technologies.values()
            if state.card.kind == TechnologyKind.MINE
        )
        mine_tokens_after = sum(count for _, count in payment.final_tokens)
        # Payment frees blue tokens; completing the wonder also returns its
        # previously placed stage markers before the food gain is resolved.
        bank_after_completion = (
            player.blue_bank + mine_tokens_before - mine_tokens_after
            + progress
        )
        return player.gain_plans(
            TechnologyKind.FARM, 2, blue_bank=bank_after_completion,
        )

    def _complete_wonder(
        self, owner: PlayerBoard, instance_id: str,
        food_gain: TokenGain | None,
    ) -> None:
        """Resolve the completion common to every wonder-building route."""
        wonder = self.cards[instance_id].card
        owner.complete_wonder(instance_id)
        owner.unfinished_wonder = None
        owner.unfinished_wonder_progress = 0
        if wonder.id == "hanging_gardens":
            if food_gain is None:
                raise IllegalAction("Hanging Gardens completion needs a food gain")
            owner.apply_gain(TechnologyKind.FARM, 2, food_gain)
        elif food_gain is not None:
            raise IllegalAction("wonder does not grant food on completion")
        if wonder.id == "international_red_cross":
            owner.culture += sum(len(player.colonies) for player in self.players)
        if (wonder.id == "united_nations"
                and any(card.age == 3 and card.kind == MilitaryKind.EVENT
                        for key in owner.military_hand
                        for card in (self.military_draw_cards[key],))):
            self.phase = "united_nations_event"
        if (wonder.id == "suez_canal"
                and any(self.military_draw_cards[key].kind == MilitaryKind.TERRITORY
                        for key in owner.military_hand)):
            self.phase = "suez_colonization"
        reward = WONDER_COMPARISON_COMPLETION_REWARDS.get(wonder.id, {}).get(len(self.players), 0)
        if reward:
            own_values = self._production_strength_values(owner)
            opponent_values = [self._production_strength_values(p) for p in self.players if p is not owner]
            unique_leads = sum(
                all(value > opponent[attribute] for opponent in opponent_values)
                for attribute, value in own_values.items()
            )
            owner.culture += unique_leads * reward

    def _production_strength_values(self, player: PlayerBoard) -> dict[str, int]:
        """Current gross production/strength, shared by displays and comparisons."""
        colors = len(self.civil_hand_colors(player.player_id))
        pact = self._pact_modifiers(player.player_id)
        return {
            "food_production": player.base_food_production + player.leader_hand_production(colors, "food") + pact["food"],
            "ore_production": (player.base_ore_production + player.leader_hand_production(colors, "ore")
                               + player.wonder_age_production(self.current_age, "ore") + pact["ore"]),
            "science_production": (player.base_science_production
                                   + player.wonder_age_production(self.current_age, "science_production")),
            "culture_production": max(0, player.base_culture_production
                                      + player.wonder_age_production(
                                          self.current_age, "culture_production")
                                      + pact["culture"]
                                      + (self._standing_tactical_result(player.player_id)[1]
                                         if player.leader_card_id == "jan_zizka" else 0)),
            "strength": self.military_strength(player.player_id),
        }

    def _civil_actions(self, player_id: int) -> tuple[Action, ...]:
        player = self.players[player_id]
        if self.boudica_pending_choice:
            return (
                *(ChooseBoudicaReward(reward, gain)
                  for reward, kind in (("food", TechnologyKind.FARM), ("resources", TechnologyKind.MINE))
                  for gain in player.gain_plans(kind, 1)),
                ChooseBoudicaReward("science"),
            )
        actions: list[Action] = self._take_card_actions(player_id)
        actions.extend(UseWonderAbility(wonder_id)
                       for wonder_id in sorted(set(player.wonder_card_ids[key]
                                                   for key in player.completed_wonders
                                                   if key in player.wonder_card_ids))
                       if player.can_use_wonder_ability(wonder_id))
        actions.extend(
            ExchangeWonderTokens(player.wonder_card_ids[key], tokens, gain)
            for key in player.completed_wonders
            for tokens in range(1, player.wonder_blue_tokens.get(key, 0) + 1)
            for gain in player.wonder_token_exchange_gains(key, tokens)
        )
        # Civil and military actions are independent channels. Future leaders
        # may add restricted or temporary allowances alongside these flags;
        # those allowances must not be folded into the permanent totals.
        can_use_civil_action = player.can_pay_civil_actions()
        can_use_military_action = player.available_military_actions > 0
        if not self.tactic_used_this_turn[player_id]:
            if can_use_military_action:
                actions.extend(PlayTactic(key) for key in player.military_hand
                               if (self.military_draw_cards[key].kind == MilitaryKind.TACTIC
                                   and self.military_draw_cards[key].id in TACTIC_FACES))
            if player.available_military_actions >= 2:
                actions.extend(CopyTactic(key) for key in self.common_tactics
                               if (key != self.current_tactics[player_id]
                                   and self.military_draw_cards[key].id in TACTIC_FACES))
        states = sorted(player.technologies.values(), key=lambda state: state.card.id)
        for pact in self.active_pacts.values():
            if (player_id, pact["instance_id"]) not in self.pact_exchanges_used:
                if (player_id not in (pact["a_player_id"], pact["b_player_id"])
                        or self.military_draw_cards[pact["instance_id"]].id
                        != "trade_routes_agreement"):
                    continue
                pay_kind = (TechnologyKind.FARM if player_id == pact["a_player_id"]
                            else TechnologyKind.MINE)
                payment = player.best_payment(pay_kind, 1)
                if payment is not None:
                    trial = deepcopy(player)
                    trial.apply_payment(pay_kind, 1, payment)
                    gain_kind = (TechnologyKind.MINE if pay_kind == TechnologyKind.FARM
                                 else TechnologyKind.FARM)
                    if trial.gain_plans(gain_kind, 1):
                        actions.append(ExchangePactGoods(pact["proposer_id"]))
        if player.leader_card_id == "winston_churchill" and not player.churchill_used_this_turn:
            actions.extend((ChooseChurchillBenefit("culture"),
                            ChooseChurchillBenefit("military")))

        technology_ids = sorted({
            self.cards[key].card.id for key in player.civil_hand
            if self.cards[key].card.kind == CivilKind.TECHNOLOGY
            and self.cards[key].card.id in self._civil_technologies
        })
        for technology_id in technology_ids:
            technology = self._civil_technologies[technology_id]
            pact_discount = 2 * len(self._science_pact_partners(player_id))
            pact_ready = self._science_pact_ready(player_id)
            if technology.kind == TechnologyKind.GOVERNMENT:
                if (technology.id != player.government.id
                        and can_use_civil_action
                        and technology.research_cost is not None
                        and pact_ready
                        and player.science >= max(0, player.effective_research_cost(technology) - pact_discount)):
                    actions.append(ChangeGovernment(technology_id))
                    if player.can_use_jobs_exchange():
                        actions.append(ChangeGovernment(technology_id, use_jobs=True))
                if (technology.id != player.government.id
                        and technology.revolution_cost is not None
                        and pact_ready
                        and player.science >= max(0, technology.revolution_cost - pact_discount)
                        and player.can_revolt):
                    actions.append(ChangeGovernment(technology_id, revolution=True))
                    if player.can_use_jobs_exchange():
                        actions.append(ChangeGovernment(technology_id, revolution=True, use_jobs=True))
                continue
            replaced = next(
                (state for state in player.technologies.values()
                 if state.card.kind == technology.kind),
                None,
            ) if technology.kind in SPECIAL_TECHNOLOGY_KINDS else None
            if (technology.id not in player.technologies
                    and (replaced is None or replaced.card.age < technology.age)
                    and technology.research_cost is not None):
                cost = max(0, player.effective_research_cost(technology) - pact_discount)
                if pact_ready and can_use_civil_action and player.can_afford_research(technology, cost):
                    actions.append(DevelopTechnology(technology_id))
                    if player.can_use_jobs_exchange(
                            technology.blue_token_bonus - (replaced.card.blue_token_bonus if replaced else 0)):
                        actions.append(DevelopTechnology(technology_id, use_jobs=True))
                if (pact_ready and player.can_use_gutenberg(technology.kind)
                        and player.can_afford_research(technology, max(0, cost - 1))):
                    actions.append(DevelopTechnology(technology_id, use_gutenberg=True))
                    if player.can_use_jobs_exchange(
                            technology.blue_token_bonus - (replaced.card.blue_token_bonus if replaced else 0)):
                        actions.append(DevelopTechnology(technology_id, use_gutenberg=True, use_jobs=True))

        if can_use_civil_action:
            leader_ids = sorted({
                self.cards[key].card.id for key in player.civil_hand
                if self.cards[key].card.kind == CivilKind.LEADER
            })
            blue_losses = (player.blue_token_loss_plans(2)
                           if player.leader_card_id == "isabella_of_castile" else (None,))
            actions.extend(PlayLeader(card_id, blue_loss=loss)
                           for card_id in leader_ids for loss in blue_losses)
            if player.leader_card_id == "hammurabi" and player.hammurabi_conversion_available:
                actions.extend(PlayLeader(card_id, blue_loss=loss, use_hammurabi=True)
                               for card_id in leader_ids for loss in blue_losses
                               if player.available_civil_actions > 0)
            if player.leader_card_id == "homer":
                actions.extend(
                    PlayLeader(card_id, player.wonder_card_ids[wonder])
                    for card_id in leader_ids for wonder in player.completed_wonders
                    if wonder not in player.wonder_attached_leaders
                )

            playable_action_ids = sorted({
                self.cards[key].card.id for key in player.civil_hand
                if (self.cards[key].card.kind == CivilKind.ACTION
                    and player.can_play_action_card(key)
                    and self.cards[key].card.id in IMMEDIATE_ACTION_CARD_IDS)
            })
            actions.extend(
                PlayActionCard(card_id) for card_id in playable_action_ids
            )

            population_card_ids = sorted({
                self.cards[key].card.id for key in player.civil_hand
                if (self.cards[key].card.kind == CivilKind.ACTION
                    and player.can_play_action_card(key)
                    and self.cards[key].card.id in POPULATION_FOOD_GAINS)
            })
            population_cost = player.population_cost
            if population_cost is not None:
                farm_tokens_before = sum(
                    state.blue_tokens for state in states
                    if state.card.kind == TechnologyKind.FARM
                )
                for card_id in population_card_ids:
                    food_gain = POPULATION_FOOD_GAINS[card_id] + player.action_card_bonus
                    for payment in player.payment_plans(
                            TechnologyKind.FARM, population_cost):
                        farm_tokens_after = sum(
                            count for _, count in payment.final_tokens
                        )
                        bank_after_payment = (
                            player.blue_bank + farm_tokens_before
                            - farm_tokens_after
                        )
                        actions.extend(
                            PlayPopulationActionCard(
                                card_id, population_cost, payment, gain,
                            )
                            for gain in player.gain_plans(
                                TechnologyKind.FARM,
                                food_gain,
                                starting_tokens=payment.final_tokens,
                                blue_bank=bank_after_payment,
                            )
                        )

            stored_goods_card_ids = sorted({
                self.cards[key].card.id for key in player.civil_hand
                if (self.cards[key].card.kind == CivilKind.ACTION
                    and player.can_play_action_card(key)
                    and self.cards[key].card.id in STORED_GOODS_GAINS)
            })
            current_food_tokens = sum(
                state.blue_tokens for state in states
                if state.card.kind == TechnologyKind.FARM
            )
            for card_id in stored_goods_card_ids:
                effect = STORED_GOODS_GAINS[card_id]
                for food_gain in player.gain_plans(
                        TechnologyKind.FARM, effect.food + player.action_card_bonus):
                    final_food_tokens = sum(
                        count for _, count in food_gain.final_tokens
                    )
                    bank_after_food = (
                        player.blue_bank
                        - (final_food_tokens - current_food_tokens)
                    )
                    actions.extend(
                        PlayStoredGoodsActionCard(
                            card_id, food_gain, resource_gain,
                        )
                        for resource_gain in player.gain_plans(
                            TechnologyKind.MINE,
                            effect.resources + player.action_card_bonus,
                            blue_bank=bank_after_food,
                        )
                    )

            reserve_card_ids = sorted({
                self.cards[key].card.id for key in player.civil_hand
                if (self.cards[key].card.kind == CivilKind.ACTION
                    and player.can_play_action_card(key)
                    and self.cards[key].card.id in RESERVE_GAINS)
            })
            for card_id in reserve_card_ids:
                amount = RESERVE_GAINS[card_id] + player.action_card_bonus
                for gain_kind, technology_kind in (
                    ("food", TechnologyKind.FARM),
                    ("resources", TechnologyKind.MINE),
                ):
                    actions.append(
                        PlayReserveActionCard(
                            card_id, gain_kind, amount,
                            player.preferred_gain_plan(technology_kind, amount),
                        )
                    )

            technology_action_card_ids = sorted({
                self.cards[key].card.id for key in player.civil_hand
                if (self.cards[key].card.kind == CivilKind.ACTION
                    and player.can_play_action_card(key)
                    and self.cards[key].card.id
                    in TECHNOLOGY_SCIENCE_GAINS)
            })
            for card_id in technology_action_card_ids:
                for technology_id in technology_ids:
                    technology = self._civil_technologies[technology_id]
                    if technology.research_cost is None or not self._science_pact_ready(player_id):
                        continue
                    cost = max(0, player.effective_research_cost(technology)
                               - 2 * len(self._science_pact_partners(player_id)))
                    if technology.kind == TechnologyKind.GOVERNMENT:
                        if (technology.id != player.government.id
                                and player.science >= cost):
                            actions.append(PlayTechnologyActionCard(
                                card_id, technology_id, cost,
                                TECHNOLOGY_SCIENCE_GAINS[card_id] + player.action_card_bonus,
                            ))
                            if player.can_use_jobs_exchange():
                                actions.append(PlayTechnologyActionCard(
                                    card_id, technology_id,
                                    cost,
                                    TECHNOLOGY_SCIENCE_GAINS[card_id] + player.action_card_bonus,
                                    use_jobs=True,
                                ))
                        continue
                    replaced = next(
                        (state for state in states
                         if state.card.kind == technology.kind),
                        None,
                    ) if technology.kind in SPECIAL_TECHNOLOGY_KINDS else None
                    if (technology.id not in player.technologies
                            and (replaced is None
                                 or replaced.card.age < technology.age)
                            and player.can_afford_research(technology, cost)):
                        actions.append(PlayTechnologyActionCard(
                            card_id, technology_id, cost,
                            TECHNOLOGY_SCIENCE_GAINS[card_id] + player.action_card_bonus,
                        ))
                        if player.can_use_jobs_exchange(
                                technology.blue_token_bonus - (replaced.card.blue_token_bonus if replaced else 0)):
                            actions.append(PlayTechnologyActionCard(
                                card_id, technology_id,
                                cost,
                                TECHNOLOGY_SCIENCE_GAINS[card_id] + player.action_card_bonus,
                                use_jobs=True,
                            ))

            development_card_ids = sorted({
                self.cards[key].card.id for key in player.civil_hand
                if (self.cards[key].card.kind == CivilKind.ACTION
                    and player.can_play_action_card(key)
                    and (self.cards[key].card.id in DEVELOPMENT_DISCOUNTS
                         or self.cards[key].card.id in UPGRADE_DISCOUNTS))
            })
            for card_id in development_card_ids:
                effect = (DEVELOPMENT_DISCOUNTS.get(card_id)
                          or UPGRADE_DISCOUNTS[card_id])
                if card_id in DEVELOPMENT_DISCOUNTS and player.worker_pool > 0:
                    for state in states:
                        if (state.card.kind not in effect.allowed_kinds
                                or state.card.build_cost is None):
                            continue
                        if state.card.kind in URBAN_BUILDING_KINDS:
                            same_type = sum(
                                item.workers for item in states
                                if item.card.kind == state.card.kind
                            )
                            limit = player.urban_building_limit
                            if limit is not None and same_type >= limit:
                                continue
                        cost = max(
                            0,
                            player.effective_build_cost(state.card)
                            - effect.resources - player.action_card_bonus,
                        )
                        cost = player.construction_resource_cost(cost, state.card.kind)
                        actions.extend(
                            PlayBuildActionCard(
                                card_id, state.card.id, cost, payment,
                            )
                            for payment in player.payment_plans(
                                TechnologyKind.MINE, cost,
                            )
                        )

                for source in states:
                    if (source.workers < 1
                            or source.card.kind not in effect.allowed_kinds):
                        continue
                    for target in states:
                        if (source.card.kind != target.card.kind
                                or source.card.age >= target.card.age
                                or source.card.build_cost is None
                                or target.card.build_cost is None):
                            continue
                        undiscounted = player.effective_upgrade_cost(source.card, target.card)
                        if undiscounted < 0:
                            continue
                        cost = max(0, undiscounted - effect.resources - player.action_card_bonus)
                        cost = player.construction_resource_cost(cost, target.card.kind)
                        actions.extend(
                            PlayUpgradeActionCard(
                                card_id, source.card.id, target.card.id,
                                cost, payment,
                            )
                            for payment in player.payment_plans(
                                TechnologyKind.MINE, cost,
                            )
                        )

            if player.unfinished_wonder is not None:
                wonder = self.cards[player.unfinished_wonder].card
                wonder_payment_kind = (TechnologyKind.FARM
                                       if wonder.wonder_cost_kind == "food"
                                       else TechnologyKind.MINE)
                progress = player.unfinished_wonder_progress
                remaining = len(wonder.wonder_costs) - progress
                max_stages = min(
                    player.wonder_stages_per_action,
                    remaining,
                )
                for stages in range(1, max_stages + 1):
                    cost = sum(wonder.wonder_costs[progress:progress + stages])
                    if wonder_payment_kind == TechnologyKind.MINE:
                        cost = player.construction_resource_cost(cost)
                    payment_tokens_before = sum(
                        state.blue_tokens
                        for state in player.technologies.values()
                        if state.card.kind == wonder_payment_kind
                    )
                    for payment in player.payment_plans(
                            wonder_payment_kind, cost):
                        payment_tokens_after = sum(
                            count for _, count in payment.final_tokens
                        )
                        if (player.blue_bank + payment_tokens_before
                                - payment_tokens_after >= stages):
                            actions.extend(
                                BuildWonder(
                                    wonder.id, stages, cost, payment,
                                    food_gain=food_gain,
                                )
                                for food_gain in self._wonder_completion_food_gains(
                                    player, wonder, progress, stages, payment,
                                )
                            )

                wonder_action_card_ids = sorted({
                    self.cards[key].card.id for key in player.civil_hand
                    if (self.cards[key].card.kind == CivilKind.ACTION
                        and player.can_play_action_card(key)
                        and self.cards[key].card.id
                        in WONDER_STAGE_DISCOUNTS)
                })
                if remaining > 0 and wonder.wonder_cost_kind == "ore":
                    mine_tokens_before = sum(
                        state.blue_tokens
                        for state in player.technologies.values()
                        if state.card.kind == TechnologyKind.MINE
                    )
                    for card_id in wonder_action_card_ids:
                        cost = max(
                            0,
                            wonder.wonder_costs[progress]
                            - WONDER_STAGE_DISCOUNTS[card_id] - player.action_card_bonus,
                        )
                        cost = player.construction_resource_cost(cost)
                        for payment in player.payment_plans(
                                TechnologyKind.MINE, cost):
                            mine_tokens_after = sum(
                                count for _, count in payment.final_tokens
                            )
                            if (player.blue_bank + mine_tokens_before
                                    - mine_tokens_after >= 1):
                                actions.extend(
                                    PlayWonderActionCard(
                                        card_id, wonder.id, cost, payment,
                                        food_gain,
                                    )
                                    for food_gain in self._wonder_completion_food_gains(
                                        player, wonder, progress, 1, payment,
                                    )
                                )

            if not player.assisted_red_cross_this_turn:
                for owner in self.players:
                    if (owner.player_id == player_id
                            or owner.unfinished_wonder is None
                            or owner.blue_bank < 1):
                        continue
                    wonder = self.cards[owner.unfinished_wonder].card
                    if (wonder.id != "international_red_cross"
                            or owner.unfinished_wonder_progress
                            >= len(wonder.wonder_costs)):
                        continue
                    cost = wonder.wonder_costs[owner.unfinished_wonder_progress]
                    actions.extend(
                        BuildWonder(wonder.id, 1, cost, payment,
                                    target_player_id=owner.player_id)
                        for payment in player.payment_plans(
                            TechnologyKind.FARM, cost,
                        )
                    )

        population_cost = player.population_cost
        if can_use_civil_action and population_cost is not None:
            actions.extend(
                IncreasePopulation(payment)
                for payment in player.payment_plans(
                    TechnologyKind.FARM, population_cost,
                )
            )

        if player.worker_pool > 0:
            for state in states:
                if (state.card.kind not in CIVIL_WORKER_TECHNOLOGY_KINDS
                        or state.card.build_cost is None):
                    continue
                if state.card.kind in URBAN_BUILDING_KINDS:
                    same_type = sum(
                        item.workers for item in states
                        if item.card.kind == state.card.kind
                    )
                    limit = player.urban_building_limit
                    if limit is not None and same_type >= limit:
                        continue
                if can_use_civil_action:
                    actions.extend(
                        Build(state.card.id, payment)
                        for payment in player.payment_plans(
                            TechnologyKind.MINE,
                            player.construction_resource_cost(
                                player.effective_build_cost(state.card), state.card.kind,
                            ),
                        )
                    )
                if player.can_use_gutenberg(state.card.kind):
                    discounted = max(0, player.effective_build_cost(state.card) - 1)
                    actions.extend(
                        Build(state.card.id, payment, use_gutenberg=True)
                        for payment in player.payment_plans(
                            TechnologyKind.MINE,
                            player.construction_resource_cost(discounted, state.card.kind),
                        )
                    )

        if can_use_civil_action or player.can_use_gutenberg(TechnologyKind.LAB):
            for source in states:
                if (source.workers < 1
                        or source.card.kind not in CIVIL_WORKER_TECHNOLOGY_KINDS):
                    continue
                for target in states:
                    if (source.card.kind != target.card.kind
                            or source.card.age >= target.card.age
                            or source.card.build_cost is None
                            or target.card.build_cost is None):
                        continue
                    raw_cost = player.effective_upgrade_cost(source.card, target.card)
                    cost = player.construction_resource_cost(raw_cost, target.card.kind)
                    if can_use_civil_action:
                        actions.extend(
                            Upgrade(source.card.id, target.card.id, payment)
                            for payment in player.payment_plans(
                                TechnologyKind.MINE, cost,
                            )
                        )
                    if player.can_use_gutenberg(target.card.kind):
                        discounted = player.construction_resource_cost(
                            max(0, raw_cost - 1),
                            target.card.kind,
                        )
                        actions.extend(
                            Upgrade(source.card.id, target.card.id, payment, use_gutenberg=True)
                            for payment in player.payment_plans(TechnologyKind.MINE, discounted)
                        )
                if can_use_civil_action:
                    actions.append(Destroy(source.card.id))

        if (can_use_civil_action and player.leader_card_id == "johann_sebastian_bach"
                and not player.bach_used_this_turn):
            for source in states:
                if (source.workers < 1 or source.card.kind not in URBAN_BUILDING_KINDS
                        or source.card.kind == TechnologyKind.THEATER):
                    continue
                for target in states:
                    if (target.card.kind != TechnologyKind.THEATER
                            or source.card.id == target.card.id
                            or target.card.age < source.card.age):
                        continue
                    limit = player.urban_building_limit
                    if (source.card.kind != TechnologyKind.THEATER and limit is not None
                            and player._urban_workers(TechnologyKind.THEATER) >= limit):
                        continue
                    cost = player.construction_resource_cost(
                        max(0, player.effective_upgrade_cost(source.card, target.card)),
                        target.card.kind,
                    )
                    actions.extend(
                        Upgrade(source.card.id, target.card.id, payment, use_bach=True)
                        for payment in player.payment_plans(TechnologyKind.MINE, cost)
                    )

        if can_use_military_action:
            if player.leader_card_id == "frederick_barbarossa":
                for state in states:
                    if state.card.kind in MILITARY_UNIT_TECHNOLOGY_KINDS:
                        actions.extend(RecruitWithBarbarossa(state.card.id, food_payment, payment)
                                       for food_payment, payment in player.barbarossa_payment_plans(state.card.id))
            if player.worker_pool > 0:
                for state in states:
                    if (state.card.kind not in MILITARY_UNIT_TECHNOLOGY_KINDS
                            or state.card.build_cost is None):
                        continue
                    actions.extend(
                        BuildMilitaryUnit(state.card.id, payment)
                        for payment in player.payment_plans(
                            TechnologyKind.MINE,
                            max(0, state.card.build_cost
                                - player.military_resource_budget),
                        )
                    )
            for source in states:
                if (source.workers < 1
                        or source.card.kind not in MILITARY_UNIT_TECHNOLOGY_KINDS):
                    continue
                for target in states:
                    if (source.card.kind != target.card.kind
                            or source.card.age >= target.card.age
                            or source.card.build_cost is None
                            or target.card.build_cost is None):
                        continue
                    cost = target.card.build_cost - source.card.build_cost
                    actions.extend(
                        UpgradeMilitaryUnit(
                            source.card.id, target.card.id, payment,
                        )
                        for payment in player.payment_plans(
                            TechnologyKind.MINE,
                            max(0, cost - player.military_resource_budget),
                        )
                    )
                actions.append(DisbandMilitaryUnit(source.card.id))
        actions.append(EndTurn())
        return tuple(actions)

    def apply(self, player_id: int, action: Action) -> None:
        """Validate a submitted action against freshly generated legal actions."""
        self._apply_with_legal_actions(player_id, action, None)

    def _apply_with_legal_actions(
        self, player_id: int, action: Action,
        legal_actions: tuple[Action, ...] | None,
    ) -> None:
        """Use actions just enumerated by the trusted Python match scheduler.

        Public ``apply`` always enumerates for itself. This internal path only
        avoids repeating that work when TTAMatch already holds the same legal
        actions for the current, unchanged state.
        """
        # Validate before any mutation. Reject bool/float slots despite numeric equality.
        if (type(action) not in ACTION_TYPES
                or (type(action) is ExchangeWonderTokens and type(action.tokens) is not int)
                or (type(action) is TakeCard and type(action.slot) is not int)
                or (type(action) in {TakeCard, DevelopTechnology, Build, Upgrade}
                    and type(action.use_gutenberg) is not bool)
                or (type(action) in {DevelopTechnology, ChangeGovernment, PlayTechnologyActionCard}
                    and type(action.use_jobs) is not bool)
                or (type(action) is Upgrade and type(action.use_bach) is not bool)
                or (type(action) is OfferPact and type(action.proposer_is_a) is not bool)
                or (type(action) is PeekFlemingHand and type(action.target_player_id) is not int)
                or (type(action) is BidColony and type(action.amount) is not int)
                or (type(action) is SendColonists and
                    (type(action.units) is not tuple or type(action.bonus_cards) is not tuple
                     or type(action.cook_cards) is not tuple
                     or type(action.isabella_ore) is not int
                     or any(type(key) is not str or type(count) is not int
                            for key, count in action.units)
                     or any(type(key) is not str for key in (*action.bonus_cards, *action.cook_cards))))
                or (type(action) is RespondPact and type(action.accept) is not bool)
                or (type(action) is SubmitEventChoice
                    and (type(action.use_jobs) is not bool
                         or (action.payment is not None and type(action.payment) is not TokenPayment)
                         or (action.food_amount is not None and type(action.food_amount) is not int)
                         or (action.resource_amount is not None and type(action.resource_amount) is not int)
                         or (action.blue_loss is not None and type(action.blue_loss) is not BlueTokenLoss)
                         or (action.target_player_id is not None and type(action.target_player_id) is not int)
                         or (action.slot is not None and type(action.slot) is not int)))
                or (type(action) is SubmitAttackChoice
                    and ((action.food_amount is not None and type(action.food_amount) is not int)
                         or (action.resource_amount is not None and type(action.resource_amount) is not int)
                         or (action.blue_loss is not None and type(action.blue_loss) is not BlueTokenLoss)))
                or (type(action) is SubmitTechnologyWar
                    and (type(action.technology_ids) is not tuple
                         or any(type(key) is not str for key in action.technology_ids)
                         or (action.blue_loss is not None and type(action.blue_loss) is not BlueTokenLoss)))
                or action not in (self.legal_actions(player_id)
                                  if legal_actions is None else legal_actions)):
            raise IllegalAction("Action is not legal for this player and state")
        player = self.players[player_id]
        if isinstance(action, ChooseHimejiUnit):
            pending = self.pending_himeji_war
            assert pending is not None
            pending["choices"][player_id] = action.technology_id
            self.action_history.append({
                "player_id": player_id, "action": "choose_himeji_unit",
                "technology_id": action.technology_id,
            })
            remaining = [seat for seat in pending["participants"]
                         if seat not in pending["choices"]]
            if remaining:
                self.current_player = remaining[0]
                return
            self.current_player = pending["turn_player_id"]
            choices = pending["choices"]
            self.pending_himeji_war = None
            self._resolve_pending_war(choices)
            self._continue_player_turn_after_war()
            return
        if isinstance(action, ChooseSaladinBonus):
            player.choose_saladin_bonus(action.bonus)
            self.action_history.append({"player_id": player_id, "action": "choose_saladin_bonus",
                                        "bonus": action.bonus})
            self._complete_ordinary_turn(player_id)
            return
        if isinstance(action, ReturnBlueTokens):
            task = self.pending_blue_token_returns.pop(0)
            if task["reason"] == "isabella_of_castile":
                removed = player.lose_leader(blue_loss=action.blue_loss)
                if removed is not None:
                    self.public_board.discarded_civil.append(removed)
            else:
                player.apply_blue_token_loss(task["amount"], action.blue_loss)
            self.action_history.append({
                "player_id": player_id, "action": "return_blue_tokens",
                "blue_loss": self._blue_loss_data(action.blue_loss),
            })
            if self.pending_blue_token_returns:
                self.current_player = self.pending_blue_token_returns[0]["player_id"]
            else:
                assert self.resume_after_blue_returns is not None
                self.current_player, resume_phase = self.resume_after_blue_returns
                self.resume_after_blue_returns = None
                if resume_phase == "start_turn":
                    self._start_player_turn()
                elif resume_phase == "colonization_reward":
                    self._finish_colony_reward()
                else:
                    self.phase = resume_phase
            return
        if isinstance(action, BidColony):
            pending = self.pending_colonization
            assert pending is not None
            pending["bid"] = action.amount
            pending["winner_id"] = player_id
            self.action_history.append({"player_id": player_id, "action": "bid_colony",
                                        "amount": action.amount})
            self._next_colonization_bidder()
            return
        if isinstance(action, PassColony):
            pending = self.pending_colonization
            assert pending is not None
            pending["active"].remove(player_id)
            self.action_history.append({"player_id": player_id, "action": "pass_colony"})
            self._next_colonization_bidder()
            return
        if isinstance(action, SendColonists):
            pending = self.pending_colonization
            assert pending is not None
            if action.isabella_ore:
                player.apply_payment(TechnologyKind.MINE, action.isabella_ore,
                                     player.payment_plans(TechnologyKind.MINE,
                                                          action.isabella_ore)[0])
            for key, count in action.units:
                player.technologies[key].workers -= count
                player.yellow_bank += count
            for key in action.bonus_cards:
                player.military_hand.remove(key)
                self.discarded_military.append(key)
            for key in action.cook_cards:
                player.military_hand.remove(key)
                self.discarded_military.append(key)
                self.hidden_military_discards.add(key)
            pending["units"] = action.units
            pending["bonus_cards"] = action.bonus_cards
            pending["cook_card_count"] = len(action.cook_cards)
            pending["force"] = self._colony_force(player_id, action.units,
                                                  action.bonus_cards, action.isabella_ore,
                                                  action.cook_cards)
            pending["isabella_ore"] = action.isabella_ore
            self.action_history.append({"player_id": player_id, "action": "send_colonists",
                                        "units": [list(unit) for unit in action.units],
                                        "bonus_cards": list(action.bonus_cards),
                                        "isabella_ore": action.isabella_ore,
                                        "cook_cards": list(action.cook_cards)})
            self._gain_colony(player_id)
            return
        if isinstance(action, ChooseColonyReward):
            pending = self.pending_colonization
            assert pending is not None
            self.action_history.append({"player_id": player_id,
                                        "action": "choose_colony_reward", "kind": action.kind})
            self._finish_colony_reward(action.kind)
            return
        if isinstance(action, SubmitEventChoice):
            assert self.pending_event_choices is not None
            pending = self.pending_event_choices
            pending["choices"][player_id] = action
            row = {"player_id": player_id, "action": "submit_event_choice",
                   "effect_id": action.effect_id, "choice": action.choice}
            if action.technology_id is not None:
                row["technology_id"] = action.technology_id
            if action.payment is not None:
                row["payment"] = self._payment_data(action.payment)
            if action.use_jobs:
                row["use_jobs"] = True
            if action.food_amount is not None:
                row["food_amount"] = action.food_amount
            if action.resource_amount is not None:
                row["resource_amount"] = action.resource_amount
            if action.instance_id is not None:
                row["instance_id"] = action.instance_id
            if action.blue_loss is not None:
                row["blue_loss"] = self._blue_loss_data(action.blue_loss)
            if action.target_player_id is not None:
                row["target_player_id"] = action.target_player_id
            if action.source_technology_id is not None:
                row["source_technology_id"] = action.source_technology_id
            if action.slot is not None:
                row["slot"] = action.slot
            self.action_history.append(row)
            if not self.decision_player_ids():
                self._resolve_event_choices()
                if self.pending_event_choices is None:
                    self._start_action_phase()
                    if self.pending_blue_token_returns:
                        self._enter_blue_token_return()
            return
        if isinstance(action, HoldOlympics):
            player.culture += 8
            self.olympics_used_this_game = True
            self.olympics_active_player_id = player_id
            self.action_history.append({"player_id": player_id, "action": "hold_olympics"})
            self._start_political_phase()
            return
        if isinstance(action, SkipOlympics):
            self.action_history.append({"player_id": player_id, "action": "skip_olympics"})
            self._start_political_phase()
            return
        if isinstance(action, PeekFlemingHand):
            self.fleming_peek_epoch += 1
            self.fleming_last_peek[player_id] = {
                "target_player_id": action.target_player_id,
                "instance_ids": tuple(self.players[action.target_player_id].military_hand),
                "epoch": self.fleming_peek_epoch,
            }
            self.fleming_previous_target[player_id] = action.target_player_id
            self.action_history.append({
                "player_id": player_id, "action": "peek_fleming_hand",
                "target_player_id": action.target_player_id,
            })
            self._start_political_phase()
            return
        if isinstance(action, SkipFlemingPeek):
            self.fleming_previous_target.pop(player_id, None)
            self.action_history.append({"player_id": player_id, "action": "skip_fleming_peek"})
            self._start_political_phase()
            return
        if isinstance(action, SkipPoliticalAction):
            self.action_history.append({"player_id": player_id, "action": "skip_political_action"})
            self.political_actions_used = 2
            self._start_action_phase()
            return
        if isinstance(action, RemoveAlexander):
            removed = player.lose_leader()
            assert removed is not None
            self.public_board.discarded_civil.append(removed)
            player.yellow_bank += 1
            self.political_actions_used += 1
            self.action_history.append({"player_id": player_id,
                                        "action": "remove_alexander"})
            self._start_action_phase()
            return
        if isinstance(action, UseCatherineAbility):
            own_strength = self.military_strength(player_id)
            affected: list[int] = []
            for rival in self.players:
                if (rival.player_id != player_id and rival.yellow_bank > 0
                        and self.military_strength(rival.player_id) < own_strength):
                    rival.yellow_bank -= 1
                    affected.append(rival.player_id)
            gained_yellow = len(affected) >= (2 if len(self.players) == 4 else 1)
            if gained_yellow:
                player.yellow_bank += 1
            player.catherine_used_this_game = True
            self.political_actions_used += 1
            self.action_history.append({
                "player_id": player_id, "action": "use_catherine_ability",
                "affected_player_ids": affected, "gained_yellow": gained_yellow,
            })
            self._start_action_phase()
            return
        if isinstance(action, ColonizeWithColumbus):
            player.military_hand.remove(action.instance_id)
            removed = player.lose_leader()
            assert removed is not None
            self.public_board.discarded_civil.append(removed)
            self.political_actions_used += 1
            self.pending_colonization = {
                "instance_id": action.instance_id, "revealer_id": player_id,
                "winner_id": player_id, "bid": 0, "force": 0,
                "units": (), "bonus_cards": (), "active": [],
                "stage": "reward", "from_hand": True,
            }
            self.action_history.append({"player_id": player_id,
                                        "action": "colonize_with_columbus",
                                        "instance_id": action.instance_id})
            self._gain_colony(player_id)
            return
        if isinstance(action, SkipSuezColonization):
            self.phase = "civil_action"
            self.action_history.append({"player_id": player_id,
                                        "action": "skip_suez_colonization"})
            return
        if isinstance(action, ColonizeWithSuez):
            player.military_hand.remove(action.instance_id)
            self.pending_colonization = {
                "instance_id": action.instance_id, "revealer_id": player_id,
                "winner_id": player_id, "bid": 0, "force": 0,
                "units": (), "bonus_cards": (), "active": [],
                "stage": "reward", "from_hand": True, "source": "suez",
            }
            self.action_history.append({"player_id": player_id,
                                        "action": "colonize_with_suez",
                                        "instance_id": action.instance_id})
            self._gain_colony(player_id)
            return
        if isinstance(action, SkipUnitedNationsEvent):
            self.phase = "civil_action"
            self.action_history.append({"player_id": player_id,
                                        "action": "skip_united_nations_event"})
            return
        if isinstance(action, RevealUnitedNationsEvent):
            before = [seat.culture for seat in self.players]
            card = self.military_draw_cards[action.instance_id]
            self._resolve_age_iii_event(card.id, player_id)
            self.united_nations_reveals.append({
                "owner_id": player_id,
                "instance_id": action.instance_id,
                "culture_changes": [seat.culture - value
                                    for seat, value in zip(self.players, before)],
            })
            self.phase = "civil_action"
            self.action_history.append({"player_id": player_id,
                                        "action": "reveal_united_nations_event",
                                        "instance_id": action.instance_id})
            return
        if isinstance(action, PrepareEvent):
            card = self.military_draw_cards[action.instance_id]
            self.joan_peek_available = False
            player.military_hand.remove(action.instance_id)
            self.public_board.future_events.insert(0, action.instance_id)
            self.event_placement_sources[action.instance_id] = player_id
            player.culture += card.age
            eleanor_draw_count = 0
            if player.leader_card_id == "eleanor_of_aquitaine":
                hand_count = len(player.military_hand)
                self._draw_military_cards(player_id, 2)
                eleanor_draw_count = len(player.military_hand) - hand_count
            if player.leader_card_id == "nostradamus":
                player.culture += 3
            for observer in self.players:
                if (observer.player_id != player_id
                        and observer.leader_card_id == "nostradamus"):
                    self.nostradamus_seen_events[observer.player_id].append(action.instance_id)
            if player.leader_card_id == "confucius":
                player.science += 1
            self.political_actions_used += 1
            revealed = self.public_board.current_events.pop(0)
            self.public_board.past_events.append(revealed)
            self.latest_revealed_event_id = revealed
            prepare_row = {
                "player_id": player_id, "action": "prepare_event",
                "instance_id": action.instance_id, "revealed_event_id": revealed,
            }
            if player.leader_card_id == "nostradamus":
                prepare_row["nostradamus_culture_gain"] = 3
            if eleanor_draw_count:
                prepare_row["eleanor_draw_count"] = eleanor_draw_count
            self.action_history.append(prepare_row)
            self.last_event_choice_result = None
            self._resolve_revealed_event(revealed, player_id)
            if not self.public_board.current_events:
                self._promote_future_events()
            if self.pending_event_choices is None and self.pending_colonization is None:
                self._start_action_phase()
            return
        if isinstance(action, OfferPact):
            self.political_actions_used += 1
            player.military_hand.remove(action.instance_id)
            self.pending_pact = {
                "instance_id": action.instance_id,
                "proposer_id": player_id,
                "target_player_id": action.target_player_id,
                "a_player_id": player_id if action.proposer_is_a else action.target_player_id,
                "b_player_id": action.target_player_id if action.proposer_is_a else player_id,
            }
            self.phase = "pact_response"
            self.current_player = action.target_player_id
            self.action_history.append({
                "player_id": player_id, "action": "offer_pact",
                "instance_id": action.instance_id,
                "target_player_id": action.target_player_id,
                "proposer_is_a": action.proposer_is_a,
            })
            return
        if isinstance(action, RespondPact):
            assert self.pending_pact is not None
            pact = self.pending_pact
            if action.accept:
                old = self.active_pacts.pop(pact["proposer_id"], None)
                if old is not None:
                    self.discarded_military.append(old["instance_id"])
                    self.public_removed_pacts.append(old["instance_id"])
                self.active_pacts[pact["proposer_id"]] = pact
            else:
                self.players[pact["proposer_id"]].military_hand.append(pact["instance_id"])
            self.last_pact_result = {**pact, "accepted": action.accept}
            self.action_history.append({
                "player_id": player_id, "action": "respond_pact",
                "accept": action.accept,
            })
            self.current_player = pact["proposer_id"]
            self.pending_pact = None
            if action.accept:
                self._sync_pact_effects()
            self._start_action_phase()
            if action.accept:
                self._enter_blue_token_return()
            return
        if isinstance(action, CancelPact):
            self.political_actions_used += 1
            pact = self.active_pacts.pop(action.proposer_id)
            self.discarded_military.append(pact["instance_id"])
            self.public_removed_pacts.append(pact["instance_id"])
            self.action_history.append({
                "player_id": player_id, "action": "cancel_pact",
                "proposer_id": action.proposer_id,
            })
            self._sync_pact_effects()
            self._start_action_phase()
            self._enter_blue_token_return()
            return
        if isinstance(action, DeclareWar):
            self.political_actions_used += 1
            olympics_loss = self._olympics_attack_loss(player_id)
            card = self.military_draw_cards[action.instance_id]
            target = self.players[action.target_player_id]
            cost = RED_ACTION_COUNTS[card.id] + 3 * (target.leader_card_id == "mahatma_gandhi")
            player.available_military_actions -= cost
            player.military_hand.remove(action.instance_id)
            self._end_pacts_on_attack(player_id, action.target_player_id)
            self.pending_wars[player_id] = {
                "attacker_id": player_id, "defender_id": action.target_player_id,
                "instance_id": action.instance_id, "red_cost": cost,
            }
            if card.id == "hybrid_war":
                player.hybrid_war_happiness_penalty += 2
                target.hybrid_war_happiness_penalty += 2
                self.pending_wars[player_id]["happiness_penalty"] = 2
            self.action_history.append({
                "player_id": player_id, "action": "declare_war",
                "instance_id": action.instance_id, "target_player_id": action.target_player_id,
                "olympics_culture_loss": olympics_loss,
            })
            self._start_action_phase()
            return
        if isinstance(action, DeclareAggression):
            self.political_actions_used += 1
            olympics_loss = self._olympics_attack_loss(player_id)
            card = self.military_draw_cards[action.instance_id]
            target = self.players[action.target_player_id]
            cost = RED_ACTION_COUNTS[card.id] + 3 * (target.leader_card_id == "mahatma_gandhi")
            player.available_military_actions -= cost
            player.military_hand.remove(action.instance_id)
            self._end_pacts_on_attack(player_id, action.target_player_id)
            himeji_bonus = (self._himeji_unit_strength(
                player_id, action.himeji_unit_id) if action.himeji_unit_id else 0)
            if action.himeji_unit_id:
                player.culture += 3
            self.pending_aggression = {
                "attacker_id": player_id, "defender_id": action.target_player_id,
                "instance_id": action.instance_id,
                "attacker_strength": (self.military_strength(player_id)
                                      + self._open_borders_attack_bonus(player_id, target.player_id)
                                      + himeji_bonus),
                "defender_strength": self.military_strength(target.player_id)
                + 3 * (target.leader_card_id == "nostradamus"),
                "red_cost": cost,
                "himeji_attacker_unit_id": action.himeji_unit_id,
            }
            self.phase = "aggression_defense"
            self.current_player = action.target_player_id
            self.action_history.append({
                "player_id": player_id, "action": "declare_aggression",
                "instance_id": action.instance_id, "target_player_id": action.target_player_id,
                "olympics_culture_loss": olympics_loss,
                **({"himeji_unit_id": action.himeji_unit_id}
                   if action.himeji_unit_id else {}),
            })
            return
        if isinstance(action, (DefendAggression, ConcedeAggression)):
            assert self.pending_aggression is not None
            pending = self.pending_aggression
            defended = isinstance(action, DefendAggression)
            used = action.instance_ids if defended else ()
            defender_himeji_unit = (
                action.himeji_unit_id if isinstance(action, DefendAggression) else None)
            if defender_himeji_unit:
                pending["defender_strength"] += (
                    self._himeji_unit_strength(player_id, defender_himeji_unit) + 3)
                pending["himeji_defender_unit_id"] = defender_himeji_unit
            for key in used:
                player.military_hand.remove(key)
                self.discarded_military.append(key)
                if self.military_draw_cards[key].kind != MilitaryKind.BONUS:
                    self.hidden_military_discards.add(key)
            self.discarded_military.append(pending["instance_id"])
            self.last_aggression_result = {
                **pending, "defended": defended,
                "defense_cards_used": len(used),
            }
            if not defended:
                card_id = self.military_draw_cards[pending["instance_id"]].id
                transfer = {"spy": ("science", 5),
                            "armed_intervention": ("culture", 7)}.get(card_id)
                if transfer is not None:
                    kind, limit = transfer
                    amount = self._transfer_points(
                        pending["defender_id"], pending["attacker_id"],
                        kind, limit,
                    )
                    self.last_aggression_result.update(
                        transfer_kind=kind, transfer_amount=amount,
                    )
            if defender_himeji_unit:
                self._sacrifice_himeji_unit(player_id, defender_himeji_unit)
            if pending["himeji_attacker_unit_id"]:
                self._sacrifice_himeji_unit(
                    pending["attacker_id"], pending["himeji_attacker_unit_id"])
            self.action_history.append({
                "player_id": player_id,
                "action": "defend_aggression" if defended else "concede_aggression",
                "instance_ids": list(used),
                **({"himeji_unit_id": defender_himeji_unit}
                   if defender_himeji_unit else {}),
            })
            self.current_player = pending["attacker_id"]
            self.pending_aggression = None
            if not defended and self._resolve_aggression_effect(pending):
                return
            self._start_action_phase()
            return
        if isinstance(action, SubmitAttackChoice):
            assert self.pending_attack_choice is not None
            pending = self.pending_attack_choice
            self.action_history.append({
                "player_id": player_id, "action": "submit_attack_choice",
                **{key: value for key, value in action_to_data(action).items()
                   if key != "type"},
            })
            if pending["card_id"] in {"plunder", "plunder_ii", "plunder_iii"}:
                food = action.food_amount or 0
                ore = action.resource_amount or 0
                gained_food = self._transfer_goods(
                    pending["defender_id"], pending["attacker_id"],
                    TechnologyKind.FARM, food)
                gained_ore = self._transfer_goods(
                    pending["defender_id"], pending["attacker_id"],
                    TechnologyKind.MINE, ore)
                self.last_aggression_result.update(
                    food_lost=food, resources_lost=ore,
                    food_gained=gained_food, resources_gained=gained_ore,
                )
            elif pending["card_id"] in {"raid", "raid_ii", "raid_iii"}:
                if action.choice == "raid_target":
                    victim = self.players[pending["defender_id"]]
                    state = victim.technologies[action.technology_id]
                    state.workers -= 1
                    victim.worker_pool += 1
                    pending["destroyed_buildings"].append(action.technology_id)
                    pending["total_cost"] += state.card.build_cost
                pending["raid_slot"] += 1
                if (action.choice != "raid_stop"
                        and pending["raid_slot"] < pending["raid_slots"]
                        and any(candidate.choice == "raid_target"
                                for candidate in self._attack_choice_actions(player_id))):
                    return
                self._finish_raid(pending)
            elif pending["card_id"] == "infiltrate":
                victim = self.players[pending["defender_id"]]
                if action.choice == "infiltrate_leader":
                    amount = victim._leader_bonus("blue_tokens")
                    if amount and victim.blue_bank < amount:
                        pending["chooser_id"] = pending["defender_id"]
                        pending["infiltrate_leader_id"] = action.instance_id
                        self.current_player = pending["defender_id"]
                        return
                    self._finish_infiltrate(pending, action.instance_id)
                elif action.choice == "infiltrate_return_blue":
                    self._finish_infiltrate(
                        pending, pending["infiltrate_leader_id"], action.blue_loss)
                else:
                    self._finish_infiltrate(pending, action.instance_id)
            elif pending["card_id"] == "kidnap":
                attacker = self.players[pending["attacker_id"]]
                defender = self.players[pending["defender_id"]]
                instance_id = next(key for key in self._kidnap_legal_cards(
                    pending["attacker_id"], pending["defender_id"])
                    if self.cards[key].card.id == action.card_id)
                card = self.cards[instance_id].card
                defender.civil_hand.remove(instance_id)
                attacker.civil_hand.append(instance_id)
                attacker.kidnapped_cards_this_turn.add(instance_id)
                if card.kind == CivilKind.LEADER:
                    attacker.leader_ages_taken.add(card.age)
                self.last_aggression_result["stolen_card"] = instance_id
            elif pending["card_id"] == "annex":
                self._transfer_colony(pending["defender_id"],
                                      pending["attacker_id"], action.instance_id)
                self.last_aggression_result["stolen_colony_id"] = action.instance_id
            else:
                assert pending["card_id"] == "enslave"
                self._event_population_loss(pending["defender_id"], action.technology_id)
                self.last_aggression_result["population_lost"] = 1
                self._gain_enslave_reward(pending["attacker_id"])
            self.pending_attack_choice = None
            self.current_player = pending["attacker_id"]
            self._start_action_phase()
            if self.pending_blue_token_returns:
                self._enter_blue_token_return()
            return
        if isinstance(action, SubmitTechnologyWar):
            pending = self.pending_technology_war
            assert pending is not None
            self.action_history.append({
                "player_id": player_id, "action": "submit_technology_war",
                **{key: value for key, value in action_to_data(action).items()
                   if key != "type"},
            })
            if pending["stage"] == "winner_choice":
                pending["technology_ids"] = action.technology_ids
                blue_amount = sum(
                    self.players[pending["loser_id"]].technologies[key].card.blue_token_bonus
                    for key in action.technology_ids)
                loser = self.players[pending["loser_id"]]
                if blue_amount > loser.blue_bank:
                    pending["stage"] = "return_blue"
                    self.current_player = pending["loser_id"]
                    return
                self._finish_technology_war(pending)
            else:
                self._finish_technology_war(pending, action.blue_loss)
            self.pending_technology_war = None
            self.current_player = pending["turn_player_id"]
            self._start_pre_political_phase()
            return
        if isinstance(action, DiscardMilitaryCard):
            player.military_hand.remove(action.instance_id)
            self.discarded_military.append(action.instance_id)
            self.hidden_military_discards.add(action.instance_id)
            eleanor_gain = int(player.leader_card_id == "eleanor_of_aquitaine")
            player.culture += eleanor_gain
            discard_row = {"player_id": player_id,
                           "action": "discard_military_card",
                           "instance_id": action.instance_id}
            if eleanor_gain:
                discard_row["eleanor_culture_gain"] = eleanor_gain
            self.action_history.append(discard_row)
            if len(player.military_hand) <= player.military_hand_limit:
                self._finish_ordinary_turn(player_id)
            return
        if isinstance(action, TakeCard):
            taken_card_id = self.cards[self.public_board.civil_row[action.slot]].card.id
            self._apply_take_card(player_id, action)
            self.action_history.append({"player_id": player_id, "action": "take_card",
                                        "slot": action.slot, "card_id": taken_card_id,
                                        "use_gutenberg": action.use_gutenberg})
            return
        if self.phase == "civil_action":
            self._apply_civil_action(player_id, action)
            return
        # Only opening actions are exposed: all players still have their initial
        # workers/banks, no active leaders or completed wonders, no consumption
        # or corruption. This is NOT the general production implementation.
        self._gain_science_production(player, player.base_science_production)
        player.culture += player.base_culture_production
        for key in ("agriculture", "bronze"):
            tech = player.technologies[key]
            tech.blue_tokens += tech.workers
            player.blue_bank -= tech.workers
        player.available_civil_actions = player.base_civil_actions
        player.available_military_actions = player.base_military_actions
        player.action_cards_taken_this_turn.clear()
        player.action_card_bonus_used_this_turn = False
        player.wonder_abilities_used_this_turn.clear()
        player.leader_replaced_this_turn = False
        self.opening_turns_finished += 1
        self.current_player = (self.current_player + 1) % len(self.players)
        self.turn_owner_id = self.current_player
        self.action_history.append({"player_id": player_id, "action": "end_turn"})
        if self.opening_turns_finished == len(self.players):
            self._start_age_i()

    def _apply_take_card(self, player_id: int, action: TakeCard, *,
                         spend_civil_action: bool = True) -> None:
        player = self.players[player_id]
        instance_id = self.public_board.civil_row[action.slot]
        card = self.cards[instance_id].card
        action_cost = self._take_card_cost(player_id, action.slot)
        if action.use_gutenberg:
            action_cost = player.gutenberg_civil_cost(card.technology_kind, True, action_cost)
        if spend_civil_action:
            player.spend_civil_actions(action_cost)
        self.public_board.civil_row[action.slot] = None
        if card.kind == CivilKind.WONDER:
            player.unfinished_wonder = instance_id
            player.unfinished_wonder_progress = 0
            player.on_wonder_taken_from_row()
        else:
            player.civil_hand.append(instance_id)
            if card.kind == CivilKind.LEADER:
                player.leader_ages_taken.add(card.age)
            elif card.kind == CivilKind.ACTION:
                player.action_cards_taken_this_turn.add(instance_id)
            elif card.kind == CivilKind.TECHNOLOGY:
                player.on_technology_taken_from_row()
        player.finish_gutenberg_action(action.use_gutenberg)

    @staticmethod
    def _payment_data(payment: TokenPayment) -> list[list[str | int]]:
        return [[technology_id, count]
                for technology_id, count in payment.final_tokens]

    @staticmethod
    def _gain_data(gain: TokenGain) -> list[list[str | int]]:
        return [[technology_id, count]
                for technology_id, count in gain.final_tokens]

    @staticmethod
    def _blue_loss_data(loss: BlueTokenLoss) -> dict:
        return {"from_bank": loss.from_bank,
                "from_technologies": [[technology_id, count]
                                      for technology_id, count in loss.from_technologies]}

    def _action_card_instance(self, player: PlayerBoard, card_id: str) -> str:
        """Prefer this turn's kidnapped copy, then an old copy to save Harvard."""
        return min(
            (key for key in player.civil_hand
             if self.cards[key].card.kind == CivilKind.ACTION
             and self.cards[key].card.id == card_id and player.can_play_action_card(key)),
            key=lambda key: (key not in player.kidnapped_cards_this_turn,
                             key in player.action_cards_taken_this_turn, key),
        )

    def _apply_civil_action(self, player_id: int, action: Action) -> None:
        player = self.players[player_id]
        kidnapped_before = player.kidnapped_cards_this_turn.copy()
        action_bonus = player.action_card_bonus
        is_action_card = isinstance(action, (PlayActionCard, PlayPopulationActionCard,
                                             PlayStoredGoodsActionCard, PlayReserveActionCard,
                                             PlayTechnologyActionCard, PlayWonderActionCard,
                                             PlayBuildActionCard, PlayUpgradeActionCard))
        uses_harvard = (is_action_card and self._action_card_instance(player, action.card_id)
                        in player.action_cards_taken_this_turn)
        row: dict = {"player_id": player_id}
        if isinstance(action, ExchangePactGoods):
            pact = self.active_pacts[action.proposer_id]
            pay_kind = (TechnologyKind.FARM if player_id == pact["a_player_id"]
                        else TechnologyKind.MINE)
            gain_kind = (TechnologyKind.MINE if pay_kind == TechnologyKind.FARM
                         else TechnologyKind.FARM)
            player.apply_payment(pay_kind, 1, player.best_payment(pay_kind, 1))
            player.apply_gain(gain_kind, 1, player.gain_plans(gain_kind, 1)[0])
            self.pact_exchanges_used.add((player_id, pact["instance_id"]))
            row.update(action="exchange_pact_goods", proposer_id=action.proposer_id)
        elif isinstance(action, ExchangeWonderTokens):
            instance_id = next(key for key in player.completed_wonders
                               if player.wonder_card_ids.get(key) == action.wonder_id)
            player.exchange_wonder_tokens(instance_id, action.tokens, action.resource_gain)
            row.update(action="exchange_wonder_tokens", wonder_id=action.wonder_id,
                       tokens=action.tokens, resource_gain=self._gain_data(action.resource_gain))
        elif isinstance(action, UseWonderAbility):
            player.use_wonder_ability(action.wonder_id)
            row.update(action="use_wonder_ability", wonder_id=action.wonder_id)
        elif isinstance(action, ChooseBoudicaReward):
            if action.reward == "science":
                player.science += 1
            else:
                kind = TechnologyKind.FARM if action.reward == "food" else TechnologyKind.MINE
                player.apply_gain(kind, 1, action.gain)
            self.boudica_pending_choice = False
            row.update(action="choose_boudica_reward", reward=action.reward)
            if action.gain is not None:
                row["gain"] = self._gain_data(action.gain)
        elif isinstance(action, DevelopTechnology):
            instance_id = next(
                key for key in player.civil_hand
                if self.cards[key].card.id == action.technology_id
            )
            technology = self._civil_technologies[action.technology_id]
            replaced_instance = player.research_technology(
                technology, instance_id, use_gutenberg=action.use_gutenberg,
                use_jobs=action.use_jobs,
                science_discount=2 * len(self._science_pact_partners(player_id)))
            self._pay_science_pact(player_id)
            player.civil_hand.remove(instance_id)
            if replaced_instance is not None:
                self.public_board.discarded_civil.append(replaced_instance)
            row.update(action="develop_technology",
                       technology_id=action.technology_id,
                       use_gutenberg=action.use_gutenberg,
                       use_jobs=action.use_jobs)
        elif isinstance(action, ChooseChurchillBenefit):
            player.choose_churchill_benefit(action.benefit)
            row.update(action="choose_churchill_benefit", benefit=action.benefit)
        elif isinstance(action, ChangeGovernment):
            instance_id = next(
                key for key in player.civil_hand
                if self.cards[key].card.id == action.technology_id
            )
            government = self._civil_technologies[action.technology_id]
            replaced_instance = player.change_government(
                government,
                revolution=action.revolution,
                source_card_instance=instance_id,
                use_jobs=action.use_jobs,
                science_discount=2 * len(self._science_pact_partners(player_id)),
            )
            self._pay_science_pact(player_id)
            player.civil_hand.remove(instance_id)
            if replaced_instance is not None:
                self.public_board.discarded_civil.append(replaced_instance)
            row.update(action="change_government",
                       technology_id=action.technology_id,
                       revolution=action.revolution,
                       use_jobs=action.use_jobs)
        elif isinstance(action, PlayLeader):
            instance_id = next(
                key for key in player.civil_hand
                if (self.cards[key].card.kind == CivilKind.LEADER
                    and self.cards[key].card.id == action.leader_id)
            )
            player.civil_hand.remove(instance_id)
            homer_wonder = next((key for key in player.completed_wonders
                                 if player.wonder_card_ids[key] == action.homer_wonder_id), None)
            replacing_nobel = player.leader_card_id == "alfred_nobel"
            if player.leader_card_id == "sun_tzu":
                self._mark_sun_tzu_legacy(player_id)
            replaced_leader = player.appoint_leader(
                instance_id, action.leader_id, homer_wonder=homer_wonder,
                blue_loss=action.blue_loss, use_hammurabi=action.use_hammurabi)
            if replacing_nobel and replaced_leader is not None:
                self.nobel_prize_established = True
            if replaced_leader is not None and homer_wonder is None:
                self.public_board.discarded_civil.append(replaced_leader)
            row.update(action="play_leader", leader_id=action.leader_id)
            if action.use_hammurabi:
                row["use_hammurabi"] = True
            if action.blue_loss is not None:
                row["blue_loss"] = self._blue_loss_data(action.blue_loss)
            if action.homer_wonder_id is not None:
                row["homer_wonder_id"] = action.homer_wonder_id
        elif isinstance(action, PlayActionCard):
            instance_id = self._action_card_instance(player, action.card_id)
            player.civil_hand.remove(instance_id)
            self.public_board.discarded_civil.append(instance_id)
            player.spend_civil_actions()
            if action.card_id == "cultural_heritage":
                player.science += 1 + action_bonus
                player.culture += 4 + action_bonus
            elif action.card_id == "cultural_heritage_i":
                player.science += 2 + action_bonus
                player.culture += 2 + action_bonus
            elif action.card_id in {"patriotism", "patriotism_i",
                                    "patriotism_ii", "patriotism_iii"}:
                player.temporary_military_resources += {
                    "patriotism": 1,
                    "patriotism_i": 2,
                    "patriotism_ii": 3,
                    "patriotism_iii": 4,
                }[action.card_id] + action_bonus
                player.temporary_military_actions += 1 + action_bonus
                player.available_military_actions += 1 + action_bonus
            elif action.card_id == "revolutionary_idea_ii":
                player.science += 4 + action_bonus
            elif action.card_id == "revolutionary_idea_iii":
                player.science += 6 + action_bonus
            elif action.card_id == "endowment_for_the_arts":
                more_culture = sum(
                    other.culture > player.culture
                    for other in self.players if other is not player
                )
                player.culture += more_culture * {2: 6, 3: 3, 4: 2}[
                    len(self.players)
                ] + action_bonus
            elif action.card_id == "wave_of_nationalism_ii":
                stronger = sum(
                    self.military_strength(other.player_id) > self.military_strength(player_id)
                    for other in self.players
                    if other is not player
                )
                player.temporary_military_resources += stronger * {
                    2: 6, 3: 3, 4: 2,
                }[len(self.players)] + action_bonus
            elif action.card_id == "military_build_up":
                stronger = sum(
                    self.military_strength(other.player_id) > self.military_strength(player_id)
                    for other in self.players if other is not player
                )
                player.temporary_military_resources += stronger * {
                    2: 8, 3: 5, 4: 3,
                }[len(self.players)] + action_bonus
            else:  # pragma: no cover - legal_actions exposes only implemented cards.
                raise IllegalAction("action card effect is not implemented")
            row.update(action="play_action_card", card_id=action.card_id)
        elif isinstance(action, PlayPopulationActionCard):
            instance_id = self._action_card_instance(player, action.card_id)
            player.increase_population_with_gain(
                action.payment,
                POPULATION_FOOD_GAINS[action.card_id] + action_bonus,
                action.food_gain,
            )
            player.civil_hand.remove(instance_id)
            self.public_board.discarded_civil.append(instance_id)
            row.update(
                action="play_population_action_card",
                card_id=action.card_id,
                food_cost=action.food_cost,
                payment=self._payment_data(action.payment),
                food_gain=self._gain_data(action.food_gain),
            )
        elif isinstance(action, PlayStoredGoodsActionCard):
            instance_id = self._action_card_instance(player, action.card_id)
            effect = STORED_GOODS_GAINS[action.card_id]
            player.gain_food_and_resources(
                effect.food + action_bonus,
                effect.resources + action_bonus,
                action.food_gain,
                action.resource_gain,
            )
            player.civil_hand.remove(instance_id)
            self.public_board.discarded_civil.append(instance_id)
            row.update(
                action="play_stored_goods_action_card",
                card_id=action.card_id,
                food_amount=effect.food + action_bonus,
                resource_amount=effect.resources + action_bonus,
                food_gain=self._gain_data(action.food_gain),
                resource_gain=self._gain_data(action.resource_gain),
            )
        elif isinstance(action, PlayReserveActionCard):
            instance_id = self._action_card_instance(player, action.card_id)
            technology_kind = (
                TechnologyKind.FARM
                if action.gain_kind == "food"
                else TechnologyKind.MINE
            )
            player.gain_food_or_resources(
                technology_kind,
                RESERVE_GAINS[action.card_id] + action_bonus,
                action.gain,
            )
            player.civil_hand.remove(instance_id)
            self.public_board.discarded_civil.append(instance_id)
            row.update(
                action="play_reserve_action_card",
                card_id=action.card_id,
                gain_kind=action.gain_kind,
                amount=action.amount,
                gain=self._gain_data(action.gain),
            )
        elif isinstance(action, PlayTechnologyActionCard):
            action_instance_id = self._action_card_instance(player, action.card_id)
            technology_instance_id = next(
                key for key in player.civil_hand
                if (self.cards[key].card.kind == CivilKind.TECHNOLOGY
                    and self.cards[key].card.id == action.technology_id)
            )
            technology = self._civil_technologies[action.technology_id]
            if technology.kind == TechnologyKind.GOVERNMENT:
                replaced_instance = player.change_government(
                    technology,
                    revolution=False,
                    source_card_instance=technology_instance_id,
                    use_jobs=action.use_jobs,
                    science_discount=2 * len(self._science_pact_partners(player_id)),
                )
            else:
                replaced_instance = player.research_technology(
                    technology,
                    technology_instance_id,
                    use_jobs=action.use_jobs,
                    science_discount=2 * len(self._science_pact_partners(player_id)),
                )
            self._pay_science_pact(player_id)
            player.science += TECHNOLOGY_SCIENCE_GAINS[action.card_id] + action_bonus
            player.civil_hand.remove(technology_instance_id)
            player.civil_hand.remove(action_instance_id)
            self.public_board.discarded_civil.append(action_instance_id)
            if replaced_instance is not None:
                self.public_board.discarded_civil.append(replaced_instance)
            row.update(
                action="play_technology_action_card",
                card_id=action.card_id,
                technology_id=action.technology_id,
                science_cost=action.science_cost,
                science_gain=action.science_gain,
                use_jobs=action.use_jobs,
            )
        elif isinstance(action, PlayWonderActionCard):
            action_instance_id = self._action_card_instance(player, action.card_id)
            wonder_instance_id = player.unfinished_wonder
            wonder = self.cards[wonder_instance_id].card
            completed = player.build_wonder(
                wonder.wonder_costs,
                1,
                action.payment,
                resource_discount=WONDER_STAGE_DISCOUNTS[action.card_id] + action_bonus,
            )
            player.civil_hand.remove(action_instance_id)
            self.public_board.discarded_civil.append(action_instance_id)
            if completed:
                self._complete_wonder(player, wonder_instance_id,
                                      action.food_gain)
            row.update(
                action="play_wonder_action_card",
                card_id=action.card_id,
                wonder_id=action.wonder_id,
                resource_cost=action.resource_cost,
                payment=self._payment_data(action.payment),
            )
            if action.food_gain is not None:
                row["food_gain"] = self._gain_data(action.food_gain)
        elif isinstance(action, PlayBuildActionCard):
            instance_id = self._action_card_instance(player, action.card_id)
            effect = DEVELOPMENT_DISCOUNTS[action.card_id]
            player.build(
                action.technology_id, action.payment,
                resource_discount=effect.resources + action_bonus,
            )
            player.civil_hand.remove(instance_id)
            self.public_board.discarded_civil.append(instance_id)
            row.update(
                action="play_build_action_card", card_id=action.card_id,
                technology_id=action.technology_id,
                resource_cost=action.resource_cost,
                payment=self._payment_data(action.payment),
            )
        elif isinstance(action, PlayUpgradeActionCard):
            instance_id = self._action_card_instance(player, action.card_id)
            effect = (DEVELOPMENT_DISCOUNTS.get(action.card_id)
                      or UPGRADE_DISCOUNTS[action.card_id])
            player.upgrade(
                action.source_id, action.target_id, action.payment,
                resource_discount=effect.resources + action_bonus,
            )
            player.civil_hand.remove(instance_id)
            self.public_board.discarded_civil.append(instance_id)
            row.update(
                action="play_upgrade_action_card", card_id=action.card_id,
                source_id=action.source_id, target_id=action.target_id,
                resource_cost=action.resource_cost,
                payment=self._payment_data(action.payment),
            )
        elif isinstance(action, BuildWonder):
            owner = (player if action.target_player_id is None
                     else self.players[action.target_player_id])
            instance_id = owner.unfinished_wonder
            wonder = self.cards[instance_id].card
            completed = player.build_wonder(
                wonder.wonder_costs, action.stages, action.payment,
                payment_kind=(TechnologyKind.FARM
                              if wonder.wonder_cost_kind == "food"
                              else TechnologyKind.MINE),
                owner=owner,
            )
            if completed:
                self._complete_wonder(owner, instance_id, action.food_gain)
            row.update(
                action="build_wonder", wonder_id=action.wonder_id,
                stages=action.stages, resource_cost=action.resource_cost,
                payment=self._payment_data(action.payment),
            )
            if action.food_gain is not None:
                row["food_gain"] = self._gain_data(action.food_gain)
            if action.target_player_id is not None:
                row["target_player_id"] = action.target_player_id
        elif isinstance(action, IncreasePopulation):
            player.increase_population(action.payment)
            row.update(action="increase_population",
                       payment=self._payment_data(action.payment))
        elif isinstance(action, Build):
            player.build(action.technology_id, action.payment,
                         use_gutenberg=action.use_gutenberg)
            row.update(action="build", technology_id=action.technology_id,
                       payment=self._payment_data(action.payment),
                       use_gutenberg=action.use_gutenberg)
        elif isinstance(action, Upgrade):
            player.upgrade(action.source_id, action.target_id, action.payment,
                           use_gutenberg=action.use_gutenberg, use_bach=action.use_bach)
            row.update(action="upgrade", source_id=action.source_id,
                       target_id=action.target_id,
                       payment=self._payment_data(action.payment),
                       use_gutenberg=action.use_gutenberg,
                       use_bach=action.use_bach)
        elif isinstance(action, Destroy):
            player.destroy(action.technology_id)
            row.update(action="destroy", technology_id=action.technology_id)
        elif isinstance(action, BuildMilitaryUnit):
            technology = player.technologies[action.technology_id].card
            discount = min(
                player.military_resource_budget,
                technology.build_cost or 0,
            )
            player.build_military_unit(
                action.technology_id, action.payment,
                resource_discount=discount,
            )
            player.spend_military_resources(discount)
            if player.temporary_military_actions:
                player.temporary_military_actions -= 1
            row.update(action="build_military_unit",
                       technology_id=action.technology_id,
                       payment=self._payment_data(action.payment))
        elif isinstance(action, RecruitWithBarbarossa):
            player.recruit_with_barbarossa(action.technology_id, action.food_payment, action.payment)
            row.update(action="recruit_with_barbarossa", technology_id=action.technology_id,
                       food_payment=self._payment_data(action.food_payment),
                       payment=self._payment_data(action.payment))
        elif isinstance(action, UpgradeMilitaryUnit):
            source = player.technologies[action.source_id].card
            target = player.technologies[action.target_id].card
            discount = min(
                player.military_resource_budget,
                (target.build_cost or 0) - (source.build_cost or 0),
            )
            player.upgrade_military_unit(
                action.source_id, action.target_id, action.payment,
                resource_discount=discount,
            )
            player.spend_military_resources(discount)
            if player.temporary_military_actions:
                player.temporary_military_actions -= 1
            row.update(action="upgrade_military_unit",
                       source_id=action.source_id,
                       target_id=action.target_id,
                       payment=self._payment_data(action.payment))
        elif isinstance(action, DisbandMilitaryUnit):
            player.disband_military_unit(action.technology_id)
            if player.temporary_military_actions:
                player.temporary_military_actions -= 1
            row.update(action="disband_military_unit",
                       technology_id=action.technology_id)
        elif isinstance(action, PlayTactic):
            player.military_hand.remove(action.instance_id)
            player.available_military_actions -= 1
            player.temporary_military_actions = max(0, player.temporary_military_actions - 1)
            self.private_tactics[player_id].append(action.instance_id)
            self.current_tactics[player_id] = action.instance_id
            self.tactic_used_this_turn[player_id] = True
            row.update(action="play_tactic", instance_id=action.instance_id)
        elif isinstance(action, CopyTactic):
            player.available_military_actions -= 2
            player.temporary_military_actions = max(0, player.temporary_military_actions - 2)
            self.current_tactics[player_id] = action.instance_id
            self.tactic_used_this_turn[player_id] = True
            row.update(action="copy_tactic", instance_id=action.instance_id)
        elif isinstance(action, EndTurn):
            row.update(action="end_turn")
            self.action_history.append(row)
            if len(player.military_hand) > player.military_hand_limit:
                self.phase = "military_discard"
            else:
                self._finish_ordinary_turn(player_id)
            return
        else:  # pragma: no cover - apply() has already rejected unknown types.
            raise IllegalAction("unsupported civil action")
        if is_action_card:
            if action_bonus:
                player.action_card_bonus_used_this_turn = True
            if uses_harvard:
                player.wonder_abilities_used_this_turn.add("harvard_college")
        played_kidnapped = kidnapped_before.difference(player.civil_hand)
        if played_kidnapped:
            player.culture += 3 * len(played_kidnapped)
            player.kidnapped_cards_this_turn.difference_update(played_kidnapped)
        self.action_history.append(row)

    def _pay_automatic(self, player: PlayerBoard, kind: TechnologyKind,
                       amount: int, *, reason: str = "other") -> int:
        """Pay as much as possible and return the unpaid amount."""
        if amount <= 0:
            return 0
        available = player.food if kind == TechnologyKind.FARM else player.ore
        if available >= amount:
            payment = player.best_payment(kind, amount)
            if payment is None:
                # Exact payment failures only arise with later high-value
                # technologies and a completely constrained blue bank.
                raise RuntimeError("automatic payment needs overpayment support")
            player.apply_payment(kind, amount, payment)
            return 0
        player.lose_all(kind)
        return amount - available

    def civil_hand_colors(self, player_id: int) -> set[str]:
        return {civil_card_color(self.cards[key].card)
                for key in self.players[player_id].civil_hand}

    def _event_choice_actions(self, player_id: int) -> tuple[SubmitEventChoice, ...]:
        assert self.pending_event_choices is not None
        pending = self.pending_event_choices
        event_card = self._event_card(pending["instance_id"])
        event_id = event_card.id
        if event_card.age == 1:
            return self._age_i_event_choice_actions(player_id, event_id)
        if event_card.age == 2:
            return self._age_ii_event_choice_actions(player_id, event_id)
        effect_ids = (
            [self._event_card(key).id for key in pending["candidates"]]
            if event_id == "development_of_planning" else [event_id]
        )
        return tuple(
            action
            for effect_id in effect_ids
            for action in self._age_a_effect_choices(player_id, effect_id)
        )

    def _age_a_effect_choices(self, player_id: int,
                              effect_id: str) -> tuple[SubmitEventChoice, ...]:
        player = self.players[player_id]
        simple = {
            "development_of_agriculture", "development_of_science",
            "development_of_crafts", "development_of_settlement",
            "development_of_politics", "development_of_trade_routes",
        }
        if effect_id in simple:
            return (SubmitEventChoice(effect_id, "apply"),)
        if effect_id == "development_of_markets":
            return (SubmitEventChoice(effect_id, "food"),
                    SubmitEventChoice(effect_id, "resources"))
        if effect_id in {"development_of_warfare", "development_of_religion"}:
            choices = [SubmitEventChoice(effect_id, "pass")]
            technology_id = ("warriors" if effect_id == "development_of_warfare"
                             else "religion")
            if player.worker_pool > 0:
                trial = deepcopy(player)
                zero_payment = player.payment_plans(TechnologyKind.MINE, 0)[0]
                try:
                    if technology_id == "warriors":
                        trial.build_military_unit(
                            technology_id, zero_payment,
                            resource_discount=trial.technologies[technology_id].card.build_cost,
                            spend_military_action=False,
                        )
                    else:
                        trial.build(
                            technology_id, zero_payment,
                            resource_discount=trial.effective_build_cost(
                                trial.technologies[technology_id].card),
                            spend_civil_action=False,
                        )
                except BoardRuleError:
                    pass
                else:
                    choices.append(SubmitEventChoice(effect_id, "build"))
            return tuple(choices)
        if effect_id != "development_of_civilization":
            return ()
        choices = [SubmitEventChoice(effect_id, "pass")]
        if player.population_cost is not None:
            cost = max(0, player.population_cost - 1)
            for payment in player.payment_plans(TechnologyKind.FARM, cost):
                trial = deepcopy(player)
                try:
                    trial.increase_population(
                        payment, food_discount=1, spend_civil_action=False)
                except BoardRuleError:
                    continue
                choices.append(SubmitEventChoice(
                    effect_id, "increase_population", payment=payment))
        if player.worker_pool > 0:
            for state in sorted(player.technologies.values(),
                                key=lambda item: item.card.id):
                if state.card.kind not in CIVIL_WORKER_TECHNOLOGY_KINDS:
                    continue
                if state.card.build_cost is None:
                    continue
                cost = player.construction_resource_cost(
                    max(0, player.effective_build_cost(state.card) - 1),
                    state.card.kind,
                )
                for payment in player.payment_plans(TechnologyKind.MINE, cost):
                    trial = deepcopy(player)
                    try:
                        trial.build(state.card.id, payment, resource_discount=1,
                                    spend_civil_action=False)
                    except BoardRuleError:
                        continue
                    choices.append(SubmitEventChoice(
                        effect_id, "build", state.card.id, payment))
        for instance_id in sorted(player.civil_hand):
            card = self.cards[instance_id].card
            if card.kind != CivilKind.TECHNOLOGY:
                continue
            technology = self._civil_technologies.get(card.id)
            if technology is None or not self._science_pact_ready(player_id):
                continue
            for use_jobs in (False, True):
                for choice_kind in (
                    ("develop_technology", "declare_revolution")
                    if technology.kind == TechnologyKind.GOVERNMENT
                    else ("develop_technology",)
                ):
                    trial = deepcopy(player)
                    try:
                        if technology.kind == TechnologyKind.GOVERNMENT:
                            trial.change_government(
                                technology,
                                revolution=choice_kind == "declare_revolution",
                                source_card_instance=instance_id,
                                use_jobs=use_jobs,
                                science_discount=1 + 2 * len(self._science_pact_partners(player_id)),
                                spend_civil_action=False,
                            )
                        else:
                            trial.research_technology(
                                technology, instance_id, use_jobs=use_jobs,
                                science_discount=1 + 2 * len(self._science_pact_partners(player_id)),
                                spend_civil_action=False,
                            )
                    except BoardRuleError:
                        continue
                    choice = SubmitEventChoice(
                        effect_id, choice_kind, technology.id,
                        use_jobs=use_jobs,
                    )
                    if choice not in choices:
                        choices.append(choice)
        return tuple(choices)

    def _apply_age_a_effect(self, player_id: int, effect_id: str) -> None:
        player = self.players[player_id]
        if effect_id == "development_of_science":
            player.science += 2
        elif effect_id == "development_of_agriculture":
            self._gain_event_goods(player, TechnologyKind.FARM, 2)
        elif effect_id == "development_of_crafts":
            self._gain_event_goods(player, TechnologyKind.MINE, 2)
        elif effect_id == "development_of_settlement":
            if player.yellow_bank:
                player.receive_worker_from_yellow_bank()
        elif effect_id == "development_of_politics":
            self._draw_military_cards(player_id, 3)
        elif effect_id == "development_of_trade_routes":
            player.science += 1
            self._gain_event_goods(player, TechnologyKind.FARM, 1)
            self._gain_event_goods(player, TechnologyKind.MINE, 1)

    def _apply_event_choice(self, player_id: int, action: SubmitEventChoice) -> None:
        player = self.players[player_id]
        effect_id = action.effect_id
        if action.choice == "apply":
            self._apply_age_a_effect(player_id, effect_id)
        elif effect_id == "development_of_markets":
            kind = (TechnologyKind.FARM if action.choice == "food"
                    else TechnologyKind.MINE)
            self._gain_event_goods(player, kind, 2)
        elif action.choice == "pass":
            return
        elif effect_id == "development_of_warfare":
            zero_payment = player.payment_plans(TechnologyKind.MINE, 0)[0]
            player.build_military_unit(
                "warriors", zero_payment,
                resource_discount=player.technologies["warriors"].card.build_cost,
                spend_military_action=False,
            )
        elif effect_id == "development_of_religion":
            zero_payment = player.payment_plans(TechnologyKind.MINE, 0)[0]
            player.build(
                "religion", zero_payment,
                resource_discount=player.effective_build_cost(
                    player.technologies["religion"].card),
                spend_civil_action=False,
            )
        elif effect_id == "development_of_civilization":
            if action.choice == "increase_population":
                player.increase_population(
                    action.payment, food_discount=1, spend_civil_action=False)
            elif action.choice == "build":
                player.build(
                    action.technology_id, action.payment, resource_discount=1,
                    spend_civil_action=False,
                )
            elif action.choice in {"develop_technology", "declare_revolution"}:
                instance_id = next(
                    key for key in player.civil_hand
                    if self.cards[key].card.id == action.technology_id
                )
                technology = self._civil_technologies[action.technology_id]
                pact_discount = 2 * len(self._science_pact_partners(player_id))
                own_cost = (technology.revolution_cost
                            if action.choice == "declare_revolution"
                            else player.effective_research_cost(technology))
                if (not self._science_pact_ready(player_id)
                        or player.science < max(0, own_cost - 1 - pact_discount)):
                    return  # Earlier simultaneous choices exhausted available science.
                if technology.kind == TechnologyKind.GOVERNMENT:
                    replaced = player.change_government(
                        technology,
                        revolution=action.choice == "declare_revolution",
                        source_card_instance=instance_id,
                        use_jobs=action.use_jobs,
                        science_discount=1 + pact_discount,
                        spend_civil_action=False,
                    )
                else:
                    replaced = player.research_technology(
                        technology, instance_id, use_jobs=action.use_jobs,
                        science_discount=1 + pact_discount,
                        spend_civil_action=False,
                    )
                player.civil_hand.remove(instance_id)
                self._pay_science_pact(player_id)
                if replaced is not None:
                    self.public_board.discarded_civil.append(replaced)

    def _resolve_event_choices(self) -> None:
        assert self.pending_event_choices is not None
        pending = self.pending_event_choices
        ordered = [
            ((pending["revealer_id"] + offset) % len(self.players),
             pending["choices"][(pending["revealer_id"] + offset) % len(self.players)])
            for offset in range(len(self.players))
            if (pending["revealer_id"] + offset) % len(self.players)
            in pending.get("participants", range(len(self.players)))
        ]
        event_card = self._event_card(pending["instance_id"])
        event_id = event_card.id
        if event_card.age == 1:
            for player_id, choice in ordered:
                self._apply_age_i_event_choice(player_id, choice)
            if event_id == "border_conflict":
                strongest = pending["strongest_player_id"]
                self._gain_event_goods(self.players[strongest], TechnologyKind.MINE, 3)
        elif event_card.age == 2:
            for player_id, choice in ordered:
                self._apply_age_ii_event_choice(player_id, choice)
            if "population_losses" in pending:
                for player_id, _ in ordered:
                    pending["population_losses"][player_id] -= 1
        else:
            for player_id, choice in ordered:
                self._apply_event_choice(player_id, choice)
        self.last_event_choice_result = {
            "instance_id": pending["instance_id"],
            "revealer_id": pending["revealer_id"],
            "choices": [
                {"player_id": player_id,
                 **({"type": "submit_event_choice", "effect_id": event_id,
                     "choice": "discard_military"}
                    if event_id == "politics_of_strength"
                    else action_to_data(choice)),
                 "effect_name_zh": self._military_faces.get(
                     (event_card.age, choice.effect_id), {}).get("name_zh")}
                for player_id, choice in ordered
            ],
        }
        self.pending_event_choices = None
        if event_card.age == 2 and "population_losses" in pending:
            self._begin_age_ii_population_losses(
                pending["instance_id"], pending["revealer_id"],
                pending["population_losses"])
        if event_card.age == 2 and "discard_remaining" in pending:
            remaining = pending["discard_remaining"] - len(ordered)
            weakest = pending["participants"][0]
            if remaining > 0 and self.players[weakest].military_hand:
                self._begin_age_ii_event_choices(
                    pending["instance_id"], pending["revealer_id"],
                    (weakest,), discard_remaining=remaining)
        if event_card.age == 2 and "terrorism_targets" in pending:
            self._begin_age_ii_terrorism_choices(
                pending["instance_id"], pending["revealer_id"],
                pending["participants"][0],
                pending["terrorism_targets"][1:])
        if event_card.age == 2 and "agreement_remaining" in pending:
            actor = pending["participants"][0]
            if ordered[0][1].choice == "take_card":
                self._begin_age_ii_event_choices(
                    pending["instance_id"], pending["revealer_id"],
                    (actor,),
                    agreement_remaining=pending["agreement_remaining"],
                    agreement_taken=True)
                if len(self._age_ii_event_choice_actions(
                        actor, event_id)) > 1:
                    return
                self.pending_event_choices = None
            if pending["agreement_taken"]:
                self._replenish_row_after_event()

    def _isabella_colony_costs(self, player_id: int) -> tuple[int, ...]:
        player = self.players[player_id]
        if player.leader_card_id != "isabella_of_castile":
            return (0,)
        return (0, *(cost for cost in (1, 3, 6)
                     if player.payment_plans(TechnologyKind.MINE, cost)))

    def _colony_force(self, player_id: int, units: tuple[tuple[str, int], ...],
                      bonus_cards: tuple[str, ...], isabella_ore: int = 0,
                      cook_cards: tuple[str, ...] = ()) -> int:
        """Strength sent overseas; standing leader/wonder bonuses never enter it."""
        player = self.players[player_id]
        levels: dict[str, list[int]] = {}
        strength = player.colonization_bonus
        for technology_id, count in units:
            state = player.technologies[technology_id]
            strength += count * state.card.strength
            levels.setdefault(state.card.kind.value, []).extend([state.card.age] * count)
        current = self.current_tactics[player_id]
        if current is not None:
            tactic = self.military_draw_cards[current]
            strength += tactical_result(
                tactic.id, tactic.age, levels,
                genghis_infantry=player.leader_card_id == "genghis_khan",
                dietrich_double_unit=player.leader_card_id == "marlene_dietrich",
            )[0]
        strength += sum(BONUS_FACES[self.military_draw_cards[key].age][2]
                        for key in bonus_cards)
        strength += len(cook_cards)
        strength += {0: 0, 1: 1, 3: 2, 6: 3}[isabella_ore]
        return strength

    def _colony_units(self, player_id: int) -> tuple[tuple[str, int], ...]:
        return tuple((key, state.workers) for key, state in self.players[player_id].technologies.items()
                     if state.card.kind in MILITARY_UNIT_TECHNOLOGY_KINDS and state.workers)

    def _colony_bonus_cards(self, player_id: int) -> tuple[str, ...]:
        return tuple(key for key in self.players[player_id].military_hand
                     if self.military_draw_cards[key].kind == MilitaryKind.BONUS)

    def _colony_cook_cards(self, player_id: int) -> tuple[str, ...]:
        player = self.players[player_id]
        if player.leader is None or player.leader_card_id != "james_cook":
            return ()
        return tuple(key for key in player.military_hand
                     if self.military_draw_cards[key].kind != MilitaryKind.BONUS)

    def _maximum_colony_bid(self, player_id: int) -> int:
        units = self._colony_units(player_id)
        return (self._colony_force(player_id, units, self._colony_bonus_cards(player_id),
                                   self._isabella_colony_costs(player_id)[-1],
                                   self._colony_cook_cards(player_id)[:2])
                if units else 0)

    def _colonization_actions(self, player_id: int) -> tuple[Action, ...]:
        pending = self.pending_colonization
        assert pending is not None
        if pending["stage"] == "bid":
            maximum = self._maximum_colony_bid(player_id)
            return (PassColony(), *(BidColony(amount) for amount in
                                    range(pending["bid"] + 1, maximum + 1)))
        if pending["stage"] != "send":
            return ()
        required = pending["bid"]
        available_units = self._colony_units(player_id)
        cards = self._colony_bonus_cards(player_id)
        cook_cards = self._colony_cook_cards(player_id)
        ore_costs = self._isabella_colony_costs(player_id)
        actions: list[Action] = []
        for counts in product(*(range(count + 1) for _, count in available_units)):
            if not any(counts):
                continue
            units = tuple((key, count) for (key, _), count in zip(available_units, counts)
                          if count)
            for card_count in range(len(cards) + 1):
                for selected in combinations(cards, card_count):
                    for cook_count in range(min(2, len(cook_cards)) + 1):
                        for hidden in combinations(cook_cards, cook_count):
                            for ore_cost in ore_costs:
                                if self._colony_force(player_id, units, selected, ore_cost, hidden) < required:
                                    continue
                                # Do not spend ore if this exact army already suffices for less.
                                if any(self._colony_force(player_id, units, selected, cheaper, hidden) >= required
                                       for cheaper in ore_costs if cheaper < ore_cost):
                                    continue
                                # An unnecessary casualty/card can never improve a bid.
                                if any(sum(count for _, count in units) > 1 and
                                       self._colony_force(player_id,
                                                          tuple((key, count - (key == removed))
                                                                for key, count in units
                                                                if count - (key == removed)),
                                                          selected, ore_cost, hidden) >= required
                                       for removed, _ in units):
                                    continue
                                if any(self._colony_force(player_id, units,
                                                          selected[:index] + selected[index + 1:],
                                                          ore_cost, hidden) >= required
                                       for index in range(len(selected))):
                                    continue
                                if hidden and self._colony_force(player_id, units, selected,
                                                                 ore_cost, hidden[:-1]) >= required:
                                    continue
                                actions.append(SendColonists(units, selected, ore_cost, hidden))
        return tuple(actions)

    def _next_colonization_bidder(self) -> None:
        pending = self.pending_colonization
        assert pending is not None
        eligible = [seat for seat in pending["active"] if seat != pending["winner_id"]]
        if not eligible:
            if pending["winner_id"] is None:
                self.last_colonization_result = {"instance_id": pending["instance_id"],
                                                 "winner_id": None, "bid": 0}
                self.pending_colonization = None
                self.current_player = pending["revealer_id"]
                self._start_action_phase()
            else:
                pending["stage"] = "send"
                self.current_player = pending["winner_id"]
                self.phase = "colonization_send"
            return
        start = pending["current_id"]
        self.current_player = min(eligible, key=lambda seat: (seat - start - 1) % len(self.players))
        pending["current_id"] = self.current_player
        self.phase = "colonization_bid"

    def _gain_colony(self, player_id: int) -> None:
        pending = self.pending_colonization
        assert pending is not None
        player = self.players[player_id]
        instance_id = pending["instance_id"]
        if not pending.get("from_hand"):
            self.public_board.past_events.remove(instance_id)
        effects = COLONY_EFFECTS[self.military_draw_cards[instance_id].id]
        civil_before, military_before = player.base_civil_actions, player.base_military_actions
        player.colonies.append(instance_id)
        player.yellow_bank += effects.get("yellow_tokens", 0)
        player.available_civil_actions += player.base_civil_actions - civil_before
        player.available_military_actions += player.base_military_actions - military_before
        blue = effects.get("blue_tokens", 0)
        pending["stage"] = "reward"
        if blue >= 0:
            player.blue_bank += blue
        elif player.blue_bank >= -blue:
            player.apply_blue_token_loss(-blue, BlueTokenLoss(-blue))
        else:
            self.pending_blue_token_returns.append({
                "player_id": player_id, "amount": -blue, "reason": "colony"})
            self.phase = "colonization_reward"
            self._enter_blue_token_return()
            return
        self._finish_colony_reward()

    def _finish_colony_reward(self, chosen: str | None = None) -> None:
        pending = self.pending_colonization
        assert pending is not None
        winner_id = pending["winner_id"]
        player = self.players[winner_id]
        card_id = self.military_draw_cards[pending["instance_id"]].id
        if card_id == "autonomous_territory" and chosen is None:
            self.current_player = winner_id
            self.phase = "colonization_reward"
            return
        rewards = TERRITORY_REWARDS[card_id]["center"]
        if chosen is not None:
            rewards = tuple((kind, amount) for kind, amount in rewards if kind == chosen)
        for kind, amount in rewards:
            if kind == "science":
                player.science += amount
            elif kind == "culture":
                player.culture += amount
            elif kind == "ore":
                self._gain_event_goods(player, TechnologyKind.MINE, amount)
            elif kind == "food":
                self._gain_event_goods(player, TechnologyKind.FARM, amount)
            elif kind == "population":
                for _ in range(min(amount, player.yellow_bank)):
                    player.receive_worker_from_yellow_bank()
            elif kind == "military_cards":
                self._draw_military_cards(winner_id, amount)
        self.last_colonization_result = {
            "instance_id": pending["instance_id"], "winner_id": winner_id,
            "bid": pending["bid"], "force": pending["force"],
            "units": [list(unit) for unit in pending["units"]],
            "bonus_cards": list(pending["bonus_cards"]),
            "cook_card_count": pending.get("cook_card_count", 0),
            "isabella_ore": pending.get("isabella_ore", 0),
            "columbus": pending.get("from_hand", False) and pending.get("source") != "suez",
            "suez": pending.get("source") == "suez",
        }
        self.pending_colonization = None
        self.current_player = pending["revealer_id"]
        if pending.get("source") == "suez":
            self.phase = "civil_action"
        else:
            self._start_action_phase()

    def _remove_colony(self, player_id: int, instance_id: str) -> None:
        """Remove only continuing effects; the original colonization reward stays."""
        player = self.players[player_id]
        effects = COLONY_EFFECTS[self.military_draw_cards[instance_id].id]
        player.colonies.remove(instance_id)
        player.yellow_bank -= min(player.yellow_bank, effects.get("yellow_tokens", 0))
        blue = effects.get("blue_tokens", 0)
        if blue < 0:
            player.blue_bank -= blue
        elif blue > 0:
            player.blue_bank += blue
        player.available_civil_actions = min(player.available_civil_actions,
                                             player.base_civil_actions)
        player.available_military_actions = min(player.available_military_actions,
                                                player.base_military_actions
                                                + player.temporary_military_actions)

    def _transfer_colony(self, source_id: int, target_id: int,
                         instance_id: str) -> None:
        self._remove_colony(source_id, instance_id)
        player = self.players[target_id]
        effects = COLONY_EFFECTS[self.military_draw_cards[instance_id].id]
        player.colonies.append(instance_id)
        player.yellow_bank += effects.get("yellow_tokens", 0)
        player.available_civil_actions += effects.get("civil_actions", 0)
        player.available_military_actions += effects.get("military_actions", 0)
        blue = effects.get("blue_tokens", 0)
        if blue >= 0:
            player.blue_bank += blue
        elif player.blue_bank >= -blue:
            player.apply_blue_token_loss(-blue, BlueTokenLoss(-blue))
        else:
            self.pending_blue_token_returns.append({
                "player_id": target_id, "amount": -blue,
                "reason": "stolen_colony"})

    def _resolve_revealed_event(self, instance_id: str, revealer_id: int) -> None:
        """Resolve implemented event effects or collect sealed Age A choices."""
        card = self._event_card(instance_id)
        if card.kind not in (MilitaryKind.EVENT, MilitaryKind.TERRITORY):
            for player in self.players:
                player.science += 1
            return
        if card.kind == MilitaryKind.TERRITORY:
            self.pending_colonization = {
                "instance_id": instance_id, "revealer_id": revealer_id,
                "stage": "bid", "bid": 0, "winner_id": None,
                "active": list(range(len(self.players))), "current_id": revealer_id,
            }
            self.phase = "colonization_bid"
            self.current_player = revealer_id
            return
        if card.age == 1:
            self._resolve_age_i_event(card.id, revealer_id, instance_id)
            return
        if card.age == 2:
            self._resolve_age_ii_event(card.id, revealer_id, instance_id)
            return
        if card.age == 3:
            self._resolve_age_iii_event(card.id, revealer_id)
            return
        if card.age != 0:
            return
        card_id = card.id
        choice_events = {
            "development_of_warfare", "development_of_religion",
            "development_of_civilization", "development_of_markets",
            "development_of_planning",
        }
        if card_id in choice_events:
            self.pending_event_choices = {
                "instance_id": instance_id,
                "revealer_id": revealer_id,
                "choices": {},
                "candidates": (
                    list(self.public_board.unused_age_a_events[:3])
                    if card_id == "development_of_planning" else []
                ),
            }
            self.phase = "event_choice"
            return
        for offset in range(len(self.players)):
            player_id = (revealer_id + offset) % len(self.players)
            self._apply_age_a_effect(player_id, card_id)

    def _event_population_loss(self, player_id: int,
                               technology_id: str | None = None) -> None:
        """Return one population to the yellow bank, choosing a worker if needed."""
        player = self.players[player_id]
        if player.worker_pool:
            player.worker_pool -= 1
        elif technology_id is not None:
            state = player.technologies[technology_id]
            assert state.workers > 0
            state.workers -= 1
        else:
            return
        player.yellow_bank += 1

    def _begin_age_i_event_choices(self, instance_id: str, revealer_id: int,
                                   participants: tuple[int, ...], *,
                                   strongest_player_id: int | None = None) -> None:
        self.pending_event_choices = {
            "instance_id": instance_id, "revealer_id": revealer_id,
            "choices": {}, "candidates": [],
            "participants": participants,
            "strongest_player_id": strongest_player_id,
        }
        self.phase = "event_choice"

    @staticmethod
    def _event_loss_payment(player: PlayerBoard, kind: TechnologyKind,
                            amount: int) -> tuple[int, TokenPayment] | None:
        """Find an exact loss, or the least legal overpayment with an empty bank."""
        available = player.food if kind == TechnologyKind.FARM else player.ore
        stored_tokens = sum(
            state.blue_tokens for state in player.technologies.values()
            if state.card.kind == kind
        )

        def actual_loss(plan: TokenPayment) -> int:
            value_key = "food" if kind == TechnologyKind.FARM else "ore"
            remaining = sum(
                count * getattr(player.technologies[technology_id].card, value_key)
                for technology_id, count in plan.final_tokens
            )
            return available - remaining

        for requested in range(amount, available + 1):
            plan = player.best_payment(kind, requested)
            if plan is None:
                continue
            paid = actual_loss(plan)
            if (paid == amount
                    or player.blue_bank + stored_tokens
                    - sum(count for _, count in plan.final_tokens) == 0):
                return paid, plan
        return None

    def _age_i_event_choice_actions(self, player_id: int,
                                    event_id: str) -> tuple[SubmitEventChoice, ...]:
        player = self.players[player_id]
        if event_id == "foray":
            return tuple(SubmitEventChoice(event_id, "gain_goods", food_amount=food,
                                             resource_amount=3 - food)
                         for food in range(4))
        if event_id == "raiders":
            maximum = min(2, player.food + player.ore)
            for total in range(maximum, -1, -1):
                choices = []
                for food in range(total + 1):
                    trial = deepcopy(player)
                    food_payment = self._event_loss_payment(
                        trial, TechnologyKind.FARM, food)
                    if food_payment is None:
                        continue
                    trial.apply_payment(TechnologyKind.FARM, *food_payment)
                    if self._event_loss_payment(
                            trial, TechnologyKind.MINE, total - food) is not None:
                        choices.append(SubmitEventChoice(
                            event_id, "lose_goods", food_amount=food,
                            resource_amount=total - food))
                if choices:
                    return tuple(choices)
        if event_id in {"barbarians", "reign_of_terror", "pestilence", "border_conflict"}:
            kinds = None
            if event_id == "border_conflict":
                kinds = {TechnologyKind.FARM, TechnologyKind.MINE} | URBAN_BUILDING_KINDS
            return tuple(
                SubmitEventChoice(event_id,
                                  "destroy" if event_id in {"pestilence", "border_conflict"}
                                  else "lose_population",
                                  technology_id=state.card.id)
                for state in sorted(player.technologies.values(),
                                    key=lambda state: state.card.id)
                if state.workers > 0
                and (kinds is None or state.card.kind in kinds)
            )
        raise AssertionError(f"unknown Age I event choice: {event_id}")

    def _age_ii_event_choice_actions(self, player_id: int,
                                     event_id: str) -> tuple[SubmitEventChoice, ...]:
        if event_id == "independence_declaration":
            return tuple(SubmitEventChoice(event_id, "lose_colony", instance_id=key)
                         for key in self.players[player_id].colonies)
        if event_id in {"emigration", "refugees"}:
            player = self.players[player_id]
            return tuple(
                SubmitEventChoice(event_id, "lose_population",
                                  technology_id=state.card.id)
                for state in sorted(player.technologies.values(),
                                    key=lambda state: state.card.id)
                if state.workers > 0
            )
        if event_id in {"crime_wave", "civil_unrest"}:
            player = self.players[player_id]
            return tuple(
                SubmitEventChoice(event_id, "lose_blue",
                                  technology_id=state.card.id)
                for state in sorted(player.technologies.values(),
                                    key=lambda state: state.card.id)
                if state.card.kind in {TechnologyKind.FARM, TechnologyKind.MINE}
                and state.blue_tokens > 0
            )
        if event_id == "international_negotiations":
            pending = self.pending_event_choices
            assert pending is not None
            weakest = self.players[pending["weakest_player_id"]]
            actions = []
            if weakest.food >= 3 and self._event_loss_payment(
                    weakest, TechnologyKind.FARM, 3) is not None:
                actions.append(SubmitEventChoice(event_id, "steal_food"))
            if weakest.ore >= 3 and self._event_loss_payment(
                    weakest, TechnologyKind.MINE, 3) is not None:
                actions.append(SubmitEventChoice(event_id, "steal_ore"))
            if weakest.science >= 3:
                actions.append(SubmitEventChoice(event_id, "steal_science"))
            return tuple(actions)
        if event_id == "iconoclasm":
            player = self.players[player_id]
            amount = player._leader_bonus("blue_tokens")
            plans = player.blue_token_loss_plans(amount)
            return tuple(SubmitEventChoice(
                event_id, "retire_leader", blue_loss=plan if amount else None)
                for plan in plans)
        if event_id == "ravages_of_time":
            player = self.players[player_id]
            return tuple(
                SubmitEventChoice(event_id, "ruin_wonder", instance_id=key,
                                  blue_loss=plan if blue_amount else None)
                for key in player.completed_wonders
                if key not in player.destroyed_wonders
                and key in self.cards and self.cards[key].card.age <= 1
                for blue_amount in (
                    player.completed_wonder_effects(key).get("blue_tokens", 0),)
                for plan in player.blue_token_loss_plans(blue_amount)
            )
        if event_id == "politics_of_strength":
            return tuple(SubmitEventChoice(
                event_id, "discard_military", instance_id=key)
                for key in self.players[player_id].military_hand)
        if event_id == "terrorism":
            pending = self.pending_event_choices
            assert pending is not None
            target_id = pending["terrorism_targets"][0]
            return tuple(SubmitEventChoice(
                event_id, "destroy_urban", technology_id=state.card.id,
                target_player_id=target_id)
                for state in sorted(self.players[target_id].technologies.values(),
                                    key=lambda state: state.card.id)
                if state.card.kind in URBAN_BUILDING_KINDS
                and state.workers > 0)
        if event_id == "freedom_of_movement":
            player = self.players[player_id]
            worker_kinds = (CIVIL_WORKER_TECHNOLOGY_KINDS
                            | MILITARY_UNIT_TECHNOLOGY_KINDS)
            actions = [SubmitEventChoice(event_id, "pass")]
            for source in player.technologies.values():
                if source.card.kind not in worker_kinds or source.workers < 1:
                    continue
                for target in player.technologies.values():
                    if (target.card.id == source.card.id
                            or target.card.kind not in worker_kinds):
                        continue
                    if target.card.kind in URBAN_BUILDING_KINDS:
                        limit = player.urban_building_limit
                        count = sum(
                            state.workers for state in player.technologies.values()
                            if state.card.kind == target.card.kind)
                        if (limit is not None and count >= limit
                                and source.card.kind != target.card.kind):
                            continue
                    difference = max(
                        0, target.card.build_cost - source.card.build_cost)
                    actions.extend(SubmitEventChoice(
                        event_id, "move_worker", technology_id=target.card.id,
                        source_technology_id=source.card.id, payment=payment)
                        for payment in player.payment_plans(
                            TechnologyKind.MINE, difference))
            return tuple(actions)
        if event_id == "international_agreement":
            pending = self.pending_event_choices
            assert pending is not None
            return (SubmitEventChoice(event_id, "pass"),
                    *self._international_agreement_take_actions(
                        player_id, pending["agreement_remaining"]))
        raise AssertionError(f"unknown Age II event choice: {event_id}")

    def _apply_age_ii_event_choice(self, player_id: int,
                                   action: SubmitEventChoice) -> None:
        if action.effect_id == "independence_declaration":
            self._remove_colony(player_id, action.instance_id)
            self.discarded_military.append(action.instance_id)
            return
        if action.effect_id in {"emigration", "refugees"}:
            self._event_population_loss(player_id, action.technology_id)
            return
        if action.effect_id in {"crime_wave", "civil_unrest"}:
            self.players[player_id].apply_blue_token_loss(
                1, BlueTokenLoss(0, ((action.technology_id, 1),)))
            return
        if action.effect_id == "international_negotiations":
            pending = self.pending_event_choices
            assert pending is not None
            strongest = self.players[pending["strongest_player_id"]]
            weakest = self.players[pending["weakest_player_id"]]
            if action.choice == "steal_science":
                weakest.science -= 3
                strongest.science += 3
            else:
                kind = (TechnologyKind.FARM if action.choice == "steal_food"
                        else TechnologyKind.MINE)
                payment = self._event_loss_payment(weakest, kind, 3)
                assert payment is not None
                weakest.apply_payment(kind, *payment)
                self._gain_event_goods(strongest, kind, 3)
            return
        if action.effect_id == "iconoclasm":
            player = self.players[player_id]
            if player.leader_card_id == "sun_tzu":
                self._mark_sun_tzu_legacy(player_id)
            removed = player.lose_leader(blue_loss=action.blue_loss)
            if removed is not None:
                self.public_board.discarded_civil.append(removed)
            return
        if action.effect_id == "ravages_of_time":
            self.players[player_id].destroy_completed_wonder(
                action.instance_id, blue_loss=action.blue_loss)
            return
        if action.effect_id == "politics_of_strength":
            self.players[player_id].military_hand.remove(action.instance_id)
            self.discarded_military.append(action.instance_id)
            self.hidden_military_discards.add(action.instance_id)
            return
        if action.effect_id == "terrorism":
            target = self.players[action.target_player_id]
            target.technologies[action.technology_id].workers -= 1
            target.worker_pool += 1
            return
        if action.effect_id == "freedom_of_movement":
            if action.choice == "pass":
                return
            player = self.players[player_id]
            source = player.technologies[action.source_technology_id]
            target = player.technologies[action.technology_id]
            difference = max(0, target.card.build_cost - source.card.build_cost)
            player.apply_payment(TechnologyKind.MINE, difference,
                                 action.payment)
            source.workers -= 1
            target.workers += 1
            return
        if action.effect_id == "international_agreement":
            if action.choice == "take_card":
                pending = self.pending_event_choices
                assert pending is not None
                pending["agreement_remaining"] -= self._take_card_cost(
                    player_id, action.slot)
                pending["agreement_taken"] = True
                self.skip_next_political_action.add(player_id)
                self._apply_take_card(
                    player_id, TakeCard(action.slot),
                    spend_civil_action=False)
            return
        raise AssertionError(f"unknown Age II event choice: {action.effect_id}")

    def _apply_age_i_event_choice(self, player_id: int,
                                  action: SubmitEventChoice) -> None:
        player = self.players[player_id]
        if action.choice == "gain_goods":
            assert action.food_amount is not None
            self._gain_event_goods(player, TechnologyKind.FARM, action.food_amount)
            self._gain_event_goods(player, TechnologyKind.MINE, action.resource_amount)
        elif action.choice == "lose_goods":
            assert action.food_amount is not None
            # The submitted split is one of the engine-enumerated payments.
            food = action.food_amount
            ore = action.resource_amount
            player.apply_payment(
                TechnologyKind.FARM,
                *self._event_loss_payment(player, TechnologyKind.FARM, food),
            )
            player.apply_payment(
                TechnologyKind.MINE,
                *self._event_loss_payment(player, TechnologyKind.MINE, ore),
            )
        elif action.choice == "lose_population":
            self._event_population_loss(player_id, action.technology_id)
        elif action.choice == "destroy":
            state = player.technologies[action.technology_id]
            state.workers -= 1
            if action.effect_id == "pestilence":
                player.yellow_bank += 1
            else:
                player.worker_pool += 1
        else:
            raise AssertionError(f"unknown Age I event choice: {action.choice}")

    def _resolve_age_i_event(self, card_id: str, revealer_id: int,
                                    instance_id: str) -> None:
        if card_id == "scientific_breakthrough":
            gains = [
                self._production_strength_values(player)["science_production"]
                for player in self.players
            ]
            for player, gain in zip(self.players, gains):
                player.science += gain
        elif card_id == "cultural_influence":
            gains = [
                self._production_strength_values(player)["culture_production"]
                for player in self.players
            ]
            for player, gain in zip(self.players, gains):
                player.culture += gain
        elif card_id == "new_deposits":
            for player_id in range(len(self.players)):
                self._produce_stored_goods(player_id, TechnologyKind.MINE)
        elif card_id == "good_harvest":
            for player_id in range(len(self.players)):
                self._produce_stored_goods(player_id, TechnologyKind.FARM)
        elif card_id == "dark_ages":
            for player in self.players:
                surplus = max(0, player.science - 4)
                player.science -= (surplus + 1) // 2
        elif card_id == "rats":
            for player in self.players:
                player.lose_all(TechnologyKind.FARM)
        elif card_id == "crusades":
            strongest = self.event_strength_ranking(revealer_id)[0]
            weakest = self.event_strength_ranking(
                revealer_id, weakest_context=True
            )[-1]
            self.players[strongest].culture += 4
            self.players[weakest].culture = max(
                0, self.players[weakest].culture - 4
            )
        elif card_id in {"barbarians", "reign_of_terror"}:
            weakest_rank = self.event_strength_ranking(
                revealer_id, weakest_context=True)
            weakest = weakest_rank[-1]
            if card_id == "barbarians":
                culture_leader = min(
                    range(len(self.players)),
                    key=lambda i: (-self.players[i].culture,
                                   (i - revealer_id) % len(self.players)),
                )
                weak_count = 1 if len(self.players) == 2 else 2
                if culture_leader not in weakest_rank[-weak_count:]:
                    return
                weakest = culture_leader
            player = self.players[weakest]
            if player.worker_pool:
                self._event_population_loss(weakest)
            elif any(state.workers for state in player.technologies.values()):
                self._begin_age_i_event_choices(
                    instance_id, revealer_id, (weakest,))
        elif card_id == "pestilence":
            pending = []
            for player_id, player in enumerate(self.players):
                if player.worker_pool:
                    self._event_population_loss(player_id)
                    continue
                eligible = any(state.workers > 0
                               for state in player.technologies.values())
                if eligible:
                    pending.append(player_id)
            if pending:
                self._begin_age_i_event_choices(
                    instance_id, revealer_id, tuple(pending))
        elif card_id == "immigration":
            highest = max(player.base_happiness for player in self.players)
            for player in self.players:
                if player.base_happiness == highest and player.yellow_bank:
                    player.receive_worker_from_yellow_bank()
        elif card_id == "rebellion":
            for player in self.players:
                loss = min(player.available_civil_actions,
                           2 * player.discontent_workers)
                player.available_civil_actions -= loss
        elif card_id == "knowledge_of_the_ancients":
            for player in self.players:
                for instance_id in player.completed_wonders:
                    card = self.cards.get(instance_id)
                    age = card.card.age if card is not None else 1
                    player.science += 2 if age == 0 else 1
                if player.unfinished_wonder is not None:
                    card = self.cards.get(player.unfinished_wonder)
                    age = card.card.age if card is not None else 1
                    self._gain_event_goods(player, TechnologyKind.MINE,
                                           2 if age == 0 else 1)
        elif card_id == "uncertain_borders":
            strongest = self.event_strength_ranking(revealer_id)[0]
            weakest = self.event_strength_ranking(
                revealer_id, weakest_context=True)[-1]
            if self.players[weakest].yellow_bank:
                self.players[weakest].yellow_bank -= 1
                self.players[strongest].yellow_bank += 1
        elif card_id in {"foray", "raiders"}:
            count = 1 if len(self.players) == 2 else 2
            ranking = self.event_strength_ranking(
                revealer_id, weakest_context=card_id == "raiders")
            participants = (ranking[:count] if card_id == "foray"
                            else ranking[-count:])
            self._begin_age_i_event_choices(
                instance_id, revealer_id, tuple(participants))
        elif card_id == "border_conflict":
            strongest = self.event_strength_ranking(revealer_id)[0]
            weakest = self.event_strength_ranking(
                revealer_id, weakest_context=True)[-1]
            player = self.players[weakest]
            eligible = any(
                state.workers > 0 and state.card.kind in (
                    {TechnologyKind.FARM, TechnologyKind.MINE}
                    | URBAN_BUILDING_KINDS)
                for state in player.technologies.values()
            )
            if eligible:
                self._begin_age_i_event_choices(
                    instance_id, revealer_id, (weakest,),
                    strongest_player_id=strongest)
            else:
                self._gain_event_goods(self.players[strongest],
                                       TechnologyKind.MINE, 3)
        elif card_id == "call_to_arms":
            ranking = self.event_strength_ranking(
                revealer_id, weakest_context=True)
            count = 1 if len(self.players) == 2 else 2
            targets = ranking[-count:]
            losses = {
                player_id: min(self.players[player_id].available_civil_actions,
                               1 + int(player_id == ranking[-1]))
                for player_id in targets
            }
            for player_id, lost in losses.items():
                self.players[player_id].available_civil_actions -= lost
            for offset in range(len(self.players)):
                player_id = (revealer_id + offset) % len(self.players)
                if player_id in losses:
                    self._draw_military_cards(player_id, losses[player_id])

    def _resolve_age_ii_event(self, card_id: str, revealer_id: int,
                              instance_id: str) -> None:
        if card_id == "popularization_of_science":
            gains = [self._production_strength_values(player)["science_production"]
                     for player in self.players]
            for player, gain in zip(self.players, gains):
                player.culture += gain
        elif card_id == "national_pride":
            leader_id = min(range(len(self.players)), key=lambda player_id: (
                -self.players[player_id].culture,
                (player_id - revealer_id) % len(self.players),
            ))
            self.players[leader_id].culture += 5
        elif card_id == "cold_war":
            count = 1 if len(self.players) == 2 else 2
            for player_id in self.event_strength_ranking(revealer_id)[:count]:
                self.players[player_id].science += 6
        elif card_id == "prosperity":
            for player in self.players:
                self._gain_event_goods(player, TechnologyKind.FARM,
                                       min(8, player.base_happiness))
        elif card_id == "arms_industry":
            kinds = (TechnologyKind.INFANTRY, TechnologyKind.CAVALRY,
                     TechnologyKind.ARTILLERY)
            levels = [
                {kind: max((state.card.age for state in player.technologies.values()
                            if state.card.kind == kind), default=0)
                 for kind in kinds}
                for player in self.players
            ]
            for kind in kinds:
                best = max(player_levels[kind] for player_levels in levels)
                for player, player_levels in zip(self.players, levels):
                    if player_levels[kind] == best:
                        self._gain_event_goods(player, TechnologyKind.MINE, 2)
        elif card_id == "emigration":
            losses = {
                player_id: (player.discontent_workers + 1) // 2
                for player_id, player in enumerate(self.players)
            }
            self._begin_age_ii_population_losses(
                instance_id, revealer_id, losses)
        elif card_id == "refugees":
            strongest = self.event_strength_ranking(revealer_id)[0]
            weakest = self.event_strength_ranking(
                revealer_id, weakest_context=True)[-1]
            winner = self.players[strongest]
            loser = self.players[weakest]
            winner.culture += 3
            if winner.yellow_bank:
                winner.receive_worker_from_yellow_bank()
            loser.culture = max(0, loser.culture - 3)
            self._begin_age_ii_population_losses(
                instance_id, revealer_id, {weakest: 1})
        elif card_id == "crime_wave":
            ranking = self.event_strength_ranking(
                revealer_id, weakest_context=True)
            count = 1 if len(self.players) == 2 else 2
            targets = ranking[-count:]
            for player_id in targets:
                player = self.players[player_id]
                player.culture = max(0, player.culture - 3)
            self._begin_age_ii_blue_losses(instance_id, revealer_id, targets)
        elif card_id == "civil_unrest":
            discontent = [player.discontent_workers for player in self.players]
            if max(discontent) > 0:
                for player, count in zip(self.players, discontent):
                    player.culture = max(0, player.culture - 4 * count)
                target = min(range(len(self.players)), key=lambda player_id: (
                    -discontent[player_id],
                    (player_id - revealer_id) % len(self.players),
                ))
                self._begin_age_ii_blue_losses(
                    instance_id, revealer_id, (target,))
        elif card_id == "international_negotiations":
            strongest = self.event_strength_ranking(revealer_id)[0]
            weakest = self.event_strength_ranking(
                revealer_id, weakest_context=True)[-1]
            self.pending_event_choices = {
                "instance_id": instance_id, "revealer_id": revealer_id,
                "choices": {}, "candidates": [],
                "participants": (revealer_id,),
                "strongest_player_id": strongest,
                "weakest_player_id": weakest,
            }
            if self._age_ii_event_choice_actions(
                    revealer_id, card_id):
                self.phase = "event_choice"
            else:
                self.pending_event_choices = None
        elif card_id == "economic_progress":
            for player_id, player in enumerate(self.players):
                corruption_shortfall = self._pay_automatic(
                    player, TechnologyKind.MINE, player.corruption,
                    reason="corruption")
                if corruption_shortfall:
                    self._pay_automatic(
                        player, TechnologyKind.FARM, corruption_shortfall,
                        reason="corruption")
                self._produce_stored_goods(player_id, TechnologyKind.MINE)
                consumption_shortfall = self._pay_automatic(
                    player, TechnologyKind.FARM, player.food_consumption,
                    reason="food_consumption")
                if consumption_shortfall:
                    player.culture = max(
                        0, player.culture - 4 * consumption_shortfall)
                self._produce_stored_goods(player_id, TechnologyKind.FARM)
        elif card_id == "iconoclasm":
            participants = []
            for player_id, player in enumerate(self.players):
                if (player.leader is None
                        or self.cards[player.leader].card.age >= self.current_age):
                    continue
                amount = player._leader_bonus("blue_tokens")
                if player.blue_bank >= amount:
                    if player.leader_card_id == "sun_tzu":
                        self._mark_sun_tzu_legacy(player_id)
                    removed = player.lose_leader()
                    if removed is not None:
                        self.public_board.discarded_civil.append(removed)
                else:
                    participants.append(player_id)
            if participants:
                self._begin_age_ii_event_choices(
                    instance_id, revealer_id, tuple(participants))
        elif card_id == "ravages_of_time":
            participants = tuple(
                player_id for player_id, player in enumerate(self.players)
                if any(key not in player.destroyed_wonders
                       and key in self.cards and self.cards[key].card.age <= 1
                       for key in player.completed_wonders)
            )
            if participants:
                self._begin_age_ii_event_choices(
                    instance_id, revealer_id, participants)
        elif card_id == "independence_declaration":
            weakest = self.event_strength_ranking(
                revealer_id, weakest_context=True)[-1]
            if self.players[weakest].colonies:
                self._begin_age_ii_event_choices(
                    instance_id, revealer_id, (weakest,))
        elif card_id == "politics_of_strength":
            strongest = self.event_strength_ranking(revealer_id)[0]
            weakest = self.event_strength_ranking(
                revealer_id, weakest_context=True)[-1]
            if self.current_age == 4:
                self.players[strongest].culture += 5
                self.players[weakest].culture = max(
                    0, self.players[weakest].culture - 3)
            else:
                self._draw_military_cards(strongest, 5)
                if self.players[weakest].military_hand:
                    self._begin_age_ii_event_choices(
                        instance_id, revealer_id, (weakest,),
                        discard_remaining=min(
                            3, len(self.players[weakest].military_hand)))
        elif card_id == "terrorism":
            attacker = min(range(len(self.players)), key=lambda player_id: (
                self.players[player_id].culture,
                (player_id - revealer_id) % len(self.players),
            ))
            targets = tuple(
                (attacker + offset) % len(self.players)
                for offset in range(1, len(self.players))
            )
            self._begin_age_ii_terrorism_choices(
                instance_id, revealer_id, attacker, targets)
        elif card_id == "freedom_of_movement":
            self._begin_age_ii_event_choices(
                instance_id, revealer_id,
                tuple(range(len(self.players))))
        elif card_id == "international_agreement":
            strongest = self.event_strength_ranking(revealer_id)[0]
            self._begin_age_ii_event_choices(
                instance_id, revealer_id, (strongest,),
                agreement_remaining=5, agreement_taken=False)
            if len(self._age_ii_event_choice_actions(
                    strongest, card_id)) == 1:
                self.pending_event_choices = None

    def _international_agreement_take_actions(
            self, player_id: int, remaining: int) -> tuple[SubmitEventChoice, ...]:
        player = self.players[player_id]
        actions = []
        for slot, instance_id in enumerate(self.public_board.civil_row):
            if instance_id is None or self._take_card_cost(player_id, slot) > remaining:
                continue
            card = self.cards[instance_id].card
            if card.kind == CivilKind.WONDER:
                if player.unfinished_wonder is not None:
                    continue
            else:
                if len(player.civil_hand) >= player.civil_hand_limit:
                    continue
                if card.kind == CivilKind.LEADER and card.age in player.leader_ages_taken:
                    continue
                if card.kind == CivilKind.TECHNOLOGY:
                    held = {self.cards[key].card.id for key in player.civil_hand}
                    if (card.id in held or card.id in player.technologies
                            or card.id == player.government.id):
                        continue
            actions.append(SubmitEventChoice(
                "international_agreement", "take_card", slot=slot))
        return tuple(actions)

    def _replenish_row_after_event(self) -> None:
        compact = [key for key in self.public_board.civil_row if key is not None]
        self._fill_row_across_ages(compact)
        self.public_board.civil_row = compact + [None] * (13 - len(compact))

    def _begin_age_ii_population_losses(self, instance_id: str,
                                        revealer_id: int,
                                        losses: dict[int, int]) -> None:
        remaining = {}
        for player_id, count in losses.items():
            player = self.players[player_id]
            while count > 0 and player.worker_pool > 0:
                self._event_population_loss(player_id)
                count -= 1
            if count > 0 and any(state.workers > 0
                                 for state in player.technologies.values()):
                remaining[player_id] = count
        if remaining:
            self.pending_event_choices = {
                "instance_id": instance_id, "revealer_id": revealer_id,
                "choices": {}, "candidates": [],
                "participants": tuple(remaining),
                "population_losses": remaining,
            }
            self.phase = "event_choice"

    def _begin_age_ii_blue_losses(self, instance_id: str,
                                  revealer_id: int,
                                  targets: tuple[int, ...]) -> None:
        pending = []
        for player_id in targets:
            player = self.players[player_id]
            if player.blue_bank > 0:
                player.apply_blue_token_loss(1, BlueTokenLoss(1))
            elif player.blue_token_loss_plans(1):
                pending.append(player_id)
        if pending:
            self.pending_event_choices = {
                "instance_id": instance_id, "revealer_id": revealer_id,
                "choices": {}, "candidates": [],
                "participants": tuple(pending),
            }
            self.phase = "event_choice"

    def _begin_age_ii_event_choices(self, instance_id: str,
                                    revealer_id: int,
                                    participants: tuple[int, ...],
                                    **details: object) -> None:
        self.pending_event_choices = {
            "instance_id": instance_id, "revealer_id": revealer_id,
            "choices": {}, "candidates": [], "participants": participants,
            **details,
        }
        self.phase = "event_choice"

    def _begin_age_ii_terrorism_choices(self, instance_id: str,
                                        revealer_id: int, attacker_id: int,
                                        targets: tuple[int, ...]) -> None:
        eligible = tuple(
            target_id for target_id in targets
            if any(state.card.kind in URBAN_BUILDING_KINDS and state.workers > 0
                   for state in self.players[target_id].technologies.values())
        )
        if eligible:
            self._begin_age_ii_event_choices(
                instance_id, revealer_id, (attacker_id,),
                terrorism_targets=eligible)

    def _resolve_age_iii_event(self, card_id: str, revealer_id: int) -> None:
        """Score one revealed final event from a snapshot of all civilizations."""
        def ranked(attribute: str) -> list[int]:
            values = [self._production_strength_values(player)[attribute]
                      for player in self.players]
            order = sorted(range(len(self.players)), key=lambda player_id: (
                -values[player_id],
                (player_id - revealer_id) % len(self.players),
            ))
            points = {2: (10, 0), 3: (14, 7, 0),
                      4: (15, 10, 5, 0)}[len(self.players)]
            return [points[order.index(player_id)]
                    for player_id in range(len(self.players))]

        scores = []
        for player_id, player in enumerate(self.players):
            states = tuple(player.technologies.values())
            military_units = sum(
                state.workers for state in states
                if state.card.kind in MILITARY_UNIT_TECHNOLOGY_KINDS)
            urban_workers = sum(
                state.workers for state in states
                if state.card.kind in URBAN_BUILDING_KINDS)
            farm_mine_workers = sum(
                state.workers for state in states
                if state.card.kind in {TechnologyKind.FARM, TechnologyKind.MINE})
            production = self._production_strength_values(player)
            score = 0
            if card_id == "impact_of_population":
                population = player.worker_pool + sum(state.workers for state in states)
                score = 2 * max(0, population - player.discontent_workers - 10)
            elif card_id == "impact_of_wonders":
                score = sum((5, 4, 3, 2)[self.cards[key].card.age]
                            for key in player.completed_wonders if key in self.cards)
            elif card_id == "impact_of_competition":
                score = sum(state.workers * state.card.age for state in states
                            if state.card.kind in MILITARY_UNIT_TECHNOLOGY_KINDS
                            or state.card.kind == TechnologyKind.ARENA)
            elif card_id == "impact_of_agriculture":
                food = production["food_production"]
                score = food + 4 * int(food > player.food_consumption)
            elif card_id == "impact_of_progress":
                score = 2 * (player.government.age + sum(
                    state.card.age for state in states
                    if state.card.kind in SPECIAL_TECHNOLOGY_KINDS))
            elif card_id == "impact_of_industry":
                score = sum(state.workers * state.card.ore for state in states
                            if state.card.kind == TechnologyKind.MINE)
            elif card_id == "impact_of_technology":
                score = 4 * (int(player.government.age == 3) + sum(
                    state.card.age == 3 for state in states))
            elif card_id == "impact_of_happiness":
                score = 2 * player.base_happiness - 2 * player.discontent_workers
            elif card_id == "impact_of_architecture":
                score = sum(state.workers * state.card.age for state in states
                            if state.card.kind in URBAN_BUILDING_KINDS)
            elif card_id == "impact_of_government":
                score = 2 * player.base_civil_actions + player.base_military_actions
            elif card_id == "impact_of_variety":
                kinds = {state.card.kind for state in states
                         if ((state.card.kind in MILITARY_UNIT_TECHNOLOGY_KINDS
                              or state.card.kind in URBAN_BUILDING_KINDS)
                             and state.workers > 0)
                         or state.card.kind in SPECIAL_TECHNOLOGY_KINDS}
                score = 2 * len(kinds)
            elif card_id == "impact_of_balance":
                score = 2 * min(production[attribute] for attribute in (
                    "food_production", "ore_production", "science_production",
                    "culture_production"))
            elif card_id == "impact_of_harmony":
                score = 4 * min(farm_mine_workers, urban_workers,
                                military_units)
            scores.append(score)

        if card_id == "impact_of_science":
            scores = ranked("science_production")
        elif card_id == "impact_of_strength":
            order = self.military_strength_ranking(current_player=revealer_id)
            points = {2: (10, 0), 3: (14, 7, 0),
                      4: (15, 10, 5, 0)}[len(self.players)]
            scores = [points[order.index(player_id)]
                      for player_id in range(len(self.players))]
        elif card_id == "impact_of_culture":
            scores = ranked("culture_production")
        elif card_id == "impact_of_colonies":
            scores = [3 * len(player.colonies) for player in self.players]
        for player, score in zip(self.players, scores):
            player.culture = max(0, player.culture + score)

    @staticmethod
    def _gain_event_goods(player: PlayerBoard, kind: TechnologyKind, amount: int) -> None:
        """Choose a best-value layout that leaves most tokens in the blue bank."""
        plans = player.gain_plans(kind, amount)
        initial = {
            state.card.id: state.blue_tokens
            for state in player.technologies.values()
            if state.card.kind == kind
        }
        def layout_priority(plan):
            final = dict(plan.final_tokens)
            # Keep the blue bank as full as possible. For equally efficient
            # layouts, add boxes to the least-loaded technology first.
            added_levels = sum(
                initial[tech_id] * (count - initial[tech_id])
                + (count - initial[tech_id]) * (count - initial[tech_id] - 1) // 2
                for tech_id, count in final.items()
            )
            return (sum(final.values()), added_levels, plan.final_tokens)
        gain = min(plans, key=layout_priority)
        player.apply_gain(kind, amount, gain)

    def _draw_military_cards(self, player_id: int, count: int) -> None:
        """Draw from the current age, refilling only that age if necessary."""
        if self.current_age not in self.military_decks:
            return
        deck = self.military_decks[self.current_age]
        for _ in range(count):
            if not deck and not self._refill_military_deck(self.current_age):
                break
            self.players[player_id].military_hand.append(deck.pop(0))

    def _refill_military_deck(self, age: int) -> bool:
        eligible = [key for key in self.discarded_military
                    if self.military_draw_cards[key].age == age]
        if not eligible:
            return False
        refill_key = f"military_refill_{self._military_refill_index}"
        order = self._forced_military_refills.get(refill_key)
        if order is None:
            order = list(eligible)
            Random(self._military_refill_seed + self._military_refill_index).shuffle(order)
        elif Counter(order) != Counter(eligible):
            raise ValueError("recorded military refill does not match discarded cards")
        self.discarded_military = [key for key in self.discarded_military
                                   if self.military_draw_cards[key].age != age]
        self.hidden_military_discards.difference_update(order)
        self.military_decks[age].extend(order)
        self.random_results[refill_key] = list(order)
        self._military_refill_index += 1
        return True

    def _produce_stored_goods(self, player_id: int,
                              kind: TechnologyKind) -> None:
        """Run the same farm/mine production during a turn or an event."""
        player = self.players[player_id]
        player.produce_blue_tokens(kind)
        hand_colors = len(self.civil_hand_colors(player_id))
        if kind == TechnologyKind.FARM:
            bonus = (player.leader_hand_production(hand_colors, "food")
                     + self._pact_modifiers(player_id)["food"])
        elif kind == TechnologyKind.MINE:
            bonus = (player.government.ore_production
                     + player.leader_ore_production
                     + player.leader_hand_production(hand_colors, "ore")
                     + player.wonder_age_production(self.current_age, "ore")
                     + len(player.colonies) * player._completed_wonder_bonus("ore_per_colony")
                     + self._pact_modifiers(player_id)["ore"])
        else:
            raise ValueError("production requires farm or mine technologies")
        if bonus > 0:
            player.apply_gain(kind, bonus, player.gain_plans(kind, bonus)[0])
        elif bonus < 0:
            self._pay_automatic(player, kind, -bonus,
                                reason="production_adjustment")

    def _gain_science_production(self, player: PlayerBoard, amount: int) -> None:
        player.science += amount

    def _finish_ordinary_turn(self, player_id: int) -> None:
        player = self.players[player_id]
        if not player.faces_uprising:
            self._gain_science_production(
                player,
                player.base_science_production
                + player.wonder_age_production(self.current_age, "science_production"),
            )
            player.culture += self._production_strength_values(player)["culture_production"]

            corruption_shortfall = self._pay_automatic(
                player, TechnologyKind.MINE, player.corruption,
                reason="corruption",
            )
            if corruption_shortfall:
                self._pay_automatic(
                    player, TechnologyKind.FARM, corruption_shortfall,
                    reason="corruption",
                )

            self._produce_stored_goods(player_id, TechnologyKind.FARM)
            consumption_shortfall = self._pay_automatic(
                player, TechnologyKind.FARM, player.food_consumption,
                reason="food_consumption",
            )
            if consumption_shortfall:
                player.culture = max(
                    0, player.culture - 4 * consumption_shortfall,
                )
            self._produce_stored_goods(player_id, TechnologyKind.MINE)

        # Draw after the mandatory pre-production discard and before action reset.
        # Temporary red actions count toward the draw, but not the hand limit.
        self._draw_military_cards(
            player_id, min(3, max(0, player.available_military_actions)),
        )
        if player.leader_card_id == "sun_tzu":
            self._draw_military_cards(player_id, 2)
        player.on_turn_end(among_strongest=self.is_among_strongest_civilizations(player_id))
        if self.nobel_prize_established and player.technologies_developed_this_turn >= 2:
            player.culture += 4
        if player.leader_card_id == "saladin":
            self.phase = "saladin_choice"
            return
        self._complete_ordinary_turn(player_id)

    def _complete_ordinary_turn(self, player_id: int) -> None:
        player = self.players[player_id]
        player.action_cards_taken_this_turn.clear()
        player.kidnapped_cards_this_turn.clear()
        player.action_card_bonus_used_this_turn = False
        player.wonder_abilities_used_this_turn.clear()
        player.leader_replaced_this_turn = False
        player.technologies_developed_this_turn = 0
        player.temporary_military_resources = 0
        player.temporary_military_science = 0
        player.leader_military_resources = 0
        player.leader_construction_resources = 0
        player.temporary_military_actions = 0
        player.assisted_red_cross_this_turn = False
        player.available_civil_actions = player.base_civil_actions
        player.available_military_actions = player.base_military_actions
        if self.final_turns_remaining is not None:
            self.final_turns_remaining -= 1
            if self.final_turns_remaining == 0:
                for ending_player in self.players:
                    ending_player.score_active_leader_at_game_end()
                self._resolve_final_events()
                self.phase = "game_over"
                return
        self.current_player = (self.current_player + 1) % len(self.players)
        self.turn_owner_id = self.current_player
        self._replenish_for_ordinary_turn()

    def _resolve_final_events(self) -> None:
        """Reveal unturned final events after every player has finished."""
        for pile in (self.public_board.current_events,
                     self.public_board.future_events):
            for instance_id in tuple(pile):
                card = self._event_card(instance_id)
                if (card.age != 3
                        and not (card.age == 2
                                 and card.id == "politics_of_strength")):
                    continue
                pile.remove(instance_id)
                self.public_board.past_events.append(instance_id)
                self.latest_revealed_event_id = instance_id
                before = [player.culture for player in self.players]
                self._resolve_revealed_event(instance_id, self.starting_player)
                self.final_event_results.append({
                    "instance_id": instance_id,
                    "culture_changes": [player.culture - value
                                        for player, value in zip(self.players, before)],
                })

    def final_standings(self) -> list[dict]:
        """Final culture ranking; equal scores share a place and victory."""
        if self.phase != "game_over":
            return []
        scores = [player.culture for player in self.players]
        return [
            {"player_id": player_id, "culture": scores[player_id],
             "rank": 1 + sum(score > scores[player_id] for score in scores)}
            for player_id in sorted(range(len(scores)),
                                    key=lambda seat: (-scores[seat], seat))
        ]
    def _replenish_for_ordinary_turn(self) -> None:
        """Update the row at the beginning of the next ordinary turn."""
        remove_slots = {2: 3, 3: 2, 4: 1}[len(self.players)]
        for slot in range(remove_slots):
            instance_id = self.public_board.civil_row[slot]
            if instance_id is not None:
                self.public_board.discarded_civil.append(instance_id)
        compact = [key for key in self.public_board.civil_row[remove_slots:]
                   if key is not None]
        self._fill_row_across_ages(compact)
        self.public_board.civil_row = compact + [None] * (13 - len(compact))
        if self.phase != "game_over":
            if self.pending_blue_token_returns:
                self._enter_blue_token_return(start_turn_after=True)
            else:
                self._start_player_turn()

    def _standing_tactical_result(self, player_id: int) -> tuple[int, int]:
        """Tactical strength and formed armies with leader substitutions."""
        player = self.players[player_id]
        current = self.current_tactics[player_id]
        if current is None:
            return 0, 0
        card = self.military_draw_cards[current]
        levels: dict[str, list[int]] = {}
        for state in player.technologies.values():
            if state.card.kind in MILITARY_UNIT_TECHNOLOGY_KINDS and state.workers:
                levels.setdefault(state.card.kind.value, []).extend(
                    [state.card.age] * state.workers)
        farms = (sum(state.workers for state in player.technologies.values()
                     if state.card.kind == TechnologyKind.FARM)
                 if player.leader_card_id == "jan_zizka" else 0)
        return tactical_result(card.id, card.age, levels, farms,
                               player.leader_card_id == "genghis_khan",
                               player.leader_card_id == "marlene_dietrich")

    def military_strength(self, player_id: int) -> int:
        """Standing strength including the optimal printed tactic bonus."""
        player = self.players[player_id]
        current = self.current_tactics[player_id]
        if current is None:
            return player.base_strength
        tactic_bonus, _ = self._standing_tactical_result(player_id)
        legacy = int(current in self.sun_tzu_legacy_tactics)
        return player.base_strength + tactic_bonus + legacy

    def _himeji_unit_choices(self, player_id: int) -> tuple[str, ...]:
        player = self.players[player_id]
        if not any(player.wonder_card_ids.get(key) == "himeji_castle"
                   and key not in player.destroyed_wonders
                   for key in player.completed_wonders):
            return ()
        return tuple(sorted(
            state.card.id for state in player.technologies.values()
            if state.card.kind in MILITARY_UNIT_TECHNOLOGY_KINDS
            and state.workers > 0
        ))

    def _himeji_unit_strength(self, player_id: int, technology_id: str) -> int:
        return self.players[player_id].technologies[technology_id].card.strength

    def _sacrifice_himeji_unit(self, player_id: int, technology_id: str) -> None:
        player = self.players[player_id]
        player.technologies[technology_id].workers -= 1
        player.yellow_bank += 1

    def military_strength_ranking(self, current_player: int | None = None) -> tuple[int, ...]:
        """Strongest first; tied players favor the active player then seat order."""
        active = self.current_player if current_player is None else current_player
        if type(active) is not int or not 0 <= active < len(self.players):
            raise ValueError("invalid current player for strength ranking")
        return tuple(sorted(range(len(self.players)), key=lambda i: (
            -self.military_strength(i), (i - active) % len(self.players),
        )))

    def event_strength_ranking(self, revealer_id: int, *,
                               weakest_context: bool = False) -> tuple[int, ...]:
        """Event ranking; Nostradamus has +3 only when finding the weakest."""
        if type(revealer_id) is not int or not 0 <= revealer_id < len(self.players):
            raise ValueError("invalid event revealer")
        return tuple(sorted(range(len(self.players)), key=lambda i: (
            -(self.military_strength(i)
              + (3 if weakest_context
                 and self.players[i].leader_card_id == "nostradamus" else 0)),
            (i - revealer_id) % len(self.players),
        )))

    def is_among_weakest_civilizations(self, player_id: int) -> bool:
        count = 1 if len(self.players) == 2 else 2
        return player_id in self.military_strength_ranking()[-count:]

    def is_among_strongest_civilizations(self, player_id: int) -> bool:
        """Two strongest (one in 2p), with the evaluated player winning ties."""
        count = 1 if len(self.players) == 2 else 2
        return player_id in self.military_strength_ranking(current_player=player_id)[:count]

    def _mark_sun_tzu_legacy(self, player_id: int) -> None:
        current = self.current_tactics[player_id]
        if current is not None:
            self.sun_tzu_legacy_tactics.add(current)

    def _publish_private_tactics(self, player_id: int) -> None:
        if self.players[player_id].leader_card_id != "sun_tzu":
            self.common_tactics.extend(self.private_tactics[player_id])
            self.private_tactics[player_id].clear()

    def _start_player_turn(self) -> None:
        if self.olympics_active_player_id == self.current_player:
            self.olympics_active_player_id = None
        self.political_actions_used = 0
        self.joan_peek_available = False
        self.pact_exchanges_used = {key for key in self.pact_exchanges_used
                                    if key[0] != self.current_player}
        self.players[self.current_player].start_leader_turn()
        self.last_war_result = None
        self._resolve_pending_war()
        if self.pending_himeji_war is not None:
            return
        self._continue_player_turn_after_war()

    def _continue_player_turn_after_war(self) -> None:
        self._publish_private_tactics(self.current_player)
        self.tactic_used_this_turn[self.current_player] = False
        self.action_phase_started = False
        self.boudica_pending_choice = False
        if self.pending_technology_war is not None:
            self.phase = "technology_war"
            self.current_player = self.pending_technology_war["winner_id"]
            return
        self._start_pre_political_phase()

    def _resolve_pending_war(self, himeji_choices: dict[int, str | None] | None = None) -> None:
        """Resolve the returning attacker's war after row and age updates."""
        war = self.pending_wars.get(self.current_player)
        if war is None:
            return
        if himeji_choices is None:
            participants = tuple(
                player_id for player_id in (war["attacker_id"], war["defender_id"])
                if self._himeji_unit_choices(player_id))
            if participants:
                self.pending_himeji_war = {
                    "turn_player_id": war["attacker_id"],
                    "instance_id": war["instance_id"],
                    "attacker_id": war["attacker_id"],
                    "defender_id": war["defender_id"],
                    "participants": participants,
                    "choices": {},
                }
                self.phase = "war_himeji"
                self.current_player = participants[0]
                return
        self.pending_wars.pop(war["attacker_id"])
        chosen = himeji_choices or {}
        attacker_unit = chosen.get(war["attacker_id"])
        defender_unit = chosen.get(war["defender_id"])
        attacker_strength = (self.military_strength(war["attacker_id"])
                             + self._open_borders_attack_bonus(
                                 war["attacker_id"], war["defender_id"])
                             + (self._himeji_unit_strength(war["attacker_id"], attacker_unit)
                                if attacker_unit else 0))
        defender_strength = self.military_strength(war["defender_id"])
        if defender_unit:
            defender_strength += self._himeji_unit_strength(
                war["defender_id"], defender_unit) + 3
        if attacker_unit:
            self.players[war["attacker_id"]].culture += 3
        winner_id = (war["attacker_id"] if attacker_strength > defender_strength
                     else war["defender_id"] if defender_strength > attacker_strength
                     else None)
        self.last_war_result = {
            **war, "attacker_strength": attacker_strength,
            "defender_strength": defender_strength,
            "winner_id": winner_id,
            "loser_id": (None if winner_id is None else
                         war["defender_id"] if winner_id == war["attacker_id"]
                         else war["attacker_id"]),
            "strength_difference": abs(attacker_strength - defender_strength),
            "himeji_attacker_unit_id": attacker_unit,
            "himeji_defender_unit_id": defender_unit,
        }
        if (winner_id is not None
                and self.military_draw_cards[war["instance_id"]].id == "war_over_culture"):
            amount = self._transfer_points(
                self.last_war_result["loser_id"], winner_id, "culture",
                5 + self.last_war_result["strength_difference"],
            )
            self.last_war_result.update(
                transfer_kind="culture", transfer_amount=amount,
            )
        if (winner_id is not None
                and self.military_draw_cards[war["instance_id"]].id == "war_over_territory"):
            loser = self.players[self.last_war_result["loser_id"]]
            amount = min(loser.yellow_bank,
                         1 + self.last_war_result["strength_difference"] // 5)
            loser.yellow_bank -= amount
            self.players[winner_id].yellow_bank += amount
            self.last_war_result["yellow_tokens_transferred"] = amount
        if (winner_id is not None
                and self.military_draw_cards[war["instance_id"]].id == "war_over_technology"):
            pending = {
                "turn_player_id": war["attacker_id"],
                "winner_id": winner_id,
                "loser_id": self.last_war_result["loser_id"],
                "science_limit": self.last_war_result["strength_difference"],
                "stage": "winner_choice",
            }
            self.pending_technology_war = pending
            if len(self._technology_war_actions(winner_id)) == 1:
                self._finish_technology_war(pending)
                self.pending_technology_war = None
        if self.military_draw_cards[war["instance_id"]].id == "hybrid_war":
            if winner_id is not None:
                amount = self._transfer_points(
                    self.last_war_result["loser_id"], winner_id, "culture",
                    self.last_war_result["strength_difference"],
                )
                self.last_war_result.update(
                    transfer_kind="culture", transfer_amount=amount,
                )
            self.players[war["attacker_id"]].hybrid_war_happiness_penalty -= 2
            self.players[war["defender_id"]].hybrid_war_happiness_penalty -= 2
        self.discarded_military.append(war["instance_id"])
        if attacker_unit:
            self._sacrifice_himeji_unit(war["attacker_id"], attacker_unit)
        if defender_unit:
            self._sacrifice_himeji_unit(war["defender_id"], defender_unit)

    def _technology_war_actions(self, player_id: int) -> tuple[SubmitTechnologyWar, ...]:
        pending = self.pending_technology_war
        assert pending is not None
        loser = self.players[pending["loser_id"]]
        if pending["stage"] == "return_blue":
            amount = sum(loser.technologies[key].card.blue_token_bonus
                         for key in pending["technology_ids"])
            return tuple(SubmitTechnologyWar(
                pending["technology_ids"], plan)
                for plan in loser.blue_token_loss_plans(amount))
        candidates = sorted(
            (state.card for state in loser.technologies.values()
             if state.card.kind in SPECIAL_TECHNOLOGY_KINDS
             and state.card.research_cost is not None
             and state.card.research_cost <= pending["science_limit"]),
            key=lambda card: card.id,
        )
        return (SubmitTechnologyWar(),) + tuple(
            SubmitTechnologyWar(tuple(card.id for card in selection))
            for count in range(1, len(candidates) + 1)
            for selection in combinations(candidates, count)
            if sum(card.research_cost for card in selection)
            <= pending["science_limit"]
            and loser.blue_token_loss_plans(
                sum(card.blue_token_bonus for card in selection))
        )

    def _finish_technology_war(
        self, pending: dict, blue_loss: BlueTokenLoss | None = None,
    ) -> None:
        loser = self.players[pending["loser_id"]]
        winner = self.players[pending["winner_id"]]
        technology_ids = pending.get("technology_ids", ())
        blue_amount = sum(loser.technologies[key].card.blue_token_bonus
                          for key in technology_ids)
        if blue_amount:
            loser.apply_blue_token_loss(
                blue_amount, blue_loss or BlueTokenLoss(blue_amount))
        stolen_cost = 0
        stolen_ids = []
        stolen_names = []
        destroyed_ids = []
        destroyed_names = []
        for key in technology_ids:
            state = loser.technologies.pop(key)
            stolen_cost += state.card.research_cost
            existing = next((old for old in winner.technologies.values()
                             if old.card.kind == state.card.kind), None)
            if existing is not None and existing.card.age >= state.card.age:
                if state.source_card_instance is not None:
                    self.public_board.discarded_civil.append(state.source_card_instance)
                destroyed_ids.append(key)
                destroyed_names.append(state.card.name_zh)
                continue
            stolen_ids.append(key)
            stolen_names.append(state.card.name_zh)
            old_civil = winner.base_civil_actions
            old_military = winner.base_military_actions
            if existing is not None:
                del winner.technologies[existing.card.id]
                if existing.source_card_instance is not None:
                    self.public_board.discarded_civil.append(
                        existing.source_card_instance)
                winner.blue_bank -= existing.card.blue_token_bonus
            winner.technologies[key] = state
            winner.blue_bank += state.card.blue_token_bonus
            winner.available_civil_actions = max(
                0, winner.available_civil_actions
                + winner.base_civil_actions - old_civil)
            winner.available_military_actions = max(
                0, winner.available_military_actions
                + winner.base_military_actions - old_military)
        loser.available_civil_actions = min(
            loser.available_civil_actions, loser.base_civil_actions)
        loser.available_military_actions = min(
            loser.available_military_actions, loser.base_military_actions)
        science = self._transfer_points(
            pending["loser_id"], pending["winner_id"], "science",
            pending["science_limit"] - stolen_cost)
        self.last_war_result.update(
            science_limit=pending["science_limit"],
            science_transferred=science,
            stolen_technologies=stolen_ids,
            stolen_technology_names=stolen_names,
            destroyed_technologies=destroyed_ids,
            destroyed_technology_names=destroyed_names,
        )

    def _transfer_points(self, source_id: int, target_id: int,
                         kind: str, limit: int) -> int:
        """Move only points the losing civilization actually has."""
        source = self.players[source_id]
        target = self.players[target_id]
        amount = min(limit, getattr(source, kind))
        setattr(source, kind, getattr(source, kind) - amount)
        setattr(target, kind, getattr(target, kind) + amount)
        return amount

    def _transfer_goods(self, source_id: int, target_id: int,
                        kind: TechnologyKind, amount: int) -> int:
        if amount == 0:
            return 0
        source = self.players[source_id]
        payment = source.best_payment(kind, amount)
        assert payment is not None
        source.apply_payment(kind, amount, payment)
        target = self.players[target_id]
        before = target.food if kind == TechnologyKind.FARM else target.ore
        self._gain_event_goods(target, kind, amount)
        return ((target.food if kind == TechnologyKind.FARM else target.ore)
                - before)

    def _gain_enslave_reward(self, attacker_id: int) -> None:
        attacker = self.players[attacker_id]
        before_food, before_ore = attacker.food, attacker.ore
        self._gain_event_goods(attacker, TechnologyKind.FARM, 2)
        self._gain_event_goods(attacker, TechnologyKind.MINE, 2)
        self.last_aggression_result.update(
            food_gained=attacker.food - before_food,
            resources_gained=attacker.ore - before_ore,
        )

    def _finish_raid(self, pending: dict) -> None:
        attacker = self.players[pending["attacker_id"]]
        award = (pending["total_cost"] + 1) // 2
        before = attacker.ore
        self._gain_event_goods(attacker, TechnologyKind.MINE, award)
        self.last_aggression_result.update(
            destroyed_buildings=list(pending["destroyed_buildings"]),
            raid_resource_award=award,
            resources_gained=attacker.ore - before,
        )

    def _finish_infiltrate(
        self, pending: dict, instance_id: str, blue_loss: BlueTokenLoss | None = None,
    ) -> None:
        victim = self.players[pending["defender_id"]]
        if instance_id == victim.leader:
            if victim.leader_card_id == "sun_tzu":
                self._mark_sun_tzu_legacy(pending["defender_id"])
            removed = victim.lose_leader(blue_loss=blue_loss)
            assert removed == instance_id
        else:
            assert instance_id == victim.unfinished_wonder
            victim.blue_bank += victim.unfinished_wonder_progress
            victim.unfinished_wonder = None
            victim.unfinished_wonder_progress = 0
        self.public_board.discarded_civil.append(instance_id)
        culture = 3 * self.cards[instance_id].card.age
        self.players[pending["attacker_id"]].culture += culture
        self.last_aggression_result.update(
            removed_instance_id=instance_id, culture_gained=culture,
        )

    def _attack_choice_actions(self, player_id: int) -> tuple[SubmitAttackChoice, ...]:
        pending = self.pending_attack_choice
        assert pending is not None and player_id == pending["chooser_id"]
        defender = self.players[pending["defender_id"]]
        if pending["card_id"] == "infiltrate":
            if "infiltrate_leader_id" in pending:
                amount = defender._leader_bonus("blue_tokens")
                return tuple(SubmitAttackChoice(
                    "infiltrate_return_blue", instance_id=pending["infiltrate_leader_id"],
                    blue_loss=plan)
                    for plan in defender.blue_token_loss_plans(amount))
            choices = []
            if defender.leader is not None:
                choices.append(SubmitAttackChoice(
                    "infiltrate_leader", instance_id=defender.leader))
            if defender.unfinished_wonder is not None:
                choices.append(SubmitAttackChoice(
                    "infiltrate_wonder", instance_id=defender.unfinished_wonder))
            return tuple(choices)
        if pending["card_id"] == "kidnap":
            card_ids = {self.cards[key].card.id for key in self._kidnap_legal_cards(
                pending["attacker_id"], pending["defender_id"])}
            return tuple(SubmitAttackChoice("kidnap_card", card_id=card_id)
                         for card_id in sorted(card_ids))
        if pending["card_id"] == "annex":
            return tuple(SubmitAttackChoice("annex_colony", instance_id=key)
                         for key in defender.colonies)
        card_id = pending["card_id"]
        if card_id == "enslave":
            return tuple(
                SubmitAttackChoice("lose_population", technology_id=state.card.id)
                for state in sorted(defender.technologies.values(),
                                    key=lambda state: state.card.id)
                if state.workers > 0
            )
        if card_id in {"raid", "raid_ii", "raid_iii"}:
            maximum_age = {"raid": 1, "raid_ii": 2,
                           "raid_iii": 3}[card_id] - pending["raid_slot"]
            choices = [
                SubmitAttackChoice("raid_target", technology_id=state.card.id)
                for state in sorted(defender.technologies.values(),
                                    key=lambda state: state.card.id)
                if (state.card.kind in URBAN_BUILDING_KINDS
                    and state.card.age <= maximum_age and state.workers > 0)
            ]
            if card_id != "raid":
                choices.insert(0, SubmitAttackChoice("raid_stop"))
            return tuple(choices)
        limit = {"plunder": 3, "plunder_ii": 5, "plunder_iii": 7}[card_id]
        return tuple(
            SubmitAttackChoice("plunder", food, ore)
            for food in range(min(limit, defender.food) + 1)
            if defender.best_payment(TechnologyKind.FARM, food) is not None
            for ore in range(min(limit - food, defender.ore) + 1)
            if defender.best_payment(TechnologyKind.MINE, ore) is not None
        )

    def _resolve_aggression_effect(self, pending: dict) -> bool:
        """Return whether the successful attack awaits a player's choice."""
        card_id = self.military_draw_cards[pending["instance_id"]].id
        attacker_id = pending["attacker_id"]
        defender_id = pending["defender_id"]
        defender = self.players[defender_id]
        if card_id == "enslave":
            if defender.worker_pool > 0:
                self._event_population_loss(defender_id)
                self.last_aggression_result["population_lost"] = 1
                self._gain_enslave_reward(attacker_id)
            elif any(state.workers > 0 for state in defender.technologies.values()):
                self.pending_attack_choice = {
                    **pending, "card_id": card_id, "chooser_id": defender_id,
                }
            else:
                self.last_aggression_result["population_lost"] = 0
                self._gain_enslave_reward(attacker_id)
        elif card_id == "kidnap":
            self.pending_attack_choice = {
                **pending, "card_id": card_id, "chooser_id": attacker_id,
            }
        elif card_id == "annex":
            if defender.colonies:
                self.pending_attack_choice = {
                    **pending, "card_id": card_id, "chooser_id": attacker_id,
                }
        elif card_id in {"plunder", "plunder_ii", "plunder_iii"}:
            self.pending_attack_choice = {
                **pending, "card_id": card_id, "chooser_id": attacker_id,
            }
            if len(self._attack_choice_actions(attacker_id)) == 1:
                self.pending_attack_choice = None
                self.last_aggression_result.update(
                    food_lost=0, resources_lost=0,
                    food_gained=0, resources_gained=0,
                )
        elif card_id in {"raid", "raid_ii", "raid_iii"}:
            self.pending_attack_choice = {
                **pending, "card_id": card_id, "chooser_id": attacker_id,
                "raid_slot": 0,
                "raid_slots": 1 if card_id == "raid" else 2,
                "destroyed_buildings": [], "total_cost": 0,
            }
            if not any(choice.choice == "raid_target"
                       for choice in self._attack_choice_actions(attacker_id)):
                self._finish_raid(self.pending_attack_choice)
                self.pending_attack_choice = None
        elif card_id == "occupy":
            ore_lost = self._greatest_payable_goods(defender, TechnologyKind.MINE, 3)
            food_lost = self._greatest_payable_goods(defender, TechnologyKind.FARM, 3)
            ore_gained = self._transfer_goods(defender_id, attacker_id,
                                              TechnologyKind.MINE, ore_lost)
            food_gained = self._transfer_goods(defender_id, attacker_id,
                                               TechnologyKind.FARM, food_lost)
            science = self._transfer_points(defender_id, attacker_id, "science", 3)
            culture = self._transfer_points(defender_id, attacker_id, "culture", 3)
            self.last_aggression_result.update(
                resources_lost=ore_lost, food_lost=food_lost,
                resources_gained=ore_gained, food_gained=food_gained,
                science_transferred=science, culture_transferred=culture,
            )
        elif card_id == "infiltrate":
            if defender.leader is not None or defender.unfinished_wonder is not None:
                self.pending_attack_choice = {
                    **pending, "card_id": card_id, "chooser_id": attacker_id,
                }
            else:
                self.last_aggression_result["culture_gained"] = 0
        if self.pending_attack_choice is not None:
            self.current_player = self.pending_attack_choice["chooser_id"]
            self.phase = "attack_choice"
            return True
        return False

    @staticmethod
    def _greatest_payable_goods(player: PlayerBoard, kind: TechnologyKind,
                                limit: int) -> int:
        available = player.food if kind == TechnologyKind.FARM else player.ore
        return next(amount for amount in range(min(limit, available), -1, -1)
                    if player.best_payment(kind, amount) is not None)

    def _defense_card_strength(self, instance_id: str) -> int:
        card = self.military_draw_cards[instance_id]
        if card.kind == MilitaryKind.BONUS:
            return BONUS_FACES[card.age][1]
        return 1

    def _start_pre_political_phase(self) -> None:
        """Offer leader decisions before the ordinary political action."""
        if (self.players[self.current_player].leader_card_id == "pierre_de_coubertin"
                and not self.olympics_used_this_game):
            self.phase = "olympics_decision"
            return
        if self.players[self.current_player].leader_card_id == "ian_fleming":
            if any(target.player_id not in (
                    self.current_player,
                    self.fleming_previous_target.get(self.current_player))
                    for target in self.players):
                self.phase = "fleming_peek"
                return
            # In a two-player game the only rival is forbidden this turn.
            self.fleming_previous_target.pop(self.current_player, None)
        self._start_political_phase()

    def _olympics_attack_loss(self, player_id: int) -> int:
        if self.olympics_active_player_id is None:
            return 0
        player = self.players[player_id]
        loss = min(8, player.culture)
        player.culture -= loss
        return loss

    def _start_political_phase(self) -> None:
        """Enter the political decision before action-phase rewards and actions."""
        self.phase = "political_action"
        self.last_aggression_result = None
        self.last_pact_result = None
        if self.players[self.current_player].leader_card_id == "joan_of_arc":
            self.joan_peek_available = True
            self.joan_peek_epoch += 1
        if self.current_player in self.skip_next_political_action:
            self.skip_next_political_action.remove(self.current_player)
            self._start_action_phase()

    def _start_action_phase(self) -> None:
        if self.action_phase_started:
            return
        if (self.political_actions_used == 1
                and self.players[self.current_player].leader_card_id == "julius_caesar"):
            self.phase = "political_action"
            return
        self.phase = "civil_action"
        self.action_phase_started = True
        player = self.players[self.current_player]
        player.start_leader_action_phase()
        if player.leader is not None and player.leader_card_id == "maria_theresa":
            player.leader_military_resources = (
                3 if self.is_among_weakest_civilizations(self.current_player) else 1)
        if player.leader is not None and player.leader_card_id == "boudica":
            if self.is_among_weakest_civilizations(self.current_player):
                player.temporary_military_resources += 2
            else:
                self.boudica_pending_choice = True

    def _fill_row_across_ages(self, compact: list[str]) -> None:
        """Fill empty row spaces, changing age as soon as a deck empties."""
        while len(compact) < 13:
            if not self.public_board.civil_deck:
                if not self._advance_age():
                    break
            compact.append(self.public_board.civil_deck.pop(0))
            if not self.public_board.civil_deck:
                # The end of an age happens when its final card enters the row,
                # even when that card fills the thirteenth space exactly.
                self._advance_age()

    def _advance_age(self) -> bool:
        """Resolve one age boundary and return whether a new deck is available."""
        if self.current_age not in (1, 2, 3):
            return False
        ending_age = self.current_age
        self._resolve_end_of_age(ending_age)
        self.retired_military.extend(self.military_decks.get(ending_age, []))
        if ending_age in self.military_decks:
            self.military_decks[ending_age] = []
        if ending_age < 3:
            self.current_age = ending_age + 1
            try:
                self.public_board.civil_deck = self.public_board.future_civil_decks.pop(
                    self.current_age,
                )
            except KeyError as exc:  # Defensive guard for malformed replay fixtures.
                raise RuntimeError(f"missing age {self.current_age} civil deck") from exc
            for player in self.players:
                if any(player.wonder_card_ids.get(key) == "colossus"
                       and key not in player.destroyed_wonders
                       for key in player.completed_wonders):
                    self._draw_military_cards(player.player_id, 3)
            return True

        self.current_age = 4
        self.public_board.civil_deck = []
        distance_to_starter = (
            self.starting_player - self.current_player
        ) % len(self.players)
        self.final_turns_remaining = (
            len(self.players) if distance_to_starter == 0
            else distance_to_starter + len(self.players)
        )
        return False

    def _resolve_end_of_age(self, ending_age: int) -> None:
        """Lose bank tokens, release one stored token, then age out old cards."""
        obsolete_age = ending_age - 1
        for proposer_id, pact in list(self.active_pacts.items()):
            if self.military_draw_cards[pact["instance_id"]].age <= obsolete_age:
                self.discarded_military.append(pact["instance_id"])
                self.public_removed_pacts.append(pact["instance_id"])
                del self.active_pacts[proposer_id]
        self._sync_pact_effects()
        for player in self.players:
            kept_military = []
            for instance_id in player.military_hand:
                if self.military_draw_cards[instance_id].age <= obsolete_age:
                    self.retired_military.append(instance_id)
                else:
                    kept_military.append(instance_id)
            player.military_hand = kept_military
            lost = min(2, player.yellow_bank)
            player.yellow_bank -= lost
            player.yellow_tokens_out_of_game += lost
            if player.future_yellow_tokens > 0:
                player.future_yellow_tokens -= 1
                player.yellow_bank += 1

            kept: list[str] = []
            for instance_id in player.civil_hand:
                if self.cards[instance_id].card.age <= obsolete_age:
                    self.public_board.discarded_civil.append(instance_id)
                else:
                    kept.append(instance_id)
            player.civil_hand = kept

            if (player.unfinished_wonder is not None
                    and self.cards[player.unfinished_wonder].card.age <= obsolete_age):
                player.blue_bank += player.unfinished_wonder_progress
                self.public_board.discarded_civil.append(player.unfinished_wonder)
                player.unfinished_wonder = None
                player.unfinished_wonder_progress = 0

            if (player.leader is not None
                    and self.cards[player.leader].card.age <= obsolete_age):
                if player.leader_card_id == "isabella_of_castile" and player.blue_bank < 2:
                    self.pending_blue_token_returns.append({
                        "player_id": player.player_id, "amount": 2,
                        "reason": "isabella_of_castile",
                    })
                else:
                    if player.leader_card_id == "sun_tzu":
                        self._mark_sun_tzu_legacy(player.player_id)
                    self.public_board.discarded_civil.append(player.leader)
                    player.lose_leader(blue_loss=(BlueTokenLoss(2)
                                                 if player.leader_card_id == "isabella_of_castile" else None))

    def _start_age_i(self) -> None:
        """Perform the starting player's first ordinary card-row update."""
        remove_slots = {2: 3, 3: 2, 4: 1}[len(self.players)]
        for slot in range(remove_slots):
            instance_id = self.public_board.civil_row[slot]
            if instance_id is not None:
                self.public_board.discarded_civil.append(instance_id)
            self.public_board.civil_row[slot] = None
        compact = [key for key in self.public_board.civil_row if key is not None]

        if self._forced_refill_order is None:
            Random(self._refill_seed).shuffle(self.public_board.civil_deck)
        else:
            by_card: dict[str, list[str]] = {}
            for key in self.public_board.civil_deck:
                by_card.setdefault(self.cards[key].card.id, []).append(key)
            ordered: list[str] = []
            for card_id in self._forced_refill_order:
                if by_card.get(card_id):
                    ordered.append(by_card[card_id].pop())
            if sum(map(len, by_card.values())):
                raise ValueError("recorded Age A refill order does not match remaining cards")
            self.public_board.civil_deck = ordered
        self.random_results["age_a_refill_order"] = [
            self.cards[key].card.id for key in self.public_board.civil_deck
        ]

        while len(compact) < 13 and self.public_board.civil_deck:
            compact.append(self.public_board.civil_deck.pop(0))
        self.public_board.retired_age_a_civil.extend(self.public_board.civil_deck)
        self.public_board.civil_deck = self.public_board.future_civil_decks.pop(1)
        self.current_age = 1
        self._fill_row_across_ages(compact)
        self.public_board.civil_row = compact + [None] * (13 - len(compact))
        if self.pending_blue_token_returns:
            self._enter_blue_token_return(start_turn_after=True)
        else:
            self._start_player_turn()

    def _event_card(self, instance_id: str) -> MilitaryCard:
        return self.military_cards.get(instance_id) or self.military_draw_cards[instance_id]

    def _promote_future_events(self) -> None:
        future = self.public_board.future_events
        # Freeze only the publicly known mixture. Once shuffled, do not
        # decrement individual owners as hidden cards are revealed.
        self.current_event_origin_snapshot = self._event_origin_counts(future)
        self.current_own_event_snapshot = {
            seat: [key for key in future if self.event_placement_sources.get(key) == seat]
            for seat in range(len(self.players))
        }
        self.current_event_past_start = len(self.public_board.past_events)
        key = f"event_promotion_{self._event_promotion_index}"
        forced = self._forced_event_promotions.get(key)
        if forced is None:
            ages = {instance_id: self._event_card(instance_id).age for instance_id in future}
            self.public_board.promote_future_events(
                ages, Random(self._refill_seed + 10_000 + self._event_promotion_index),
            )
        else:
            if (Counter(forced) != Counter(future)
                    or [self._event_card(instance_id).age for instance_id in forced]
                    != sorted(self._event_card(instance_id).age for instance_id in forced)):
                raise ValueError("recorded event promotion does not match future events")
            self.public_board.current_events = list(forced)
            self.public_board.future_events = []
        self.random_results[key] = list(self.public_board.current_events)
        self._event_promotion_index += 1

    def _event_counts_by_age(self, event_ids: list[str]) -> list[dict[str, int]]:
        counts = Counter(self._event_card(card_id).age for card_id in event_ids)
        return [{"age": age, "count": counts[age]} for age in sorted(counts)]

    def _event_origin_counts(self, event_ids: list[str]) -> list[dict]:
        counts = Counter((self.event_placement_sources.get(card_id),
                          self._event_card(card_id).age) for card_id in event_ids)
        return [{"source": "player" if player_id is not None else "unknown",
                 "player_id": player_id, "age": age, "count": count}
                for (player_id, age), count in sorted(
                    counts.items(), key=lambda item: (
                        item[0][0] if item[0][0] is not None else len(self.players),
                        item[0][1]))]

    def _own_prepared_event_view(self, viewer_id: int | None) -> list[dict]:
        """Private memory plus public reveals, without resolving duplicate copies.

        A current row's count is the number contributed at the last shuffle;
        revealed_count counts matching public faces since that shuffle. It is
        deliberately not a hidden lookup of the owner's remaining instances.
        """
        if viewer_id is None:
            return []

        def identity(key: str) -> tuple[int, str]:
            card = self._event_card(key)
            return card.age, card.id

        revealed = Counter(identity(key) for key in
                           self.public_board.past_events[self.current_event_past_start:])
        result = []
        for pile, keys in (
            ("current", self.current_own_event_snapshot.get(viewer_id, [])),
            ("future", [key for key in self.public_board.future_events
                        if self.event_placement_sources.get(key) == viewer_id]),
        ):
            counts = Counter(identity(key) for key in keys)
            cards = {identity(key): self._event_card(key) for key in keys}
            for card_key, count in sorted(counts.items()):
                card = cards[card_key]
                result.append({"card": {"id": card.id, "age": card.age,
                                         "kind": card.kind.value},
                               "pile": pile, "count": count,
                               "revealed_count": revealed[card_key] if pile == "current" else 0})
        return result

    def _nostradamus_seen_event_view(self, viewer_id: int | None) -> list[dict]:
        if viewer_id is None:
            return []
        current = set(self.public_board.current_events)
        future = set(self.public_board.future_events)
        seen = self.nostradamus_seen_events[viewer_id]
        # The list order is catalog order, never hidden pile or placement order.
        ordered = sorted(seen, key=lambda key: (
            self._event_card(key).age, self._event_card(key).id, key))
        return [{"instance_id": key,
                 "pile": ("future" if key in future else
                          "current" if key in current else "public")}
                for key in ordered]

    def observation(self, viewer_id: int | None, *, include_civil_catalog: bool = False) -> dict:
        """Fresh JSON-compatible view; None hides every military hand face."""
        if viewer_id is not None and (
            type(viewer_id) is not int or not 0 <= viewer_id < len(self.players)
        ):
            raise ValueError("invalid viewer_id")

        def face(instance_id: str | None, *, printed: bool = False):
            if instance_id is None:
                return None
            card = self.cards[instance_id].card
            technology = self._civil_technologies.get(card.id)
            display = civil_card_display(card, technology=technology)
            production = None
            if (technology is not None
                    and technology.kind in (CIVIL_WORKER_TECHNOLOGY_KINDS
                                            | MILITARY_UNIT_TECHNOLOGY_KINDS)):
                production = {
                    "food": technology.food,
                    "ore": technology.ore,
                    "science_production": technology.science_production,
                    "culture_production": technology.culture_production,
                    "strength": technology.strength,
                    "happiness": technology.happiness,
                }
            effect_badges = []
            if technology is not None:
                effect_badges = [
                    {"kind": kind, "value": value}
                    for kind, value in (
                        ("culture", technology.culture_production),
                        ("ore_production", technology.ore_production),
                        ("happiness", technology.happiness),
                        ("strength", technology.strength),
                        ("science", technology.science_production),
                        ("colonization", technology.colonization_bonus),
                        ("blue_tokens", technology.blue_token_bonus),
                        ("wonder_stages", technology.wonder_stages_per_action
                         if technology.wonder_stages_per_action > 1 else 0),
                    )
                    if value
                ]
                if any(technology.urban_building_cost_reduction):
                    effect_badges.append({
                        "kind": "construction_discount",
                        "value": "/".join(map(
                            str, technology.urban_building_cost_reduction,
                        )),
                    })
            wonder_effects = dict(
                COMPLETED_WONDER_EFFECTS.get(card.id, {}) if card.kind == CivilKind.WONDER
                else LEADER_EFFECTS.get(card.id, {}) if card.kind == CivilKind.LEADER else {})
            wonder_owner = (None if printed else next(
                (p for p in self.players if instance_id in p.completed_wonders), None,
            ))
            destroyed = wonder_owner is not None and instance_id in wonder_owner.destroyed_wonders
            if wonder_owner is not None and card.kind == CivilKind.WONDER:
                wonder_effects = dict(wonder_owner.completed_wonder_effects(instance_id))
            attached_homer = not printed and any(instance_id in p.wonder_attached_leaders for p in self.players)
            if attached_homer:
                wonder_effects["happiness"] = wonder_effects.get("happiness", 0) + 1
            effect_badges.extend(
                {"kind": kind, "value": wonder_effects[attribute]}
                for kind, attribute in (
                    ("culture", "culture_production"),
                    ("ore_production", "ore_production"),
                    ("science", "science_production"),
                    ("strength", "strength"),
                    ("happiness", "happiness"),
                    ("colonization", "colonization_bonus"),
                    ("yellow_tokens", "yellow_tokens"),
                    ("yellow_tokens", "free_population_per_turn"),
                    ("blue_tokens", "blue_tokens"),
                )
                if wonder_effects.get(attribute)
            )
            return {"card_id": card.id, "name": card.name_en,
                    "color": civil_card_color(card),
                    "name_en": card.name_en, "name_zh": display.name_zh,
                    "rules_zh": ("废墟：文化增速 +2；仍视为已完成奇观，原能力全部失效。"
                                 if destroyed else display.rules_zh)
                                + ("\n荷马附加：永久幸福度 +1。" if attached_homer else ""),
                    "destroyed": destroyed,
                    "retained_wonder_tokens": (wonder_owner.wonder_blue_tokens.get(instance_id, 0)
                                                if wonder_owner is not None else 0),
                    "attached_leader_name": "荷马" if attached_homer else None,
                    "implementation_status": implementation_status(card),
                    "kind": card.kind.value, "age": card.age,
                    "edition": card.edition,
                    "wonder_costs": [] if destroyed else list(card.wonder_costs),
                    "wonder_cost_kind": card.wonder_cost_kind,
                    "research_cost": (technology.research_cost
                                      if technology is not None else None),
                    "revolution_cost": (technology.revolution_cost
                                        if technology is not None else None),
                    "civil_actions": (technology.civil_actions
                                      if technology is not None else
                                      wonder_effects.get("civil_actions", 0)),
                    "military_actions": (technology.military_actions
                                         if technology is not None else
                                         wonder_effects.get("military_actions", 0)),
                    "urban_building_limit": (technology.urban_building_limit
                                             if technology is not None else None),
                    "production": production,
                    "effect_badges": effect_badges,
                    "technology_kind": (card.technology_kind.value
                                        if card.technology_kind is not None else None)}

        def military_face(instance_id: str) -> dict:
            card = self._event_card(instance_id)
            printed = self._military_faces.get((card.age, card.id))
            if printed is None:  # Explicit test/replay fixtures may use a custom card.
                printed = {"id": card.id, "name_en": card.name_en,
                           "name_zh": None, "kind": card.kind.value,
                           "age": card.age, "count": 1,
                           "bonus_strength": None, "bonus_colonization": None,
                           "red_action_count": None, "effect_zh": None,
                           "territory_rewards": None, "tactic_face": None}
            return {"instance_id": instance_id, **printed}

        remaining = Counter(self.cards[key].card.id for key in self.public_board.civil_deck)
        selection = []
        for age in range(4):
            groups = {}
            for kind, group in ((CivilKind.LEADER, "leaders"), (CivilKind.WONDER, "wonders")):
                instances = {instance.card.id: key for key, instance in self.cards.items()
                             if instance.card.age == age and instance.card.kind == kind}
                groups[group] = [face(instances[card_id], printed=True) for card_id in sorted(instances)]
            selection.append({"age": age, **groups})
        hand_colors_by_player = {p.player_id: sorted(self.civil_hand_colors(p.player_id))
                                 for p in self.players}
        military_discard_keys = dict.fromkeys(
            (*self.discarded_military, *self.public_removed_pacts)
        )
        military_discards = Counter(
            (self.military_draw_cards[key].age, self.military_draw_cards[key].id)
            for key in military_discard_keys
            if key not in self.hidden_military_discards
        )
        public_action_names = {
            "end_turn": "结束回合",
            "skip_political_action": "跳过政治行动",
            "hold_olympics": "顾拜旦举办奥运会：获得8文化",
            "skip_olympics": "顾拜旦暂不举办奥运会",
            "peek_fleming_hand": "弗莱明查看对手军事手牌",
            "skip_fleming_peek": "弗莱明本回合不查看军事手牌",
            "remove_alexander": "移除亚历山大：黄色银行增加 1 人口",
            "use_catherine_ability": "叶卡捷琳娜发动政治技能",
            "colonize_with_columbus": "哥伦布殖民手牌中的地区",
            "colonize_with_suez": "苏伊士运河殖民手牌中的地区",
            "skip_suez_colonization": "放弃苏伊士运河完工殖民",
            "reveal_united_nations_event": "联合国展示III时代事件",
            "skip_united_nations_event": "联合国不展示事件",
            "take_card": "拿取牌列卡牌",
            "prepare_event": "打出事件牌",
            "submit_event_choice": "提交事件选择",
            "declare_aggression": "发动侵略",
            "defend_aggression": "进行侵略防御",
            "concede_aggression": "放弃侵略防御",
            "declare_war": "发动战争",
            "choose_himeji_unit": "选择姬路城牺牲单位",
            "offer_pact": "提出条约",
            "respond_pact": "回应条约",
            "cancel_pact": "解除条约",
            "bid_colony": "殖民竞价",
            "pass_colony": "放弃殖民竞价",
            "send_colonists": "派出殖民部队",
            "choose_colony_reward": "选择殖民奖励",
            "discard_military_card": "弃置军事牌",
            "play_tactic": "使用阵型",
            "copy_tactic": "学习阵型",
            "choose_saladin_bonus": "选择萨拉丁奖励",
            "return_blue_tokens": "归还蓝箱",
            "submit_attack_choice": "提交侵略结算选择",
            "submit_technology_war": "提交科技战争选择",
            "develop_technology": "研发科技",
            "change_government": "更换政体",
            "increase_population": "增加人口",
            "build": "建造城市建筑",
            "upgrade": "升级城市建筑",
            "destroy": "拆除城市建筑",
            "build_military_unit": "建造军事单位",
            "recruit_with_barbarossa": "使用巴巴罗萨征募单位",
            "upgrade_military_unit": "升级军事单位",
            "disband_military_unit": "解散军事单位",
            "build_wonder": "建造奇观",
            "play_leader": "启用领袖",
            "play_action_card": "打出行动牌",
            "play_build_action_card": "打出建造行动牌",
            "play_upgrade_action_card": "打出升级行动牌",
            "play_population_action_card": "打出人口行动牌",
            "play_stored_goods_action_card": "打出资源行动牌",
            "play_reserve_action_card": "打出储备行动牌",
            "play_technology_action_card": "打出科技行动牌",
            "play_wonder_action_card": "打出奇观行动牌",
        }
        public_action_names.update({
            "play_leader": "上任领袖",
            "choose_churchill_benefit": "使用领袖技能",
            "choose_boudica_reward": "选择领袖奖励",
        })

        starting_technologies = {technology.id: technology
                                 for technology in STARTING_TECHNOLOGIES}

        def civil_technology(card_id: str | None):
            return (self._civil_technologies.get(card_id)
                    or starting_technologies.get(card_id))

        def civil_name(card_id: str | None) -> str:
            if not card_id:
                return "未知牌"
            technology = civil_technology(card_id)
            if technology is not None:
                return technology.name_zh or technology.name_en
            instance = next((item for item in self.cards.values()
                             if item.card.id == card_id), None)
            if instance is None:
                return card_id
            display = civil_card_display(instance.card)
            return display.name_zh or instance.card.name_en

        def public_action_label(row: dict) -> str:
            action = row.get("action")
            base = public_action_names.get(action, "进行了行动")
            if action == "take_card":
                return f"拿取牌列卡牌：{civil_name(row.get('card_id'))}"
            if action == "play_leader":
                return f"上任领袖：{civil_name(row.get('leader_id'))}"
            if action == "prepare_event":
                if row.get("instance_id") in self.public_board.past_events:
                    card = military_face(row["instance_id"])
                    label = f"放置并已揭示：{card['name_zh'] or card['name_en']}"
                else:
                    label = "放置事件牌"
                if row.get("nostradamus_culture_gain"):
                    label += "；德玛思额外获得3文化"
                if row.get("eleanor_draw_count"):
                    label += f"；埃莉诺摸{row['eleanor_draw_count']}张军事牌"
                return label
            if action == "declare_aggression" and row.get("himeji_unit_id"):
                label = (f"发动侵略；姬路城选择{civil_name(row['himeji_unit_id'])}"
                         "并获得3文化")
                if row.get("olympics_culture_loss"):
                    label += f"；奥运会失去{row['olympics_culture_loss']}文化"
                return label
            if action in {"declare_aggression", "declare_war"} and row.get("olympics_culture_loss"):
                return f"{base}；奥运会失去{row['olympics_culture_loss']}文化"
            if action == "defend_aggression" and row.get("himeji_unit_id"):
                return f"进行侵略防御；姬路城选择{civil_name(row['himeji_unit_id'])}"
            if action == "choose_himeji_unit":
                return (f"姬路城选择牺牲{civil_name(row['technology_id'])}"
                        if row.get("technology_id") else "姬路城不牺牲单位")
            if action == "discard_military_card" and row.get("eleanor_culture_gain"):
                return "弃置军事牌；埃莉诺获得1文化"
            if action == "colonize_with_columbus":
                card = military_face(row["instance_id"])
                return f"哥伦布殖民：{card['name_zh'] or card['name_en']}"
            if action == "colonize_with_suez":
                card = military_face(row["instance_id"])
                return f"苏伊士运河殖民：{card['name_zh'] or card['name_en']}"
            if action == "reveal_united_nations_event":
                card = military_face(row["instance_id"])
                return f"联合国展示事件：{card['name_zh'] or card['name_en']}"
            if action == "use_catherine_ability":
                affected = row.get("affected_player_ids", [])
                lost = "、".join(f"玩家 {seat + 1}" for seat in affected)
                return (f"叶卡捷琳娜发动政治技能：{lost + '从黄银行各失去1黄' if lost else '无人损失黄点'}"
                        + ("；自己获得1黄" if row.get("gained_yellow") else ""))
            if action == "play_action_card":
                return f"打出{civil_name(row.get('card_id'))}"
            if action in {
                "play_population_action_card", "play_stored_goods_action_card",
                "play_reserve_action_card", "play_technology_action_card",
                "play_wonder_action_card", "play_build_action_card",
                "play_upgrade_action_card",
            }:
                label = f"打出{civil_name(row.get('card_id'))}"
                if action == "play_reserve_action_card":
                    resource = "粮食" if row.get("gain_kind") == "food" else "矿石"
                    return f"{label}：获得{row.get('amount', 0)}{resource}"
                if action == "play_stored_goods_action_card":
                    return (f"{label}：获得粮食 {row.get('food_amount', 0)}、"
                            f"矿石 {row.get('resource_amount', 0)}")
                if action == "play_technology_action_card":
                    return (f"{label}：研发 {civil_name(row.get('technology_id'))}，"
                            f"获得 {row.get('science_gain', 0)} 科技点")
                return label
            if action == "develop_technology":
                return f"研发 {civil_name(row.get('technology_id'))}"
            if action in {"build", "upgrade", "destroy"}:
                technology_id = row.get("technology_id") or row.get("target_id")
                technology = civil_technology(technology_id)
                category = ("农场" if technology and technology.kind == TechnologyKind.FARM
                            else "矿山" if technology and technology.kind == TechnologyKind.MINE
                            else "城市建筑")
                verb = {"build": "建造", "upgrade": "升级", "destroy": "拆除"}[action]
                return f"{verb}{category}：{civil_name(technology_id)}"
            if action in {"build_military_unit", "upgrade_military_unit",
                          "disband_military_unit"}:
                technology_id = row.get("technology_id") or row.get("target_id")
                return f"{base}：{civil_name(technology_id)}"
            if action == "send_colonists" and row.get("isabella_ore", 0):
                return f"{base}：伊莎贝拉支付 {row['isabella_ore']} 矿石"
            return base

        public_action_log = [
            {"sequence": index, "player_id": row.get("player_id"),
             "label": public_action_names.get(row.get("action"), "进行了行动")}
            for index, row in enumerate(self.action_history, start=1)
            if isinstance(row.get("player_id"), int)
        ]
        public_action_log = [
            {**entry, "label": public_action_label(
                self.action_history[entry["sequence"] - 1])}
            for entry in public_action_log
        ]
        view = {
            "phase": self.phase, "current_age": self.current_age,
            "olympics_used_this_game": self.olympics_used_this_game,
            "olympics_active_player_id": self.olympics_active_player_id,
            "united_nations_reveals": [
                {**result, "card": military_face(result["instance_id"])}
                for result in self.united_nations_reveals
            ],
            "common_tactics": [
                {"card": military_face(key), "sun_tzu_legacy": key in self.sun_tzu_legacy_tactics}
                for key in self.common_tactics
            ],
            "active_pacts": [
                {**pact, "card": military_face(pact["instance_id"]),
                 "exchange_used_player_ids": [
                     seat for seat in (pact["a_player_id"], pact["b_player_id"])
                     if (seat, pact["instance_id"]) in self.pact_exchanges_used
                 ]}
                for pact in self.active_pacts.values()
            ],
            "pending_pact": ({
                **self.pending_pact,
                "card": military_face(self.pending_pact["instance_id"]),
            } if self.pending_pact else None),
            "last_pact_result": ({
                **self.last_pact_result,
                "card": military_face(self.last_pact_result["instance_id"]),
            } if self.last_pact_result else None),
            "pending_wars": [
                {**war, "card": military_face(war["instance_id"])}
                for war in self.pending_wars.values()
            ],
            "last_war_result": ({
                **self.last_war_result,
                "card": military_face(self.last_war_result["instance_id"]),
            } if self.last_war_result else None),
            "pending_technology_war": (dict(self.pending_technology_war)
                                       if self.pending_technology_war else None),
            "pending_aggression": ({
                **self.pending_aggression,
                "card": military_face(self.pending_aggression["instance_id"]),
            } if self.pending_aggression else None),
            "pending_attack_choice": ({
                "attacker_id": self.pending_attack_choice["attacker_id"],
                "defender_id": self.pending_attack_choice["defender_id"],
                "chooser_id": self.pending_attack_choice["chooser_id"],
                "card": military_face(self.pending_attack_choice["instance_id"]),
                **({"raid_step": self.pending_attack_choice["raid_slot"] + 1}
                   if "raid_slot" in self.pending_attack_choice else {}),
            } if self.pending_attack_choice else None),
            "pending_event": ({
                "card": military_face(self.pending_event_choices["instance_id"]),
                "revealer_id": self.pending_event_choices["revealer_id"],
                "submitted_player_ids": sorted(self.pending_event_choices["choices"]),
                "candidates": [
                    military_face(key)
                    for key in self.pending_event_choices["candidates"]
                ],
            } if self.pending_event_choices else None),
            "pending_colonization": ({
                "card": military_face(self.pending_colonization["instance_id"]),
                "revealer_id": self.pending_colonization["revealer_id"],
                "stage": self.pending_colonization["stage"],
                "bid": self.pending_colonization["bid"],
                "winner_id": self.pending_colonization["winner_id"],
                "active_player_ids": list(self.pending_colonization["active"]),
            } if self.pending_colonization else None),
            "last_colonization_result": ({
                **self.last_colonization_result,
                "card": military_face(self.last_colonization_result["instance_id"]),
                "bonus_card_faces": [military_face(key) for key in
                                     self.last_colonization_result.get("bonus_cards", ())],
            } if self.last_colonization_result else None),
            "last_event_choice_result": ({
                **self.last_event_choice_result,
                "card": military_face(self.last_event_choice_result["instance_id"]),
            } if self.last_event_choice_result else None),
            "final_event_results": [
                {**result, "card": military_face(result["instance_id"])}
                for result in self.final_event_results
            ],
            "final_standings": self.final_standings(),
            "pending_himeji_war": ({
                **self.pending_himeji_war,
                "card": military_face(self.pending_himeji_war["instance_id"]),
            } if self.pending_himeji_war else None),
            "last_aggression_result": ({
                **self.last_aggression_result,
                "card": military_face(self.last_aggression_result["instance_id"]),
                **({"removed_card": face(self.last_aggression_result["removed_instance_id"])}
                   if "removed_instance_id" in self.last_aggression_result else {}),
                **({"stolen_card": face(self.last_aggression_result["stolen_card"])}
                   if "stolen_card" in self.last_aggression_result else {}),
                **({"stolen_colony": military_face(self.last_aggression_result["stolen_colony_id"])}
                   if "stolen_colony_id" in self.last_aggression_result else {}),
            } if self.last_aggression_result else None),
            "military_strength_ranking": list(self.military_strength_ranking()),
                "boudica_pending_choice": self.boudica_pending_choice,
                "saladin_pending_choice": self.phase == "saladin_choice",
            "pending_blue_token_returns": list(self.pending_blue_token_returns),
            "current_player": self.current_player,
            "turn_owner_id": self.turn_owner_id,
            "starting_player": self.starting_player,
            "final_turns_remaining": self.final_turns_remaining,
            "nobel_prize_established": self.nobel_prize_established,
            "selected_leaders": sorted({c.card.id for c in self.cards.values()
                                        if c.card.kind == CivilKind.LEADER
                                        and c.card.age == 0}),
            "selected_wonders": sorted({c.card.id for c in self.cards.values()
                                        if c.card.kind == CivilKind.WONDER and c.card.age == 0}),
            "selected_age_i_leaders": sorted({c.card.id for c in self.cards.values()
                                              if c.card.kind == CivilKind.LEADER
                                              and c.card.age == 1}),
            "selected_age_i_wonders": sorted({c.card.id for c in self.cards.values()
                                              if c.card.kind == CivilKind.WONDER
                                              and c.card.age == 1}),
            "selected_age_ii_leaders": sorted({c.card.id for c in self.cards.values()
                                               if c.card.kind == CivilKind.LEADER
                                               and c.card.age == 2}),
            "selected_age_ii_wonders": sorted({c.card.id for c in self.cards.values()
                                               if c.card.kind == CivilKind.WONDER
                                               and c.card.age == 2}),
            "selected_age_iii_leaders": sorted({c.card.id for c in self.cards.values()
                                                if c.card.kind == CivilKind.LEADER
                                                and c.card.age == 3}),
            "selected_age_iii_wonders": sorted({c.card.id for c in self.cards.values()
                                                if c.card.kind == CivilKind.WONDER
                                                and c.card.age == 3}),
            "civil_row": [face(key) for key in self.public_board.civil_row],
            "civil_card_selection": selection,
            "civil_deck_count": len(self.public_board.civil_deck),
            "military_deck_count": (len(self.military_decks[self.current_age])
                                    if self.current_age in self.military_decks else None),
            "discarded_military_counts": {
                f"{age}:{card_id}": count
                for (age, card_id), count in sorted(military_discards.items())
            },
            "action_log": public_action_log,
            "civil_row_costs": [self._take_card_cost(self.current_player, slot)
                                for slot in range(13)],
            "remaining_civil_cards": dict(sorted(remaining.items())),
            "current_event_count": len(self.public_board.current_events),
            "current_events_by_age": self._event_counts_by_age(self.public_board.current_events),
            "current_event_origin_snapshot": [dict(item) for item in self.current_event_origin_snapshot],
            "current_event_revealed_since_shuffle": (
                sum(item["count"] for item in self.current_event_origin_snapshot)
                - len(self.public_board.current_events)),
            "nostradamus_seen_events": [
                {"card": military_face(item["instance_id"]), "pile": item["pile"]}
                for item in self._nostradamus_seen_event_view(viewer_id)
            ],
            "own_prepared_events": self._own_prepared_event_view(viewer_id),
            "fleming_last_peek": (
                {"target_player_id": self.fleming_last_peek[viewer_id]["target_player_id"],
                 "cards": [military_face(key) for key in
                           self.fleming_last_peek[viewer_id]["instance_ids"]],
                 "epoch": self.fleming_last_peek[viewer_id]["epoch"]}
                if viewer_id in self.fleming_last_peek else None
            ),
            "joan_peek_card": (
                military_face(self.public_board.current_events[0])
                if (viewer_id == self.current_player
                    and self.phase in {"political_action", "civil_action"}
                    and self.joan_peek_available
                    and self.players[self.current_player].leader_card_id == "joan_of_arc"
                    and self.public_board.current_events) else None),
            "joan_peek_epoch": (
                self.joan_peek_epoch
                if (viewer_id == self.current_player
                    and self.joan_peek_available
                    and self.players[self.current_player].leader_card_id == "joan_of_arc")
                else None),
            "future_event_count": len(self.public_board.future_events),
            "future_events_by_age": self._event_counts_by_age(self.public_board.future_events),
            "future_event_origins_by_age": self._event_origin_counts(self.public_board.future_events),
            "past_events": [military_face(key) for key in self.public_board.past_events],
            "latest_revealed_event": (military_face(self.latest_revealed_event_id)
                                      if self.latest_revealed_event_id else None),
            "retired_age_a_count": len(self.public_board.retired_age_a_civil),
            "players": [{
                "player_id": p.player_id, "yellow_bank": p.yellow_bank,
                "catherine_used_this_game": p.catherine_used_this_game,
                "yellow_tokens_out_of_game": p.yellow_tokens_out_of_game,
                "future_yellow_tokens": p.future_yellow_tokens,
                "blue_bank": p.blue_bank, "worker_pool": p.worker_pool,
                "government": p.government.id,
                "government_card_face": face(p.government_source_card_instance),
                "government_details": {
                    "id": p.government.id,
                    "name_en": p.government.name_en,
                    "name_zh": p.government.name_zh,
                    "age": p.government.age,
                    "civil_actions": p.government.civil_actions,
                    "military_actions": p.government.military_actions,
                    "urban_building_limit": p.urban_building_limit,
                    "strength": p.government.strength,
                    "happiness": p.government.happiness,
                    "science_production": p.government.science_production,
                    "culture_production": p.government.culture_production,
                },
                "civil_actions": p.base_civil_actions,
                "military_actions": p.base_military_actions,
                "civil_hand_limit": p.civil_hand_limit,
                "military_hand_limit": p.military_hand_limit,
                "population_cost": p.population_cost,
                "leader_ability_costs": {
                    key: {"food": p.barbarossa_costs(key)[0], "ore": p.barbarossa_costs(key)[1]}
                    for key, state in p.technologies.items()
                    if p.leader_card_id == "frederick_barbarossa" and p.population_cost is not None
                    and state.card.kind in MILITARY_UNIT_TECHNOLOGY_KINDS
                },
                "technologies": {key: {
                                        "color": technology_color(t.card.kind),
                                        "name_en": t.card.name_en,
                                        "name_zh": t.card.name_zh,
                                        "card_face": face(t.source_card_instance),
                                        "kind": t.card.kind.value,
                                        "age": t.card.age,
                                        "workers": t.workers,
                                        "blue_tokens": t.blue_tokens,
                                        "research_cost": t.card.research_cost,
                                        "build_cost": t.card.build_cost,
                                        "effective_build_cost": (
                                            p.effective_build_cost(t.card)
                                            if t.card.build_cost is not None else None
                                        ),
                                        "food": t.card.food,
                                        "ore": t.card.ore,
                                        "science_production": t.card.science_production,
                                        "culture_production": t.card.culture_production,
                                        "strength": t.card.strength,
                                        "happiness": t.card.happiness,
                                        }
                                 for key, t in p.technologies.items()},
                "food": p.food, "ore": p.ore, "science": p.science, "culture": p.culture,
                **self._production_strength_values(p),
                    "happiness": p.base_happiness,
                    "hybrid_war_happiness_penalty": p.hybrid_war_happiness_penalty,
                "colonization_bonus": p.colonization_bonus,
                "wonder_stages_per_action": p.wonder_stages_per_action,
                "required_happiness": p.required_happiness,
                "discontent_workers": p.discontent_workers,
                "ignored_discontent_workers": p.ignored_discontent_workers,
                "food_consumption": p.food_consumption,
                "corruption": p.corruption,
                "faces_uprising": p.faces_uprising,
                "available_civil_actions": p.available_civil_actions,
                "hammurabi_used_this_turn": p.hammurabi_used_this_turn,
                "gutenberg_used_this_turn": p.gutenberg_used_this_turn,
                "bach_used_this_turn": p.bach_used_this_turn,
                "saladin_bonus": p.saladin_bonus,
                "action_card_bonus": p.action_card_bonus,
                "action_card_bonus_used_this_turn": p.action_card_bonus_used_this_turn,
                "hammurabi_conversion_available": p.hammurabi_conversion_available,
                "available_military_actions": p.available_military_actions,
                "civil_hand": [face(key) for key in p.civil_hand],
                "technologies_developed_this_turn": p.technologies_developed_this_turn,
                "colonies": [military_face(key) for key in p.colonies],
                "civil_hand_colors": hand_colors_by_player[p.player_id],
                "effective_research_costs": {
                    self.cards[key].card.id: max(0, p.effective_research_cost(
                        self._civil_technologies[self.cards[key].card.id]
                    ) - 2 * len(self._science_pact_partners(p.player_id)))
                    for key in p.civil_hand
                    if (self.cards[key].card.kind == CivilKind.TECHNOLOGY
                        and self.cards[key].card.id in self._civil_technologies)
                },
                "gutenberg_research_costs": {
                    self.cards[key].card.id: max(0, p.effective_research_cost(
                        self._civil_technologies[self.cards[key].card.id])
                        - 1 - 2 * len(self._science_pact_partners(p.player_id)))
                    for key in p.civil_hand
                    if (self.cards[key].card.kind == CivilKind.TECHNOLOGY
                        and self.cards[key].card.id in self._civil_technologies
                        and p.can_use_gutenberg(
                            self._civil_technologies[self.cards[key].card.id].kind))
                },
                "military_hand": ([military_face(key) for key in p.military_hand]
                                  if p.player_id == viewer_id else None),
                "military_hand_count": len(p.military_hand),
                "private_tactics": [
                    {"card": military_face(key), "sun_tzu_legacy": key in self.sun_tzu_legacy_tactics}
                    for key in self.private_tactics[p.player_id]
                ],
                "current_tactic_instance_id": self.current_tactics[p.player_id],
                "tactic_used_this_turn": self.tactic_used_this_turn[p.player_id],
                "military_hand_ages": sorted(
                    self.military_draw_cards[key].age for key in p.military_hand),
                "leader": face(p.leader),
                "wonder_attached_leaders": dict(p.wonder_attached_leaders),
                "homer_legacy_happiness": len(p.wonder_attached_leaders),
                "leader_military_resources": p.leader_military_resources,
                "temporary_military_science": p.temporary_military_science,
                "churchill_used_this_turn": p.churchill_used_this_turn,
                "leader_construction_resources": p.leader_construction_resources,
                "leader_replaced_this_turn": p.leader_replaced_this_turn,
                "leader_replacement_refund": p.leader_replacement_refund,
                "unfinished_wonder": face(p.unfinished_wonder),
                "unfinished_wonder_progress": p.unfinished_wonder_progress,
                "completed_wonders": [face(key) for key in p.completed_wonders],
                "wonder_abilities_used_this_turn": sorted(p.wonder_abilities_used_this_turn),
                "temporary_military_resources": p.temporary_military_resources,
                "temporary_military_actions": p.temporary_military_actions,
            } for p in self.players],
        }
        if include_civil_catalog:
            counts = Counter()
            first_instance = {}
            for key, instance in self.cards.items():
                card = instance.card
                if card.kind in (CivilKind.LEADER, CivilKind.WONDER):
                    continue
                catalog_key = (card.age, card.id)
                counts[catalog_key] += 1
                first_instance.setdefault(catalog_key, key)
            view["civil_card_catalog"] = [
                {"card": face(first_instance[key], printed=True), "count": counts[key]}
                for key in sorted(counts)
            ]
        return view

    def to_record(self) -> dict:
        """Versioned record with exact random setup and action sequence."""
        return {"type": "tta_record", "schema_version": 2,
                "setup": self._setup_record,
                "random_results": self.random_results,
                "actions": list(self.action_history)}

    def to_jsonl(self) -> str:
        record = self.to_record()
        lines = [json.dumps({"type": "setup", **record["setup"]}, ensure_ascii=False)]
        if record["random_results"]:
            lines.append(json.dumps({"type": "random_results",
                                     **record["random_results"]}, ensure_ascii=False))
        lines.extend(json.dumps({"type": "action", **action}, ensure_ascii=False)
                     for action in record["actions"])
        return "\n".join(lines) + "\n"

    @classmethod
    def from_jsonl(cls, text: str) -> "TTAGame":
        rows = [json.loads(line) for line in text.splitlines() if line.strip()]
        if not rows or rows[0].get("type") != "setup":
            raise ValueError("JSONL record must begin with setup")
        setup = rows[0]
        if setup.get("schema_version") != 2:
            raise ValueError("unsupported record schema")
        if setup.get("rules_version", 1) not in (1, 2):
            raise ValueError("unsupported record rules version")
        game = cls(
            setup["player_count"],
            tuple(cls._civil_from_data(item) for item in setup["age_a_civil_order"]),
            age_i_cards=tuple(cls._civil_from_data(item)
                              for item in setup["age_i_civil_order"]),
            age_ii_cards=tuple(cls._civil_from_data(item)
                               for item in setup["age_ii_civil_order"]),
            age_iii_cards=tuple(cls._civil_from_data(item)
                                for item in setup["age_iii_civil_order"]),
            age_a_events=tuple(cls._military_from_data(item)
                               for item in setup["age_a_event_order"]),
            **{f"age_{roman}_military_cards": tuple(cls._military_from_data(item)
                for item in setup[f"age_{age}_military_order"])
                for age, roman in ((1, "i"), (2, "ii"), (3, "iii"))
                if f"age_{age}_military_order" in setup},
            starting_player=setup["starting_player"], _preordered=True,
        )
        if "rules_version" in setup:
            game._setup_record["rules_version"] = setup["rules_version"]
        else:
            game._setup_record.pop("rules_version")
        if not any(f"age_{age}_military_order" in setup for age in (1, 2, 3)):
            # Schema 2 archives from before military draws must retain their
            # original no-military behavior when replayed and re-exported.
            game.military_decks = {}
            game.military_draw_cards = {}
            game._setup_record = {key: value for key, value in setup.items()
                                  if key != "type"}
        random_row = next((row for row in rows if row.get("type") == "random_results"), {})
        game._forced_refill_order = random_row.get("age_a_refill_order")
        game._forced_military_refills = {
            key: order for key, order in random_row.items()
            if key.startswith("military_refill_")
        }
        game._forced_event_promotions = {
            key: order for key, order in random_row.items()
            if key.startswith("event_promotion_")
        }
        for row in rows[1:]:
            if row.get("type") != "action":
                continue
            payment = TokenPayment(tuple(
                (str(technology_id), int(count))
                for technology_id, count in row.get("payment", ())
            ))
            def recorded_gain(key: str) -> TokenGain:
                return TokenGain(tuple(
                    (str(technology_id), int(count))
                    for technology_id, count in row.get(key, ())
                ))

            def recorded_blue_loss() -> BlueTokenLoss | None:
                raw = row.get("blue_loss")
                if raw is None:
                    return None
                return BlueTokenLoss(raw["from_bank"], tuple(
                    (str(technology_id), int(count))
                    for technology_id, count in raw["from_technologies"]
                ))

            action_name = row["action"]
            if action_name == "take_card":
                action = TakeCard(row["slot"], row.get("use_gutenberg", False))
            elif action_name == "end_turn":
                action = EndTurn()
            elif action_name == "skip_political_action":
                action = SkipPoliticalAction()
            elif action_name == "hold_olympics":
                action = HoldOlympics()
            elif action_name == "skip_olympics":
                action = SkipOlympics()
            elif action_name == "peek_fleming_hand":
                action = PeekFlemingHand(row["target_player_id"])
            elif action_name == "skip_fleming_peek":
                action = SkipFlemingPeek()
            elif action_name == "remove_alexander":
                action = RemoveAlexander()
            elif action_name == "use_catherine_ability":
                action = UseCatherineAbility()
            elif action_name == "colonize_with_columbus":
                action = ColonizeWithColumbus(row["instance_id"])
            elif action_name == "colonize_with_suez":
                action = ColonizeWithSuez(row["instance_id"])
            elif action_name == "skip_suez_colonization":
                action = SkipSuezColonization()
            elif action_name == "reveal_united_nations_event":
                action = RevealUnitedNationsEvent(row["instance_id"])
            elif action_name == "skip_united_nations_event":
                action = SkipUnitedNationsEvent()
            elif action_name == "prepare_event":
                action = PrepareEvent(row["instance_id"])
            elif action_name == "bid_colony":
                action = BidColony(row["amount"])
            elif action_name == "pass_colony":
                action = PassColony()
            elif action_name == "send_colonists":
                action = SendColonists(tuple((key, count) for key, count in row["units"]),
                                       tuple(row["bonus_cards"]), row.get("isabella_ore", 0),
                                       tuple(row.get("cook_cards", ())))
            elif action_name == "choose_colony_reward":
                action = ChooseColonyReward(row["kind"])
            elif action_name == "submit_event_choice":
                action = SubmitEventChoice(
                    row["effect_id"], row["choice"], row.get("technology_id"),
                    payment if "payment" in row else None, row.get("use_jobs", False),
                    row.get("food_amount"), row.get("resource_amount"),
                    row.get("instance_id"), recorded_blue_loss(),
                    row.get("target_player_id"), row.get("source_technology_id"),
                    row.get("slot"),
                )
            elif action_name == "declare_war":
                action = DeclareWar(row["instance_id"], row["target_player_id"])
            elif action_name == "offer_pact":
                action = OfferPact(row["instance_id"], row["target_player_id"],
                                   row.get("proposer_is_a", True))
            elif action_name == "respond_pact":
                action = RespondPact(row["accept"])
            elif action_name == "cancel_pact":
                action = CancelPact(row["proposer_id"])
            elif action_name == "exchange_pact_goods":
                action = ExchangePactGoods(row["proposer_id"])
            elif action_name == "declare_aggression":
                action = DeclareAggression(row["instance_id"], row["target_player_id"],
                                           row.get("himeji_unit_id"))
            elif action_name == "defend_aggression":
                action = DefendAggression(tuple(row["instance_ids"]),
                                          row.get("himeji_unit_id"))
            elif action_name == "concede_aggression":
                action = ConcedeAggression()
            elif action_name == "choose_himeji_unit":
                action = ChooseHimejiUnit(row.get("technology_id"))
            elif action_name == "submit_attack_choice":
                action = SubmitAttackChoice(
                    row["choice"], row.get("food_amount"),
                    row.get("resource_amount"), row.get("technology_id"),
                    row.get("instance_id"), recorded_blue_loss(), row.get("card_id"),
                )
            elif action_name == "submit_technology_war":
                action = SubmitTechnologyWar(
                    tuple(row["technology_ids"]), recorded_blue_loss())
            elif action_name == "discard_military_card":
                action = DiscardMilitaryCard(row["instance_id"])
            elif action_name == "play_tactic":
                action = PlayTactic(row["instance_id"])
            elif action_name == "copy_tactic":
                action = CopyTactic(row["instance_id"])
            elif action_name == "use_wonder_ability":
                action = UseWonderAbility(row["wonder_id"])
            elif action_name == "exchange_wonder_tokens":
                action = ExchangeWonderTokens(row["wonder_id"], row["tokens"], recorded_gain("resource_gain"))
            elif action_name == "choose_boudica_reward":
                action = ChooseBoudicaReward(row["reward"], recorded_gain("gain") if "gain" in row else None)
            elif action_name == "choose_saladin_bonus":
                action = ChooseSaladinBonus(row["bonus"])
            elif action_name == "choose_churchill_benefit":
                action = ChooseChurchillBenefit(row["benefit"])
            elif action_name == "develop_technology":
                action = DevelopTechnology(row["technology_id"], row.get("use_gutenberg", False),
                                           row.get("use_jobs", False))
            elif action_name == "change_government":
                action = ChangeGovernment(
                    row["technology_id"], bool(row["revolution"]), row.get("use_jobs", False),
                )
            elif action_name == "play_leader":
                action = PlayLeader(row["leader_id"], row.get("homer_wonder_id"),
                                    recorded_blue_loss(), row.get("use_hammurabi", False))
            elif action_name == "return_blue_tokens":
                action = ReturnBlueTokens(recorded_blue_loss())
            elif action_name == "play_action_card":
                action = PlayActionCard(row["card_id"])
            elif action_name == "play_build_action_card":
                action = PlayBuildActionCard(
                    row["card_id"], row["technology_id"],
                    row["resource_cost"], payment,
                )
            elif action_name == "play_upgrade_action_card":
                action = PlayUpgradeActionCard(
                    row["card_id"], row["source_id"], row["target_id"],
                    row["resource_cost"], payment,
                )
            elif action_name == "play_population_action_card":
                action = PlayPopulationActionCard(
                    row["card_id"], row["food_cost"], payment,
                    recorded_gain("food_gain"),
                )
            elif action_name == "play_stored_goods_action_card":
                action = PlayStoredGoodsActionCard(
                    row["card_id"], recorded_gain("food_gain"),
                    recorded_gain("resource_gain"),
                )
            elif action_name == "play_reserve_action_card":
                action = PlayReserveActionCard(
                    row["card_id"], row["gain_kind"], row["amount"],
                    recorded_gain("gain"),
                )
            elif action_name == "play_technology_action_card":
                action = PlayTechnologyActionCard(
                    row["card_id"], row["technology_id"],
                    row["science_cost"], row["science_gain"],
                    row.get("use_jobs", False),
                )
            elif action_name == "play_wonder_action_card":
                action = PlayWonderActionCard(
                    row["card_id"], row["wonder_id"],
                    row["resource_cost"], payment,
                    recorded_gain("food_gain") if "food_gain" in row else None,
                )
            elif action_name == "build_wonder":
                action = BuildWonder(
                    row["wonder_id"], row["stages"],
                    row["resource_cost"], payment,
                    row.get("target_player_id"),
                    recorded_gain("food_gain") if "food_gain" in row else None,
                )
            elif action_name == "increase_population":
                action = IncreasePopulation(payment)
            elif action_name == "build":
                action = Build(row["technology_id"], payment, row.get("use_gutenberg", False))
            elif action_name == "upgrade":
                action = Upgrade(row["source_id"], row["target_id"], payment,
                                 row.get("use_gutenberg", False), row.get("use_bach", False))
            elif action_name == "destroy":
                action = Destroy(row["technology_id"])
            elif action_name == "build_military_unit":
                action = BuildMilitaryUnit(row["technology_id"], payment)
            elif action_name == "recruit_with_barbarossa":
                action = RecruitWithBarbarossa(row["technology_id"], TokenPayment(tuple(
                    (str(key), int(count)) for key, count in row["food_payment"])), payment)
            elif action_name == "upgrade_military_unit":
                action = UpgradeMilitaryUnit(
                    row["source_id"], row["target_id"], payment,
                )
            elif action_name == "disband_military_unit":
                action = DisbandMilitaryUnit(row["technology_id"])
            else:
                raise ValueError(f"unknown recorded action: {action_name}")
            # Schema 2 records made before politics had no explicit skip action.
            if game.phase == "olympics_decision" and not isinstance(action, (HoldOlympics, SkipOlympics)):
                game.apply(game.current_player, SkipOlympics())
            if game.phase == "fleming_peek" and not isinstance(action, (PeekFlemingHand, SkipFlemingPeek)):
                game.apply(game.current_player, SkipFlemingPeek())
            if game.phase == "political_action" and not isinstance(action, (SkipPoliticalAction, RemoveAlexander, UseCatherineAbility, ColonizeWithColumbus, PrepareEvent, DeclareAggression, DeclareWar, OfferPact, CancelPact)):
                game.apply(game.current_player, SkipPoliticalAction())
            game.apply(row["player_id"], action)
        return game
