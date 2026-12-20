import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const source = readFileSync(new URL('../src/proto/09-app.jsx', import.meta.url), 'utf8');
const block = source.slice(source.indexOf('  const lookInflight ='), source.indexOf('  // 페이지 진입과 저장 코디 복원'));

test('manual image generation reports both request failures and missing images', async () => {
  const outfit = { id: 'outfit', itemIds: ['item'] };
  const toasts = [];
  const data = { DAILY: [outfit], LOOK_STAGE: {} };
  let requests = 0;
  const liveJSON = async () => {
    if (++requests === 1) throw new Error('Internal provider error');
    if (requests === 3) throw new Error('지금은 AI 착장 서비스를 이용할 수 없어요.');
    if (requests === 5) throw new Error('AI 착장 요청이 일시적으로 제한됐어요. 잠시 후 다시 시도해 주세요.');
    if (requests === 4) throw new Error('착장 이미지를 만들 크레딧이 부족해요.');
    return { outfits: [{ id: outfit.id, lookImg: null }] };
  };
  const apply = new Function('useRef', 'useCallback', 'LB_DATA', 'outfitWishPending', 'bumpDaily',
    'liveJSON', 'prefs', 'dailyStyle', 'items', 'reloadBilling', 'showToast', block + '\nreturn applyModelLooks;')(
    current => ({ current }), callback => callback, data, () => false, () => {},
    liveJSON, {}, '', [], () => {}, message => toasts.push(message),
  );

  assert.equal(await apply(outfit, true), 0);
  assert.equal(await apply(outfit, true), 0);
  assert.equal(requests, 2);
  assert.deepEqual(toasts, Array(2).fill('착장 이미지 생성에 실패했어요. 잠시 후 다시 시도해 주세요.'));
  assert.equal(await apply(outfit, true), 0);
  assert.equal(await apply(outfit, true), 0);
  assert.deepEqual(toasts.slice(2), ['지금은 AI 착장 서비스를 이용할 수 없어요.', '착장 이미지를 만들 크레딧이 부족해요.']);
  assert.equal(await apply(outfit, true), 0);
  assert.equal(toasts.at(-1), 'AI 착장 요청이 일시적으로 제한됐어요. 잠시 후 다시 시도해 주세요.');
  assert.deepEqual(data.LOOK_STAGE, {});
});

test('daily and additional outfits remain available after a failed image, without a second POST', async () => {
  const start = source.indexOf('  const requestDailyOutfits =');
  const end = source.indexOf('  const confirmAdd =', start);
  const blank = () => {};
  for (const append of [false, true]) {
    const DAILY = append ? [{id: 'prev', itemIds: ['pants', 'hat']}] : [];
    const LB_DATA = { DAILY, OUTFIT_BY_ID: {}, LOOK_STAGE: {} };
    const toasts = [];
    let posts = 0;
    const deps = {
      prefs: {dailyEnabled: true, modelLook: true}, dailyCount: 2, items: [], archived: [], LB_DATA,
      syncAllFromWardrobe: blank, pruneDailyAgainstOwned: blank, refreshDeviceWeather: blank,
      dailyWardrobeGrewSinceCache: () => false, coordinateLookSettings: () => ({model_look:true}),
      coordProfile: blank, setDailyStyle: blank, setDailyAllowed: blank, setDailyLoading: blank,
      dailyPipelineRef: {}, wardrobeSigOf: blank, writeDailyCache: blank, dailyCacheItemsFromOwned: blank,
      localYmd: blank, preferredStyles: [], wishCount: 0, DAILY_REVEAL_INTERVAL_MS: 0,
      filterDailyOutfitsByOwned: list => list, stampOutfitStyle: blank, liveRememberItem: blank, bumpDaily: blank, reloadBilling: blank,
      liveAppendDaily: ({outfits}) => { DAILY.push(...outfits); return outfits; },
      showToast: msg => toasts.push(msg), applyModelLooks: () => { posts++; },
      liveJSON: async (url, opts) => {
        posts++;
        assert.equal(url, '/api/live/coordinate');
        const outfit = {id: 'new', itemIds: ['shirt', 'pants']};
        opts.onOutfit({outfit});
        opts.onLook({id:'new', stage:'dress'});
        opts.onLook({id:'new', error:'착장 오류'});
        return { outfits: [outfit] };
      },
    };
    const request = new Function(...Object.keys(deps), source.slice(start, end) + '\nreturn requestDailyOutfits;')(...Object.values(deps));
    const result = await request('daily', {force: true});
    assert.equal(result.added, 1);
    assert.equal(posts, 1);
    assert.deepEqual(toasts, ['착장 오류']);
    assert.deepEqual(LB_DATA.LOOK_STAGE, {});
    assert.equal(DAILY.at(-1).id, 'new');
  }
});

test('a replacement toast gets its entire display time', () => {
  const start = source.indexOf('  const shortToast =');
  const end = source.indexOf('  }, []);', source.indexOf('  const showToast =', start)) + '  }, []);'.length;
  let current;
  const pending = new Map();
  const show = new Function('toastT', 'setToast', 'useCallback', 'setTimeout', 'clearTimeout',
    source.slice(start, end) + '\nreturn showToast;')(
      {}, t => { current = t; }, cb => cb,
      (cb, ms) => { pending.set(cb, ms); return cb; }, cb => pending.delete(cb));
  show('저장했어요');
  assert.deepEqual([...pending.values()], [2900]);
  const message = 'AI 착장 요청이 일시적으로 제한됐어요. 잠시 후 다시 시도해 주세요.';
  show(message, undefined, { extended: true });
  assert.deepEqual([...pending.values()], [5000]);
  assert.equal(current.msg, message);
  pending.keys().next().value();
  assert.equal(current, null);
});
