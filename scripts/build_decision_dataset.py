"""Build the local, use-neutral TTA decision snapshot from existing collections."""
import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from tta.ai.tensorization import encode_decision
from tta.engine.actions import action_from_data, action_to_data
from tta.engine.game import TTAGame

ROOT = Path(__file__).resolve().parents[1]
KEEP = ROOT / "runs/analysis/keep"
BASE = KEEP / "civil-card-memory/bc-deck-690.json.gz"
PAIRS = KEEP / "economy-teaching-pairs-v1/dataset/manifest.json"
OPENINGS = KEEP / "rule-opening-256-v1/manifest.json"
MINED = KEEP / "planning-discovery-v1/candidates.jsonl"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def normal_path(value):
    return Path(value.replace("\\", "/"))


def encoded(game, seat):
    if seat not in game.decision_player_ids():
        raise ValueError(f"seat {seat} cannot act")
    decision = encode_decision(game.observation(seat), seat, game.legal_actions(seat), card_effects=True)
    return dict(state=decision.state, candidates=decision.candidates,
                actions=[action_to_data(a) for a in decision.actions])


def key(payload):
    parts = [payload[name] for name in ("state", "candidates", "actions")]
    return sha256(json.dumps(parts, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def initial(rows):
    setup = [r for r in rows if r["type"] in ("setup", "random_results")]
    return TTAGame.from_jsonl("\n".join(json.dumps(r) for r in setup))


def parent_id(case, humans):
    if case.startswith("human-"):
        return humans[case]
    match = re.fullmatch(r"(?:seed-|curate-parent-)?(\d+)[-\w]*", case)
    if not match:
        raise ValueError(f"unknown parent for {case}")
    return "deal-" + match[1]


def records():
    with gzip.open(BASE, "rt", encoding="utf8") as stream:
        base = json.load(stream)
    if digest(BASE) != read(BASE.with_name("bc-deck-690-manifest.json"))["sha256"]:
        raise ValueError("legacy pack checksum mismatch")
    human_ids = {}
    human_locations = {}
    for path in sorted((ROOT/"tta").glob("tta-*.jsonl")):
        case = "human-" + digest(path)
        if not any(r["case"] == case for r in base):
            continue
        human_ids[case] = "human-" + path.stem.split("-")[1]
        rows = lines(path)
        seat = next(r for r in rows if r["type"] == "match_metadata")["seat_types"].index("human")
        game = initial(rows)
        for cut, move in enumerate(r for r in rows if r["type"] == "action"):
            actor = move["player_id"]
            action = action_from_data({**move, "type": move["action"]})
            if actor == seat and len(game.legal_actions(seat)) > 1:
                payload = encoded(game, seat)
                human_locations[case, key(payload)] = (seat, cut, payload["actions"].index(action_to_data(action)))
            game.apply(actor, action)
    for row in base:
        payload = {name: row[name] for name in ("state", "candidates", "actions")}
        evidence = dict(collection="legacy-690", source=row["source"], case=row["case"],
                        parent_id=parent_id(row["case"], human_ids), annotated_indices=row["targets"])
        loc = human_locations.get((row["case"], key(payload)))
        if loc:
            evidence.update(seat=loc[0], cut=loc[1], observed_index=loc[2])
        elif row["source"] == "human":
            raise ValueError(f"could not restore archived human decision {row['case']}")
        yield payload, evidence

    pairs = read(PAIRS)
    comparisons = {r["id"]: r for r in pairs["comparisons"]}
    for row in pairs["provenance"]:
        if "position_id" not in row:
            continue  # This row is already present in the legacy snapshot.
        game = TTAGame.from_jsonl((PAIRS.parent/normal_path(row["replay"])).read_text(encoding="utf8"))
        seat = game.decision_player_ids()[0]
        payload = encoded(game, seat)
        if key(payload) != row["decision_hash"] or len(game.action_history) != row["cut"]:
            raise ValueError(f"changed decision {row['case']}")
        index = payload["actions"].index(row["action"])
        human = row["category"] == "human"
        evidence = dict(collection="economic-decisions", case=row["case"],
                        source="human" if human else "paired_continuation",
                        parent_id=("human-" if human else "deal-")+str(row["seed"]), seat=seat,
                        cut=row["cut"], annotated_indices=[index])
        if human:
            evidence["observed_index"] = index
        else:
            c = comparisons[row["case"]]
            evidence.update(observed_index=payload["actions"].index(c["original"]),
                            alternative_index=payload["actions"].index(c["alternative"]),
                            rule_margin_deltas=c["rule_deltas"],
                            ppo_margin_deltas=c["ppo_deltas"]+c["confirmation_deltas"])
        yield payload, evidence

    for entry in read(OPENINGS)["entries"]:
        path = OPENINGS.parent/normal_path(entry["replay"])
        if digest(path) != entry["replay_sha256"]:
            raise ValueError(f"changed replay {path}")
        game = TTAGame.from_jsonl(path.read_text(encoding="utf8"))
        if len(game.action_history) != entry["action_count"]:
            raise ValueError(f"wrong opening cut {path}")
        yield encoded(game, entry["focal_seat"]), dict(
            collection="rule-openings", source="rule_generated", case=entry["id"],
            parent_id=f"deal-{entry['seed']}", seat=entry["focal_seat"], cut=entry["action_count"])

    by_file = defaultdict(dict)
    for row in lines(MINED):
        cuts = by_file[row["source"]]
        if row["index"] in cuts:
            raise ValueError("duplicate planned decision within a replay")
        cuts[row["index"]] = row
    for filename, cuts in sorted(by_file.items()):
        rows = lines(ROOT/normal_path(filename))
        game = initial(rows)
        for cut, move in enumerate(r for r in rows if r["type"] == "action"):
            seat = move["player_id"]
            action = action_from_data({**move, "type": move["action"]})
            if cut in cuts:
                row = cuts.pop(cut)
                if seat != row["seat"] or action_to_data(action) != row["observed"]:
                    raise ValueError(f"replay mismatch at {filename}:{cut}")
                payload = encoded(game, seat)
                alternatives = {family: [payload["actions"].index(a) for a in actions]
                                for family, actions in row["alternatives"].items()}
                yield payload, dict(collection="planning-decisions", source="model_replay",
                                    parent_id=f"deal-{row['seed']}", seat=seat, cut=cut,
                                    case=f"{normal_path(filename).stem}-{cut}",
                                    observed_index=payload["actions"].index(row["observed"]),
                                    alternative_indices=alternatives)
            if not cuts:
                break
            game.apply(seat, action)
        if cuts:
            raise ValueError(f"unreached cuts in {filename}")


def build(output):
    if output.exists():
        raise FileExistsError(output)
    decisions = {}
    counts = Counter()
    for payload, evidence in records():
        indices = evidence.get("annotated_indices", [])
        if len(payload["candidates"]) != len(payload["actions"]) or any(
                not 0 <= i < len(payload["actions"]) for i in indices):
            raise ValueError(f"inconsistent legal actions in {evidence}")
        position = key(payload)
        if position not in decisions:
            decisions[position] = dict(id=position, **payload, provenance=[])
        decisions[position]["provenance"].append(evidence)
        counts[evidence["collection"]] += 1

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp)/"snapshot"
        stage.mkdir()
        data = stage/"decisions.jsonl.gz"
        with data.open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as stream:
            for row in decisions.values():
                stream.write((json.dumps(row, ensure_ascii=False, separators=(",", ":"))+"\n").encode())
        manifest = dict(version="0.1-draft", decisions=len(decisions), source_records=dict(counts),
                        annotated_decisions=sum(any(e.get("annotated_indices") for e in r["provenance"])
                                                for r in decisions.values()),
                        parent_groups=len({e["parent_id"] for r in decisions.values() for e in r["provenance"]}),
                        data_file=data.name, sha256=digest(data),
                        input_sha256={p.relative_to(ROOT).as_posix():digest(p) for p in (BASE,PAIRS,OPENINGS,MINED)})
        (stage/"manifest.json").write_text(json.dumps(manifest, indent=2)+"\n",encoding="utf8")
        shutil.copyfile(ROOT/"datasets/README.md", stage/"README.md")
        stage.rename(output)
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=ROOT/"runs/datasets/decisions-v0.1-draft")
    build(parser.parse_args().output)
