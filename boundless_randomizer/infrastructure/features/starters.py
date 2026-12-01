"""Read and patch the starters data in Boundless Black 2."""

import struct
from boundless_randomizer.infrastructure import profile
from boundless_randomizer.core.starters import ORIGINAL_STARTERS, choose_starters
from boundless_randomizer.core.errors import require
from boundless_randomizer.infrastructure.nds import lz11, narc
from boundless_randomizer.infrastructure.profile import NAMES
from boundless_randomizer.infrastructure.graphics import (
    dark_palette,
    starter_cry_patch,
    text_replace,
    text_slot,
    text_words,
)


def randomize_starters(
    ability, base, log, m, options, pe, put, rng, targets, write
) -> list[int]:
    sc = narc(m, *profile.EVENT_SCRIPTS)
    a, b = sc[854]
    script = m[a:b]
    sp = narc(m, *profile.POKEMON_SPRITES)
    gr = narc(m, *profile.STARTER_GRAPHICS)
    story = narc(m, *profile.STORY_TEXT)
    t0, t1 = story[169]
    names_arc = narc(m, *profile.MESSAGE_TEXT)
    na, nb = names_arc[90]

    def graphic(s):
        # Original base sprites 1-649; expanded block starts at 15065 (Froakie, ID 710).
        index = s * 20 if s <= 649 else 15065 + (s - 710) * 20
        c, d = sp[index]
        x, y = sp[index + 18]
        pal = m[x:y]
        if len(pal) != 72 or pal[:4] != b"RLCN":
            return None
        try:
            pic = lz11(m[c:d])
        except (ValueError, IndexError):
            return None
        if len(pic) != 4656 or pic[:4] != b"RGCN":
            return None
        return pic, pal[40:72]

    def supported(species):
        return species <= 649 or "starters_new" in options

    def abilities(species):
        return [ability(pe[species][0], slot) for slot in range(3)]

    def has_resources(species):
        return graphic(species) and len(
            text_words(m, names_arc, 90, species)
        ) + 4 <= min(len(text_slot(m, t0, t1, 37 - i)[1]) for i in range(3))

    chosen, candidate_count = choose_starters(
        base,
        targets,
        abilities,
        supported,
        has_resources,
        rng("starters"),
    )
    cry_start, cry_data, flags_pos, flags = starter_cry_patch(m, chosen)
    write(cry_start, cry_data)
    write(flags_pos, struct.pack("<I", flags))
    for i, (old, new) in enumerate(zip(ORIGINAL_STARTERS, chosen)):
        ob = struct.pack("<H", old)
        pattern = b"\x28\x00\x25\x80" + ob + b"\x57\x00\x01" + ob + b"\x57\x00\x02" + ob
        require(script.count(pattern) == 1, "Script iniciales no coincide")
        q = script.index(pattern)
        for off in (4, 9, 14):
            put(a + q + off, new)
        pic, pal = graphic(new)
        x, y = gr[12 + i]
        require(y - x == len(pic), "Gráfico incompatible")
        write(x, pic)
        x, y = gr[i * 2]
        require(y - x == 552 and m[x : x + 4] == b"RLCN", "Paleta incompatible")
        write(x + 40, pal)
        x, y = gr[i * 2 + 1]
        require(y - x == 552 and m[x : x + 4] == b"RLCN", "Paleta oscura incompatible")
        write(x + 40, dark_palette(pal))
        # Name from the current ROM, not from English constants; avoid hardcoding language.
        _, name_words, _ = text_slot(m, na, nb, new)
        name_words = name_words[: name_words.index(65535)]
        require(all(32 <= w < 0xD800 for w in name_words), "Nombre no compatible")
        p, data = text_replace(m, t0, t1, 37 - i, [0xF000, 0xBD02, 0] + name_words)
        write(p, data)
        log.append(f"Inicial {i+1}: {NAMES[new]} (ID {new})")
    log.append(
        f"Iniciales disponibles: {candidate_count} (Gen 1-9 si ampliación activa); entrega, sprite, paletas, texto y grito; no se adapta el rival al inicial."
    )
    return chosen
