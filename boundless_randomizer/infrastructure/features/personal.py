"""Read and patch the personal data in Boundless Black 2."""

import struct
from ..graphics import item_labels
from boundless_randomizer.infrastructure import profile
from boundless_randomizer.core.errors import require
from boundless_randomizer.core.items import SAFE_ORDINARY
from boundless_randomizer.infrastructure.nds import narc, u16
from boundless_randomizer.infrastructure.profile import NAMES, extended_compatibility


def randomize_personal(ability, log, m, options, pe, personal_pending, records, rng):
    labels = item_labels(m)
    # Combine item + ability changes in one local record to preserve high bits.
    r = rng("abilities")
    ri = rng("items")
    rc = rng("compat")
    rt = rng("tutorcompat")
    ac = ic = cc = tc = 0
    ability_pool = sorted(
        {
            ability(pe[s][0], k)
            for s in records
            for k in range(3)
            if 0 < ability(pe[s][0], k) <= 310 and ability(pe[s][0], k) != 25
        }
        - {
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
    )
    # Berries and battle-held items actually observed, excluding mega stones and progression objects.
    allow = (
        (SAFE_ORDINARY & set(range(149, 328)))
        | set(range(537, 565))
        | {803, 813, 814, 815, 816, 819, 820, 821, 822}
    )
    it = narc(m, *profile.ITEM_DATA)
    item_pool = [
        i
        for i in sorted(allow)
        if labels.get(i, "???") not in ("???", "None") and u16(m, it[i][0]) > 0
    ]
    log.append(
        f"Pool de habilidades sin equivalentes ZX: {len(ability_pool)}; pool objetos equipados: {len(item_pool)}"
    )
    rp = rng("paradox")
    paradox_changed = 0
    protected_abilities = []
    for s in records:
        a, b = pe[s]
        data = bytearray(m[a:b])
        orig = [ability(a, k) for k in range(3)]
        paradox_record = (
            "paradox" in options and 1055 <= s <= 1064 and orig == [25, 25, 25]
        )
        if (
            "abilities" in options
            and (25 not in orig or paradox_record)
            and max(orig) <= 310
            and s != 292
        ):
            # Three distinct ability slots, except protected original records.
            new = (rp if paradox_record else r).sample(ability_pool, 3)
            if paradox_record:
                paradox_changed += 1
                log.append(f"Habilidad paradoja {NAMES[s]} ({s}): {orig} -> {new}")
            for k, x in enumerate(new):
                data[24 + k] = x & 255
                struct.pack_into(
                    "<H",
                    data,
                    12 + k * 2,
                    (u16(data, 12 + k * 2) & 0x3FFF) | ((x >> 8) << 14),
                )
            ac += 1
        elif "abilities" in options:
            protected_abilities.append(s)
        if "items" in options and item_pool:
            for k in range(3):
                pos = 12 + k * 2
                x = u16(data, pos)
                # Preserve special/form-related held items. For ordinary species assign
                # common/rare slots with independent chances; do not make every catch hold an item.
                old = x & 0x3FFF
                if old and old not in allow:
                    continue
                if k == 2 and not old:
                    continue
                newitem = (
                    ri.choice(item_pool)
                    if (old or ri.random() < (0.35 if k == 0 else 0.5))
                    else 0
                )
                if k == 1 and newitem and newitem == (u16(data, 12) & 0x3FFF):
                    newitem = ri.choice([i for i in item_pool if i != newitem])
                struct.pack_into("<H", data, pos, (x & 0xC000) | newitem)
                ic += old != newitem
        if "compat" in options:
            # Vanilla layout: 92 TMs, 6 HMs, 3 TMs. Preserve remaining bits.
            for bit in range(101):
                pos = 40 + bit // 8
                mask = 1 << (bit % 8)
                data[pos] = (data[pos] & ~mask) | (
                    mask if 92 <= bit < 98 or rc.random() < 0.5 else 0
                )
            cc += 1
        if "tutorcompat" in options:
            for group, number in enumerate((15, 17, 13, 15)):
                for bit in range(number):
                    pos = 60 + 4 * group + bit // 8
                    mask = 1 << (bit % 8)
                    data[pos] = (data[pos] & ~mask) | (mask if rt.random() < 0.5 else 0)
            tc += 1
        personal_pending[s] = data
    log.append(
        f"Habilidades: {ac}; objetos equipados: {ic}; compatibilidad MT/MO: {cc}; compatibilidad tutores: {tc}"
    )
    if "abilities" in options:
        log.append(
            f"Paradojas antes protegidas modificadas: {paradox_changed}; registros de habilidad protegidos: {protected_abilities}"
        )


def finalize_compatibility(
    base,
    ext_final,
    log,
    m,
    move_lists,
    options,
    pe,
    personal_pending,
    records,
    rng,
    targets,
    tm_final,
    tutor_final,
    write,
):
    # Final compatibility uses the actual randomized attack IDs, not the old tables.
    flagspec = []
    if "compat" in options:
        flagspec.extend((q, 40 + i // 8, 1 << (i % 8)) for i, q in enumerate(tm_final))
    if "tutorcompat" in options:
        # ZX personal order is yellow, green, red, blue vs red, yellow, blue, green.
        for group, (start, count) in enumerate(((13, 15), (43, 17), (0, 13), (28, 15))):
            flagspec.extend(
                (tutor_final[start + i], 60 + 4 * group + i // 8, 1 << (i % 8))
                for i in range(count)
            )
    sanity_count = 0
    inheritance = 0
    if "sanity" in options:
        for species, data in personal_pending.items():
            learned = {q for q, l in move_lists[species] if q}
            for q, pos, mask in flagspec:
                if q in learned and not data[pos] & mask:
                    data[pos] |= mask
                    sanity_count += 1
    if "inherit" in options:
        # Fixed point handles split evolutions and any cycles in the expanded table.
        edges = [
            (s, t)
            for s in base
            for t in targets(s)
            if s in personal_pending and t in personal_pending
        ]
        locations = {pos: 0 for q, pos, mask in flagspec}
        for q, pos, mask in flagspec:
            locations[pos] |= mask
        while True:
            changes = 0
            for s, t in edges:
                src = personal_pending[s]
                dst = personal_pending[t]
                for pos, mask in locations.items():
                    new = dst[pos] | (src[pos] & mask)
                    if new != dst[pos]:
                        changes += (new ^ dst[pos]).bit_count()
                        dst[pos] = new
            inheritance += changes
            if not changes:
                break
    if "compat" in options:
        # Code lookup uses TML1 with a bitset per machine, indexed by personal/form record.
        # Entries 101..124 are MT96..119 and entry 254 is MO07. Leave all other rows untouched.
        ea, stride = extended_compatibility(m)
        er = rng("compat_extended")
        rows = {
            i: bytearray(m[ea + (i - 101) * stride : ea + (i - 100) * stride])
            for i in [*range(101, 125), 254]
        }

        def has(row, s):
            return bool(row[s // 8] & (1 << (s % 8)))

        def flag(row, s, on):
            mask = 1 << (s % 8)
            row[s // 8] = (row[s // 8] & ~mask) | (mask if on else 0)

        for species in records:
            learned = {q for q, l in move_lists[species] if q}
            for i, q in enumerate(ext_final, 101):
                allowed = er.random() < 0.5
                if "sanity" in options and q in learned and not allowed:
                    allowed = True
                    sanity_count += 1
                flag(rows[i], species, allowed)
            flag(rows[254], species, True)
        if "inherit" in options:
            edges = [
                (s, t)
                for s in base
                for t in targets(s)
                if s in personal_pending and t in personal_pending
            ]
            while True:
                count = 0
                for a, b in edges:
                    for row in rows.values():
                        if has(row, a) and not has(row, b):
                            flag(row, b, True)
                            count += 1
                inheritance += count
                if not count:
                    break
        for i, row in rows.items():
            write(ea + (i - 101) * stride, row)
        require(all(has(rows[254], s) for s in records), "Falta compatibilidad MO07")
        log.append(
            f"Compatibilidad ampliada: 24 MT aleatorias, MO07 (Treparrocas) universal en {len(records)} registros; restantes filas TML1 intactas."
        )
    for species, data in personal_pending.items():
        write(pe[species][0], data)
    log.append(
        f"Coherencia MT/tutor: {sanity_count} permisos añadidos; herencia evolutiva: {inheritance} permisos añadidos"
    )
    log.append(
        "MT96-119: contenido del mismo tipo si se activa su opción; compatibilidad aleatoria si se activa compat. MO07: movimiento original, compatibilidad universal con compat activada."
    )
