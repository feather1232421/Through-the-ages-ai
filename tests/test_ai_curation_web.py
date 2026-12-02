"""Local visual annotation API, separate from engine rule tests."""

import pytest

pytest.importorskip("torch")
pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from tta.ai.curation import save_position
from tta.ai.curation_web import create_app
from tta.engine.actions import action_to_data
from tta.engine.game import TTAGame


def test_visual_curation_serves_only_seat_observation_and_legal_actions(tmp_path):
    dataset = tmp_path / "dataset"
    game = TTAGame(2, seed=7)
    entry = save_position(dataset, game, seed=7, checkpoint="source.pt")
    web_dist = tmp_path / "dist"
    web_dist.mkdir()
    (web_dist / "index.html").write_text("<html>curation</html>", encoding="utf-8")
    client = TestClient(create_app(dataset, web_dist))

    assert client.get("/curate").status_code == 200
    assert client.get("/api/curation/positions").json() == [{
        "id": entry["id"], "seed": 7, "action_count": 0,
        "phase": game.phase, "labeled": False, "source_position_id": None,
    }]
    detail = client.get(f"/api/curation/positions/{entry['id']}").json()
    seat = game.decision_player_ids()[0]
    assert detail == {
        "id": entry["id"], "seat": seat,
        "observation": game.observation(seat),
        "legal_actions": [action_to_data(action) for action in game.legal_actions(seat)],
    }
    assert "replay" not in detail and "random_results" not in detail
    catalog = client.get(f"/api/curation/positions/{entry['id']}/civil-catalog").json()
    assert catalog["selection"] == game.observation(seat)["civil_card_selection"]
    assert catalog["cards"] == game.observation(
        seat, include_civil_catalog=True)["civil_card_catalog"]
    assert client.get("/api/curation/positions/unknown").status_code == 404
    assert client.post(f"/api/curation/positions/{entry['id']}/label",
                       json={"index": len(detail["legal_actions"])}).status_code == 400
    response = client.post(f"/api/curation/positions/{entry['id']}/label",
                           json={"index": 0})
    assert response.status_code == 200
    assert response.json()["chosen_action"] == detail["legal_actions"][0]
    assert client.get("/api/curation/positions").json()[0]["labeled"]
    assert client.post(f"/api/curation/positions/{entry['id']}/label",
                       json={"index": 0}).status_code == 400

    game.apply(seat, game.legal_actions(seat)[0])
    branch = save_position(dataset, game, seed=7, checkpoint="model.pt",
                           source_entry=entry)
    summaries = client.get("/api/curation/positions").json()
    assert summaries[1]["source_position_id"] == entry["id"]
    branch_detail = client.get(f"/api/curation/positions/{branch['id']}").json()
    branch_seat = game.decision_player_ids()[0]
    assert branch_detail["observation"] == game.observation(branch_seat)
    assert "source_position_id" not in branch_detail


def test_opening_demonstration_advances_from_human_choice_and_recovers(tmp_path):
    dataset = tmp_path / "dataset"
    web_dist = tmp_path / "dist"
    web_dist.mkdir()
    (web_dist / "index.html").write_text("opening", encoding="utf-8")
    client = TestClient(create_app(dataset, web_dist))

    assert client.get("/api/curation/openings/71").status_code == 404
    first = client.post("/api/curation/openings/71").json()
    assert first["observation"] == TTAGame(2, seed=71).observation(first["seat"])
    assert "replay" not in first and "random_results" not in first
    assert client.get("/api/curation/openings/71/civil-catalog").json()[
        "selection"] == first["observation"]["civil_card_selection"]
    assert client.post("/api/curation/openings/71/actions",
                       json={"index": len(first["legal_actions"])}).status_code == 400
    second = client.post("/api/curation/openings/71/actions", json={"index": 0}).json()
    assert second["id"] != first["id"]
    assert client.get("/api/curation/positions").json()[0]["labeled"]
    assert client.get(f"/api/curation/positions/{first['id']}").json()[
        "legal_actions"][0] == first["legal_actions"][0]

    replay = (dataset / "positions" / f"{first['id']}.jsonl").read_text(encoding="utf-8")
    (dataset / "openings" / "seed-71.jsonl").write_text(replay, encoding="utf-8")
    assert client.get("/api/curation/openings/71").json() == second
    assert client.post("/api/curation/openings/71").json() == second
