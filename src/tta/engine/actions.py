"""Immutable action values shared by humans, agents, records and replay."""

from dataclasses import dataclass
from typing import TypeAlias

from tta.engine.player_board import BlueTokenLoss, TokenGain, TokenPayment


@dataclass(frozen=True)
class TakeCard:
    slot: int
    use_gutenberg: bool = False


@dataclass(frozen=True)
class EndTurn:
    pass


@dataclass(frozen=True)
class SkipPoliticalAction:
    pass


@dataclass(frozen=True)
class HoldOlympics:
    pass


@dataclass(frozen=True)
class SkipOlympics:
    pass


@dataclass(frozen=True)
class PeekFlemingHand:
    target_player_id: int


@dataclass(frozen=True)
class SkipFlemingPeek:
    pass


@dataclass(frozen=True)
class RemoveAlexander:
    pass


@dataclass(frozen=True)
class UseCatherineAbility:
    pass


@dataclass(frozen=True)
class ColonizeWithColumbus:
    instance_id: str


@dataclass(frozen=True)
class ColonizeWithSuez:
    instance_id: str


@dataclass(frozen=True)
class SkipSuezColonization:
    pass


@dataclass(frozen=True)
class RevealUnitedNationsEvent:
    instance_id: str


@dataclass(frozen=True)
class SkipUnitedNationsEvent:
    pass


@dataclass(frozen=True)
class PrepareEvent:
    instance_id: str


@dataclass(frozen=True)
class BidColony:
    amount: int


@dataclass(frozen=True)
class PassColony:
    pass


@dataclass(frozen=True)
class SendColonists:
    units: tuple[tuple[str, int], ...]
    bonus_cards: tuple[str, ...] = ()
    isabella_ore: int = 0
    cook_cards: tuple[str, ...] = ()


@dataclass(frozen=True)
class ChooseColonyReward:
    kind: str


@dataclass(frozen=True)
class SubmitEventChoice:
    effect_id: str
    choice: str
    technology_id: str | None = None
    payment: TokenPayment | None = None
    use_jobs: bool = False
    food_amount: int | None = None
    resource_amount: int | None = None
    instance_id: str | None = None
    blue_loss: BlueTokenLoss | None = None
    target_player_id: int | None = None
    source_technology_id: str | None = None
    slot: int | None = None


@dataclass(frozen=True)
class DeclareAggression:
    instance_id: str
    target_player_id: int
    himeji_unit_id: str | None = None


@dataclass(frozen=True)
class DeclareWar:
    instance_id: str
    target_player_id: int


@dataclass(frozen=True)
class OfferPact:
    instance_id: str
    target_player_id: int
    proposer_is_a: bool = True


@dataclass(frozen=True)
class RespondPact:
    accept: bool


@dataclass(frozen=True)
class CancelPact:
    proposer_id: int


@dataclass(frozen=True)
class ExchangePactGoods:
    """Use one's Trade Routes exchange once during one's action phase."""
    proposer_id: int


@dataclass(frozen=True)
class DefendAggression:
    instance_ids: tuple[str, ...]
    himeji_unit_id: str | None = None


@dataclass(frozen=True)
class ChooseHimejiUnit:
    technology_id: str | None = None


@dataclass(frozen=True)
class ConcedeAggression:
    pass


@dataclass(frozen=True)
class SubmitAttackChoice:
    choice: str
    food_amount: int | None = None
    resource_amount: int | None = None
    technology_id: str | None = None
    instance_id: str | None = None
    blue_loss: BlueTokenLoss | None = None
    card_id: str | None = None


@dataclass(frozen=True)
class SubmitTechnologyWar:
    technology_ids: tuple[str, ...] = ()
    blue_loss: BlueTokenLoss | None = None


@dataclass(frozen=True)
class PlayTactic:
    instance_id: str


@dataclass(frozen=True)
class CopyTactic:
    instance_id: str


@dataclass(frozen=True)
class DiscardMilitaryCard:
    instance_id: str


@dataclass(frozen=True)
class DevelopTechnology:
    technology_id: str
    use_gutenberg: bool = False
    use_jobs: bool = False


@dataclass(frozen=True)
class ChangeGovernment:
    technology_id: str
    revolution: bool = False
    use_jobs: bool = False


@dataclass(frozen=True)
class PlayLeader:
    leader_id: str
    homer_wonder_id: str | None = None
    blue_loss: BlueTokenLoss | None = None
    use_hammurabi: bool = False


