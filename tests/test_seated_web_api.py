"""Seat login and fixed per-player observations over the HTTP adapter."""

import asyncio
import json
import httpx
import pytest

from tta.server.app import app, _matches
from tta.engine.game import TTAGame
from test_age_a_choice_events import choice_event_game


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver",
    ) as value:
        yield value


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.anyio
async def test_all_claimed_seats_can_export_record_after_game(client):
    host = (await client.post("/api/matches", json={
        "player_count": 2, "seats": ["human", "human"],
        "play_mode": "seated", "seed": 73,
    })).json()
    url = f"/api/matches/{host['match_id']}/record"
    guest = (await client.post(f"/api/matches/{host['match_id']}/join",
                               json={"player_id": 1})).json()
    assert (await client.get(url, headers=auth(host["seat_token"]))).status_code == 403
    assert (await client.get(url, headers=auth(guest["seat_token"]))).status_code == 403

    game = _matches[host["match_id"]].match.game
    _matches[host["match_id"]].player_names = ("Alice", "小明")
    game.phase = "game_over"
    assert (await client.get(url)).status_code == 401
    for token in (host["seat_token"], guest["seat_token"]):
        response = await client.get(url, headers=auth(token))
        assert response.status_code == 200
        lines = response.json()["jsonl"].splitlines()
        assert json.loads(lines[1]) == {
            "type": "match_metadata", "player_names": ["Alice", "小明"],
            "seat_types": ["human", "human"],
        }
        assert "\n".join((lines[0], *lines[2:])) + "\n" == game.to_jsonl()
        assert TTAGame.from_jsonl(response.json()["jsonl"]).observation(0) == (
            TTAGame.from_jsonl(game.to_jsonl()).observation(0))
        shared = await client.get(url, params={"hide_names": True}, headers=auth(token))
        redacted = shared.json()["jsonl"].splitlines()
        assert json.loads(redacted[1])["player_names"] == ["玩家 1", "玩家 2"]
        assert [redacted[0], *redacted[2:]] == [lines[0], *lines[2:]]


@pytest.mark.anyio
async def test_two_seats_keep_their_own_views_and_hidden_military_cards(client):
    created = await client.post("/api/matches", json={
        "player_count": 2, "seats": ["human", "human"],
        "seed": 23, "play_mode": "seated",
    })
    assert created.status_code == 201
    host = created.json()
    match_id = host["match_id"]
    url = f"/api/matches/{match_id}"
    assert host["viewer_id"] == 0
    assert host["seat_claimed"] == [True, False]
    assert "seat_token" in host
    assert (await client.get(url)).status_code == 401
    assert (await client.get(url, headers=auth("wrong"))).status_code == 401
    assert (await client.get(f"{url}/civil-card-catalog")).status_code == 401
    assert (await client.post(f"{url}/actions", json={
        "player_id": 0, "action": {"type": "end_turn"},
    })).status_code == 401
    assert (await client.get(f"{url}/record", headers=auth(host["seat_token"]))).status_code == 403

    joined = await client.post(f"{url}/join", json={"player_id": 1})
    assert joined.status_code == 200
    guest = joined.json()
    assert guest["viewer_id"] == 1
    assert guest["seat_token"] != host["seat_token"]
    assert (await client.post(f"{url}/join", json={"player_id": 1})).status_code == 409
    assert (await client.post(f"{url}/join", json={"player_id": 4})).status_code == 422

    guest_view = (await client.get(url, headers=auth(guest["seat_token"]))).json()
    assert guest_view["viewer_id"] == 1
    assert guest_view["legal_actions"] == []
    assert guest_view["seat_claimed"] == [True, True]
    assert "seat_token" not in guest_view
    assert (await client.post(f"{url}/actions", headers=auth(guest["seat_token"]),
                              json={"player_id": 0, "action": {"type": "end_turn"}})).status_code == 403
    assert (await client.post(f"{url}/undo", headers=auth(guest["seat_token"]),
                              json={"player_id": 0})).status_code == 403

    first = await client.post(f"{url}/actions", headers=auth(host["seat_token"]),
                              json={"player_id": 0, "action": {"type": "end_turn"}})
    assert first.status_code == 200
    assert first.json()["viewer_id"] == 0
    assert first.json()["observation"]["current_player"] == 1
    assert first.json()["legal_actions"] == []
    assert (await client.post(f"{url}/actions", headers=auth(host["seat_token"]),
                              json={"player_id": 0, "action": {"type": "end_turn"}})).status_code == 409
    assert (await client.get(url, headers=auth(host["seat_token"]))).json()["viewer_id"] == 0
    assert (await client.get(url, headers=auth(guest["seat_token"]))).json()["viewer_id"] == 1

    second = await client.post(f"{url}/actions", headers=auth(guest["seat_token"]),
                               json={"player_id": 1, "action": {"type": "end_turn"}})
    assert second.status_code == 200
    assert second.json()["viewer_id"] == 1
    assert second.json()["observation"]["current_player"] == 0
    assert second.json()["legal_actions"] == []

    await client.post(f"{url}/actions", headers=auth(host["seat_token"]),
                      json={"player_id": 0, "action": {"type": "skip_political_action"}})
    await client.post(f"{url}/actions", headers=auth(host["seat_token"]),
                      json={"player_id": 0, "action": {"type": "end_turn"}})
    own = (await client.get(url, headers=auth(host["seat_token"]))).json()
    other = (await client.get(url, headers=auth(guest["seat_token"]))).json()
    assert own["viewer_id"] == 0 and other["viewer_id"] == 1
    assert own["observation"]["players"][0]["military_hand"]
    assert other["observation"]["players"][0]["military_hand"] is None
    assert other["observation"]["players"][0]["military_hand_count"] == len(
        own["observation"]["players"][0]["military_hand"])
    assert own["observation"]["players"][0]["civil_hand"] == other["observation"]["players"][0]["civil_hand"]


