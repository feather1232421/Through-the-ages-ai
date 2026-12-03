"""FastAPI adapter for in-memory Through the Ages matches."""

from dataclasses import dataclass, field
from functools import lru_cache
from threading import Lock, Timer
from secrets import choice, compare_digest, randbelow, token_urlsafe
from pathlib import Path
from random import Random
from collections.abc import Callable
from importlib.util import find_spec
import json
import os
import pickle
import re
import time
from typing import Any, Literal

from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from tta.agents import HumanAgent, RandomAgent, RuleAgent
from tta.cards.military.catalog import military_catalog
from tta.engine.actions import action_from_data, action_to_data
from tta.engine.game import IllegalAction, TTAGame
from tta.match import MatchFinished, NotHumanSeat, TTAMatch, UndoUnavailable
from tta.server.accounts import AccountStore
from tta.server.model_catalog import installed_models, LocalModel


SeatType = Literal["human", "random", "rule", "model"]


@dataclass(frozen=True)
class Controller:
    kind: SeatType
    title: str
    make_agent: Callable


class CreateMatchRequest(BaseModel):
    player_count: Literal[2, 3, 4] = 2
    seats: list[str] | None = None
    seed: int = 0
    starting_player: int = Field(default=0, ge=0)
    play_mode: Literal["hotseat", "seated"] = "hotseat"
    seat_key: str | None = None


class SubmitActionRequest(BaseModel):
    player_id: int
    action: dict[str, Any]


class UndoRequest(BaseModel):
    player_id: int


class JoinRequest(BaseModel):
    player_id: int
    seat_key: str | None = None


class Credentials(BaseModel):
    username: str
    password: str


class EnterRoomRequest(BaseModel):
    password: str
    player_count: Literal[2, 3, 4] | None = None
    ai_count: int = Field(default=0, ge=0, le=3)
    ai_seats: list[str] | None = None


class ReadyRequest(BaseModel):
    ready: bool


class ImportReplayRequest(BaseModel):
    jsonl: str
    viewer_id: int = Field(default=0, ge=0)


@dataclass
class MatchEntry:
    match: TTAMatch
    seats: tuple[SeatType, ...]
    play_mode: Literal["hotseat", "seated"]
    player_names: tuple[str, ...] = ()
    seat_tokens: dict[int, str] = field(default_factory=dict)
    revision: int = 0
    last_hotseat_viewer: int = 0
    lock: Any = field(default_factory=Lock)
    ai_timer_pending: bool = False
    closed: bool = False


@dataclass(frozen=True)
class ReplayEntry:
    setup_lines: tuple[str, ...]
    action_lines: tuple[str, ...]
    player_names: tuple[str, ...]
    seat_types: tuple[SeatType, ...]


app = FastAPI(title="Through the Ages AI", version="0.1.0")
_matches: dict[str, MatchEntry] = {}
_matches_lock = Lock()
_replays: dict[str, ReplayEntry] = {}
_replays_lock = Lock()
_KEY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_root = Path(__file__).resolve().parents[3]
_paths_file = _root / "configs/paths.json"
_local_paths = json.loads(_paths_file.read_text(encoding="utf-8-sig")) if _paths_file.is_file() else {}


def _configured_path(env_name: str, key: str, default: str) -> Path:
    if env_name in os.environ:
        return Path(os.environ[env_name])
    return _root / (_local_paths.get(key) or default)


_accounts = AccountStore(_configured_path("TTA_DB_PATH", "database_path", "data/tta.sqlite3"))
_lobby_lock = Lock()


@dataclass
class Room:
    number: int
    host_id: int | None = None
    password_hash: str | None = None
    player_count: int = 2
    ai_count: int = 0
    ai_controllers: tuple[Controller, ...] = ()
    members: list[int] = field(default_factory=list)
    ready: set[int] = field(default_factory=set)
    countdown: float | None = None
    countdown_generation: int = 0
    match_id: str | None = None
    seat_tokens: dict[int, str] = field(default_factory=dict)
    seats: dict[int, int] = field(default_factory=dict)
    offline_since: float | None = None
    lifecycle_id: str = field(default_factory=lambda: token_urlsafe(8))


