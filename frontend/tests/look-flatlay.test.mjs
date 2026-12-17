import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { editorialSlots, productSlots, outfitPrice } from '../src/look-layout.js';

const source = readFileSync(new URL('../src/proto/05-screens-cde.jsx', import.meta.url), 'utf8');
const items = [['tee','상의'],['jeans','하의'],['cardigan','아우터'],['shoes','신발'],['belt','소품']].map(([id,category])=>({id,category}));

test('editorial product composition overlaps layers while keeping every item inside the image', () => {
  const slots = editorialSlots(items);
  assert.equal(Object.keys(slots).length, 5);
  for (const slot of Object.values(slots)) {
    assert.ok(slot.x0 >= 0 && slot.y0 >= 0 && slot.x1 <= 100 && slot.y1 <= 100);
    assert.ok(slot.x1 > slot.x0 && slot.y1 > slot.y0);
    assert.ok(slot.labelX >= 14 && slot.labelX <= 86 && slot.labelY <= 94);
  }
  assert.ok(slots.tee.y1 > slots.cardigan.y0);
  assert.ok(slots.jeans.z < slots.tee.z && slots.tee.z < slots.cardigan.z);
  assert.ok(slots.shoes.z > slots.jeans.z);
  assert.ok(slots.belt.labelX < slots.shoes.labelX);
});
test('all counts including a dress retain complete product silhouettes and alpha fitting', () => {
  for (const list of [items.slice(0,2), items.slice(0,3), items, [{id:'dress',category:'원피스'},{id:'shoes',category:'신발'}]]) assert.equal(Object.keys(editorialSlots(list)).length,list.length);
  assert.match(source, /const visible = lookVisibleBox\(im\)/);
  assert.match(source, /const s = fit/);
  assert.match(source, /\|flat19/);
});
test('registered names, brands and prices appear only after pressing the information icon', () => {
  assert.match(source, /infoButton = false/);
  assert.match(source, /aria-pressed=\{showInfo\}/);
  assert.match(source, /event\.stopPropagation\(\)/);
  assert.match(source, /showInfo && <div className="lb-look-info-labels"/);
  assert.match(source, /item\.brand/);
  assert.match(source, /item\.name/);
  assert.match(source, /outfitPrice\(item\.price\)/);
});
test('price formatting preserves registered values and never invents discounts', () => {
  assert.equal(outfitPrice('89,000'), '89,000원');
  assert.equal(outfitPrice('₩ 129000'), '129,000원');
  assert.equal(outfitPrice(0), '0원');
  assert.equal(outfitPrice(null), '가격 미등록');
});

test('daily cards clear the action row without moving the hat or shrinking shoes', () => {
  const all = [...items, {id:'cap', category:'모자'}, {id:'bag', category:'가방'}];
  const original = editorialSlots(all);
  for (const [height, actions] of [[165, 27], [192, 31], [232.5, 31], [365, 31]]) {
    const space = Math.ceil(100 * (actions + 3) / height);
    const cards = editorialSlots(all, space);
    assert.deepEqual(cards.cap, original.cap);
    assert.ok(cards.tee.y0 > cards.cap.y1);
    assert.equal(cards.shoes.y1 - cards.shoes.y0, original.shoes.y1 - original.shoes.y0);
    for (const cell of Object.values(cards)) {
      assert.ok(cell.y0 >= 0 && cell.y0 < cell.y1);
      assert.ok(cell.y1 * height / 100 <= height - actions - 3 + 0.01);
      assert.ok(cell.labelY >= cell.y0 && cell.labelY <= cell.y1);
    }
  }
  assert.deepEqual(editorialSlots(all), original);
});

test('product cards group hats with garments and keep every layer visible', () => {
  const list = [...items, {id:'cap', category:'모자'}, {id:'bag', category:'가방'}, {id:'dress', category:'원피스'}];
  const ratios = { cap:0.8, tee:1.21, cardigan:1.29, jeans:2.02, shoes:0.38, bag:0.9, dress:2.4, belt:0.4 };
  for (const space of [0, 10, 15, 17, 20]) {
    for (const combo of ['tee jeans shoes cap', 'cardigan jeans shoes cap', 'tee cardigan jeans shoes',
      'tee cardigan jeans cap shoes', 'tee cardigan jeans shoes cap bag belt', 'dress cardigan cap shoes']) {
      const selected = list.filter(it => combo.split(' ').includes(it.id));
      const slots = productSlots(selected, space, ratios);
      assert.deepEqual(productSlots([...selected].reverse(), space, ratios), slots);
      if (slots.cap) {
        const garment = slots.tee || slots.cardigan;
        assert.equal(slots.cap.labelX, garment.labelX);
        assert.ok(garment.y0 - slots.cap.y1 > 0 && garment.y0 - slots.cap.y1 <= 2);
      }
      const boxes = Object.values(slots);
      for (const [index, a] of boxes.entries()) {
        assert.ok(a.y0 >= 4 && a.y0 < a.y1 && a.y1 <= 100 - space);
        assert.ok(a.x0 < a.labelX && a.labelX < a.x1 && a.y0 < a.labelY && a.labelY < a.y1);
        for (const b of boxes.slice(index + 1)) {
          assert.ok(a.x1 <= b.x0 || b.x1 <= a.x0 || a.y1 <= b.y0 || b.y1 <= a.y0, combo);
        }
      }
    }
  }
  const basic = items.filter(it => ['tee','jeans','shoes'].includes(it.id));
  assert.deepEqual(productSlots(basic, 15, ratios), editorialSlots(basic, 15));
});
