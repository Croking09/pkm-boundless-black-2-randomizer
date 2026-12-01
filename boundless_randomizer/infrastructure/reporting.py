"""Detailed and spoiler-free generation reports."""

import hashlib
from pathlib import Path
from .graphics import read_text_bank
from .profile import ITEM_NAMES
import json
import mmap
import re
import struct
from boundless_randomizer.infrastructure import profile
from boundless_randomizer.core.errors import require
from boundless_randomizer.core.config import DEFAULT, OPTIONS, VERSION
from boundless_randomizer.infrastructure.nds import (
    narc,
    overlay_decode_with_origins,
    overlay_info,
    u16,
    u32,
)
from boundless_randomizer.infrastructure.profile import (
    DYNAMIC_EVENTS,
    EXTRA_STATIC_REFS,
    FORM_LABELS,
    GIFT_GROUPS,
    NAMES,
    NEW_EVENTS,
    PAIRS,
    SECRET_EVENTS,
    SPECIAL_GIFTS,
    STATIC_REFS,
    UB_ORIGINAL,
    WARP_ORIGINAL,
    allowed_forms,
    extended_compatibility,
    machine_extension,
)
from boundless_randomizer.infrastructure.graphics import text_slot


def file_sha256(path):
    with open(path, "rb") as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
        return h.hexdigest()


def program_sha256():
    """Fingerprint the installed Python modules in stable path order."""
    package = Path(__file__).resolve().parents[1]
    digest = hashlib.sha256()
    for path in sorted(package.rglob("*.py")):
        name = path.relative_to(package).as_posix().encode("utf-8")
        digest.update(len(name).to_bytes(4, "big"))
        digest.update(name)
        digest.update(bytes.fromhex(file_sha256(path)))
    return digest.hexdigest()


def verification(source, output, options):
    opts = sorted(DEFAULT if options is None else options)
    source_hash = file_sha256(source)
    output_hash = file_sha256(output)
    code_hash = program_sha256()
    payload = {
        "version": VERSION,
        "program_sha256": code_hash,
        "source_sha256": source_hash,
        "options": opts,
    }
    config_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return [
        "Boundless Randomizer " + VERSION + " - VERIFICACIÓN SIN SPOILERS",
        "Código de configuración (SHA-256): " + config_hash,
        "SHA-256 del programa: " + code_hash,
        "SHA-256 de ROM original: " + source_hash,
        "SHA-256 de ROM generada: " + output_hash,
        "Opciones: " + ", ".join(opts),
        "El código de configuración no incluye la semilla. Comparar entre participantes; cada ROM tiene su propia huella.",
        "Huella de integridad y configuración; no prueba antifraude.",
    ]


