"""Episode-local v6 shaping, credited to the board on which each change settles."""
from collections import Counter

from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID
from tta.cards.models import SPECIAL_TECHNOLOGY_KINDS, TechnologyKind as K
from tta.engine.actions import EndTurn, TakeCard


ECONOMIC = {K.FARM, K.MINE, K.LAB}
ELIGIBLE = ECONOMIC | {K.LIBRARY, K.TEMPLE, K.ARENA}
RULES = {
    "economic": {"take": .00075, "develop": .0018, "use": .008},
    "urban": {"take": .0005, "develop": .0015, "use": .005},
    "age_iii_farm_mine_multiplier": .3, "second_turn_philosophy": .02,
    "same_age_government": -.035, "adjacent_special_per_old_science": -.003,
}


class V6Rewards:
    def __init__(self, players):
        self.seen = [set() for _ in players]
        self.totals = [Counter() for _ in players]
        self.counts = [Counter() for _ in players]
        self.turn = [1 for _ in players]

    @classmethod
    def from_context(cls, players, context):
        """Restore eligibility/history; callers report only subsequent credits."""
        if context.get("schema_version") != 1:
            raise ValueError("unsupported income context")
        result = cls(players)
        keys = ("v6_seen", "v6_totals", "v6_counts", "own_civil_turns",
                "bronze_paid", "first_age_i_ended", "civil_capacity_highs")
        if any(len(context.get(key, ())) != len(players) for key in keys):
            raise ValueError("income context seat count mismatch")
        if any(type(turn) is not int or turn < 1 for turn in context["own_civil_turns"]):
            raise ValueError("invalid civil turn context")
        if any(high < player.base_civil_actions for high, player in
               zip(context["civil_capacity_highs"], players)):
            raise ValueError("civil capacity history is below current capacity")
        result.seen = [set(items) for items in context["v6_seen"]]
        result.turn = list(context["own_civil_turns"])
        result.counts = [Counter(items) for items in context["v6_counts"]]
        result.totals = [Counter(items) for items in context["v6_totals"]]
        return result

    def credit(self, seat, key, amount):
        self.totals[seat][key] += amount
        self.counts[seat][key] += 1
        return amount

    def milestone(self, seat, card, stage):
        if card is None or card.age == 0 or card.kind not in ELIGIBLE:
            return 0.
        key = f"{card.kind.value}_{stage}"
        if key in self.seen[seat]:
            return 0.
        self.seen[seat].add(key)
        amount = RULES["economic" if card.kind in ECONOMIC else "urban"][stage]
        if card.age == 3 and card.kind in (K.FARM, K.MINE):
            amount *= RULES["age_iii_farm_mine_multiplier"]
        return self.credit(seat, key, amount)

    def apply(self, game, actor, action):
        phase = game.phase
        owner = (game.pending_event_choices["revealer_id"] if phase == "event_choice"
                 else game.current_player)
        taken = (game.cards[game.public_board.civil_row[action.slot]].card.id
                 if isinstance(action, TakeCard) else None)
        before = [(p.government, dict(p.technologies),
                   {k: v.workers for k, v in p.technologies.items()}) for p in game.players]
        game.apply(actor, action)
        amounts = [0.] * len(before)
        amounts[actor] += self.milestone(actor, CIVIL_TECHNOLOGIES_BY_ID.get(taken), "take")
        for seat, p in enumerate(game.players):
            gov, old, workers = before[seat]
            if gov.id != p.government.id and gov.age == p.government.age:
                amounts[seat] += self.credit(seat, "same_age_government", RULES["same_age_government"])
            for key, state in p.technologies.items():
                card = state.card
                if key not in old:
                    amounts[seat] += self.milestone(seat, card, "develop")
                    if card.kind in SPECIAL_TECHNOLOGY_KINDS:
                        for previous in old.values():
                            if previous.card.kind == card.kind and previous.card.age + 1 == card.age:
                                amounts[seat] += self.credit(seat, "adjacent_special",
                                    RULES["adjacent_special_per_old_science"] * previous.science_paid)
                if state.workers > workers.get(key, 0):
                    amounts[seat] += self.milestone(seat, card, "use")
                    if (key == "philosophy" and self.turn[seat] == 2 and owner == seat
                            and phase in ("civil_action", "event_choice")
                            and "second_turn_philosophy" not in self.counts[seat]):
                        amounts[seat] += self.credit(seat, "second_turn_philosophy",
                                                     RULES["second_turn_philosophy"])
        if phase == "civil_action" and isinstance(action, EndTurn):
            self.turn[actor] += 1
        return amounts
