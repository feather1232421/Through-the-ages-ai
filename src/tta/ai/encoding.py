"""Readable first-stage encodings; no tensor or model dependency."""

from __future__ import annotations

from collections import Counter
from typing import Any, Mapping


UNKNOWN_CARD_ID = "unknown"


def _known_card(face: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "card_id": face.get("card_id", face.get("id")),
        "age": face["age"],
        "kind": face["kind"],
    }


def _card(face: Mapping[str, Any] | None) -> dict[str, Any] | None:
    return None if face is None else _known_card(face)


def _ages(rows: list[dict[str, int]]) -> list[int]:
    counts = [0, 0, 0, 0]
    for row in rows:
        counts[row["age"]] = row["count"]
    return counts


def _sorted_cards(faces: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted((_known_card(face) for face in faces),
                  key=lambda card: (card["age"], card["card_id"]))


def _sorted_mapping(values: Mapping[str, Any]) -> dict[str, Any]:
    return {key: values[key] for key in sorted(values)}


def encode_players_area(observation: Mapping[str, Any],
                        decision_player_id: int) -> dict[str, Any]:
    """Encode visible player boards in turn order, with the actor first.

    Hands remain variable-length lists. A hidden military card keeps its public
    age but uses the reserved card ID ``unknown``; hand ordering is discarded.
    """
    source_players = observation["players"]
    player_count = len(source_players)
    if player_count not in (2, 3, 4) or type(decision_player_id) is not int \
            or not 0 <= decision_player_id < player_count:
        raise ValueError("decision_player_id must name a seat in a 2-4 player view")
    by_id = {player["player_id"]: player for player in source_players}
    if set(by_id) != set(range(player_count)):
        raise ValueError("observation must contain each player exactly once")

    common_tactics = observation["common_tactics"]
    encoded = []
    for offset in range(player_count):
        player_id = (decision_player_id + offset) % player_count
        player = by_id[player_id]
        visible_military = (player["military_hand"]
                            if player_id == decision_player_id else None)
        if isinstance(visible_military, list):
            military_hand = [
                {"age": face["age"], "card_id": face["id"]}
                for face in visible_military
            ]
        else:
            military_hand = [
                {"age": age, "card_id": UNKNOWN_CARD_ID}
                for age in player["military_hand_ages"]
            ]
        military_hand.sort(key=lambda card: (card["age"], card["card_id"]))
        if len(military_hand) != player["military_hand_count"]:
            raise ValueError("military hand count disagrees with visible backs")

        tactics = (*common_tactics, *player["private_tactics"])
        current_tactic = next((
            {"card": _card(item["card"]),
             "sun_tzu_legacy": item["sun_tzu_legacy"]}
            for item in tactics
            if item["card"]["instance_id"] == player["current_tactic_instance_id"]
        ), None)
        technologies = [
            {
                "card": {"card_id": card_id, "age": state["age"],
                         "kind": state["kind"]},
                "workers": state["workers"],
                "blue_tokens": state["blue_tokens"],
                "research_cost": state["research_cost"],
                "build_cost": state["build_cost"],
                "effective_build_cost": state["effective_build_cost"],
                "food": state["food"], "ore": state["ore"],
                "science_production": state["science_production"],
                "culture_production": state["culture_production"],
                "strength": state["strength"], "happiness": state["happiness"],
            }
            for card_id, state in sorted(player["technologies"].items())
        ]
        wonders = sorted((
            {"card": _card(face), "destroyed": face["destroyed"],
             "retained_blue_tokens": face["retained_wonder_tokens"],
             "attached_homer": face["attached_leader_name"] is not None}
            for face in player["completed_wonders"]
        ), key=lambda item: (item["card"]["age"], item["card"]["card_id"]))
        encoded.append({
            "offset": offset,
            "banks": {
                key: player[key] for key in (
                    "yellow_bank", "blue_bank", "worker_pool",
                    "yellow_tokens_out_of_game", "future_yellow_tokens",
                )
            },
            "resources": {key: player[key] for key in
                          ("food", "ore", "science", "culture")},
            "production": {key: player[key] for key in (
                "food_production", "ore_production", "science_production",
                "culture_production", "strength", "happiness",
                "colonization_bonus",
            )},
            "actions": {key: player[key] for key in (
                "civil_actions", "military_actions", "available_civil_actions",
                "available_military_actions", "civil_hand_limit",
                "military_hand_limit", "temporary_military_actions",
            )},
            "upkeep": {key: player[key] for key in (
                "population_cost", "required_happiness", "discontent_workers",
                "ignored_discontent_workers", "food_consumption", "corruption",
                "faces_uprising", "hybrid_war_happiness_penalty",
            )},
            "government": {"card_id": player["government"],
                           "age": player["government_details"]["age"],
                           "urban_building_limit":
                               player["government_details"]["urban_building_limit"]},
            "technologies": technologies,
            "leader": _card(player["leader"]),
            "unfinished_wonder": _card(player["unfinished_wonder"]),
            "unfinished_wonder_progress": player["unfinished_wonder_progress"],
            "completed_wonders": wonders,
            "colonies": _sorted_cards(player["colonies"]),
            "current_tactic": current_tactic,
            "private_tactics": sorted((
                {"card": _card(item["card"]),
                 "sun_tzu_legacy": item["sun_tzu_legacy"]}
                for item in player["private_tactics"]
            ), key=lambda item: (item["card"]["age"], item["card"]["card_id"])),
            "civil_hand": _sorted_cards(player["civil_hand"]),
            "military_hand": military_hand,
            "effective_research_costs": _sorted_mapping(
                player["effective_research_costs"]),
            "gutenberg_research_costs": _sorted_mapping(
                player["gutenberg_research_costs"]),
            "leader_ability_costs": _sorted_mapping(player["leader_ability_costs"]),
            "status": {key: player[key] for key in (
                "catherine_used_this_game", "hammurabi_used_this_turn",
                "gutenberg_used_this_turn", "bach_used_this_turn",
                "saladin_bonus", "action_card_bonus",
                "action_card_bonus_used_this_turn",
                "hammurabi_conversion_available", "homer_legacy_happiness",
                "leader_military_resources", "temporary_military_science",
                "churchill_used_this_turn", "leader_construction_resources",
                "leader_replaced_this_turn", "leader_replacement_refund",
                "wonder_stages_per_action", "temporary_military_resources",
                "wonder_abilities_used_this_turn", "tactic_used_this_turn",
                "technologies_developed_this_turn",
            )},
        })
    return {"schema_version": 1, "players": encoded}


def encode_public_area(observation: Mapping[str, Any],
                       decision_player_id: int) -> dict[str, Any]:
    """Encode the shared board from one decision seat's authorized observation.

    Player references are offsets in turn order from the decision seat; zero is
    always the actor. This function never reads a TTAGame or a full game record.
    Private peeks and hand faces are intentionally outside this public block.
    """
    player_count = len(observation["players"])
    if player_count not in (2, 3, 4) or type(decision_player_id) is not int \
            or not 0 <= decision_player_id < player_count:
        raise ValueError("decision_player_id must name a seat in a 2-4 player view")

    def relative(player_id: int | None) -> int | None:
        return None if player_id is None else (player_id - decision_player_id) % player_count

    row = observation["civil_row"]
    costs = observation["civil_row_costs"]
    if len(row) != 13 or len(costs) != 13:
        raise ValueError("civil row and costs must contain 13 slots")
    # During sealed event choices, current_player remains the revealer while a
    # different seat may decide. Those costs are not the responder's costs.
    costs_belong_to_actor = observation["current_player"] == decision_player_id
    civil_row = [
        {"card": _card(face),
         "take_cost": costs[slot] if face is not None and costs_belong_to_actor else None}
        for slot, face in enumerate(row)
    ]
    civil_selection = sorted((
        _known_card(face)
        for group in observation["civil_card_selection"]
        for face in (*group["leaders"], *group["wonders"])
    ), key=lambda card: (card["age"], card["kind"], card["card_id"]))

    past_counts = Counter(
        f"{card['age']}:{card['id']}" for card in observation["past_events"]
    )

    def origins(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [
            {"source": item["source"], "player_offset": relative(item["player_id"]),
             "age": item["age"], "count": item["count"]}
            for item in rows
        ]

    pending: dict[str, Any] = {}
    if event := observation["pending_event"]:
        pending["event"] = {
            "card": _card(event["card"]),
            "revealer_offset": relative(event["revealer_id"]),
            "submitted_offsets": sorted(map(relative, event["submitted_player_ids"])),
            "candidates": [_card(card) for card in event["candidates"]],
        }
    if pact := observation["pending_pact"]:
        pending["pact"] = {
            "card": _card(pact["card"]),
            "proposer_offset": relative(pact["proposer_id"]),
            "target_offset": relative(pact["target_player_id"]),
            "a_offset": relative(pact["a_player_id"]),
            "b_offset": relative(pact["b_player_id"]),
        }
    if aggression := observation["pending_aggression"]:
        pending["aggression"] = {
            "card": _card(aggression["card"]),
            "attacker_offset": relative(aggression["attacker_id"]),
            "defender_offset": relative(aggression["defender_id"]),
            "attacker_strength": aggression["attacker_strength"],
            "defender_strength": aggression["defender_strength"],
        }
    if colony := observation["pending_colonization"]:
        pending["colonization"] = {
            "card": _card(colony["card"]),
            "revealer_offset": relative(colony["revealer_id"]),
            "stage": colony["stage"], "bid": colony["bid"],
            "winner_offset": relative(colony["winner_id"]),
            "active_offsets": sorted(map(relative, colony["active_player_ids"])),
        }
    if choice := observation["pending_attack_choice"]:
        pending["attack_choice"] = {
            "card": _card(choice["card"]),
            "attacker_offset": relative(choice["attacker_id"]),
            "defender_offset": relative(choice["defender_id"]),
            "chooser_offset": relative(choice["chooser_id"]),
            "raid_step": choice.get("raid_step"),
        }
    if choice := observation["pending_technology_war"]:
        pending["technology_war"] = {
            "turn_owner_offset": relative(choice["turn_player_id"]),
            "winner_offset": relative(choice["winner_id"]),
            "loser_offset": relative(choice["loser_id"]),
            "science_limit": choice["science_limit"],
            "stage": choice["stage"],
        }
    if choice := observation["pending_himeji_war"]:
        pending["himeji_war"] = {
            "card": _card(choice["card"]),
            "attacker_offset": relative(choice["attacker_id"]),
            "defender_offset": relative(choice["defender_id"]),
            "participant_offsets": sorted(map(relative, choice["participants"])),
            "submitted_offsets": sorted(map(relative, choice["choices"])),
        }

    common_tactics = sorted((
        {"card": _card(item["card"]), "sun_tzu_legacy": item["sun_tzu_legacy"]}
        for item in observation["common_tactics"]
    ), key=lambda item: (item["card"]["age"], item["card"]["card_id"]))
    active_pacts = sorted((
        {"card": _card(pact["card"]),
         "proposer_offset": relative(pact["proposer_id"]),
         "target_offset": relative(pact["target_player_id"]),
         "a_offset": relative(pact["a_player_id"]),
         "b_offset": relative(pact["b_player_id"]),
         "exchange_used_offsets": sorted(map(relative, pact["exchange_used_player_ids"]))}
        for pact in observation["active_pacts"]
    ), key=lambda item: (item["proposer_offset"], item["card"]["card_id"]))
    pending_wars = sorted((
        {"card": _card(war["card"]),
         "attacker_offset": relative(war["attacker_id"]),
         "defender_offset": relative(war["defender_id"]),
         "red_cost": war["red_cost"],
         "happiness_penalty": war.get("happiness_penalty", 0)}
        for war in observation["pending_wars"]
    ), key=lambda item: (item["attacker_offset"], item["card"]["card_id"]))

    return {
        "schema_version": 1,
        "player_count": player_count,
        "age": observation["current_age"],
        "phase": observation["phase"],
        "turn_owner_offset": relative(observation["turn_owner_id"]),
        "starting_player_offset": relative(observation["starting_player"]),
        "final_turns_remaining": observation["final_turns_remaining"],
        "nobel_prize_established": observation["nobel_prize_established"],
        "civil_row": civil_row,
        "civil_selection": civil_selection,
        "civil_deck_count": observation["civil_deck_count"],
        "remaining_civil_cards": dict(observation["remaining_civil_cards"]),
        "military_deck_count": observation["military_deck_count"],
        "common_tactics": common_tactics,
        "active_pacts": active_pacts,
        "pending_wars": pending_wars,
        "events": {
            "current": {
                "count": observation["current_event_count"],
                "by_age": _ages(observation["current_events_by_age"]),
                "origin_snapshot": origins(observation["current_event_origin_snapshot"]),
                "revealed_since_shuffle": observation["current_event_revealed_since_shuffle"],
            },
            "future": {
                "count": observation["future_event_count"],
                "by_age": _ages(observation["future_events_by_age"]),
                "origins_by_age": origins(observation["future_event_origins_by_age"]),
            },
            "past_by_card": dict(sorted(past_counts.items())),
        },
        "pending": pending,
    }


def encode_private_known_area(observation: Mapping[str, Any],
                              decision_player_id: int) -> dict[str, Any]:
    """Encode only the authorized observation's private remembered information."""
    player_count = len(observation["players"])
    if player_count not in (2, 3, 4) or type(decision_player_id) is not int \
            or not 0 <= decision_player_id < player_count:
        raise ValueError("decision_player_id must name a seat in a 2-4 player view")
    peek = observation["fleming_last_peek"]
    return {
        "schema_version": 1,
        "joan_top_event": _card(observation["joan_peek_card"]),
        "own_prepared_events": sorted((
            {"card": _card(item["card"]), "pile": item["pile"],
             "count": item["count"], "revealed_count": item["revealed_count"]}
            for item in observation["own_prepared_events"]
        ), key=lambda item: (item["pile"], item["card"]["age"], item["card"]["card_id"])),
        "nostradamus_seen_events": sorted((
            {"card": _card(item["card"]), "pile": item["pile"]}
            for item in observation["nostradamus_seen_events"]
        ), key=lambda item: (item["pile"], item["card"]["age"],
                             item["card"]["card_id"])),
        "fleming_last_peek": (
            {"target_offset": (peek["target_player_id"] - decision_player_id) % player_count,
             "cards": sorted((
                 {"card_id": card["id"], "age": card["age"]}
                 for card in peek["cards"]
             ), key=lambda card: (card["age"], card["card_id"]))}
            if peek is not None else None
        ),
    }
