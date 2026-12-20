import { createClient } from '@supabase/supabase-js'
import { installLiveActivity } from './live-activity.js'

// Bridges the ported prototype (which calls same-origin `/api/live/*` with no
// auth) to the FastAPI + Supabase backend, without touching the prototype code.
// We keep an anonymous Supabase session and rewrite `/api/live/*` requests to the
// API base URL with a Bearer token attached.

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')
const SUPABASE_URL = import.meta.env.VITE_SUPABASE_URL || ''
const SUPABASE_ANON_KEY = import.meta.env.VITE_SUPABASE_ANON_KEY || ''

const configured = Boolean(API_BASE && SUPABASE_URL && SUPABASE_ANON_KEY)

const socialParams = new URLSearchParams(window.location.search)
const socialCallbackFailed = socialParams.get('auth') === 'social' && (socialParams.has('error') || new URLSearchParams(window.location.hash.slice(1)).has('error'))

let supabase = null
if (configured) {
  supabase = createClient(SUPABASE_URL, SUPABASE_ANON_KEY, {
    auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true },
  })
}

// De-dupe concurrent token fetches (background warm-up + first request) so we
// don't kick off two anonymous sign-ins. Reset after settle so later calls can
// still pick up a refreshed session token.
//
// 익명 세션은 이제 '자동 생성'이 아니다. 익명 토큰은 브라우저 저장소에만 있어서
// 캐시를 지우면 되돌아갈 방법이 없고, 그 상태로 옷을 등록하면 다음 방문에 통째로
// 사라진 것처럼 보인다. 그래서 로그인한 세션이 있으면 그걸 쓰고, 없을 때만
// 명시적으로 요청받았을 때(둘러보기·DEV) 익명 세션을 만든다.
let tokenInFlight = null
let allowAnonymous = false
async function ensureToken() {
  if (!supabase) return null
  if (tokenInFlight) return tokenInFlight
  tokenInFlight = (async () => {
    const { data } = await supabase.auth.getSession()
    let session = data.session
    if (!session) {
      if (!allowAnonymous) return null
      const { data: signed, error } = await supabase.auth.signInAnonymously()
      if (error) {
        console.error('[RealCloset] Anonymous sign-in failed:', error.status, error.message, error)
        return null
      }
      session = signed.session
    }
    return session?.access_token || null
  })()
  try {
    return await tokenInFlight
  } finally {
    tokenInFlight = null
  }
}

// 프로토타입 화면(window 전역만 씀)에서 부를 수 있게 인증 API를 노출한다.
function authError(error) {
  const msg = String(error?.message || '')
  if (/failed to fetch|fetch failed|network|load failed/i.test(msg)) return '인증 서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.'
  if (/provider.*not enabled|unsupported provider|manual linking.*disabled/i.test(msg)) return '로그인 연동을 준비 중이에요. 잠시 후 다시 시도해 주세요.'
  if (/identity_already_exists|identity_already_linked/i.test(error?.code || '')) return '이미 다른 계정에 연결돼 있어요. 기존 로그인으로 접속해 주세요.'
  if (/rate limit|too many/i.test(msg)) return '시도가 너무 많아요. 잠시 후 다시 시도해 주세요.'
  return msg || '요청을 처리하지 못했어요.'
}

