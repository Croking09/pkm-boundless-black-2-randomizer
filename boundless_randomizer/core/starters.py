"""Eligibility and selection of starters."""

from collections.abc import Callable, Sequence
from random import Random

from .errors import require

ORIGINAL_STARTERS = (495, 498, 501)


def choose_starters(
    species: Sequence[int],
    targets: Callable[[int], Sequence[int]],
    abilities: Callable[[int], Sequence[int]],
    supported: Callable[[int], bool],
    has_resources: Callable[[int], bool],
    rng: Random,
) -> tuple[list[int], int]:
    incoming = {target for member in species for target in targets(member)}
    candidates = [
        member
        for member in species
        if supported(member)
        and member not in incoming
        and member not in ORIGINAL_STARTERS
        and any(
            any(last not in (member, middle) for last in targets(middle))
            for middle in targets(member)
        )
        and 25 not in abilities(member)
        and has_resources(member)
    ]
    require(len(candidates) >= 3, "No hay tres iniciales compatibles")
    return rng.sample(candidates, 3), len(candidates)
