"""Readable features for legal action candidates, without rule decisions."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from tta.engine import actions as engine_actions
from tta.engine.actions import Action, action_to_data


_FAMILY_TYPES: dict[str, tuple[type, ...]] = {
    "flow": (
        engine_actions.EndTurn, engine_actions.SkipPoliticalAction,
        engine_actions.SkipOlympics, engine_actions.SkipFlemingPeek,
        engine_actions.SkipSuezColonization,
        engine_actions.SkipUnitedNationsEvent, engine_actions.PassColony,
        engine_actions.ConcedeAggression,
    ),
    "take_card": (engine_actions.TakeCard,),
    "play_card": (
        engine_actions.PrepareEvent, engine_actions.ColonizeWithColumbus,
        engine_actions.ColonizeWithSuez,
        engine_actions.RevealUnitedNationsEvent,
        engine_actions.DeclareAggression, engine_actions.DeclareWar,
        engine_actions.OfferPact, engine_actions.PlayTactic,
        engine_actions.DevelopTechnology, engine_actions.ChangeGovernment,
        engine_actions.PlayLeader, engine_actions.PlayActionCard,
        engine_actions.PlayBuildActionCard,
        engine_actions.PlayUpgradeActionCard,
        engine_actions.PlayPopulationActionCard,
        engine_actions.PlayStoredGoodsActionCard,
        engine_actions.PlayReserveActionCard,
        engine_actions.PlayTechnologyActionCard,
        engine_actions.PlayWonderActionCard,
    ),
    "board": (
        engine_actions.ExchangeWonderTokens, engine_actions.UseWonderAbility,
        engine_actions.ExchangePactGoods, engine_actions.BuildWonder,
        engine_actions.IncreasePopulation, engine_actions.Build,
        engine_actions.Upgrade, engine_actions.Destroy,
        engine_actions.BuildMilitaryUnit,
        engine_actions.UpgradeMilitaryUnit,
        engine_actions.DisbandMilitaryUnit,
        engine_actions.RecruitWithBarbarossa, engine_actions.CopyTactic,
    ),
    "political_ability": (
        engine_actions.RemoveAlexander,
        engine_actions.UseCatherineAbility, engine_actions.CancelPact,
    ),
    "response": (
        engine_actions.HoldOlympics, engine_actions.PeekFlemingHand,
        engine_actions.BidColony, engine_actions.SendColonists,
        engine_actions.ChooseColonyReward,
        engine_actions.SubmitEventChoice, engine_actions.RespondPact,
        engine_actions.DefendAggression,
        engine_actions.ChooseHimejiUnit,
        engine_actions.SubmitAttackChoice,
        engine_actions.SubmitTechnologyWar,
        engine_actions.DiscardMilitaryCard,
        engine_actions.ReturnBlueTokens,
        engine_actions.ChooseBoudicaReward,
        engine_actions.ChooseSaladinBonus,
        engine_actions.ChooseChurchillBenefit,
    ),
}

ACTION_FAMILY_BY_TYPE = {
    action_type: family
    for family, action_types in _FAMILY_TYPES.items()
    for action_type in action_types
}


def _card(face: Mapping[str, Any]) -> dict[str, Any]:
    return {"card_id": face.get("card_id", face.get("id")),
            "age": face["age"], "kind": face["kind"]}


def _visible_instances(observation: Mapping[str, Any],
                       decision_player_id: int) -> dict[str, dict[str, Any]]:
    """Index only faces actually available to this seat's observation."""
    visible: dict[str, dict[str, Any]] = {}

    def add(face: Mapping[str, Any] | None) -> None:
        if face is not None and isinstance(face.get("instance_id"), str):
            visible[face["instance_id"]] = _card(face)

    for face in observation["civil_row"]:
        add(face)
    for player in observation["players"]:
        for face in player["civil_hand"]:
            add(face)
        add(player["leader"])
        add(player["unfinished_wonder"])
        for face in (*player["completed_wonders"], *player["colonies"]):
            add(face)
        for tactic in player["private_tactics"]:
            add(tactic["card"])
        if player["player_id"] == decision_player_id:
            for face in player["military_hand"] or ():
                add(face)
    for tactic in observation["common_tactics"]:
        add(tactic["card"])
    for pact in observation["active_pacts"]:
        add(pact["card"])
    for face in observation["past_events"]:
        add(face)
    for key in (
        "pending_event", "pending_pact", "pending_aggression",
        "pending_colonization", "pending_attack_choice",
        "pending_himeji_war",
    ):
        if pending := observation[key]:
            add(pending["card"])
            if key == "pending_event":
                for face in pending["candidates"]:
                    add(face)
    for war in observation["pending_wars"]:
        add(war["card"])
    return visible


