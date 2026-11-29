import { narcPaths } from './boundless.mjs';
import { readTmMoves } from './tm-moves.mjs';

function decodeNames(data) {
  const section = data.readUInt32LE(12);
  return Array.from({ length: data.readUInt16LE(2) }, (_, id) => {
    const row = section + 4 + id * 8;
    const start = section + data.readUInt32LE(row);
    const length = data.readUInt16LE(row + 4);
    if (!length) return '';
    const words = new Uint16Array(length);
    let key = data.readUInt16LE(start + (length - 1) * 2) ^ 0xffff;
    for (let i = length - 1; i >= 0; i--) {
      words[i] = data.readUInt16LE(start + i * 2) ^ key;
      key = ((key >>> 3) | (key << 13)) & 0xffff;
    }
    const chars = [];
    if (words[0] === 0xf100) {
      for (let bit = 0; bit + 9 <= (words.length - 1) * 16; bit += 9) {
        const index = 1 + (bit >> 4);
        const shift = bit % 16;
        const char = ((words[index] | ((words[index + 1] ?? 0) << 16)) >>> shift) & 0x1ff;
        if ((char & 0xff) === 0xff) break;
        if (char > 1) chars.push(char);
      }
    } else {
      for (const char of words) {
        if (char === 0xffff) break;
        chars.push(char);
      }
    }
    return String.fromCharCode(...chars).replace(/[\u0000-\u001f]/g, '').trim();
  });
}

function tmMoves(rom, moves) {
  return readTmMoves(rom.buffer).map((id, index) => {
    const name = moves[id];
    if (!name || !/[\p{L}\p{N}]/u.test(name)) throw new Error(`Movimiento de MT inválido: ${id}`);
    return `MT${String(index + 1).padStart(2, '0')} — ${name}`;
  });
}

export function reportCatalog(rom, personal) {
  const text = rom.narc(narcPaths.text).files;
  const pokemon = decodeNames(text[90]);
  const moves = decodeNames(text[403]);
  const tmNames = tmMoves(rom, moves);
  const abilities = decodeNames(text[374]);
  const items = decodeNames(text[64]);
  const maps = decodeNames(text[109]);
  const trainerNames = decodeNames(text[382]);
  const trainerClasses = decodeNames(text[383]);
  const formNames = decodeNames(text[450]);
  const [formLinks] = rom.narc(narcPaths.formLinks).files;
  const starts = [...new Set(Array.from({ length: pokemon.length }, (_, id) =>
    formLinks.readUInt16LE(id * 2)).filter(Boolean))].sort((a, b) => a - b);
  const ends = new Map(starts.map((start, i) => [start, starts[i + 1] ?? formNames.length]));
  const forms = new Map();
  for (const [id, record] of personal.entries()) {
    if (record.length !== 76 || !pokemon[id] || !/[\p{L}\p{N}]/u.test(pokemon[id])) continue;
    const first = record.readUInt16LE(28);
    for (let form = 1; first && form < record[32]; form++) {
      forms.set(first + form - 1, { id, form });
    }
  }
  const areas = new Map();
  const scriptAreas = new Map();
  const [headers] = rom.narc(narcPaths.mapHeaders).files;
  for (let offset = 0; offset + 48 <= headers.length; offset += 48) {
    const id = headers[offset + 20];
    const name = maps[headers[offset + 26]];
    if (!name || !/[\p{L}\p{N}]/u.test(name)) continue;
    const script = headers.readUInt16LE(offset + 6);
    if (!scriptAreas.has(script)) scriptAreas.set(script, new Set());
    scriptAreas.get(script).add(name);
    if (id === 255) continue;
    if (!areas.has(id)) areas.set(id, new Set());
    areas.get(id).add(name);
  }
  const label = (names, type, id) => names[id] || `${type} #${id}`;
  const speciesName = (id, form = 0) => {
    const name = label(pokemon, 'Pokémon', id);
    if (!form) return name;
    const start = id * 2 + 2 <= formLinks.length ? formLinks.readUInt16LE(id * 2) : 0;
    const index = start + form - 1;
    const formName = start && index < ends.get(start) ? formNames[index] : '';
    if (!formName || /^one form$/i.test(formName)) return `${name} (forma ${form})`;
    return formName.includes(name) ? formName : `${name} (${formName})`;
  };
  return {
    species: packed => speciesName(packed & 0x7ff, packed >>> 11),
    pokemonRecord: record => {
      const { id, form } = forms.get(record) ?? { id: record, form: 0 };
      return { nombre: speciesName(id, form), id, forma: form, ficha: record };
    },
    move: id => label(moves, 'Movimiento', id),
    tm: index => tmNames[index],
    ability: id => id ? label(abilities, 'Habilidad', id) : null,
    item: id => label(items, 'Objeto', id),
    trainer: id => label(trainerNames, 'Entrenador', id - 1),
    trainerClass: id => label(trainerClasses, 'Clase', id),
    area: id => [...(areas.get(id) ?? [])].join(' / ') || `Zona #${id}`,
    scriptArea: id => [...(scriptAreas.get(id) ?? [])].join(' / '),
  };
}

