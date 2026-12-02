"""Physical player state, independent of rendering and agent decisions.

This layer owns worker technologies, exact blue-token payments, and the basic
civil actions that mutate a player board. Card effects, tactics and full
production settlement belong to later rule work.
"""

from dataclasses import dataclass, field
from tta.cards.military.colonies import COLONY_EFFECTS
from copy import deepcopy

from tta.cards.civil.age_a import (
    AGRICULTURE, BRONZE, DESPOTISM, PHILOSOPHY, RELIGION, WARRIORS,
)
from tta.cards.models import (
    CIVIL_WORKER_TECHNOLOGY_KINDS,
    MILITARY_UNIT_TECHNOLOGY_KINDS,
    SPECIAL_TECHNOLOGY_KINDS,
    URBAN_BUILDING_KINDS,
    TechnologyDefinition,
    TechnologyKind,
)


@dataclass(frozen=True)
class TokenPayment:
    """A deterministic blue-token layout after paying food or resources.

    More than one layout can pay the same cost. Keeping the result in the
    action preserves choices that affect storage and later corruption.
    """

    final_tokens: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class TokenGain:
    """A chosen blue-token layout after gaining food or resources."""

    final_tokens: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class BlueTokenLoss:
    """Physical tokens returned to the box, not resources paid to the bank."""

    from_bank: int
    from_technologies: tuple[tuple[str, int], ...] = ()


class BoardRuleError(ValueError):
    """The requested player-board mutation is illegal in the current state."""


COMPLETED_WONDER_EFFECTS = {
    "manhattan_project": {"strength": 13},
    "louvre_museum": {"culture_production": 2, "retain_stage_tokens": 1,
                      "culture_per_retained_token": 1, "ore_per_retained_token": 2},
    "harvard_college": {"culture_production": 1, "science_production": 3,
                        "new_action_card_per_turn": 1},
    "statue_of_liberty": {"yellow_tokens": 3, "culture_per_government_age": 1},
    "ocean_liner_service": {"free_population_per_turn": 1},
    "kremlin": {"culture_production": 2, "happiness": -1,
                "civil_actions": 1, "military_actions": 1},
    "eiffel_tower": {"culture_production": 4, "happiness": 1},
    "transcontinental_railroad": {"strength": 5, "extra_mine_production_tokens": 1},
    "suez_canal": {"ore_per_colony": 1},
    "silk_road": {"culture_production": 2, "science_production": 1,
                  "first_action_card_bonus": 1},
    "himeji_castle": {"culture_production": 2, "strength": 2},
    "machu_picchu": {"blue_tokens": 1, "extra_early_production_tokens": 1},
    "forbidden_city": {"civil_actions": 1, "ignored_discontent_workers": 2},
    "st_peters_basilica": {
        "culture_production": 2, "happiness": 1,
        "happiness_per_other_source": 1,
    },
    "taj_mahal": {"culture_production": 3, "blue_tokens": 1},
    "great_wall": {
        "culture_production": 1, "happiness": 1,
        "strength_per_infantry_unit": 1, "strength_per_artillery_unit": 1,
    },
    "universitas_carolina": {"culture_production": 1, "science_production": 2},
    "pyramids": {"civil_actions": 1},
    "library_of_alexandria": {
        "science_production": 1,
        "culture_production": 1,
        "civil_hand_limit": 1,
        "military_hand_limit": 1,
    },
    "colossus": {"strength": 2, "colonization_bonus": 1},
    "hanging_gardens": {"culture_production": 1, "happiness": 2},
    "stonehenge": {"culture_production": 1, "happiness": 1},
    "roman_roads": {"yellow_tokens": 1, "blue_tokens": 1},
    "acropolis": {
        "culture_production": 1, "strength": 1,
        "urban_building_limit": 1, "government_discount_per_building": 1,
    },
    "colosseum": {
        "military_actions": 1,
        "happiness": 1,
        "colosseum_research": 1,
    },
}

WONDER_COMPLETION_EFFECTS = {
    "united_nations": {"culture_per_largest_wonder_special_urban_count": 4},
    "manhattan_project": {"culture_per_science_production": 1},
    "internet": {"culture_per_urban_science_culture_strength": 1},
    "hollywood": {"culture_per_theater_library_production": 2},
    "first_space_flight": {"culture_per_technology_level": 1},
    "fast_food_chains": {"culture_per_farm_mine_worker": 2,
                         "culture_per_urban_military_worker": 1},
}

WONDER_STAGE_EFFECTS = {
    "international_red_cross": {"culture_per_stage": 6},
    "stonehenge": {"science_per_printed_cost": 1},
}

LEADER_EFFECTS = {
    "ian_fleming": {"culture_per_best_library_theater_level": 1},
    "pierre_de_coubertin": {"culture_per_arena_worker": 2},
    "nelson_mandela": {"civil_actions": 1, "culture_production": 2,
                        "culture_per_excess_happiness_on_turn_end": 1},
    "steve_jobs": {"happiness_per_best_lab_level": 1,
                   "culture_per_paid_ore_on_research": 4},
    "marlene_dietrich": {"culture_per_top_theater_worker": 1,
                         "happiness_per_top_theater_worker": 1},
    "marie_curie_sklodowska": {"science_per_best_mine_level": 1,
                                 "strength_per_best_lab_level": 1,
                                 "culture_per_higher_mine_lab_level": 1},
    "charlie_chaplin": {"happiness": 2, "extra_top_theater_worker_culture": 1},
    "albert_einstein": {"science_per_best_lab_library_level": 1,
                        "culture_per_technology_developed": 3},
    "sid_meier": {"culture_per_lab_level": 1,
                  "science_reduction_per_lab_worker": 1},
    "bill_gates": {"ore_per_lab_level": 1,
                   "culture_per_lab_ore_on_removal_or_game_end": 1},
    "mahatma_gandhi": {"culture_production": 2},
    "alfred_nobel": {"strength": 2, "science_production": 2,
                     "civil_actions_refunded_on_replacement": 0},
    "james_watt": {"farm_mine_discount_age_2": 2,
                   "farm_mine_discount_age_3": 4,
                   "culture_per_best_farm_mine_on_removal": 1},
    "maria_theresa": {"science_culture_per_new_worker": 1},
    "charles_darwin": {"temple_happiness_reduction": 1,
                        "culture_per_lab_library_worker": 1,
                        "technology_take_discount": 1},
    "antoni_gaudi": {"urban_research_discount_per_other_type": 1,
                      "culture_per_top_urban_type": 1},
    "catherine_the_great": {"culture_production": 2, "military_actions": 1},
    "johann_sebastian_bach": {"culture_production": 2,
                               "culture_per_theater_worker": 1,
                               "theater_research_discount": 2},
    "maximilien_robespierre": {"military_actions": 1,
                                "revolution_uses_military_actions": 1,
                                "culture_on_revolution": 3},
    "isaac_newton": {"science_per_best_lab_library_level": 1,
                     "civil_actions_refunded_per_technology_developed": 1},
    "william_shakespeare": {"happiness": 1, "opposite_urban_research_discount": 3,
                            "opposite_urban_build_discount": 2,
                            "culture_per_library_theater_pair": 2},
    "napoleon_bonaparte": {"military_actions": 1, "strength_per_military_unit_type": 2},
    "johannes_gutenberg": {"restricted_civil_action": 1, "research_build_discount": 1,
                           "culture_per_restricted_action": 2},
    "jan_zizka": {"military_actions": 1},
    "eleanor_of_aquitaine": {"civil_actions_refunded_on_replacement": 3},
    "isabella_of_castile": {"ore_production": 1, "blue_tokens": 2},
    "joan_of_arc": {"culture_production": 1, "military_actions": 1, "strength_per_temple_government_happiness": 1},
    "michelangelo": {"culture_per_urban_wonder_happiness": 1, "ignore_wonder_surcharge": 1, "ore_per_wonder_taken": 1},
    "leonardo_da_vinci": {"science_per_best_lab_library_level": 1, "ore_per_technology_developed": 1},
    "genghis_khan": {"culture_per_strongest_turn": 3},
    "hippocrates": {"future_yellow_tokens_per_turn": 1, "future_yellow_token_limit": 3},
    "moses": {"population_food_discount": 1},
    "homer": {"happiness": 1, "military_resources_per_turn": 1},
    "alexander": {"strength_per_military_unit": 1},
    "aristotle": {"science_per_technology_taken": 1},
    "julius_caesar": {"strength": 1, "military_actions": 1},
    "hammurabi": {"civil_action_conversion": 1},
    "ashoka": {"ore_hand_color_threshold": 2, "food_hand_color_threshold": 3},
    "cleopatra": {"construction_resources_per_phase": 1},
    "confucius": {"science_on_removal": 1},
    "sun_tzu": {"strength": 1},
}

WONDER_AGE_PRODUCTION = {
    "roman_roads": {
        1: {"ore": 1},
        2: {"science_production": 1},
        3: {"culture_production": 2},
        4: {"culture_production": 2},
    },
}


@dataclass
class TechnologyState:
    card: TechnologyDefinition
    workers: int = 0
    blue_tokens: int = 0
    source_card_instance: str | None = None
    science_paid: int = 0


@dataclass(frozen=True)
class _HappinessSource:
    """A card, or identical worker buildings, before source-based bonuses."""

    happiness: int
    count: int = 1
    amplifiable: bool = True
    kind: str = "other"
    technology_kind: TechnologyKind | None = None