_rooms = {number: Room(number) for number in range(1, 4)}
ROOM_COUNTDOWN_SECONDS = 5
ROOM_SWEEP_SECONDS = 30
ROOM_OFFLINE_GRACE_SECONDS = 5 * 60


def _account(authorization: str | None) -> tuple[int, str, str]:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="login required")
    row = _accounts.authenticate(token)
    if row is None:
        raise HTTPException(status_code=401, detail="login expired")
    return row["id"], row["username"], token


def _room_view(room: Room, user_id: int | None, names: dict[int, str]) -> dict:
    finished = bool(room.match_id and room.match_id in _matches
                    and _matches[room.match_id].match.game.phase == "game_over")
    status = ("empty" if room.host_id is None else "finished" if finished else "running" if room.match_id
              else "countdown" if room.countdown is not None else "waiting")
    return {
        "number": room.number, "status": status,
        "player_count": room.player_count, "ai_count": room.ai_count,
        "ai_names": [controller.title for controller in room.ai_controllers],
        "host_id": room.host_id, "members": [
            {"user_id": member, "username": names.get(member, "离线玩家"),
             "ready": member in room.ready}
            for member in room.members
        ],
        "countdown_until": room.countdown,
        "match_id": room.match_id if user_id in room.members else None,
        "seat_token": room.seat_tokens.get(user_id),
        "player_id": room.seats.get(user_id),
    }


def _cancel_countdown(room: Room) -> None:
    room.countdown = None
    room.countdown_generation += 1


def _release_room(room: Room) -> None:
    """Forget a platform room and invalidate its match and seat tokens."""
    if room.match_id is not None:
        entry = _matches.get(room.match_id)
        if entry is not None:
            with entry.lock:
                entry.closed = True
                with _matches_lock:
                    _matches.pop(room.match_id, None)
    _rooms[room.number] = Room(room.number)


def _schedule_room_sweep(number: int, match_id: str | None, lifecycle_id: str) -> None:
    timer = Timer(ROOM_SWEEP_SECONDS, _sweep_room, args=(number, match_id, lifecycle_id))
    timer.daemon = True
    timer.start()


def _sweep_room(number: int, match_id: str | None, lifecycle_id: str | None = None) -> None:
    with _lobby_lock:
        room = _rooms[number]
        if room.match_id != match_id or (lifecycle_id is not None and room.lifecycle_id != lifecycle_id):
            return
        online_ids = {row["id"] for row in _accounts.online_users()}
        if any(user_id in online_ids for user_id in room.members):
            room.offline_since = None
        elif room.offline_since is None:
            room.offline_since = time.time()
        elif time.time() - room.offline_since >= ROOM_OFFLINE_GRACE_SECONDS:
            _release_room(room)
            return
        _schedule_room_sweep(number, match_id, room.lifecycle_id)


def _start_room(room_number: int, generation: int) -> None:
    with _lobby_lock:
        room = _rooms[room_number]
        if room.countdown_generation != generation:
            return
        online_names = {row["id"]: row["username"] for row in _accounts.online_users()}
        online_ids = set(online_names)
        if (room.countdown is None
                or len(room.members) != room.player_count - room.ai_count
                or set(room.members) != room.ready
                or not set(room.members) <= online_ids):
            _cancel_countdown(room)
            return
        if time.time() < room.countdown:
            return
        seat_order = [(user, _HUMAN) for user in room.members]
        seat_order.extend((None, controller) for controller in room.ai_controllers)
        seed = randbelow(2**63)
        Random(seed).shuffle(seat_order)
        seats = tuple(controller.kind for _, controller in seat_order)
        agents = [controller.make_agent(index, seed)
                  for index, (_, controller) in enumerate(seat_order)]
        entry = MatchEntry(TTAMatch(TTAGame(room.player_count, seed=seed,
                                         starting_player=0), agents), seats, "seated",
                           tuple(online_names[user] if user is not None else controller.title
                                 for user, controller in seat_order))
        for index, (user, _) in enumerate(seat_order):
            if user is not None:
                key = token_urlsafe(32)
                entry.seat_tokens[index] = key
                room.seat_tokens[user] = key
                room.seats[user] = index
        with _matches_lock:
            while True:
                match_id = f"{randbelow(90000) + 10000:05d}"
                if match_id not in _matches:
                    _matches[match_id] = entry
                    break
        room.match_id = match_id
        room.countdown = None
        _schedule_room_sweep(room.number, match_id, room.lifecycle_id)
        with entry.lock:
            _advance_ai(entry)


