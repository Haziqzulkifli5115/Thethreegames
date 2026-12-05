# Architecture

AI Arcade is one Nuxt 4 page, one FastAPI gateway, and three FastAPI game services. Each game uses a different AI framework.
The browser only ever talks to the page. The page only talks to the gateway. Only the gateway talks to the games.

## Diagram

```mermaid
flowchart LR
    B["Browser<br/>(no JWT in JS, HttpOnly cookies)"] -->|"/api/* only"| N["Nuxt 4 server :3100<br/>allow-list proxy"]
    N -->|allowed paths| G["Gateway :8300<br/>accounts · JWT · rate limits · budgets · leaderboards"]
    G --> P[("PostgreSQL<br/>players · sessions · results")]
    G --> R[("Redis<br/>rate-limit counters · daily token budget · revoked tokens")]
    G --> M["Mailpit / SMTP<br/>reset links"]
    G -->|"X-Internal-Secret · X-Player-Id · X-Request-Id"| MY["Midnight Mansion :8301<br/>LangChain + LangGraph"]
    G --> KI["Fridge Wars :8302<br/>CrewAI"]
    G --> QU["Quiz Showdown :8303<br/>Google ADK"]
    MY & KI & QU -->|"key stays here"| L["Any model provider (LLM_PROVIDER)<br/>or the practice model"]
```

```
Browser ──/api/*──▶ Nuxt :3100 ──allowed──▶ Gateway :8300 ──secret + Game ID + request ID──▶ Game :8301/8302/8303 ──▶ Model
                                              │  │  │
                                     PostgreSQL  Redis  SMTP
```

| Part | Folder | Holds | Never holds |
| :-- | :-- | :-- | :-- |
| Page | `web/` (Nuxt 4, `ssr: false`) | The screens; `server/api/[...path].ts` is the only way to the back end | The JWT, the model key, the internal secret |
| Gateway | `gateway/` | Accounts (argon2 hashes), JWT and refresh cookies, rate limits, the daily AI budget, leaderboards, password resets | The model key, game rules |
| Games | `mystery/`, `kitchen/`, `quiz/` | Game rules and state, model calls, traces | Passwords, emails, the JWT secret |
| Shared | `shared/` | Settings, practice model, model-call recorder, traces, JSON logs | — |

In the **Player build**, the same code runs with SQLite in the player's folder, rate limits in memory (`REDIS_URL=memory://`), and `player/web_server.py`. The page server serves the generated Nuxt pages and the same `/api` allow-list, so no Node is needed (`player/launcher.py` starts it all).

## One click, all the way: "ask the butler where he was"

1. **Browser → Nuxt.** `useMystery.ts` calls `api('games/mystery/games/<id>/ask', {body})`, which is `fetch('/api/games/mystery/games/<id>/ask')` with `credentials: 'same-origin'`. The browser attaches the `arcade_access` and `arcade_refresh` cookies itself (`HttpOnly`, `SameSite=Lax`, and `Secure` behind HTTPS). Page JavaScript cannot read them.
2. **Nuxt allow-list.** `web/server/api/[...path].ts` checks the method and path against its list: `POST games/(mystery|kitchen|quiz)/[a-z0-9/]{1,80}` passes, while `internal/...`, `..` and unknown paths get `404 not_found`. It overwrites `X-Forwarded-For` with the real visitor address, so a browser cannot fake one. It forwards the request with the cookies to the gateway, and removes `server` and `x-powered-by` from the reply.
3. **Gateway: who is this?** The `request_log` middleware creates the request ID (`req_…`). `play()` reads `arcade_access` and checks the JWT in `security.read_token`: HS256 only, `exp`, `iat`, `sub` and `jti` required, `jti` not revoked, and the token version matching the player's (so "sign out everywhere" and a password change end old tokens).
4. **Gateway: may they?** `games.route_for` accepts only known game paths. A model action then goes through `apply_limits`:
   - 30 actions a minute per player (Redis sliding window), and 10 new games an hour.
   - The daily AI budget (200,000 tokens) must not be spent.
   - The body must be under 16 KB.
5. **Gateway → game.** It forwards to `http://127.0.0.1:8301/games/<id>/ask` with three headers:
   - `X-Internal-Secret`, which the game checks with `hmac.compare_digest`.
   - `X-Player-Id`, the Game ID such as `TQ-AB12CD34`, never the email.
   - `X-Request-Id`, so every log line of this click shares it.

   The game checks that the player owns game `<id>`. A wrong owner gets a 404, so nobody can play or read someone else's game.
6. **Game → model.** Mystery cleans the question, wraps it in `<detective>` tags, and the LangGraph graph calls the model: the real one, or the practice model when `LLM_PROVIDER=fake`. The call has a 30 s timeout and 1 retry, and stops at 20,000 tokens per game. Each call is recorded (step, tokens, latency, cost) to the trace and the JSON log. Code, not the model, decides the outcome of the game.
7. **Back.** The game answers with the new game view. Its `X-Tokens-Used` header says how many tokens this player's calls used.
   - The gateway adds those tokens to the daily budget.
   - If the game just finished, the gateway saves one result row per finished game, which feeds the leaderboard. A page can never post a score.
   - It returns the JSON with `X-Request-Id` to Nuxt, which returns it to the browser.
   - The page shows the suspect's line.

