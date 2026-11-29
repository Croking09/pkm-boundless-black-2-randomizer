import { narcPaths, cycle, order } from './boundless.mjs';

const legacyShops = new Set([7, 10, 12, 17, 20, 21, 22, 24, 26]);
const customShops = new Set([83, 84, 85, 86, 87, 101, 102]);
// Secondary counters with mail and otherwise useful original stock.
const mailShops = [6, 8, 9, 11, 13, 14, 18, 19, 25, 27, 28, 29, 30, 31, 90, 91, 92, 93, 94, 95, 99];
const isMail = item => item >= 137 && item <= 148;
// Gen 5 item methods plus the hack's Peat Block and scroll/stone methods.
const itemEvolutionMethods = new Set([6, 8, 17, 18, 19, 20, 41, 44]);

function evolutionItems(rom) {
  const required = new Set([731]); // Linking Cord replaces the need to trade.
  for (const record of rom.narc(narcPaths.evolutions).files) {
    for (let offset = 0; offset + 6 <= record.length; offset += 6) {
      if (itemEvolutionMethods.has(record.readUInt16LE(offset)) && record.readUInt16LE(offset + 4)) {
        required.add(record.readUInt16LE(offset + 2));
      }
    }
  }
  return [...required].sort((a, b) => a - b);
}

function inventory(record, id) {
  let count = record.length / 2;
  let priceOffset;
  if (id >= 80) {
    count = 0;
    while (count * 2 < record.length && record.readUInt16LE(count * 2) !== 0xffff) count++;
    priceOffset = Math.ceil((count * 2 + 2) / 4) * 4;
    if (priceOffset + count * 4 !== record.length) {
      throw new Error('Formato inesperado en la tienda ' + id);
    }
  }
  return Array.from({ length: count }, (_, slot) => {
    const offset = slot * 2;
    return {
      item: record.readUInt16LE(offset),
      record,
      offset,
      priceOffset: priceOffset === undefined ? undefined : priceOffset + slot * 4,
    };
  });
}

function variedPrice(base, seed) {
  const factor = order([75, 85, 95, 105, 115, 125], seed)[0];
  return Math.max(100, Math.min(45000, Math.round(base * factor / 10000) * 100));
}

export function randomizeShops(rom, seed) {
  const shops = rom.narc(narcPaths.shops).files.map(inventory);
  const items = rom.narc(narcPaths.items).files;
  const basePrices = items.map(record => record.readUInt16LE(0) * 10);
  const protectedItems = new Set(shops.flatMap((stock, id) =>
    legacyShops.has(id) || customShops.has(id) ? [] : stock.map(slot => slot.item)));
  const eligible = item => basePrices[item] > 0 && !protectedItems.has(item) && !isMail(item);
  const legacyPool = [...legacyShops].flatMap(id => shops[id])
    .map(slot => slot.item).filter(eligible);
  const customPool = [...customShops, ...legacyShops].flatMap(id => shops[id])
    .map(slot => slot.item).filter(eligible);

  const legacy = cycle(legacyPool, [seed, 'shops', 'legacy']);
  const custom = cycle(customPool, [seed, 'shops', 'custom']);
  const legacyPrices = new Map([...legacy.values()].map(item => [
    item, variedPrice(basePrices[item], [seed, 'shop-price', item]),
  ]));
  const changes = [];
  for (const id of [...legacyShops, ...customShops]) {
    const replacementMap = legacyShops.has(id) ? legacy : custom;
    for (const { item, record, offset, priceOffset } of shops[id]) {
      const replacement = replacementMap.get(item);
      if (replacement === undefined) continue;
      const originalPrice = (priceOffset === undefined ? 0 : record.readUInt32LE(priceOffset))
        || basePrices[item];
      const price = priceOffset === undefined ? legacyPrices.get(replacement)
        : variedPrice(basePrices[replacement], [seed, 'shop-price', id, offset]);
      record.writeUInt16LE(replacement, offset);
      if (priceOffset !== undefined) record.writeUInt32LE(price, priceOffset);
      changes.push({ shop: id, slot: offset / 2, item, replacement, originalPrice, price });
    }
  }
  for (const [item, price] of legacyPrices) items[item].writeUInt16LE(price / 10, 0);
  // Use affordable consumables in former mail slots and keep the rest of each counter intact.
  const consumables = customPool.filter(item => (item >= 34 && item <= 62) || (item >= 149 && item <= 212));
  for (const id of mailShops) {
    const stock = shops[id];
    const stocked = new Set(stock.map(slot => slot.item));
    const replacements = order(consumables.filter(item => !stocked.has(item)),
      [seed, 'replace-shop-mail', id]);
    for (const { item, record, offset, priceOffset } of stock) {
      if (!isMail(item)) continue;
      const replacement = replacements.shift();
      if (replacement === undefined) throw new Error(`No hay sustitutos para el correo de la tienda ${id}.`);
      const originalPrice = (priceOffset === undefined ? 0 : record.readUInt32LE(priceOffset)) ||
        basePrices[item];
      const price = priceOffset === undefined ? items[replacement].readUInt16LE(0) * 10 :
        variedPrice(basePrices[replacement], [seed, 'shop-price', id, offset]);
      record.writeUInt16LE(replacement, offset);
      if (priceOffset !== undefined) record.writeUInt32LE(price, priceOffset);
      changes.push({ shop: id, slot: offset / 2, item, replacement, originalPrice, price });
    }
  }

  const required = new Set(evolutionItems(rom));
  const availability = new Map();
  const changedSlots = new Map(changes.map(change => [`${change.shop}:${change.slot}`, change]));
  for (const [id, stock] of shops.entries()) {
    for (const { record, offset, priceOffset } of stock) {
      const item = record.readUInt16LE(offset);
      if (!required.has(item)) continue;
      const price = (priceOffset === undefined ? 0 : record.readUInt32LE(priceOffset)) ||
        items[item].readUInt16LE(0) * 10;
      if (price > 0 && (!availability.has(item) || availability.get(item).price > price)) {
        availability.set(item, { item, shop: id, price });
      }
    }
  }
  for (const item of required) {
    if (availability.has(item)) continue;
    // Add missing stock to the evolution shop first, then other equipment vendors.
    const shop = [86, 83, 102].find(id => shops[id].some(({ record, offset }) =>
      changedSlots.has(`${id}:${offset / 2}`) && !required.has(record.readUInt16LE(offset))));
    if (shop === undefined) throw new Error('No hay puestos para todos los objetos evolutivos.');
    const slot = shops[shop].find(({ record, offset }) =>
      changedSlots.has(`${shop}:${offset / 2}`) && !required.has(record.readUInt16LE(offset)));
    const price = variedPrice(basePrices[item] || 3000, [seed, 'evolution-item', item]);
    slot.record.writeUInt16LE(item, slot.offset);
    slot.record.writeUInt32LE(price, slot.priceOffset);
    const change = changedSlots.get(`${shop}:${slot.offset / 2}`);
    Object.assign(change, { replacement: item, price });
    availability.set(item, { item, shop, price });
  }
  return { changes, evolutionStock: [...required].map(item => availability.get(item)) };
}