def _maybe_countdown(room: Room) -> None:
    online_ids = {row["id"] for row in _accounts.online_users()}
    room.ready.intersection_update(online_ids)
    if len(room.members) != room.player_count - room.ai_count or set(room.members) != room.ready:
        _cancel_countdown(room)
        return
    if room.countdown is not None:
        return
    import time
    room.countdown = time.time() + ROOM_COUNTDOWN_SECONDS
    room.countdown_generation += 1
    timer = Timer(ROOM_COUNTDOWN_SECONDS, _start_room,
                  args=(room.number, room.countdown_generation))
    timer.daemon = True
    timer.start()


def _new_seat_key(requested: str | None, existing: dict[int, str]) -> str:
    key = (requested or "").strip()
    if key:
        if not re.fullmatch(r"[A-Za-z0-9_-]{4,32}", key):
            raise HTTPException(status_code=422,
                                detail="seat key must be 4-32 ASCII letters, digits, _ or -")
        if key in existing.values():
            raise HTTPException(status_code=409, detail="seat key is already in use")
        return key
    while True:
        key = "".join(choice(_KEY_ALPHABET) for _ in range(8))
        if key not in existing.values():
            return key


def _entry(match_id: str) -> MatchEntry:
    try:
        return _matches[match_id]
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="match not found") from exc


def _viewer(entry: MatchEntry, authorization: str | None) -> int:
    if entry.closed:
        raise HTTPException(status_code=410, detail="match has been closed")
    if entry.play_mode == "hotseat":
        for player_id in entry.match.game.decision_player_ids():
            if entry.seats[player_id] == "human":
                return player_id
        return entry.last_hotseat_viewer
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="seat login required")
    for player_id, secret in entry.seat_tokens.items():
        if compare_digest(token, secret):
            return player_id
    raise HTTPException(status_code=401, detail="invalid seat login")


def _view(match_id: str, entry: MatchEntry, viewer_id: int) -> dict:
    game = entry.match.game
    legal_actions = (game.legal_actions(viewer_id)
                     if entry.seats[viewer_id] == "human" else ())
    can_act = bool(legal_actions)
    return {
        "match_id": match_id,
        "play_mode": entry.play_mode,
        "viewer_id": viewer_id,
        "seat_types": list(entry.seats),
        "player_names": list(entry.player_names) if entry.player_names else [
            f"玩家 {index + 1}" for index in range(len(entry.seats))],
        "seat_claimed": [i in entry.seat_tokens for i in range(len(entry.seats))],
        "revision": entry.revision,
        "current_controller": entry.seats[game.current_player],
        "can_undo": can_act and entry.match.can_undo(viewer_id),
        "observation": game.observation(
            None if entry.play_mode == "hotseat" and not can_act
            and entry.seats[game.current_player] != "human" else viewer_id
        ),
        "legal_actions": [action_to_data(action) for action in legal_actions],
    }


def _replay_view(replay_id: str, entry: ReplayEntry, step: int, viewer_id: int) -> dict:
    if viewer_id >= len(entry.seat_types):
        raise HTTPException(status_code=422, detail="invalid replay viewer")
    step = min(step, len(entry.action_lines))
    game = TTAGame.from_jsonl("\n".join((*entry.setup_lines, *entry.action_lines[:step])))
    return {"replay_id": replay_id, "step": step,
            "total_steps": len(entry.action_lines), "view": {
                "match_id": replay_id, "play_mode": "hotseat", "viewer_id": viewer_id,
                "seat_types": list(entry.seat_types),
                "player_names": list(entry.player_names),
                "seat_claimed": [False] * len(entry.seat_types), "revision": step,
                "current_controller": entry.seat_types[game.current_player],
                "can_undo": False, "observation": game.observation(viewer_id),
                "legal_actions": [],
            }}


