"""Combine labeled curation datasets without losing replay or source provenance."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import shutil

from tta.ai.curation import labeled_decisions, position_entries


def merge_datasets(sources: list[Path], output: Path) -> dict:
    if not sources or len({source.resolve() for source in sources}) != len(sources):
        raise ValueError("sources must be nonempty and distinct")
    if output.exists():
        raise FileExistsError(output)
    entries = []
    labels = []
    provenance = []
    files = []
    seen_ids = set()
    setup_by_seed = {}
    counts = Counter()
    for source in sources:
        source_entries = {entry["id"]: entry for entry in position_entries(source)}
        label_path = source / "labels.jsonl"
        source_labels = [json.loads(line) for line in label_path.read_text(
            encoding="utf-8").splitlines() if line.strip()]
        labeled_decisions(source)
        for label in source_labels:
            position_id = label["id"]
            if position_id in seen_ids:
                raise ValueError(f"duplicate position across datasets: {position_id}")
            seen_ids.add(position_id)
            entry = source_entries[position_id]
            relative_replay = Path(entry["replay"])
            if (relative_replay.is_absolute() or ".." in relative_replay.parts
                    or relative_replay.parts[0] != "positions"):
                raise ValueError(f"unsafe replay path: {relative_replay}")
            replay_path = source / relative_replay
            setup = json.loads(replay_path.read_text(encoding="utf-8").splitlines()[0])
            setup_key = json.dumps(setup, sort_keys=True, ensure_ascii=False)
            previous_setup = setup_by_seed.setdefault(entry["seed"], setup_key)
            if previous_setup != setup_key:
                raise ValueError(f"seed {entry['seed']} names different games")
            entries.append(entry)
            labels.append(label)
            provenance.append({"id": position_id, "source_dataset": str(source),
                               "checkpoint": entry["checkpoint"]})
            files.append((replay_path, relative_replay))
            counts[str(source)] += 1
    output.mkdir(parents=True)
    (output / "positions").mkdir()
    for replay_path, relative_replay in files:
        shutil.copyfile(replay_path, output / relative_replay)
    for name, records in (("positions.jsonl", entries), ("labels.jsonl", labels),
                          ("provenance.jsonl", provenance)):
        (output / name).write_text("".join(json.dumps(record, ensure_ascii=False) + "\n"
                                           for record in records), encoding="utf-8")
    report = {"sources": dict(counts),
              "labels": len(labels), "game_seeds": sorted(set(entry["seed"] for entry in entries))}
    (output / "manifest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)
                                            + "\n", encoding="utf-8")
    labeled_decisions(output)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(merge_datasets(args.source, args.output), ensure_ascii=False))


if __name__ == "__main__":
    main()
