"""Read and patch the items data in Boundless Black 2."""

import struct
from ..graphics import item_labels
from boundless_randomizer.infrastructure import profile
from boundless_randomizer.core.errors import require
from boundless_randomizer.core.items import (
    BERRY_ITEMS,
    DATA_CARDS,
    MAIL_ITEMS,
    SAFE_ORDINARY,
    balanced_price,
)
from boundless_randomizer.infrastructure.nds import narc, u16, u32


def randomize_shops(log, m, options, put, rng):
    labels = item_labels(m)
    shops = narc(m, *profile.SHOP_INVENTORIES)
    it = narc(m, *profile.ITEM_DATA)
    r = rng("shops")
    count = 0
    sold = set()
    mail_count = 0
    allowed = SAFE_ORDINARY - BERRY_ITEMS
    safe = [
        i
        for i in sorted(allowed)
        if i < len(it)
        and u16(m, it[i][0]) > 0
        and labels.get(i, "???") not in ("???", "None")
    ]
    replaceable = set(safe)
    regular = set(range(6, 32)) - {7, 10, 12, 17, 24}
    if "shopban" in options:
        ordinary = {u16(m, p) for a, b in shops[:6] for p in range(a, b, 2)}
        safe = [i for i in safe if i not in ordinary]
        log.append(
            f"Tiendas: {len(ordinary)} IDs de tiendas principales excluidos de resultados nuevos"
        )
    # Expanded shops have a 0xffff terminator and may contain prices after it.
    # Only remove actual letter items, never touch price metadata or progression cards.
    for i in sorted(regular | set(range(82, 103))):
        a, b = shops[i]
        require((b - a) % 2 == 0, "Tienda incompatible")
        positions = []
        for p in range(a, b, 2):
            old = u16(m, p)
            if old == 65535:
                break
            if i >= 82 and old == 0:
                break
            positions.append(p)
        stock = {u16(m, p) for p in positions}
        for p in positions:
            old = u16(m, p)
            if old in MAIL_ITEMS or (i in regular and old in replaceable):
                price = u16(m, it[old][0])
                choices = [
                    v
                    for v in safe
                    if price / 2 <= u16(m, it[v][0]) <= price * 2 and v not in stock
                ]
                if not choices:
                    choices = [v for v in safe if v not in stock]
                if not choices:
                    continue
                new = r.choice(choices)
                put(p, new)
                sold.add(new)
                stock.add(new)
                count += 1
                mail_count += old in MAIL_ITEMS
    log.append(
        f"Tiendas: {count} objetos modificados; {mail_count} cartas sustituidas; ninguna baya como resultado aleatorio; bayas originales conservadas"
    )
    if "prices" in options:
        changed = 0
        for i in sorted(sold):
            a, b = it[i]
            old = u16(m, a)
            new = balanced_price(i, old)
            if new != old:
                put(a, new)
                changed += 1
        log.append(
            f"Precios: {changed} objetos ordinarios ajustados; efecto global en esos objetos"
        )


def randomize_field_items(log, m, put, rng) -> None:
    labels = item_labels(m)
    sc = narc(m, *profile.EVENT_SCRIPTS)
    it = narc(m, *profile.ITEM_DATA)
    r = rng("field")
    count = 0
    detected = 0
    # Explicitly avoid rare progression/key items, TMs, mega stones and custom IDs.
    extra = (
        {1, 43, 44, 134, 504, 576, 577, 1000}
        | set(range(86, 95))
        | set(range(99, 111))
        | set(range(116, 120))
        | set(range(492, 500))
        | set(range(537, 574))
        | set(range(580, 592))
        | set(range(639, 731))
        | set(range(731, 748))
        | set(range(749, 772))
        | set(range(781, 799))
        | {803}
        | set(range(806, 810))
        | set(range(811, 824))
        | set(range(850, 881))
    )

    allowed = (SAFE_ORDINARY | extra) - MAIL_ITEMS - DATA_CARDS

    safe = [
        i
        for i in sorted(allowed)
        if 0 < i < len(it)
        and it[i][1] - it[i][0] == 36
        and any(m[it[i][0] : it[i][1]])
        and labels.get(i, "???") not in ("???", "None", "")
    ]

    require(len(safe) > 1, "Pool de objetos insuficiente")

    log.append(
        f"Objetos del suelo disponibles: {len(safe)}"
        "; incluye megapiedras y objetos nuevos"
    )
    for index, command, var, expected in [
        (1240, 0x28, 0x800C, 400),
        (1241, 0x2A, 0x8000, 213),
    ]:
        a, b = sc[index]
        o = a
        slots = []
        while o + 4 <= b and u16(m, o) != 0xFD13 and (index != 1241 or o < a + 213 * 4):
            p = o + 4 + struct.unpack_from("<i", m, o)[0]
            o += 4
            require(a <= p <= b - 8, "Puntero de objeto fuera de script")
            if u16(m, p + 2) == command and u16(m, p + 4) == var:
                slots.append(p + 6)
        require(
            len(slots) == expected
            and (
                (index == 1240 and o + 2 <= b and u16(m, o) == 0xFD13)
                or (index == 1241 and o == a + 213 * 4 and a + 4 + u32(m, a) == o)
            ),
            "Tabla de objetos modificada o incompatible",
        )
        detected += len(slots)
        for p in sorted(set(slots)):
            old = u16(m, p)
            if old not in safe and old not in MAIL_ITEMS:
                continue
            choices = [v for v in safe if v != old]
            if choices:
                put(p, r.choice(choices))
                count += 1
    log.append(
        f"Objetos del suelo/ocultos: {count} modificados de {detected} detectados; objetos clave y MT intactos"
    )
