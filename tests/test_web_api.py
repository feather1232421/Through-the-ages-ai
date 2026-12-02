"""End-to-end HTTP tests for the first civil-card UI path."""

import asyncio
import httpx
import pytest

from tta.server.app import app


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def create_match(client, seats=None):
    response = await client.post("/api/matches", json={
        "player_count": 2,
        "seats": seats or ["human", "human"],
        "seed": 23,
    })
    assert response.status_code == 201
    return response.json()


@pytest.mark.anyio
async def test_military_catalog_is_public_and_filters_treaties_for_two_players(client):
    two_response = await client.get("/api/cards/military/catalog?player_count=2")
    three_response = await client.get("/api/cards/military/catalog?player_count=3")
    assert two_response.status_code == 200, two_response.text
    assert three_response.status_code == 200, three_response.text
    two, three = two_response.json(), three_response.json()
    assert all(card["kind"] != "treaty" for card in two["cards"])
    assert sum(card["count"] for card in three["cards"] if card["kind"] == "treaty") == 11
    treaties = [card for card in three["cards"] if card["kind"] == "treaty"]
    assert [sum(card["age"] == age for card in treaties) for age in (1, 2, 3)] == [3, 4, 4]
    assert all(card["name_zh"] and card["effect_zh"] for card in treaties)
    naval_trade = next(card for card in treaties if card["id"] == "naval_trade_agreement")
    assert "A 方" in naval_trade["effect_zh"] and "B 方" in naval_trade["effect_zh"]
    bonuses = [(card["age"], card["bonus_strength"], card["bonus_colonization"])
               for card in two["cards"] if card["kind"] == "bonus"]
    assert bonuses == [(1, 2, 1), (2, 4, 2), (3, 6, 3)]
    events = [card for card in two["cards"] if card["kind"] == "event"]
    assert [sum(card["age"] == age for card in events) for age in range(4)] == [11, 18, 18, 17]
    assert all(card["name_zh"] and card["effect_zh"] for card in events)
    assert next(card for card in events if card["id"] == "development_of_politics")["effect_zh"] == "每名玩家抽 3 张军事牌。"
    territories = [card for card in two["cards"] if card["kind"] == "territory"]
    assert [sum(card["age"] == age for card in territories) for age in (1, 2)] == [6, 7]
    assert all(card["name_zh"] and card["effect_zh"] and card["territory_rewards"]
               for card in territories)
    assert next(card for card in territories if card["id"] == "wealthy_territory")["effect_zh"] == "殖民奖励：6 资源、3 蓝标。"
    autonomous = next(card for card in territories if card["id"] == "autonomous_territory")
    assert autonomous["territory_rewards"] == {
        "center": [["science", 4], ["ore", 5], ["food", 6], ["culture", 7]],
        "left": [["white", 1]], "lower": [["blue_loss", 2]], "right": [["red", 1]],
    }
    aggressions = [card for card in two["cards"] if card["kind"] == "aggression"]
    assert [sum(card["count"] for card in aggressions if card["age"] == age)
            for age in (1, 2, 3)] == [7, 9, 9]
    assert all(card["name_zh"] and card["effect_zh"] for card in aggressions)
    assert next(card for card in aggressions if card["id"] == "occupy")["name_zh"] == "占领"
    wars = [card for card in two["cards"] if card["kind"] == "war"]
    assert {card["id"]: card["name_zh"] for card in wars} == {
        "war_over_territory": "领土战争",
        "war_over_technology": "科技战争",
        "war_over_culture": "文化战争",
        "hybrid_war": "混合战争",
    }
    assert all(card["effect_zh"] for card in wars)
    tactics = [card for card in two["cards"] if card["kind"] == "tactic"]
    assert [sum(card["count"] for card in tactics if card["age"] == age)
            for age in (1, 2, 3)] == [10, 7, 7]
    assert all(card["name_zh"] and card["tactic_face"] for card in tactics)
    assert next(card for card in tactics if card["id"] == "phalanx")["tactic_face"] == {
        "units": ["infantry", "infantry", "cavalry"],
        "strengths": [3], "strength_note": None,
    }
    assert next(card for card in tactics if card["id"] == "modern_army")["tactic_face"] == {
        "units": ["infantry", "infantry", "cavalry", "artillery"],
        "strengths": [13, 7], "strength_note": None,
    }
    assert next(card for card in tactics if card["id"] == "hussars")["tactic_face"] == {
        "units": ["cavalry", "cavalry"],
        "strengths": [2], "strength_note": "加上阵型中较低等级单位的等级",
    }
    assert {card["id"]: card["red_action_count"] for card in two["cards"]
            if card["kind"] in ("aggression", "war")} == {
        "plunder": 1, "raid": 1, "enslave": 2, "kidnap": 1,
        "plunder_ii": 1, "spy": 1, "infiltrate": 2, "raid_ii": 2, "annex": 1,
        "war_over_territory": 2, "war_over_technology": 2,
        "armed_intervention": 2, "raid_iii": 3, "plunder_iii": 1, "occupy": 3,
        "war_over_culture": 3, "hybrid_war": 2,
    }
    assert all(card["red_action_count"] is None for card in two["cards"]
               if card["kind"] not in ("aggression", "war"))
    assert all(card["effect_zh"] is None for card in two["cards"]
               if card["kind"] not in ("event", "territory", "aggression", "war", "treaty"))
    assert all(card["territory_rewards"] is None for card in two["cards"]
               if card["kind"] != "territory")
    assert all(card["tactic_face"] is None for card in two["cards"]
               if card["kind"] != "tactic")


