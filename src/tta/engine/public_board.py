"""Shared table state; shared ownership does not imply public deck order."""

from dataclasses import dataclass, field
from random import Random
from typing import Mapping


@dataclass
class PublicBoard:
    civil_row: list[str | None]
    civil_deck: list[str]  # Next card at index 0; internal state only.
    future_civil_decks: dict[int, list[str]]
    discarded_civil: list[str]
    retired_age_a_civil: list[str]
    current_events: list[str]
    unused_age_a_events: list[str]
    future_events: list[str] = field(default_factory=list)
    past_events: list[str] = field(default_factory=list)

    def promote_future_events(self, card_ages: Mapping[str, int], rng: Random) -> None:
        """Shuffle within each age, then stack younger events above older ones.

        Index 0 is the next event. The caller supplies the recorded/replay RNG
        when event resolution is connected to an action.
        """
        if self.current_events:
            raise ValueError("current event pile must be empty before promotion")
        groups: dict[int, list[str]] = {}
        for card_id in self.future_events:
            groups.setdefault(card_ages[card_id], []).append(card_id)
        promoted: list[str] = []
        for age in sorted(groups):
            group = groups[age]
            rng.shuffle(group)
            promoted.extend(group)
        self.current_events = promoted
        self.future_events = []

    @staticmethod
    def row_cost(slot: int) -> int:
        if type(slot) is not int or not 0 <= slot < 13:
            raise ValueError("slot must be an integer from 0 to 12")
        return 1 if slot < 5 else 2 if slot < 9 else 3
