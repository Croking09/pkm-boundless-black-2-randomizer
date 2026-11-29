import { archive, bst, order } from './boundless.mjs';

export function expandWildFamilies(rom, candidates, personal) {
  const species = new Set(candidates.map(value => value & 0x7ff));
  const learnsets = archive(rom, 176891904);
  const edges = [];
  const isPlayable = id => id > 0 && id <= 1085 && id !== 650 &&
    personal[id]?.length === 76 && learnsets[id]?.length > 4;
  for (const [id, record] of archive(rom, 175603200).entries()) {
    if (!isPlayable(id)) continue;
    for (let offset = 0; offset + 6 <= record.length; offset += 6) {
      const target = record.readUInt16LE(offset + 4) & 0x7ff;
      if (record.readUInt16LE(offset) && isPlayable(target)) edges.push([id, target]);
    }
  }
  let previousSize;
  do {
    previousSize = species.size;
    for (const [from, to] of edges) {
      if (!species.has(from) && !species.has(to)) continue;
      species.add(from);
      species.add(to);
    }
  } while (species.size !== previousSize);
  const observed = new Set(candidates.map(value => value & 0x7ff));
  return [...candidates, ...[...species].filter(id => !observed.has(id))];
}

export function distributeWild(rom, groups, candidates, personal, tolerance, seed) {
  const species = packed => packed & 0x7ff;
  const strengths = new Map(candidates.map(value => [value, bst(personal, value)]));
  const ranked = order(candidates, [seed, 'catch-em-all', 'species']);
  const eligible = new Map(candidates.map(original => {
    const choices = ranked.filter(value => species(value) !== species(original) &&
      (tolerance === undefined || Math.abs(strengths.get(value) - strengths.get(original)) <= tolerance));
    return [original, choices.length ? choices : [original]];
  }));

  const areas = new Map();
  for (const { area, offsets } of groups) {
    if (!areas.has(area)) areas.set(area, new Map());
    const assignments = areas.get(area);
    for (const offset of offsets) {
      const original = rom.readUInt16LE(offset);
      if (!assignments.has(original)) assignments.set(original, { original, area, offsets: [] });
      assignments.get(original).offsets.push(offset);
    }
  }
  const tasks = [...areas.values()].flatMap(assignments => [...assignments.values()]);
  const taskOrder = order(tasks.map((_, index) => index), [seed, 'catch-em-all', 'areas']);
  taskOrder.sort((a, b) => eligible.get(tasks[a].original).length - eligible.get(tasks[b].original).length);

  const byArea = new Map();
  const areaCounts = new Map();
  const slotCounts = new Map();
  const replacements = new Map();
  for (const index of taskOrder) {
    const { original, area, offsets } = tasks[index];
    if (!byArea.has(area)) byArea.set(area, new Set());
    const local = byArea.get(area);
    let best;
    let bestLocal = Infinity;
    let bestAreas = Infinity;
    let bestSlots = Infinity;
    for (const candidate of eligible.get(original)) {
      const id = species(candidate);
      const inArea = Number(local.has(id));
      const locations = areaCounts.get(id) ?? 0;
      const slots = slotCounts.get(id) ?? 0;
      if (inArea > bestLocal || (inArea === bestLocal && locations > bestAreas) ||
          (inArea === bestLocal && locations === bestAreas && slots >= bestSlots)) continue;
      best = candidate;
      bestLocal = inArea;
      bestAreas = locations;
      bestSlots = slots;
    }
    const id = species(best);
    if (!local.has(id)) areaCounts.set(id, bestAreas + 1);
    local.add(id);
    slotCounts.set(id, bestSlots + offsets.length);
    for (const offset of offsets) replacements.set(offset, best);
  }
  const occurrences = new Map();
  for (const { offsets } of tasks) {
    const id = species(replacements.get(offsets[0]));
    occurrences.set(id, (occurrences.get(id) ?? 0) + 1);
  }
  function placeMissing(id, visited) {
    if (visited.has(id)) return false;
    visited.add(id);
    const alternatives = [];
    for (const index of taskOrder) {
      const { original, offsets } = tasks[index];
      const displaced = species(replacements.get(offsets[0]));
      const value = species(original) === id ? original :
        eligible.get(original).find(candidate => species(candidate) === id);
      if (value !== undefined) alternatives.push({ displaced, offsets, value });
    }
    alternatives.sort((a, b) => occurrences.get(b.displaced) - occurrences.get(a.displaced));
    for (const { displaced, offsets, value } of alternatives) {
      if (occurrences.get(displaced) < 2 && !placeMissing(displaced, visited)) continue;
      for (const offset of offsets) replacements.set(offset, value);
      occurrences.set(displaced, occurrences.get(displaced) - 1);
      occurrences.set(id, (occurrences.get(id) ?? 0) + 1);
      return true;
    }
    return false;
  }
  for (const id of new Set(ranked.map(species))) {
    if (!occurrences.has(id)) placeMissing(id, new Set());
  }
  return replacements;
}