@pytest.mark.anyio
async def test_seat_login_rejects_ai_seat_and_server_advances_ai(client):
    created = await client.post("/api/matches", json={
        "player_count": 2, "seats": ["random", "human"],
        "play_mode": "seated", "seed": 13,
    })
    assert created.status_code == 201
    state = created.json()
    assert state["viewer_id"] == 1
    seat_token = state["seat_token"]
    for _ in range(10):
        if state["observation"]["current_player"] == 1:
            break
        await asyncio.sleep(0.2)
        state = (await client.get(f"/api/matches/{state['match_id']}",
                                  headers=auth(seat_token))).json()
    assert state["observation"]["current_player"] == 1
    assert state["revision"] > 0
    url = f"/api/matches/{state['match_id']}"
    assert (await client.post(f"{url}/join", json={"player_id": 0})).status_code == 422
    advanced = await client.post(
        f"{url}/actions", headers=auth(seat_token),
        json={"player_id": 1, "action": {"type": "end_turn"}},
    )
    assert advanced.status_code == 200
    assert advanced.json()["viewer_id"] == 1
    latest = advanced.json()
    for _ in range(10):
        if latest["observation"]["current_player"] != 0:
            break
        await asyncio.sleep(0.2)
        latest = (await client.get(url, headers=auth(seat_token))).json()
    assert latest["revision"] > state["revision"] + 1


@pytest.mark.anyio
async def test_concurrent_duplicate_submission_changes_the_match_once(client):
    created = await client.post("/api/matches", json={
        "player_count": 2, "seats": ["human", "human"], "play_mode": "seated",
    })
    state = created.json()
    url = f"/api/matches/{state['match_id']}"
    headers = auth(state["seat_token"])
    responses = await asyncio.gather(*(
        client.post(f"{url}/actions", headers=headers,
                    json={"player_id": 0, "action": {"type": "end_turn"}})
        for _ in range(2)
    ))
    assert sorted(response.status_code for response in responses) == [200, 409]
    after = (await client.get(url, headers=headers)).json()
    assert after["revision"] == 1
    assert after["observation"]["current_player"] == 1


@pytest.mark.anyio
async def test_revision_poll_returns_no_body_until_state_changes(client):
    created = (await client.post("/api/matches", json={
        "player_count": 2, "seats": ["human", "human"], "play_mode": "seated",
    })).json()
    url = f"/api/matches/{created['match_id']}"
    headers = auth(created["seat_token"])
    unchanged = await client.get(url, params={"since_revision": created["revision"]},
                                 headers=headers)
    assert unchanged.status_code == 204
    assert unchanged.content == b""
    assert (await client.get(url, params={"since_revision": created["revision"]})).status_code == 401

    joined = await client.post(f"{url}/join", json={"player_id": 1})
    assert joined.status_code == 200
    changed = await client.get(url, params={"since_revision": created["revision"]},
                               headers=headers)
    assert changed.status_code == 200
    assert changed.json()["revision"] == created["revision"] + 1
    assert changed.json()["seat_claimed"] == [True, True]



