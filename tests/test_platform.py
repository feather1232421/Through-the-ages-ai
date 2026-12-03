"""Account and room lifecycle, including login isolation after seat shuffling."""

from pathlib import Path

import httpx
import pytest

from tta.server.accounts import AccountStore
from tta.server import app as server


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(server, "_accounts", AccountStore(tmp_path / "accounts.sqlite3"))
    monkeypatch.setattr(server, "_rooms", {i: server.Room(i) for i in range(1, 4)})
    monkeypatch.setattr(server, "_matches", {})
    monkeypatch.setattr(server, "_schedule_room_sweep", lambda *_: None)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=server.app), base_url="http://testserver"
    ) as value:
        yield value


async def register(client, username):
    response = await client.post("/api/accounts/register", json={
        "username": username, "password": "example-password-123",
    })
    assert response.status_code == 201, response.text
    return response.json()


def auth(account):
    return {"Authorization": f"Bearer {account['token']}"}


@pytest.mark.anyio
async def test_accounts_persist_and_lobby_has_ten_online_limit(client):
    first = await register(client, "alpha")
    assert (await client.get("/api/lobby", headers=auth(first))).json()["online"][0]["username"] == "alpha"
    assert (await client.post("/api/accounts/register", json={
        "username": "alpha", "password": "example-password-123",
    })).status_code == 409
    assert (await client.post("/api/accounts/login", json={
        "username": "alpha", "password": "' OR 1=1 --",
    })).status_code == 401
    for index in range(2, 11):
        await register(client, f"player{index}")
    full = await client.post("/api/accounts/register", json={
        "username": "player11", "password": "example-password-123",
    })
    assert full.status_code == 503
    assert (await client.post("/api/accounts/logout", headers=auth(first))).status_code == 200
    eleventh = await register(client, "player11")
    assert (await client.post("/api/accounts/logout", headers=auth(eleventh))).status_code == 200
    assert (await client.post("/api/accounts/login", json={
        "username": "alpha", "password": "example-password-123",
    })).status_code == 200


@pytest.mark.anyio
async def test_room_password_ready_countdown_and_random_seat_auth(client):
    host = await register(client, "host")
    guest = await register(client, "guest")
    url = "/api/rooms/1"
    created = await client.post(f"{url}/enter", headers=auth(host), json={
        "password": "room-secret", "player_count": 3, "ai_count": 1,
    })
    assert created.status_code == 200
    assert created.json()["match_id"] is None
    assert (await client.post(f"{url}/enter", headers=auth(guest), json={
        "password": "wrong", "player_count": 3, "ai_count": 1,
    })).status_code == 403
    assert (await client.post(f"{url}/enter", headers=auth(guest), json={
        "password": "room-secret", "player_count": 3, "ai_count": 1,
    })).status_code == 200
    await client.post(f"{url}/ready", headers=auth(host), json={"ready": True})
    ready = await client.post(f"{url}/ready", headers=auth(guest), json={"ready": True})
    assert ready.json()["status"] == "countdown"
    room = server._rooms[1]
    room.countdown = 0
    server._start_room(1, room.countdown_generation)
    lobby_host = (await client.get("/api/lobby", headers=auth(host))).json()
    lobby_guest = (await client.get("/api/lobby", headers=auth(guest))).json()
    host_room = lobby_host["rooms"][0]
    guest_room = lobby_guest["rooms"][0]
    assert host_room["status"] == guest_room["status"] == "running"
    assert host_room["match_id"] == guest_room["match_id"]
    assert host_room["player_id"] != guest_room["player_id"]
    assert host_room["seat_token"] != guest_room["seat_token"]
    game_url = f"/api/matches/{host_room['match_id']}"
    host_view = await client.get(game_url, headers={"Authorization": f"Bearer {host_room['seat_token']}"})
    guest_view = await client.get(game_url, headers={"Authorization": f"Bearer {guest_room['seat_token']}"})
    assert host_view.json()["viewer_id"] == host_room["player_id"]
    assert guest_view.json()["viewer_id"] == guest_room["player_id"]
    names = host_view.json()["player_names"]
    assert names == guest_view.json()["player_names"]
    assert names[host_room["player_id"]] == "host"
    assert names[guest_room["player_id"]] == "guest"
    assert names.count("随机 AI") == 1
    assert (await client.get(game_url, headers=auth(host))).status_code == 401


