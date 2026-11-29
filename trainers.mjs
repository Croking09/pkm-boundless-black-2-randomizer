import { createHash } from 'node:crypto';
import { narcPaths, bst } from './boundless.mjs';

const facilities = [
  ['Metro Batalla', 'a/2/1/1'],
  ['Torre Negra', 'a/2/6/1'],
  ['PWT · Torneos regulares', 'a/2/5/0'],
  ['PWT · Líderes', 'a/2/5/3'],
  ['PWT · Campeones y maestros', 'a/2/5/6'],
];

function learntMoves(record, level) {
  const moves = new Set();
  for (let offset = 0; offset < record.length - 4; offset += 4) {
    const move = record.readUInt16LE(offset);
    const required = record.readUInt16LE(offset + 2);
    if (move && move !== 0xffff && required > 0 && required <= level) {
      moves.delete(move);
      moves.add(move);
    }
  }
  return [...moves].slice(-4);
}

function pickTeamMember(pool, learnsets, personal, original, level, tolerance, seed) {
  const strength = bst(personal, original);
  const eligible = pool.filter(candidate =>
    candidate.id !== (original & 0x7ff) &&
    (level >= 20 || !candidate.wonderGuard) &&
    (tolerance === undefined || Math.abs(candidate.strength - strength) <= tolerance));
  const random = createHash('sha256').update(JSON.stringify(seed)).digest();
  const start = eligible.length ? random.readUInt32LE(0) % eligible.length : 0;
  for (let index = 0; index < eligible.length; index++) {
    const candidate = eligible[(start + index) % eligible.length].id;
    const moves = learntMoves(learnsets[candidate], level);
    if (moves.length) return { replacement: candidate, moves };
  }
  return { replacement: original, moves: [] };
}

function randomizeFacilities(rom, personal, learnsets, pool, tolerance, seed, removeHeldItems) {
  return facilities.map(([venue, path]) => {
    const sets = rom.narc(path).files;
    const slots = [];
    for (const [index, record] of sets.entries()) {
      if (record.length !== 16) throw new Error(`Formato de repertorio inesperado en ${venue}.`);
      const packed = record.readUInt16LE(0);
      if (!packed) continue;
      const species = packed & 0x7ff;
      const form = (packed >>> 11) || record.readUInt16LE(14);
      if (!personal[species] || form >= personal[species][32]) {
        throw new Error(`Especie o forma inesperada en ${venue} #${index}.`);
      }
      const original = species | (form << 11);
      // Facility levels are assigned by the tournament, rather than by this record.
      const { replacement, moves } = pickTeamMember(pool, learnsets, personal, original, 50,
        tolerance, [seed, 'facility', venue, index]);
      if (replacement !== original) {
        record.writeUInt16LE(replacement, 0);
        record.writeUInt16LE(0, 14);
        for (let move = 0; move < 4; move++) record.writeUInt16LE(moves[move] ?? 0, 2 + move * 2);
      }
      const originalHeldItem = record.readUInt16LE(12);
      const heldItem = removeHeldItems ? 0 : originalHeldItem;
      if (removeHeldItems && originalHeldItem) record.writeUInt16LE(0, 12);
      slots.push({ index, original, replacement, heldItem, originalHeldItem, moves });
    }
    return { venue, slots };
  });
}

export function randomizeTrainers(rom, personal, wildCandidates, tolerance, seed, replaceSpecies, removeHeldItems, version) {
  const trainers = rom.narc(narcPaths.trainers).files;
  const teams = rom.narc(narcPaths.trainerTeams).files;
  const learnsets = rom.narc(narcPaths.learnsets).files;
  const pool = wildCandidates.filter(id => replaceSpecies && id < 0x800 && learnsets[id]?.length > 4)
    .map(id => ({ id, strength: bst(personal, id), wonderGuard: personal[id].subarray(24, 27).includes(25) }))
    .sort((a, b) => a.id - b.id);
  const changes = [];

  for (let id = 1; id < trainers.length; id++) {
    const header = trainers[id];
    const count = header[3];
    if (!count) continue;
    const team = teams[id];
    const hasMoves = Boolean(header[0] & 1);
    const moveOffset = header[0] & 2 ? 10 : 8;
    const stride = moveOffset + (hasMoves ? 8 : 0);
    if (team.length !== count * stride) throw new Error(`Formato de equipo inesperado para el entrenador ${id}.`);

    const slots = [];
    for (let slot = 0; slot < count; slot++) {
      const offset = slot * stride;
      const level = team.readUInt16LE(offset + 2);
      const species = team.readUInt16LE(offset + 4);
      const form = team.readUInt16LE(offset + 6);
      const original = species | (form << 11);
      const { replacement, moves } = pickTeamMember(pool, learnsets, personal, original, level,
        tolerance, [seed, 'trainers', id, slot]);

      if (replacement !== original) {
        team.writeUInt16LE(replacement, offset + 4);
        team.writeUInt16LE(0, offset + 6);
        // Let the game choose gender and ability for the new species.
        team[offset + 1] &= 0x0c;
        if (hasMoves) {
          for (let move = 0; move < 4; move++) {
            team.writeUInt16LE(moves[move] ?? 0, offset + moveOffset + move * 2);
          }
        }
      }
      const originalHeldItem = header[0] & 2 ? team.readUInt16LE(offset + 8) : 0;
      const heldItem = removeHeldItems ? 0 : originalHeldItem;
      if (removeHeldItems && originalHeldItem) team.writeUInt16LE(0, offset + 8);
      slots.push({ level, original, replacement, heldItem, originalHeldItem,
        moves: replacement !== original && hasMoves ? moves : [] });
    }
    changes.push({ id, trainerClass: header[1], slots });
  }
  return { trainers: changes, facilities: version === '1.0.4' ?
    randomizeFacilities(rom, personal, learnsets, pool, tolerance, seed, removeHeldItems) : [] };
}