@dataclass
class PlayerBoard:
    player_id: int
    technologies: dict[str, TechnologyState]
    government: TechnologyDefinition = DESPOTISM
    government_source_card_instance: str | None = None
    yellow_bank: int = 18
    yellow_tokens_out_of_game: int = 0
    # Stored outside the bank; persists after Hippocrates leaves play.
    future_yellow_tokens: int = 0
    blue_bank: int = 16
    worker_pool: int = 1
    science: int = 0
    culture: int = 0
    available_civil_actions: int = 0
    hammurabi_used_this_turn: bool = False
    gutenberg_used_this_turn: bool = False
    bach_used_this_turn: bool = False
    churchill_used_this_turn: bool = False
    temporary_military_science: int = 0
    saladin_bonus: str | None = None
    available_military_actions: int = 0
    pact_military_actions: int = 0
    pact_strength: int = 0
    pact_colonization_bonus: int = 0
    pact_blue_tokens: int = 0
    # References to future per-game card instances, not indices in a deck.
    civil_hand: list[str] = field(default_factory=list)
    military_hand: list[str] = field(default_factory=list)
    colonies: list[str] = field(default_factory=list)
    colony_card_ids: dict[str, str] = field(default_factory=dict)
    unfinished_wonder: str | None = None
    unfinished_wonder_progress: int = 0
    completed_wonders: list[str] = field(default_factory=list)
    wonder_blue_tokens: dict[str, int] = field(default_factory=dict)
    wonder_abilities_used_this_turn: set[str] = field(default_factory=set)
    destroyed_wonders: set[str] = field(default_factory=set)
    # Instance -> printed card ID; ownership remains solely in completed_wonders.
    wonder_card_ids: dict[str, str] = field(default_factory=dict)
    leader: str | None = None
    leader_card_id: str | None = None
    catherine_used_this_game: bool = False
    leader_replaced_this_turn: bool = False
    technologies_developed_this_turn: int = 0
    leader_military_resources: int = 0
    leader_construction_resources: int = 0
    wonder_attached_leaders: dict[str, str] = field(default_factory=dict)
    leader_ages_taken: set[int] = field(default_factory=set)
    action_cards_taken_this_turn: set[str] = field(default_factory=set)
    kidnapped_cards_this_turn: set[str] = field(default_factory=set)
    action_card_bonus_used_this_turn: bool = False
    temporary_military_resources: int = 0
    temporary_military_actions: int = 0
    hybrid_war_happiness_penalty: int = 0
    assisted_red_cross_this_turn: bool = False

    @classmethod
    def initial(cls, player_id: int, *, turn_order: int) -> "PlayerBoard":
        """Start of the first round; turn_order is 0-based from the starter.

        Match creation will enforce 2–4 participants. Player ID and turn order
        are independent, so a nonzero seat can be the starting player.
        """
        if type(turn_order) is not int or not 0 <= turn_order < 4:
            raise ValueError("turn_order must be an integer from 0 to 3")
        placement = (
            (WARRIORS, 1), (AGRICULTURE, 2), (BRONZE, 2),
            (PHILOSOPHY, 1), (RELIGION, 0),
        )
        return cls(
            player_id=player_id,
            technologies={card.id: TechnologyState(card, workers)
                          for card, workers in placement},
            available_civil_actions=turn_order + 1,
        )

    @property
    def food(self) -> int:
        return sum(t.blue_tokens * t.card.food for t in self.technologies.values())

    @property
    def ore(self) -> int:
        return sum(t.blue_tokens * t.card.ore for t in self.technologies.values())

    def _worker_yield(self, attribute: str) -> int:
        return sum(t.workers * getattr(t.card, attribute)
                   for t in self.technologies.values())

    def _continuous_bonus(self, attribute: str) -> int:
        return sum(
            getattr(t.card, attribute)
            for t in self.technologies.values()
            if t.card.kind in SPECIAL_TECHNOLOGY_KINDS
        )

    def _completed_wonder_bonus(self, attribute: str) -> int:
        return sum(
            self.completed_wonder_effects(instance_id).get(attribute, 0)
            for instance_id in self.completed_wonders
        )

    def completed_wonder_effects(self, instance_id: str) -> dict[str, int]:
        if instance_id in self.destroyed_wonders:
            return {"culture_production": 2}
        return COMPLETED_WONDER_EFFECTS.get(self.wonder_card_ids.get(instance_id), {})

    @property
    def action_card_bonus(self) -> int:
        """First action card since activation this turn; Silk Road starts at stage one."""
        if self.action_card_bonus_used_this_turn:
            return 0
        partial = (self.unfinished_wonder is not None
                   and self.wonder_card_ids.get(self.unfinished_wonder) == "silk_road"
                   and self.unfinished_wonder_progress >= 1)
        return max(int(partial), self._completed_wonder_bonus("first_action_card_bonus"))

    def _leader_bonus(self, attribute: str) -> int:
        return (LEADER_EFFECTS.get(self.leader_card_id, {}).get(attribute, 0)
                if self.leader is not None else 0)

    @property
    def hammurabi_conversion_available(self) -> bool:
        return (self._leader_bonus("civil_action_conversion") > 0
                and not self.hammurabi_used_this_turn
                and self.available_military_actions > 0)

    def can_pay_civil_actions(self, cost: int = 1) -> bool:
        """Check real white points plus one optional, red-backed leader point."""
        return (type(cost) is int and cost >= 0
                and cost <= self.available_civil_actions
                + int(self.hammurabi_conversion_available))

    def spend_civil_actions(self, cost: int = 1, *, use_hammurabi: bool = False) -> None:
        """Prefer white points except for an explicit leader-appointment conversion."""
        if not self.can_pay_civil_actions(cost):
            raise BoardRuleError("no civil action available")
        if use_hammurabi and (cost != 1 or not self.hammurabi_conversion_available):
            raise BoardRuleError("Hammurabi conversion is not available")
        if use_hammurabi or cost > self.available_civil_actions:
            self.available_military_actions -= 1
            self.hammurabi_used_this_turn = True
            cost -= 1
        self.available_civil_actions -= cost

    @property
    def can_revolt(self) -> bool:
        if self._leader_bonus("revolution_uses_military_actions"):
            return (self.available_military_actions - self.temporary_military_actions
                    == self.base_military_actions)
        return self.available_civil_actions == self.base_civil_actions

    def can_use_gutenberg(self, kind: TechnologyKind) -> bool:
        return (kind in {TechnologyKind.LAB, TechnologyKind.LIBRARY}
                and self._leader_bonus("restricted_civil_action") > 0
                and not self.gutenberg_used_this_turn)

    def gutenberg_civil_cost(self, kind: TechnologyKind, use_gutenberg: bool,
                            normal_cost: int = 1) -> int:
        if type(use_gutenberg) is not bool or type(normal_cost) is not int or normal_cost < 0:
            raise BoardRuleError("invalid Gutenberg action cost")
        if use_gutenberg and not self.can_use_gutenberg(kind):
            raise BoardRuleError("Gutenberg action is not available")
        return max(0, normal_cost - int(use_gutenberg))

    def finish_gutenberg_action(self, use_gutenberg: bool) -> None:
        if use_gutenberg:
            self.gutenberg_used_this_turn = True
            self.culture += self._leader_bonus("culture_per_restricted_action")

    def leader_hand_production(self, color_count: int, attribute: str) -> int:
        """Flat production bonus determined by the current civil hand."""
        threshold = self._leader_bonus(f"{attribute}_hand_color_threshold")
        return int(threshold > 0 and color_count >= threshold)

    def on_technology_taken_from_row(self) -> None:
        """Resolve immediate leader rewards after a successful row acquisition."""
        self.science += self._leader_bonus("science_per_technology_taken")

    @property
    def leader_replacement_refund(self) -> int:
        return LEADER_EFFECTS.get(self.leader_card_id, {}).get(
            "civil_actions_refunded_on_replacement", 1)

    def appoint_leader(
        self, instance_id: str, card_id: str, *, homer_wonder: str | None = None,
        blue_loss: BlueTokenLoss | None = None,
        use_hammurabi: bool = False,
    ) -> str | None:
        if not self.can_pay_civil_actions():
            raise BoardRuleError("no civil action available")
        blue_loss = self._resolve_leader_blue_loss(blue_loss)
        replaced = self.leader
        replacement_refund = self.leader_replacement_refund
        civil_actions_before = self.base_civil_actions
        military_actions_before = self.base_military_actions
        if homer_wonder is not None:
            if (self.leader_card_id != "homer" or replaced is None
                    or homer_wonder not in self.completed_wonders
                    or homer_wonder in self.wonder_attached_leaders):
                raise BoardRuleError("invalid Homer wonder attachment")
        self.spend_civil_actions(use_hammurabi=use_hammurabi)
        self._on_leader_removed(blue_loss)
        self.leader = instance_id
        self.leader_card_id = card_id
        self.saladin_bonus = None
        self.blue_bank += self._leader_bonus("blue_tokens")
        if replaced is not None:
            self.leader_replaced_this_turn = True
        self.leader_military_resources = self._leader_bonus("military_resources_per_turn")
        self.leader_construction_resources = self._leader_bonus("construction_resources_per_phase")
        self._adjust_leader_civil_actions(civil_actions_before)
        if homer_wonder is not None:
            self.wonder_attached_leaders[homer_wonder] = replaced
        elif replaced is not None:
            self.available_civil_actions = min(
                self.base_civil_actions,
                self.available_civil_actions + replacement_refund,
            )
        self._adjust_leader_military_actions(military_actions_before)
        return replaced

    def lose_leader(self, *, blue_loss: BlueTokenLoss | None = None) -> str | None:
        blue_loss = self._resolve_leader_blue_loss(blue_loss)
        removed = self.leader
        military_actions_before = self.base_military_actions
        self._on_leader_removed(blue_loss)
        self.leader = None
        self.leader_card_id = None
        self.saladin_bonus = None
        self.available_civil_actions = min(self.available_civil_actions, self.base_civil_actions)
        self.leader_military_resources = 0
        self.leader_construction_resources = 0
        self._adjust_leader_military_actions(military_actions_before)
        return removed

    def _resolve_leader_blue_loss(self, blue_loss: BlueTokenLoss | None) -> BlueTokenLoss | None:
        amount = self._leader_bonus("blue_tokens")
        if amount:
            if blue_loss is None and self.blue_bank >= amount:
                blue_loss = BlueTokenLoss(amount)
            if blue_loss is None or blue_loss not in self.blue_token_loss_plans(amount):
                raise BoardRuleError("leader removal requires a valid blue-token return choice")
        elif blue_loss is not None:
            raise BoardRuleError("this leader has no blue tokens to return")
        return blue_loss

    def _on_leader_removed(self, blue_loss: BlueTokenLoss | None = None) -> None:
        """Resolve the outgoing leader's reward before clearing its identity."""
        self.science += self._leader_bonus("science_on_removal")
        self.culture += (self._leader_bonus("culture_per_best_farm_mine_on_removal")
                         * self.best_single_farm_mine_production())
        self.score_active_leader_at_game_end()
        if blue_loss is not None:
            self.apply_blue_token_loss(self._leader_bonus("blue_tokens"), blue_loss)

    def score_active_leader_at_game_end(self) -> None:
        """Resolve printed end-game scoring without removing the active leader."""
        self.culture += (self._leader_bonus("culture_per_lab_ore_on_removal_or_game_end")
                         * self.bill_gates_lab_ore_production)

    def _adjust_leader_military_actions(self, previous_total: int) -> None:
        delta = self.base_military_actions - previous_total
        if delta > 0:
            self.available_military_actions += delta
        elif delta < 0:
            # Return spent tokens first; temporary action-card points stay.
            self.available_military_actions = min(
                self.available_military_actions,
                self.base_military_actions + self.temporary_military_actions,
            )

    def _adjust_leader_civil_actions(self, previous_total: int) -> None:
        delta = self.base_civil_actions - previous_total
        self.available_civil_actions = max(
            0, min(self.base_civil_actions, self.available_civil_actions + delta),
        )

    def start_leader_turn(self) -> None:
        """Refresh own-turn leader allowances at the start of the owner's turn."""
        gain = self._leader_bonus("future_yellow_tokens_per_turn")
        if gain:
            self.future_yellow_tokens = min(
                self._leader_bonus("future_yellow_token_limit"),
                self.future_yellow_tokens + gain,
            )
        self.hammurabi_used_this_turn = False
        self.gutenberg_used_this_turn = False
        self.bach_used_this_turn = False
        self.churchill_used_this_turn = False
        self.leader_military_resources = self._leader_bonus("military_resources_per_turn")

    def on_turn_end(self, *, among_strongest: bool) -> None:
        """Turn-end rewards are not production and also apply during uprising."""
        if among_strongest:
            self.culture += self._leader_bonus("culture_per_strongest_turn")
        self.culture += (self._leader_bonus("culture_per_excess_happiness_on_turn_end")
                         * max(0, self.base_happiness - self.required_happiness))

    def choose_churchill_benefit(self, benefit: str) -> None:
        if (self.leader_card_id != "winston_churchill"
                or self.churchill_used_this_turn
                or benefit not in {"culture", "military"}):
            raise BoardRuleError("Churchill benefit is unavailable")
        self.churchill_used_this_turn = True
        if benefit == "culture":
            self.culture += 3
        else:
            self.temporary_military_science += 3
            self.temporary_military_resources += 3

    def can_afford_research(self, technology: TechnologyDefinition, cost: int) -> bool:
        temporary = (self.temporary_military_science
                     if technology.kind in MILITARY_UNIT_TECHNOLOGY_KINDS else 0)
        return self.science + temporary >= cost

    def choose_saladin_bonus(self, bonus: str) -> None:
        if self.leader_card_id != "saladin" or bonus not in {"strength", "civil_actions"}:
            raise BoardRuleError("invalid Saladin bonus")
        self.saladin_bonus = bonus

    @property
    def military_resource_budget(self) -> int:
        return self.temporary_military_resources + self.leader_military_resources

    def start_leader_action_phase(self) -> None:
        self.leader_construction_resources = self._leader_bonus("construction_resources_per_phase")

    def construction_resource_use(self, cost: int,
                                  kind: TechnologyKind | None = None) -> int:
        """Mandatory temporary ore after discounts; None denotes an ore wonder."""
        if kind is not None and kind not in URBAN_BUILDING_KINDS:
            return 0
        return min(max(0, cost), self.leader_construction_resources)

    def construction_resource_cost(self, cost: int,
                                   kind: TechnologyKind | None = None) -> int:
        return cost - self.construction_resource_use(cost, kind)

    def spend_military_resources(self, amount: int) -> None:
        if type(amount) is not int or not 0 <= amount <= self.military_resource_budget:
            raise BoardRuleError("invalid temporary military resource spending")
        from_leader = min(amount, self.leader_military_resources)
        self.leader_military_resources -= from_leader
        self.temporary_military_resources -= amount - from_leader

    def wonder_age_production(self, age: int, attribute: str) -> int:
        return sum(
            WONDER_AGE_PRODUCTION.get(
                self.wonder_card_ids.get(instance_id), {},
            ).get(age, {}).get(attribute, 0)
            for instance_id in self.completed_wonders
            if instance_id not in self.destroyed_wonders
        )

    @property
    def base_food_production(self) -> int:
        """Gross output before consumption, supply limits and card effects."""
        return self._worker_yield("food") + self._production_bonus_value(TechnologyKind.FARM)

    @property
    def leader_ore_production(self) -> int:
        return (self._leader_bonus("ore_production")
                + self.bill_gates_lab_ore_production)

    @property
    def bill_gates_lab_ore_production(self) -> int:
        return self._leader_bonus("ore_per_lab_level") * sum(
            state.workers * state.card.age
            for state in self.technologies.values()
            if state.card.kind == TechnologyKind.LAB
        )

    @property
    def base_ore_production(self) -> int:
        return (self._worker_yield("ore") + self.government.ore_production
                + self.leader_ore_production
                + self._production_bonus_value(TechnologyKind.MINE)
                + len(self.colonies) * self._completed_wonder_bonus("ore_per_colony"))

    def _production_target(self, kind: TechnologyKind,
                           max_age: int | None = None) -> TechnologyState | None:
        """Highest occupied card of a kind, optionally restricted to early ages."""
        return max(
            (state for state in self.technologies.values()
             if state.card.kind == kind and state.workers > 0
             and (max_age is None or state.card.age <= max_age)),
            key=lambda state: (state.card.age, state.card.id), default=None,
        )

    def _highest_occupied_age(self, kind: TechnologyKind) -> int:
        target = self._production_target(kind)
        return target.card.age if target is not None else 0

    def _production_token_bonuses(self, kind: TechnologyKind) -> dict[str, int]:
        """Combine bonuses per technology; each effect grants tokens, not workers."""
        if kind not in {TechnologyKind.FARM, TechnologyKind.MINE}:
            return {}
        effects = [("extra_early_production_tokens", 1)]
        if kind == TechnologyKind.MINE:
            effects.append(("extra_mine_production_tokens", None))
        bonuses: dict[str, int] = {}
        for attribute, max_age in effects:
            count = self._completed_wonder_bonus(attribute)
            target = self._production_target(kind, max_age) if count else None
            if target is not None:
                bonuses[target.card.id] = bonuses.get(target.card.id, 0) + count
        return bonuses

    def _production_bonus_value(self, kind: TechnologyKind) -> int:
        field = "food" if kind == TechnologyKind.FARM else "ore"
        return sum(count * getattr(self.technologies[card_id].card, field)
                   for card_id, count in self._production_token_bonuses(kind).items())

    def best_single_farm_mine_production(self) -> int:
        """Best occupied farm/mine worker, including bonuses on its technology."""
        production = []
        for kind, field in ((TechnologyKind.FARM, "food"), (TechnologyKind.MINE, "ore")):
            target = self._production_target(kind)
            if target is not None:
                extra_tokens = self._production_token_bonuses(kind).get(target.card.id, 0)
                production.append((1 + extra_tokens) * getattr(target.card, field))
        return max(production, default=0)

    @property
    def base_science_production(self) -> int:
        return max(0, self._worker_yield("science_production")
                   + self._urban_production_adjustment("science_production")
                   + self.government.science_production
                   + self._leader_bonus("science_production")
                   + self._continuous_bonus("science_production")
                   + self._completed_wonder_bonus("science_production")
                   + self._leader_bonus("science_per_best_mine_level")
                   * self._highest_occupied_age(TechnologyKind.MINE)
                   + self._leader_bonus("science_per_best_lab_library_level") * max(
                       (state.card.age for state in self.technologies.values()
                        if state.workers > 0 and state.card.kind in {TechnologyKind.LAB, TechnologyKind.LIBRARY}),
                       default=0))

    @property
    def base_culture_production(self) -> int:
        return (self._worker_yield("culture_production")
                + self._urban_production_adjustment("culture_production")
                + (self._urban_workers(TechnologyKind.LAB)
                   + self._urban_workers(TechnologyKind.LIBRARY))
                * self._leader_bonus("culture_per_lab_library_worker")
                + self._leader_bonus("culture_per_top_urban_type") * len({
                    state.card.kind for state in self.technologies.values()
                    if state.card.kind in URBAN_BUILDING_KINDS and state.workers > 0
                })
                + self._urban_workers(TechnologyKind.THEATER)
                * self._leader_bonus("culture_per_theater_worker")
                + self.library_theater_pairs * self._leader_bonus("culture_per_library_theater_pair")
                + self._leader_bonus("culture_production")
                + (len(self.colonies) + 1 if self.colonies
                   and self.leader_card_id == "james_cook" and self.leader is not None else 0)
                + self._leader_bonus("culture_per_higher_mine_lab_level") * max(
                    self._highest_occupied_age(TechnologyKind.MINE),
                    self._highest_occupied_age(TechnologyKind.LAB))
                + self.government.culture_production
                + self.government.age * self._completed_wonder_bonus("culture_per_government_age")
                + self._continuous_bonus("culture_production")
                + self._completed_wonder_bonus("culture_production")
                + self._leader_bonus("culture_per_urban_wonder_happiness") * sum(
                    max(0, self._effective_source_happiness(source)) * source.count
                    for source in self._happiness_sources() if source.kind in {"urban", "wonder"})
                + sum(self.wonder_blue_tokens.get(key, 0)
                      * self.completed_wonder_effects(key).get("culture_per_retained_token", 0)
                      for key in self.completed_wonders))

    @property
    def sid_meier_lab_culture_production(self) -> int:
        return self._leader_bonus("culture_per_lab_level") * sum(
            state.workers * state.card.age
            for state in self.technologies.values()
            if state.card.kind == TechnologyKind.LAB
        )

    @property
    def chaplin_theater_culture_production(self) -> int:
        target = max(
            (state for state in self.technologies.values()
             if state.card.kind == TechnologyKind.THEATER and state.workers > 0),
            key=lambda state: (state.card.age, state.card.id), default=None,
        )
        return (self._leader_bonus("extra_top_theater_worker_culture")
                * target.card.culture_production if target is not None else 0)

    @property
    def dietrich_top_theater_worker_count(self) -> int:
        top_age = self._highest_occupied_age(TechnologyKind.THEATER)
        return sum(state.workers for state in self.technologies.values()
                   if state.card.kind == TechnologyKind.THEATER
                   and state.card.age == top_age)

    @property
    def dietrich_theater_culture_production(self) -> int:
        return (self._leader_bonus("culture_per_top_theater_worker")
                * self.dietrich_top_theater_worker_count)

    @property
    def fleming_library_theater_culture_production(self) -> int:
        return (self._leader_bonus("culture_per_best_library_theater_level")
                * (self._highest_occupied_age(TechnologyKind.LIBRARY)
                   + self._highest_occupied_age(TechnologyKind.THEATER)))

    def _urban_production_adjustment(self, attribute: str) -> int:
        """Leader changes to workers' output, not to the shared printed cards."""
        if attribute == "science_production":
            return (-self._leader_bonus("science_reduction_per_lab_worker")
                    * self._urban_workers(TechnologyKind.LAB))
        if attribute == "culture_production":
            return (self.sid_meier_lab_culture_production
                    + self.chaplin_theater_culture_production
                    + self.dietrich_theater_culture_production
                    + self.fleming_library_theater_culture_production
                    + self._leader_bonus("culture_per_arena_worker")
                    * self._urban_workers(TechnologyKind.ARENA))
        if attribute == "strength":
            return (self._leader_bonus("strength_per_best_lab_level")
                    * self._highest_occupied_age(TechnologyKind.LAB))
        return 0

    @property
    def base_strength(self) -> int:
        """Current standing strength; excludes tactics and contextual modifiers."""
        return (self._worker_yield("strength") + self.government.strength
                + self._urban_production_adjustment("strength")
                + 2 * int(self.leader_card_id == "saladin" and self.saladin_bonus == "strength")
                + self._leader_bonus("strength")
                + self._leader_bonus("strength_per_temple_government_happiness") * sum(
                    max(0, self._effective_source_happiness(source)) * source.count
                    for source in self._happiness_sources()
                    if source.kind == "government" or source.technology_kind == TechnologyKind.TEMPLE)
                + self.military_unit_count * self._leader_bonus("strength_per_military_unit")
                + self.military_unit_type_count
                * self._leader_bonus("strength_per_military_unit_type")
                + self.count_military_units(TechnologyKind.INFANTRY)
                * self._completed_wonder_bonus("strength_per_infantry_unit")
                + self.count_military_units(TechnologyKind.ARTILLERY)
                * self._completed_wonder_bonus("strength_per_artillery_unit")
                + self._continuous_bonus("strength")
                + self._completed_wonder_bonus("strength") + self.pact_strength
                + self._colony_bonus("strength"))

    @property
    def military_unit_count(self) -> int:
        return self.count_military_units()

    @property
    def military_unit_type_count(self) -> int:
        return len({state.card.kind for state in self.technologies.values()
                    if state.card.kind in MILITARY_UNIT_TECHNOLOGY_KINDS and state.workers > 0})

    def count_military_units(self, kind: TechnologyKind | None = None) -> int:
        """Count workers, optionally restricted to one military unit type."""
        return sum(state.workers for state in self.technologies.values()
                   if state.card.kind in MILITARY_UNIT_TECHNOLOGY_KINDS
                   and (kind is None or state.card.kind == kind))

    def _happiness_sources(self) -> list[_HappinessSource]:
        sources = [
            _HappinessSource(self.government.happiness, kind="government"),
            _HappinessSource(self._leader_bonus("happiness")),
            _HappinessSource(self._leader_bonus("happiness_per_best_lab_level")
                             * self._highest_occupied_age(TechnologyKind.LAB)),
        ]
        for instance_id in self.colonies:
            happiness = COLONY_EFFECTS.get(self.colony_card_ids.get(instance_id), {}).get("happiness", 0)
            if happiness:
                sources.append(_HappinessSource(happiness, kind="colony"))
        top_theater_age = self._highest_occupied_age(TechnologyKind.THEATER)
        for state in self.technologies.values():
            count = 1 if state.card.kind in SPECIAL_TECHNOLOGY_KINDS else state.workers
            happiness = state.card.happiness
            if state.card.kind == TechnologyKind.THEATER and state.card.age == top_theater_age:
                happiness += self._leader_bonus("happiness_per_top_theater_worker")
            sources.append(_HappinessSource(happiness, count,
                                           kind="urban" if state.card.kind in URBAN_BUILDING_KINDS else "other",
                                           technology_kind=state.card.kind))
        # Homer and his target form one source, even after the wonder is destroyed.
        for instance_id in set(self.completed_wonders) | set(self.wonder_attached_leaders):
            happiness = (self.completed_wonder_effects(instance_id).get("happiness", 0)
                         if instance_id in self.completed_wonders else 0)
            happiness += int(instance_id in self.wonder_attached_leaders)
            sources.append(_HappinessSource(
                happiness,
                amplifiable=self.wonder_card_ids.get(instance_id) != "st_peters_basilica",
                kind="wonder",
            ))
        return sources

    @property
    def base_happiness(self) -> int:
        sources = self._happiness_sources()
        happiness = sum(self._effective_source_happiness(source) * source.count for source in sources)
        return min(8, max(0, happiness - self.hybrid_war_happiness_penalty))

    def _effective_source_happiness(self, source: _HappinessSource) -> int:
        happiness = source.happiness + (
            self._completed_wonder_bonus("happiness_per_other_source")
            if source.happiness > 0 and source.amplifiable else 0)
        if source.technology_kind == TechnologyKind.TEMPLE:
            happiness = max(0, happiness - self._leader_bonus("temple_happiness_reduction"))
        return happiness

    @property
    def wonder_card_surcharge(self) -> int:
        return 0 if self._leader_bonus("ignore_wonder_surcharge") else len(self.completed_wonders)

    def technology_take_card_cost(self, row_cost: int) -> int:
        """Leader-adjusted civil action cost of taking a technology from the row."""
        return max(1, row_cost - self._leader_bonus("technology_take_discount"))

    def on_wonder_taken_from_row(self) -> None:
        ore = self._leader_bonus("ore_per_wonder_taken")
        if ore:
            self.apply_gain(TechnologyKind.MINE, ore, self.gain_plans(TechnologyKind.MINE, ore)[0])

    @property
    def base_civil_actions(self) -> int:
        return (self.government.civil_actions
                + self._leader_bonus("civil_actions")
                + int(self.leader_card_id == "saladin" and self.saladin_bonus == "civil_actions")
                + self._continuous_bonus("civil_actions")
                + self._completed_wonder_bonus("civil_actions")
                + self._colony_bonus("civil_actions"))

    @property
    def civil_hand_limit(self) -> int:
        return (self.base_civil_actions
                + self._completed_wonder_bonus("civil_hand_limit"))

    @property
    def military_hand_limit(self) -> int:
        return (self.base_military_actions
                + self._completed_wonder_bonus("military_hand_limit"))

    def complete_wonder(self, instance_id: str) -> None:
        if instance_id in self.completed_wonders:
            raise BoardRuleError("wonder is already completed")
        civil_actions_before = self.base_civil_actions
        military_actions_before = self.base_military_actions
        self.completed_wonders.append(instance_id)
        effects = COMPLETED_WONDER_EFFECTS.get(
            self.wonder_card_ids.get(instance_id), {},
        )
        self.yellow_bank += effects.get("yellow_tokens", 0)
        self.blue_bank += effects.get("blue_tokens", 0)
        self.available_civil_actions += self.base_civil_actions - civil_actions_before
        self.available_military_actions += (
            self.base_military_actions - military_actions_before)
        self._on_wonder_completed(instance_id)

    def _on_wonder_completed(self, instance_id: str) -> None:
        """One-off completion rewards, never continuous production bonuses."""
        effects = WONDER_COMPLETION_EFFECTS.get(self.wonder_card_ids.get(instance_id), {})
        self.culture += effects.get("culture_per_largest_wonder_special_urban_count", 0) * max(
            len(self.completed_wonders),
            sum(state.card.kind in SPECIAL_TECHNOLOGY_KINDS for state in self.technologies.values()),
            len({state.card.kind for state in self.technologies.values()
                 if state.card.kind in URBAN_BUILDING_KINDS and state.workers > 0}),
        )
        self.culture += effects.get("culture_per_science_production", 0) * self.base_science_production
        self.culture += effects.get("culture_per_technology_level", 0) * (
            self.government.age + sum(state.card.age for state in self.technologies.values())
        )
        self.culture += effects.get("culture_per_theater_library_production", 0) * (
            sum(state.workers * state.card.culture_production
                for state in self.technologies.values()
            if state.card.kind in {TechnologyKind.THEATER, TechnologyKind.LIBRARY})
            + self.chaplin_theater_culture_production
            + self.dietrich_theater_culture_production
            + self.fleming_library_theater_culture_production
        )
        self.culture += effects.get("culture_per_urban_science_culture_strength", 0) * (
            sum(state.workers * (state.card.science_production
                                 + state.card.culture_production + state.card.strength)
                for state in self.technologies.values()
                if state.card.kind in URBAN_BUILDING_KINDS)
            + self._urban_production_adjustment("science_production")
            + self._urban_production_adjustment("culture_production")
            + self._urban_production_adjustment("strength")
        )
        self.culture += sum(
            state.workers * (
                effects.get("culture_per_farm_mine_worker", 0)
                if state.card.kind in {TechnologyKind.FARM, TechnologyKind.MINE}
                else effects.get("culture_per_urban_military_worker", 0)
                if state.card.kind in URBAN_BUILDING_KINDS | MILITARY_UNIT_TECHNOLOGY_KINDS
                else 0
            ) for state in self.technologies.values()
        )

    def wonder_token_exchange_gains(self, instance_id: str, tokens: int) -> tuple[TokenGain, ...]:
        if (type(tokens) is not int or tokens < 1
                or instance_id not in self.completed_wonders
                or tokens > self.wonder_blue_tokens.get(instance_id, 0)):
            return ()
        amount = tokens * self.completed_wonder_effects(instance_id).get("ore_per_retained_token", 0)
        if not amount:
            return ()
        return self.gain_plans(TechnologyKind.MINE, amount, blue_bank=self.blue_bank + tokens)

    def exchange_wonder_tokens(self, instance_id: str, tokens: int, gain: TokenGain) -> None:
        if gain not in self.wonder_token_exchange_gains(instance_id, tokens):
            raise BoardRuleError("invalid wonder-token exchange")
        amount = tokens * self.completed_wonder_effects(instance_id)["ore_per_retained_token"]
        self.wonder_blue_tokens[instance_id] -= tokens
        self.blue_bank += tokens
        self.apply_gain(TechnologyKind.MINE, amount, gain)

    def can_play_action_card(self, instance_id: str) -> bool:
        """Harvard exempts one newly acquired action card, not its normal costs."""
        return (instance_id not in self.action_cards_taken_this_turn
                or ("harvard_college" not in self.wonder_abilities_used_this_turn
                    and self._completed_wonder_bonus("new_action_card_per_turn") > 0))

    def can_use_wonder_ability(self, wonder_id: str) -> bool:
        return (wonder_id not in self.wonder_abilities_used_this_turn
                and self.yellow_bank > 0
                and any(self.wonder_card_ids.get(key) == wonder_id
                        and self.completed_wonder_effects(key).get("free_population_per_turn", 0)
                        for key in self.completed_wonders))

    def use_wonder_ability(self, wonder_id: str) -> None:
        """Free population from an eligible completed wonder; game owns phase checks."""
        if not self.can_use_wonder_ability(wonder_id):
            raise BoardRuleError("wonder ability is not available")
        self.receive_worker_from_yellow_bank()
        self.wonder_abilities_used_this_turn.add(wonder_id)

    def blue_token_loss_plans(self, amount: int) -> tuple[BlueTokenLoss, ...]:
        """Use bank tokens first; enumerate every farm/mine shortfall choice."""
        if type(amount) is not int or amount < 0:
            raise BoardRuleError("blue-token loss must be a nonnegative integer")
        from_bank = min(self.blue_bank, amount)
        shortfall = amount - from_bank
        states = sorted(
            (state for state in self.technologies.values()
             if state.card.kind in {TechnologyKind.FARM, TechnologyKind.MINE}
             and state.blue_tokens > 0),
            key=lambda state: state.card.id,
        )
        outcomes: list[BlueTokenLoss] = []

        def choose(index: int, remaining: int,
                   removals: tuple[tuple[str, int], ...]) -> None:
            if remaining == 0:
                outcomes.append(BlueTokenLoss(from_bank, removals))
                return
            if index == len(states):
                return
            state = states[index]
            for count in range(min(state.blue_tokens, remaining) + 1):
                choose(index + 1, remaining - count,
                       removals + ((state.card.id, count),) if count else removals)

        choose(0, shortfall, ())
        return tuple(outcomes)

    def apply_blue_token_loss(self, amount: int, loss: BlueTokenLoss) -> None:
        if (type(loss.from_bank) is not int
                or any(type(count) is not int for _, count in loss.from_technologies)
                or loss not in self.blue_token_loss_plans(amount)):
            raise BoardRuleError("invalid blue-token return choice")
        self.blue_bank -= loss.from_bank
        for technology_id, count in loss.from_technologies:
            self.technologies[technology_id].blue_tokens -= count

    def destroy_completed_wonder(
        self, instance_id: str, *, blue_loss: BlueTokenLoss | None = None,
    ) -> None:
        """Turn a completed wonder into ruins, retaining its completed record."""
        if instance_id not in self.completed_wonders:
            raise BoardRuleError("wonder is not completed")
        if instance_id in self.destroyed_wonders:
            raise BoardRuleError("wonder is already destroyed")
        effects = COMPLETED_WONDER_EFFECTS.get(
            self.wonder_card_ids.get(instance_id), {},
        )
        blue_amount = effects.get("blue_tokens", 0)
        if blue_loss is None:
            if self.blue_bank < blue_amount:
                raise BoardRuleError("wonder destruction requires a blue-token return choice")
            blue_loss = BlueTokenLoss(blue_amount)
        # Validate and resolve the choice before any other state is changed.
        self.apply_blue_token_loss(blue_amount, blue_loss)
        self.yellow_bank -= min(self.yellow_bank, effects.get("yellow_tokens", 0))
        self.destroyed_wonders.add(instance_id)
        # Return spent action tokens first, reducing available ones only if needed.
        self.available_civil_actions = min(self.available_civil_actions, self.base_civil_actions)
        self.available_military_actions = min(
            self.available_military_actions,
            self.base_military_actions + self.temporary_military_actions)

    @property
    def base_military_actions(self) -> int:
        return (self.government.military_actions
                + self._leader_bonus("military_actions")
                + self._continuous_bonus("military_actions")
                + self._completed_wonder_bonus("military_actions")
                + self.pact_military_actions + self._colony_bonus("military_actions"))

    def _colony_bonus(self, key: str) -> int:
        return sum(COLONY_EFFECTS.get(self.colony_card_ids.get(instance_id), {}).get(key, 0)
                   for instance_id in self.colonies)

    def effective_research_cost(self, technology: TechnologyDefinition) -> int:
        if technology.research_cost is None:
            raise BoardRuleError("technology cannot be researched")
        discount = (
            technology.age
            if (technology.kind in {
                TechnologyKind.INFANTRY, TechnologyKind.CAVALRY
            } and self._completed_wonder_bonus("colosseum_research") > 0)
            else 0
        )
        if technology.kind == TechnologyKind.GOVERNMENT:
            discount += self.urban_building_count * self._completed_wonder_bonus(
                "government_discount_per_building")
        if self._has_opposite_library_theater_workers(technology.kind):
            discount += self._leader_bonus("opposite_urban_research_discount")
        if technology.kind == TechnologyKind.THEATER:
            discount += self._leader_bonus("theater_research_discount")
        if technology.kind in URBAN_BUILDING_KINDS:
            discount += self._leader_bonus("urban_research_discount_per_other_type") * len({
                state.card.kind for state in self.technologies.values()
                if (state.card.kind in URBAN_BUILDING_KINDS
                    and state.card.kind != technology.kind and state.workers > 0)
            })
        discount += self._watt_farm_mine_discount(technology)
        return max(0, technology.research_cost - discount)

    def _watt_farm_mine_discount(self, technology: TechnologyDefinition) -> int:
        if technology.kind not in {TechnologyKind.FARM, TechnologyKind.MINE}:
            return 0
        return self._leader_bonus(f"farm_mine_discount_age_{technology.age}")

    def _urban_workers(self, kind: TechnologyKind) -> int:
        return sum(state.workers for state in self.technologies.values()
                   if state.card.kind == kind)

    @property
    def library_theater_pairs(self) -> int:
        return min(self._urban_workers(TechnologyKind.LIBRARY),
                   self._urban_workers(TechnologyKind.THEATER))

    def _has_opposite_library_theater_workers(self, kind: TechnologyKind) -> bool:
        opposite = {TechnologyKind.LIBRARY: TechnologyKind.THEATER,
                    TechnologyKind.THEATER: TechnologyKind.LIBRARY}.get(kind)
        return opposite is not None and self._urban_workers(opposite) > 0

    def _shakespeare_build_discount(self, kind: TechnologyKind) -> int:
        return (self._leader_bonus("opposite_urban_build_discount")
                if self._has_opposite_library_theater_workers(kind) else 0)

    @property
    def urban_building_count(self) -> int:
        return sum(state.workers for state in self.technologies.values()
                   if state.card.kind in URBAN_BUILDING_KINDS)

    @property
    def urban_building_limit(self) -> int | None:
        limit = self.government.urban_building_limit
        return (None if limit is None else
                limit + self._completed_wonder_bonus("urban_building_limit"))

    @property
    def colonization_bonus(self) -> int:
        return (self._continuous_bonus("colonization_bonus")
                + self._completed_wonder_bonus("colonization_bonus")
                + self.pact_colonization_bonus)

    @property
    def wonder_stages_per_action(self) -> int:
        return max(
            (t.card.wonder_stages_per_action
             for t in self.technologies.values()
             if t.card.kind == TechnologyKind.CONSTRUCTION_SPECIAL),
            default=1,
        )

    def _construction_only_build_cost(self, technology: TechnologyDefinition) -> int:
        """Return the printed cost after construction technologies, before leader abilities."""
        if technology.build_cost is None:
            raise BoardRuleError("technology has no build cost")
        reduction = sum(
            state.card.urban_building_cost_reduction[technology.age]
            for state in self.technologies.values()
            if (state.card.kind == TechnologyKind.CONSTRUCTION_SPECIAL
                and technology.kind in URBAN_BUILDING_KINDS)
        )
        return max(0, technology.build_cost - reduction)

    def effective_build_cost(self, technology: TechnologyDefinition) -> int:
        """Return current cost of constructing a new worker on this technology."""
        return max(0, self._construction_only_build_cost(technology)
                   - self._shakespeare_build_discount(technology.kind)
                   - self._watt_farm_mine_discount(technology))

    def effective_upgrade_cost(self, source: TechnologyDefinition,
                               target: TechnologyDefinition) -> int:
        """Subtract each card's effective construction cost, including both discounts."""
        return self.effective_build_cost(target) - self.effective_build_cost(source)

    @property
    def population_cost(self) -> int | None:
        """Food needed for the next population, or None if the bank is empty."""
        if self.yellow_bank <= 0:
            return None
        if self.yellow_bank <= 4:
            cost = 7
        elif self.yellow_bank <= 8:
            cost = 5
        elif self.yellow_bank <= 12:
            cost = 4
        elif self.yellow_bank <= 16:
            cost = 3
        else:
            cost = 2
        return max(0, cost - self._leader_bonus("population_food_discount"))

    @property
    def food_consumption(self) -> int:
        if self.yellow_bank <= 0:
            return 6
        if self.yellow_bank <= 4:
            return 4
        if self.yellow_bank <= 8:
            return 3
        if self.yellow_bank <= 12:
            return 2
        if self.yellow_bank <= 16:
            return 1
        return 0

    @property
    def required_happiness(self) -> int:
        empty_slots = max(0, 18 - self.yellow_bank)
        if empty_slots < 2:
            return 0
        if empty_slots < 6:
            return 1
        return min(8, 2 + (empty_slots - 6) // 2)

    @property
    def discontent_workers(self) -> int:
        return max(0, self.required_happiness - self.base_happiness
                   - self._completed_wonder_bonus("ignored_discontent_workers"))

    @property
    def ignored_discontent_workers(self) -> int:
        """Actual happiness deficit ignored by wonders, without adding faces."""
        return min(max(0, self.required_happiness - self.base_happiness),
                   self._completed_wonder_bonus("ignored_discontent_workers"))

    @property
    def faces_uprising(self) -> bool:
        return self.discontent_workers > self.worker_pool

    @property
    def corruption(self) -> int:
        if self.blue_bank <= 0:
            return 6
        if self.blue_bank <= 5:
            return 4
        if self.blue_bank <= 10:
            return 2
        return 0

    def payment_plans(self, kind: TechnologyKind, cost: int) -> tuple[TokenPayment, ...]:
        """Return the unique canonical food/resource blue-token outcome.

        Tokens may return to the bank or make change from a higher-value farm
        or mine to lower-value technologies. They are never consolidated onto
        a higher-value technology. Of the reachable best-value layouts, the
        legal result leaves the fewest tokens on technologies: lower-
        value tokens are spent first and higher-value tokens are only broken
        when change is necessary. If exact change is impossible, return the
        greatest representable value below the requested remainder.
        """
        if kind not in (TechnologyKind.FARM, TechnologyKind.MINE):
            raise ValueError("payments require farm or mine technologies")
        if type(cost) is not int or cost < 0:
            raise ValueError("cost must be a non-negative integer")
        value_field = "food" if kind == TechnologyKind.FARM else "ore"
        technologies = sorted(
            (state for state in self.technologies.values()
             if state.card.kind == kind and getattr(state.card, value_field) > 0),
            key=lambda state: (-getattr(state.card, value_field), state.card.id),
        )
        initial_value = sum(
            state.blue_tokens * getattr(state.card, value_field)
            for state in technologies
        )
        if cost == 0:
            return (TokenPayment(tuple(sorted(
                (state.card.id, state.blue_tokens) for state in technologies
            ))),)
        remaining_value = initial_value - cost
        if remaining_value < 0:
            return ()
        available_tokens = self.blue_bank + sum(
            state.blue_tokens for state in technologies
        )
        initial_value_at_or_above: dict[int, int] = {}
        denominations = sorted({getattr(state.card, value_field)
                                for state in technologies}, reverse=True)
        for denomination in denominations:
            initial_value_at_or_above[denomination] = sum(
                state.blue_tokens * getattr(state.card, value_field)
                for state in technologies
                if getattr(state.card, value_field) >= denomination
            )

        best_value = -1
        best_payment: TokenPayment | None = None
        counts = [0] * len(technologies)

        def search(index: int, value_left: int, tokens_left: int) -> None:
            nonlocal best_value, best_payment
            if index == len(technologies):
                # Making change can split high-value tokens, but may not move
                # value upward to higher-denomination technologies.
                for denomination in denominations:
                    final_high_value = sum(
                        counts[i] * getattr(state.card, value_field)
                        for i, state in enumerate(technologies)
                        if getattr(state.card, value_field) >= denomination
                    )
                    if final_high_value > initial_value_at_or_above[denomination]:
                        return
                final = tuple(sorted(
                    (state.card.id, counts[i])
                    for i, state in enumerate(technologies)
                ))
                represented_value = remaining_value - value_left
                payment = TokenPayment(final)
                if (represented_value > best_value
                        or (represented_value == best_value
                            and (best_payment is None
                                 or (sum(counts), final)
                                 < (sum(count for _, count in best_payment.final_tokens),
                                    best_payment.final_tokens)))):
                    best_value = represented_value
                    best_payment = payment
                return
            denomination = getattr(technologies[index].card, value_field)
            maximum = min(tokens_left, value_left // denomination)
            for count in range(maximum + 1):
                counts[index] = count
                search(index + 1, value_left - count * denomination,
                       tokens_left - count)
            counts[index] = 0

        search(0, remaining_value, available_tokens)
        return (best_payment,) if best_payment is not None else ()

    def apply_payment(self, kind: TechnologyKind, cost: int,
                      payment: TokenPayment) -> None:
        """Apply one enumerated payment result; invalid plans are atomic."""
        if payment not in self.payment_plans(kind, cost):
            raise ValueError("invalid blue-token payment")
        final = dict(payment.final_tokens)
        before = 0
        after = 0
        for state in self.technologies.values():
            if state.card.kind != kind:
                continue
            before += state.blue_tokens
            state.blue_tokens = final[state.card.id]
            after += state.blue_tokens
        self.blue_bank += before - after

    def gain_plans(
        self,
        kind: TechnologyKind,
        amount: int,
        *,
        starting_tokens: tuple[tuple[str, int], ...] | None = None,
        blue_bank: int | None = None,
    ) -> tuple[TokenGain, ...]:
        """Enumerate every best legal layout for an immediate gain.

        A gain only moves tokens from the blue bank onto technologies. The
        requested value must be exact when possible; otherwise the greatest
        representable lower value is gained. Unlike payments, equal-value
        layouts remain player choices because they affect later storage.
        """
        if kind not in (TechnologyKind.FARM, TechnologyKind.MINE):
            raise ValueError("gains require farm or mine technologies")
        if type(amount) is not int or amount < 0:
            raise ValueError("amount must be a non-negative integer")
        value_field = "food" if kind == TechnologyKind.FARM else "ore"
        technologies = sorted(
            (state for state in self.technologies.values()
             if state.card.kind == kind and getattr(state.card, value_field) > 0),
            key=lambda state: state.card.id,
        )
        current = {state.card.id: state.blue_tokens for state in technologies}
        if starting_tokens is not None:
            supplied = dict(starting_tokens)
            if (len(supplied) != len(starting_tokens)
                    or set(supplied) != set(current)
                    or any(type(count) is not int or count < 0
                           for count in supplied.values())):
                raise ValueError("invalid starting token layout")
            current = supplied
        available = self.blue_bank if blue_bank is None else blue_bank
        if type(available) is not int or available < 0:
            raise ValueError("blue bank must be a non-negative integer")

        best_value = -1
        outcomes: list[TokenGain] = []
        additions = [0] * len(technologies)

        def search(index: int, tokens_left: int, value: int) -> None:
            nonlocal best_value, outcomes
            if index == len(technologies):
                final = tuple(sorted(
                    (state.card.id, current[state.card.id] + additions[i])
                    for i, state in enumerate(technologies)
                ))
                plan = TokenGain(final)
                if value > best_value:
                    best_value = value
                    outcomes = [plan]
                elif value == best_value:
                    outcomes.append(plan)
                return
            denomination = getattr(technologies[index].card, value_field)
            maximum = min(tokens_left, (amount - value) // denomination)
            for count in range(maximum + 1):
                additions[index] = count
                search(index + 1, tokens_left - count,
                       value + count * denomination)
            additions[index] = 0

        search(0, available, 0)
        return tuple(sorted(set(outcomes), key=lambda plan: plan.final_tokens))

    def preferred_gain_plan(self, kind: TechnologyKind, amount: int) -> TokenGain:
        """Choose a gain with fewest new tokens, favoring higher denominations."""
        plans = self.gain_plans(kind, amount)
        value_field = "food" if kind == TechnologyKind.FARM else "ore"
        technology_ids = sorted(
            (state.card.id for state in self.technologies.values()
             if state.card.kind == kind and getattr(state.card, value_field) > 0),
            key=lambda card_id: (
                -getattr(self.technologies[card_id].card, value_field),
                -self.technologies[card_id].card.age,
                card_id,
            ),
        )
        current = {card_id: self.technologies[card_id].blue_tokens
                   for card_id in technology_ids}

        def priority(plan: TokenGain) -> tuple[int, tuple[int, ...]]:
            final = dict(plan.final_tokens)
            additions = tuple(final[card_id] - current[card_id]
                              for card_id in technology_ids)
            return sum(additions), tuple(-count for count in additions)

        return min(plans, key=priority)

    def apply_gain(self, kind: TechnologyKind, amount: int,
                   gain: TokenGain) -> None:
        """Apply one enumerated food/resource gain without moving old tokens."""
        if gain not in self.gain_plans(kind, amount):
            raise BoardRuleError("invalid blue-token gain")
        final = dict(gain.final_tokens)
        added = 0
        for state in self.technologies.values():
            if state.card.kind != kind:
                continue
            added += final[state.card.id] - state.blue_tokens
            state.blue_tokens = final[state.card.id]
        self.blue_bank -= added

    def best_payment(self, kind: TechnologyKind, cost: int) -> TokenPayment | None:
        """Return the canonical exact payment, if the cost can be paid."""
        plans = self.payment_plans(kind, cost)
        if not plans:
            return None
        return plans[0]

    def lose_all(self, kind: TechnologyKind) -> int:
        """Return all food or resource tokens and report the value lost."""
        if kind not in (TechnologyKind.FARM, TechnologyKind.MINE):
            raise ValueError("loss requires farm or mine technologies")
        value_field = "food" if kind == TechnologyKind.FARM else "ore"
        value = 0
        for state in self.technologies.values():
            if state.card.kind != kind:
                continue
            value += state.blue_tokens * getattr(state.card, value_field)
            self.blue_bank += state.blue_tokens
            state.blue_tokens = 0
        return value

    def produce_blue_tokens(self, kind: TechnologyKind) -> int:
        """Produce worker tokens plus eligible wonder bonus, highest level first.

        If the blue bank runs out, unrepresented production is lost.
        Returns the number of physical tokens produced.
        """
        if kind not in (TechnologyKind.FARM, TechnologyKind.MINE):
            raise ValueError("production requires farm or mine technologies")
        produced = 0
        bonus_tokens = self._production_token_bonuses(kind)
        states = sorted(
            (state for state in self.technologies.values()
             if state.card.kind == kind),
            key=lambda state: (-state.card.age, state.card.id),
        )
        for state in states:
            amount = min(state.workers + bonus_tokens.get(state.card.id, 0),
                         self.blue_bank)
            state.blue_tokens += amount
            self.blue_bank -= amount
            produced += amount
            if self.blue_bank == 0:
                break
        return produced

    def research_technology(self, technology: TechnologyDefinition,
                            source_card_instance: str | None = None, *,
                            use_gutenberg: bool = False,
                            use_jobs: bool = False,
                            science_discount: int = 0,
                            spend_civil_action: bool = True,
                            ) -> str | None:
        """Pay science and one civil action to put a known card into play.

        TTAGame remains responsible for proving that the matching technology
        card is in this player's civil hand and discarding that card instance.
        """
        if (technology.kind not in CIVIL_WORKER_TECHNOLOGY_KINDS
                and technology.kind not in MILITARY_UNIT_TECHNOLOGY_KINDS
                and technology.kind not in SPECIAL_TECHNOLOGY_KINDS):
            raise BoardRuleError("this technology type is not implemented yet")
        if technology.research_cost is None:
            raise BoardRuleError("technology cannot be researched")
        if technology.id in self.technologies:
            raise BoardRuleError("technology is already in play")
        replaced = next(
            (state for state in self.technologies.values()
             if state.card.kind == technology.kind),
            None,
        ) if technology.kind in SPECIAL_TECHNOLOGY_KINDS else None
        if replaced is not None and replaced.card.age >= technology.age:
            raise BoardRuleError("a same-or-higher special technology is in play")
        civil_cost = (self.gutenberg_civil_cost(technology.kind, use_gutenberg)
                      if spend_civil_action else 0)
        if not self.can_pay_civil_actions(civil_cost):
            raise BoardRuleError("no civil action available")
        if type(science_discount) is not int or science_discount < 0:
            raise BoardRuleError("science discount must be a nonnegative integer")
        cost = max(0, self.effective_research_cost(technology)
                   - int(use_gutenberg) * self._leader_bonus("research_build_discount")
                   - science_discount)
        if not self.can_afford_research(technology, cost):
            raise BoardRuleError("not enough science")
        old_civil_actions = self.base_civil_actions
        old_military_actions = self.base_military_actions
        old_blue_token_bonus = (
            replaced.card.blue_token_bonus
            if replaced is not None else 0
        )
        blue_token_change = (
            technology.blue_token_bonus - old_blue_token_bonus
        )
        if (blue_token_change < 0
                and self.blue_bank < -blue_token_change):
            # Official blue-token loss must make up the shortfall from farms
            # or mines of the player's choice. A future combined action will
            # carry that choice; do not silently choose or discard resources.
            raise BoardRuleError(
                "losing this technology requires a blue-token return choice"
            )
        self.validate_jobs_exchange(use_jobs, blue_token_change)
        temporary_science_spent = (min(self.temporary_military_science, cost)
                                   if technology.kind in MILITARY_UNIT_TECHNOLOGY_KINDS else 0)
        self.temporary_military_science -= temporary_science_spent
        self.science -= cost - temporary_science_spent
        self.spend_civil_actions(civil_cost)
        if replaced is not None:
            del self.technologies[replaced.card.id]
        self.technologies[technology.id] = TechnologyState(
            technology, source_card_instance=source_card_instance, science_paid=cost - temporary_science_spent,
        )
        self.blue_bank += blue_token_change
        self.available_civil_actions = max(
            0,
            self.available_civil_actions
            + self.base_civil_actions - old_civil_actions,
        )
        self.available_military_actions = max(
            0,
            self.available_military_actions
            + self.base_military_actions - old_military_actions,
        )
        if (technology.kind in {TechnologyKind.INFANTRY, TechnologyKind.CAVALRY}
                and self._completed_wonder_bonus("colosseum_research") > 0):
            self.culture += 2
        self.on_technology_developed(use_jobs)
        self.finish_gutenberg_action(use_gutenberg)
        return replaced.source_card_instance if replaced is not None else None

    def can_use_jobs_exchange(self, blue_token_change: int = 0) -> bool:
        if (self.leader_card_id != "steve_jobs"
                or self.blue_bank + blue_token_change < 0):
            return False
        # Special-technology replacement may remove blue-bank capacity before
        # the optional ore is paid. Check the resulting bank, not today's bank.
        board_after_research = deepcopy(self)
        board_after_research.blue_bank += blue_token_change
        return bool(board_after_research.payment_plans(TechnologyKind.MINE, 1))

    def validate_jobs_exchange(self, use_jobs: bool,
                               blue_token_change: int = 0) -> None:
        if use_jobs and not self.can_use_jobs_exchange(blue_token_change):
            raise BoardRuleError("Jobs exchange requires one payable ore")

    def on_technology_developed(self, use_jobs: bool = False) -> None:
        self.technologies_developed_this_turn += 1
        ore = self._leader_bonus("ore_per_technology_developed")
        if ore:
            # One ore has a unique layout: one token on the initial Bronze mine.
            self.apply_gain(TechnologyKind.MINE, ore, self.gain_plans(TechnologyKind.MINE, ore)[0])
        civil_refund = self._leader_bonus("civil_actions_refunded_per_technology_developed")
        if civil_refund:
            self.available_civil_actions = min(
                self.base_civil_actions,
                self.available_civil_actions + civil_refund,
            )
        self.culture += self._leader_bonus("culture_per_technology_developed")
        if use_jobs:
            self.apply_payment(TechnologyKind.MINE, 1,
                               self.payment_plans(TechnologyKind.MINE, 1)[0])
            self.culture += self._leader_bonus("culture_per_paid_ore_on_research")

    def change_government(self, government: TechnologyDefinition, *,
                          revolution: bool,
                          source_card_instance: str | None = None,
                          use_jobs: bool = False,
                          science_discount: int = 0,
                          spend_civil_action: bool = True) -> str | None:
        """Peacefully change government or declare a revolution."""
        if government.kind != TechnologyKind.GOVERNMENT:
            raise BoardRuleError("card is not a government")
        if government.id == self.government.id:
            raise BoardRuleError("government is already in play")
        cost = (government.revolution_cost if revolution else
                self.effective_research_cost(government))
        if cost is None:
            raise BoardRuleError("government cannot be developed this way")
        if type(science_discount) is not int or science_discount < 0:
            raise BoardRuleError("science discount must be a nonnegative integer")
        cost = max(0, cost - science_discount)
        if revolution:
            if not self.can_revolt:
                raise BoardRuleError("revolution requires all actions of its required color")
        elif spend_civil_action and not self.can_pay_civil_actions():
            raise BoardRuleError("no civil action available")
        if self.science < cost:
            raise BoardRuleError("not enough science")
        self.validate_jobs_exchange(use_jobs)

        old_source = self.government_source_card_instance
        old_civil_actions = self.base_civil_actions
        old_military_actions = self.base_military_actions
        self.science -= cost
        self.government = government
        self.government_source_card_instance = source_card_instance
        military_revolution = revolution and bool(self._leader_bonus("revolution_uses_military_actions"))
        if revolution and not military_revolution:
            self.available_civil_actions = 0
        else:
            if not revolution and spend_civil_action:
                self.spend_civil_actions()
            self.available_civil_actions = max(
                0,
                self.available_civil_actions
                + self.base_civil_actions - old_civil_actions,
            )
        if military_revolution:
            # Only permanent red points are spent. Temporary red points are
            # neither a prerequisite nor a part of the revolution payment.
            self.available_military_actions = self.temporary_military_actions
            self.culture += self._leader_bonus("culture_on_revolution")
        else:
            self.available_military_actions = max(
                0,
                self.available_military_actions
                + self.base_military_actions - old_military_actions,
            )
        self.on_technology_developed(use_jobs)
        return old_source

    def receive_worker_from_yellow_bank(self) -> None:
        """Move one yellow marker into the worker pool; not a returned worker."""
        if self.yellow_bank < 1:
            raise BoardRuleError("yellow bank is empty")
        self.yellow_bank -= 1
        self.worker_pool += 1
        reward = self._leader_bonus("science_culture_per_new_worker")
        self.science += reward
        self.culture += reward

    def increase_population(self, payment: TokenPayment, *,
                            food_discount: int = 0,
                            spend_civil_action: bool = True) -> None:
        cost = self.population_cost
        if cost is None:
            raise BoardRuleError("yellow bank is empty")
        if type(food_discount) is not int or food_discount < 0:
            raise BoardRuleError("food discount must be a nonnegative integer")
        cost = max(0, cost - food_discount)
        if spend_civil_action and not self.can_pay_civil_actions():
            raise BoardRuleError("no civil action available")
        if payment not in self.payment_plans(TechnologyKind.FARM, cost):
            raise BoardRuleError("invalid food payment")
        self.apply_payment(TechnologyKind.FARM, cost, payment)
        self.receive_worker_from_yellow_bank()
        if spend_civil_action:
            self.spend_civil_actions()

    def increase_population_with_gain(
        self,
        payment: TokenPayment,
        food_gain: int,
        gain: TokenGain,
    ) -> None:
        """Increase population and then gain food for one civil action."""
        cost = self.population_cost
        if cost is None:
            raise BoardRuleError("yellow bank is empty")
        if not self.can_pay_civil_actions():
            raise BoardRuleError("no civil action available")
        if payment not in self.payment_plans(TechnologyKind.FARM, cost):
            raise BoardRuleError("invalid food payment")
        farm_tokens_before = sum(
            state.blue_tokens for state in self.technologies.values()
            if state.card.kind == TechnologyKind.FARM
        )
        farm_tokens_after = sum(count for _, count in payment.final_tokens)
        bank_after_payment = (
            self.blue_bank + farm_tokens_before - farm_tokens_after
        )
        if gain not in self.gain_plans(
            TechnologyKind.FARM,
            food_gain,
            starting_tokens=payment.final_tokens,
            blue_bank=bank_after_payment,
        ):
            raise BoardRuleError("invalid food gain after population payment")
        self.increase_population(payment)
        self.apply_gain(TechnologyKind.FARM, food_gain, gain)

    def gain_food_and_resources(
        self,
        food: int,
        resources: int,
        food_gain: TokenGain,
        resource_gain: TokenGain,
    ) -> None:
        """Gain food then resources, in printed order, for one civil action."""
        if not self.can_pay_civil_actions():
            raise BoardRuleError("no civil action available")
        if food_gain not in self.gain_plans(TechnologyKind.FARM, food):
            raise BoardRuleError("invalid food gain")
        current_food_tokens = sum(
            state.blue_tokens for state in self.technologies.values()
            if state.card.kind == TechnologyKind.FARM
        )
        final_food_tokens = sum(count for _, count in food_gain.final_tokens)
        bank_after_food = (
            self.blue_bank - (final_food_tokens - current_food_tokens)
        )
        if resource_gain not in self.gain_plans(
            TechnologyKind.MINE,
            resources,
            blue_bank=bank_after_food,
        ):
            raise BoardRuleError("invalid resource gain after food gain")
        self.apply_gain(TechnologyKind.FARM, food, food_gain)
        self.apply_gain(TechnologyKind.MINE, resources, resource_gain)
        self.spend_civil_actions()

    def gain_food_or_resources(
        self,
        kind: TechnologyKind,
        amount: int,
        gain: TokenGain,
    ) -> None:
        """Gain the chosen stored good for one civil action."""
        if kind not in (TechnologyKind.FARM, TechnologyKind.MINE):
            raise BoardRuleError("stored goods must be food or resources")
        if not self.can_pay_civil_actions():
            raise BoardRuleError("no civil action available")
        if gain not in self.gain_plans(kind, amount):
            raise BoardRuleError("invalid stored-goods gain")
        self.apply_gain(kind, amount, gain)
        self.spend_civil_actions()

    def _civil_worker_technology(self, technology_id: str) -> TechnologyState:
        state = self.technologies.get(technology_id)
        if state is None or state.card.kind not in CIVIL_WORKER_TECHNOLOGY_KINDS:
            raise BoardRuleError("technology cannot be used for this civil action")
        return state

    def _on_wonder_stages_completed(
        self, wonder_costs: tuple[int, ...], start: int, stages: int,
        *, builder: "PlayerBoard | None" = None,
    ) -> None:
        """Resolve stage rewards from printed costs, never discounted payments."""
        effects = WONDER_STAGE_EFFECTS.get(
            self.wonder_card_ids.get(self.unfinished_wonder), {},
        )
        self.science += (sum(wonder_costs[start:start + stages])
                         * effects.get("science_per_printed_cost", 0))
        beneficiary = self if builder is None else builder
        beneficiary.culture += stages * effects.get("culture_per_stage", 0)

    def build_wonder(self, wonder_costs: tuple[int, ...], stages: int,
                     payment: TokenPayment, *,
                     resource_discount: int = 0,
                     payment_kind: TechnologyKind = TechnologyKind.MINE,
                     owner: "PlayerBoard | None" = None) -> bool:
        """Build consecutive stages and return whether the wonder completed."""
        owner = self if owner is None else owner
        if owner.unfinished_wonder is None:
            raise BoardRuleError("no unfinished wonder")
        if (not wonder_costs
                or any(type(cost) is not int or cost < 0
                       for cost in wonder_costs)):
            raise BoardRuleError("wonder has no valid stage costs")
        if type(stages) is not int or stages < 1:
            raise BoardRuleError("wonder stages must be a positive integer")
        if type(resource_discount) is not int or resource_discount < 0:
            raise BoardRuleError("wonder discount must be nonnegative")
        if payment_kind not in (TechnologyKind.FARM, TechnologyKind.MINE):
            raise BoardRuleError("wonder payment must use food or ore")
        if payment_kind == TechnologyKind.FARM and resource_discount:
            raise BoardRuleError("resource discount cannot pay food")
        remaining = len(wonder_costs) - owner.unfinished_wonder_progress
        stage_limit = self.wonder_stages_per_action if owner is self else 1
        if stages > min(stage_limit, remaining):
            raise BoardRuleError("too many wonder stages for one action")
        if owner is not self and self.assisted_red_cross_this_turn:
            raise BoardRuleError("already assisted this turn")
        if not self.can_pay_civil_actions():
            raise BoardRuleError("no civil action available")
        start = owner.unfinished_wonder_progress
        cost = max(
            0,
            sum(wonder_costs[start:start + stages]) - resource_discount,
        )
        temporary = (self.construction_resource_use(cost)
                     if payment_kind == TechnologyKind.MINE and owner is self else 0)
        cost -= temporary
        if payment not in self.payment_plans(payment_kind, cost):
            raise BoardRuleError("invalid resource payment")
        payment_tokens_before = sum(
            state.blue_tokens for state in self.technologies.values()
            if state.card.kind == payment_kind
        )
        payment_tokens_after = sum(count for _, count in payment.final_tokens)
        available_owner_tokens = (self.blue_bank + payment_tokens_before
                                  - payment_tokens_after if owner is self
                                  else owner.blue_bank)
        if available_owner_tokens < stages:
            raise BoardRuleError("not enough blue tokens for wonder stages")
        self.apply_payment(payment_kind, cost, payment)
        self.leader_construction_resources -= temporary
        self.spend_civil_actions()
        if owner is not self:
            self.assisted_red_cross_this_turn = True
        owner.blue_bank -= stages
        owner.unfinished_wonder_progress += stages
        owner._on_wonder_stages_completed(wonder_costs, start, stages, builder=self)
        completed = owner.unfinished_wonder_progress == len(wonder_costs)
        if completed:
            effects = COMPLETED_WONDER_EFFECTS.get(owner.wonder_card_ids.get(owner.unfinished_wonder), {})
            if effects.get("retain_stage_tokens"):
                owner.wonder_blue_tokens[owner.unfinished_wonder] = owner.unfinished_wonder_progress
            else:
                owner.blue_bank += owner.unfinished_wonder_progress
        return completed

    def build(self, technology_id: str, payment: TokenPayment, *,
              resource_discount: int = 0, use_gutenberg: bool = False,
              spend_civil_action: bool = True) -> None:
        technology = self._civil_worker_technology(technology_id)
        civil_cost = (self.gutenberg_civil_cost(technology.card.kind, use_gutenberg)
                      if spend_civil_action else 0)
        cost = self.effective_build_cost(technology.card)
        if type(resource_discount) is not int or resource_discount < 0:
            raise BoardRuleError("resource discount must be a nonnegative integer")
        cost = max(0, cost - resource_discount
                   - int(use_gutenberg) * self._leader_bonus("research_build_discount"))
        temporary = self.construction_resource_use(cost, technology.card.kind)
        cost -= temporary
        if not self.can_pay_civil_actions(civil_cost):
            raise BoardRuleError("no civil action available")
        if self.worker_pool < 1:
            raise BoardRuleError("no unused worker")
        if technology.card.kind in URBAN_BUILDING_KINDS:
            same_type_workers = sum(
                state.workers for state in self.technologies.values()
                if state.card.kind == technology.card.kind
            )
            limit = self.urban_building_limit
            if limit is not None and same_type_workers >= limit:
                raise BoardRuleError("urban building limit reached")
        if payment not in self.payment_plans(TechnologyKind.MINE, cost):
            raise BoardRuleError("invalid resource payment")
        self.apply_payment(TechnologyKind.MINE, cost, payment)
        self.leader_construction_resources -= temporary
        self.worker_pool -= 1
        technology.workers += 1
        self.spend_civil_actions(civil_cost)
        self.finish_gutenberg_action(use_gutenberg)

    def upgrade(self, source_id: str, target_id: str,
                payment: TokenPayment, *, resource_discount: int = 0,
                use_gutenberg: bool = False, use_bach: bool = False) -> None:
        source = self._civil_worker_technology(source_id)
        target = self._civil_worker_technology(target_id)
        civil_cost = self.gutenberg_civil_cost(target.card.kind, use_gutenberg)
        if use_bach:
            if (self.leader_card_id != "johann_sebastian_bach"
                    or self.bach_used_this_turn or target.card.kind != TechnologyKind.THEATER
                    or source.card.kind not in URBAN_BUILDING_KINDS
                    or source.card.kind == TechnologyKind.THEATER
                    or source.card.id == target.card.id or source.card.age > target.card.age):
                raise BoardRuleError("invalid Bach upgrade")
            if source.card.kind != TechnologyKind.THEATER:
                limit = self.urban_building_limit
                if limit is not None and self._urban_workers(TechnologyKind.THEATER) >= limit:
                    raise BoardRuleError("urban building limit reached")
        else:
            if source.card.kind != target.card.kind:
                raise BoardRuleError("upgrade technologies must have the same type")
            if source.card.age >= target.card.age:
                raise BoardRuleError("target must be a higher-level technology")
        if source.workers < 1:
            raise BoardRuleError("source has no worker")
        if not self.can_pay_civil_actions(civil_cost):
            raise BoardRuleError("no civil action available")
        cost = self.effective_upgrade_cost(source.card, target.card)
        if use_bach:
            cost = max(0, cost)
        elif cost < 0:
            raise BoardRuleError("upgrade cost cannot be negative")
        if type(resource_discount) is not int or resource_discount < 0:
            raise BoardRuleError("resource discount must be a nonnegative integer")
        cost = max(0, cost - resource_discount
                   - int(use_gutenberg) * self._leader_bonus("research_build_discount"))
        temporary = self.construction_resource_use(cost, target.card.kind)
        cost -= temporary
        if payment not in self.payment_plans(TechnologyKind.MINE, cost):
            raise BoardRuleError("invalid resource payment")
        self.apply_payment(TechnologyKind.MINE, cost, payment)
        self.leader_construction_resources -= temporary
        source.workers -= 1
        target.workers += 1
        self.spend_civil_actions(civil_cost)
        self.finish_gutenberg_action(use_gutenberg)
        if use_bach:
            self.bach_used_this_turn = True

    def destroy(self, technology_id: str) -> None:
        technology = self._civil_worker_technology(technology_id)
        if technology.workers < 1:
            raise BoardRuleError("technology has no worker")
        if not self.can_pay_civil_actions():
            raise BoardRuleError("no civil action available")
        technology.workers -= 1
        self.worker_pool += 1
        self.spend_civil_actions()

    def _military_unit_technology(self, technology_id: str) -> TechnologyState:
        state = self.technologies.get(technology_id)
        if (state is None
                or state.card.kind not in MILITARY_UNIT_TECHNOLOGY_KINDS):
            raise BoardRuleError("technology is not a military unit technology")
        return state

    def build_military_unit(self, technology_id: str,
                            payment: TokenPayment, *, resource_discount: int = 0,
                            spend_military_action: bool = True) -> None:
        technology = self._military_unit_technology(technology_id)
        cost = technology.card.build_cost
        if cost is None:
            raise BoardRuleError("technology has no build cost")
        if type(resource_discount) is not int or resource_discount < 0:
            raise BoardRuleError("resource discount must be a nonnegative integer")
        cost = max(0, cost - resource_discount)
        if spend_military_action and self.available_military_actions < 1:
            raise BoardRuleError("no military action available")
        if self.worker_pool < 1:
            raise BoardRuleError("no unused worker")
        if payment not in self.payment_plans(TechnologyKind.MINE, cost):
            raise BoardRuleError("invalid resource payment")
        self.apply_payment(TechnologyKind.MINE, cost, payment)
        self.worker_pool -= 1
        technology.workers += 1
        if spend_military_action:
            self.available_military_actions -= 1

    def barbarossa_costs(self, technology_id: str) -> tuple[int, int]:
        technology = self._military_unit_technology(technology_id)
        if self.population_cost is None or technology.card.build_cost is None:
            raise BoardRuleError("population or military construction unavailable")
        return (max(0, self.population_cost - 1),
                max(0, technology.card.build_cost - 1 - self.military_resource_budget))

    def barbarossa_payment_plans(self, technology_id: str) -> tuple[tuple[TokenPayment, TokenPayment], ...]:
        if (self.leader is None or self.leader_card_id != "frederick_barbarossa"
                or self.available_military_actions < 1 or self.population_cost is None):
            return ()
        food, ore = self.barbarossa_costs(technology_id)
        plans = []
        for food_payment in self.payment_plans(TechnologyKind.FARM, food):
            after_food = deepcopy(self)
            after_food.apply_payment(TechnologyKind.FARM, food, food_payment)
            plans.extend((food_payment, payment)
                         for payment in after_food.payment_plans(TechnologyKind.MINE, ore))
        return tuple(plans)

    def recruit_with_barbarossa(self, technology_id: str, food_payment: TokenPayment,
                               payment: TokenPayment) -> None:
        """Validate both sequential payments before recruiting directly onto a unit."""
        if (food_payment, payment) not in self.barbarossa_payment_plans(technology_id):
            raise BoardRuleError("invalid Barbarossa recruitment")
        technology = self._military_unit_technology(technology_id)
        food, ore = self.barbarossa_costs(technology_id)
        temporary = min(self.military_resource_budget, max(0, technology.card.build_cost - 1))
        self.apply_payment(TechnologyKind.FARM, food, food_payment)
        self.apply_payment(TechnologyKind.MINE, ore, payment)
        self.spend_military_resources(temporary)
        self.yellow_bank -= 1
        technology.workers += 1
        self.available_military_actions -= 1
        if self.temporary_military_actions:
            self.temporary_military_actions -= 1

    def upgrade_military_unit(self, source_id: str, target_id: str,
                              payment: TokenPayment, *, resource_discount: int = 0
                              ) -> None:
        source = self._military_unit_technology(source_id)
        target = self._military_unit_technology(target_id)
        if source.card.kind != target.card.kind:
            raise BoardRuleError("military unit technologies must have the same type")
        if source.card.age >= target.card.age:
            raise BoardRuleError("target must be a higher-level technology")
        if source.workers < 1:
            raise BoardRuleError("source has no military unit")
        if self.available_military_actions < 1:
            raise BoardRuleError("no military action available")
        if source.card.build_cost is None or target.card.build_cost is None:
            raise BoardRuleError("technology has no build cost")
        cost = target.card.build_cost - source.card.build_cost
        if cost < 0:
            raise BoardRuleError("upgrade cost cannot be negative")
        if type(resource_discount) is not int or resource_discount < 0:
            raise BoardRuleError("resource discount must be a nonnegative integer")
        cost = max(0, cost - resource_discount)
        if payment not in self.payment_plans(TechnologyKind.MINE, cost):
            raise BoardRuleError("invalid resource payment")
        self.apply_payment(TechnologyKind.MINE, cost, payment)
        source.workers -= 1
        target.workers += 1
        self.available_military_actions -= 1

    def disband_military_unit(self, technology_id: str) -> None:
        technology = self._military_unit_technology(technology_id)
        if technology.workers < 1:
            raise BoardRuleError("technology has no military unit")
        if self.available_military_actions < 1:
            raise BoardRuleError("no military action available")
        technology.workers -= 1
        self.worker_pool += 1
        self.available_military_actions -= 1