@dataclass(frozen=True)
class ReturnBlueTokens:
    blue_loss: BlueTokenLoss


@dataclass(frozen=True)
class PlayActionCard:
    card_id: str


@dataclass(frozen=True)
class PlayBuildActionCard:
    card_id: str
    technology_id: str
    resource_cost: int
    payment: TokenPayment


@dataclass(frozen=True)
class PlayUpgradeActionCard:
    card_id: str
    source_id: str
    target_id: str
    resource_cost: int
    payment: TokenPayment


@dataclass(frozen=True)
class PlayPopulationActionCard:
    card_id: str
    food_cost: int
    payment: TokenPayment
    food_gain: TokenGain


@dataclass(frozen=True)
class PlayStoredGoodsActionCard:
    card_id: str
    food_gain: TokenGain
    resource_gain: TokenGain


@dataclass(frozen=True)
class PlayReserveActionCard:
    card_id: str
    gain_kind: str
    amount: int
    gain: TokenGain


@dataclass(frozen=True)
class PlayTechnologyActionCard:
    card_id: str
    technology_id: str
    science_cost: int
    science_gain: int
    use_jobs: bool = False


@dataclass(frozen=True)
class PlayWonderActionCard:
    card_id: str
    wonder_id: str
    resource_cost: int
    payment: TokenPayment
    food_gain: TokenGain | None = None


@dataclass(frozen=True)
class BuildWonder:
    wonder_id: str
    stages: int
    resource_cost: int
    payment: TokenPayment
    target_player_id: int | None = None
    food_gain: TokenGain | None = None


@dataclass(frozen=True)
class IncreasePopulation:
    payment: TokenPayment


@dataclass(frozen=True)
class UseWonderAbility:
    wonder_id: str


@dataclass(frozen=True)
class ExchangeWonderTokens:
    wonder_id: str
    tokens: int
    resource_gain: TokenGain


@dataclass(frozen=True)
class Build:
    technology_id: str
    payment: TokenPayment
    use_gutenberg: bool = False


@dataclass(frozen=True)
class Upgrade:
    source_id: str
    target_id: str
    payment: TokenPayment
    use_gutenberg: bool = False
    use_bach: bool = False


@dataclass(frozen=True)
class Destroy:
    technology_id: str


@dataclass(frozen=True)
class BuildMilitaryUnit:
    technology_id: str
    payment: TokenPayment


@dataclass(frozen=True)
class RecruitWithBarbarossa:
    technology_id: str
    food_payment: TokenPayment
    payment: TokenPayment


@dataclass(frozen=True)
class UpgradeMilitaryUnit:
    source_id: str
    target_id: str
    payment: TokenPayment


@dataclass(frozen=True)
class DisbandMilitaryUnit:
    technology_id: str


@dataclass(frozen=True)
class ChooseBoudicaReward:
    reward: str
    gain: TokenGain | None = None


@dataclass(frozen=True)
class ChooseSaladinBonus:
    bonus: str


@dataclass(frozen=True)
class ChooseChurchillBenefit:
    benefit: str


Action: TypeAlias = (
    TakeCard | EndTurn | SkipPoliticalAction | HoldOlympics | SkipOlympics | PeekFlemingHand | SkipFlemingPeek | RemoveAlexander | UseCatherineAbility | ColonizeWithColumbus | ColonizeWithSuez | SkipSuezColonization | RevealUnitedNationsEvent | SkipUnitedNationsEvent | PrepareEvent | BidColony | PassColony | SendColonists | ChooseColonyReward | SubmitEventChoice | DeclareAggression | DeclareWar | OfferPact | RespondPact | CancelPact | DefendAggression | ConcedeAggression | ChooseHimejiUnit | SubmitAttackChoice | SubmitTechnologyWar | DiscardMilitaryCard | PlayTactic | CopyTactic | DevelopTechnology | ChangeGovernment | IncreasePopulation
    | Build | Upgrade | Destroy | BuildMilitaryUnit | UpgradeMilitaryUnit
    | DisbandMilitaryUnit | PlayLeader | ReturnBlueTokens | ExchangePactGoods | PlayActionCard | PlayBuildActionCard
    | PlayUpgradeActionCard | PlayPopulationActionCard
    | PlayStoredGoodsActionCard | PlayReserveActionCard
    | PlayTechnologyActionCard | PlayWonderActionCard | BuildWonder
    | ChooseBoudicaReward | ChooseSaladinBonus | ChooseChurchillBenefit | UseWonderAbility | ExchangeWonderTokens | RecruitWithBarbarossa
)

