"""Plan and write changes to a Boundless Black 2 ROM."""

from contextlib import contextmanager
from pathlib import Path
import mmap
import random
import shutil
import struct
from boundless_randomizer.infrastructure import profile
from boundless_randomizer.core.errors import require
from boundless_randomizer.core.config import (
    DEFAULT_STAB_PERCENT,
    VERSION,
    expand_options,
    normalize_options,
    validate_stab_percent,
)
from boundless_randomizer.core.encounters import SpeciesSelector
from boundless_randomizer.infrastructure.nds import (
    narc,
    overlay_decode_with_origins,
    u16,
)
from boundless_randomizer.infrastructure.profile import NAMES
from boundless_randomizer.infrastructure.features.learnsets import update_learnsets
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
from boundless_randomizer.infrastructure.features.machines import (
    randomize_machines,
)


def plan_patch(
    path: str | Path,
    seed: str,
    options: set[str],
    stab_percent: int = DEFAULT_STAB_PERCENT,
) -> tuple[list[tuple[int, int]], list[str]]:
    options = expand_options(normalize_options(options))
    validate_stab_percent(stab_percent)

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

        def targets(s):
            a, b = ev[s]
            return [
                u16(m, p + 4)
                for p in range(a, b, 6)
                if u16(m, p) and u16(m, p + 4) in bs and u16(m, p + 4) != s
            ]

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
        tm_final = None
        if "tms" in options:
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
        personal_pending = {}

        stats = {
            species: sum(m[start : start + 6])
            for species, (start, end) in enumerate(pe)
            if end - start == 76
        }
        starter_pool = set(base) - profile.RESTRICTED_SPECIES - {292}
        allowed_categories = set().union(
            *(
                species
                for option, species in profile.SPECIES_CATEGORIES.items()
                if option in options
            )
        )
        eligible = starter_pool | (set(base) & allowed_categories)
        selector = SpeciesSelector(stats, eligible, "catch_all" in options)
        starters = []
        if "starters" in options:
            starters = randomize_starters(
                ability,
                sorted(starter_pool),
                log,
                m,
                options,
                pe,
                put,
                rng,
                targets,
                write,
            )
        if "moves" in options or starters:
            update_learnsets(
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
            )
        randomize_personal(
            ability, log, m, options, pe, personal_pending, valid_records, rng
        )
        if "wild" in options:
            randomize_wild(m, log, put, rng, selector)
        if "trainers" in options:
            randomize_trainers(m, log, move_lists, mv, pool, rng, write, selector)
        if "shops" in options:
            randomize_shops(log, m, options, put, rng)
        if "field" in options:
            randomize_field_items(log, m, put, rng)
        if "statics" in options:
            randomize_statics(
                ability,
                base,
                bs,
                log,
                m,
                options,
                pe,
                put,
                rng,
                targets,
                write,
                selector,
            )
        if "gifts" in options:
            randomize_gifts(ability, base, log, m, pe, put, rng, targets, selector)
        if options & {"events_new", "warp", "secrets", "gifts_special"}:
            randomize_extra_events(
                ability, base, log, m, options, pe, put, rng, selector
            )
        if "tms" in options:
            randomize_machines(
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
        finalize_compatibility(
            m, options, pe, personal_pending, valid_records, rng, write, log
        )
        log.append(
            "Unverified encounter scripts are preserved. Gameplay requires emulator verification."
        )
        if "catch_all" in options:
            log.append(
                f"Catch 'Em All coverage: {len(selector.encountered)} of {len(eligible)} eligible species."
            )
        log.append(f"Bytes modificados: {len(patch)}")
        return sorted(patch.items()), log


class BoundlessBlack2Repository:
    def plan(
        self, source: Path, seed: str, options: set[str], stab_percent: int
    ) -> tuple[list[tuple[int, int]], list[str]]:
        return plan_patch(source, seed, options, stab_percent)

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
