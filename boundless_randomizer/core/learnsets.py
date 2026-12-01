"""Randomize level-up moves while retaining special evolution moves."""

from collections.abc import Sequence
from random import Random

Learnset = list[tuple[int, int]]


def shuffle_learnsets(
    move_lists: dict[int, Learnset],
    records: Sequence[int],
    pool: Sequence[int],
    good: Sequence[int],
    four_at_level_one: bool,
    rng: Random,
) -> tuple[int, int, int]:
    changed = at_level_one = expanded = 0
    for species in records:
        original = move_lists[species]
        used: set[int] = set()
        updated: Learnset = []
        active = sum(bool(move) for move, _ in original)
        level_up = sum(bool(move) and 1 <= level <= 255 for move, level in original)
        missing = max(0, 4 - level_up) if four_at_level_one else 0
        total = active + missing

        # At least 40% of the slots preferentially draw offensive moves.
        offensive_slots = set(rng.sample(range(total), (total * 4 + 9) // 10))
        slot = 0

        def draw(index):
            preferred = good if index in offensive_slots else pool
            choices = [move for move in preferred if move not in used]
            move = rng.choice(
                choices or [move for move in pool if move not in used] or pool
            )
            used.add(move)
            return move

        for move, level in original:
            if move:
                move = draw(slot)
                slot += 1
                changed += 1
            updated.append((move, level))

        if four_at_level_one:
            # Level zero denotes an evolution move.
            indices = [
                i
                for i, (move, level) in enumerate(updated)
                if move and 1 <= level <= 255
            ]
            for i in indices[:4]:
                updated[i] = (updated[i][0], 1)
            if missing:
                extra = [(draw(slot + i), 1) for i in range(missing)]
                insert = next(
                    (i for i, (_, level) in enumerate(updated) if level > 0),
                    len(updated),
                )
                updated[insert:insert] = extra
                expanded += 1
                changed += missing
            at_level_one += 1

        move_lists[species] = updated
    return changed, at_level_one, expanded