ACTION_TYPES = (
    RecruitWithBarbarossa,
    ExchangeWonderTokens,
    UseWonderAbility,
    ChooseBoudicaReward,
    ChooseSaladinBonus,
    ChooseChurchillBenefit,
    TakeCard,
    EndTurn,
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
    DiscardMilitaryCard,
    PlayTactic,
    CopyTactic,
    DevelopTechnology,
    ChangeGovernment,
    PlayLeader,
    ReturnBlueTokens,
    PlayActionCard,
    PlayBuildActionCard,
    PlayUpgradeActionCard,
    PlayPopulationActionCard,
    PlayStoredGoodsActionCard,
    PlayReserveActionCard,
    PlayTechnologyActionCard,
    PlayWonderActionCard,
    BuildWonder,
    IncreasePopulation,
    Build,
    Upgrade,
    Destroy,
    BuildMilitaryUnit,
    UpgradeMilitaryUnit,
    DisbandMilitaryUnit,
)


def _payment_to_data(payment: TokenPayment) -> list[list[str | int]]:
    return [[technology_id, count]
            for technology_id, count in payment.final_tokens]


def _gain_to_data(gain: TokenGain) -> list[list[str | int]]:
    return [[technology_id, count]
            for technology_id, count in gain.final_tokens]


def _blue_loss_to_data(loss: BlueTokenLoss) -> dict:
    return {"from_bank": loss.from_bank,
            "from_technologies": [[technology_id, count]
                                  for technology_id, count in loss.from_technologies]}


