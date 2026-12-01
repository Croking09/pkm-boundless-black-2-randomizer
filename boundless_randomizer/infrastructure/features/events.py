"""Read and patch the events data in Boundless Black 2."""

import hashlib
import struct
from boundless_randomizer.infrastructure import profile
from boundless_randomizer.core.errors import require
from boundless_randomizer.infrastructure.nds import narc, u16
from boundless_randomizer.infrastructure.profile import (
    DYNAMIC_EVENTS,
    EXTRA_STATIC_HASHES,
    EXTRA_STATIC_REFS,
    GIFT_GROUPS,
    GIFT_HASHES,
    NAMES,
    NEW_EVENTS,
    NEW_EVENT_HASHES,
    SECRET_EVENTS,
    SPECIAL_GIFTS,
    STATIC_HASHES,
    STATIC_REFS,
    UB_ORIGINAL,
    WARP_ORIGINAL,
    form_name,
)


def randomize_statics(ability, base, bs, log, m, options, pe, put, rng, targets, write):
    sc = narc(m, *profile.EVENT_SCRIPTS)
    r = rng("statics")
    done = 0
    skipped = []
    # Original script groups only: protect the whole group if a single script differs.
    for old, refs in STATIC_REFS.items():
        if any(
            hashlib.sha256(m[sc[i][0] : sc[i][1]]).hexdigest() != STATIC_HASHES[i]
            or u16(m, sc[i][0] + off) != old
            for i, off in refs
        ):
            skipped.append(old)
            continue
        candidates = [
            s
            for s in base
            if s != old and 25 not in [ability(pe[s][0], k) for k in range(3)]
        ]
        # Egg or low level gifts use basic Pokémon to avoid invalid evolution-stage assumptions.
        if old == 440:
            candidates = [
                s for s in candidates if s not in {t for z in base for t in targets(z)}
            ]
        new = r.choice(candidates)
        if old in (133, 440, 129):
            continue  # Consume the legacy draw to preserve grotto seeds.
        for i, off in refs:
            put(sc[i][0] + off, new)
        log.append(f"Estático {NAMES[old]} -> {NAMES[new]} ({len(refs)} referencias)")
        done += 1
    extra_done = 0
    if "statics_extended" in options:
        # Change the encounter, repeated cry/display species IDs and the Regigigas party checks together.
        require(
            all(
                hashlib.sha256(m[slice(*sc[i])]).hexdigest() == h
                for i, h in EXTRA_STATIC_HASHES.items()
            ),
            "Scripts ampliados incompatibles con este randomizer",
        )
        require(
            all(
                u16(m, sc[i][0] + off) == old
                for old, refs in EXTRA_STATIC_REFS.items()
                for i, off in refs
            ),
            "Referencias estáticas ampliadas incompatibles",
        )
        rx = rng("statics_extended")
        # Distinct non-fusion species; original overworld models, camera and dialogue remain.
        ec = [
            s
            for s in base
            if s not in EXTRA_STATIC_REFS
            and s not in (292, 643, 644, 646)
            and 25 not in [ability(pe[s][0], k) for k in range(3)]
        ]
        selected = rx.sample(ec, len(EXTRA_STATIC_REFS))
        for (old, refs), new in zip(EXTRA_STATIC_REFS.items(), selected):
            for i, off in refs:
                put(sc[i][0] + off, new)
            log.append(
                f"Estático ampliado {NAMES[old]} -> {NAMES[new]} ({len(refs)} referencias)"
            )
            extra_done += 1
        log.append(
            "Regigigas: requisitos de los tres Pokémon sustitutos actualizados; modelos y diálogos de mapa originales"
        )
    hh = narc(m, *profile.HIDDEN_GROTTOES)
    gslots = 0
    # Restricted grotto pool: original DS species with supported graphics; preserve rarity and levels.
    allowed = set(range(1, 494)) | {
        505,
        507,
        510,
        527,
        529,
        531,
        533,
        535,
        538,
        539,
        542,
        545,
        546,
        548,
        550,
        556,
        558,
        560,
        561,
        564,
        569,
        573,
        575,
        578,
        580,
        582,
        585,
        587,
        594,
        597,
        607,
        610,
        614,
        618,
        619,
        621,
        622,
        624,
        628,
        630,
        631,
        632,
    }
    allowed = sorted(allowed & bs)
    for a, b in hh:
        require(b - a == 220, "Gruta no compatible")
        for version in range(2):
            for rarity in range(3):
                p = a + version * 78 + rarity * 26
                groupmap = {}
                for j in range(4):
                    old = u16(m, p + j * 2)
                    form = m[p + 20 + j]
                    if old not in bs or not 1 <= m[p + 12 + j] <= m[p + 8 + j] <= 103:
                        continue
                    key = (old, form)
                    if key not in groupmap:
                        groupmap[key] = r.choice([x for x in allowed if x != old])
                    new = groupmap[key]
                    put(p + j * 2, new)
                    write(p + 20 + j, b"\0")
                    gslots += 1
    log.append(
        f"Estáticos: {done} grupos de scripts + {extra_done} ampliados, {gslots} huecos de grutas (dos versiones); omitidos {skipped}; fusión Kyurem y estáticos no verificados intactos"
    )


