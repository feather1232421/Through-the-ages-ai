"""Export selected training checkpoints as compact, documented release weights."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from tta.ai.lite_train import export_inference_checkpoint, load_inference_checkpoint


ROOT = Path(__file__).resolve().parents[1]


def build(config_path: Path, output: Path) -> None:
    entries = json.loads(config_path.read_text(encoding="utf-8-sig"))["models"]
    if not entries:
        raise ValueError("release model list is empty")
    if len({entry["id"] for entry in entries}) != len(entries):
        raise ValueError("duplicate release model id")
    output.mkdir(parents=True, exist_ok=True)
    manifest = []
    for entry in entries:
        model_id = entry["id"]
        if not re.fullmatch(r"[a-z0-9-]+", model_id):
            raise ValueError(f"invalid model id: {model_id}")
        source = Path(entry["source"])
        if not source.is_absolute():
            source = ROOT / source
        if not source.is_file():
            raise FileNotFoundError(f"missing source for {model_id}: {source}")
        target = output / f"{model_id}.pt"
        export_inference_checkpoint(source, target)
        load_inference_checkpoint(target)  # Reject a release artifact that cannot load.
        digest = sha256(target.read_bytes()).hexdigest()
        info = {"id": model_id, "title": entry["title"],
                "file": target.name, "description": entry.get("description", ""),
                "sha256": digest, "bytes": target.stat().st_size}
        manifest.append(info)
        (output / f"{model_id}.md").write_text(
            f"# {entry['title']}\n\n{info['description']}\n\n"
            f"Original training checkpoint: `{Path(entry['source']).name}`. "
            f"Release weight: `{target.name}`. SHA-256: `{digest}`.\n\n"
            "License: [OpenMDW-1.1](../MODEL_LICENSE). "
            "Origin: Through the Ages AI model weights, © 2026 feather1232421. "
            "https://github.com/feather1232421/Through-the-ages-ai\n\n"
            "This model is an experimental game-playing agent. Evaluation results "
            "and known limitations are documented in the project's research notes.\n",
            encoding="utf-8")
        print(f"{model_id}: {info['bytes'] / 1048576:.1f} MiB, SHA-256 {digest}")
    (output / "manifest.json").write_text(
        json.dumps({"models": manifest}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "runs" / "build" / "release-build" / "models")
    args = parser.parse_args()
    private = ROOT / "configs/paths.json"
    if args.config is None:
        args.config = (private if private.is_file() and
                       json.loads(private.read_text(encoding="utf-8-sig")).get("models")
                       else ROOT / "configs/release-models.json")
    config_path = (ROOT / args.config).resolve()
    if not config_path.is_file():
        parser.error(f"config not found: {config_path}; copy release-models.example.json")
    build(config_path, (ROOT / args.output).resolve())


if __name__ == "__main__":
    main()