const auth = {
  configured,
  async current() {
    if (!supabase) return null
    const { data } = await supabase.auth.getSession()
    const session = data.session
    if (!session?.user) return null
    // 설정은 user_metadata에 둔다(계정에 붙어 다닌다). 다만 세션에 실려 있는
    // user_metadata는 로그인 시점의 스냅샷이라, 다른 기기에서 바꾼 설정이 이 기기의
    // 세션에는 반영되지 않는다(코디 설정이 계속 off로 보이던 원인). 서버에서 한 번
    // 확인해 최신값을 쓰고, 실패하면 세션 값으로 돌아간다.
    let user = session.user
    try {
      const fresh = await supabase.auth.getUser()
      if (fresh?.data?.user) user = fresh.data.user
    } catch { /* 오프라인 — 세션 값 사용 */ }
    return {
      id: user.id,
      email: user.email || '',
      anonymous: !!user.is_anonymous,
      providers: (user.identities || []).map(identity => identity.provider),
      prefs: (user.user_metadata && user.user_metadata.prefs) || null,
    }
  },
  // 설정을 계정에 저장. 실패해도 로컬 저장은 이미 끝난 상태라 화면은 그대로 간다.
  // 통째로 덮어쓰지 않고 서버에 있는 값 위에 얹는다 — 예전 버전이 열려 있는 기기가
  // 뒤늦게 저장해도 다른 기기에서 설정한 값이 지워지지 않는다.
  async savePrefs(prefs) {
    if (!supabase) return
    let current = {}
    try {
      const { data } = await supabase.auth.getUser()
      current = (data?.user?.user_metadata?.prefs) || {}
    } catch { /* 오프라인 — 그냥 덮어쓴다 */ }
    try { await supabase.auth.updateUser({ data: { prefs: { ...current, ...prefs } } }) } catch { /* 오프라인 등 */ }
  },
  async signInSocial(provider, { link = false } = {}) {
    if (!supabase) return { error: '서버 설정이 없어요.' }
    if (!['google', 'kakao'].includes(provider)) return { error: '로그인 수단을 확인해 주세요.' }
    try {
      const redirect = new URL(window.location.pathname, window.location.origin)
      redirect.searchParams.set('auth', 'social')
      const options = { redirectTo: redirect.href }
      if (provider === 'google') options.queryParams = { prompt: 'select_account' }
      if (link) {
        const { data, error } = await supabase.auth.getUser()
        if (error || !data.user || data.user.is_anonymous) return { error: '기존 계정으로 먼저 로그인해 주세요.' }
      }
      const { error } = link
        ? await supabase.auth.linkIdentity({ provider, options })
        : await supabase.auth.signInWithOAuth({ provider, options })
      return { error: error ? authError(error) : '' }
    } catch (error) { return { error: authError(error) } }
  },
  get socialError() {
    return socialCallbackFailed ? '로그인을 완료하지 못했어요. 다시 시도해 주세요.' : ''
  },
  async signOut() {
    if (!supabase) return
    allowAnonymous = false
    try { await supabase.auth.signOut() } catch { /* 이미 끊긴 세션 */ }
  },
  // 둘러보기·DEV 전용. 데이터가 기기에 묶인다는 걸 알고 쓰는 경로.
  async signInAnonymous() {
    if (!supabase) return { error: '서버 설정이 없어요.' }
    allowAnonymous = true
    const { data } = await supabase.auth.getSession()
    if (data.session) return { user: { id: data.session.user.id, email: '' } }
    const { data: signed, error } = await supabase.auth.signInAnonymously()
    if (error) return { error: authError(error) }
    return { user: { id: signed.user.id, email: '' } }
  },
}
if (typeof window !== 'undefined') window.LB_AUTH = auth

// Warm up TCP/TLS to the API and Supabase origins early so the first request is
// faster (DNS/handshake already done).
function addPreconnect(url) {
  if (!url || typeof document === 'undefined') return
  try {
    const { origin } = new URL(url)
    const link = document.createElement('link')
    link.rel = 'preconnect'
    link.href = origin
    link.crossOrigin = 'anonymous'
    document.head.appendChild(link)
  } catch {
    /* ignore malformed URL */
  }
}

// 토큰이 만료됐거나 다른 탭이 먼저 갱신해 무효가 됐을 때 익명 세션을 새로 판다.
// 여기 세션은 전부 익명이라 새로 파도 잃을 계정이 없다.
//
// 기존 세션을 먼저 지우지 않는다. 익명 로그인은 Supabase가 IP 단위로 횟수를 제한해서
// (429) 실패할 수 있는데, 미리 지워 두면 그나마 있던 세션까지 잃고 화면이 통째로 빈다.
// 같은 이유로 한 번 실패하면 그 페이지에서는 더 시도하지 않는다 — 계속 두드려 봐야
// 제한만 더 깎는다. 부팅 직후엔 요청이 한꺼번에 나가므로 겹치는 갱신은 하나로 묶는다.
let renewInFlight = null
let renewBlocked = false
let refreshInFlight = null
async function refreshAccountToken() {
  if (!supabase) return null
  if (!refreshInFlight) refreshInFlight = supabase.auth.refreshSession().then(({ data, error }) => error ? null : data.session?.access_token || null).finally(() => { refreshInFlight = null })
  return refreshInFlight
}
async function renewAnonymousSession() {
  // 로그인 계정 세션은 여기서 익명으로 갈아치우면 안 된다 — 그러면 남의 옷장(빈
  // 옷장)으로 조용히 넘어간다. 익명으로 쓰던 경우에만 새로 판다.
  if (!allowAnonymous) return null
  if (!supabase || renewBlocked) return null
  if (renewInFlight) return renewInFlight
  renewInFlight = (async () => {
    const { data, error } = await supabase.auth.signInAnonymously()
    if (error) {
      renewBlocked = true
      const hint = error.status === 429
        ? ' — 익명 로그인 횟수 제한입니다. 잠시 뒤 다시 시도하세요.'
        : ''
      console.error(`[RealCloset] Anonymous re-sign-in failed: ${error.status} ${error.message}${hint}`)
      return null
    }
    return data.session?.access_token || null
  })()
  try {
    return await renewInFlight
  } finally {
    renewInFlight = null
  }
}

