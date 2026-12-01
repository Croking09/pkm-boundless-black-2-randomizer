"""Level and moveset rules for trainer teams."""

from collections.abc import Collection, Sequence


def moves_at_level(
    learnset: Sequence[tuple[int, int]],
    level: int,
    valid_moves: Collection[int],
    offensive_moves: Collection[int],
) -> list[int]:
    learned = {}
    for move, required_level in learnset:
        if move in valid_moves and required_level <= level:
            learned.pop(move, None)
            learned[move] = None

    moves = list(learned)
    selected = moves[-4:]
    if selected and not any(move in offensive_moves for move in selected):
        most_recent_offensive = next(
            (move for move in reversed(moves) if move in offensive_moves), None
        )
        if most_recent_offensive is not None:
            selected = [most_recent_offensive, *selected[-3:]]
    return selected + [0] * (4 - len(selected))
