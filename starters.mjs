import { narcPaths, bst, order } from './boundless.mjs';
import { appendRomData, decompressBlz, updateHeaderCrc } from './nds.mjs';

const originalIds = [495, 498, 501];
const starterLevel = 5;
const references = [
  [0x597, 0x59c, 0x5a1, 0x7f6],
  [0x5cc, 0x5d1, 0x5d6, 0x814],
  [0x5ee, 0x5f3, 0x5f8, 0x81f],
];

function decodePicture(compressed) {
  if (compressed[0] !== 0x11) throw new Error('Formato inesperado de sprite inicial.');
  const output = Buffer.alloc(compressed.readUIntLE(1, 3));
  let input = 4;
  let cursor = 0;
  while (cursor < output.length) {
    const flags = compressed[input++];
    for (let bit = 128; bit && cursor < output.length; bit >>= 1) {
      if (!(flags & bit)) {
        output[cursor++] = compressed[input++];
        continue;
      }
      const first = compressed[input++];
      let length = first >> 4;
      let upper = first & 15;
      if (length === 0) {
        const next = compressed[input++];
        length = ((upper << 4) | (next >> 4)) + 17;
        upper = next & 15;
      } else if (length === 1) {
        const next = compressed[input++];
        const third = compressed[input++];
        length = ((upper << 12) | (next << 4) | (third >> 4)) + 273;
        upper = third & 15;
      } else {
        length++;
      }
      const distance = ((upper << 8) | compressed[input++]) + 1;
      if (distance > cursor || cursor + length > output.length || input > compressed.length) {
        throw new Error('Sprite inicial comprimido inválido.');
      }
      for (let i = 0; i < length; i++, cursor++) output[cursor] = output[cursor - distance];
    }
  }
  return output;
}

function patchMenu(rom, chosen) {
  const graphics = rom.narc(narcPaths.starterGraphics);
  const sprites = rom.narc(narcPaths.pokemonSprites).files;
  const [text] = rom.narc(narcPaths.storyText).files.slice(169, 170);
  const section = text.readUInt32LE(12);

  for (const [slot, id] of chosen.entries()) {
    const palette = sprites[id * 20 + 18];
    const picture = decodePicture(sprites[id * 20]);
    if (picture.length !== graphics.files[12 + slot].length ||
        palette.length > graphics.files[slot * 2].length ||
        palette.toString('ascii', 0, 4) !== 'RLCN' || picture.toString('ascii', 0, 4) !== 'RGCN') {
      throw new Error('Tamaño o formato inesperado en los gráficos del inicial.');
    }
    palette.copy(graphics.files[slot * 2]);
    graphics.shrink(slot * 2, palette.length);
    picture.copy(graphics.files[12 + slot]);

    // Keep the existing runtime name placeholder and replace the hardcoded type prompt.
    const row = section + 4 + (37 - slot) * 8;
    const at = section + text.readUInt32LE(row);
    const length = text.readUInt16LE(row + 4);
    const prompt = '\uf000\ubd02\u0000Choose this Pokémon\ufffe\uf000\ubd02\u0000\uf000\u0101\u0001\u0001\uffff';
    if (prompt.length > length) throw new Error('Sin espacio para el texto de selección.');
    let key = text.readUInt16LE(at + (length - 1) * 2) ^ 0xffff;
    for (let i = prompt.length - 1; i >= 0; i--) {
      text.writeUInt16LE(prompt.charCodeAt(i) ^ key, at + i * 2);
      key = ((key >>> 3) | (key << 13)) & 0xffff;
    }
    text.writeUInt16LE(prompt.length, row + 4);
  }
}

function patchCries(rom, chosen) {
  const overlay = rom.arm9Overlay(316);
  const fileId = overlay.readUInt32LE(24);
  const decoded = decompressBlz(rom.fileById(fileId));
  const cryTable = 11284;
  if (decoded.length !== overlay.readUInt32LE(8) ||
      originalIds.some((id, slot) => decoded.readUInt16LE(cryTable + slot * 2) !== id)) {
    throw new Error('Tabla de sonidos de iniciales inesperada.');
  }
  chosen.forEach((id, slot) => decoded.writeUInt16LE(id, cryTable + slot * 2));

  const start = appendRomData(rom.buffer, decoded);
  const entry = rom.fileEntry(fileId);
  entry.writeUInt32LE(start, 0);
  entry.writeUInt32LE(start + decoded.length, 4);
  overlay.writeUInt32LE(0, 28);
  updateHeaderCrc(rom.buffer);
}

export function randomizeStarters(rom, scripts, personal, candidates, tolerance, seed) {
  const learnsets = rom.narc(narcPaths.learnsets).files;
  const moveData = rom.narc(narcPaths.moves).files;
  const startingMoves = new Map();
  const isDamaging = id => {
    const record = moveData[id];
    return Boolean(record && (record[2] === 1 || record[2] === 2) && record[3] > 1);
  };
  const evolutions = rom.narc(narcPaths.evolutions).files.map(record => {
    const targets = new Set();
    for (let offset = 0; offset + 6 <= record.length; offset += 6) {
      if (record.readUInt16LE(offset)) targets.add(record.readUInt16LE(offset + 4));
    }
    return [...targets].filter(Boolean);
  });
  const evolved = new Set(evolutions.flat());
  const eligible = candidates.filter(id => id > 0 && id <= 649 && !originalIds.includes(id) &&
    !evolved.has(id) && evolutions[id].length === 1 &&
    evolutions[evolutions[id][0]]?.length === 1 &&
    evolutions[evolutions[evolutions[id][0]][0]]?.length === 0).filter(id => {
    const moves = [];
    const learnset = learnsets[id];
    for (let offset = 0; offset + 4 < learnset.length; offset += 4) {
      const move = learnset.readUInt16LE(offset);
      const level = learnset.readUInt16LE(offset + 2);
      if (!move || !level || level > starterLevel || moves.includes(move)) continue;
      if (moves.length === 4) moves.shift();
      moves.push(move);
    }
    if (moves.length < 2 || !moves.some(isDamaging)) return false;
    startingMoves.set(id, moves.map(move => ({ id: move, damaging: isDamaging(move) })));
    return true;
  });
  const limit = tolerance ?? 20;
  const options = originalIds.map((original, slot) =>
    order(eligible.filter(id => Math.abs(bst(personal, id) - bst(personal, original)) <= limit),
      [seed, 'starters', slot]));
  const chosen = [];
  function choose(slot) {
    if (slot === options.length) return true;
    for (const id of options[slot]) {
      if (chosen.includes(id)) continue;
      chosen.push(id);
      if (choose(slot + 1)) return true;
      chosen.pop();
    }
    return false;
  }
  if (!choose(0)) throw new Error(`No hay tres iniciales distintos con movimientos válidos dentro del límite de BST (${limit}).`);

  const script = scripts[854];
  for (const [slot, offsets] of references.entries()) {
    for (const offset of offsets) {
      if (script.readUInt16LE(offset) !== originalIds[slot]) throw new Error('Referencia de inicial inesperada.');
      script.writeUInt16LE(chosen[slot], offset);
    }
  }
  patchMenu(rom, chosen);
  patchCries(rom, chosen);
  return chosen.map((id, slot) => ({
    slot: slot + 1, replacement: id,
    level: starterLevel, moves: startingMoves.get(id),
  }));
}
