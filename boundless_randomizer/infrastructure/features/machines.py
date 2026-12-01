"""Read and patch the machines data in Boundless Black 2."""

import struct
from ..graphics import item_labels
from boundless_randomizer.infrastructure import profile
from boundless_randomizer.core.errors import require
from boundless_randomizer.core.items import SAFE_ORDINARY
from boundless_randomizer.infrastructure.nds import (
    OVERLAY_VERIFY_HASH,
    blz_encode,
    crc16,
    narc,
    overlay_decode_with_origins,
    overlay_info,
    u16,
    u32,
)
from boundless_randomizer.infrastructure.profile import (
    EXTENDED_MOVES,
    machine_extension,
)
from boundless_randomizer.infrastructure.graphics import (
    text_replace,
    text_slot,
    text_words,
)


def randomize_machines(
    ext_final,
    field_moves,
    goodset,
    log,
    m,
    mv,
    options,
    pool,
    put,
    rng,
    tm_final,
    write,
):
    a, _, ram, n = struct.unpack_from("<4I", m, 0x20)
    arm = m[a : a + n]
    footer, extra = struct.unpack_from("<II", arm, n - 8)
    prefix = n - (footer & 0xFFFFFF)
    require(0x1000 <= prefix < n, "ARM9 comprimido no compatible")
    dec, _ = overlay_decode_with_origins(arm, n + extra)
    sig = bytes.fromhex("87038803")
    hm = (15, 19, 57, 70, 127, 291)
    matches = []
    p = -1
    while (p := dec.find(sig, p + 1)) >= 0:
        off = p + 4
        if off + 202 <= len(dec) and struct.unpack_from("<6H", dec, off + 184) == hm:
            matches.append(off)
    require(len(matches) == 1, "Tabla MT/MO no localizada")
    off = matches[0]
    d = bytearray(dec)
    texts = narc(m, *profile.MESSAGE_TEXT)
    r = rng("tms")
    used = set(hm)
    changes = 0
    slots = list(range(92)) + list(range(98, 101))
    original = [u16(dec, off + i * 2) for i in slots]
    require(all(0 < q < len(mv) for q in original), "Tabla de MT inválida")
    descriptions = {}
    for q in pool:
        try:
            descriptions[q] = text_words(m, texts, 402, q)
        except ValueError:
            pass
    palette_sig = bytes.fromhex("fd03fe03020003000400050006000700")
    require(dec.count(palette_sig) == 1, "Tabla de paletas de MT no localizada")
    palpos = dec.index(palette_sig)
    from collections import Counter, defaultdict

    observed_pal = defaultdict(Counter)
    for i in slots:
        old = u16(dec, off + 2 * i)
        item = 328 + i if i < 92 else 618 + i - 98
        observed_pal[m[mv[old][0]]][u16(dec, palpos + item * 4 + 2)] += 1
    palettes = {
        typ: counts.most_common(1)[0][0] for typ, counts in observed_pal.items()
    }
    require(len(palettes) >= 17, "Paletas de tipos incompletas")
    available = set(pool) - set(hm) - set(original)
    if "tms_extended" in options:
        available -= set(EXTENDED_MOVES) | {431}
    # Tightest description slots first to avoid exhausting suitable moves.
    lengths = {
        i: len(text_slot(m, *texts[63], 328 + i if i < 92 else 618 + i - 98)[1])
        for i in slots
    }
    results = {}
    kept = {
        i
        for i in slots
        if "fieldmoves" in options and u16(dec, off + 2 * i) in field_moves
    }
    change_slots = [i for i in slots if i not in kept]
    available -= field_moves if "fieldmoves" in options else set()
    target = (len(change_slots) * 4 + 9) // 10
    force = set(r.sample(change_slots, target))
    pending_offensive = 0
    for i in sorted(change_slots, key=lambda i: (lengths[i], i)):
        old = u16(dec, off + i * 2)
        item = 328 + i if i < 92 else 618 + i - 98
        pending_offensive += i in force
        candidates = [
            q
            for q in sorted(available)
            if q in descriptions
            and descriptions[q]
            and len(descriptions[q]) < lengths[i]
            and m[mv[q][0]] in palettes
        ]
        if not candidates:
            continue
        if pending_offensive:
            offensive = [q for q in candidates if q in goodset]
            if offensive:
                candidates = offensive
                pending_offensive -= 1
        new = r.choice(candidates)
        available.remove(new)
        struct.pack_into("<H", d, off + 2 * i, new)
        tm_final[i] = new
        struct.pack_into("<H", d, palpos + item * 4 + 2, palettes[m[mv[new][0]]])
        p, data = text_replace(m, *texts[63], item, descriptions[new])
        write(p, data)
        changes += 1
        results[i] = (old, new)
    for number, i in enumerate(slots, 1):
        if i in results:
            old, new = results[i]
            log.append(f"MT{number:02d}: ataque {old} -> {new}")
        else:
            log.append(
                f"MT{number:02d}: conservada (campo o sin descripción/paleta compatible)"
            )
    if "tms_extended" in options:
        extpos = machine_extension(dec, True)
        rext = rng("tms_extended")
        used_ext = set(tm_final) | set(EXTENDED_MOVES) | {431}
        it_ext = narc(m, *profile.ITEM_DATA)
        choices_ext = {}
        for i, old in enumerate(EXTENDED_MOVES):
            item = 1024 + i
            require(
                m[it_ext[item][0] + 15] == 101 + i,
                "Índice de objeto MT ampliada incompatible",
            )
            cap = len(text_slot(m, *texts[63], item)[1])
            choices_ext[i] = [
                q
                for q in pool
                if q not in used_ext
                and q in descriptions
                and descriptions[q]
                and len(descriptions[q]) < cap
                and m[mv[q][0]] == m[mv[old][0]]
                and ("fieldmoves" not in options or q not in field_moves)
            ]
            if "fieldmoves" in options and old in field_moves:
                choices_ext[i] = []
        # Match up to ten strong attacks, without introducing duplicates.
        order = list(range(24))
        rext.shuffle(order)
        order.sort(key=lambda i: len([q for q in choices_ext[i] if q in goodset]))
        owner = {}

        def match_good(i, seen):
            cand = [q for q in choices_ext[i] if q in goodset]
            rext.shuffle(cand)
            for q in cand:
                if q in seen:
                    continue
                seen.add(q)
                if q not in owner or match_good(owner[q], seen):
                    owner[q] = i
                    return True
            return False

        for i in order:
            if len(owner) >= 10:
                break
            match_good(i, set())
        picked = {i: q for q, i in owner.items()}
        used_ext.update(picked.values())
        rest = [i for i in range(24) if i not in picked]
        rext.shuffle(rest)
        rest.sort(key=lambda i: len(choices_ext[i]))
        for i in rest:
            cand = [q for q in choices_ext[i] if q not in used_ext]
            if cand:
                picked[i] = rext.choice(cand)
                used_ext.add(picked[i])
        for i, old in enumerate(EXTENDED_MOVES):
            new = picked.get(i, old)
            if new != old:
                struct.pack_into("<H", d, extpos + 6 * i + 2, new)
                ext_final[i] = new
                p, data = text_replace(m, *texts[63], 1024 + i, descriptions[new])
                write(p, data)
                log.append(f"MT{96+i}: ataque {old} -> {new} (mismo tipo)")
            else:
                log.append(f"MT{96+i}: conservada (campo o sin sustituto compatible)")
        log.append(
            f"MT ampliadas: {len(picked)}/24 modificadas; {sum(q in goodset for q in picked.values())} ofensivas fuertes; movimiento MO07 intacto."
        )
    # Recompress while preserving the original uncompressed prefix and boot module parameters.
    # The uncompressed module params contain the compressed end pointer.
    signature = bytes.fromhex("2106c0dedec00621")
    require(dec[:prefix].count(signature) == 1, "Parámetros ARM9 no localizados")
    module = dec[:prefix].index(signature)
    pointer = module - 8
    require(u32(dec, pointer) == ram + n, "Puntero ARM9 no coincide")
    z = blz_encode(bytes(d), prefix)
    struct.pack_into("<I", d, pointer, ram + len(z))
    z = blz_encode(bytes(d), prefix)
    require(u32(d, pointer) == ram + len(z), "Longitud ARM9 inestable")
    require(
        len(z) <= n + 860
        and (len(z) <= n or m[a + n : a + len(z)] == b"\xff" * (len(z) - n)),
        "ARM9 no cabe sin sobrescribir datos",
    )
    require(
        overlay_decode_with_origins(z, len(d))[0] == bytes(d),
        "ARM9 no verifica después de recomprimir",
    )
    write(a, z)
    write(0x2C, struct.pack("<I", len(z)))
    h = bytearray(m[:0x15E])
    struct.pack_into("<I", h, 0x2C, len(z))
    put(0x15E, crc16(h))
    log.append(
        f"MT ofensivas fuertes: {sum(tm_final[i] in goodset for i in change_slots)}/{len(change_slots)}; campo conservadas: {len(kept)}"
    )
    log.append(
        f"MT: {changes}/95 cambiadas; 6 MO intactas; iconos y descripciones actualizados; tipos con paleta confirmada; ARM9 recomprimido y verificado ({n} -> {len(z)} bytes). No verificado en hardware/emulador."
    )


