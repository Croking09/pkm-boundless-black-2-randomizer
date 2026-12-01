"""Select level-up moves and order replacements by power."""

from dataclasses import dataclass
from random import Random

Learnset = list[tuple[int, int]]


@dataclass(frozen=True)
class Move:
    type_id: int
    category: int
    power: int

    @property
    def damaging(self) -> bool:
        return self.category in (1, 2) and self.power > 0


def progressive_learnset(
    original: Learnset,
    moves: dict[int, Move],
    types: tuple[int, int],
    protected: set[int],
    stab_percent: int,
    rng: Random,
) -> Learnset:
    """Fill the original level slots with a rounded STAB quota and rising power."""
    slots = sorted(
        (
            (index, level)
            for index, (move, level) in enumerate(original)
            if move and level > 0 and move not in protected
        ),
        key=lambda entry: (entry[1], entry[0]),
    )
    reserved = {move for move, level in original if level == 0 or move in protected}
    stab = [
        move
        for move, data in moves.items()
        if move not in reserved and data.damaging and data.type_id in types
    ]
    other = [
        move
        for move, data in moves.items()
        if move not in reserved and (not data.damaging or data.type_id not in types)
    ]
    requested = (len(slots) * stab_percent + 50) // 100
    stab_count = min(len(stab), max(requested, len(slots) - len(other)))
    selected = rng.sample(stab, stab_count)
    selected.extend(rng.sample(other, len(slots) - stab_count))
    rng.shuffle(selected)
    selected.sort(key=lambda move: moves[move].power)
    result = list(original)
    for (index, level), move in zip(slots, selected):
        result[index] = (move, level)
    return result


def starter_learnset(
    original: Learnset, moves: dict[int, Move], rng: Random
) -> Learnset:
    """Give a level-five starter exactly three moves, including a damaging move."""
    damaging = [
        move for move, data in moves.items() if data.damaging and data.power <= 60
    ]
    reserved = {move for move, level in original if level == 0 or level > 5}
    attack = rng.choice([move for move in damaging if move not in reserved])
    extra = [
        move
        for move, data in moves.items()
        if move != attack and move not in reserved and data.power <= 60
    ]
    starting = [(move, 1) for move in [attack, *rng.sample(extra, 2)]]
    evolution = [(move, level) for move, level in original if level == 0]
    later = [(move, level) for move, level in original if level > 5]
    return evolution + starting + later