def detailed_log(source, output, seed, options, summary):
    """Read back the saved ROM. This routine never writes to either ROM or uses RNG."""
    options = set(DEFAULT if options is None else options)
    with (
        open(output, "rb") as f,
        mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m,
        open(source, "rb") as g,
        mmap.mmap(g.fileno(), 0, access=mmap.ACCESS_READ) as original,
    ):
        arc = narc(m, *profile.MESSAGE_TEXT)
        pn, items, abilities, moves, types, classes, trainernames, maps = (
            read_text_bank(m, arc, i) for i in (90, 64, 374, 403, 398, 383, 382, 109)
        )

        def label(names, i, kind, fallback=None):
            if (
                0 <= i < len(names)
                and names[i]
                and names[i] not in ("???", "-----", "--", "-")
            ):
                return names[i]
            return (fallback or {}).get(i, f"{kind} ID {i}")

        def item(i):
            return label(items, i, "Objeto", ITEM_NAMES) if i else "—"

        def move(i):
            return label(moves, i, "Ataque") if i else "—"

        def ability(i):
            return label(abilities, i, "Habilidad") if i else "—"

        pe = narc(m, *profile.PERSONAL_DATA)
        le = narc(m, *profile.LEVEL_UP_LEARNSETS)
        ev = narc(m, *profile.EVOLUTIONS)
        md = narc(m, *profile.MOVE_DATA)
        base = sorted(NAMES)
        # Resolve form records from the personal data table. Numeric form retained for transparency.
        forms = {}
        for s in base:
            a, b = pe[s]
            first = u16(m, a + 28)
            count = m[a + 32]
            if first and count > 1:
                for form in range(1, count):
                    record = first + form - 1
                    if 0 < record < len(pe) and pe[record][1] - pe[record][0] == 76:
                        forms.setdefault(record, []).append((s, form))

        def species(s, form=0):
            if s in NAMES:
                name = label(pn, s, "Pokémon", NAMES)
                return name + (
                    f' [{FORM_LABELS.get((s,form),"forma "+str(form))}]' if form else ""
                )
            if s in forms:
                return " / ".join(species(x, y) for x, y in forms[s])
            return f"Pokémon ID {s}"

        def stats(a):
            h, at, de, sp, sa, sd = m[a : a + 6]
            return (h, at, de, sa, sd, sp)

        def ab(a, k):
            return m[a + 24 + k] | ((u16(m, a + 12 + k * 2) >> 14) << 8)

        extra_records = (
            set(allowed_forms(m, pe, le).values())
            if options & {"forms", "forms_extended"}
            else set()
        )
        records = [
            s
            for s, (a, b) in enumerate(pe)
            if s > 0
            and b - a == 76
            and all(m[a : a + 6])
            and ab(a, 0) > 0
            and le[s][1] - le[s][0] > 4
            and (s in NAMES or s >= 1086 or s in extra_records)
        ]
        # Read actual machine tables in the final ARM9, including unmodified machines.
        aa, _, rr, nn = struct.unpack_from("<4I", m, 0x20)
        arm = m[aa : aa + nn]
        extra = u32(arm, nn - 4)
        dec, _ = overlay_decode_with_origins(arm, nn + extra)
        hm = (15, 19, 57, 70, 127, 291)
        sig = bytes.fromhex("87038803")
        poss = []
        p = -1
        while (p := dec.find(sig, p + 1)) >= 0:
            q = p + 4
            if q + 202 <= len(dec) and struct.unpack_from("<6H", dec, q + 184) == hm:
                poss.append(q)
        require(len(poss) == 1, "Registro: tabla MT/MO no localizada")
        tm = list(struct.unpack_from("<101H", dec, poss[0]))
        tn = [
            f"MT{i+1:02}" if i < 92 else f"MO{i-91:02}" if i < 98 else f"MT{i-5:02}"
            for i in range(101)
        ]
        td = overlay_info(m, 36)[5]
        tp = 0x51538
        tut = [u32(td, tp + 12 * i) for i in range(60)]
        # Improve the old audit lines without removing their counts or warnings.
        readable = []
        for line in summary:
            line = re.sub(
                r"ataque (\d+) -> (\d+)",
                lambda x: move(int(x[1])) + " -> " + move(int(x[2])),
                line,
            )
            line = re.sub(
                r"; objeto (\d+) conservado",
                lambda x: "; objeto " + item(int(x[1])) + " conservado",
                line,
            )
            if line.startswith("Habilidad paradoja "):
                line = re.sub(
                    r"\[(\d+(?:, \d+)*)\]",
                    lambda x: "["
                    + ", ".join(ability(int(z)) for z in x[1].split(", "))
                    + "]",
                    line,
                )
            readable.append(line)
        lines = [
            f"Boundless Randomizer {VERSION} — REGISTRO COMPLETO",
            f"ROM original: {Path(source).name}",
            f"ROM generada: {Path(output).name}",
            f"Semilla: {seed}",
            "AVISO: contiene spoilers de la partida.",
            "",
            "-- Configuración --",
        ]
        lines += [
            f'[{"X" if k in options else " "}] {title}' for k, title in OPTIONS.items()
        ]
        lines += [
            "",
            "-- Índice --",
            "Resumen de cambios | Estadísticas y habilidades | Iniciales | Ataques por nivel | MT y MO | Compatibilidad | Tutores | Entrenadores | Estáticos y grutas | Regalos, huevos y fósiles | Salvajes | Intercambios | Objetos | Tiendas | Recogida",
            "",
            "-- Resumen de cambios y protecciones --",
        ] + readable

        def section(name):
            lines.extend(["", "-- " + name + " --"])

        section("Pokémon: estadísticas, tipos, habilidades y objetos equipados")
        lines.append(
            "ID interno | Pokémon | Tipo | PS | ATQ | DEF | AT.ESP | DEF.ESP | VEL | Habilidad 1 | Habilidad 2 | Habilidad oculta | Objetos (común / raro / hierba oscura)"
        )
        for s in records:
            a, b = pe[s]
            ty = "/".join(
                dict.fromkeys(label(types, x, "Tipo") for x in m[a + 6 : a + 8])
            )
            st = " | ".join(str(x) for x in stats(a))
            abils = " | ".join(ability(ab(a, k)) for k in range(3))
            its = " / ".join(item(u16(m, a + 12 + k * 2) & 0x3FFF) for k in range(3))
            lines.append(f"{s:4} | {species(s):25} | {ty:20} | {st} | {abils} | {its}")
        section("Iniciales")
        starters = [x for x in readable if re.match(r"Inicial [123]:", x)]
        lines.extend(starters or ["Sin modificación de iniciales en esta generación."])
        section("Ataques aprendidos por nivel y evoluciones")
        for s in records:
            a, b = le[s]
            x, y = ev[s]
            targets = (
                [
                    species(u16(m, p + 4) & 2047, u16(m, p + 4) >> 11)
                    for p in range(x, y, 6)
                    if u16(m, p) and u16(m, p + 4)
                ]
                if y - x == 42
                else []
            )
            lines.append(
                f"\n{s:04} {species(s)}"
                + (" -> " + ", ".join(targets) if targets else "")
            )
            for p in range(a, b - 4, 4):
                q, l = struct.unpack_from("<HH", m, p)
                if q:
                    lines.append(
                        f'  {"Evolución" if l==0 else f"Nivel {l:3}"}: {move(q)}'
                    )
        section("Contenido MT / MO")
        for n, q in zip(tn, tm):
            lines.append(f"{n} {move(q)}")
        extpos = machine_extension(dec)
        extra_tm = [u16(dec, extpos + i * 6 + 2) for i in range(24)]
        for i, q in enumerate(extra_tm):
            lines.append(f"MT{96+i} {move(q)}")
        lines.append(f"MO07 {move(u16(dec,extpos+144+2))}")
        ea, stride = extended_compatibility(m)
        section("Compatibilidad MT / MO (solo permisos positivos)")
        for s in records:
            a, b = pe[s]
            permissions = [
                f"{n} {move(q)}"
                for i, (n, q) in enumerate(zip(tn, tm))
                if m[a + 40 + i // 8] & (1 << (i % 8))
            ]
            permissions += [
                f"MT{96+i} {move(q)}"
                for i, q in enumerate(extra_tm)
                if m[ea + i * stride + s // 8] & (1 << (s % 8))
            ]
            if m[ea + 153 * stride + s // 8] & (1 << (s % 8)):
                permissions.append(f"MO07 {move(431)}")
            lines.append(f"{s:04} {species(s)}: " + ", ".join(permissions))
        section("Tutores de movimientos")
        for i, q in enumerate(tut):
            cost, slot = struct.unpack_from("<II", td, tp + i * 12 + 4)
            lines.append(
                f"Tutor {i+1:02}: {move(q)} | coste {cost} fragmentos | posición original {slot}"
            )
        section("Compatibilidad de tutores (solo permisos positivos)")
        tutorflags = [
            (start + i, 60 + 4 * group + i // 8, 1 << (i % 8))
            for group, (start, count) in enumerate(
                ((13, 15), (43, 17), (0, 13), (28, 15))
            )
            for i in range(count)
        ]
        for s in records:
            a, b = pe[s]
            lines.append(
                f"{s:04} {species(s)}: "
                + ", ".join(
                    f"{i+1:02} {move(tut[i])}"
                    for i, pos, mask in tutorflags
                    if m[a + pos] & mask
                )
            )
        section("Equipos de entrenadores")
        meta = narc(m, *profile.TRAINER_METADATA)
        teams = narc(m, *profile.TRAINER_TEAMS)
        mega_ids = {x[2] for x in PAIRS}
        for tid in range(1, len(meta)):
            a, b = meta[tid]
            c, d = teams[tid]
            flags = m[a]
            n = m[a + 3]
            stride = 8 + (8 if flags & 1 else 0) + (2 if flags & 2 else 0)
            if not n:
                continue
            name = label(trainernames, tid, "Entrenador")
            cls = label(classes, m[a + 1], "Clase")
            lines.append(f"\n#{tid} {cls} {name}")
            if flags not in (0, 1, 2, 3) or not 1 <= n <= 6 or d - c != n * stride:
                lines.append("  Formato no verificado; equipo no interpretado.")
                continue
            for j in range(n):
                p = c + j * stride
                lv, s, form = struct.unpack_from("<HHH", m, p + 2)
                it = u16(m, p + 8) if flags & 2 else 0
                lines.append(
                    f"  {j+1}. {species(s,form)} Nv. {lv}"
                    + (f" @ {item(it)}" if it else "")
                    + (" [MEGA]" if it in mega_ids else "")
                )
                if flags & 1:
                    qs = struct.unpack_from("<4H", m, p + 8 + (2 if flags & 2 else 0))
                    lines.append("     Ataques: " + ", ".join(move(q) for q in qs if q))
                else:
                    lines.append(
                        "     Ataques: calculados por el motor al nivel del Pokémon (no hay lista fija en el equipo)."
                    )
        section("Estáticos y regalos (grupos verificados)")
        sc = narc(m, *profile.EVENT_SCRIPTS)
        for old, refs in {**STATIC_REFS, **EXTRA_STATIC_REFS}.items():
            if old in (133, 440, 129):
                continue
            i, off = refs[0]
            new = u16(m, sc[i][0] + off)
            lines.append(
                f"{species(old)} -> {species(new)}"
                + (" (conservado)" if old == new else "")
            )
        section("Estáticos adicionales y secretos (scripts verificados)")
        for sid, p, s, lv, refs, fr, key in NEW_EVENTS:
            a, b = sc[sid]
            new = u16(m, a + p + 2)
            f = u16(m, a + p + 6) if u16(m, a + p) == 0x297 else 0
            lines.append(f"Script {sid}:{p} Nv{lv}: {species(s)} -> {species(new,f)}")
        for sid, s, refs in DYNAMIC_EVENTS:
            new = u16(m, sc[sid][0] + refs[0])
            lines.append(f"Script {sid}: {species(s)} -> {species(new)}")
        for sid, p, s, lv, refs, fr in SECRET_EVENTS:
            a, b = sc[sid]
            new = u16(m, a + p + 2)
            f = u16(m, a + p + 6) if u16(m, a + p) == 0x297 else 0
            lines.append(
                f"Shiny secreto script {sid} Nv{lv}: {species(s)} -> {species(new,f)}"
            )
        lines.append(
            "Otros estáticos y fusiones de Kyurem: no interpretados aquí; se mantienen las protecciones del randomizador."
        )
        section("Warp Ride (tabla de encuentros ampliada)")
        a, b = narc(m, *profile.WARP_RIDE_DATA)[479]
        for offset, rows, grade in [
            (53888, WARP_ORIGINAL, "ordinario"),
            (10004, UB_ORIGINAL, "4 inicial"),
        ]:
            for j, (s, flag, aux) in enumerate(rows):
                new = u16(m, a + offset + j * 6)
                lines.append(
                    f"Warp Ride {grade} #{j+1}: {species(s)} -> {species(new)} | flag {flag:04X}"
                )
        section("Regalos, huevos y fósiles (grupos verificados)")
        for name, old, refs, forms, egg in GIFT_GROUPS:
            i, off = refs[0]
            new = u16(m, sc[i][0] + off)
            lines.append(
                f"{name}: {species(old)} -> {species(new,u16(m,sc[i][0]+off+2) if u16(m,sc[i][0]+off-4) in (0x10c,0x10e,0x10f) else 0)}"
                + (" (conservado)" if old == new else "")
            )
        for name, s, refs in SPECIAL_GIFTS:
            sid, off = refs[0]
            a, b = sc[sid]
            new = u16(m, a + off)
            f = u16(m, a + off + 2)
            lines.append(f"{name}: {species(s)} -> {species(new,f)}")
        lines.append(
            "Zorua de N y otros premios no verificados: conservados. Los diálogos fijos pueden mencionar al Pokémon original."
        )
        section("Grutas ocultas")
        for i, (a, b) in enumerate(narc(m, *profile.HIDDEN_GROTTOES)):
            if b - a != 220:
                continue
            lines.append(f"Gruta #{i} (dos tablas de versión)")
            for version in range(2):
                for rarity in range(3):
                    p = a + version * 78 + rarity * 26
                    lines.append(
                        f"  Tabla {version+1}, rareza {rarity+1}: "
                        + ", ".join(
                            f"{species(u16(m,p+j*2),m[p+20+j])} Nv. {m[p+12+j]}–{m[p+8+j]}"
                            for j in range(4)
                        )
                    )
        section("Pokémon salvajes por zona")
        # Map header format verified in Boundless: 48 bytes, encounter index +20, map name index +26.
        from collections import defaultdict

        names = defaultdict(set)
        x, y = narc(m, *profile.MAP_HEADERS)[0]
        if (y - x) % 48 == 0:
            for p in range(x, y, 48):
                idx = m[p + 20]
                name = label(maps, m[p + 26], "Mapa")
                if idx < profile.WILD_ENCOUNTERS.record_count:
                    names[idx].add(name)
        groups = (
            "Hierba normal / cueva",
            "Hierba oscura",
            "Hierba agitada",
            "Surf",
            "Surf con remolino",
            "Pesca",
            "Pesca con remolino",
        )
        seasons = ("Primavera", "Verano", "Otoño", "Invierno")
        for i, (a, b) in enumerate(narc(m, *profile.WILD_ENCOUNTERS)):
            if b - a not in (232, 928):
                continue
            unique = b - a == 232 or all(
                m[a : a + 232] == m[p : p + 232] for p in range(a + 232, b, 232)
            )
            for k, z in enumerate(range(a, a + 232 if unique else b, 232)):
                p = z + 8
                for j, n in enumerate((12, 12, 12, 5, 5, 5, 5)):
                    if m[z + j]:
                        lines.append(
                            f"\nZona #{i} — "
                            + (
                                " / ".join(sorted(names[i]))
                                or "nombre de mapa no verificado"
                            )
                            + f' — {groups[j]} — {"Todas las estaciones" if unique else seasons[k]} (tasa={m[z+j]})'
                        )
                        for slot in range(n):
                            q = p + slot * 4
                            v = u16(m, q)
                            s = v & 2047
                            form = v >> 11
                            lines.append(
                                f"  {slot+1:2}. {species(s,form):25} Nv. {m[q+2]}–{m[q+3]}"
                            )
                    p += n * 4
        section("Intercambios NPC")
        tr = narc(m, *profile.NPC_TRADES)
        tro = narc(original, *profile.NPC_TRADES)
        for i, ((a, b), (x, y)) in enumerate(zip(tr, tro)):
            s = u32(m, a + 4)
            req = u32(m, a + 0x5C)
            old = u32(original, x + 4)
            if s not in NAMES:
                continue
            free = i < 24 or (
                "trades" in options
                and i in (24, 26, 27, 28, 31, 32, 33, 34)
                and old != s
            )
            lines.append(
                f"#{i}: Entregas "
                + ("cualquier Pokémon" if free else species(req))
                + f" | Recibes {species(s,u32(m,a+8))} (original: {species(old,u32(original,x+8))})"
            )
        section("Objetos del suelo y ocultos")
        sc0 = narc(original, *profile.EVENT_SCRIPTS)
        for idx, command, var, expected in [
            (1240, 0x28, 0x800C, 400),
            (1241, 0x2A, 0x8000, 213),
        ]:
            a, b = sc[idx]
            x, y = sc0[idx]
            o = a
            slot = 0
            while (
                o + 4 <= b and u16(m, o) != 0xFD13 and (idx != 1241 or o < a + 213 * 4)
            ):
                p = o + 4 + struct.unpack_from("<i", m, o)[0]
                o += 4
                if not a <= p <= b - 8:
                    break
                if u16(m, p + 2) == command and u16(m, p + 4) == var:
                    slot += 1
                    v = u16(m, p + 6)
                    old = u16(original, x + p - a + 6)
                    lines.append(
                        f"Script {idx}, hueco {slot}: {item(old)} -> {item(v)}"
                        + (" (conservado)" if old == v else "")
                    )
        section("Tiendas e inventario (ID interno de tienda)")
        it = narc(m, *profile.ITEM_DATA)
        sho = narc(m, *profile.SHOP_INVENTORIES)
        sh0 = narc(original, *profile.SHOP_INVENTORIES)
        for i, ((a, b), (x, y)) in enumerate(zip(sho, sh0)):
            lines.append(f"\nTienda #{i}")
            for p in range(a, b - 1, 2):
                v = u16(m, p)
                if v == 65535 or (i >= 82 and v == 0):
                    break
                if v <= 0 or v >= len(it):
                    lines.append("  Fin o metadatos no interpretados.")
                    break
                old = u16(original, x + p - a) if x + p - a + 2 <= y else v
                price = u16(m, it[v][0])
                lines.append(
                    f"  {item(v)}"
                    + (f" (antes: {item(old)})" if old != v else "")
                    + f" | precio base interno: {price}"
                )
        section("Recogida")
        changes = [x for x in readable if re.match(r"Recogida \d+:", x)]
        lines.extend(changes or ["Sin modificación de Recogida en esta generación."])
        section("Notas de lectura")
        lines.extend(
            [
                "Los nombres se leen de la ROM generada; los IDs desconocidos se conservan como referencia.",
                "Las formas de la lista positiva se etiquetan por su variante; las demás conservan su número interno.",
                "Los nombres de mapas pueden agrupar varias salas; tiendas y objetos de campo se identifican por sus IDs porque no se ha verificado la relación exacta con cada ubicación.",
                "Los ataques por huevo y los estáticos no verificados no se detallan. Los precios son valores internos, no necesariamente el precio final de compra.",
                "Este registro no cambia la randomización ni consume números aleatorios.",
            ]
        )
        return lines


def write_reports(source, output, seed, options, summary, spoilers):
    check_lines = verification(source, output, options)
    reports = {}
    if spoilers:
        try:
            full_log = detailed_log(source, output, seed, options, summary)
        except Exception as error:
            summary.insert(
                3,
                "AVISO: ROM verificada; no se pudo generar el registro detallado: "
                + str(error),
            )
            full_log = summary
        reports[".log.txt"] = full_log
    reports[".verificacion.txt"] = check_lines

    created = []
    try:
        for suffix, lines in reports.items():
            path = Path(str(output) + suffix)
            with path.open("x", encoding="utf-8") as file:
                created.append(path)
                file.write("\n".join(lines) + "\n")
    except BaseException:
        for path in created:
            path.unlink(missing_ok=True)
        raise
    return summary if spoilers else check_lines
