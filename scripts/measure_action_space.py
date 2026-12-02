"""Sample legal atomic-action counts in complete Random games.

Run from the repository root: python -m scripts.measure_action_space
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
from statistics import mean

from battle import run_battle
from tta.agents import RandomAgent
from tta.ai import encode_legal_actions


def _distribution(values: list[int]) -> dict:
    ordered = sorted(values)
    if not ordered:
        return {"decisions": 0}

    def percentile(percent: int) -> int:
        return ordered[(len(ordered) * percent + 99) // 100 - 1]

    return {
        "decisions": len(ordered),
        "mean": round(mean(ordered), 2),
        "p50": percentile(50),
        "p95": percentile(95),
        "p99": percentile(99),
        "max": ordered[-1],
    }


def _index_signature(action: dict) -> str:
    def normalize(value):
        if isinstance(value, str):
            match = re.fullmatch(r"civil-(\d+)-(.+)-(\d+)", value)
            return f"civil:{match.group(1)}:{match.group(2)}" if match else value
        if isinstance(value, list):
            return [normalize(item) for item in value]
        if isinstance(value, dict):
            return {key: normalize(item) for key, item in value.items()}
        return value

    params = {}
    for key, value in action["params"].items():
        if key == "row_card":
            continue
        if key == "card":
            value = value["card_id"]
        elif key in {"cards", "bonus_cards", "cook_cards"}:
            value = [card["card_id"] for card in value]
        params[key] = normalize(value)
    return json.dumps({"kind": action["kind"], "params": params},
                      sort_keys=True, ensure_ascii=False)


class ActionSpaceRecorder:
    def __init__(self) -> None:
        self.sizes: list[int] = []
        self.phase_sizes: dict[str, list[int]] = defaultdict(list)
        self.kind_counts: Counter[str] = Counter()
        self.signatures: set[str] = set()
        self.index_signatures: set[str] = set()
        self.signatures_by_kind: dict[str, set[str]] = defaultdict(set)
        self.ambiguous_decisions = 0
        self.candidates_with_raw_entity_ids = 0
        self.max_decision: dict | None = None
        self.game_context: dict = {}

    def observe(self, observation: dict, player_id: int, legal_actions: tuple) -> None:
        try:
            encoded = encode_legal_actions(observation, player_id, legal_actions)
        except ValueError as error:
            raise ValueError(f"{error}; context={self.game_context}; "
                             f"phase={observation['phase']}; "
                             f"kinds={sorted({type(action).__name__ for action in legal_actions})}") from error
        size = len(encoded)
        phase = observation["phase"]
        self.sizes.append(size)
        self.phase_sizes[phase].append(size)
        kinds = Counter()
        decision_keys = set()
        for action in encoded:
            kind = action["kind"]
            signature = json.dumps(action, sort_keys=True, ensure_ascii=False)
            if "civil-" in signature or "military-" in signature:
                self.candidates_with_raw_entity_ids += 1
            index_signature = _index_signature(action)
            kinds[kind] += 1
            self.kind_counts[kind] += 1
            self.signatures.add(signature)
            self.index_signatures.add(index_signature)
            decision_keys.add(index_signature)
            self.signatures_by_kind[kind].add(signature)
        if len(decision_keys) != size:
            self.ambiguous_decisions += 1
        if self.max_decision is None or size > self.max_decision["candidates"]:
            self.max_decision = {
                **self.game_context,
                "phase": phase,
                "decision_player_id": player_id,
                "candidates": size,
                "kinds": dict(kinds.most_common()),
            }

    def report(self, games: int, seconds: float, signature_growth: list[dict]) -> dict:
        index_counts = Counter(json.loads(signature)["kind"]
                               for signature in self.index_signatures)
        return {
            "games": games,
            "measured_seconds": round(seconds, 3),
            "total_candidate_occurrences": sum(self.sizes),
            "distinct_encoded_signatures": len(self.signatures),
            "distinct_index_signatures": len(self.index_signatures),
            "decisions_with_duplicate_index_signatures": self.ambiguous_decisions,
            "candidates_with_raw_entity_ids_in_current_encoder":
                self.candidates_with_raw_entity_ids,
            "distinct_action_kinds": len(self.kind_counts),
            "signature_growth": signature_growth,
            "overall": _distribution(self.sizes),
            "by_phase": {phase: _distribution(sizes)
                         for phase, sizes in sorted(self.phase_sizes.items())},
            "by_kind": [
                {"kind": kind, "occurrences": count,
                 "distinct_index_signatures": index_counts[kind],
                 "distinct_encoded_signatures": len(self.signatures_by_kind[kind])}
                for kind, count in self.kind_counts.most_common()
            ],
            "max_decision": self.max_decision,
        }


class MeasuringRandomAgent(RandomAgent):
    def __init__(self, seed: int, player_id: int, recorder: ActionSpaceRecorder) -> None:
        super().__init__(seed)
        self.player_id = player_id
        self.recorder = recorder

    def decide(self, observation: dict, legal_actions: tuple):
        self.recorder.observe(observation, self.player_id, legal_actions)
        return super().decide(observation, legal_actions)


def measure_action_space(player_counts: tuple[int, ...], seeds: tuple[int, ...],
                         max_actions: int = 20_000) -> dict:
    if not player_counts or any(count not in (2, 3, 4) for count in player_counts):
        raise ValueError("player counts must be 2, 3 or 4")
    if not seeds or any(type(seed) is not int for seed in seeds):
        raise ValueError("seeds must be integers")
    if max_actions <= 0:
        raise ValueError("max_actions must be positive")
    reports = {}
    for count in player_counts:
        recorder = ActionSpaceRecorder()
        seconds = 0.0
        signature_growth = []
        for seed in seeds:
            for rotation in range(count):
                recorder.game_context = {"players": count, "seed": seed,
                                         "rotation": rotation}
                agents = [MeasuringRandomAgent(seed * count + (seat - rotation) % count + 1,
                                               seat, recorder) for seat in range(count)]
                result = run_battle(agents, seed=seed, max_actions=max_actions)
                if not result.completed:
                    raise RuntimeError(f"action limit: players={count} seed={seed} "
                                       f"rotation={rotation}")
                seconds += result.elapsed_seconds
            signature_growth.append({"seed": seed,
                                     "distinct_encoded_signatures": len(recorder.signatures),
                                     "distinct_index_signatures": len(recorder.index_signatures)})
        reports[str(count)] = recorder.report(len(seeds) * count, seconds,
                                              signature_growth)
    return {"seeds": list(seeds), "max_actions": max_actions,
            "signature_note": "Sampled seat-relative candidates only. Index signatures omit row card contents and card age/kind and normalize civil entity keys, but retain other parameters and may merge identical card copies; neither count is an exhaustive global action index.",
            "players": reports}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--players", type=int, nargs="+", choices=(2, 3, 4),
                        default=(2, 3, 4))
    parser.add_argument("--seeds", type=int, nargs="+", default=(0, 1, 2))
    parser.add_argument("--max-actions", type=int, default=20_000)
    parser.add_argument("--output", type=Path, help="write the full JSON report here")
    args = parser.parse_args()
    report = measure_action_space(tuple(args.players), tuple(args.seeds), args.max_actions)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
