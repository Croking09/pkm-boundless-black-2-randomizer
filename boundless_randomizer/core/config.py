"""Supported randomization options and their dependencies."""

from boundless_randomizer.core.errors import require

VERSION = "0.9.4 RC3"
OPTIONS = {
    "wild": "Random wild encounters (1,025 species)",
    "forms": "Regional and alternate wild forms",
    "forms_extended": "Alternate forms in teams, gifts, and trades",
    "events_new": "Additional static encounters (experimental)",
    "warp": "Warp Ride and Ultra Beasts (experimental)",
    "secrets": "Secret shinies and special Pikachu (experimental)",
    "gifts_special": "Special gifts: Kubfu and Eternal Flower Floette (experimental)",
    "moves": "Random level-up moves (40% strong attacks)",
    "four": "Four moves at level 1",
    "abilities": "Random abilities with two distinct standard slots",
    "trainers": "Random trainer teams, evolved from level 37",
    "megas": "Random Mega Pokémon with matching Mega Stones",
    "starters": "Starters with two evolutions (experimental)",
    "items": "Random wild held items",
    "shops": "Random special shops, excluding mail and berries",
    "field": "Random ground and hidden items",
    "compat": "Random TM compatibility and all seven HMs",
    "starters_new": "Include Gen 6–9 starters",
    "statics": "Verified statics and Hidden Grotto encounters",
    "gifts": "Verified gifts, Eggs, and fossils (experimental)",
    "trades": "NPC trades: random reward, accepts any Pokémon",
    "tms": "Random TM moves, keep HMs (experimental)",
    "tms_extended": "Same-type random moves for TMs 96–119",
    "tutors": "Random shard tutor moves",
    "tutorcompat": "Random tutor compatibility",
    "pickup": "Random Pickup items",
    "prices": "Rebalance special shop prices",
    "seasons": "Use the same wild encounters in every season",
    "sanity": "Match compatibility to level-up moves",
    "inherit": "Inherit TM and tutor compatibility on evolution",
    "fieldmoves": "Keep field moves in TMs and tutors",
    "shopban": "Exclude regular shop items from special shops",
    "trainers_extended": "Include original forms and expanded trainer items",
    "paradox": "Randomize protected Paradox abilities (experimental)",
    "statics_extended": "Regis, Regigigas, Latias, and Latios (experimental)",
}
DEFAULT = frozenset({"wild"})
CODE_PATCH_OPTIONS = frozenset(
    {"starters", "starters_new", "tms", "tms_extended", "tutors", "pickup"}
)


def normalize_options(options):
    options = set(DEFAULT if options is None else options)
    require(options <= set(OPTIONS), "Opción desconocida")
    require(
        "tms_extended" not in options or "tms" in options,
        "Activa MT originales para randomizar MT96-119",
    )
    require(
        "four" not in options or "moves" in options,
        "Activa ataques para cuatro iniciales",
    )
    require(
        "starters_new" not in options or "starters" in options,
        "Activa iniciales para incluir Gen 6-9",
    )
    require(
        "prices" not in options or "shops" in options,
        "Activa tiendas para equilibrar precios",
    )
    require(
        "trainers_extended" not in options or "trainers" in options,
        "Activa entrenadores para incluir huecos ampliados",
    )
    require(
        "paradox" not in options or "abilities" in options,
        "Activa habilidades para incluir paradojas",
    )
    require(
        "statics_extended" not in options or "statics" in options,
        "Activa estáticos para incluir encuentros especiales",
    )
    return options
