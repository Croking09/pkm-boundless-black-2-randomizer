import { archive, cycle, order } from './boundless.mjs';

const legacyShops = new Set([7, 10, 12, 17, 20, 21, 22, 24, 26]);
const customShops = new Set([83, 84, 85, 86, 87, 101, 102]);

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
  const shops = archive(rom, 238616576).map(inventory);
  const items = archive(rom, 209560064);
  const basePrices = items.map(record => record.readUInt16LE(0) * 10);
  const protectedItems = new Set(shops.flatMap((stock, id) =>
    legacyShops.has(id) || customShops.has(id) ? [] : stock.map(slot => slot.item)));
  const legacyPool = [...legacyShops].flatMap(id => shops[id])
    .map(slot => slot.item).filter(item => basePrices[item] > 0 && !protectedItems.has(item));
  const customPool = [...customShops, ...legacyShops].flatMap(id => shops[id])
    .map(slot => slot.item).filter(item => basePrices[item] > 0 && !protectedItems.has(item));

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
  return changes;
}
