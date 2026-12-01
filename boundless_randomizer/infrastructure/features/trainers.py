"""Read and patch the trainers data in Boundless Black 2."""

from functools import lru_cache
import struct
from boundless_randomizer.infrastructure import profile
from boundless_randomizer.core.trainers import (
    EARLY_LEVEL,
    EVOLVED_LEVEL,
    LEGENDARY_MIN_LEVEL,
    LEGENDARY_TEAM_DIVISOR,
    moves_at_level,
    trainer_candidates,
)
from boundless_randomizer.core.errors import require
from boundless_randomizer.infrastructure.nds import narc, u16
from boundless_randomizer.infrastructure.profile import (
    ITEM_NAMES,
    NAMES,
    PAIRS,
    form_name,
)


def randomize_trainers(
    ability,
    base,
    bs,
    ev,
    evolved,
    form_pool,
    log,
    m,
    move_lists,
    mv,
    options,
    patch,
    pe,
    pool,
    rec,
    rng,
    write,
):
    meta = narc(m, *profile.TRAINER_METADATA)
    teams = narc(m, *profile.TRAINER_TEAMS)
    pairs = set(PAIRS)
    mega_items = {x[2] for x in pairs}
    r = rng("trainers")
    rm = rng("megas")
    count = mega = 0
    skipped = []
    protected = 0
    rext = rng("trainers_extended")
    extended = 0
    move_pool_set = set(pool)
    offensive_moves = {
        q for q in pool if m[mv[q][0] + 2] in (1, 2) and m[mv[q][0] + 3] > 0
    }

    @lru_cache(maxsize=None)
    def moves_at(species, level):
        return moves_at_level(
            move_lists[species], level, move_pool_set, offensive_moves
        )

    safe_early = [s for s in base if 25 not in [ability(pe[s][0], k) for k in range(3)]]

    @lru_cache(maxsize=None)
    def candidates_at(level, custom):
        return trainer_candidates(base, safe_early, evolved, level, custom, moves_at)

    for tid in range(1, len(meta)):
        a, b = meta[tid]
        c, d = teams[tid]
        flags = m[a]
        n = m[a + 3]
        if not n:
            continue
        stride = 8 + (8 if flags & 1 else 0) + (2 if flags & 2 else 0)
        if flags not in (0, 1, 2, 3) or not 1 <= n <= 6 or d - c != n * stride:
            skipped.append(tid)
            continue
        for j in range(n):
            p = c + j * stride
            lv = u16(m, p + 2)
            old = u16(m, p + 4)
            form = u16(m, p + 6)
            item = u16(m, p + 8) if flags & 2 else 0
            if not (1 <= lv <= 255 and old in bs):
                continue
            if item in mega_items:
                require(
                    (old, form, item) in pairs, "Pareja de mega original desconocida"
                )
                if "megas" not in options:
                    protected += 1
                    continue
                # Same proven mapping and original metadata, including ability slot.
                slot = m[p + 1] >> 4
                choices = [
                    (s, f, it)
                    for s, f, it in PAIRS
                    if s != old
                    and (slot not in (1, 2, 3) or ability(pe[s][0], slot - 1))
                    and any(moves_at(s, lv))
                ]
                require(choices, "Sin mega compatible")
                s, f, it = rm.choice(choices)
                write(p + 4, struct.pack("<HHH", s, f, it))
                if flags & 1:
                    write(p + 10, struct.pack("<4H", *moves_at(s, lv)))
                mega += 1
                log.append(
                    f"Mega entrenador {tid} hueco {j+1} Nv{lv}: {NAMES[old]} -> {NAMES[s]} ({ITEM_NAMES[it]})"
                )
                continue
            if "trainers" not in options:
                continue
            # Only permit the expanded objects actually observed and identified.
            special = bool(form or item >= 639)
            if special and (
                "trainers_extended" not in options
                or (item >= 639 and item not in (742, 803))
            ):
                protected += 1
                continue
            candidates = candidates_at(lv, bool(flags & 1))
            if not candidates:
                continue
            if special:
                s = rext.choice([x for x in candidates if x != old] or candidates)
                extended += 1
                log.append(
                    f"Entrenador ampliado {tid} hueco {j+1}: {NAMES[old]} forma {form} -> {NAMES[s]}; objeto {item} conservado"
                )
            else:
                s = r.choice(candidates)
            f = 0
            if form_pool:
                # Uniform pool over species/form combinations; separate RNG to avoid perturbing other categories.
                rf = rng("trainer_form:" + str(tid) + ":" + str(j))
                extra = [
                    (z, ff)
                    for z, ff in form_pool
                    if (
                        lv < EVOLVED_LEVEL
                        or not any(u16(m, q) for q in range(*ev[rec(z, ff)], 6))
                    )
                    and (
                        lv >= EARLY_LEVEL
                        or 25 not in [ability(pe[rec(z, ff)][0], k) for k in range(3)]
                    )
                    and (not flags & 1 or any(moves_at(rec(z, ff), lv)))
                ]
                if extra and rf.randrange(len(candidates) + len(extra)) < len(extra):
                    s, f = rf.choice(extra)
            write(p + 4, struct.pack("<HH", s, f))
            write(p + 1, b"\x00")
            if flags & 1:
                write(
                    p + 8 + (2 if flags & 2 else 0),
                    struct.pack("<4H", *moves_at(rec(s, f), lv)),
                )
            if f:
                log.append(
                    f"Forma entrenador {tid} hueco {j+1}: {form_name(s,f)} Nv{lv}"
                )
            count += 1
    # Limite de legendarios por equipo.
    restricted = (
        {144, 145, 146, 150, 151, 243, 244, 245, 249, 250, 251}
        | set(range(377, 387))
        | set(range(480, 495))
        | set(range(638, 650))
        | {
            959,
            960,
            961,
            962,
            965,
            966,
            967,
            968,
            969,
            970,
            971,
            972,
            974,
            1000,
            1001,
            1002,
            1003,
            1004,
            1006,
            1007,
            1008,
            1012,
            1013,
            1014,
            1015,
            1016,
            1017,
            1018,
            1021,
            1029,
            1030,
            1032,
            1037,
            1038,
            1039,
            1040,
            1041,
            1042,
            1043,
            1044,
            1045,
            1046,
            1047,
            1048,
            1051,
            1052,
            1053,
            1054,
            1065,
            1066,
            1069,
            1070,
            1071,
            1078,
            1081,
            1084,
            1085,
        }
    )

    def current16(p):
        return patch.get(p, m[p]) | (patch.get(p + 1, m[p + 1]) << 8)

    removed = 0

    if "trainers" in options:

        valid_teams = []
        eligible = []
        mandatory = []
        removed_early = 0
        removed_multiple = 0
        removed_global = 0

        def replace_legend(p, flags, rl):

            lv = u16(m, p + 2)
            old = current16(p + 4)
            item = current16(p + 8) if flags & 2 else 0

            if item in mega_items:

                slot = m[p + 1] >> 4

                choices = [
                    (s, f, it)
                    for s, f, it in PAIRS
                    if s not in restricted
                    and any(moves_at(s, lv))
                    and (slot not in (1, 2, 3) or ability(pe[s][0], slot - 1))
                ]

                require(choices, "Sin mega compatible")

                s, f, it = rl.choice(choices)

                write(p + 4, struct.pack("<HHH", s, f, it))

                if flags & 1:
                    write(p + 10, struct.pack("<4H", *moves_at(s, lv)))

            else:

                choices = [
                    s for s in candidates_at(lv, bool(flags & 1)) if s not in restricted
                ]

                require(choices, "Sin sustituto compatible")

                s = rl.choice(choices)

                write(p + 4, struct.pack("<HH", s, 0))

                write(p + 1, b"\x00")

                if flags & 1:
                    write(
                        p + 8 + (2 if flags & 2 else 0),
                        struct.pack("<4H", *moves_at(s, lv)),
                    )

            log.append(f"Limite legendarios: " f"{NAMES[old]} -> {NAMES[s]} " f"Nv{lv}")

        for tid in range(1, len(meta)):

            a, b = meta[tid]
            c, d = teams[tid]
            flags = m[a]
            n = m[a + 3]

            if not n:
                continue

            stride = 8 + (8 if flags & 1 else 0) + (2 if flags & 2 else 0)

            require(
                flags in (0, 1, 2, 3) and 1 <= n <= 6 and d - c == n * stride,
                "Equipo no validado",
            )

            valid_teams.append((tid, c, n, stride, flags))

            rl = rng("legend_limit:" + str(tid))
            legends = []
            locked = []

            for j in range(n):

                p = c + j * stride

                if current16(p + 4) not in restricted:
                    continue

                olditem = u16(m, p + 8) if flags & 2 else 0

                oldform = u16(m, p + 6)

                protected = (olditem in mega_items and "megas" not in options) or (
                    olditem not in mega_items
                    and (oldform or olditem >= 639)
                    and (
                        "trainers_extended" not in options
                        or (olditem >= 639 and olditem not in (742, 803))
                    )
                )

                if u16(m, p + 2) < LEGENDARY_MIN_LEVEL:

                    require(not protected, "Legendario temprano protegido")

                    replace_legend(p, flags, rl)
                    removed_early += 1
                    continue

                legends.append(p)

                if protected:
                    locked.append(p)

            if not legends:
                continue

            require(len(locked) <= 1, "Varios legendarios protegidos")

            keep = locked[0] if locked else rl.choice(legends)

            for p in legends:

                if p != keep:
                    replace_legend(p, flags, rl)
                    removed_multiple += 1

            entry = (tid, keep, flags)

            if locked:
                mandatory.append(entry)
            else:
                eligible.append(entry)

        # Limite global del 20%.
        maximum = len(valid_teams) // LEGENDARY_TEAM_DIVISOR

        require(len(mandatory) <= maximum, "Demasiados legendarios protegidos")

        rg = rng("legend_global_20")
        rg.shuffle(eligible)

        available = maximum - len(mandatory)

        for tid, p, flags in eligible[available:]:

            replace_legend(p, flags, rg)
            removed_global += 1

        # Verificacion final independiente.
        final_teams = 0
        final_legends = 0

        for tid, c, n, stride, flags in valid_teams:

            count_leg = 0

            for j in range(n):

                p = c + j * stride

                if current16(p + 4) in restricted:

                    require(u16(m, p + 2) >= 30, "Legendario por debajo de Nv30")

                    count_leg += 1

            require(count_leg <= 1, "Mas de un legendario por equipo")

            final_legends += count_leg
            final_teams += bool(count_leg)

        require(final_teams <= maximum, "Limite global del 20% incumplido")

        removed = removed_early + removed_multiple + removed_global

        pct = 100 * final_teams / max(1, len(valid_teams))

        log.append(f"Legendarios eliminados por nivel: " f"{removed_early}")

        log.append(f"Legendarios multiples eliminados: " f"{removed_multiple}")

        log.append(f"Legendarios eliminados por limite global: " f"{removed_global}")

        log.append(
            f"Entrenadores con legendarios: "
            f"{final_teams}/{len(valid_teams)} "
            f"({pct:.2f}%)"
        )

        log.append(
            "VERIFICADO: maximo 20%, " "un legendario por equipo " "y nivel minimo 30"
        )

    log.append(f"Legendarios sobrantes sustituidos: {removed}")

    if "megas" in options:
        require(
            mega == 109,
            f"Se esperaban 109 megas originales, hay {mega}; usa ROM sin entrenadores randomizados",
        )
    log.insert(
        4,
        f"Entrenadores: {count} Pokemon normales; {mega} megas; {protected} huecos protegidos; {len(skipped)} equipos con formato no validado",
    )
    log.append("Equipos omitidos: " + ",".join(map(str, skipped)))
    log.append(f"Huecos especiales de entrenadores incluidos: {extended}")
