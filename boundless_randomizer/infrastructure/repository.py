"""Plan and write changes to a Boundless Black 2 ROM."""

from contextlib import contextmanager
from pathlib import Path
import mmap
import random
import shutil
import struct
from boundless_randomizer.infrastructure import profile
from boundless_randomizer.core.errors import require
from boundless_randomizer.core.config import VERSION
from boundless_randomizer.infrastructure.nds import (
    narc,
    overlay_decode_with_origins,
    overlay_info,
    u16,
    u32,
)
from boundless_randomizer.infrastructure.profile import (
    EXTENDED_MOVES,
    NAMES,
    allowed_forms,
)
from boundless_randomizer.infrastructure.features.learnsets import randomize_learnsets
from boundless_randomizer.infrastructure.features.personal import (
    finalize_compatibility,
    randomize_personal,
)
from boundless_randomizer.infrastructure.features.encounters import randomize_wild
from boundless_randomizer.infrastructure.features.trainers import randomize_trainers
from boundless_randomizer.infrastructure.features.starters import randomize_starters
from boundless_randomizer.infrastructure.features.items import (
    randomize_field_items,
    randomize_shops,
)
from boundless_randomizer.infrastructure.features.events import (
    randomize_extra_events,
    randomize_gifts,
    randomize_statics,
)
from boundless_randomizer.infrastructure.features.trades import randomize_trades
from boundless_randomizer.infrastructure.features.machines import (
    randomize_machines,
    randomize_tutors_and_pickup,
)


