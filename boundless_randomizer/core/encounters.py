"""Species selection for independent, power-matched randomlocke encounters."""

from collections.abc import Collection, Mapping
from random import Random


class SpeciesSelector:
    """Filter replacements by BST and optionally favour species not yet placed."""

    def __init__(
        self, stats: Mapping[int, int], eligible: Collection[int], catch_all: bool
    ) -> None:
        self.stats = stats
        self.eligible = frozenset(eligible)
        self.catch_all = catch_all
        self.encountered: set[int] = set()

    def choose(
        self,
        original: int,
        candidates: Collection[int],
        rng: Random,
        *,
        track_coverage: bool = True,
    ) -> int:
        pool = sorted(self.eligible.intersection(candidates) - {original})
        if not pool:
            raise ValueError(f"No eligible substitute for species {original}.")

        original_bst = self.stats[original]
        distances = {
            species: abs(self.stats[species] - original_bst) for species in pool
        }
        tolerance = max(25, round(original_bst * 0.10), min(distances.values()))
        similar = [species for species in pool if distances[species] <= tolerance]
        if self.catch_all and track_coverage:
            unseen = [species for species in similar if species not in self.encountered]
            similar = unseen or similar
        selected = rng.choice(similar)
        if track_coverage:
            self.encountered.add(selected)
        return selected
