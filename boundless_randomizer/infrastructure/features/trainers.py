"""Replace trainer teams and retain only stones for Mega Evolution."""

import struct
from functools import lru_cache

from boundless_randomizer.core.encounters import SpeciesSelector
from boundless_randomizer.core.errors import require
from boundless_randomizer.core.trainers import moves_at_level
from boundless_randomizer.infrastructure import profile
from boundless_randomizer.infrastructure.nds import narc, u16


def randomize_trainers(
    m, log, move_lists, mv, pool, rng, write, selector: SpeciesSelector
) -> None:
    metadata = narc(m, *profile.TRAINER_METADATA)
    teams = narc(m, *profile.TRAINER_TEAMS)
    mega_pairs = {(species, form, item) for species, form, item in profile.PAIRS}
    stone_ids = {item for _, _, item in mega_pairs}
    available = set(pool)
    offensive = {
        move for move in pool if m[mv[move][0] + 2] in (1, 2) and m[mv[move][0] + 3]
    }

    @lru_cache(maxsize=None)
    def moves_at(species, level):
        return moves_at_level(move_lists[species], level, available, offensive)

    random = rng("trainers")
    replaced = megas = 0
    for trainer_id, ((meta, _), (start, end)) in enumerate(zip(metadata, teams)):
        flags, size = m[meta], m[meta + 3]
        if not size:
            continue
        stride = 8 + (8 if flags & 1 else 0) + (2 if flags & 2 else 0)
        require(
            flags <= 3 and 1 <= size <= 6 and end - start == size * stride,
            f"Unexpected layout for trainer {trainer_id}.",
        )
        for slot in range(start, end, stride):
            level, original, form = struct.unpack_from("<3H", m, slot + 2)
            require(
                original in selector.stats and 1 <= level <= 255,
                f"Unexpected Pokémon in trainer {trainer_id}.",
            )
            item = u16(m, slot + 8) if flags & 2 else 0
            custom = bool(flags & 1)
            if item in stone_ids:
                require(
                    (original, form, item) in mega_pairs,
                    f"Unknown original Mega Stone pairing in trainer {trainer_id}.",
                )
                compatible = [
                    pair
                    for pair in profile.PAIRS
                    if pair[0] in selector.eligible
                    and (not custom or any(moves_at(pair[0], level)))
                ]
                species = selector.choose(
                    original,
                    {pair[0] for pair in compatible},
                    random,
                    track_coverage=False,
                )
                _, new_form, new_item = random.choice(
                    [pair for pair in compatible if pair[0] == species]
                )
                megas += 1
            else:
                candidates = [
                    species
                    for species in selector.eligible
                    if not custom or any(moves_at(species, level))
                ]
                species = selector.choose(
                    original, candidates, random, track_coverage=False
                )
                new_form = new_item = 0
            write(slot + 1, b"\0")
            write(slot + 4, struct.pack("<HH", species, new_form))
            if flags & 2:
                write(slot + 8, struct.pack("<H", new_item))
            if custom:
                write(
                    slot + 8 + (2 if flags & 2 else 0),
                    struct.pack("<4H", *moves_at(species, level)),
                )
            replaced += 1
    require(megas == 109, f"Expected 109 original Mega slots, found {megas}.")
    log.append(
        f"Randomized {replaced} trainer Pokémon, including {megas} with matching Mega Stones."
    )