def _replay_entry(replay_id: str) -> ReplayEntry:
    with _replays_lock:
        entry = _replays.get(replay_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="replay not found")
    return entry


AI_STEP_DELAY_SECONDS = 0.8


def _ai_player(entry: MatchEntry) -> int | None:
    game = entry.match.game
    return next((player_id for player_id in game.decision_player_ids()
                 if entry.seats[player_id] != "human"), None)


@lru_cache(maxsize=4)
def _web_model(checkpoint: Path, device: str, modified_ns: int, size: int):
    import torch

    from tta.ai.lite_train import load_inference_checkpoint

    torch.set_num_threads(1)
    return load_inference_checkpoint(checkpoint, device=device)


def _default_checkpoint() -> Path:
    return _configured_path("TTA_WEB_AI_CHECKPOINT", "model_checkpoint",
        "runs/experiments/reward-branches-from32-2026-11-16/terminal-gae/checkpoint-iteration-96.pt")


def _models_dir() -> Path:
    return _configured_path("TTA_MODELS_DIR", "models_directory", "models")


def _catalog() -> dict[str, LocalModel]:
    if find_spec("torch") is None:
        return {}
    models = installed_models(_models_dir())
    default = _default_checkpoint()
    if default.is_file() and all(m.path.resolve() != default.resolve() for m in models.values()):
        models["model"] = LocalModel(default, default.stem, "default")
    return models


_HUMAN = Controller("human", "真人", lambda index, seed: HumanAgent())
_BUILTINS = {
    "human": _HUMAN,
    "random": Controller("random", "随机 AI", lambda index, seed: RandomAgent(seed + index + 1)),
    "rule": Controller("rule", "规则 AI", lambda index, seed: RuleAgent(seed + index + 1)),
}


def _controller(key: str, player_count: int) -> Controller:
    if key in _BUILTINS:
        return _BUILTINS[key]
    models = _catalog()
    selected = models.get(key)
    if key == "model" and selected is None:  # Older clients request the launcher's default.
        selected = next((m for m in models.values()
                         if m.path.resolve() == _default_checkpoint().resolve()), None)
    if selected is None:
        raise HTTPException(status_code=422, detail="所选 AI 不可用，请刷新模型列表")
    if player_count != 2:
        raise HTTPException(status_code=422, detail="训练模型当前仅支持双人局")
    checkpoint = selected.path
    device = os.environ.get("TTA_WEB_AI_DEVICE", "cpu")
    if device not in ("cpu", "cuda"):
        raise HTTPException(status_code=503, detail="TTA_WEB_AI_DEVICE must be cpu or cuda")
    try:
        from tta.agents.transformer_agent import TransformerAgent
        stat = checkpoint.stat()
        model, tensorizer = _web_model(checkpoint.resolve(), device, stat.st_mtime_ns, stat.st_size)
    except (ImportError, OSError, RuntimeError, ValueError, KeyError, EOFError,
            AttributeError, TypeError, IndexError, pickle.UnpicklingError) as exc:
        raise HTTPException(status_code=503, detail=f"无法加载模型「{selected.title}」，请检查权重文件") from exc
    return Controller("model", selected.title, lambda index, seed: TransformerAgent(
        index, tensorizer, model, seed=(seed * 100 + index) % 2**64))


def _local_desktop(request: Request) -> bool:
    loopback = {"127.0.0.1", "::1", "localhost"}
    return (os.name == "nt" and request.client is not None
            and request.client.host in loopback and request.url.hostname in loopback)


@app.get("/api/models")
def list_models(request: Request) -> dict:
    return {"models": [{"id": key, "title": model.title} for key, model in _catalog().items()],
            "supports_models": find_spec("torch") is not None,
            "can_open_folder": _local_desktop(request)}


@app.post("/api/models/open-folder", status_code=204)
def open_model_folder(request: Request) -> Response:
    if (not _local_desktop(request) or request.headers.get("x-tta-open-folder") != "1"
            or request.headers.get("sec-fetch-site") == "cross-site"):
        raise HTTPException(status_code=403, detail="请在开服电脑上打开模型目录")
    directory = _models_dir().resolve()
    try:
        directory.mkdir(parents=True, exist_ok=True)
        os.startfile(directory)
    except OSError as exc:
        raise HTTPException(status_code=503, detail="无法打开模型目录") from exc
    return Response(status_code=204)


