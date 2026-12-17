const roles = { '상의': 'top', '아우터': 'outer', '하의': 'bottom', '스커트': 'bottom', '원피스': 'dress', '신발': 'shoes', '가방': 'bag', '모자': 'hat', '소품': 'accessory', '액세서리': 'accessory' };

export function editorialSlots(items, actionSpace = 0) {
  const owned = (items || []).filter(Boolean);
  if (!owned.length) return null;
  const hasOuter = owned.some(item => roles[item.category] === 'outer');
  const hasTop = owned.some(item => roles[item.category] === 'top');
  const hasHat = owned.some(item => roles[item.category] === 'hat');
  const slots = {
    top: { x0: 6, y0: hasHat ? 24 : 7, x1: 62, y1: hasOuter ? 58 : 83, z: 2, labelX: 26, labelY: hasOuter ? 41 : hasHat ? 53 : 42 },
    outer: { x0: 6, y0: hasHat && !hasTop ? 24 : hasTop ? 38 : 8, x1: 64, y1: 89, z: 4, labelX: 27, labelY: hasTop ? 67 : hasHat ? 56 : 43 },
    bottom: { x0: 51, y0: 7, x1: 95, y1: 91, z: 1, labelX: 73, labelY: 44 },
    dress: { x0: 7, y0: hasHat ? 24 : 7, x1: 66, y1: 91, z: 2, labelX: 28, labelY: hasHat ? 57 : 43 },
    shoes: { x0: 46, y0: 76, x1: 95, y1: 97, z: 7, labelX: 72, labelY: 86 },
    bag: { x0: 7, y0: 71, x1: 38, y1: 96, z: 5, labelX: 22, labelY: 81 },
    hat: { x0: 7, y0: 3, x1: 35, y1: 22, z: 5, labelX: 22, labelY: 13 },
    accessory: { x0: 7, y0: 85, x1: 48, y1: 97, z: 6, labelX: 27, labelY: 91 },
  };
  if (actionSpace) {
    // 오늘 카드의 하단 버튼만 비운다. 모자는 위에 고정하고 신발 크기는 유지한다.
    // 원래 하단 여백 3%를 뺀 차이만큼 이동한다.
    const lift = Math.max(0, actionSpace - 3);
    for (const [role, slot] of Object.entries(slots)) {
      if (role === 'hat') continue;
      const low = ['shoes', 'bag', 'accessory'].includes(role);
      const start = slot.y0;
      const span = slot.y1 - start;
      const label = (slot.labelY - start) / span;
      if (low) slot.y0 -= lift;
      else if (role === 'bottom') {
        // 좁은 카드에서는 오른쪽 위 저장 버튼도 피한다.
        slot.y0 = Math.min(24, Math.max(7, actionSpace * 1.5 - 6));
      } else if (start < 10) slot.y0 -= 2;
      else if (role === 'outer' && hasTop) slot.y0 -= lift * 0.35;
      slot.y1 -= low || role === 'bottom' ? lift : lift * 0.6;
      slot.labelY = slot.y0 + label * (slot.y1 - slot.y0);
    }
  }
  const counts = {};
  return Object.fromEntries(owned.map(item => {
    const role = roles[item.category] || 'accessory';
    const n = counts[role] || 0; counts[role] = n + 1;
    const slot = slots[role];
    return [item.id, { ...slot, z: slot.z + n * 0.1, labelY: Math.max(8, slot.labelY - n * 12) }];
  }));
}

// 추천·확대 상품컷은 옷의 실제 윤곽을 기준으로 묶는다. 편집기 레이어는 그대로 둔다.
export function productSlots(items, actionSpace = 0, ratios = {}, boardRatio = 0.8) {
  if (!items?.length) return null;
  const slots = editorialSlots(items, actionSpace);
  const role = item => roles[item.category] || 'accessory';
  const byRole = name => items.filter(item => role(item) === name);
  const hats = byRole('hat');
  const tops = byRole('top');
  const outer = byRole('outer');
  const dresses = byRole('dress');
  if (!(hats.length && (tops.length || outer.length || dresses.length))
    && !(outer.length && (tops.length || dresses.length))) return slots;

  const splitDress = dresses.length && outer.length;
  const left = [...hats, ...tops, ...outer, ...(splitDress ? [] : dresses)];
  const right = [...(splitDress ? dresses : []), ...byRole('bottom'), ...byRole('shoes')];
  // 품목이 많은 카드에서는 저장 버튼 옆의 빈 공간을 소품에 먼저 쓴다.
  const extras = [...byRole('bag'), ...byRole('accessory')];
  const abovePants = left.length >= 3 && right.length >= 2 ? extras.shift() : null;
  left.push(...extras);
  const end = 100 - Math.max(4, actionSpace + 1.2);
  const gap = 1.8;
  function column(list, center, width, start) {
    if (!list.length) return;
    // 모자와 신발은 폭을 제한하고, 남은 높이는 상품별 세로 길이에 맞춰 나눈다.
    const maxWidth = { hat: 24, bag: 27, accessory: 28 };
    const sizes = list.map(item => {
      const w = Math.min(width, maxWidth[role(item)] || width);
      const h = w * boardRatio * (ratios[item.id] || 1);
      return { item, w, h };
    });
    const available = end - start - gap * (list.length - 1);
    const total = sizes.reduce((sum, size) => sum + size.h, 0);
    const scale = Math.min(1, available / total);
    let y = start + (available - total * scale) / 2;
    for (const {item, w, h} of sizes) {
      const height = h * scale;
      Object.assign(slots[item.id], {
        x0: center - w / 2, x1: center + w / 2, y0: y, y1: y + height,
        labelX: center, labelY: y + height / 2, fill: 1,
      });
      y += height + gap;
    }
  }
  column(left, right.length ? 28 : 50, right.length ? 46 : 64, 5);
  let rightStart = actionSpace ? Math.min(26, Math.max(8, actionSpace * 1.4 - 2)) : 6;
  if (abovePants) {
    rightStart = Math.max(21, rightStart);
    Object.assign(slots[abovePants.id], {
      x0: 52, x1: 68, y0: 4, y1: rightStart - gap,
      labelX: 60, labelY: (4 + rightStart - gap) / 2, fill: 1,
    });
  }
  column(right, 73, 41, rightStart);
  return slots;
}

export function outfitPrice(value) {
  const text = String(value ?? '').trim();
  if (!text) return '가격 미등록';
  const numeric = text.replace(/[₩원,\s]/g, '');
  return /^\d+(\.\d+)?$/.test(numeric) ? `${Number(numeric).toLocaleString('ko-KR')}원` : text;
}

export function formatPriceInput(value) {
  const text = String(value ?? '');
  const numeric = text.replace(/,/g, '');
  if (!/^\d+(?:\.\d*)?$/.test(numeric)) return text;
  const [integer, fraction] = numeric.split('.');
  return integer.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (fraction === undefined ? '' : '.' + fraction);
}

export function formatNumericPriceInput(value) {
  return formatPriceInput(String(value ?? '').replace(/\D/g, ''));
}