function listPokemonData(records, catalog, flag) {
  const rows = [];
  for (const [index, current] of records.entries()) {
    if (flag === 'moves') {
      const aprende = [];
      for (let offset = 0; offset < current.length - 4; offset += 4) {
        const id = current.readUInt16LE(offset);
        if (!id || id === 0xffff) continue;
        aprende.push({
          nivel: current.readUInt16LE(offset + 2),
          movimiento: catalog.move(id),
        });
      }
      if (aprende.length) rows.push({
        pokemon: catalog.pokemonRecord(index),
        aprende: aprende.sort((a, b) => a.nivel - b.nivel),
      });
    } else if (flag === 'tm-compat' && current.length === 76) {
      if (index === 0) continue;
      const aprende = Array.from({ length: 95 }, (_, tm) => tm)
        .filter(tm => current[40 + (tm >> 3)] & (1 << (tm % 8)))
        .map(catalog.tm);
      rows.push({ pokemon: catalog.pokemonRecord(index), aprende });
    }
  }
  return rows;
}

const seasons = ['Primavera', 'Verano', 'Otoño', 'Invierno'];
const methods = ['Hierba o cueva', 'Hierba oscura', 'Puntos agitados', 'Surf', 'Remolinos de surf',
  'Pesca', 'Remolinos de pesca'];
const shopNames = new Map([
  [7, 'Striaton City · MT'], [10, 'Nimbasa City · MT'], [12, 'Mistralton City · MT'],
  [17, 'Lacunosa Town · MT'], [20, 'Nacrene City / Shopping Mall Nine · Objetos X'],
  [21, 'Driftveil City · Hierbas'], [22, 'Driftveil City · Inciensos'],
  [24, 'Shopping Mall Nine · MT'], [26, 'Shopping Mall Nine · Tercera planta'],
  [83, 'Objetos de combate y equipamiento'], [84, 'Vitaminas'], [85, 'MT'],
  [86, 'Objetos de evolución'], [87, 'Hierbas'], [101, 'Vitaminas y bayas'], [102, 'Equipamiento'],
]);
const sectionNames = {
  'tm-moves': 'movimientosDeMT',
  wild: 'encuentrosSalvajes',
  events: 'pokemonDeEvento',
  moves: 'movimientosPorNivel',
  abilities: 'habilidades',
  'tm-compat': 'compatibilidadMT',
  starters: 'iniciales',
  'ground-items': 'objetosDelSuelo',
  shops: 'tiendasSecundarias',
  trainers: 'entrenadores',
};

const pokemonFlags = ['moves', 'abilities', 'tm-compat'];
const eventLocations = new Map([
  ['Eevee', [988, 'Regalo']],
  ['Happiny (huevo)', [54, 'Huevo']],
  ['Magikarp', [526, 'Compra']],
  ['Cresselia', [526, 'Estático']],
  ['Volcarona', [364, 'Estático']],
  ['Haxorus variocolor', [1168, 'Estático']],
]);

const indexSections = [
  ['pokemon', 'Pokémon'],
  ['movimientosDeMT', 'Movimientos de las MT'],
  ['iniciales', 'Pokémon iniciales'],
  ['encuentrosSalvajes', 'Encuentros salvajes'],
  ['pokemonDeEvento', 'Pokémon de evento'],
  ['entrenadores', 'Entrenadores'],
  ['objetosDelSuelo', 'Objetos del suelo'],
  ['tiendasSecundarias', 'Tiendas secundarias'],
];

export function addReportIndex(report) {
  const indice = indexSections.map(([key, titulo]) => ({ titulo, ruta: `secciones.${key}` }));
  return { indice, ...report };
}

