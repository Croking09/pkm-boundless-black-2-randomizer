import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { randomizeShops } from './shops.mjs';
import { randomizeTrainers } from './trainers.mjs';
import { randomizeStarters } from './starters.mjs';
import { buildReport } from './report.mjs';
import { distributeWild, expandWildFamilies } from './catch-all.mjs';
import { randomizeTmMoves } from './tm-moves.mjs';
import {
  archive, cycle, pickSpecies, randomizeAbilities, randomizeEvents,
  randomizeGroundItems, randomizeLearnsets, randomizeTmCompatibility,
} from './boundless.mjs';

const supportedVersions = new Map([
  ['82a410cd4b6701231f374a6b2b26ab6f1b0a9a7ecad570a9e6fef7cd980269b6',
    { version: '1.0', trainerArchive: 109078016 }],
  ['8b97efdba76c707c024127e64f592efa21400c519dc68a172f8d890cf0227c1f',
    { version: '1.0.4', trainerArchive: 109078528 }],
]);
// Absolute offset of a/1/2/7 in both verified ROM builds.
const encounterArchive = 249015808;
const seasonSize = 232;
const slotsPerMethod = [12, 12, 12, 5, 5, 5, 5];

function encounterSlots(rom) {
  const allocation = encounterArchive + 16;
  const names = allocation + rom.readUInt32LE(allocation + 4);
  const image = names + rom.readUInt32LE(names + 4) + 8;
  const count = rom.readUInt16LE(allocation + 8);
  const groups = [];

  for (let area = 0; area < count; area++) {
    const entry = allocation + 12 + area * 8;
    const start = rom.readUInt32LE(entry);
    const size = rom.readUInt32LE(entry + 4) - start;
    if (size !== seasonSize && size !== 4 * seasonSize) {
      throw new Error(`Tamaño de tabla inesperado en el área ${area}.`);
    }

    for (let season = 0; season < size / seasonSize; season++) {
      const table = image + start + season * seasonSize;
      let offset = table + 8;
      for (const [method, slotCount] of slotsPerMethod.entries()) {
        if (rom[table + method] !== 0) {
          groups.push({
            area, season: size === seasonSize ? null : season, method, rate: rom[table + method],
            offsets: Array.from({ length: slotCount }, (_, slot) => offset + slot * 4),
          });
        }
        offset += slotCount * 4;
      }
    }
  }
  return groups;
}

function randomize(input, output, seed, enabled, tolerance) {
  const rom = readFileSync(input);
  const sourceHash = createHash('sha256').update(rom).digest('hex');
  const build = supportedVersions.get(sourceHash);
  if (!build) {
    throw new Error('La ROM debe coincidir con una edición compatible de Boundless Black 2 (v1.0 o v1.0.4).');
  }
  const groups = encounterSlots(rom);
  const speciesAndForms = [...new Set(groups.flatMap(group =>
    group.offsets.map(offset => rom.readUInt16LE(offset))))];
  const personal = archive(rom, 237948928);
  const scripts = archive(rom, 262335488);
  let replacements = new Map();
  const catchAll = enabled.has('catch-em-all');
  const wildPool = catchAll && build.version === '1.0.4' ?
    expandWildFamilies(rom, speciesAndForms, personal) : speciesAndForms;
  if (catchAll) {
    replacements = distributeWild(rom, groups, wildPool, personal, tolerance, seed);
  } else if (enabled.has('wild')) {
    replacements = tolerance === undefined ? cycle(speciesAndForms, seed) :
      new Map(speciesAndForms.map(original => [original,
        pickSpecies(speciesAndForms, original, personal, tolerance, [seed, 'wild', original])]));
  }
  const log = buildReport(rom, personal, enabled, {
    'tm-moves': () => randomizeTmMoves(rom, seed),
    wild: () => groups.map(({ offsets, ...group }) => ({
      ...group,
      slots: offsets.map(offset => {
        const before = rom.readUInt16LE(offset);
        const after = replacements.get(catchAll ? offset : before);
        rom.writeUInt16LE(after, offset);
        return { before, after, min: rom[offset + 2], max: rom[offset + 3] };
      }),
    })),
    events: () => randomizeEvents(scripts, speciesAndForms, personal, tolerance, seed, build.version),
    moves: () => randomizeLearnsets(rom, seed),
    abilities: () => randomizeAbilities(personal, seed),
    'tm-compat': () => randomizeTmCompatibility(personal, seed),
    'ground-items': () => randomizeGroundItems(scripts, seed),
    shops: () => randomizeShops(rom, seed),
    trainers: () => randomizeTrainers(rom, personal, speciesAndForms, tolerance, seed,
      enabled.has('trainers'), enabled.has('no-trainer-items'), build.trainerArchive, build.version),
    starters: () => randomizeStarters(rom, scripts, personal, speciesAndForms, tolerance, seed),
  }, { juego: `Boundless Black 2 v${build.version}`, semilla: seed, opciones: [...enabled],
    toleranciaBST: tolerance ?? null, sha256Original: sourceHash }, wildPool);
  log.sha256Resultado = createHash('sha256').update(rom).digest('hex');

  writeFileSync(output, rom, { flag: 'wx' });
  writeFileSync(`${output}.json`, JSON.stringify(log, null, 2) + '\n', { flag: 'wx' });
  console.log(`ROM: ${resolve(output)}`);
}

const features = ['wild', 'events', 'moves', 'abilities', 'tm-compat', 'tm-moves', 'ground-items', 'shops', 'trainers', 'starters'];
const [input, output, seed, ...options] = process.argv.slice(2);
try {
  if (!input || !output || !seed || !/\.nds$/i.test(output)) {
    throw new Error('Uso: node randomize.mjs <entrada.nds> <salida.nds> <semilla> [opciones]');
  }
  const enabled = new Set();
  let tolerance;
  for (const option of options) {
    if (option === '--all') {
      features.forEach(feature => enabled.add(feature));
    } else if (/^--bst=\d+$/.test(option) && Number.isSafeInteger(Number(option.slice(6)))) {
      tolerance = Number(option.slice(6));
    } else if (option === '--catch-em-all') {
      enabled.add('wild');
      enabled.add('catch-em-all');
    } else if (option === '--no-trainer-items' || (option.startsWith('--') && features.includes(option.slice(2)))) {
      enabled.add(option.slice(2));
    } else {
      throw new Error(`Opción desconocida: ${option}`);
    }
  }
  if (enabled.size === 0) enabled.add('wild');
  if (tolerance !== undefined && !['wild', 'events', 'trainers', 'starters'].some(feature => enabled.has(feature))) {
    throw new Error('--bst requiere --wild, --events, --trainers o --starters.');
  }
  randomize(input, output, seed, enabled, tolerance);
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
