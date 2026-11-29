import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { NitroRom } from './nds.mjs';
import { randomizeShops } from './shops.mjs';
import { randomizeTrainers } from './trainers.mjs';
import { randomizeStarters } from './starters.mjs';
import { buildReport } from './report.mjs';
import { distributeWild, expandWildFamilies } from './catch-all.mjs';
import { randomizeTmMoves } from './tm-moves.mjs';
import {
  narcPaths, cycle, pickSpecies, randomizeAbilities, randomizeEvents,
  randomizeGroundItems, randomizeLearnsets, randomizeTmCompatibility,
} from './boundless.mjs';

const supportedVersions = new Map([
  ['82a410cd4b6701231f374a6b2b26ab6f1b0a9a7ecad570a9e6fef7cd980269b6',
    { version: '1.0' }],
  ['8b97efdba76c707c024127e64f592efa21400c519dc68a172f8d890cf0227c1f',
    { version: '1.0.4' }],
]);
const seasonSize = 232;
const slotsPerMethod = [12, 12, 12, 5, 5, 5, 5];

function encounterSlots(rom) {
  const groups = [];
  for (const [area, record] of rom.narc(narcPaths.encounters).files.entries()) {
    const size = record.length;
    if (size !== seasonSize && size !== 4 * seasonSize) {
      throw new Error(`Tamaño de tabla inesperado en el área ${area}.`);
    }
    for (let season = 0; season < size / seasonSize; season++) {
      const table = record.subarray(season * seasonSize, (season + 1) * seasonSize);
      let offset = 8;
      for (const [method, slotCount] of slotsPerMethod.entries()) {
        if (table[method] !== 0) {
          groups.push({
            area, season: size === seasonSize ? null : season, method, rate: table[method],
            slots: Array.from({ length: slotCount }, (_, slot) => {
              const start = offset + slot * 4;
              return table.subarray(start, start + 4);
            }),
          });
        }
        offset += slotCount * 4;
      }
    }
  }
  return groups;
}

function randomize(input, output, seed, enabled, tolerance) {
  const buffer = readFileSync(input);
  const sourceHash = createHash('sha256').update(buffer).digest('hex');
  const build = supportedVersions.get(sourceHash);
  if (!build) {
    throw new Error('La ROM debe coincidir con una edición compatible de Boundless Black 2 (v1.0 o v1.0.4).');
  }
  const rom = new NitroRom(buffer);
  const groups = encounterSlots(rom);
  const speciesAndForms = [...new Set(groups.flatMap(group =>
    group.slots.map(slot => slot.readUInt16LE(0))))];
  const personal = rom.narc(narcPaths.personal).files;
  const scripts = rom.narc(narcPaths.scripts).files;
  let replacements = new Map();
  const catchAll = enabled.has('catch-em-all');
  const wildPool = catchAll && build.version === '1.0.4' ?
    expandWildFamilies(rom, speciesAndForms, personal) : speciesAndForms;
  if (catchAll) {
    replacements = distributeWild(groups, wildPool, personal, tolerance, seed);
  } else if (enabled.has('wild')) {
    replacements = tolerance === undefined ? cycle(speciesAndForms, seed) :
      new Map(speciesAndForms.map(original => [original,
        pickSpecies(speciesAndForms, original, personal, tolerance, [seed, 'wild', original])]));
  }
  const log = buildReport(rom, personal, enabled, {
    'tm-moves': () => randomizeTmMoves(rom, seed),
    wild: () => groups.map(({ slots, ...group }) => ({
      ...group,
      slots: slots.map(slot => {
        const before = slot.readUInt16LE(0);
        const after = replacements.get(catchAll ? slot : before);
        slot.writeUInt16LE(after, 0);
        return { before, after, min: slot[2], max: slot[3] };
      }),
    })),
    events: () => randomizeEvents(scripts, speciesAndForms, personal, tolerance, seed, build.version),
    moves: () => randomizeLearnsets(rom, seed),
    abilities: () => randomizeAbilities(personal, seed),
    'tm-compat': () => randomizeTmCompatibility(personal, seed),
    'ground-items': () => randomizeGroundItems(scripts, seed),
    shops: () => randomizeShops(rom, seed),
    trainers: () => randomizeTrainers(rom, personal, speciesAndForms, tolerance, seed,
      enabled.has('trainers'), enabled.has('no-trainer-items'), build.version),
    starters: () => randomizeStarters(rom, scripts, personal, speciesAndForms, tolerance, seed),
  }, { juego: `Boundless Black 2 v${build.version}`, semilla: seed, opciones: [...enabled],
    toleranciaBST: tolerance ?? null, sha256Original: sourceHash }, wildPool);
  log.sha256Resultado = createHash('sha256').update(buffer).digest('hex');

  writeFileSync(output, buffer, { flag: 'wx' });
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
