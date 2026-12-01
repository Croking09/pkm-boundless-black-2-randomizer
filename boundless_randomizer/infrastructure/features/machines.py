"""Read and patch the machines data in Boundless Black 2."""

import struct
from boundless_randomizer.infrastructure import profile
from boundless_randomizer.core.errors import require
from boundless_randomizer.infrastructure.nds import (
    blz_encode,
    crc16,
    narc,
    overlay_decode_with_origins,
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
    change_slots = slots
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
            ]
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
        f"MT ofensivas fuertes: {sum(tm_final[i] in goodset for i in change_slots)}/{len(change_slots)}"
    )
    log.append(
        f"MT: {changes}/95 cambiadas; 6 MO intactas; iconos y descripciones actualizados; tipos con paleta confirmada; ARM9 recomprimido y verificado ({n} -> {len(z)} bytes). No verificado en hardware/emulador."
    )