Mystery questions can also stream: with `{"stream": true}`, the gateway passes the game's NDJSON lines through as they arrive.
Kitchen orders are background jobs: `POST orders` returns `202` at once, and the page polls `GET orders/<id>`.

## When something goes wrong: what the player sees

| What happens | Where it is caught | Reply | What the page shows |
| :-- | :-- | :-- | :-- |
| Signed out, or the access token expired | Gateway `read_token` | `401 signed_out` | `useApi.ts` quietly calls `auth/refresh` once (rotating refresh token) and retries. If that fails, it goes to `/login`. |
| Too many clicks or logins | Gateway `limits.take` / `limits.check` | `429` with `Retry-After` | "Too many tries. Please wait a moment. Try again in N seconds." |
| Daily AI budget spent | `limits.check_model_budget` | `429` with `Retry-After` until midnight | "You have used today's AI budget. Come back tomorrow." |
| Game's own limit (12 questions, 20,000 tokens, one dish at a time) | The game, in code | `409` (`budget_spent`, `busy`, …) | The game's message; the accusation still works |
| Path not on the list | Nuxt allow-list / gateway `route_for` | `404 not_found` | "That page does not exist." |
| Bad or too-long input | Pydantic / game cleaning / `MAX_BODY` | `422 bad_input` / `413 too_big` | "Check the fields you sent." / "That message is too long." |
| Model slow | The game's model timeout (30–60 s), then gateway 90 s | `504 game_slow` | "Midnight Mansion is taking too long. Please try again." |
| Game down | Gateway cannot connect within 3 s | `503 game_down` | "… is resting right now. Please try again in a minute." |
| Game sends nonsense or refuses the secret | Gateway | `502 game_error` | "… sent a reply we could not read. Please try again." |
| Gateway down | Nuxt `proxyRequest` fails | `503 gateway_down` | "The arcade server is not answering." |
| Browser offline | `fetch` throws | — | "Cannot reach the arcade server. Check that it is running." |

Every reply is `{"error": {"code", "message"}}`, with no stack traces or framework details. Every one is logged with its request ID (PRODUCTION.md §9.3).

## Endpoints

### Page (browser → Nuxt → gateway): the allow-list

| Method | Path under `/api/` | Gateway does |
| :-- | :-- | :-- |
| GET | `health` | `{"status","service","password_reset"}`; the login page shows "Password reset is off" when there is no mail |
| POST | `auth/register` | Checks email, username and password rules; argon2 hash; sets cookies; `201` |
| POST | `auth/login` | Generic "Email or password is wrong."; 5 tries per 15 min per IP and email |
| POST | `auth/refresh` | Rotates the refresh token (reuse ends the whole family) |
| POST | `auth/logout`, `auth/logout-all` | Revokes this token / every session |
| POST | `auth/forgot` | Always the same reply; mails a 30-minute, single-use link (token after `#`) |
| POST | `auth/reset` | New password; ends all sessions |
| GET | `me`, `me/stats` | Username, Game ID, role, tokens left today; per-game stats |
| POST | `me/password`, `me/username`, `me/delete` | Need the current password |
| GET | `leaderboard/{mystery,kitchen,quiz}` | Top players and your rank, one board per game |
| GET/POST | `games/{game}/…` | Forwarded to the game (below) after the JWT, path and limit checks |

### Games (gateway → game, needs `X-Internal-Secret` and `X-Player-Id`)

| Game | Method and path | Kind |
| :-- | :-- | :-- |
| Midnight Mansion :8301 | `GET case` · `POST games` · `GET games/{id}` · `POST games/{id}/ask` · `…/search` · `…/files` · `…/accuse` · `…/confirm` | ask, search, files and confirm use the model |
| Fridge Wars :8302 | `GET allergens` · `POST orders` (202, background job) · `GET orders/{id}` | an order runs the crew |
| Quiz Showdown :8303 | `GET topics` · `POST games` · `GET games/{id}` · `POST games/{id}/answer` · `…/next` | each round runs the panel |
| All three | `GET health` (no secret) · `GET internal/calls/{trace_id}` | the second is for `report.py` only; the gateway never forwards it |

The games listen on 127.0.0.1, or on the private Docker network. Even when reached directly, every route except `/health` returns 403 without the secret.

## Where to read more

| Topic | File |
| :-- | :-- |
| What the model may and may not do, and the attacks we tested | `HARNESS.md` |
| HTTPS, private traffic, the response scan | `SECURITY.md` |
| Logs, monitoring, budgets, alerts | `PRODUCTION.md` |
| Cost and latency | `reports/cost_report_2026-12-04.md` |
| Evals | `evals/README.md` |
| Running it | `README.md` (players), `DEVELOPING.md` (developers), `DOCKER.md` |
