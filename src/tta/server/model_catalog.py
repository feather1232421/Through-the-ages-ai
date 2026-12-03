"""Discover locally installed inference weights without importing PyTorch."""

from dataclasses import dataclass
import json
from pathlib import Path


@dataclass(frozen=True)
class LocalModel:
    path: Path
    title: str
    cli_id: str


def installed_models(directory: Path) -> dict[str, LocalModel]:
    if not directory.is_dir():
        return {}
    try:
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        manifest = {}
    rows = manifest.get("models") if isinstance(manifest, dict) else None
    metadata = {row["file"]: row for row in rows
                if isinstance(row, dict) and isinstance(row.get("file"), str)
                } if isinstance(rows, list) else {}
    models = {}
    for path in sorted(directory.iterdir(), key=lambda p: p.name.casefold()):
        if path.suffix.lower() != ".pt" or path.is_symlink() or not path.is_file():
            continue
        row = metadata.get(path.name, {})
        title = row.get("title")
        cli_id = row.get("id")
        models[f"model:{path.name}"] = LocalModel(
            path, title if isinstance(title, str) and title else path.stem,
            cli_id if isinstance(cli_id, str) and cli_id else path.stem)
    return models
