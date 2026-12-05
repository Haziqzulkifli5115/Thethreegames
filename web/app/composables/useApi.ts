// One place for every call to the arcade server. The browser only calls /api/*,
// sends cookies automatically, and never handles the JWT itself.
export class ApiError extends Error {
  status: number
  code: string
  retryAfter: number | null
  constructor(status: number, code: string, message: string, retryAfter: number | null = null) {
    super(message)
    this.status = status
    this.code = code
    this.retryAfter = retryAfter
  }
}

const FRIENDLY: Record<number, string> = {
  413: 'That message is too long.',
  500: 'Something went wrong on the server. Please try again.',
  502: 'The game sent a reply we could not read. Please try again.',
  503: 'That game is busy or resting. Please try again in a moment.',
  504: 'The game is taking too long. Please try again.',
}

let refreshing: Promise<boolean> | null = null

async function refreshSession(): Promise<boolean> {
  if (!refreshing) {
    refreshing = fetch('/api/auth/refresh', { method: 'POST', credentials: 'same-origin' })
      .then((r) => r.ok)
      .catch(() => false)
      .finally(() => { setTimeout(() => { refreshing = null }, 0) })
  }
  return refreshing
}

export async function toApiError(res: Response): Promise<ApiError> {
  let code = 'error'
  let message = FRIENDLY[res.status] || 'Something went wrong. Please try again.'
  try {
    const data = await res.json()
    if (data?.error?.message) { message = data.error.message; code = data.error.code || code }
  } catch { /* not JSON */ }
  const retry = Number(res.headers.get('Retry-After'))
  const retryAfter = Number.isFinite(retry) && retry > 0 ? retry : null
  if (res.status === 429 && retryAfter && !/Try again in/.test(message)) message += ` Try again in ${retryAfter} seconds.`
  return new ApiError(res.status, code, message, retryAfter)
}

type Options = { method?: 'GET' | 'POST'; body?: unknown; raw?: boolean; signal?: AbortSignal }

export async function apiFetch(path: string, opts: Options = {}, retried = false): Promise<Response> {
  const init: RequestInit = {
    method: opts.method || (opts.body !== undefined ? 'POST' : 'GET'),
    credentials: 'same-origin',
    headers: { Accept: 'application/json', ...(opts.body !== undefined ? { 'Content-Type': 'application/json' } : {}) },
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    signal: opts.signal,
  }
  let res: Response
  try {
    res = await fetch(`/api/${path}`, init)
  } catch (e: any) {
    if (e?.name === 'AbortError') throw e
    throw new ApiError(0, 'offline', 'Cannot reach the arcade server. Check that it is running.')
  }
  const isAuthCall = path.startsWith('auth/')
  if (res.status === 401 && !isAuthCall && !retried) {
    if (await refreshSession()) return apiFetch(path, opts, true)
    const user = useState<any>('user')
    user.value = null
    if (import.meta.client && useRoute().path !== '/login') navigateTo('/login')
  }
  return res
}

export async function api<T = any>(path: string, opts: Options = {}): Promise<T> {
  const res = await apiFetch(path, opts)
  if (!res.ok) throw await toApiError(res)
  return (res.status === 204 ? null : await res.json()) as T
}

/** Read an application/x-ndjson stream line by line. */
export async function* ndjson(res: Response): AsyncGenerator<any> {
  const reader = res.body!.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let i
    while ((i = buffer.indexOf('\n')) >= 0) {
      const line = buffer.slice(0, i).trim()
      buffer = buffer.slice(i + 1)
      if (line) { try { yield JSON.parse(line) } catch { /* skip */ } }
    }
  }
  if (buffer.trim()) { try { yield JSON.parse(buffer) } catch { /* skip */ } }
}
