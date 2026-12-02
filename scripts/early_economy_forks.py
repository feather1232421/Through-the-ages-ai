"""Paired early economy experiment. Run from repository root with PYTHONPATH=.;src."""
import argparse
import copy
import json
import random
from statistics import mean
from pathlib import Path

import torch

from scripts.build_trusted_curriculum_pack import board_summary, restore, rows_from_text
from tta.agents.transformer_agent import TransformerAgent
from tta.ai.card_effect_observation import uses_card_effects
from tta.ai.lite_train import load_inference_checkpoint
from tta.ai.tensorization import encode_decision
from tta.engine.actions import Build, Upgrade, action_from_data, action_to_data

OUT = Path("runs/analysis/keep/early-economy-forks-v1")
BASE = Path("runs/analysis/keep/ore-reward-ab-from-mc2000")
EVAL = BASE / "eval-2500-vs-start"
MODELS = {
    "MC-2000": EVAL / "mc-start-2000.pt",
    "ore2250": BASE / "eval-2250-vs-start/ore150-2250.pt",
    "ore2500": EVAL / "ore150-2500.pt",
    "peace": Path("runs/reference/models/peace-sota/checkpoint.pt"),
}
KINDS = ("farm", "mine", "lab")


def write(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2), encoding="utf8")
    temp.replace(path)


def kind(game, seat, action):
    if isinstance(action, (Build, Upgrade)):
        target = getattr(action, "technology_id", None) or action.target_id
        return game.players[seat].technologies[target].card.kind.value
    return None


def select_cases():
    cases = []
    for n in range(24):
        seat = n % 2
        seed = 9880000 + n
        source = EVAL / "ore150-2500-vs-mc2000" / f"seed-{seed}-seat-{seat}.jsonl"
        rows = rows_from_text(source.read_text(encoding="utf8"))
        moves = [r for r in rows if r["type"] == "action"]
        # Keep archived random results during prefix replay.
        from tta.engine.game import TTAGame
        setup = [r for r in rows if r["type"] in ("setup", "random_results")]
        game = TTAGame.from_jsonl("\n".join(map(json.dumps, setup)))
        options = []
        resource = KINDS[n % 3]
        for index, row in enumerate(moves):
            if game.current_age > 2:
                break
            actor = row["player_id"]
            original = action_from_data({**row, "type": row["action"]})
            if (actor == seat and game.current_age in (1, 2) and index >= 20
                    and game.phase == "civil_action" and kind(game, seat, original) != resource):
                choices = [a for a in game.legal_actions(seat) if kind(game, seat, a) == resource]
                if choices:
                    options.append(dict(index=index, age=game.current_age,
                                        state=board_summary(game, seat),
                                        observed=action_to_data(original),
                                        invest=action_to_data(choices[0])))
            game.apply(actor, original)
        if not options:
            raise ValueError(f"No {resource} fork for {source}")
        age = 1 + (n // 3) % 2
        preferred = [o for o in options if o["age"] == age]
        selected = random.Random(seed).choice(preferred or options)
        cases.append(dict(id=n, seed=seed, source=str(source), seat=seat, kind=resource, **selected))
    return cases


def position(case):
    return restore(rows_from_text(Path(case["source"]).read_text(encoding="utf8")), case["index"])[0]


def probe(game, seat, case, models):
    legal = game.legal_actions(seat)
    result = {}
    for name, (model, tensorizer) in models.items():
        decision = encode_decision(game.observation(seat), seat, legal,
                                   card_effects=uses_card_effects(tensorizer))
        logits, _ = model(tensorizer.transform([decision], device="cuda"))
        probs = logits[0].softmax(0).tolist()
        result[name] = dict(top=action_to_data(legal[logits[0].argmax().item()]),
                            observed_p=probs[legal.index(action_from_data(case["observed"]))],
                            invest_p=probs[legal.index(action_from_data(case["invest"]))],
                            kind_p=sum(p for p, a in zip(probs, legal)
                                       if kind(game, seat, a) == case["kind"]))
    return result


def play(initial, case, route, rep, model, tokenizer):
    g = copy.deepcopy(initial)
    seat = case["seat"]
    base = 10700000 + 100 * case["id"] + 2 * rep
    agents = [TransformerAgent(i, tokenizer, model, base + i) for i in range(2)]
    snapshots, actions = [], []
    previous = seat
    for step in range(3000):
        if g.phase == "game_over":
            break
        actor = g.decision_player_ids()[0]
        if g.turn_owner_id != previous:
            if previous == seat and len(snapshots) < 2:
                snapshots.append(dict(board=board_summary(g, seat), actions=actions))
                actions = []
            previous = g.turn_owner_id
        if step == 0:
            action = action_from_data(case[route])
        else:
            action = agents[actor].decide(g.observation(actor), g.legal_actions(actor))
        if actor == seat and len(snapshots) < 2:
            actions.append(action_to_data(action))
        g.apply(actor, action)
    assert g.phase == "game_over" and len(snapshots) == 2
    scores = [p.culture for p in g.players]
    return dict(scores=scores, margin=scores[seat]-scores[1-seat], turns=snapshots)


def summarize(cases):
    rows = []
    for case in cases:
        pairs = [json.loads(p.read_text()) for p in sorted(OUT.glob(f"pair-{case['id']:02}-rep-*.json"))]
        if not pairs:
            continue
        deltas = [pair["delta"] for pair in pairs]
        rows.append(dict(id=case["id"], kind=case["kind"], n=len(deltas),
                         mean_margin_delta=mean(deltas), positive=sum(d > 0 for d in deltas),
                         negative=sum(d < 0 for d in deltas), deltas=deltas))
    write(OUT / "summary.json", dict(completed_pairs=sum(r["n"] for r in rows),
                                     planned_pairs=8 * len(cases), cases=rows))


@torch.inference_mode()
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=8, choices=range(1, 9))
    parser.add_argument("--cases", type=int, default=24, choices=range(1, 25))
    args = parser.parse_args()
    torch.set_num_threads(1)
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = OUT / "cases.json"
    if not manifest.exists():
        write(manifest, select_cases())
    cases = json.loads(manifest.read_text())
    positions = [position(c) for c in cases]
    models = {n: load_inference_checkpoint(p, device="cuda") for n,p in MODELS.items()}
    for model, _ in models.values():
        model.eval()
    if not (OUT / "policy.json").exists():
        write(OUT / "policy.json", [probe(g, c["seat"], c, models) for g,c in zip(positions,cases)])
    for rep in range(args.reps):
        for case, g in zip(cases[:args.cases], positions):
            path = OUT / f"pair-{case['id']:02}-rep-{rep}.json"
            if path.exists():
                continue
            pair = {r: play(g, case, r, rep, *models["peace"]) for r in ("observed", "invest")}
            pair["delta"] = pair["invest"]["margin"] - pair["observed"]["margin"]
            write(path, pair)
            summarize(cases)
            print(path.name, pair["delta"], flush=True)


if __name__ == "__main__":
    main()