def action_to_data(action: Action) -> dict:
    if isinstance(action, RecruitWithBarbarossa):
        return {"type": "recruit_with_barbarossa", "technology_id": action.technology_id,
                "food_payment": _payment_to_data(action.food_payment),
                "payment": _payment_to_data(action.payment)}
    if isinstance(action, ExchangeWonderTokens):
        return {"type": "exchange_wonder_tokens", "wonder_id": action.wonder_id,
                "tokens": action.tokens, "resource_gain": _gain_to_data(action.resource_gain)}
    if isinstance(action, UseWonderAbility):
        return {"type": "use_wonder_ability", "wonder_id": action.wonder_id}
    if isinstance(action, ChooseBoudicaReward):
        data = {"type": "choose_boudica_reward", "reward": action.reward}
        if action.gain is not None:
            data["gain"] = _gain_to_data(action.gain)
        return data
    if isinstance(action, ChooseSaladinBonus):
        return {"type": "choose_saladin_bonus", "bonus": action.bonus}
    if isinstance(action, ChooseChurchillBenefit):
        return {"type": "choose_churchill_benefit", "benefit": action.benefit}
    """Return the JSON-compatible representation shared with the web UI."""
    if isinstance(action, TakeCard):
        return {"type": "take_card", "slot": action.slot,
                "use_gutenberg": action.use_gutenberg}
    if isinstance(action, EndTurn):
        return {"type": "end_turn"}
    if isinstance(action, SkipPoliticalAction):
        return {"type": "skip_political_action"}
    if isinstance(action, HoldOlympics):
        return {"type": "hold_olympics"}
    if isinstance(action, SkipOlympics):
        return {"type": "skip_olympics"}
    if isinstance(action, PeekFlemingHand):
        return {"type": "peek_fleming_hand", "target_player_id": action.target_player_id}
    if isinstance(action, SkipFlemingPeek):
        return {"type": "skip_fleming_peek"}
    if isinstance(action, RemoveAlexander):
        return {"type": "remove_alexander"}
    if isinstance(action, UseCatherineAbility):
        return {"type": "use_catherine_ability"}
    if isinstance(action, ColonizeWithColumbus):
        return {"type": "colonize_with_columbus", "instance_id": action.instance_id}
    if isinstance(action, ColonizeWithSuez):
        return {"type": "colonize_with_suez", "instance_id": action.instance_id}
    if isinstance(action, SkipSuezColonization):
        return {"type": "skip_suez_colonization"}
    if isinstance(action, RevealUnitedNationsEvent):
        return {"type": "reveal_united_nations_event", "instance_id": action.instance_id}
    if isinstance(action, SkipUnitedNationsEvent):
        return {"type": "skip_united_nations_event"}
    if isinstance(action, PrepareEvent):
        return {"type": "prepare_event", "instance_id": action.instance_id}
    if isinstance(action, BidColony):
        return {"type": "bid_colony", "amount": action.amount}
    if isinstance(action, PassColony):
        return {"type": "pass_colony"}
    if isinstance(action, SendColonists):
        return {"type": "send_colonists", "units": [list(unit) for unit in action.units],
                "bonus_cards": list(action.bonus_cards), "isabella_ore": action.isabella_ore,
                "cook_cards": list(action.cook_cards)}
    if isinstance(action, ChooseColonyReward):
        return {"type": "choose_colony_reward", "kind": action.kind}
    if isinstance(action, SubmitEventChoice):
        data = {"type": "submit_event_choice", "effect_id": action.effect_id,
                "choice": action.choice}
        if action.technology_id is not None:
            data["technology_id"] = action.technology_id
        if action.payment is not None:
            data["payment"] = _payment_to_data(action.payment)
        if action.use_jobs:
            data["use_jobs"] = True
        if action.food_amount is not None:
            data["food_amount"] = action.food_amount
        if action.resource_amount is not None:
            data["resource_amount"] = action.resource_amount
        if action.instance_id is not None:
            data["instance_id"] = action.instance_id
        if action.blue_loss is not None:
            data["blue_loss"] = _blue_loss_to_data(action.blue_loss)
        if action.target_player_id is not None:
            data["target_player_id"] = action.target_player_id
        if action.source_technology_id is not None:
            data["source_technology_id"] = action.source_technology_id
        if action.slot is not None:
            data["slot"] = action.slot
        return data
    if isinstance(action, DeclareAggression):
        data = {"type": "declare_aggression", "instance_id": action.instance_id,
                "target_player_id": action.target_player_id}
        if action.himeji_unit_id is not None:
            data["himeji_unit_id"] = action.himeji_unit_id
        return data
    if isinstance(action, DeclareWar):
        return {"type": "declare_war", "instance_id": action.instance_id,
                "target_player_id": action.target_player_id}
    if isinstance(action, OfferPact):
        return {"type": "offer_pact", "instance_id": action.instance_id,
                "target_player_id": action.target_player_id,
                "proposer_is_a": action.proposer_is_a}
    if isinstance(action, RespondPact):
        return {"type": "respond_pact", "accept": action.accept}
    if isinstance(action, CancelPact):
        return {"type": "cancel_pact", "proposer_id": action.proposer_id}
    if isinstance(action, ExchangePactGoods):
        return {"type": "exchange_pact_goods", "proposer_id": action.proposer_id}
    if isinstance(action, DefendAggression):
        data = {"type": "defend_aggression", "instance_ids": list(action.instance_ids)}
        if action.himeji_unit_id is not None:
            data["himeji_unit_id"] = action.himeji_unit_id
        return data
    if isinstance(action, ConcedeAggression):
        return {"type": "concede_aggression"}
    if isinstance(action, ChooseHimejiUnit):
        return {"type": "choose_himeji_unit",
                **({"technology_id": action.technology_id}
                   if action.technology_id is not None else {})}
    if isinstance(action, SubmitAttackChoice):
        data = {"type": "submit_attack_choice", "choice": action.choice}
        if action.food_amount is not None:
            data["food_amount"] = action.food_amount
        if action.resource_amount is not None:
            data["resource_amount"] = action.resource_amount
        if action.technology_id is not None:
            data["technology_id"] = action.technology_id
        if action.instance_id is not None:
            data["instance_id"] = action.instance_id
        if action.card_id is not None:
            data["card_id"] = action.card_id
        if action.blue_loss is not None:
            data["blue_loss"] = _blue_loss_to_data(action.blue_loss)
        return data
    if isinstance(action, SubmitTechnologyWar):
        data = {"type": "submit_technology_war",
                "technology_ids": list(action.technology_ids)}
        if action.blue_loss is not None:
            data["blue_loss"] = _blue_loss_to_data(action.blue_loss)
        return data
    if isinstance(action, DiscardMilitaryCard):
        return {"type": "discard_military_card", "instance_id": action.instance_id}
    if isinstance(action, PlayTactic):
        return {"type": "play_tactic", "instance_id": action.instance_id}
    if isinstance(action, CopyTactic):
        return {"type": "copy_tactic", "instance_id": action.instance_id}
    if isinstance(action, DevelopTechnology):
        return {"type": "develop_technology",
                "technology_id": action.technology_id,
                "use_gutenberg": action.use_gutenberg,
                "use_jobs": action.use_jobs}
    if isinstance(action, ChangeGovernment):
        return {"type": "change_government",
                "technology_id": action.technology_id,
                "revolution": action.revolution,
                "use_jobs": action.use_jobs}
    if isinstance(action, PlayLeader):
        data = {"type": "play_leader", "leader_id": action.leader_id}
        if action.homer_wonder_id is not None:
            data["homer_wonder_id"] = action.homer_wonder_id
        if action.blue_loss is not None:
            data["blue_loss"] = _blue_loss_to_data(action.blue_loss)
        if action.use_hammurabi:
            data["use_hammurabi"] = True
        return data
    if isinstance(action, ReturnBlueTokens):
        return {"type": "return_blue_tokens", "blue_loss": _blue_loss_to_data(action.blue_loss)}
    if isinstance(action, PlayActionCard):
        return {"type": "play_action_card", "card_id": action.card_id}
    if isinstance(action, PlayBuildActionCard):
        return {"type": "play_build_action_card", "card_id": action.card_id,
                "technology_id": action.technology_id,
                "resource_cost": action.resource_cost,
                "payment": _payment_to_data(action.payment)}
    if isinstance(action, PlayUpgradeActionCard):
        return {"type": "play_upgrade_action_card", "card_id": action.card_id,
                "source_id": action.source_id, "target_id": action.target_id,
                "resource_cost": action.resource_cost,
                "payment": _payment_to_data(action.payment)}
    if isinstance(action, PlayPopulationActionCard):
        return {
            "type": "play_population_action_card",
            "card_id": action.card_id,
            "food_cost": action.food_cost,
            "payment": _payment_to_data(action.payment),
            "food_gain": _gain_to_data(action.food_gain),
        }
    if isinstance(action, PlayStoredGoodsActionCard):
        return {
            "type": "play_stored_goods_action_card",
            "card_id": action.card_id,
            "food_gain": _gain_to_data(action.food_gain),
            "resource_gain": _gain_to_data(action.resource_gain),
        }
    if isinstance(action, PlayReserveActionCard):
        return {
            "type": "play_reserve_action_card",
            "card_id": action.card_id,
            "gain_kind": action.gain_kind,
            "amount": action.amount,
            "gain": _gain_to_data(action.gain),
        }
    if isinstance(action, PlayTechnologyActionCard):
        return {
            "type": "play_technology_action_card",
            "card_id": action.card_id,
            "technology_id": action.technology_id,
            "science_cost": action.science_cost,
            "science_gain": action.science_gain,
            "use_jobs": action.use_jobs,
        }
    if isinstance(action, PlayWonderActionCard):
        row = {
            "type": "play_wonder_action_card",
            "card_id": action.card_id,
            "wonder_id": action.wonder_id,
            "resource_cost": action.resource_cost,
            "payment": _payment_to_data(action.payment),
        }
        if action.food_gain is not None:
            row["food_gain"] = _gain_to_data(action.food_gain)
        return row
    if isinstance(action, BuildWonder):
        row = {"type": "build_wonder", "wonder_id": action.wonder_id,
                "stages": action.stages,
                "resource_cost": action.resource_cost,
                "payment": _payment_to_data(action.payment)}
        if action.target_player_id is not None:
            row["target_player_id"] = action.target_player_id
        if action.food_gain is not None:
            row["food_gain"] = _gain_to_data(action.food_gain)
        return row
    if isinstance(action, IncreasePopulation):
        return {"type": "increase_population",
                "payment": _payment_to_data(action.payment)}
    if isinstance(action, Build):
        return {"type": "build", "technology_id": action.technology_id,
                "payment": _payment_to_data(action.payment),
                "use_gutenberg": action.use_gutenberg}
    if isinstance(action, Upgrade):
        return {"type": "upgrade", "source_id": action.source_id,
                "target_id": action.target_id,
                "payment": _payment_to_data(action.payment),
                "use_gutenberg": action.use_gutenberg,
                "use_bach": action.use_bach}
    if isinstance(action, Destroy):
        return {"type": "destroy", "technology_id": action.technology_id}
    if isinstance(action, BuildMilitaryUnit):
        return {"type": "build_military_unit",
                "technology_id": action.technology_id,
                "payment": _payment_to_data(action.payment)}
    if isinstance(action, UpgradeMilitaryUnit):
        return {"type": "upgrade_military_unit",
                "source_id": action.source_id,
                "target_id": action.target_id,
                "payment": _payment_to_data(action.payment)}
    if isinstance(action, DisbandMilitaryUnit):
        return {"type": "disband_military_unit",
                "technology_id": action.technology_id}
    raise TypeError("unsupported action type")


