"""Randomlocke options and their required internal patches."""

from collections.abc import Iterable

from .errors import require

VERSION = "1.0"
DEFAULT_STAB_PERCENT = 50
FEATURE_OPTIONS = {
    "starters": "Random starters with three starting moves",
    "wild": "Random wild encounters by zone and similar BST",
    "catch_all": "Catch 'Em All coverage",
    "gifts": "Random gifts and fossils with similar BST",
    "statics": "Random static encounters with similar BST",
    "events_new": "Random event encounters with similar BST",
    "field": "Random ground and hidden items",
    "shops": "Random secondary shop stock and balanced prices",
    "moves": "Random progressive level-up moves",
    "abilities": "Random abilities per Pokémon",
    "tms": "Random TM moves",
    "compat": "Random TM compatibility",
    "trainers": "Random trainers with similar BST and Mega Stones only",
}
SPECIES_OPTIONS = {
    "include_legendary": "Include Legendary Pokémon",
    "include_mythical": "Include Mythical Pokémon",
    "include_ultra_beasts": "Include Ultra Beasts",
    "include_paradox": "Include Paradox Pokémon",
}
OPTIONS = FEATURE_OPTIONS | SPECIES_OPTIONS
DEFAULT = frozenset({"wild"})
CODE_PATCH_OPTIONS = frozenset({"starters", "tms"})

# These subpatches are part of the corresponding feature in the interface.
_REQUIRED_PATCHES = {
    "starters": {"starters_new"},
    "gifts": {"gifts_special"},
    "statics": {"statics_extended"},
    "events_new": {"warp", "secrets"},
    "shops": {"shopban", "prices"},
    "tms": {"tms_extended"},
    "trainers": {"megas"},
}


def normalize_options(options: Iterable[str] | None) -> set[str]:
    selected = set(DEFAULT if options is None else options)
    require(selected <= OPTIONS.keys(), "Unknown randomizer option.")
    require(
        "catch_all" not in selected
        or selected & {"wild", "gifts", "statics", "events_new"},
        "Catch 'Em All requires wild encounters, gifts, statics, or events.",
    )
    return selected


def expand_options(options: set[str]) -> set[str]:
    return options.union(*(_REQUIRED_PATCHES.get(option, set()) for option in options))


def validate_stab_percent(value: int) -> int:
    require(
        type(value) is int and 0 <= value <= 100,
        "STAB must be an integer from 0 to 100.",
    )
    return value
