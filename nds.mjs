export function decompressBlz(compressed) {
  const size = compressed.length;
  const footer = compressed.readUInt32LE(size - 8);
  const base = size - (footer & 0xffffff);
  const decoded = Buffer.alloc(size + compressed.readUInt32LE(size - 4));
  compressed.copy(decoded);
  let input = size - (footer >>> 24);
  let output = decoded.length;
  while (output > base) {
    const flags = decoded[--input];
    for (let bit = 128; bit && output > base; bit >>= 1) {
      if (flags & bit) {
        const first = decoded[--input];
        const second = decoded[--input];
        const count = (first >> 4) + 3;
        const distance = (((first & 15) << 8) | second) + 3;
        for (let i = 0; i < count; i++) {
          output--;
          decoded[output] = decoded[output + distance];
        }
      } else {
        decoded[--output] = decoded[--input];
      }
    }
  }
  return decoded;
}

export function compressBlz(decoded, base) {
  const heads = new Map();
  const links = new Int32Array(decoded.length).fill(-1);
  const stream = [];
  const key = at => (decoded[at] << 16) | (decoded[at - 1] << 8) | decoded[at - 2];
  let cursor = decoded.length - 1;
  let indexed = cursor;
  while (cursor >= base) {
    const flagIndex = stream.length;
    stream.push(0);
    for (let bit = 128; bit && cursor >= base; bit >>= 1) {
      while (indexed > cursor) {
        if (indexed + 2 < decoded.length) {
          const hash = key(indexed);
          links[indexed] = heads.get(hash) ?? -1;
          heads.set(hash, indexed);
        }
        indexed--;
      }
      let bestLength = 0;
      let bestDistance = 0;
      const limit = Math.min(18, cursor - base + 1);
      if (limit >= 3) {
        let searched = 0;
        for (let at = heads.get(key(cursor)) ?? -1; at >= 0 && at - cursor <= 4098; at = links[at]) {
          const distance = at - cursor;
          if (distance < 3) continue;
          let length = 3;
          while (length < limit && decoded[cursor - length] === decoded[at - length]) length++;
          if (length > bestLength) {
            bestLength = length;
            bestDistance = distance;
          }
          if (length === limit || ++searched === 64) break;
        }
      }
      if (bestLength >= 3) {
        const distance = bestDistance - 3;
        stream[flagIndex] |= bit;
        stream.push(((bestLength - 3) << 4) | (distance >> 8), distance & 255);
        cursor -= bestLength;
      } else {
        stream.push(decoded[cursor--]);
      }
    }
  }
  const payloadEnd = base + stream.length;
  const size = Math.ceil(payloadEnd / 4) * 4 + 8;
  if (size >= decoded.length) throw new Error('No se pudo recomprimir el ARM9.');
  const compressed = Buffer.alloc(size, 0xff);
  decoded.copy(compressed, 0, 0, base);
  for (let i = 0; i < stream.length; i++) compressed[payloadEnd - 1 - i] = stream[i];
  compressed.writeUIntLE(size - base, size - 8, 3);
  compressed[size - 5] = size - payloadEnd;
  compressed.writeUInt32LE(decoded.length - size, size - 4);
  return compressed;
}

export function appendRomData(rom, data) {
  const start = Math.ceil(rom.readUInt32LE(0x80) / 512) * 512;
  const end = start + data.length;
  if (end > rom.length || rom.subarray(start, end).some(byte => byte !== 0xff)) {
    throw new Error('No hay espacio libre en la ROM.');
  }
  data.copy(rom, start);
  rom.writeUInt32LE(Math.ceil(end / 512) * 512, 0x80);
  return start;
}

export function updateHeaderCrc(rom) {
  let crc = 0xffff;
  for (const byte of rom.subarray(0, 0x15e)) {
    crc ^= byte;
    for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ (crc & 1 ? 0xa001 : 0);
  }
  rom.writeUInt16LE(crc, 0x15e);
}