@pytest.mark.anyio
async def test_civil_catalog_keeps_printed_in_game_cards_after_a_take(client):
    state = await create_match(client)
    url = f"/api/matches/{state['match_id']}/civil-card-catalog"
    response = await client.get(url)
    assert response.status_code == 200
    catalog = response.json()
    assert len(catalog["selection"]) == 4
    assert sum(len(group["leaders"]) + len(group["wonders"])
               for group in catalog["selection"]) == 40
    assert sum(entry["count"] for entry in catalog["cards"]) == 112
    assert all(entry["card"]["kind"] in ("action", "technology")
               for entry in catalog["cards"])
    taken = await client.post(f"/api/matches/{state['match_id']}/actions", json={
        "player_id": 0, "action": {"type": "take_card", "slot": 0},
    })
    assert taken.status_code == 200
    assert (await client.get(url)).json() == catalog


@pytest.mark.anyio
@pytest.mark.parametrize("player_count", [2, 3, 4])
async def test_political_skip_is_the_only_http_action_before_civil_phase(client, player_count):
    response = await client.post("/api/matches", json={
        "player_count": player_count, "seats": ["human"] * player_count, "seed": 29,
    })
    state = response.json()
    match_id = state["match_id"]
    for player_id in range(player_count):
        response = await client.post(f"/api/matches/{match_id}/actions", json={
            "player_id": player_id, "action": {"type": "end_turn"},
        })
        assert response.status_code == 200
        state = response.json()
    assert state["observation"]["phase"] == "political_action"
    assert state["legal_actions"] == [{"type": "skip_political_action"}]
    response = await client.post(f"/api/matches/{match_id}/actions", json={
        "player_id": 0, "action": {"type": "end_turn"},
    })
    assert response.status_code == 409
    response = await client.post(f"/api/matches/{match_id}/actions", json={
        "player_id": 0, "action": {"type": "skip_political_action"},
    })
    assert response.status_code == 200
    state = response.json()
    assert state["observation"]["phase"] == "civil_action"
    assert any(action["type"] == "end_turn" for action in state["legal_actions"])


@pytest.fixture
async def client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver",
    ) as value:
        yield value


@pytest.mark.anyio
@pytest.mark.parametrize("player_count", [2, 3, 4])
async def test_opening_exposes_public_card_roster_and_deck_counts(client, player_count):
    response = await client.post("/api/matches", json={
        "player_count": player_count, "seats": ["human"] * player_count, "seed": 239,
    })
    assert response.status_code == 201
    state = response.json()
    view = state["observation"]
    assert view["phase"] == "opening"
    assert [era["age"] for era in view["civil_card_selection"]] == [0, 1, 2, 3]
    for era in view["civil_card_selection"]:
        assert len(era["leaders"]) == (6 if player_count == 2 else 7)
        assert len(era["wonders"]) == (4 if player_count == 2 else 5)
        for group, kind in (("leaders", "leader"), ("wonders", "wonder")):
            cards = era[group]
            assert [c["card_id"] for c in cards] == sorted(c["card_id"] for c in cards)
            assert all(c["kind"] == kind and c["age"] == era["age"] and c["name_zh"] for c in cards)
    assert view["civil_deck_count"] == sum(view["remaining_civil_cards"].values())
    assert view["military_deck_count"] is None
    take = next(a for a in state["legal_actions"] if a["type"] == "take_card")
    after = (await client.post(f'/api/matches/{state["match_id"]}/actions',
                              json={"player_id": 0, "action": take})).json()["observation"]
    assert after["civil_card_selection"] == view["civil_card_selection"]
    assert after["civil_deck_count"] == view["civil_deck_count"]  # Taking a row card does not draw.