def randomize_gifts(ability, base, form_pool, log, m, pe, put, rng, targets):
    sc = narc(m, *profile.EVENT_SCRIPTS)
    rg = rng("gifts")
    done = 0
    fossils = 0
    eggs = 0
    # Validate complete original scripts before any gift changes. This remains
    # compatible with translated text banks, but not modified event scripts.
    require(
        all(
            hashlib.sha256(m[slice(*sc[i])]).hexdigest() == h
            for i, h in GIFT_HASHES.items()
        ),
        "Scripts de regalos incompatibles con este randomizer",
    )
    require(
        all(
            u16(m, sc[i][0] + off) == s
            for _, s, refs, _, _ in GIFT_GROUPS
            for i, off in refs
        ),
        "Referencias de regalos incompatibles",
    )
    evolved_from = {t for z in base for t in targets(z)}
    giftpool = [
        s
        for s in base
        if s != 292 and 25 not in [ability(pe[s][0], k) for k in range(3)]
    ]
    for name, old, refs, forms, egg in GIFT_GROUPS:
        candidates = [
            s for s in giftpool if s != old and (not egg or s not in evolved_from)
        ]
        new = rg.choice(candidates)
        f = 0
        direct = all(
            u16(m, sc[i][0] + off - 4) in (0x10C, 0x10E, 0x10F) for i, off in refs
        )
        if form_pool and direct:
            rf = rng("gift_form:" + name)
            choices = [(z, ff) for z, ff in form_pool if z in candidates]
            if choices and rf.randrange(len(candidates) + len(choices)) < len(choices):
                new, f = rf.choice(choices)
        for i, off in refs:
            put(sc[i][0] + off, new)
            if direct:
                put(sc[i][0] + off + 2, f)
        for i, off in forms:
            put(sc[i][0] + off, f)
        done += 1
        fossils += name.startswith("Fósil:")
        eggs += egg
        log.append(
            f"Regalo {name}: {NAMES[old]} -> {form_name(new,f)} ({len(refs)} referencias)"
        )
    log.append(
        f"Regalos: {done-fossils-eggs} ordinarios; {eggs} huevos; {fossils} fósiles; diálogos originales salvo referencias dinámicas. Zorua de N conservado; Kubfu y Pikachu se tratan en opciones especiales independientes."
    )