def action_from_data(data: object) -> Action:
    """Parse untrusted JSON data; TTAGame still performs rule validation."""
    if not isinstance(data, dict) or type(data.get("type")) is not str:
        raise ValueError("action must be an object with a string type")
    action_type = data["type"]

    def text(key: str) -> str:
        value = data.get(key)
        if type(value) is not str or not value:
            raise ValueError(f"{key} must be a non-empty string")
        return value

    def token_layout(key: str) -> tuple[tuple[str, int], ...]:
        raw = data.get(key)
        if not isinstance(raw, list):
            raise ValueError(f"{key} must be a list")
        parsed: list[tuple[str, int]] = []
        for item in raw:
            if (not isinstance(item, list) or len(item) != 2
                    or type(item[0]) is not str or type(item[1]) is not int
                    or item[1] < 0):
                raise ValueError("invalid payment entry")
            parsed.append((item[0], item[1]))
        return tuple(parsed)

    def payment() -> TokenPayment:
        return TokenPayment(token_layout("payment"))

    def gain(key: str) -> TokenGain:
        return TokenGain(token_layout(key))

    def blue_loss(key: str) -> BlueTokenLoss:
        raw = data.get(key)
        if not isinstance(raw, dict) or type(raw.get("from_bank")) is not int or raw["from_bank"] < 0:
            raise ValueError("invalid blue-token return choice")
        entries = raw.get("from_technologies")
        if not isinstance(entries, list):
            raise ValueError("invalid blue-token return choice")
        parsed = []
        for item in entries:
            if (not isinstance(item, list) or len(item) != 2 or type(item[0]) is not str
                    or type(item[1]) is not int or item[1] <= 0):
                raise ValueError("invalid blue-token return entry")
            parsed.append((item[0], item[1]))
        return BlueTokenLoss(raw["from_bank"], tuple(parsed))

    def nonnegative_integer(key: str) -> int:
        value = data.get(key)
        if type(value) is not int or value < 0:
            raise ValueError(f"{key} must be a nonnegative integer")
        return value

    def gutenberg_flag() -> bool:
        value = data.get("use_gutenberg", False)
        if type(value) is not bool:
            raise ValueError("use_gutenberg must be a boolean")
        return value

    def jobs_flag() -> bool:
        value = data.get("use_jobs", False)
        if type(value) is not bool:
            raise ValueError("use_jobs must be a boolean")
        return value

    def bach_flag() -> bool:
        value = data.get("use_bach", False)
        if type(value) is not bool:
            raise ValueError("use_bach must be a boolean")
        return value

    if action_type == "take_card":
        slot = data.get("slot")
        if type(slot) is not int:
            raise ValueError("slot must be an integer")
        return TakeCard(slot, gutenberg_flag())
    if action_type == "recruit_with_barbarossa":
        return RecruitWithBarbarossa(text("technology_id"),
                                    TokenPayment(token_layout("food_payment")), payment())
    if action_type == "end_turn":
        return EndTurn()
    if action_type == "skip_political_action":
        return SkipPoliticalAction()
    if action_type == "hold_olympics":
        return HoldOlympics()
    if action_type == "skip_olympics":
        return SkipOlympics()
    if action_type == "peek_fleming_hand":
        target = data.get("target_player_id")
        if type(target) is not int:
            raise ValueError("target_player_id must be an integer")
        return PeekFlemingHand(target)
    if action_type == "skip_fleming_peek":
        return SkipFlemingPeek()
    if action_type == "remove_alexander":
        return RemoveAlexander()
    if action_type == "use_catherine_ability":
        return UseCatherineAbility()
    if action_type == "colonize_with_columbus":
        return ColonizeWithColumbus(text("instance_id"))
    if action_type == "colonize_with_suez":
        return ColonizeWithSuez(text("instance_id"))
    if action_type == "skip_suez_colonization":
        return SkipSuezColonization()
    if action_type == "reveal_united_nations_event":
        return RevealUnitedNationsEvent(text("instance_id"))
    if action_type == "skip_united_nations_event":
        return SkipUnitedNationsEvent()
    if action_type == "prepare_event":
        return PrepareEvent(text("instance_id"))
    if action_type == "bid_colony":
        amount = data.get("amount")
        if type(amount) is not int:
            raise ValueError("amount must be an integer")
        return BidColony(amount)
    if action_type == "pass_colony":
        return PassColony()
    if action_type == "send_colonists":
        units = data.get("units")
        cards = data.get("bonus_cards", [])
        cook_cards = data.get("cook_cards", [])
        isabella_ore = data.get("isabella_ore", 0)
        if (type(units) is not list or type(cards) is not list or type(cook_cards) is not list
                or type(isabella_ore) is not int
                or any(type(unit) is not list or len(unit) != 2
                       or type(unit[0]) is not str or type(unit[1]) is not int
                       for unit in units)
                or any(type(card) is not str for card in (*cards, *cook_cards))):
            raise ValueError("invalid colonization force")
        return SendColonists(tuple((key, count) for key, count in units), tuple(cards),
                             isabella_ore, tuple(cook_cards))
    if action_type == "choose_colony_reward":
        return ChooseColonyReward(text("kind"))
    if action_type == "submit_event_choice":
        technology_id = (text("technology_id")
                         if "technology_id" in data else None)
        return SubmitEventChoice(
            text("effect_id"), text("choice"), technology_id,
            payment() if "payment" in data else None, jobs_flag(),
            data.get("food_amount"), data.get("resource_amount"),
            text("instance_id") if "instance_id" in data else None,
            blue_loss("blue_loss") if "blue_loss" in data else None,
            data.get("target_player_id"),
            text("source_technology_id") if "source_technology_id" in data else None,
            data.get("slot"),
        )
    if action_type == "declare_aggression":
        target = data.get("target_player_id")
        if type(target) is not int:
            raise ValueError("target_player_id must be an integer")
        return DeclareAggression(text("instance_id"), target,
                                  text("himeji_unit_id") if "himeji_unit_id" in data else None)
    if action_type == "declare_war":
        target = data.get("target_player_id")
        if type(target) is not int:
            raise ValueError("target_player_id must be an integer")
        return DeclareWar(text("instance_id"), target)
    if action_type == "offer_pact":
        target = data.get("target_player_id")
        role = data.get("proposer_is_a", True)
        if type(target) is not int or type(role) is not bool:
            raise ValueError("invalid pact target or role")
        return OfferPact(text("instance_id"), target, role)
    if action_type == "respond_pact":
        accept = data.get("accept")
        if type(accept) is not bool:
            raise ValueError("accept must be a boolean")
        return RespondPact(accept)
    if action_type == "cancel_pact":
        return CancelPact(nonnegative_integer("proposer_id"))
    if action_type == "exchange_pact_goods":
        return ExchangePactGoods(nonnegative_integer("proposer_id"))
    if action_type == "defend_aggression":
        cards = data.get("instance_ids")
        if not isinstance(cards, list) or any(type(key) is not str or not key for key in cards):
            raise ValueError("instance_ids must be a list of card IDs")
        return DefendAggression(tuple(cards),
                                 text("himeji_unit_id") if "himeji_unit_id" in data else None)
    if action_type == "concede_aggression":
        return ConcedeAggression()
    if action_type == "choose_himeji_unit":
        return ChooseHimejiUnit(
            text("technology_id") if "technology_id" in data else None)
    if action_type == "submit_attack_choice":
        food = data.get("food_amount")
        resources = data.get("resource_amount")
        if (food is not None and type(food) is not int
                or resources is not None and type(resources) is not int):
            raise ValueError("attack amounts must be integers")
        return SubmitAttackChoice(
            text("choice"), food, resources,
            text("technology_id") if "technology_id" in data else None,
            text("instance_id") if "instance_id" in data else None,
            blue_loss("blue_loss") if "blue_loss" in data else None,
            text("card_id") if "card_id" in data else None,
        )
    if action_type == "submit_technology_war":
        technology_ids = data.get("technology_ids")
        if (not isinstance(technology_ids, list)
                or any(type(key) is not str or not key for key in technology_ids)):
            raise ValueError("technology_ids must be a list of card IDs")
        return SubmitTechnologyWar(
            tuple(technology_ids),
            blue_loss("blue_loss") if "blue_loss" in data else None,
        )
    if action_type == "discard_military_card":
        return DiscardMilitaryCard(text("instance_id"))
    if action_type == "play_tactic":
        return PlayTactic(text("instance_id"))
    if action_type == "copy_tactic":
        return CopyTactic(text("instance_id"))
    if action_type == "use_wonder_ability":
        return UseWonderAbility(text("wonder_id"))
    if action_type == "exchange_wonder_tokens":
        return ExchangeWonderTokens(text("wonder_id"), nonnegative_integer("tokens"), gain("resource_gain"))
    if action_type == "choose_boudica_reward":
        reward = text("reward")
        if reward not in {"food", "resources", "science"}:
            raise ValueError("invalid Boudica reward")
        return ChooseBoudicaReward(reward, gain("gain") if "gain" in data else None)
    if action_type == "choose_saladin_bonus":
        bonus = text("bonus")
        if bonus not in {"strength", "civil_actions"}:
            raise ValueError("invalid Saladin bonus")
        return ChooseSaladinBonus(bonus)
    if action_type == "choose_churchill_benefit":
        benefit = text("benefit")
        if benefit not in {"culture", "military"}:
            raise ValueError("invalid Churchill benefit")
        return ChooseChurchillBenefit(benefit)
    if action_type == "develop_technology":
        return DevelopTechnology(text("technology_id"), gutenberg_flag(), jobs_flag())
    if action_type == "change_government":
        revolution = data.get("revolution")
        if type(revolution) is not bool:
            raise ValueError("revolution must be a boolean")
        return ChangeGovernment(text("technology_id"), revolution, jobs_flag())
    if action_type == "play_leader":
        wonder_id = text("homer_wonder_id") if data.get("homer_wonder_id") is not None else None
        use_hammurabi = data.get("use_hammurabi", False)
        if type(use_hammurabi) is not bool:
            raise ValueError("use_hammurabi must be a boolean")
        return PlayLeader(text("leader_id"), wonder_id,
                          blue_loss("blue_loss") if "blue_loss" in data else None,
                          use_hammurabi)
    if action_type == "return_blue_tokens":
        return ReturnBlueTokens(blue_loss("blue_loss"))
    if action_type == "play_action_card":
        return PlayActionCard(text("card_id"))
    if action_type == "play_build_action_card":
        return PlayBuildActionCard(
            text("card_id"), text("technology_id"),
            nonnegative_integer("resource_cost"), payment(),
        )
    if action_type == "play_upgrade_action_card":
        return PlayUpgradeActionCard(
            text("card_id"), text("source_id"), text("target_id"),
            nonnegative_integer("resource_cost"), payment(),
        )
    if action_type == "play_population_action_card":
        return PlayPopulationActionCard(
            text("card_id"), nonnegative_integer("food_cost"), payment(),
            gain("food_gain"),
        )
    if action_type == "play_stored_goods_action_card":
        return PlayStoredGoodsActionCard(
            text("card_id"), gain("food_gain"), gain("resource_gain"),
        )
    if action_type == "play_reserve_action_card":
        gain_kind = text("gain_kind")
        if gain_kind not in {"food", "resources"}:
            raise ValueError("gain_kind must be food or resources")
        return PlayReserveActionCard(
            text("card_id"), gain_kind, nonnegative_integer("amount"),
            gain("gain"),
        )
    if action_type == "play_technology_action_card":
        return PlayTechnologyActionCard(
            text("card_id"), text("technology_id"),
            nonnegative_integer("science_cost"),
            nonnegative_integer("science_gain"),
            jobs_flag(),
        )
    if action_type == "play_wonder_action_card":
        return PlayWonderActionCard(
            text("card_id"), text("wonder_id"),
            nonnegative_integer("resource_cost"), payment(),
            gain("food_gain") if "food_gain" in data else None,
        )
    if action_type == "build_wonder":
        stages = nonnegative_integer("stages")
        if stages < 1:
            raise ValueError("stages must be a positive integer")
        return BuildWonder(
            text("wonder_id"), stages,
            nonnegative_integer("resource_cost"), payment(),
            (nonnegative_integer("target_player_id")
             if "target_player_id" in data else None),
            gain("food_gain") if "food_gain" in data else None,
        )
    if action_type == "increase_population":
        return IncreasePopulation(payment())
    if action_type == "build":
        return Build(text("technology_id"), payment(), gutenberg_flag())
    if action_type == "upgrade":
        return Upgrade(text("source_id"), text("target_id"), payment(), gutenberg_flag(), bach_flag())
    if action_type == "destroy":
        return Destroy(text("technology_id"))
    if action_type == "build_military_unit":
        return BuildMilitaryUnit(text("technology_id"), payment())
    if action_type == "upgrade_military_unit":
        return UpgradeMilitaryUnit(
            text("source_id"), text("target_id"), payment(),
        )
    if action_type == "disband_military_unit":
        return DisbandMilitaryUnit(text("technology_id"))
    raise ValueError(f"unknown action type: {action_type}")
