"""Read and write Boundless randomlocke presets."""

import json
from pathlib import Path

from boundless_randomizer.core.config import (
    DEFAULT_STAB_PERCENT,
    OPTIONS,
    normalize_options,
    validate_stab_percent,
)
from boundless_randomizer.core.errors import require

PRESET_FORMAT = "BoundlessRandomizer/settings/2"
PREVIOUS_FORMAT = "BoundlessRandomizer/settings/1"
PREVIOUS_OPTIONS = {
    "forms",
    "forms_extended",
    "warp",
    "secrets",
    "gifts_special",
    "four",
    "megas",
    "items",
    "starters_new",
    "trades",
    "tms_extended",
    "tutors",
    "tutorcompat",
    "pickup",
    "prices",
    "seasons",
    "sanity",
    "inherit",
    "fieldmoves",
    "shopban",
    "trainers_extended",
    "paradox",
    "statics_extended",
    "wild_one_to_one",
    "field_shuffle",
    "family_abilities",
    "progressive_moves",
}


def save_preset(
    path: str | Path, options: set[str], seed: str, stab_percent: int
) -> None:
    Path(path).write_text(
        json.dumps(
            {
                "format": PRESET_FORMAT,
                "options": sorted(normalize_options(options)),
                "seed": seed,
                "stab_percent": validate_stab_percent(stab_percent),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def load_preset(path: str | Path) -> tuple[set[str], str, int]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    require(
        isinstance(data, dict)
        and data.get("format") in (PRESET_FORMAT, PREVIOUS_FORMAT),
        "Unsupported Boundless preset format.",
    )
    options = data.get("options")
    seed = data.get("seed", "")
    require(
        isinstance(options, list) and all(isinstance(key, str) for key in options),
        "Invalid preset options.",
    )
    require(isinstance(seed, str), "Invalid preset seed.")
    selected = set(options)
    if data["format"] == PREVIOUS_FORMAT:
        require(selected <= OPTIONS.keys() | PREVIOUS_OPTIONS, "Unknown preset option.")
        selected.intersection_update(OPTIONS)
    return (
        normalize_options(selected),
        seed,
        validate_stab_percent(data.get("stab_percent", DEFAULT_STAB_PERCENT)),
    )
