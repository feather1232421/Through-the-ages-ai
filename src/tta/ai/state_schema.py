"""Field paths emitted by the seat-scoped state encoders."""


def state_field_paths() -> set[str]:
    paths = {"public/schema_version", "players/schema_version",
             "private/schema_version", "players/players/length"}

    def add(prefix: str, names: str) -> None:
        paths.update(f"{prefix}/{name}" for name in names.split())

    def card(prefix: str, *, optional: bool = False) -> None:
        if optional:
            paths.add(prefix)
        add(prefix, "card_id age kind")

    def sequence(prefix: str, names: str = "") -> None:
        paths.add(f"{prefix}/length")
        if names:
            add(f"{prefix}/*", names)

    player = "players/players/*"
    add(player, "offset unfinished_wonder_progress")
    add(f"{player}/banks", "yellow_bank blue_bank worker_pool "
        "yellow_tokens_out_of_game future_yellow_tokens")
    add(f"{player}/resources", "food ore science culture")
    add(f"{player}/production", "food_production ore_production science_production "
        "culture_production strength happiness colonization_bonus")
    add(f"{player}/actions", "civil_actions military_actions available_civil_actions "
        "available_military_actions civil_hand_limit military_hand_limit "
        "temporary_military_actions")
    add(f"{player}/upkeep", "population_cost required_happiness discontent_workers "
        "ignored_discontent_workers food_consumption corruption faces_uprising "
        "hybrid_war_happiness_penalty")
    add(f"{player}/government", "card_id age urban_building_limit")
    card(f"{player}/leader", optional=True)
    card(f"{player}/unfinished_wonder", optional=True)
    for name in ("civil_hand", "colonies"):
        prefix = f"{player}/{name}"
        sequence(prefix)
        card(f"{prefix}/*")
    sequence(f"{player}/military_hand", "card_id age")
    prefix = f"{player}/technologies"
    sequence(prefix, "workers blue_tokens research_cost build_cost "
             "effective_build_cost food ore science_production culture_production "
             "strength happiness")
    card(f"{prefix}/*/card")
    prefix = f"{player}/completed_wonders"
    sequence(prefix, "destroyed retained_blue_tokens attached_homer")
    card(f"{prefix}/*/card")
    prefix = f"{player}/current_tactic"
    paths.add(prefix)
    add(prefix, "sun_tzu_legacy")
    card(f"{prefix}/card")
    prefix = f"{player}/private_tactics"
    sequence(prefix, "sun_tzu_legacy")
    card(f"{prefix}/*/card")
    for name in ("effective_research_costs", "gutenberg_research_costs"):
        paths.add(f"{player}/{name}/entry")
    add(f"{player}/leader_ability_costs", "food ore")
    add(f"{player}/status", "catherine_used_this_game hammurabi_used_this_turn "
        "gutenberg_used_this_turn bach_used_this_turn saladin_bonus "
        "action_card_bonus action_card_bonus_used_this_turn "
        "hammurabi_conversion_available homer_legacy_happiness "
        "leader_military_resources temporary_military_science "
        "churchill_used_this_turn leader_construction_resources "
        "leader_replaced_this_turn leader_replacement_refund "
        "wonder_stages_per_action temporary_military_resources tactic_used_this_turn "
        "technologies_developed_this_turn")
    sequence(f"{player}/status/wonder_abilities_used_this_turn", "")
    paths.add(f"{player}/status/wonder_abilities_used_this_turn/*")

    add("public", "player_count age phase turn_owner_offset starting_player_offset "
        "civil_deck_count military_deck_count final_turns_remaining nobel_prize_established")
    sequence("public/civil_row", "take_cost")
    card("public/civil_row/*/card", optional=True)
    sequence("public/civil_selection")
    paths.add("public/remaining_civil_cards/entry")
    card("public/civil_selection/*")
    sequence("public/common_tactics", "sun_tzu_legacy")
    card("public/common_tactics/*/card")
    sequence("public/active_pacts", "proposer_offset target_offset a_offset b_offset")
    card("public/active_pacts/*/card")
    sequence("public/active_pacts/*/exchange_used_offsets", "")
    paths.add("public/active_pacts/*/exchange_used_offsets/*")
    sequence("public/pending_wars", "attacker_offset defender_offset red_cost "
             "happiness_penalty")
    card("public/pending_wars/*/card")
    for name in ("current", "future"):
        prefix = f"public/events/{name}"
        add(prefix, "count")
        sequence(f"{prefix}/by_age", "")
        paths.add(f"{prefix}/by_age/*")
    add("public/events/current", "revealed_since_shuffle")
    for name in ("current/origin_snapshot", "future/origins_by_age"):
        sequence(f"public/events/{name}", "source player_offset age count")
    paths.add("public/events/past_by_card/entry")

    pending = "public/pending"
    add(f"{pending}/event", "revealer_offset")
    card(f"{pending}/event/card")
    sequence(f"{pending}/event/submitted_offsets", "")
    paths.add(f"{pending}/event/submitted_offsets/*")
    sequence(f"{pending}/event/candidates")
    card(f"{pending}/event/candidates/*")
    add(f"{pending}/pact", "proposer_offset target_offset a_offset b_offset")
    card(f"{pending}/pact/card")
    add(f"{pending}/aggression", "attacker_offset defender_offset "
        "attacker_strength defender_strength")
    card(f"{pending}/aggression/card")
    add(f"{pending}/colonization", "revealer_offset stage bid winner_offset")
    card(f"{pending}/colonization/card")
    sequence(f"{pending}/colonization/active_offsets", "")
    paths.add(f"{pending}/colonization/active_offsets/*")
    add(f"{pending}/attack_choice", "attacker_offset defender_offset "
        "chooser_offset raid_step")
    card(f"{pending}/attack_choice/card")
    add(f"{pending}/technology_war", "turn_owner_offset winner_offset "
        "loser_offset science_limit stage")
    add(f"{pending}/himeji_war", "attacker_offset defender_offset")
    card(f"{pending}/himeji_war/card")
    for name in ("participant_offsets", "submitted_offsets"):
        sequence(f"{pending}/himeji_war/{name}", "")
        paths.add(f"{pending}/himeji_war/{name}/*")

    card("private/joan_top_event", optional=True)
    sequence("private/own_prepared_events", "pile count revealed_count")
    card("private/own_prepared_events/*/card")
    sequence("private/nostradamus_seen_events", "pile")
    card("private/nostradamus_seen_events/*/card")
    paths.add("private/fleming_last_peek")
    add("private/fleming_last_peek", "target_offset")
    sequence("private/fleming_last_peek/cards", "card_id age")
    return paths
