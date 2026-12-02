"""The web replay API restores recorded positions without making them playable."""

import json

import httpx
import pytest

from tta.engine.actions import EndTurn, TakeCard
from tta.engine.game import TTAGame
from tta.server.app import app


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_import_step_switch_viewer_and_clamp_to_last_action():
    game = TTAGame(2, seed=23)
    opening = game.observation(0)
    take = next(action for action in game.legal_actions(0)
                if isinstance(action, TakeCard))
    game.apply(0, take)
    after_take = game.observation(0)
    game.apply(0, EndTurn())
    lines = game.to_jsonl().splitlines()
    metadata = json.dumps({"type": "match_metadata",
                           "player_names": ["500 轮", "起点"],
                           "seat_types": ["model", "model"]})
    record = "\n".join([lines[0], metadata, *lines[1:]])

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        created = await client.post("/api/replays", json={"jsonl": record})
        assert created.status_code == 201, created.text
        replay = created.json()
        replay_id = replay["replay_id"]
        assert (replay["step"], replay["total_steps"]) == (0, 2)
        assert replay["view"]["observation"] == opening
        assert replay["view"]["player_names"] == ["500 轮", "起点"]
        assert replay["view"]["legal_actions"] == []

        first = await client.get(f"/api/replays/{replay_id}?step=1")
        assert first.status_code == 200
        assert first.json()["view"]["observation"] == after_take

        end = await client.get(f"/api/replays/{replay_id}?step=999&viewer_id=1")
        assert end.status_code == 200
        assert end.json()["step"] == 2
        assert end.json()["view"]["viewer_id"] == 1
        assert end.json()["view"]["observation"] == game.observation(1)
        assert end.json()["view"]["can_undo"] is False

        catalog = await client.get(f"/api/replays/{replay_id}/civil-card-catalog?step=1")
        assert catalog.status_code == 200
        assert catalog.json()["cards"]
        assert (await client.get(f"/api/replays/{replay_id}?step=1&viewer_id=2")).status_code == 422
        assert (await client.delete(f"/api/replays/{replay_id}")).status_code == 204
        assert (await client.get(f"/api/replays/{replay_id}")).status_code == 404


@pytest.mark.anyio
async def test_invalid_jsonl_is_rejected():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post("/api/replays", json={"jsonl": '{"type":"action"}'})
        assert response.status_code == 422
