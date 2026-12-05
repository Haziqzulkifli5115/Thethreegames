// AI Arcade: one Nuxt 4 app for the picker, the three games and the leaderboards.
// The browser only ever talks to this app. Server routes in server/api forward
// allowed paths to the FastAPI gateway, which owns accounts, limits and results.
export default defineNuxtConfig({
  compatibilityDate: '2026-12-01',
  ssr: false,
  devtools: { enabled: false },
  devServer: { host: '127.0.0.1', port: 3100 },
  css: ['~/assets/arcade.css'],
  runtimeConfig: {
    // Server-only: never sent to the browser.
    gatewayUrl: 'http://127.0.0.1:8300',
    // Set NUXT_TRUST_PROXY=true only when Caddy (on this computer) sits in front of Nuxt.
    trustProxy: false,
  },
  app: {
    head: {
      title: 'AI Arcade',
      htmlAttrs: { lang: 'en' },
      meta: [
        { name: 'viewport', content: 'width=device-width, initial-scale=1' },
        { name: 'description', content: 'Three AI games behind one sign-in.' },
        { name: 'referrer', content: 'no-referrer' },
      ],
      link: [{ rel: 'icon', href: 'data:,' }],
    },
  },
  routeRules: {
    '/**': {
      headers: {
        'X-Content-Type-Options': 'nosniff',
        'X-Frame-Options': 'DENY',
        'Referrer-Policy': 'no-referrer',
        'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
      },
    },
    '/api/**': { headers: { 'Cache-Control': 'no-store' } },
  },
  vite: { build: { chunkSizeWarningLimit: 900 } },
})