def randomize_tutors_and_pickup(
    field_moves, goodset, log, m, options, pool, rng, tutor_final, write
):
    # Relocate only to an unused, all-FF range in a verified gap of the source ROM.
    # Original overlay bytes remain intact. The FAT and compressed-length field point to the new copy.
    cursor = 0x11831A00
    limit = 0x11880000
    fat, fatsz = struct.unpack_from("<II", m, 0x48)
    extents = [struct.unpack_from("<II", m, i) for i in range(fat, fat + fatsz, 8)]

    def replace_overlay(oid, mutate):
        nonlocal cursor
        op, fp, a, b, flags, dec, prefix = overlay_info(m, oid)
        d = bytearray(dec)
        mutate(d)
        z = blz_encode(bytes(d), prefix)
        require(
            overlay_decode_with_origins(z, len(d))[0] == bytes(d),
            "Overlay recomprimido no verifica",
        )
        start = (cursor + 3) & ~3
        end = start + len(z)
        require(
            end <= limit
            and not any(x < end and start < y for x, y in extents)
            and m[start:end] == b"\xff" * len(z),
            "No hay espacio libre verificado para overlay",
        )
        # The original overlay HMAC no longer describes these bytes.
        new_flags = (flags & 0xFF000000) & ~OVERLAY_VERIFY_HASH
        write(start, z)
        write(fp, struct.pack("<II", start, end))
        write(op + 28, struct.pack("<I", new_flags | len(z)))
        cursor = end

    if "tutors" in options:

        def tutor_mutate(d):
            pos = 0x51538
            require(
                tuple(struct.unpack_from("<3I", d, pos)) == (20, 2, 0)
                and tuple(struct.unpack_from("<3I", d, pos + 59 * 12)) == (231, 6, 8),
                "Tabla de tutores original incompatible",
            )
            r = rng("tutors")
            original = [u32(d, pos + 12 * i) for i in range(60)]
            choices = [
                q
                for q in pool
                if q not in original and q not in (15, 19, 57, 70, 127, 291)
            ]
            require(len(choices) >= 60, "Pool insuficiente de tutores")
            kept = {
                i
                for i, q in enumerate(original)
                if "fieldmoves" in options and q in field_moves
            }
            indices = [i for i in range(60) if i not in kept]
            choices = [
                q
                for q in choices
                if "fieldmoves" not in options or q not in field_moves
            ]
            force = set(r.sample(indices, (len(indices) * 4 + 9) // 10))
            used = set()
            for i in indices:
                cand = [
                    q
                    for q in choices
                    if q not in used and (i not in force or q in goodset)
                ]
                require(cand, "Pool de tutores insuficiente")
                new = r.choice(cand)
                used.add(new)
                tutor_final[i] = new
                struct.pack_into("<I", d, pos + i * 12, new)
                log.append(f"Tutor {i+1}: ataque {original[i]} -> {new}")
            log.append(
                f"Tutores: {len(indices)}/60 ataques; {len(kept)} de campo conservados; {sum(tutor_final[i] in goodset for i in indices)} ofensivos fuertes; costes y grupos intactos"
            )

        replace_overlay(36, tutor_mutate)
    if "pickup" in options:

        def pickup_mutate(d):
            labels = item_labels(m)
            sig = bytes.fromhex("19005c00dd00")
            require(d.count(sig) == 1, "Tabla Recogida no localizada")
            pos = d.index(sig)
            require(pos + 58 <= len(d), "Tabla Recogida truncada")
            it = narc(m, *profile.ITEM_DATA)
            r = rng("pickup")
            safe = [
                i
                for i in sorted(SAFE_ORDINARY)
                if u16(m, it[i][0]) > 0 and labels.get(i, "???") not in ("???", "None")
            ]
            original = struct.unpack_from("<29H", d, pos)
            require(
                all(0 < i < len(it) for i in original), "Objetos Recogida incompatibles"
            )
            for i, old in enumerate(original):
                price = u16(m, it[old][0])
                choices = [
                    x
                    for x in safe
                    if x != old
                    and max(1, price // 3) <= u16(m, it[x][0]) <= max(30, price * 3)
                ]
                new = r.choice(choices or [x for x in safe if x != old])
                struct.pack_into("<H", d, pos + i * 2, new)
                log.append(
                    f"Recogida {i+1}: {labels.get(old,old)} -> {labels.get(new,new)}"
                )
            log.append("Recogida: 29/29 huecos; probabilidades originales intactas")

        replace_overlay(166, pickup_mutate)