@pytest.mark.anyio
async def test_stale_countdown_does_not_cancel_new_countdown(client):
    host = await register(client, "host")
    guest = await register(client, "guest")
    url = "/api/rooms/1"
    await client.post(f"{url}/enter", headers=auth(host), json={
        "password": "room-secret", "player_count": 2,
    })
    await client.post(f"{url}/enter", headers=auth(guest), json={"password": "room-secret"})
    await client.post(f"{url}/ready", headers=auth(host), json={"ready": True})
    await client.post(f"{url}/ready", headers=auth(guest), json={"ready": True})
    old_generation = server._rooms[1].countdown_generation
    await client.post(f"{url}/ready", headers=auth(guest), json={"ready": False})
    await client.post(f"{url}/ready", headers=auth(guest), json={"ready": True})
    room = server._rooms[1]
    new_countdown = room.countdown
    server._start_room(1, old_generation)
    assert room.countdown == new_countdown
    assert room.countdown_generation != old_generation


@pytest.mark.anyio
async def test_one_human_can_start_room_with_ai(client):
    host = await register(client, "host")
    created = await client.post("/api/rooms/1/enter", headers=auth(host), json={
        "password": "room-secret", "player_count": 2, "ai_count": 1,
    })
    assert created.status_code == 200
    ready = await client.post("/api/rooms/1/ready", headers=auth(host),
                              json={"ready": True})
    assert ready.json()["status"] == "countdown"


@pytest.mark.anyio
async def test_leaving_running_room_disbands_match_and_invalidates_seats(client):
    host = await register(client, "host")
    guest = await register(client, "guest")
    url = "/api/rooms/1"
    await client.post(f"{url}/enter", headers=auth(host), json={
        "password": "room-secret", "player_count": 2,
    })
    await client.post(f"{url}/enter", headers=auth(guest), json={"password": "room-secret"})
    await client.post(f"{url}/ready", headers=auth(host), json={"ready": True})
    await client.post(f"{url}/ready", headers=auth(guest), json={"ready": True})
    room = server._rooms[1]
    room.countdown = 0
    server._start_room(1, room.countdown_generation)
    match_id = room.match_id
    entry = server._matches[match_id]
    seat_token = room.seat_tokens[guest["user_id"]]
    response = await client.post(f"{url}/leave", headers=auth(host))
    assert response.json() == {"ok": True, "disbanded": True}
    assert server._rooms[1].host_id is None
    assert match_id not in server._matches
    assert entry.closed
    revision = entry.revision
    server._run_ai_step(entry)
    assert entry.revision == revision
    assert (await client.get(f"/api/matches/{match_id}", headers={
        "Authorization": f"Bearer {seat_token}",
    })).status_code == 404
    assert (await client.get("/api/lobby", headers=auth(guest))).json()["rooms"][0]["status"] == "empty"


@pytest.mark.anyio
async def test_finished_room_members_can_leave_and_last_one_releases_match(client):
    host = await register(client, "host")
    guest = await register(client, "guest")
    url = "/api/rooms/1"
    await client.post(f"{url}/enter", headers=auth(host), json={
        "password": "room-secret", "player_count": 2,
    })
    await client.post(f"{url}/enter", headers=auth(guest), json={"password": "room-secret"})
    await client.post(f"{url}/ready", headers=auth(host), json={"ready": True})
    await client.post(f"{url}/ready", headers=auth(guest), json={"ready": True})
    room = server._rooms[1]
    room.countdown = 0
    server._start_room(1, room.countdown_generation)
    match_id = room.match_id
    server._matches[match_id].match.game.phase = "game_over"
    assert (await client.get("/api/lobby", headers=auth(host))).json()["rooms"][0]["status"] == "finished"
    assert (await client.post(f"{url}/leave", headers=auth(host))).json()["disbanded"] is False
    assert match_id in server._matches
    await client.post(f"{url}/leave", headers=auth(guest))
    assert server._rooms[1].host_id is None
    assert match_id not in server._matches