@pytest.mark.anyio
async def test_civil_row_can_be_rendered_and_taken_then_undone(client):
    state = await create_match(client)
    assert len(state["observation"]["civil_row"]) == 13
    assert state["observation"]["civil_row_costs"] == [1] * 5 + [2] * 4 + [3] * 4
    take = next(action for action in state["legal_actions"]
                if action["type"] == "take_card")

    response = await client.post(
        f'/api/matches/{state["match_id"]}/actions',
        json={"player_id": 0, "action": take},
    )
    assert response.status_code == 200
    after_take = response.json()
    assert after_take["observation"]["civil_row"][take["slot"]] is None
    assert after_take["observation"]["players"][0]["civil_hand"]
    assert after_take["can_undo"] is True

    response = await client.post(
        f'/api/matches/{state["match_id"]}/undo', json={"player_id": 0},
    )
    assert response.status_code == 200
    restored = response.json()
    assert restored["observation"]["civil_row"][take["slot"]] is not None
    assert restored["observation"]["players"][0]["civil_hand"] == []


@pytest.mark.anyio
async def test_random_seat_is_advanced_by_the_server_without_browser_requests(client):
    state = await create_match(client, ["random", "human"])
    assert state["viewer_id"] == 1
    assert state["observation"]["current_player"] == 1
    assert state["current_controller"] == "human"
    assert state["revision"] > 0
    # A source checkout returns 404. With web/dist mounted, StaticFiles rejects POST with 405.
    assert (await client.post(
        f'/api/matches/{state["match_id"]}/advance-ai')).status_code in {404, 405}


@pytest.mark.anyio
async def test_hotseat_ai_turn_never_exposes_ai_military_faces(client):
    from importlib import import_module

    created = await create_match(client, ["human", "random"])
    url = f"/api/matches/{created['match_id']}"
    assert (await client.get(f"{url}/record")).status_code == 403
    turned = await client.post(f"{url}/actions", json={
        "player_id": 0, "action": {"type": "end_turn"},
    })
    assert turned.status_code == 200
    assert turned.json()["viewer_id"] == 0
    for _ in range(10):
        if turned.json()["current_controller"] == "human":
            break
        await asyncio.sleep(0.2)
        turned = await client.get(url)
    assert turned.json()["current_controller"] == "human"
    assert turned.json()["revision"] > created["revision"] + 1

    server = import_module("tta.server.app")
    game = server._matches[created["match_id"]].match.game
    card_id = next(key for key, card in game.military_draw_cards.items()
                   if card.id == "military_bonus_i")
    game.military_decks[1].remove(card_id)
    game.players[1].military_hand.append(card_id)
    own_card_id = next(key for key, card in game.military_draw_cards.items()
                       if card.id == "military_bonus_i" and key != card_id)
    game.military_decks[1].remove(own_card_id)
    game.players[0].military_hand.append(own_card_id)
    game.current_player = 1

    state = (await client.get(url)).json()
    assert state["viewer_id"] == 0
    assert state["legal_actions"] == []
    assert state["observation"]["players"][0]["military_hand"] is None
    assert state["observation"]["players"][1]["military_hand"] is None
    assert state["observation"]["players"][1]["military_hand_count"] == 1
    assert state["observation"]["players"][1]["military_hand_ages"] == [1]

    game.current_player = 0
    restored = (await client.get(url)).json()
    assert restored["observation"]["players"][0]["military_hand"] is not None


@pytest.mark.anyio
async def test_illegal_human_action_returns_conflict_without_mutation(client):
    state = await create_match(client)
    match_id = state["match_id"]
    response = await client.post(f"/api/matches/{match_id}/actions", json={
        "player_id": 0,
        "action": {"type": "take_card", "slot": 12},
    })
    assert response.status_code == 409
    current = (await client.get(f"/api/matches/{match_id}")).json()
    assert current["observation"] == state["observation"]
    assert current["can_undo"] is False
