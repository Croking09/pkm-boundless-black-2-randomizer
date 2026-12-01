"""Wild encounter rules, independent of the ROM encoding."""

from dataclasses import dataclass
from random import Random


@dataclass(frozen=True)
class SpeciesForm:
    species: int
    form: int = 0


def choose_encounters(
    count: int,
    candidates: list[SpeciesForm],
    rng: Random,
) -> list[SpeciesForm]:
    return [rng.choice(candidates) for _ in range(count)]