def _schedule_ai(entry: MatchEntry) -> None:
    """Schedule one server-owned AI step without making clients drive it."""
    if entry.closed or entry.ai_timer_pending or _ai_player(entry) is None:
        return
    entry.ai_timer_pending = True
    timer = Timer(AI_STEP_DELAY_SECONDS, _run_ai_step, args=(entry,))
    timer.daemon = True
    timer.start()


def _run_ai_step(entry: MatchEntry) -> None:
    with entry.lock:
        entry.ai_timer_pending = False
        if entry.closed:
            return
        player_id = _ai_player(entry)
        if player_id is None:
            return
        entry.match.step(player_id)
        entry.revision += 1
        _schedule_ai(entry)


def _advance_ai(entry: MatchEntry) -> None:
    """Apply at most one AI action, then let the server schedule the next one."""
    player_id = _ai_player(entry)
    if player_id is None:
        return
    entry.match.step(player_id)
    entry.revision += 1
    _schedule_ai(entry)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def _credentials(request: Credentials) -> tuple[str, str]:
    username = request.username.strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-\u4e00-\u9fff]{2,24}", username):
        raise HTTPException(status_code=422, detail="username must be 2-24 letters, digits, _ or Chinese characters")
    if not 8 <= len(request.password) <= 128:
        raise HTTPException(status_code=422, detail="password must be 8-128 characters")
    return username, request.password


@app.post("/api/accounts/register", status_code=201)
def register_account(request: Credentials) -> dict:
    username, password = _credentials(request)
    with _lobby_lock:
        try:
            result = _accounts.register(username, password)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if result is None:
            raise HTTPException(status_code=503, detail="大厅人数已满，请稍后再试")
        user_id, token = result
        return {"user_id": user_id, "username": username, "token": token}


@app.post("/api/accounts/login")
def login_account(request: Credentials) -> dict:
    username, password = _credentials(request)
    with _lobby_lock:
        try:
            result = _accounts.login(username, password)
        except ValueError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        if result is None:
            raise HTTPException(status_code=503, detail="大厅人数已满，请稍后再试")
        user_id, token = result
        return {"user_id": user_id, "username": username, "token": token}


@app.post("/api/accounts/logout")
def logout_account(authorization: str | None = Header(default=None)) -> dict:
    with _lobby_lock:
        user_id, _, token = _account(authorization)
        for room in _rooms.values():
            if user_id in room.members:
                if room.match_id and _matches[room.match_id].match.game.phase != "game_over":
                    _release_room(room)
                    continue
                room.members.remove(user_id)
                room.ready.discard(user_id)
                _cancel_countdown(room)
                if room.host_id == user_id:
                    room.host_id = room.members[0] if room.members else None
                if not room.members:
                    _release_room(room)
        _accounts.logout(token)
    return {"ok": True}


@app.get("/api/lobby")
def get_lobby(authorization: str | None = Header(default=None)) -> dict:
    with _lobby_lock:
        user_id, username, _ = _account(authorization)
        online = _accounts.online_users()
        names = {row["id"]: row["username"] for row in online}
        return {"user_id": user_id, "username": username, "online": online,
                "rooms": [_room_view(room, user_id, names) for room in _rooms.values()]}


def _room(number: int) -> Room:
    room = _rooms.get(number)
    if room is None:
        raise HTTPException(status_code=404, detail="room not found")
    return room


