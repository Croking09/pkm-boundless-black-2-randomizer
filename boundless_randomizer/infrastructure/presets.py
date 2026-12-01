"""Read and write the versioned JSON preset format."""

from pathlib import Path
import json
from boundless_randomizer.core.errors import require
from boundless_randomizer.core.config import OPTIONS

PRESET_FORMAT = "BoundlessRandomizer/settings/1"


def save_preset(path, options, seed=""):
    Path(path).write_text(
        json.dumps(
            {"format": PRESET_FORMAT, "options": sorted(options), "seed": seed},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def load_preset(path):
    x = json.loads(Path(path).read_text(encoding="utf-8"))
    require(
        isinstance(x, dict) and x.get("format") == PRESET_FORMAT,
        "Preset incompatible (no es un .rnqs de ZX)",
    )
    require(
        isinstance(x.get("options"), list)
        and all(isinstance(k, str) for k in x["options"]),
        "Opciones inválidas",
    )
    opt = set(x["options"])
    require(opt <= set(OPTIONS), "Opciones desconocidas")
    require(isinstance(x.get("seed", ""), str), "Semilla inválida")
    return opt, x.get("seed", "")
