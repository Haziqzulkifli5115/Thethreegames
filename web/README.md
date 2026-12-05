# AI Arcade web app (Nuxt 4)

One Nuxt 4 app for sign-in, the 3D lobby, the three game screens, the leaderboards and the player profile.

## Run it (development)

Start the gateway on `127.0.0.1:8300` and the games on `8301` (mystery), `8302` (kitchen) and `8303` (quiz), then:

```
cd web
npm install
npm run dev        # http://localhost:3100
```

For a production build: `npm run build`, then `PORT=3100 node .output/server/index.mjs`.

Set `TRUSTED_PROXIES=127.0.0.1` in the gateway's `.env` so it reads the real visitor address that Nuxt passes in `X-Forwarded-For`. Nuxt always overwrites that header, so a visitor cannot fake it.

## How it is put together

| Path | What it does |
| :--- | :--- |
| `server/api/[...path].ts` | The only way the browser reaches the backend. Forwards an allow-list of paths to the gateway and keeps the session cookies HttpOnly |
| `app/middleware/auth.global.ts` | Sends signed-out visitors to `/login`. Comfort only: the gateway refuses game calls without a session anyway |
| `app/layouts/default.vue` | Shared header: logo, nav, sound toggle, player name and Game ID, sign out |
| `app/pages/login.vue`, `forgot.vue`, `reset-password.vue` | Accounts. The reset token arrives after `#`, so it never reaches a server log |
| `app/pages/index.vue` + `components/LobbyScene.vue` | 3D lobby (three.js): click a cabinet, or use the cards (keyboard and no-WebGL fallback) |
| `app/pages/games/{mystery,kitchen,quiz}/index.vue` | The three 2.5D game screens |
| `app/components/{Manor,Studio,Show}Stage.vue` | The parallax scenes for each game |
| `app/pages/games/[game]/leaderboard.vue` | One leaderboard page per game |
| `app/pages/profile.vue` | Stats, achievements, change username or password, sign out everywhere, delete account |
| `app/composables/useApi.ts` | Every call: refreshes the session once on 401, reads `Retry-After` on 429 and shows "Try again in N seconds" |
| `app/composables/use{Mystery,Kitchen,Quiz}.ts` | One composable per game |
| `app/composables/useSfx.ts` | Sound effects made with the Web Audio API (no audio files), with a mute toggle that is remembered |
| `app/composables/useTutorial.ts` | Shows "How to play" the first time a player opens each game |

## Design choices

- **3D lobby, 2.5D games.** The lobby is the only WebGL scene. Game screens use layered CSS parallax, so they run on modest graphics cards and keep the Player installer small.
- **Neon retro look**, made for desktops and laptops first. The layouts stack into one column on narrow screens.
- **Reduced motion.** If the system asks for less motion, the parallax, flicker and lobby camera drift are turned off.
- **Achievements come from the server** (`/me/stats`), worked out from finished games the gateway recorded, so the page cannot award itself a badge.
