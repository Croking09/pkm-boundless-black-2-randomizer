export class NitroRom {
  constructor(buffer) {
    this.buffer = buffer;
    const names = buffer.readUInt32LE(0x40);
    const namesSize = buffer.readUInt32LE(0x44);
    const fat = buffer.readUInt32LE(0x48);
    const fatSize = buffer.readUInt32LE(0x4c);
    if (namesSize < 8 || names + namesSize > buffer.length ||
        fat + fatSize > buffer.length || fatSize % 8) {
      throw new Error('Tablas NitroFS inválidas.');
    }
    this.names = buffer.subarray(names, names + namesSize);
    this.fat = buffer.subarray(fat, fat + fatSize);
  }

  fileEntry(id) {
    const offset = id * 8;
    if (offset + 8 > this.fat.length) throw new Error(`Archivo NitroFS inválido: ${id}.`);
    return this.fat.subarray(offset, offset + 8);
  }

  fileById(id) {
    const entry = this.fileEntry(id);
    const start = entry.readUInt32LE(0);
    const end = entry.readUInt32LE(4);
    if (end < start || end > this.buffer.length) throw new Error(`Rango inválido para el archivo ${id}.`);
    return this.buffer.subarray(start, end);
  }

  file(path) {
    const parts = path.split('/');
    let directory = 0xf000;
    for (const [index, part] of parts.entries()) {
      const row = (directory - 0xf000) * 8;
      if (row < 0 || row + 8 > this.names.length) break;
      let cursor = this.names.readUInt32LE(row);
      let id = this.names.readUInt16LE(row + 4);
      let nextDirectory;
      while (cursor < this.names.length && this.names[cursor]) {
        const entry = this.names[cursor++];
        const isDirectory = Boolean(entry & 0x80);
        const end = cursor + (entry & 0x7f);
        if (end + (isDirectory ? 2 : 0) > this.names.length) break;
        const name = this.names.toString('ascii', cursor, end);
        cursor = end;
        if (isDirectory) {
          const child = this.names.readUInt16LE(cursor);
          cursor += 2;
          if (name === part && index < parts.length - 1) {
            nextDirectory = child;
            break;
          }
        } else {
          if (name === part && index === parts.length - 1) return this.fileById(id);
          id++;
        }
      }
      if (nextDirectory === undefined) break;
      directory = nextDirectory;
    }
    throw new Error(`No se encontró el archivo NitroFS ${path}.`);
  }

  narc(path) {
    const data = this.file(path);
    const invalid = () => new Error(`Archivo NARC inválido: ${path}.`);
    if (data.length < 16 || data.toString('ascii', 0, 4) !== 'NARC') throw invalid();
    let cursor = data.readUInt16LE(12);
    const blocks = new Map();
    for (let i = 0; i < data.readUInt16LE(14); i++) {
      if (cursor + 8 > data.length) throw invalid();
      const size = data.readUInt32LE(cursor + 4);
      if (size < 8 || cursor + size > data.length) throw invalid();
      blocks.set(data.toString('ascii', cursor, cursor + 4), data.subarray(cursor + 8, cursor + size));
      cursor += size;
    }
    const allocation = blocks.get('BTAF');
    const image = blocks.get('GMIF');
    if (!allocation || allocation.length < 4 || !image) throw invalid();
    const count = allocation.readUInt16LE(0);
    if (4 + count * 8 > allocation.length) throw invalid();
    const files = Array.from({ length: count }, (_, index) => {
      const row = 4 + index * 8;
      const start = allocation.readUInt32LE(row);
      const end = allocation.readUInt32LE(row + 4);
      if (end < start || end > image.length) throw invalid();
      return image.subarray(start, end);
    });
    return {
      files,
      shrink(index, size) {
        if (!files[index] || !Number.isInteger(size) || size < 0 || size > files[index].length) throw invalid();
        const row = 4 + index * 8;
        allocation.writeUInt32LE(allocation.readUInt32LE(row) + size, row + 4);
        files[index] = files[index].subarray(0, size);
      },
    };
  }

  arm9Overlay(id) {
    const start = this.buffer.readUInt32LE(0x50);
    const size = this.buffer.readUInt32LE(0x54);
    if (start + size <= this.buffer.length && size % 32 === 0) {
      for (let row = start; row < start + size; row += 32) {
        if (this.buffer.readUInt32LE(row) === id) return this.buffer.subarray(row, row + 32);
      }
    }
    throw new Error(`No se encontró el overlay ARM9 ${id}.`);
  }
}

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
