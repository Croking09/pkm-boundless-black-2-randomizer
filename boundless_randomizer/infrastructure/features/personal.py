"""Patch Pokémon abilities and machine compatibility in personal records."""

import struct
from collections.abc import Callable, Sequence
from random import Random

from boundless_randomizer.infrastructure.nds import u16
from boundless_randomizer.infrastructure.profile import extended_compatibility

WONDER_GUARD = 25
EXCLUDED_ABILITIES = {
    WONDER_GUARD,
    72,
    73,
    74,
    75,
    76,
    116,
    160,
    163,
    164,
    194,
    219,
    221,
    223,
    230,
    231,
    232,
    236,
    242,
}


def randomize_personal(
    ability: Callable[[int, int], int],
    log: list[str],
    rom,
    options: set[str],
    personal: Sequence[tuple[int, int]],
    pending: dict[int, bytearray],
    records: Sequence[int],
    rng: Callable[[str], Random],
) -> None:
    ability_rng = rng("abilities")
    compat_rng = rng("compat")
    pool = sorted(
        {
            ability(personal[species][0], slot)
            for species in records
            for slot in range(3)
            if 0 < ability(personal[species][0], slot) <= 310
        }
        - EXCLUDED_ABILITIES
    )

    changed = removed = tm_records = 0
    for species in records:
        start, end = personal[species]
        previous = [ability(start, slot) for slot in range(3)]
        data = bytearray(rom[start:end])
        if "abilities" in options:
            replacements = ability_rng.sample(pool, 3)
        else:
            replacements = [
                ability_rng.choice(pool) if value == WONDER_GUARD else value
                for value in previous
            ]

        if replacements != previous:
            removed += previous.count(WONDER_GUARD)
            changed += 1
            for slot, replacement in enumerate(replacements):
                data[24 + slot] = replacement & 255
                pos = 12 + slot * 2
                encoded = (u16(data, pos) & 0x3FFF) | ((replacement >> 8) << 14)
                struct.pack_into("<H", data, pos, encoded)

        if "compat" in options:
            for bit in (*range(92), *range(98, 101)):
                pos, mask = 40 + bit // 8, 1 << (bit % 8)
                data[pos] = (data[pos] & ~mask) | (
                    mask if compat_rng.random() < 0.5 else 0
                )
            tm_records += 1
        pending[species] = data
    log.append(
        f"Ability records changed: {changed}; Wonder Guard slots removed: {removed}."
    )
    if tm_records:
        log.append(
            f"Standard TM compatibility randomized for {tm_records} records. HM bits preserved."
        )


def finalize_compatibility(m, options, pe, pending, records, rng, write, log) -> None:
    if "compat" in options:
        start, stride = extended_compatibility(m)
        random = rng("compat_extended")
        for index in range(24):
            offset = start + index * stride
            row = bytearray(m[offset : offset + stride])
            for species in records:
                pos, mask = divmod(species, 8)
                mask = 1 << mask
                row[pos] = (row[pos] & ~mask) | (mask if random.random() < 0.5 else 0)
            write(offset, row)
        log.append(
            "TM96–119 compatibility randomized. Rock Climb compatibility preserved."
        )
    for species, data in pending.items():
        write(pe[species][0], data)
