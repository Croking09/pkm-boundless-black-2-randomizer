import { narcPaths, cycle } from './boundless.mjs';
import { appendRomData, compressBlz, decompressBlz, updateHeaderCrc } from './nds.mjs';

const table = 576644;
const paletteTable = 576848;
const regularCount = 95;
const extraTable = 723758;
const count = 119;
const protectedTms = new Set([28, 70, 94]);
const itemId = tm => tm <= 92 ? 327 + tm : tm <= regularCount ? 525 + tm : 928 + tm;
const moveOffset = tm => tm <= regularCount ? table + (tm - 1 + (tm > 92 ? 6 : 0)) * 2 :
  extraTable + (tm - 96) * 6 + 2;
const paletteOffset = tm => paletteTable + itemId(tm) * 4 + 2;

function readArm9(rom) {
  const start = rom.readUInt32LE(0x20);
  const size = rom.readUInt32LE(0x2c);
  const compressed = rom.subarray(start, start + size);
  const decoded = decompressBlz(compressed);
  if (decoded.readUInt32LE(table - 4) !== 0x03880387) {
    throw new Error('No se encontró la tabla de movimientos de MT.');
  }
  return { start, size, compressed, decoded };
}

function machineCount(decoded) {
  if (decoded.length < extraTable + 24 * 6 || decoded.readUInt16LE(extraTable) !== itemId(96)) return regularCount;
  for (let tm = 96; tm <= count; tm++) {
    const offset = moveOffset(tm);
    if (decoded.readUInt16LE(offset - 2) !== itemId(tm) || decoded[offset + 2] !== tm + 5 ||
        decoded[offset + 3] !== tm) throw new Error('No se encontró la tabla de MT adicionales.');
  }
  return count;
}

export function readTmMoves(rom) {
  const { decoded } = readArm9(rom);
  return Array.from({ length: machineCount(decoded) }, (_, i) => decoded.readUInt16LE(moveOffset(i + 1)));
}

export function randomizeTmMoves(nitro, seed) {
  const rom = nitro.buffer;
  const { start, size, compressed, decoded } = readArm9(rom);
  const base = size - compressed.readUIntLE(size - 8, 3);
  const ram = rom.readUInt32LE(0x28);
  const pointer = 4036;
  if (decoded.readUInt32LE(pointer) !== ram + size || pointer + 4 > base ||
      decoded.toString('hex', paletteTable, paletteTable + 16) !== 'fd03fe03020003000400050006000700') {
    throw new Error('Formato de ARM9 inesperado para randomizar las MT.');
  }
  const descriptions = nitro.narc(narcPaths.text).files[63];
  const section = descriptions.readUInt32LE(12);
  const allTms = Array.from({ length: machineCount(decoded) }, (_, i) => i + 1);
  const sources = allTms.map(tm => {
    const row = section + 4 + itemId(tm) * 8;
    return {
      move: decoded.readUInt16LE(moveOffset(tm)),
      palette: tm <= regularCount ? decoded.readUInt16LE(paletteOffset(tm)) : null,
      description: Buffer.from(descriptions.subarray(row, row + 8)),
    };
  });
  const replacements = [
    ...cycle(allTms.slice(0, regularCount).filter(tm => !protectedTms.has(tm)), [seed, 'tm-moves']),
    ...cycle(allTms.slice(regularCount), [seed, 'tm-moves-extra']),
  ];
  const changes = [];
  for (const [tm, from] of replacements) {
    const { move, palette, description } = sources[from - 1];
    decoded.writeUInt16LE(move, moveOffset(tm));
    if (palette !== null) decoded.writeUInt16LE(palette, paletteOffset(tm));
    description.copy(descriptions, section + 4 + itemId(tm) * 8);
    changes.push({ tm, before: sources[tm - 1].move, after: move });
  }

  const encoded = compressBlz(decoded, base);
  const newEnd = ram + encoded.length;
  encoded.writeUInt32LE(newEnd, pointer);
  decoded.writeUInt32LE(newEnd, pointer);
  if (!decompressBlz(encoded).equals(decoded)) throw new Error('Falló la verificación del ARM9 recompreso.');

  const paddedSize = Math.ceil(size / 512) * 512;
  const fitsOriginal = encoded.length <= paddedSize &&
    rom.subarray(start + size, start + encoded.length).every(byte => byte === 0xff);
  const target = fitsOriginal ? start : appendRomData(rom, encoded);
  if (target === start) encoded.copy(rom, start);
  rom.writeUInt32LE(target, 0x20);
  rom.writeUInt32LE(encoded.length, 0x2c);
  updateHeaderCrc(rom);
  return changes.sort((a, b) => a.tm - b.tm);
}