@app.post("/api/rooms/{number}/enter")
def enter_room(number: int, request: EnterRoomRequest,
               authorization: str | None = Header(default=None)) -> dict:
    with _lobby_lock:
        user_id, _, _ = _account(authorization)
        room = _room(number)
        was_empty = room.host_id is None
        if user_id in room.members:
            return _room_view(room, user_id, {row["id"]: row["username"]
                                              for row in _accounts.online_users()})
        if any(user_id in other.members for other in _rooms.values()):
            raise HTTPException(status_code=409, detail="请先退出当前房间")
        if room.match_id or room.countdown is not None:
            raise HTTPException(status_code=409, detail="房间已开始或正在倒计时")
        if room.host_id is None:
            if request.player_count is None or not 1 <= request.player_count - request.ai_count <= 4:
                raise HTTPException(status_code=422, detail="请选择 2～4 人，至少一名真人")
            if len(request.password) < 4:
                raise HTTPException(status_code=422, detail="房间密码至少 4 个字符")
            keys = request.ai_seats if request.ai_seats is not None else ["random"] * request.ai_count
            if len(keys) != request.ai_count or "human" in keys:
                raise HTTPException(status_code=422, detail="请为每个 AI 座位选择策略")
            room.ai_controllers = tuple(_controller(key, request.player_count) for key in keys)
            room.host_id = user_id
            room.password_hash = AccountStore._password_hash(request.password)
            room.player_count = request.player_count
            room.ai_count = request.ai_count
        else:
            if len(room.members) >= room.player_count - room.ai_count:
                raise HTTPException(status_code=409, detail="房间真人名额已满")
            if not AccountStore._verify(request.password, room.password_hash or ""):
                raise HTTPException(status_code=403, detail="房间密码错误")
        room.members.append(user_id)
        if was_empty:
            _schedule_room_sweep(number, None, room.lifecycle_id)
        return _room_view(room, user_id, {row["id"]: row["username"]
                                          for row in _accounts.online_users()})


@app.post("/api/rooms/{number}/ready")
def set_room_ready(number: int, request: ReadyRequest,
                   authorization: str | None = Header(default=None)) -> dict:
    with _lobby_lock:
        user_id, _, _ = _account(authorization)
        room = _room(number)
        if user_id not in room.members or room.match_id:
            raise HTTPException(status_code=409, detail="当前不能更改准备状态")
        if request.ready:
            room.ready.add(user_id)
        else:
            room.ready.discard(user_id)
        _maybe_countdown(room)
        return _room_view(room, user_id, {row["id"]: row["username"]
                                          for row in _accounts.online_users()})


@app.post("/api/rooms/{number}/leave")
def leave_room(number: int, authorization: str | None = Header(default=None)) -> dict:
    with _lobby_lock:
        user_id, _, _ = _account(authorization)
        room = _room(number)
        if user_id not in room.members:
            raise HTTPException(status_code=409, detail="你不在此房间")
        if room.match_id and _matches[room.match_id].match.game.phase != "game_over":
            _release_room(room)
            return {"ok": True, "disbanded": True}
        room.members.remove(user_id)
        room.ready.discard(user_id)
        _cancel_countdown(room)
        if not room.members:
            _release_room(room)
        elif room.host_id == user_id:
            room.host_id = room.members[0]
        return {"ok": True, "disbanded": False}


@app.get("/api/cards/military/catalog")
def get_military_catalog(player_count: int = Query(default=2, ge=2, le=4)) -> dict:
    return military_catalog(player_count)


@app.post("/api/replays", status_code=201)
def import_replay(request: ImportReplayRequest) -> dict:
    if len(request.jsonl) > 5_000_000:
        raise HTTPException(status_code=413, detail="replay file is too large")
    try:
        lines = tuple(line for line in request.jsonl.splitlines() if line.strip())
        rows = [json.loads(line) for line in lines]
        if not rows or not isinstance(rows[0], dict) or rows[0].get("type") != "setup":
            raise ValueError("JSONL record must begin with setup")
        if any(not isinstance(row, dict) or row.get("type") not in
               {"setup", "random_results", "match_metadata", "action"}
               for row in rows):
            raise ValueError("unsupported JSONL row")
        action_lines = tuple(line for line, row in zip(lines, rows)
                             if row["type"] == "action")
        if len(action_lines) > 5_000:
            raise ValueError("replay has too many actions")
        setup_lines = tuple(line for line, row in zip(lines, rows)
                            if row["type"] in {"setup", "random_results"})
        game = TTAGame.from_jsonl(request.jsonl)
        if len(game.action_history) != len(action_lines):
            raise ValueError("replay action count does not match record")
        metadata = next((row for row in rows if row["type"] == "match_metadata"), {})
        names = metadata.get("player_names")
        player_count = len(game.players)
        if not isinstance(names, list) or len(names) != player_count or not all(
                isinstance(name, str) for name in names):
            names = [f"玩家 {index + 1}" for index in range(player_count)]
        seats = metadata.get("seat_types")
        if not isinstance(seats, list) or len(seats) != player_count or any(
                seat not in {"human", "random", "rule", "model"} for seat in seats):
            seats = ["model"] * player_count
        if request.viewer_id >= player_count:
            raise ValueError("invalid replay viewer")
    except (ValueError, TypeError, KeyError, IndexError, IllegalAction) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    entry = ReplayEntry(setup_lines, action_lines, tuple(names), tuple(seats))
    replay_id = token_urlsafe(16)
    with _replays_lock:
        if len(_replays) >= 16:
            del _replays[next(iter(_replays))]
        _replays[replay_id] = entry
    return _replay_view(replay_id, entry, 0, request.viewer_id)


