import { createHash } from 'node:crypto';
import { archive, bst } from './boundless.mjs';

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

export function randomizeTrainers(rom, personal, wildCandidates, tolerance, seed, replaceSpecies, removeHeldItems, trainerArchive) {
  const trainers = archive(rom, trainerArchive);
  const teams = archive(rom, 237811712);
  const learnsets = archive(rom, 176891904);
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
      const strength = bst(personal, original);
      const eligible = pool.filter(candidate =>
        candidate.id !== species &&
        (level >= 20 || !candidate.wonderGuard) &&
        (tolerance === undefined || Math.abs(candidate.strength - strength) <= tolerance));
      const random = createHash('sha256').update(JSON.stringify([seed, 'trainers', id, slot])).digest();
      const start = eligible.length ? random.readUInt32LE(0) % eligible.length : 0;
      let replacement = original;
      let moves = [];
      for (let index = 0; index < eligible.length; index++) {
        const candidate = eligible[(start + index) % eligible.length].id;
        moves = learntMoves(learnsets[candidate], level);
        if (moves.length) {
          replacement = candidate;
          break;
        }
      }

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
  return changes;
}