def plan_patch(path, seed, options):
    def rng(key):
        return random.Random(seed + "|" + key)

    with (
        open(path, "rb") as fh,
        mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as m,
    ):
        pe = narc(m, *profile.PERSONAL_DATA)
        le = narc(m, *profile.LEVEL_UP_LEARNSETS)
        ev = narc(m, *profile.EVOLUTIONS)
        mv = narc(m, *profile.MOVE_DATA)
        patch = {}
        log = [
            "Boundless Randomizer " + VERSION,
            "ROM: " + Path(path).name,
            "Semilla: " + seed,
        ]

        def write(p, data):
            require(0 <= p <= len(m) - len(data), "Edición fuera de ROM")
            for i, x in enumerate(data):
                if m[p + i] != x:
                    patch[p + i] = x
                else:
                    patch.pop(p + i, None)

        def put(p, x):
            write(p, struct.pack("<H", x))

        def ability(a, k):
            return m[a + 24 + k] | ((u16(m, a + 12 + k * 2) >> 14) << 8)

        def valid(s):
            a, b = pe[s]
            x, y = le[s]
            return b - a == 76 and all(m[a : a + 6]) and y - x > 4 and ability(a, 0) > 0

        base = [s for s in sorted(NAMES) if valid(s)]
        require(len(base) == 1025, "No se han encontrado las 1025 especies base")
        bs = set(base)
        log.append("Especies base verificadas: " + str(len(base)))
        valid_records = [s for s in range(1, len(pe)) if valid(s)]
        # Exclude non-playable base records 650..709; allow original form records in data-only edits.
        records = [s for s in valid_records if s in bs or s >= 1086]
        form_records = allowed_forms(m, pe, le)
        if options & {"forms", "forms_extended"}:
            records = sorted(
                set(records) | {x for x in form_records.values() if x in valid_records}
            )

        def rec(s, f=0):
            return form_records.get((s, f), s)

        # Forms share the original species number, separate form ID, and personal record.
        form_pool = sorted(form_records) if "forms_extended" in options else []
        log.append(
            f"Formas persistentes permitidas: {len(form_records)}; mega/Gigamax/primigenias/combate excluidas de la selección de formas"
        )

        def targets(s):
            a, b = ev[s]
            return [
                u16(m, p + 4)
                for p in range(a, b, 6)
                if u16(m, p) and u16(m, p + 4) in bs and u16(m, p + 4) != s
            ]

        evolved = {s for s in base if not targets(s)}
        move_lists = {}
        observed = set()
        for s, (a, b) in enumerate(le):
            require(
                b - a >= 4 and (b - a) % 4 == 0 and m[b - 4 : b] == b"\xff" * 4,
                "Formato de ataques desconocido",
            )
            move_lists[s] = [(u16(m, p), u16(m, p + 2)) for p in range(a, b - 4, 4)]
            observed.update(q for q, l in move_lists[s])
        pool = [
            q
            for q in sorted(observed)
            if 0 < q < len(mv)
            and q != 165
            and mv[q][1] - mv[q][0] == 36
            and m[mv[q][0] + 5]
            and m[mv[q][0] + 2] in (0, 1, 2)
        ]
        good = [
            q
            for q in pool
            if m[mv[q][0] + 2] in (1, 2)
            and m[mv[q][0] + 3] >= 50
            and (m[mv[q][0] + 4] >= 80 or not m[mv[q][0] + 4])
        ]
        require(pool and good, "Pool de ataques vacío")
        # Keep field moves in the original machine/tutor slots (Gen 5 ZX).
        field_moves = {15, 19, 57, 70, 148, 91, 100, 127, 230, 291}
        goodset = set(good) - {
            12,
            32,
            49,
            82,
            90,
            120,
            138,
            153,
            173,
            206,
            248,
            252,
            264,
            329,
            353,
            364,
            387,
            389,
            419,
            485,
            492,
            704,
        }
        good = sorted(goodset)
        tm_final = None
        tutor_final = None
        ext_final = list(EXTENDED_MOVES)
        # Locate tables even when just compatibility is enabled.
        if options & {"tms", "compat"}:
            aa, _, rr, nn = struct.unpack_from("<4I", m, 0x20)
            arm0 = m[aa : aa + nn]
            ft, ex = struct.unpack_from("<II", arm0, nn - 8)
            arm_dec, _ = overlay_decode_with_origins(arm0, nn + ex)
            hm = (15, 19, 57, 70, 127, 291)
            sig = bytes.fromhex("87038803")
            poss = []
            pp = -1
            while (pp := arm_dec.find(sig, pp + 1)) >= 0:
                off0 = pp + 4
                if (
                    off0 + 202 <= len(arm_dec)
                    and struct.unpack_from("<6H", arm_dec, off0 + 184) == hm
                ):
                    poss.append(off0)
            require(len(poss) == 1, "Tabla MT/MO no localizada")
            tm_final = list(struct.unpack_from("<101H", arm_dec, poss[0]))
        if options & {"tutors", "tutorcompat"}:
            td = overlay_info(m, 36)[5]
            tp = 0x51538
            require(
                tuple(struct.unpack_from("<3I", td, tp)) == (20, 2, 0)
                and tuple(struct.unpack_from("<3I", td, tp + 59 * 12)) == (231, 6, 8),
                "Tabla de tutores original incompatible",
            )
            tutor_final = [u32(td, tp + 12 * i) for i in range(60)]
        # Track personal records in memory: compatibility is finalized after MT/tutor contents.
        personal_pending = {}

        if "moves" in options:
            randomize_learnsets(
                good, le, log, m, move_lists, options, pool, records, rng, write
            )
        if options & {"abilities", "items", "compat", "tutorcompat"}:
            randomize_personal(
                ability, log, m, options, pe, personal_pending, records, rng
            )
        if "wild" in options:
            randomize_wild(base, form_records, log, m, options, patch, put, rng, write)
        if options & {"trainers", "megas"}:
            randomize_trainers(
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
            )
        if "starters" in options:
            randomize_starters(
                ability, base, log, m, options, pe, put, rng, targets, write
            )
        if "shops" in options:
            randomize_shops(log, m, options, put, rng)
        if "field" in options:
            randomize_field_items(log, m, put, rng)
        if "statics" in options:
            randomize_statics(
                ability, base, bs, log, m, options, pe, put, rng, targets, write
            )
        if "gifts" in options:
            randomize_gifts(ability, base, form_pool, log, m, pe, put, rng, targets)
        if options & {"events_new", "warp", "secrets", "gifts_special"}:
            randomize_extra_events(
                ability, base, form_pool, log, m, options, pe, put, rng
            )
        if "trades" in options:
            randomize_trades(base, bs, form_pool, log, m, rng, write)
        if "tms" in options:
            randomize_machines(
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
            )
        if options & {"tutors", "pickup"}:
            randomize_tutors_and_pickup(
                field_moves, goodset, log, m, options, pool, rng, tutor_final, write
            )
        finalize_compatibility(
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
        )
        log.append(
            "Experimental: no se han probado las nuevas opciones en emulador. Estáticos y trades no verificados se preservan; no importación RNQS de ZX."
        )
        log.append(f"Bytes modificados: {len(patch)}")
        return sorted(patch.items()), log


class BoundlessBlack2Repository:
    def plan(self, source, seed, options):
        return plan_patch(source, seed, options)

    @contextmanager
    def write(self, source, output, patch):
        created = False
        try:
            with source.open("rb") as original, output.open("xb") as copy:
                created = True
                shutil.copyfileobj(original, copy, 8 * 1024 * 1024)
            with output.open("r+b") as file, mmap.mmap(file.fileno(), 0) as rom:
                for offset, value in patch:
                    rom[offset] = value
                rom.flush()
                require(
                    all(rom[offset] == value for offset, value in patch),
                    "Verificación de escritura fallida",
                )
            yield
        except BaseException:
            if created:
                output.unlink(missing_ok=True)
            raise
