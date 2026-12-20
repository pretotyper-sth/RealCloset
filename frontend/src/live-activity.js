// RealCloset 사용자용. Render의 15분 유휴 절전이 적용되는 동안만 사용한다.
// 2027-01-31 재검토. 상시 가동으로 전환하면 /api/live/awake와 함께 제거한다.
const QUIET_MS = 12 * 60 * 1000

export function installLiveActivity(base, win = window, now = Date.now) {
  const key = 'rc_live_activity:' + base
  let last = 0

  // 탭끼리 공유하는 값은 시각뿐이다. 저장소가 제한된 브라우저는 탭 안에서만 제한한다.
  function record() {
    last = now()
    try { win.localStorage.setItem(key, String(last)) } catch { /* local only */ }
  }

  function wake() {
    if (win.document.visibilityState !== 'visible' || win.navigator.onLine === false) return
    const time = now()
    if (time >= last && time - last < QUIET_MS) return
    try {
      const shared = Number(win.localStorage.getItem(key))
      if (shared > 0 && time >= shared && time - shared < QUIET_MS) {
        last = shared
        return
      }
    } catch { /* local only */ }
    // 실패해도 다음 스크롤마다 요청하지 않도록 전송 전에 기록한다.
    record()
    win.fetch(base + '/api/live/awake', {
      method: 'HEAD', credentials: 'omit', cache: 'no-store', referrerPolicy: 'no-referrer',
    }).catch(() => {})
  }

  // 주기 타이머 없이 첫 진입·탭 복귀·사용자 조작에서만 검사한다.
  for (const event of ['pointerdown', 'keydown', 'wheel', 'touchmove']) {
    win.addEventListener(event, wake, { passive: true, capture: true })
  }
  win.document.addEventListener('visibilitychange', wake)
  win.addEventListener('focus', wake)
  wake()
  return record
}
