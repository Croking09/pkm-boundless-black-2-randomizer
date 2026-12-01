"""Read and patch the encounters data in Boundless Black 2."""

from boundless_randomizer.infrastructure import profile
from boundless_randomizer.core.encounters import SpeciesForm, choose_encounters
from boundless_randomizer.core.errors import require
from boundless_randomizer.infrastructure.nds import narc, u16


def randomize_wild(base, form_records, log, m, options, patch, put, rng, write):
    wild = narc(m, *profile.WILD_ENCOUNTERS)
    slots = []
    for a, b in wild:
        require(b - a in (232, 928), "Formato salvaje desconocido")
        for season in range(a, b, 232):
            p = season + 8
            for g, n in enumerate((12, 12, 12, 5, 5, 5, 5)):
                if m[season + g]:
                    for j in range(n):
                        q = p + 4 * j
                        if u16(m, q) & 2047 and 1 <= m[q + 2] <= m[q + 3] <= 103:
                            slots.append(q)
                p += n * 4
    candidates = [SpeciesForm(species) for species in base]
    if "forms" in options:
        candidates.extend(
            SpeciesForm(species, form)
            for species, form in sorted(form_records, key=lambda pair: pair[::-1])
        )

    seasonal = 0
    random = rng("wild")
    if "seasons" in options:
        active_slots = set(slots)
        for start, end in wild:
            spring_slots = [
                p for p in range(start + 8, start + 232, 4) if p in active_slots
            ]
            for offset, choice in zip(
                spring_slots, choose_encounters(len(spring_slots), candidates, random)
            ):
                put(offset, choice.species | (choice.form << 11))
            if end - start == 928:
                spring = bytes(patch.get(i, m[i]) for i in range(start, start + 232))
                for season in range(start + 232, end, 232):
                    write(season, spring)
                    seasonal += 1
    else:
        for offset, choice in zip(
            slots, choose_encounters(len(slots), candidates, random)
        ):
            put(offset, choice.species | (choice.form << 11))
    log.append(f"Estaciones copiadas de primavera: {seasonal}")
    log.append(f"Salvajes: {len(slots)}; combinaciones: {len(candidates)}")
