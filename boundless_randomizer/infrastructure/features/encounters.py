"""Read and replace wild slots in each Boundless encounter table."""

from random import Random

from boundless_randomizer.core.encounters import SpeciesSelector
from boundless_randomizer.core.errors import require
from boundless_randomizer.infrastructure import profile
from boundless_randomizer.infrastructure.nds import narc, u16


def randomize_wild(m, log, put, rng, selector: SpeciesSelector) -> None:
    wild = narc(m, *profile.WILD_ENCOUNTERS)
    count = 0
    for zone, (start, end) in enumerate(wild):
        require(end - start in (232, 928), "Unexpected wild encounter record size.")
        zone_rng: Random = rng(f"wild:{zone}")
        for season in range(start, end, 232):
            offset = season + 8
            for group, slots in enumerate((12, 12, 12, 5, 5, 5, 5)):
                if m[season + group]:
                    for index in range(slots):
                        slot = offset + 4 * index
                        species = u16(m, slot) & 2047
                        if species and 1 <= m[slot + 2] <= m[slot + 3] <= 103:
                            put(
                                slot,
                                selector.choose(species, selector.eligible, zone_rng),
                            )
                            count += 1
                offset += slots * 4
    log.append(f"Randomized {count} wild slots across {len(wild)} encounter tables.")
