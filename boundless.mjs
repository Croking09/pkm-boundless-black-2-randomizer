import { createHash } from 'node:crypto';

export function archive(rom, offset) {
  if (rom.toString('ascii', offset, offset + 4) !== 'NARC') {
    throw new Error('Archivo NARC inesperado.');
  }
  const names = offset + 16 + rom.readUInt32LE(offset + 20);
  const data = names + rom.readUInt32LE(names + 4) + 8;
  return Array.from({ length: rom.readUInt16LE(offset + 24) }, (_, index) => {
    const entry = offset + 28 + index * 8;
    return rom.subarray(data + rom.readUInt32LE(entry), data + rom.readUInt32LE(entry + 4));
  });
}

export function order(values, seed) {
  return Array.from(new Set(values), value => ({
    value,
    rank: createHash('sha256').update(JSON.stringify([seed, value])).digest(),
  })).sort((a, b) => Buffer.compare(a.rank, b.rank) || a.value - b.value)
    .map(entry => entry.value);
}

export function cycle(values, seed) {
  const ordered = order(values, seed);
  return new Map(ordered.map((value, index) => [value, ordered[(index + 1) % ordered.length]]));
}

export function bst(personal, packed) {
  const species = packed & 0x7ff;
  const form = packed >>> 11;
  const base = personal[species];
  const firstForm = base.readUInt16LE(28);
  const record = firstForm && form && form < base[32] ? personal[firstForm + form - 1] : base;
  return record.subarray(0, 6).reduce((total, stat) => total + stat, 0);
}

export function pickSpecies(candidates, original, personal, tolerance, seed) {
  const originalBst = bst(personal, original);
  const eligible = candidates.filter(value => value !== original &&
    (tolerance === undefined || Math.abs(bst(personal, value) - originalBst) <= tolerance));
  return order(eligible, seed)[0] ?? original;
}

export function randomizeLearnsets(rom, seed) {
  const learnsets = archive(rom, 176891904);
  const evolutions = archive(rom, 175603200);
  const pool = new Set();
  const rows = [];
  for (const [species, moves] of learnsets.entries()) {
    if (moves.length % 4 || moves.readUInt32LE(moves.length - 4) !== 0xffffffff) {
      throw new Error('Formato inesperado en el repertorio ' + species);
    }
    const offsets = [];
    for (let offset = 0; offset < moves.length - 4; offset += 4) {
      const id = moves.readUInt16LE(offset);
      if (id !== 0 && id !== 0xffff) {
        pool.add(id);
        offsets.push(offset);
      }
    }
    if (offsets.length) rows.push({ species, moves, offsets });
  }
  let count = 0;
  for (const { species, moves, offsets } of rows) {
    const required = new Set();
    const evolution = evolutions[species];
    for (let offset = 0; offset + 6 <= evolution.length; offset += 6) {
      if (evolution.readUInt16LE(offset) === 21 && evolution.readUInt16LE(offset + 4)) {
        required.add(evolution.readUInt16LE(offset + 2));
      }
    }
    const reserved = new Set();
    for (const id of required) {
      const offset = offsets.find(at => moves.readUInt16LE(at) === id && moves.readUInt16LE(at + 2) > 0);
      if (offset !== undefined) reserved.add(offset);
    }
    for (const id of required) {
      if ([...reserved].some(at => moves.readUInt16LE(at) === id)) continue;
      const offset = offsets.find(at => !reserved.has(at) && moves.readUInt16LE(at + 2) > 0);
      if (offset === undefined) throw new Error(`No hay puesto para el movimiento evolutivo de la ficha ${species}.`);
      moves.writeUInt16LE(id, offset);
      reserved.add(offset);
    }
    const choices = order([...pool].filter(id => !required.has(id)), [seed, 'learnsets', species]);
    const free = offsets.filter(offset => !reserved.has(offset));
    for (const [index, offset] of free.entries()) moves.writeUInt16LE(choices[index], offset);
    count += free.length;
  }
  return count;
}

export function randomizeAbilities(personal, seed) {
  // Keep form-dependent abilities and Wonder Guard tied to their original holders.
  const protectedIds = new Set([0, 25, 59, 121, 122, 161, 176, 197, 208, 209, 211, 225, 248]);
  const pool = new Set();
  for (const record of personal) {
    if (record.length !== 76) continue;
    for (let offset = 24; offset <= 26; offset++) {
      if (!protectedIds.has(record[offset])) pool.add(record[offset]);
    }
  }
  let count = 0;
  for (const [species, record] of personal.entries()) {
    if (record.length !== 76) continue;
    const choices = order(pool, [seed, 'abilities', species]);
    const original = new Set(record.subarray(24, 27));
    const replacements = choices.filter(id => !original.has(id));
    for (let offset = 24; offset <= 26; offset++) {
      if (protectedIds.has(record[offset])) continue;
      record[offset] = replacements.shift();
      count++;
    }
  }
  return count;
}

