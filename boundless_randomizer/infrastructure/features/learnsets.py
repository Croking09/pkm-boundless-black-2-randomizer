"""Read and patch the learnsets data in Boundless Black 2."""

import struct
from boundless_randomizer.infrastructure import profile
from boundless_randomizer.core.learnsets import (
    Move,
    progressive_learnset,
    starter_learnset,
)
from boundless_randomizer.core.errors import require
from boundless_randomizer.infrastructure.nds import u16, u32


def update_learnsets(
    le,
    log,
    m,
    move_lists,
    options,
    pool,
    records,
    rng,
    write,
    pe,
    ev,
    mv,
    starters,
    stab_percent,
) -> None:
    moves = {
        move: Move(
            m[start], m[start + 2], m[start + 3] if m[start + 2] in (1, 2) else 0
        )
        for move in pool
        for start, _ in (mv[move],)
    }
    if "moves" in options:
        random = rng("progressive_moves")
        for species in records:
            start, _ = pe[species]
            evolution_start, evolution_end = ev[species]
            protected = {
                u16(m, offset + 2)
                for offset in range(evolution_start, evolution_end, 6)
                if u16(m, offset)
            }
            move_lists[species] = progressive_learnset(
                move_lists[species],
                moves,
                (m[start + 6], m[start + 7]),
                protected,
                stab_percent,
                random,
            )
        log.append(
            f"Randomized {len(records)} learnsets at their original levels; target STAB: {stab_percent}%."
        )
    for starter in starters:
        move_lists[starter] = starter_learnset(
            move_lists[starter], moves, rng(f"starter_moves:{starter}")
        )
    # Rebuild NARC, sharing identical entries. All offsets refer to complete records.
    # Identical empty entries recover space; no Pokemon data discarded.
    fat0 = u32(m, 0x48)
    fp = fat0 + profile.LEVEL_UP_LEARNSETS.file_id * 8
    a0, b0 = struct.unpack_from("<II", m, fp)
    head = bytearray(m[a0 : a0 + 16])
    pos = a0 + 16
    blocks = {}
    while pos < b0:
        size = u32(m, pos + 4)
        blocks[m[pos : pos + 4]] = m[pos : pos + size]
        pos += size
    data = bytearray()
    offsets = []
    cache = {}
    for i in range(len(le)):
        blob = (
            b"".join(struct.pack("<HH", q, l) for q, l in move_lists[i]) + b"\xff" * 4
        )
        if blob not in cache:
            off = len(data)
            data.extend(blob)
            cache[blob] = (off, len(data))
        offsets.append(cache[blob])
    fatblock = (
        b"BTAF"
        + struct.pack("<IHH", 12 + 8 * len(offsets), len(offsets), 0)
        + b"".join(struct.pack("<II", *x) for x in offsets)
    )
    img = b"GMIF" + struct.pack("<I", 8 + len(data)) + data
    archive = fatblock + blocks[b"BTNF"] + img
    struct.pack_into("<I", head, 8, len(head) + len(archive))
    archive = bytes(head) + archive
    require(
        len(archive) <= b0 - a0,
        "Tabla ampliada no cabe en el espacio original; no se ha guardado la ROM",
    )
    write(a0, archive)
    write(fp + 4, struct.pack("<I", a0 + len(archive)))
    log.append(f"Level-up NARC: {b0 - a0} -> {len(archive)} bytes.")
