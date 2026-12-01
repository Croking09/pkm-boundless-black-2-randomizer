"""Read and patch the trades data in Boundless Black 2."""

import struct
from boundless_randomizer.infrastructure import profile
from boundless_randomizer.core.errors import require
from boundless_randomizer.infrastructure.nds import narc, u16, u32
from boundless_randomizer.infrastructure.profile import NAMES, form_name
from boundless_randomizer.infrastructure.graphics import (
    text_replace,
    text_slot,
    text_words,
)


def randomize_trades(base, bs, form_pool, log, m, rng, write):
    tr = narc(m, *profile.NPC_TRADES)
    story = narc(m, *profile.STORY_TEXT)
    names = narc(m, *profile.MESSAGE_TEXT)
    sc = narc(m, *profile.EVENT_SCRIPTS)
    r = rng("trades")
    done = 0
    free = 0
    pn = {s: text_words(m, names, 90, s) for s in base}
    # (script, dialogue bank, offer, success, rejection). 29/30 have follow-up battles;
    # keep their received Pokemon and species conditions until independently tested.
    banks = {
        24: (1040, 529, 2, 4, 5),
        26: (686, 555, 0, 2, 3),
        27: (934, 193, 0, 2, 3),
        28: (764, 594, 0, 2, 3),
        31: (1429, 746, 0, 1, 2),
        32: (1493, 778, 1, 2, 3),
        33: (1567, 815, 11, 12, 13),
        34: (1615, 839, 0, 1, 2),
    }
    for i, (a, b) in enumerate(tr):
        require(b - a == 108, "Intercambio incompatible")
        if i not in banks and not i < 24:
            continue
        given = u32(m, a + 4)
        req = u32(m, a + 0x5C)
        if given not in bs or req not in bs:
            continue
        cand = [
            s
            for s in base
            if s != given
            and len(pn[s]) <= len(pn[given])
            and all(32 <= x < 0xD800 for x in pn[s])
        ]
        if not cand:
            continue
        newgiven = r.choice(cand)
        tradeform = 0
        changes = []
        if form_pool:
            rf = rng("trade_form:" + str(i))
            choices = [(s, f) for s, f in form_pool if s in cand]
            if choices and rf.randrange(len(cand) + len(choices)) < len(choices):
                newgiven, tradeform = rf.choice(choices)
        if i in banks:
            sid, bank, offer, success, rejection = banks[i]
            x, y = story[bank]
            sa, sb = sc[sid]
            script = m[sa:sb]
            # The selection/cancellation guard precedes this species/sex validation.
            # Redirect only its rejection branch to the immediately following instruction.
            sig = (
                bytes.fromhex("b5012280")
                + struct.pack("<H", i)
                + bytes.fromhex("20800900228008000000110001001f00ff")
            )
            require(
                script.count(sig) == 1,
                "Validación de intercambio no localizada: " + str(i),
            )
            pos = script.index(sig) + len(sig)
            require(
                pos + 4 <= len(script)
                and 0 < struct.unpack_from("<i", script, pos)[0] < len(script) - pos,
                "Salto de intercambio no compatible",
            )
            # Short generic text fits fixed slots. Original English banks only; translated
            # text is preserved rather than silently replacing it in another language.
            orig_offer = text_words(m, story, bank, offer)
            english = any(
                k in "".join(chr(q) for q in orig_offer if 32 <= q < 0xD800).lower()
                for k in ("trade", "have", "looking")
            )
            if english:
                label = "".join(map(chr, pn[newgiven]))
                texts = {
                    offer: "Trade any Pokémon for my " + label + "?",
                    success: "Thanks for trading!",
                    rejection: "Choose a Pokémon.",
                }
                for j, txt in texts.items():
                    changes.append(text_replace(m, x, y, j, list(map(ord, txt))))
                # Update remaining references to received and requested species in this bank.
                for j in range(u16(m, x + 2)):
                    if j in texts:
                        continue
                    try:
                        w = text_words(m, story, bank, j)
                    except ValueError:
                        continue
                    res = []
                    k = 0
                    while k < len(w):
                        if w[k : k + len(pn[given])] == pn[given]:
                            res.extend(pn[newgiven])
                            k += len(pn[given])
                        elif w[k : k + len(pn[req])] == pn[req]:
                            res.extend(map(ord, "Pokémon"))
                            k += len(pn[req])
                        else:
                            res.append(w[k])
                            k += 1
                    if res != w:
                        _, old, _ = text_slot(m, x, y, j)
                        if len(res) < len(old):
                            changes.append(text_replace(m, x, y, j, res))
            else:
                log.append(
                    f"Intercambio {i}: diálogo traducido/no inglés preservado; puede mencionar la especie original"
                )
            write(sa + pos, b"\x00" * 4)
            free += 1
        write(a + 4, struct.pack("<II", newgiven, tradeform))
        for p, data in changes:
            write(p, data)
        log.append(
            f"Intercambio {i}: {NAMES[given]} -> {form_name(newgiven,tradeform)}; acepta cualquier especie (experimental)"
            if i in banks
            else f"Intercambio {i}: {NAMES[given]} -> {form_name(newgiven,tradeform)}; solicitud libre original"
        )
        done += 1
    log.append(
        f"Intercambios: {done}; {free} restricciones de especie/sexo anuladas; 0-23 libres originales; 25 exclusivo de otra versión y 29/30 con combates posteriores intactos"
    )
