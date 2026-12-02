"""Loopback-only review UI for replayable human policy labels."""

from __future__ import annotations

import json
from pathlib import Path
from threading import Lock
from typing import Literal
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from tta.ai.curation import add_label, position_decision, position_entries, save_position
from tta.engine.actions import action_to_data
from tta.engine.game import TTAGame


class LabelRequest(BaseModel):
    index: int = Field(ge=0)


class ReviewRequest(BaseModel):
    verdict: Literal['suitable', 'wait', 'prerequisite', 'unrealistic', 'unsure']
    notes: str = Field(default='',max_length=4000)


def create_app(dataset: Path, web_dist: Path) -> FastAPI:
    if not web_dist.is_dir():
        raise FileNotFoundError(f"web build missing: {web_dist}; run npm run build in web/")
    app = FastAPI(title="Through the Ages local curation")
    review_only = (dataset / 'review-mode.json').exists()
    review_lock = Lock()

    def reviews() -> dict:
        path=dataset/'reviews.jsonl'
        return ({row['id']:row for row in (json.loads(line) for line in
                 path.read_text(encoding='utf8').splitlines() if line.strip())}
                if path.exists() else {})

    def require_action_labels():
        if review_only:
            raise HTTPException(status_code=403,detail='This dataset accepts position reviews only, not action labels.')

    def entry_for(position_id: str) -> dict:
        try:
            return next(entry for entry in position_entries(dataset)
                        if entry["id"] == position_id)
        except (StopIteration, FileNotFoundError):
            raise HTTPException(status_code=404, detail="position not found") from None

    def opening_path(seed: int) -> Path:
        if seed < 0:
            raise HTTPException(status_code=400, detail="seed must be nonnegative")
        return dataset / "openings" / f"seed-{seed}.jsonl"

    def opening_game(seed: int) -> TTAGame:
        path = opening_path(seed)
        if not path.exists():
            raise HTTPException(status_code=404, detail="opening not started")
        game = TTAGame.from_jsonl(path.read_text(encoding="utf-8"))
        labels_path = dataset / "labels.jsonl"
        labels = ({row["id"]: row["chosen_action"] for row in
                   (json.loads(line) for line in labels_path.read_text(
                       encoding="utf-8").splitlines() if line.strip())}
                  if labels_path.exists() else {})
        recovered = False
        while game.phase != "game_over":
            seat = game.decision_player_ids()[0]
            position_id = f"seed-{seed}-action-{len(game.action_history)}-seat-{seat}"
            if position_id not in labels:
                break
            matches = [action for action in game.legal_actions(seat)
                       if action_to_data(action) == labels[position_id]]
            if len(matches) != 1:
                raise ValueError(f"recorded opening action is not legal: {position_id}")
            game.apply(seat, matches[0])
            recovered = True
        if recovered:
            path.write_text(game.to_jsonl(), encoding="utf-8")
        return game

    def opening_view(seed: int) -> dict:
        game = opening_game(seed)
        if game.phase == "game_over":
            return {"finished": True}
        seat = game.decision_player_ids()[0]
        return {"id": f"seed-{seed}-action-{len(game.action_history)}-seat-{seat}",
                "seat": seat, "observation": game.observation(seat),
                "legal_actions": [action_to_data(action)
                                  for action in game.legal_actions(seat)]}

    def civil_catalog(game: TTAGame, seat: int) -> dict:
        view = game.observation(seat, include_civil_catalog=True)
        return {"selection": view["civil_card_selection"],
                "cards": view["civil_card_catalog"]}

    @app.get("/api/curation/positions")
    def list_positions() -> list[dict]:
        try:
            entries = position_entries(dataset)
        except FileNotFoundError:
            return []
        labels_path = dataset / "labels.jsonl"
        labeled_ids = set()
        if labels_path.exists():
            labeled_ids = {json.loads(line)["id"] for line in labels_path.read_text(
                encoding="utf-8").splitlines() if line.strip()}
        if review_only:
            labeled_ids=set(reviews())
        return [{"id": entry["id"], "seed": entry["seed"],
                 "action_count": entry["action_count"], "phase": entry["phase"],
                 "labeled": entry["id"] in labeled_ids,
                 "source_position_id": entry.get("source_position_id"),
                 **({'review_only':True,'title':entry.get('title')} if review_only else {})}
                for entry in entries]

    @app.get("/api/curation/positions/{position_id}")
    def get_position(position_id: str) -> dict:
        entry = entry_for(position_id)
        game, seat, decision = position_decision(dataset, entry)
        return {"id": entry["id"], "seat": seat,
                **({'review':reviews().get(position_id),
                    'review_metadata':{key:entry.get(key) for key in ('title','topic','own_turn','state','preparation')}}
                   if review_only else {}),
                "observation": game.observation(seat),
                "legal_actions": [action_to_data(action) for action in decision.actions]}

    @app.get("/api/curation/positions/{position_id}/civil-catalog")
    def get_position_civil_catalog(position_id: str) -> dict:
        game, seat, _ = position_decision(dataset, entry_for(position_id))
        return civil_catalog(game, seat)

    @app.post("/api/curation/positions/{position_id}/label")
    def label_position(position_id: str, request: LabelRequest) -> dict:
        require_action_labels()
        entry = entry_for(position_id)
        try:
            return add_label(dataset, entry, request.index)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.post('/api/curation/positions/{position_id}/review')
    def review_position(position_id: str, request: ReviewRequest) -> dict:
        if not review_only:
            raise HTTPException(status_code=403,detail='Not a position-review dataset')
        entry=entry_for(position_id)
        row=dict(id=entry['id'],verdict=request.verdict,notes=request.notes,
                 created_at=datetime.now(timezone.utc).isoformat(),
                 replay_sha256=entry.get('replay_sha256'))
        with review_lock:
            with (dataset/'reviews.jsonl').open('a',encoding='utf8') as stream:
                stream.write(json.dumps(row,ensure_ascii=False)+'\n')
        return row

    @app.post("/api/curation/openings/{seed}")
    def start_opening(seed: int) -> dict:
        require_action_labels()
        path = opening_path(seed)
        if not path.exists():
            try:
                used = any(entry["seed"] == seed for entry in position_entries(dataset))
            except FileNotFoundError:
                used = False
            if used:
                raise HTTPException(status_code=409, detail="seed already used by another position")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(TTAGame(2, seed=seed).to_jsonl(), encoding="utf-8")
        return opening_view(seed)

    @app.get("/api/curation/openings/{seed}")
    def get_opening(seed: int) -> dict:
        return opening_view(seed)

    @app.get("/api/curation/openings/{seed}/civil-catalog")
    def get_opening_civil_catalog(seed: int) -> dict:
        game = opening_game(seed)
        if game.phase == "game_over":
            raise HTTPException(status_code=400, detail="opening already finished")
        return civil_catalog(game, game.decision_player_ids()[0])

    @app.post("/api/curation/openings/{seed}/actions")
    def play_opening_action(seed: int, request: LabelRequest) -> dict:
        require_action_labels()
        game = opening_game(seed)
        if game.phase == "game_over":
            raise HTTPException(status_code=400, detail="opening already finished")
        seat = game.decision_player_ids()[0]
        legal = game.legal_actions(seat)
        if request.index >= len(legal):
            raise HTTPException(status_code=400, detail="chosen action index is not legal")
        entry = save_position(dataset, game, seed=seed, checkpoint="human-opening")
        add_label(dataset, entry, request.index)
        game.apply(seat, legal[request.index])
        opening_path(seed).write_text(game.to_jsonl(), encoding="utf-8")
        return opening_view(seed)

    @app.get("/curate")
    def curation_page() -> FileResponse:
        return FileResponse(web_dist / "index.html")

    app.mount("/", StaticFiles(directory=web_dist, html=True), name="web")
    return app