@app.get("/api/replays/{replay_id}")
def get_replay_step(replay_id: str, step: int = Query(default=0, ge=0),
                    viewer_id: int = Query(default=0, ge=0)) -> dict:
    return _replay_view(replay_id, _replay_entry(replay_id), step, viewer_id)


@app.get("/api/replays/{replay_id}/civil-card-catalog")
def get_replay_civil_card_catalog(replay_id: str,
                                  step: int = Query(default=0, ge=0),
                                  viewer_id: int = Query(default=0, ge=0)) -> dict:
    entry = _replay_entry(replay_id)
    if viewer_id >= len(entry.seat_types):
        raise HTTPException(status_code=422, detail="invalid replay viewer")
    game = TTAGame.from_jsonl("\n".join((*entry.setup_lines,
        *entry.action_lines[:min(step, len(entry.action_lines))])))
    view = game.observation(viewer_id, include_civil_catalog=True)
    return {"selection": view["civil_card_selection"],
            "cards": view["civil_card_catalog"]}


@app.delete("/api/replays/{replay_id}", status_code=204)
def close_replay(replay_id: str) -> Response:
    with _replays_lock:
        _replays.pop(replay_id, None)
    return Response(status_code=204)


@app.post("/api/matches", status_code=201)
def create_match(request: CreateMatchRequest) -> dict:
    if request.starting_player >= request.player_count:
        raise HTTPException(status_code=422, detail="invalid starting player")
    keys = request.seats if request.seats is not None else ["human"] * request.player_count
    if len(keys) != request.player_count:
        raise HTTPException(status_code=422,
                            detail="one seat type is required for each player")
    if request.play_mode == "seated" and "human" not in keys:
        raise HTTPException(status_code=422, detail="seated match needs a human seat")
    controllers = [_controller(key, request.player_count) for key in keys]
    seats = tuple(c.kind for c in controllers)
    agents = [c.make_agent(i, request.seed) for i, c in enumerate(controllers)]
    game = TTAGame(request.player_count, seed=request.seed,
                   starting_player=request.starting_player)
    entry = MatchEntry(TTAMatch(game, agents), seats, request.play_mode,
                       player_names=tuple(f"玩家 {i + 1}" if c.kind == "human" else c.title
                                          for i, c in enumerate(controllers)),
                       last_hotseat_viewer=seats.index("human") if "human" in seats else 0)
    if request.play_mode == "seated":
        viewer_id = seats.index("human")
        seat_token = _new_seat_key(request.seat_key, entry.seat_tokens)
        entry.seat_tokens[viewer_id] = seat_token
    with _matches_lock:
        for _ in range(100):
            match_id = f"{randbelow(90000) + 10000:05d}"
            if match_id not in _matches:
                _matches[match_id] = entry
                break
        else:
            raise HTTPException(status_code=503, detail="no room code available")
    with entry.lock:
        _advance_ai(entry)
        if request.play_mode == "seated":
            return {**_view(match_id, entry, viewer_id), "seat_token": seat_token}
        return _view(match_id, entry, _viewer(entry, None))