@pytest.mark.anyio
async def test_short_room_code_and_custom_or_generated_seat_keys(client):
    created = await client.post("/api/matches", json={
        "player_count": 3, "seats": ["human", "human", "human"],
        "play_mode": "seated", "seat_key": "my-key_1",
    })
    assert created.status_code == 201
    host = created.json()
    assert len(host["match_id"]) == 5 and host["match_id"].isdigit()
    assert host["seat_token"] == "my-key_1"
    url = f"/api/matches/{host['match_id']}"
    assert (await client.get(url, headers=auth("my-key_1"))).status_code == 200

    duplicate = await client.post(f"{url}/join", json={
        "player_id": 1, "seat_key": "my-key_1",
    })
    assert duplicate.status_code == 409
    assert (await client.get(url, headers=auth("my-key_1"))).json()["seat_claimed"] == [
        True, False, False,
    ]
    invalid = await client.post(f"{url}/join", json={
        "player_id": 1, "seat_key": "abc",
    })
    assert invalid.status_code == 422
    assert (await client.post(f"{url}/join", json={
        "player_id": 1, "seat_key": "contains space",
    })).status_code == 422

    guest = (await client.post(f"{url}/join", json={
        "player_id": 1, "seat_key": "guest123",
    })).json()
    assert guest["seat_token"] == "guest123"
    assert (await client.get(url, headers=auth("guest123"))).json()["viewer_id"] == 1

    generated = (await client.post(f"{url}/join", json={"player_id": 2})).json()
    assert len(generated["seat_token"]) == 8
    assert generated["seat_token"] not in {"my-key_1", "guest123"}


@pytest.mark.anyio
async def test_room_code_collision_retries_without_replacing_old_match(client, monkeypatch):
    from importlib import import_module

    server = import_module("tta.server.app")
    old = (await client.post("/api/matches", json={"player_count": 2})).json()
    used = int(old["match_id"]) - 10000
    free = next(index for index in range(90000)
                if f"{index + 10000:05d}" not in server._matches)
    values = iter((used, free))
    monkeypatch.setattr(server, "randbelow", lambda _: next(values))

    new = (await client.post("/api/matches", json={"player_count": 2})).json()
    assert new["match_id"] == f"{free + 10000:05d}"
    assert old["match_id"] != new["match_id"]
    assert (await client.get(f"/api/matches/{old['match_id']}")).status_code == 200


@pytest.mark.anyio
async def test_forged_culture_and_illegal_move_leave_match_unchanged(client):
    created = (await client.post("/api/matches", json={
        "player_count": 2, "seats": ["human", "human"], "play_mode": "seated",
    })).json()
    url = f"/api/matches/{created['match_id']}"
    headers = auth(created["seat_token"])
    before = (await client.get(url, headers=headers)).json()

    forged = await client.post(f"{url}/actions", headers=headers, json={
        "player_id": 0,
        "action": {"type": "gain_culture", "amount": 999999},
    })
    assert forged.status_code == 422
    illegal = await client.post(f"{url}/actions", headers=headers, json={
        "player_id": 0,
        "action": {"type": "take_card", "slot": 999},
    })
    assert illegal.status_code == 409

    after = (await client.get(url, headers=headers)).json()
    assert after["revision"] == before["revision"]
    assert after["observation"] == before["observation"]