def randomize_extra_events(ability, base, form_pool, log, m, options, pe, put, rng):
    sc = narc(m, *profile.EVENT_SCRIPTS)
    safe = [
        s
        for s in base
        if s not in (292, 643, 644, 646)
        and 25 not in [ability(pe[s][0], k) for k in range(3)]
    ]

    # Validate each exact original script to prevent edits at guessed offsets.
    def validate(sid):
        a, b = sc[sid]
        require(
            hashlib.sha256(m[a:b]).hexdigest() == NEW_EVENT_HASHES[sid],
            f"Script {sid} no coincide con la versión compatible de Boundless",
        )

    def change_refs(sid, old, refs, new):
        validate(sid)
        a, b = sc[sid]
        for off in refs:
            require(u16(m, a + off) == old, "Referencia de especie incompatible")
            put(a + off, new)

    def event_choice(old, tag, allow_form=False):
        pool = [(s, 0) for s in safe if s != old]
        if allow_form:
            pool += [(s, f) for s, f in form_pool if s in safe and s != old]
        return rng(tag).choice(pool)

    ubmap = {}
    if "warp" in options:
        a, b = narc(m, *profile.WARP_RIDE_DATA)[479]
        require(
            b - a == 219060 and m[a : a + 4] == b"WWRP",
            "Recurso Warp Ride incompatible",
        )
        for offset, rows in ((53888, WARP_ORIGINAL), (10004, UB_ORIGINAL)):
            expected = b"".join(struct.pack("<3H", *row) for row in rows)
            require(
                m[a + offset : a + offset + len(expected)] == expected,
                "Tabla Warp Ride original no coincide",
            )
        # The first 110 rows share map flags; same flag/species uses same result.
        # Ultra Beast pool flags and event variables remain byte-identical.
        rw = rng("warp")
        wm = {}
        for j, (s, flag, aux) in enumerate(WARP_ORIGINAL):
            key = (s, flag)
            if key not in wm:
                wm[key] = rw.choice([z for z in safe if z != s])
            new = wm[key]
            put(a + 53888 + j * 6, new)
            grade = (
                "1" if j < 40 else "2" if j < 80 else "3" if j < 101 else "4 posterior"
            )
            log.append(
                f"Warp Ride grado {grade}, hueco {j+1}: {NAMES[s]} -> {NAMES[new]}"
            )
        chosen = rw.sample(
            [s for s in safe if s not in {x[0] for x in UB_ORIGINAL}], len(UB_ORIGINAL)
        )
        for j, ((s, flag, var), new) in enumerate(zip(UB_ORIGINAL, chosen)):
            ubmap[s] = new
            put(a + 10004 + j * 6, new)
            log.append(
                f"Warp Ride grado 4 inicial, hueco {j+1}: {NAMES[s]} -> {NAMES[new]} (flag y variable originales)"
            )
        log.append(
            "Warp Ride: 110 huecos ordinarios + 10 de ultraentes; flags/variables y demás bytes de tabla intactos; validar en juego."
        )
    if "events_new" in options or "warp" in options:
        groups = {}
        count = 0
        # Some original references to ultra beasts are direct battle commands; use same assignment as Warp table.
        # Other events use original variables, levels, flags and map models.
        for sid, p, s, lv, refs, formrefs, key in NEW_EVENTS:
            if s not in ubmap and "events_new" not in options:
                continue
            a, b = sc[sid]
            op = u16(m, a + p)
            if key not in groups:
                groups[key] = (
                    (ubmap[s], 0)
                    if s in ubmap
                    else event_choice(s, "event:" + str(key), op == 0x297)
                )
            new, f = groups[key]
            change_refs(sid, s, refs, new)
            for off in formrefs:
                put(a + off, f if op == 0x297 and off == p + 6 else 0)
            count += 1
            log.append(
                f"Estático nuevo script {sid}:{p} Nv{lv}: {NAMES[s]} -> {form_name(new,f)}"
            )
        if "events_new" in options:
            for sid, s, refs in DYNAMIC_EVENTS:
                new, _ = event_choice(s, "dynamic:" + str(s))
                change_refs(sid, s, refs, new)
                count += 1
                log.append(
                    f"Estático nuevo script {sid} Nv80: {NAMES[s]} -> {NAMES[new]}"
                )
            # Tornadus/Thundurus are required in party for Landorus. Preserve this requirement,
            # substituting the actual new species. Also update Landorus presence check itself.
            for sid, off, old in [(752, 1323, 641), (752, 1329, 642), (752, 78, 645)]:
                selected = [v[0] for k, v in groups.items() if k[1] == old]
                if selected:
                    change_refs(sid, old, [off], selected[0])
        log.append(
            f"Estáticos nuevos: {count} comandos directos/ramas dinámicas; Reshiram/Zekrom/Kyurem y otros no verificados intactos."
        )
    if "secrets" in options:
        for sid, p, s, lv, refs, formrefs in SECRET_EVENTS:
            a, b = sc[sid]
            op = u16(m, a + p)
            new, f = event_choice(s, "secret:" + str(sid), op == 0x297)
            change_refs(sid, s, refs, new)
            for off in formrefs:
                put(a + off, f if op == 0x297 and off == p + 6 else 0)
            log.append(
                f"Secreto shiny script {sid} Nv{lv}: {NAMES[s]} -> {form_name(new,f)} (instrucciones shiny intactas)"
            )
        # Haxorus is handled by the old static option, existing shiny bit unchanged.
    if options & {"secrets", "gifts_special"}:
        for name, s, refs in SPECIAL_GIFTS:
            pikachu = name.startswith("Pikachu")
            if (pikachu and "secrets" not in options) or (
                not pikachu and "gifts_special" not in options
            ):
                continue
            new, f = event_choice(s, "special_gift:" + name, True)
            for sid, off in refs:
                change_refs(sid, s, [off], new)
                put(sc[sid][0] + off + 2, f)
            log.append(
                f"Regalo especial {name}: {NAMES[s]} -> {form_name(new,f)} (forma y especie; flags originales)"
            )
        log.append(
            "Regalos especiales: Zorua de N y eventos no identificados conservados; posibles diálogos originales."
        )