@pytest.mark.anyio
async def test_all_offline_room_expires_after_reconnect_grace(client):
    host = await register(client, "host")
    url = "/api/rooms/1"
    await client.post(f"{url}/enter", headers=auth(host), json={
        "password": "room-secret", "player_count": 2, "ai_count": 1,
    })
    await client.post(f"{url}/ready", headers=auth(host), json={"ready": True})
    room = server._rooms[1]
    room.countdown = 0
    server._start_room(1, room.countdown_generation)
    match_id = room.match_id
    server._accounts.logout(host["token"])
    server._sweep_room(1, match_id)
    assert server._rooms[1].offline_since is not None
    assert match_id in server._matches
    renewed = await client.post("/api/accounts/login", json={
        "username": "host", "password": "example-password-123",
    })
    assert renewed.status_code == 200
    server._sweep_room(1, match_id)
    assert server._rooms[1].offline_since is None
    server._accounts.logout(renewed.json()["token"])
    server._sweep_room(1, match_id)
    server._rooms[1].offline_since -= server.ROOM_OFFLINE_GRACE_SECONDS + 1
    server._sweep_room(1, match_id)
    assert server._rooms[1].host_id is None
    assert match_id not in server._matches


@pytest.mark.anyio
async def test_logging_out_of_running_room_disbands_match(client):
    host = await register(client, "host")
    url = "/api/rooms/1"
    await client.post(f"{url}/enter", headers=auth(host), json={
        "password": "room-secret", "player_count": 2, "ai_count": 1,
    })
    await client.post(f"{url}/ready", headers=auth(host), json={"ready": True})
    room = server._rooms[1]
    room.countdown = 0
    server._start_room(1, room.countdown_generation)
    match_id = room.match_id
    assert (await client.post("/api/accounts/logout", headers=auth(host))).status_code == 200
    assert server._rooms[1].host_id is None
    assert match_id not in server._matches


@pytest.mark.anyio
async def test_waiting_room_all_offline_expires_and_old_sweep_cannot_clear_reused_room(client):
    host = await register(client, "host")
    url = "/api/rooms/1"
    await client.post(f"{url}/enter", headers=auth(host), json={
        "password": "room-secret", "player_count": 2,
    })
    old_lifecycle = server._rooms[1].lifecycle_id
    server._accounts.logout(host["token"])
    server._sweep_room(1, None, old_lifecycle)
    assert server._rooms[1].offline_since is not None
    server._rooms[1].offline_since -= server.ROOM_OFFLINE_GRACE_SECONDS + 1
    server._sweep_room(1, None, old_lifecycle)
    assert server._rooms[1].host_id is None
    renewed = await client.post("/api/accounts/login", json={
        "username": "host", "password": "example-password-123",
    })
    await client.post(f"{url}/enter", headers=auth(renewed.json()), json={
        "password": "new-secret", "player_count": 2,
    })
    server._sweep_room(1, None, old_lifecycle)
    assert server._rooms[1].host_id == host["user_id"]



@pytest.mark.anyio
async def test_room_keeps_each_ai_after_seat_shuffle(client, monkeypatch):
    monkeypatch.setattr(server, "_schedule_ai", lambda *_: None)
    host = await register(client, "mixed")
    body = {"password": "room-secret", "player_count": 3, "ai_count": 2}
    url = "/api/rooms/1"
    invalid = await client.post(f"{url}/enter", headers=auth(host),
                                json={**body, "ai_seats": ["rule", "missing"]})
    assert invalid.status_code == 422
    created = await client.post(f"{url}/enter", headers=auth(host),
                                json={**body, "ai_seats": ["random", "rule"]})
    assert created.json()["ai_names"] == ["随机 AI", "规则 AI"]
    await client.post(f"{url}/ready", headers=auth(host), json={"ready": True})
    room = server._rooms[1]
    room.countdown = 0
    server._start_room(1, room.countdown_generation)
    entry = server._matches[room.match_id]
    assert sorted(entry.seats) == ["human", "random", "rule"]
    expected = {"human": (server.HumanAgent, "mixed"), "rule": (server.RuleAgent, "规则 AI"),
                "random": (server.RandomAgent, "随机 AI")}
    for kind, agent, name in zip(entry.seats, entry.match.agents, entry.player_names):
        assert (type(agent), name) == expected[kind]