function installFetchBridge(recordActivity = () => {}) {
  const original = window.fetch.bind(window)
  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : (input && input.url) || ''
    if (!configured || (!url.startsWith('/api/live') && !(import.meta.env.PROD && url.startsWith('/api/studio')))) {
      return original(input, init)
    }
    const send = async (token) => {
      const headers = new Headers(init.headers || undefined)
      if (token) headers.set('Authorization', `Bearer ${token}`)
      const response = await original(`${API_BASE}${url}`, { ...init, headers })
      if (response.ok) recordActivity()
      return response
    }
    if (url.split('?')[0] === '/api/live/weather') return send(null)
    const token = await ensureToken()
    const read = (init.method || input?.method || 'GET').toUpperCase() === 'GET'
    // Cold starts can outlast the first CORS preflight. Recover even if /health was blocked.
    const startup = read && ['/api/live/wardrobe', '/api/live/outfits', '/api/live/billing'].includes(url.split('?')[0])
    const delays = startup ? [800, 1600, 3200, 6400, 10000, 12000, 12000, 12000] : [450, 1200]
    const deadline = Date.now() + 60000
    let res
    for (let attempt = 0; ; attempt++) {
      try {
        res = await send(token)
        if (!read || ![502, 503, 504].includes(res.status)) break
      } catch (error) {
        if (!startup || error?.name !== 'TypeError' || init.signal?.aborted) throw error
        res = null
      }
      const delay = delays[attempt]
      const offline = window.navigator?.onLine === false
      if (offline || delay == null || Date.now() + delay > deadline) {
        if (!startup) break
        const error = new Error(offline ? '인터넷 연결을 확인해 주세요' : '서버에 연결하지 못했어요')
        error.name = 'LiveReadError'
        throw error
      }
      await new Promise(resolve => setTimeout(resolve, delay))
      if (init.signal?.aborted || await ensureToken() !== token) {
        if (res) return res
        const error = new Error('요청이 중단됐어요')
        error.name = 'LiveReadError'
        throw error
      }
    }
    // 401은 대부분 토큰이 죽은 것이다. 그냥 두면 탭을 열어둔 사이 세션이 만료됐을 때
    // 모든 요청이 계속 401로 떨어지고 화면이 빈 채로 남는다. 한 번만 다시 인증해 본다.
    if (res.status !== 401) return res
    const current = await ensureToken()
    const fresh = current && current !== token ? current : await refreshAccountToken() || await renewAnonymousSession()
    return fresh ? send(fresh) : res
  }
}

// Bootstrap: install the bridge synchronously and warm the anonymous session in
// the BACKGROUND. We intentionally do NOT block first paint on the auth network
// round trip — the fetch bridge awaits the (already in-flight) token per request.
export function initLiveBridge() {
  if (!configured) {
    const missing = [
      !API_BASE && 'VITE_API_BASE_URL',
      !SUPABASE_URL && 'VITE_SUPABASE_URL',
      !SUPABASE_ANON_KEY && 'VITE_SUPABASE_ANON_KEY',
    ].filter(Boolean)
    console.warn(
      `[RealCloset] Backend not connected — missing build-time env: ${missing.join(', ')}. ` +
        'Set these in Vercel and redeploy to enable the real service.',
    )
    return
  }
  addPreconnect(API_BASE)
  addPreconnect(SUPABASE_URL)
  installFetchBridge(installLiveActivity(API_BASE))
  // fire-and-forget: don't await, so module import + render start immediately
  ensureToken().catch(() => {
    /* offline / not configured — prototype falls back to sample data */
  })
}
