# Running the whole arcade with Docker

One command starts everything: the page, the gateway, the three games, PostgreSQL, Redis and a test mail inbox.

```
docker compose up --build
```

Open http://localhost:3100. Password-reset mail arrives at http://localhost:8025.
The first build takes about 9 minutes. Later starts take under a minute.

## Which model the games use

| `.env` | Games use |
|---|---|
| no `.env`, or `LLM_API_KEY` empty | the free practice model |
| `LLM_PROVIDER=fake` | the free practice model, even if a key is set |
| `LLM_PROVIDER`, `LLM_MODEL` and `LLM_API_KEY` set | the real model of any provider (costs money) |

Only the settings named in `docker-compose.yml` reach the containers. The `.env` file itself is never copied into an image (`.dockerignore`).

## What runs

| Service | Image | Published on | Notes |
|---|---|---|---|
| web | `docker/web.Dockerfile` (Node 24) | 127.0.0.1:3100 | the only address players need |
| gateway | `docker/service.Dockerfile`, `SERVICE=gateway` | not published | reached only by `web` |
| mystery, kitchen, quiz | same file, one image each | 127.0.0.1:8301–8303 | for `report.py` and checks; every game route needs the gateway's secret |
| postgres | `postgres:16-alpine` | 127.0.0.1:55432 | registered players |
| redis | `redis:7-alpine` | 127.0.0.1:56379 | rate limits, nothing saved to disk |
| mailpit | `axllent/mailpit` | 127.0.0.1:8025 (inbox), 1025 (SMTP) | catches reset emails; 1025 lets a gateway running outside Docker (Developer build) send to it |
| secrets | gateway image, runs once | — | creates the secrets, then exits |

Each game has its own image because the three AI frameworks need clashing package versions.

## Secrets

The first start creates three random secrets in the private `secrets` volume: the login-token key, the gateway-to-game secret and the database password. If `.env` sets `JWT_SECRET`, `INTERNAL_SECRET` or `DB_PASSWORD` the first time, those values are used instead. Services read them as files (`*_FILE` settings), so they never appear in `docker inspect` output.

## Hardening

- Every app container runs as a non-root user: uid 10001 for the Python services, `node` (uid 1000) for the page.
- All Linux capabilities are dropped (`cap_drop: ALL`) and `no-new-privileges` is set.
- Nothing runs privileged or on the host network, the Docker socket is not mounted, and no host folders are mounted.
- Ports are published only on 127.0.0.1, so other computers on the network cannot reach them.
- The gateway trusts `X-Forwarded-For` only from the `web` container.
- Plain HTTP on 3100 means cookies cannot be `Secure`. For real use, put HTTPS in front (see `proxy/Caddyfile` and SECURITY.md) and set `ARCADE_SITE_URL=https://...` and `ARCADE_COOKIE_SECURE=true` in `.env`.

## Logs

Every service writes one JSON object per line (see PRODUCTION.md). For a quick dashboard:

```
docker compose logs --no-color | python scripts/log_stats.py -
```

Docker keeps at most 5 × 10 MB of logs per container. The games also keep rotated files in their data volume (`/data/logs`, `LOG_DAYS` days).

## Starting again from nothing

```
docker compose down -v
```

This deletes the players, game saves and secrets. Use `docker compose down` without `-v` to keep them.

## Running beside the local dev servers

The Docker stack uses the same ports as the local dev servers (3100, 8301–8303). Stop one before starting the other, or move Docker to other ports (page on 13100) with the override in `docker/compose.alt-ports.yml`:

```
docker compose -p arcadetest -f docker-compose.yml -f docker/compose.alt-ports.yml up -d
```

## Checked on 2026-12-04

The stack was tested on the practice model as a separate project, beside the running dev servers:

- All 8 services were healthy, and `secrets` exited after "secrets ready".
- `scripts/scan_live.py` passed: 38 responses checked; no secrets, safe cookies, private headers.
- Through the page:
  - Registered, signed in, played one turn of each game, and read the leaderboards.
  - Asked for a reset email (it arrived in Mailpit) and signed out.
  - The new player was in PostgreSQL.
- The game ports answered `/health`. Game routes and `/internal/calls/...` returned 403 without the secret or with a wrong one.
- `id -u` was 10001 in the gateway and game containers, and 1000 in `web`.
- After `docker compose down` and `up`, the same player could still sign in, so the secrets and database survive a restart.
- No errors or tracebacks appeared in the logs.