@app.post("/api/matches/{match_id}/join")
def join_match(match_id: str, request: JoinRequest) -> dict:
    entry = _entry(match_id)
    with entry.lock:
        if entry.play_mode != "seated":
            raise HTTPException(status_code=409, detail="hotseat match has no seats to join")
        player_id = request.player_id
        if (type(player_id) is not int or not 0 <= player_id < len(entry.seats)
                or entry.seats[player_id] != "human"):
            raise HTTPException(status_code=422, detail="invalid human seat")
        if player_id in entry.seat_tokens:
            raise HTTPException(status_code=409, detail="seat already claimed; log in with its key")
        seat_token = _new_seat_key(request.seat_key, entry.seat_tokens)
        entry.seat_tokens[player_id] = seat_token
        entry.revision += 1
        return {**_view(match_id, entry, player_id), "seat_token": seat_token}


@app.get("/api/matches/{match_id}")
def get_match(match_id: str, authorization: str | None = Header(default=None),
              since_revision: int | None = Query(default=None, ge=0)) -> Any:
    entry = _entry(match_id)
    with entry.lock:
        viewer_id = _viewer(entry, authorization)
        if since_revision == entry.revision:
            return Response(status_code=204)
        return _view(match_id, entry, viewer_id)


@app.get("/api/matches/{match_id}/civil-card-catalog")
def get_civil_card_catalog(match_id: str, authorization: str | None = Header(default=None)) -> dict:
    entry = _entry(match_id)
    with entry.lock:
        viewer_id = _viewer(entry, authorization)
        view = entry.match.game.observation(viewer_id, include_civil_catalog=True)
        return {"selection": view["civil_card_selection"],
                "cards": view["civil_card_catalog"]}


@app.post("/api/matches/{match_id}/actions")
def submit_action(match_id: str, request: SubmitActionRequest,
                  authorization: str | None = Header(default=None)) -> dict:
    entry = _entry(match_id)
    with entry.lock:
        viewer_id = _viewer(entry, authorization)
        if request.player_id != viewer_id:
            raise HTTPException(status_code=403, detail="this is not your seat")
        try:
            action = action_from_data(request.action)
            entry.match.submit_human_action(viewer_id, action)
        except (IllegalAction, NotHumanSeat, MatchFinished) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        entry.revision += 1
        if entry.play_mode == "hotseat":
            entry.last_hotseat_viewer = viewer_id
        _advance_ai(entry)
        response_viewer = _viewer(entry, authorization)
        return _view(match_id, entry, response_viewer)


@app.post("/api/matches/{match_id}/undo")
def undo(match_id: str, request: UndoRequest,
         authorization: str | None = Header(default=None)) -> dict:
    entry = _entry(match_id)
    with entry.lock:
        viewer_id = _viewer(entry, authorization)
        if request.player_id != viewer_id:
            raise HTTPException(status_code=403, detail="this is not your seat")
        try:
            entry.match.undo(viewer_id)
        except UndoUnavailable as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        entry.revision += 1
        response_viewer = _viewer(entry, authorization)
        return _view(match_id, entry, response_viewer)


@app.get("/api/matches/{match_id}/record")
def get_record(match_id: str, authorization: str | None = Header(default=None),
               hide_names: bool = False) -> dict[str, str]:
    entry = _entry(match_id)
    with entry.lock:
        _viewer(entry, authorization)
        if entry.match.game.phase != "game_over":
            raise HTTPException(status_code=403, detail="full record available after the game")
        lines = entry.match.game.to_jsonl().splitlines(keepends=True)
        lines.insert(1, json.dumps({
            "type": "match_metadata",
            "player_names": list(entry.player_names) if entry.player_names and not hide_names else [
                f"玩家 {index + 1}" for index in range(len(entry.seats))],
            "seat_types": list(entry.seats),
        }, ensure_ascii=False) + "\n")
        return {"jsonl": "".join(lines)}


# A production build can be served by the same process.  During development,
# Vite proxies /api and serves the frontend itself.
_frontend_dist = Path(os.environ.get(
    "TTA_FRONTEND_DIST", Path(__file__).resolve().parents[3] / "web" / "dist"))
if _frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=_frontend_dist, html=True), name="frontend")
