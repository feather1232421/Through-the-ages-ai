"""Shared presentation symbols; never used to decide rules."""

from importlib.resources import files
import json

SYMBOLS: dict[str, str] = json.loads(files("tta.cards").joinpath("symbols.json").read_text(encoding="utf-8"))
