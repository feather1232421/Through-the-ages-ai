"""Local web matches with a trained model, separate from engine-rule tests."""

import httpx
import pytest

torch = pytest.importorskip("torch")

from tta.agents.transformer_agent import TransformerAgent
from tta.ai.lite_train import create_model, create_tensorizer, save_checkpoint
from tta.engine.actions import action_to_data
from tta.server.app import _matches, app


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_local_human_can_play_model_with_seat_scoped_view(tmp_path, monkeypatch):
    torch.set_num_threads(1)
    tensorizer = create_tensorizer()
    model = create_model(tensorizer)
    checkpoint = tmp_path / "web-model.pt"
    save_checkpoint(checkpoint, model, torch.optim.Adam(model.parameters()), tensorizer,
                    iteration=1, config={})
    monkeypatch.setenv("TTA_WEB_AI_CHECKPOINT", str(checkpoint))
    monkeypatch.setenv("TTA_WEB_AI_DEVICE", "cpu")

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://testserver") as client:
        response = await client.post("/api/matches", json={
            "player_count": 2, "seats": ["model", "human"], "seed": 41,
        })
    assert response.status_code == 201, response.text
    view = response.json()
    entry = _matches[view["match_id"]]
    entry.closed = True
    assert isinstance(entry.match.agents[0], TransformerAgent)
    assert view["seat_types"] == ["model", "human"]
    assert view["viewer_id"] == 1
    assert view["legal_actions"] == [
        action_to_data(action)
        for action in entry.match.game.legal_actions(1)]
    expected_viewer = 1 if view["legal_actions"] else None
    assert view["observation"] == entry.match.game.observation(expected_viewer)
    assert len(entry.match.game.action_history) == 1


@pytest.mark.anyio
async def test_model_seat_requires_two_players_and_checkpoint(tmp_path, monkeypatch):
    monkeypatch.setenv("TTA_WEB_AI_CHECKPOINT", str(tmp_path / "missing.pt"))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://testserver") as client:
        three = await client.post("/api/matches", json={
            "player_count": 3, "seats": ["human", "model", "human"],
        })
        missing = await client.post("/api/matches", json={
            "player_count": 2, "seats": ["human", "model"],
        })
    assert three.status_code == 422
    assert missing.status_code == 503
