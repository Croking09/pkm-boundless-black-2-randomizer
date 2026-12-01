"""Item selection and price rules."""

# Use useful ordinary objects only; avoid unique equipment tied to one species,
# blank/unused items, purely cosmetic berries/scarves, TMs, HMs, and mega stones.
ITEM_BAN = (
    {5, 16, 155, 225, 236, 274}
    | set(range(159, 169))
    | set(range(175, 184))
    | set(range(256, 265))
)
MAIL_ITEMS = set(range(137, 149))
DATA_CARDS = set(range(505, 532))
BERRY_ITEMS = set(range(149, 213))
SAFE_ORDINARY = (
    (
        set(range(2, 17))
        | set(range(17, 43))
        | set(range(45, 65))
        | set(range(72, 86))
        | set(range(149, 213))
        | set(range(213, 328))
    )
    - ITEM_BAN
    - MAIL_ITEMS
    - DATA_CARDS
)


def balanced_price(i: int, old: int) -> int:
    # Prices in the engine are in units of 10 Pokédollars.
    # Curated conservative tiers: prevent cheap powerful held items, keep common
    # healing items affordable, do not alter key items or stones for Mega Evolution.
    custom = {
        30: 40,
        31: 60,
        32: 70,
        33: 80,
        34: 40,
        35: 110,
        38: 300,
        39: 450,
        40: 1500,
        41: 1800,
        42: 45,
        50: 1000,
        53: 2490,
        54: 45,
        149: 20,
        150: 25,
        151: 10,
        152: 25,
        153: 25,
        154: 300,
        156: 20,
        157: 50,
        158: 50,
        213: 300,
        214: 100,
        215: 300,
        216: 600,
        217: 450,
        218: 100,
        219: 100,
        220: 1000,
        221: 500,
        222: 200,
        223: 1500,
        224: 100,
        226: 300,
        227: 300,
        228: 20,
        229: 20,
        230: 300,
        231: 1000,
        232: 500,
        233: 300,
        234: 1000,
        235: 300,
        252: 300,
        253: 600,
        254: 200,
        255: 300,
        265: 150,
        266: 200,
        267: 200,
        268: 600,
        269: 150,
        270: 1000,
        271: 100,
        272: 150,
        273: 150,
        275: 200,
        276: 150,
        277: 300,
        278: 100,
        279: 100,
        280: 150,
        281: 500,
        286: 150,
        287: 1000,
        288: 150,
        295: 50,
        296: 150,
        297: 1000,
    }
    if i in custom:
        return custom[i]
    if 169 <= i <= 174:
        return 50
    if 184 <= i <= 212:
        return 100
    if 237 <= i <= 251 or 298 <= i <= 313:
        return 200
    if 314 <= i <= 320:
        return 300
    if 321 <= i <= 327:
        return 300
    return min(
        (20, 50, 100, 150, 200, 300, 500, 1000), key=lambda tier: abs(tier - old)
    )