def _visible_wonder_from_civil_instance(observation: Mapping[str, Any],
                                        decision_player_id: int,
                                        instance_id: str) -> dict[str, Any] | None:
    """Resolve the one civil-instance choice without changing observation schema.

    Civil instance keys are constructed as civil-{age}-{card_id}-{copy} by the
    engine. Validate the decoded name against this seat's completed wonders;
    the raw key is never returned as a model feature.
    """
    for player in observation["players"]:
        if player["player_id"] != decision_player_id:
            continue
        for face in player["completed_wonders"]:
            prefix = f"civil-{face['age']}-{face['card_id']}-"
            if instance_id.startswith(prefix) and instance_id[len(prefix):].isdigit():
                return _card(face)
    return None


def _visible_attack_target_from_civil_instance(observation: Mapping[str, Any],
                                               instance_id: str) -> dict[str, Any] | None:
    pending = observation["pending_attack_choice"]
    if pending is None:
        return None
    defender = next((player for player in observation["players"]
                     if player["player_id"] == pending["defender_id"]), None)
    if defender is None:
        return None
    for face in (defender["leader"], defender["unfinished_wonder"]):
        if face is None:
            continue
        prefix = f"civil-{face['age']}-{face['card_id']}-"
        if instance_id.startswith(prefix) and instance_id[len(prefix):].isdigit():
            return _card(face)
    return None


def encode_legal_actions(observation: Mapping[str, Any],
                         decision_player_id: int,
                         legal_actions: Sequence[Action]) -> list[dict[str, Any]]:
    """Encode candidates in input order; index i still names legal_actions[i].

    The returned dicts are model features, not executable actions. In
    particular, private/public instance IDs are used only to resolve visible
    card faces here and never appear in the result.
    """
    players = observation["players"]
    player_count = len(players)
    if player_count not in (2, 3, 4) or type(decision_player_id) is not int \
            or not 0 <= decision_player_id < player_count:
        raise ValueError("decision_player_id must name a seat in a 2-4 player view")
    if {player["player_id"] for player in players} != set(range(player_count)):
        raise ValueError("observation must contain each player exactly once")
    visible = _visible_instances(observation, decision_player_id)
    encoded = []
    for action in legal_actions:
        family = ACTION_FAMILY_BY_TYPE.get(type(action))
        if family is None:
            raise TypeError(f"unencoded action type: {type(action).__name__}")
        source = action_to_data(action)
        kind = source.pop("type")
        params: dict[str, Any] = {}
        for key, value in source.items():
            if key == "instance_id":
                card = visible.get(value)
                if card is None and kind == "submit_event_choice" \
                        and source["choice"] == "ruin_wonder":
                    card = _visible_wonder_from_civil_instance(
                        observation, decision_player_id, value)
                if card is None and kind == "submit_attack_choice" \
                        and source["choice"] in {"infiltrate_leader", "infiltrate_wonder",
                                                 "infiltrate_return_blue"}:
                    card = _visible_attack_target_from_civil_instance(observation, value)
                if card is None:
                    raise ValueError(f"action references an unseen card: {kind}")
                params["card"] = card
            elif key in {"instance_ids", "bonus_cards", "cook_cards"}:
                try:
                    params["cards" if key == "instance_ids" else key] = [
                        visible[instance_id] for instance_id in value
                    ]
                except KeyError as exc:
                    raise ValueError(f"action references an unseen card: {kind}") from exc
            elif key.endswith("player_id") or key == "proposer_id":
                params[key.removesuffix("_id") + "_offset"] = (
                    value - decision_player_id) % player_count
            else:
                params[key] = value
        if "slot" in params and kind in {"take_card", "submit_event_choice"}:
            face = observation["civil_row"][params["slot"]]
            params["row_card"] = None if face is None else _card(face)
        encoded.append({"family": family, "kind": kind, "params": params})
    return encoded