export function organizeReport(report, rom, personal = rom.narc(narcPaths.personal).files) {
  const catalog = reportCatalog(rom, personal);
  const sections = report.secciones;
  const activated = pokemonFlags.some(flag => report.opciones.includes(flag));
  const listado = [];
  if (activated) {
    const learnsets = rom.narc(narcPaths.learnsets).files;
    const moves = new Map(listPokemonData(learnsets, catalog, 'moves')
      .map(row => [row.pokemon.ficha, row.aprende]));
    const tms = new Map(listPokemonData(personal, catalog, 'tm-compat')
      .map(row => [row.pokemon.ficha, row.aprende]));
    for (const [index, record] of personal.entries()) {
      if (!index || record.length !== 76 || !record.subarray(0, 6).some(Boolean)) continue;
      listado.push({
        nombre: catalog.pokemonRecord(index).nombre,
        habilidades: {
          normal1: catalog.ability(record[24]),
          normal2: catalog.ability(record[25]),
          oculta: catalog.ability(record[26]),
        },
        movimientosPorNivel: { aprende: moves.get(index) ?? [] },
        mts: { aprende: tms.get(index) ?? [] },
      });
    }
    listado.sort((a, b) => a.nombre.localeCompare(b.nombre, 'es', { numeric: true }));
  }

  const events = sections.pokemonDeEvento;
  const zones = new Map();
  for (const { script: giftScript, method, ...event } of events.listado) {
    const [script, metodo] = giftScript === undefined ? eventLocations.get(event.evento) ?? [] : [giftScript, method];
    const zona = catalog.scriptArea(script) || 'Zona sin identificar';
    if (!zones.has(zona)) zones.set(zona, { zona, encuentros: [] });
    zones.get(zona).encuentros.push({ metodo, ...event });
  }
  return addReportIndex({
    ...report,
    versionInforme: 6,
    secciones: {
      pokemon: { activada: activated, total: listado.length, unidad: 'fichas de Pokémon', listado },
      movimientosDeMT: sections.movimientosDeMT,
      iniciales: sections.iniciales,
      encuentrosSalvajes: sections.encuentrosSalvajes,
      pokemonDeEvento: { ...events, listado: [...zones.values()] },
      entrenadores: sections.entrenadores,
      objetosDelSuelo: sections.objetosDelSuelo,
      tiendasSecundarias: sections.tiendasSecundarias,
    },
  });
}
const sectionUnits = {
  'tm-moves': 'MT',
  starters: 'opciones de inicial',
  wild: 'puestos de encuentro',
  events: 'eventos',
  moves: 'fichas de Pokémon',
  abilities: 'fichas de Pokémon',
  'tm-compat': 'fichas de Pokémon',
  'ground-items': 'objetos',
  shops: 'puestos de venta',
  trainers: 'entrenadores',
};

function wildAreas(groups, catalog) {
  const areas = new Map();
  for (const { area, season, method, rate, slots } of groups) {
    if (!areas.has(area)) areas.set(area, { zona: catalog.area(area), tabla: area, encuentros: [] });
    areas.get(area).encuentros.push({
      estacion: season === null ? 'Todas' : seasons[season],
      metodo: methods[method],
      tasaDeEncuentro: rate,
      puestos: slots.map(({ before, after, min, max }, index) => ({
        puesto: index + 1,
        nivel: min === max ? min : [min, max],
        antes: catalog.species(before),
        despues: catalog.species(after),
      })),
    });
  }
  return [...areas.values()].sort((a, b) => a.zona.localeCompare(b.zona, 'es', { numeric: true }));
}

function shopLists(changes, catalog) {
  const shops = new Map();
  for (const { shop, slot, item, replacement, originalPrice, price } of changes) {
    if (!shops.has(shop)) shops.set(shop, { tienda: shopNames.get(shop) ?? `Tienda #${shop}`, id: shop, cambios: [] });
    shops.get(shop).cambios.push({
      puesto: slot + 1,
      antes: catalog.item(item),
      despues: catalog.item(replacement),
      precioAnterior: originalPrice,
      precioNuevo: price,
    });
  }
  return [...shops.values()];
}

