import assert from 'node:assert/strict'
import test from 'node:test'
import { installLiveActivity } from '../src/live-activity.js'

const minute = 60_000
const base = 'https://api.example'

function scenario(storage = new Map(), visible = true) {
  let time = 1_800_000_000_000
  const requests = []
  const win = Object.assign(new EventTarget(), {
    document: Object.assign(new EventTarget(), { visibilityState: visible ? 'visible' : 'hidden' }),
    navigator: { onLine: true },
    localStorage: {
      getItem: key => storage.get(key),
      setItem: (key, value) => storage.set(key, value),
    },
    fetch: async (url, options) => {
      requests.push({url, options})
      throw new TypeError('Failed to fetch')
    },
  })
  const record = installLiveActivity(base, win, () => time)
  return { win, requests, record, advance: n => { time += n * minute },
    act: (type = 'pointerdown') => win.dispatchEvent(new Event(type)) }
}

test('visible entry sends one anonymous HEAD and continuous browsing adds at most five per hour', () => {
  const c = scenario()
  assert.deepEqual(c.requests, [{ url: base + '/api/live/awake', options: {
    method: 'HEAD', credentials: 'omit', cache: 'no-store', referrerPolicy: 'no-referrer',
  }}])
  for (let i = 0; i < 3600; i++) {
    c.act('wheel')
    c.advance(1 / 60)
  }
  assert.equal(c.requests.length, 5)
  c.advance(120)
  assert.equal(c.requests.length, 5)
  c.act('keydown')
  assert.equal(c.requests.length, 6)
})

test('normal API traffic and sibling tabs suppress redundant requests', () => {
  const shared = new Map()
  const c = scenario(shared)
  const other = scenario(shared)
  assert.equal(other.requests.length, 0)
  c.advance(10)
  c.record()
  other.advance(15)
  other.act('focus')
  assert.equal(other.requests.length, 0)
  other.advance(7)
  other.act('touchmove')
  assert.equal(other.requests.length, 1)
  c.advance(12)
  c.act()
  assert.equal(c.requests.length, 1)
})

test('hidden and offline tabs do nothing, then recover on return without storage', () => {
  const c = scenario(null, false)
  c.act()
  assert.equal(c.requests.length, 0)
  c.win.navigator.onLine = false
  c.win.document.visibilityState = 'visible'
  c.win.document.dispatchEvent(new Event('visibilitychange'))
  assert.equal(c.requests.length, 0)
  c.win.navigator.onLine = true
  c.act('focus')
  c.act()
  assert.equal(c.requests.length, 1)
  c.win.document.visibilityState = 'hidden'
  c.advance(45)
  c.act()
  assert.equal(c.requests.length, 1)
  c.win.document.visibilityState = 'visible'
  c.win.document.dispatchEvent(new Event('visibilitychange'))
  assert.equal(c.requests.length, 2)
})
