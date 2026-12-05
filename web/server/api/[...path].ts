// Forward only the paths the page is allowed to use to the gateway.
// Cookies stay HttpOnly: the browser never sees the JWT, and the model key
// and internal secret never leave the Python services.
const ALLOWED: Array<[string, RegExp]> = [
  ['GET', /^health$/],
  ['POST', /^auth\/(register|login|logout|logout-all|forgot|reset|refresh)$/],
  ['GET', /^me$/],
  ['GET', /^me\/stats$/],
  ['POST', /^me\/(password|username|delete)$/],
  ['GET', /^leaderboard\/(mystery|kitchen|quiz)$/],
  ['GET', /^games\/(mystery|kitchen|quiz)\/[a-z0-9/]{1,80}$/],
  ['POST', /^games\/(mystery|kitchen|quiz)\/[a-z0-9/]{1,80}$/],
]

const LOOPBACK = new Set(['127.0.0.1', '::1', '::ffff:127.0.0.1'])

// The socket address, unless it is our own Caddy on this computer: then the last
// X-Forwarded-For entry, which Caddy itself appended. Anything earlier in that
// header came from the browser and is ignored.
function visitorIp(event: any, trustProxy: boolean) {
  const peer = getRequestIP(event) || 'unknown'
  if (!trustProxy || !LOOPBACK.has(peer)) return peer
  const forwarded = String(getRequestHeader(event, 'x-forwarded-for') || '').split(',').map((s) => s.trim()).filter(Boolean)
  return forwarded.at(-1) || peer
}

export default defineEventHandler(async (event) => {
  const path = (getRouterParam(event, 'path') || '').replace(/^\/+/, '')
  const method = event.method.toUpperCase()
  if (path.includes('..') || !ALLOWED.some(([m, re]) => m === method && re.test(path))) {
    setResponseStatus(event, 404)
    return { error: { code: 'not_found', message: 'That page does not exist.' } }
  }
  const { gatewayUrl, trustProxy } = useRuntimeConfig(event)
  const clientIp = visitorIp(event, !!trustProxy)
  try {
    return await proxyRequest(event, `${gatewayUrl}/${path}`, {
      headers: {
        // Overwrite anything the browser sent: the gateway trusts this header only from us.
        'x-forwarded-for': clientIp,
        'x-forwarded-host': '',
      },
      // Do not tell the browser what runs behind us (uvicorn adds "server: uvicorn").
      onResponse(evt) {
        evt.node.res.removeHeader('server')
        evt.node.res.removeHeader('x-powered-by')
      },
    })
  } catch {
    setResponseStatus(event, 503)
    return { error: { code: 'gateway_down', message: 'The arcade server is not answering. Please try again in a moment.' } }
  }
})