export function randomizeTmCompatibility(personal, seed) {
  // Preserve the vanilla field utility of Dig, Flash, and Rock Smash.
  const fieldTms = new Set([28, 70, 94]);
  const tmIndices = Array.from({ length: 95 }, (_, index) => index)
    .filter(index => !fieldTms.has(index + 1));
  let changed = 0;
  for (const [species, record] of personal.entries()) {
    if (record.length !== 76) continue;
    const previous = Buffer.from(record.subarray(40, 52));
    const count = tmIndices.filter(index => previous[index >> 3] & (1 << (index % 8))).length;
    const compatible = new Set(order(tmIndices, [seed, 'tm-compat', species]).slice(0, count));
    for (const index of tmIndices) {
      const mask = 1 << (index % 8);
      const offset = 40 + (index >> 3);
      record[offset] = (record[offset] & ~mask) | (compatible.has(index) ? mask : 0);
    }
    if (!previous.equals(record.subarray(40, 52))) changed++;
  }
  return changed;
}

function fieldItems(script, command, variable) {
  const items = new Map();
  const firstEntry = 4 + script.readInt32LE(0);
  for (let pointer = 0; pointer < firstEntry; pointer += 4) {
    if (script.readUInt16LE(pointer) === 0xfd13) break;
    if (pointer + 4 > firstEntry) throw new Error('Final de tabla de objetos inesperado.');
    const entry = pointer + 4 + script.readInt32LE(pointer);
    if (entry < firstEntry || entry + 8 > script.length) throw new Error('Puntero de objeto inválido.');
    if (script.readUInt16LE(entry + 2) === command && script.readUInt16LE(entry + 4) === variable) {
      if (!items.has(entry + 6)) items.set(entry + 6, pointer / 4);
    }
  }
  return [...items];
}

export function randomizeGroundItems(scripts, seed) {
  const fields = [[1240, 0x28, 0x800c], [1241, 0x2a, 0x8000]].flatMap(
    ([id, command, variable]) => fieldItems(scripts[id], command, variable)
      .map(([offset, entry]) => ({ id, entry, script: scripts[id], offset, item: scripts[id].readUInt16LE(offset) }))
      .filter(({ item }) => item >= 2 && item <= 54),
  );
  const pool = [...new Set(fields.map(field => field.item))];
  return fields.map(({ script, offset, item, id, entry }) => {
    const replacement = order(pool.filter(candidate => candidate !== item),
      [seed, 'ground-items', id, entry])[0] ?? item;
    script.writeUInt16LE(replacement, offset);
    return { script: id, entry, item, replacement };
  });
}

// Script operands confirmed in the v1.0 ROM; group repeated references to the same event.
const events = [
  ['Eevee', 133, [[988, 0x382]]],
  ['Happiny (huevo)', 440, [[54, 0xdd]]],
  ['Magikarp', 129, [[526, 0x27e]]],
  ['Cresselia', 488, [[526, 0x48d], [526, 0x512], [526, 0x523]]],
  ['Volcarona', 637, [[364, 0xe], [364, 0x32], [364, 0x40]]],
  ['Haxorus variocolor', 612, [[1168, 0x2c], [1168, 0x4f]]],
];

// Direct gift commands audited in v1.0.4. Kubfu and Floette have story-specific species references.
const extraGifts = [
  ['Poipole', 464, 1041, 0, [[464, 0x46f]]],
  ['Cosmog', 792, 1052, 0, [[792, 0x6fd]]],
  ['Manaphy (huevo)', 930, 490, 0, [[930, 0xa39]]],
  ['Eevee de Icirrus', 1551, 133, 0, [[1551, 0xbe]]],
  ['Dratini de Wellspring Cave', 1649, 147, 0, [[1649, 0x690]]],
  ['Tyrogue', 1731, 236, 0, [[1731, 0x168]]],
  ...[0, 1, 2, 3].map((form, i) =>
    [`Deerling estacional ${i + 1}`, 664, 585, form, [[664, 0x3b5 + i * 0x2d]]]),
];

export function randomizeEvents(scripts, candidates, personal, tolerance, seed, version) {
  const baseForms = candidates.filter(value => value < 0x800);
  const results = events.map(([event, original, fields]) => {
    const pool = event === 'Eevee' ? baseForms.filter(id => personal[id][26]) : baseForms;
    const replacement = pickSpecies(pool, original, personal, tolerance, [seed, event]);
    for (const [script, offset] of fields) {
      if (scripts[script].readUInt16LE(offset) !== original) {
        throw new Error('Operando inesperado para ' + event);
      }
      scripts[script].writeUInt16LE(replacement, offset);
    }
    return { event, original, replacement };
  });
  if (version !== '1.0.4') return results;
  for (const [event, script, species, form, commands] of extraGifts) {
    const original = species | (form << 11);
    const forcedAbility = commands.some(([file, offset]) =>
      scripts[file].readUInt16LE(offset) === 0x10e && scripts[file].readUInt16LE(offset + 10) === 3);
    const pool = baseForms.filter(id => id !== species && (!forcedAbility || personal[id][26]));
    const replacement = pickSpecies(pool, original, personal, tolerance, [seed, event]);
    if (replacement !== original) {
      for (const [file, offset] of commands) {
        const code = scripts[file];
        const command = code.readUInt16LE(offset);
        if (![0x10c, 0x10e, 0x10f].includes(command) ||
            code.readUInt16LE(offset + 4) !== species || code.readUInt16LE(offset + 6) !== form) {
          throw new Error('Comando de regalo inesperado para ' + event);
        }
        code.writeUInt16LE(replacement, offset + 4);
        code.writeUInt16LE(0, offset + 6);
      }
    }
    results.push({ event, original, replacement, script, method: event.endsWith('(huevo)') ? 'Huevo' : 'Regalo' });
  }
  return results;
}