export function buildReport(rom, personal, enabled, actions, metadata, wildPool) {
  const catalog = reportCatalog(rom, personal);
  const secciones = {};
  const fromItem = ({ item, replacement }) => ({
    antes: catalog.item(item),
    despues: catalog.item(replacement),
  });

  for (const [flag, section] of Object.entries(sectionNames)) {
    if (pokemonFlags.includes(flag)) {
      if (enabled.has(flag)) actions[flag]();
      continue;
    }
    const unidad = sectionUnits[flag];
    if (!enabled.has(flag) && !(flag === 'trainers' && enabled.has('no-trainer-items'))) {
      secciones[section] = { activada: false, total: 0, unidad, listado: [] };
      continue;
    }
    let listado;
    let total;
    let objetosEvolutivos;
    let instalaciones;
    const raw = actions[flag]();
    {
      if (flag === 'tm-moves') {
        listado = raw.map(({ tm, before, after }) => ({
          mt: `MT${String(tm).padStart(2, '0')}`,
          antes: catalog.move(before),
          despues: catalog.move(after),
        }));
      } else if (flag === 'starters') {
        listado = raw.map(({ slot, replacement, level, moves }) => ({
          puesto: slot,
          pokemon: catalog.species(replacement),
          nivelInicial: level,
          movimientosIniciales: moves.map(move => ({
            movimiento: catalog.move(move.id),
            haceDaño: move.damaging,
          })),
        }));
      } else if (flag === 'wild') {
        listado = wildAreas(raw, catalog);
        total = raw.reduce((sum, group) => sum + group.slots.length, 0);
      } else if (flag === 'events') {
        listado = raw.map(({ event, original, replacement, script, method }) => ({
          evento: event, antes: catalog.species(original), despues: catalog.species(replacement), script, method,
        }));
      } else if (flag === 'ground-items') {
        listado = [1240, 1241].map(script => ({
          tipo: script === 1240 ? 'Visibles' : 'Ocultos',
          script,
          objetos: raw.filter(row => row.script === script)
            .map(row => ({ entrada: row.entry, ...fromItem(row) })),
        }));
        total = raw.length;
      } else if (flag === 'shops') {
        listado = shopLists(raw.changes, catalog);
        total = raw.changes.length;
        objetosEvolutivos = raw.evolutionStock.map(({ item, shop, price }) => ({
          objeto: catalog.item(item),
          tienda: shopNames.get(shop) ?? `Tienda #${shop}`,
          precio: price,
        }));
      } else if (flag === 'trainers') {
        listado = raw.trainers.map(({ id, trainerClass, slots }) => ({
          id,
          nombre: catalog.trainer(id),
          clase: catalog.trainerClass(trainerClass),
          equipo: slots.map(({ level, original, replacement, heldItem, originalHeldItem, moves }, index) => ({
            puesto: index + 1,
            nivel: level,
            antes: catalog.species(original),
            despues: catalog.species(replacement),
            ...(heldItem ? { objetoEquipado: catalog.item(heldItem) } : {}),
            ...(originalHeldItem && !heldItem ? { objetoRetirado: catalog.item(originalHeldItem) } : {}),
            ...(moves.length ? { movimientosNuevos: moves.map(catalog.move) } : {}),
          })),
        }));
        instalaciones = raw.facilities.map(({ venue, slots }) => ({
          nombre: venue,
          repertorios: slots.map(({ index, original, replacement, heldItem, originalHeldItem, moves }) => ({
            puesto: index,
            antes: catalog.species(original),
            despues: catalog.species(replacement),
            ...(heldItem ? { objetoEquipado: catalog.item(heldItem) } : {}),
            ...(originalHeldItem && !heldItem ? { objetoRetirado: catalog.item(originalHeldItem) } : {}),
            ...(moves.length ? { movimientosNuevos: moves.map(catalog.move) } : {}),
          })),
        }));
      }
    }
    secciones[section] = { activada: true, total: total ?? listado.length, unidad, listado };
    if (objetosEvolutivos) secciones[section].objetosEvolutivos = objetosEvolutivos;
    if (instalaciones?.length) secciones[section].instalaciones = instalaciones;
    if (flag === 'wild' && enabled.has('catch-em-all')) {
      const slots = raw.flatMap(group => group.slots);
      const available = new Set(wildPool.map(value => value & 0x7ff));
      const assigned = new Set(slots.map(slot => slot.after & 0x7ff));
      secciones[section].modo = 'Atrápalos a todos';
      secciones[section].especiesDistintas = assigned.size;
      secciones[section].especiesEnElConjunto = available.size;
      secciones[section].especiesSinAsignar = [...available].filter(id => !assigned.has(id))
        .map(catalog.species).sort((a, b) => a.localeCompare(b, 'es'));
    }
  }
  return organizeReport({ juego: 'Boundless Black 2 v1.0', ...metadata, secciones }, rom, personal);
}