@pytest.mark.anyio
async def test_seated_market_choices_are_private_until_everyone_submits(client):
    host = (await client.post("/api/matches", json={
        "player_count": 2, "seats": ["human", "human"],
        "play_mode": "seated",
    })).json()
    url = f"/api/matches/{host['match_id']}"
    guest = (await client.post(f"{url}/join", json={"player_id": 1})).json()
    _matches[host["match_id"]].match.game = choice_event_game("development_of_markets")
    prepare = next(action for action in
                   (await client.get(url, headers=auth(host["seat_token"]))).json()["legal_actions"]
                   if action["type"] == "prepare_event")
    revealed = (await client.post(
        f"{url}/actions", headers=auth(host["seat_token"]),
        json={"player_id": 0, "action": prepare},
    )).json()
    assert revealed["observation"]["phase"] == "event_choice"
    initial = [(player["food"], player["ore"]) for player in revealed["observation"]["players"]]
    guest_before = (await client.get(url, headers=auth(guest["seat_token"]))).json()
    assert guest_before["observation"]["current_player"] == 0
    assert guest_before["can_undo"] is False
    assert guest_before["legal_actions"]
    assert all(action["type"] == "submit_event_choice"
               for action in guest_before["legal_actions"])

    host_choice = next(action for action in revealed["legal_actions"]
                       if action["choice"] == "food")
    submitted = (await client.post(
        f"{url}/actions", headers=auth(host["seat_token"]),
        json={"player_id": 0, "action": host_choice},
    )).json()
    guest_view = (await client.get(url, headers=auth(guest["seat_token"]))).json()
    assert submitted["observation"]["pending_event"]["submitted_player_ids"] == [0]
    assert guest_view["observation"]["pending_event"]["submitted_player_ids"] == [0]
    assert "choices" not in guest_view["observation"]["pending_event"]
    assert guest_view["observation"]["last_event_choice_result"] is None
    assert [(player["food"], player["ore"]) for player in
            guest_view["observation"]["players"]] == initial
    assert (await client.post(
        f"{url}/actions", headers=auth(host["seat_token"]),
        json={"player_id": 0, "action": host_choice},
    )).status_code == 409

    guest_choice = next(action for action in guest_view["legal_actions"]
                        if action["choice"] == "resources")
    settled = (await client.post(
        f"{url}/actions", headers=auth(guest["seat_token"]),
        json={"player_id": 1, "action": guest_choice},
    )).json()
    assert settled["observation"]["phase"] == "civil_action"
    assert [row["choice"] for row in
            settled["observation"]["last_event_choice_result"]["choices"]] == [
                "food", "resources",
            ]
    assert settled["observation"]["players"][0]["food"] == initial[0][0] + 2
    assert settled["observation"]["players"][1]["ore"] == initial[1][1] + 2


@pytest.mark.anyio
async def test_server_submits_ai_event_choice_without_browser_prompt(client):
    host = (await client.post("/api/matches", json={
        "player_count": 2, "seats": ["human", "random"],
        "play_mode": "seated",
    })).json()
    url = f"/api/matches/{host['match_id']}"
    _matches[host["match_id"]].match.game = choice_event_game("development_of_markets")
    prepare = next(action for action in
                   (await client.get(url, headers=auth(host["seat_token"]))).json()["legal_actions"]
                   if action["type"] == "prepare_event")
    view = (await client.post(
        f"{url}/actions", headers=auth(host["seat_token"]),
        json={"player_id": 0, "action": prepare},
    )).json()
    assert view["observation"]["phase"] == "event_choice"
    assert view["observation"]["pending_event"]["submitted_player_ids"] == [1]
    assert "choices" not in view["observation"]["pending_event"]
    choice = next(action for action in view["legal_actions"]
                  if action["choice"] == "food")
    settled = (await client.post(
        f"{url}/actions", headers=auth(host["seat_token"]),
        json={"player_id": 0, "action": choice},
    )).json()
    assert settled["observation"]["phase"] == "civil_action"
    assert len(settled["observation"]["last_event_choice_result"]["choices"]) == 2


@pytest.mark.anyio
async def test_hotseat_hands_over_between_sealed_choices(client):
    view = (await client.post("/api/matches", json={
        "player_count": 2, "seats": ["human", "human"],
        "play_mode": "hotseat",
    })).json()
    url = f"/api/matches/{view['match_id']}"
    _matches[view["match_id"]].match.game = choice_event_game("development_of_markets")
    view = (await client.get(url)).json()
    prepare = next(action for action in view["legal_actions"]
                   if action["type"] == "prepare_event")
    view = (await client.post(f"{url}/actions", json={
        "player_id": 0, "action": prepare,
    })).json()
    choice = next(action for action in view["legal_actions"]
                  if action["choice"] == "food")
    handoff = (await client.post(f"{url}/actions", json={
        "player_id": 0, "action": choice,
    })).json()
    assert handoff["viewer_id"] == 1
    assert handoff["observation"]["current_player"] == 0
    assert handoff["observation"]["players"][0]["military_hand"] is None
    assert handoff["observation"]["pending_event"]["submitted_player_ids"] == [0]
    assert all(action["type"] == "submit_event_choice"
               for action in handoff["legal_actions"])
