# Developing the AI Arcade (Developer build)

This guide is for someone who wants to change the code. If you only want to play, see README.md (the Player build).

## What you need

| Tool | Version | Check |
| :-- | :-- | :-- |
| Python | 3.11, 3.12 or 3.13 (we test on 3.12; CrewAI does not support 3.14 yet). Setup finds one by itself (`py -3.12` on Windows, `python3.12` on Linux), or set `ARCADE_PYTHON` | `py -0` (Windows), `python3 --version` |
| Node.js | current LTS (24), or 20+ | `node --version` |
| Docker | Docker Desktop (Windows) or Docker Engine with the compose plugin (Linux), running | `docker compose version` |
| Git | any recent | `git --version` |

A model API key is optional, and any provider works (the arcade is model agnostic). Without a key, every game uses the free practice model, so all tests and evals run with no key.

## Set up (once)

```
git clone https://github.com/<you>/ai-arcade.git
cd ai-arcade
```

Windows (PowerShell):

```powershell
.\scripts\setup.ps1
```

Linux:

```
sh scripts/setup.sh
```

Setup (`scripts/dev.py setup`) does this:

1. Checks the tools above.
2. Makes `.env` from `.env.example`, with developer defaults and fresh random secrets. It never touches an existing `.env`.
3. Makes one virtual environment per service in `.venvs/`. The three AI frameworks need clashing package versions, so they cannot share one.
4. Runs `npm ci` in `web/`.
5. Starts PostgreSQL (127.0.0.1:55432), Redis (127.0.0.1:56379) and Mailpit (inbox at http://localhost:8025, SMTP on 1025) in Docker.

To use a real model, set `LLM_PROVIDER` (for example `openai`, `anthropic`, `gemini`, `ollama`), `LLM_MODEL` and `LLM_API_KEY` in `.env`. Also set `PRICE_INPUT_PER_M` and `PRICE_OUTPUT_PER_M`, so the logs and report show cost. `LLM_PROVIDER=fake` forces the practice model even when a key is set. For a provider other than OpenAI, install its LangChain package in the mystery environment (for example `pip install langchain-anthropic`). See "Choosing a model provider" in README.md.

## Start, use, stop

| Do | Windows | Linux |
| :-- | :-- | :-- |
| Start everything | `.\scripts\start.ps1` | `sh scripts/start.sh` |
| See what is up | `python scripts\dev.py status` | `python3 scripts/dev.py status` |
| Stop | `.\scripts\stop.ps1` (add `--docker` to stop the databases too) | `sh scripts/stop.sh` |

Start runs the gateway (8300), the three games (8301–8303) with auto-reload, and the Nuxt dev server.
Open **http://localhost:3100**. Reset emails land in **http://localhost:8025**.
Each process writes to `var/logs/<name>.console.log`. The structured logs are in `var/logs/<service>.log` (`python scripts/log_stats.py` summarises them).

To run the whole thing in containers instead (as the grader does): `docker compose up --build`. See DOCKER.md.

## Test (before every pull request)

```
python scripts/dev.py test
```

This runs every suite with its own environment (gateway, mystery, kitchen, quiz, then `tests/` for shared code, the report, the evals and the Player build). It then runs the eval gate on the practice model. It prints PASS, or FAIL with the parts that failed, and exits 1 on failure. CI (`.github/workflows/ci.yml`) runs the same on every push and pull request.

More checks:

| What | Command |
| :-- | :-- |
| One suite | `cd mystery` then `..\.venvs\mystery\Scripts\python -m pytest -q` (Linux: `../.venvs/mystery/bin/python -m pytest -q`) |
| Evals with the real model (costs a little) | `python evals/run.py --model real` |
| Cost and latency report (20 games each, costs money) | `python report.py --runs 20 --yes` |
| Security scan of a running arcade | `python scripts/scan_live.py --base http://localhost:3100` |
| Attack demos (before/after) | `python scripts/attack_demos.py mystery` |
| One game's trace | `python scripts/show_trace.py <game id>` |

## Folder map

| Path | What is in it |
| :-- | :-- |
| `web/` | Nuxt 4 app: pages, components, `server/api/[...path].ts` (the only route to the back end) |
| `gateway/` | Accounts, JWT, rate limits, budgets, leaderboards, forwarding to games (`main.py`, `security.py`, `limits.py`, `games.py`) |
| `mystery/` | Midnight Mansion: LangChain + LangGraph (`graph.py`, `games.py`, `case.py`, case files in `data/`) |
| `kitchen/` | Fridge Wars: CrewAI (`crew.py`, `jobs.py`, `rules.py`) |
| `quiz/` | Quiz Showdown: Google ADK (`quiz_agents/`, `engine.py`, `rules.py`) |
| `shared/` | Settings (`arcade.py`), practice model, model-call recorder, traces, JSON logs, service helpers |
| `evals/` | Eval cases per game, runners, `run.py` (the gate), results |
| `reports/` | Cost and latency report (section 7) |
| `player/` | Player build: `launcher.py` (window and first-run pop-up), `web_server.py`, `build.py`, installer scripts |
| `docker/`, `docker-compose.yml` | Container images and the whole-system stack |
| `proxy/` | Caddy HTTPS front (SECURITY.md) |
| `scripts/` | `dev.py` (setup/start/test/stop), scans, demos, log dashboard |
| `tests/` | Tests for shared code, the report, the eval gate and the Player build |
| `.github/workflows/` | `ci.yml` (tests and evals), `release.yml` (installers on a version tag) |

Every service has its own `requirements.txt` and `tests/`. ARCHITECTURE.md shows how a click travels through all of this.

## How to add a game

Say the new game is `trivia` on port 8304:

1. **Service.** Make `trivia/` like `quiz/`, with `main.py`, `requirements.txt` and `tests/`. In `main.py`:
   - Call `logs.setup("trivia")`.
   - Add `request_context` as middleware.
   - Protect every route with `Depends(from_gateway)`, which checks the secret and gives you the player's Game ID.
   - Register `app.get("/internal/calls/{trace_id}")(model_calls)`.

   Make every model call through code that calls `recorder.record(...)`, so tokens, cost and the daily budget work. Give the practice model (`shared/fake_model.py`) answers for every step, so tests need no key.
2. **Gateway.**
   - Add the game to `GAMES` in `gateway/games.py`, with its URL setting (`TRIVIA_URL`), its routes, and which routes start a game (`new`) or use the model (`model`).
   - Add its ranking rule to the leaderboard code.
3. **Allow-lists.** Add `trivia` to the `games/(mystery|kitchen|quiz)` patterns in `web/server/api/[...path].ts` and `player/web_server.py`. `tests/test_player.py` checks that they match.
4. **Page.** Add `web/app/pages/games/trivia/index.vue` and a lobby card.
5. **Harness and evals.**
   - Add rows to `HARNESS.md`.
   - Add at least 20 cases to `evals/cases/trivia.json`, with attacks.
   - Add a runner in `evals/runners/trivia.py`, and add the game to `GAMES` in `evals/run.py`.
6. **Running it.** Add the service to:
   - `SERVICES` in `scripts/dev.py`.
   - `SERVICES`, `PREFERRED_PORTS` and `DEV_ENVS` in `player/launcher.py`.
   - `SERVICES` in `player/build.py`.
   - `docker-compose.yml`.
   - `arcade.json`.
   - `report.py` (a scenario and `EXPECTED_CALLS`).
7. Run `python scripts/dev.py test`, and play it once with the real model.

## Working together

**How to join:** fork the repository and open a pull request, or ask to be added as a collaborator.

The rules:

1. **Work on a branch**, such as `git switch -c fix-quiz-timer`. Never push straight to `main`: changes arrive by pull request. The repository owner turns on branch protection for `main` (Settings → Branches), requiring the "Tests and evals" check.
2. **Run `python scripts/dev.py test` before every pull request.** It must print PASS. CI runs it again and blocks the merge on failure. A failed safety (attack) eval case always blocks.
3. **Never commit `.env`**, keys, databases, logs or `reports/` scratch runs (`.gitignore` covers them). Before pushing, search for a key: `git log -p | findstr sk-` (Windows) or `git log -p | grep sk-` (Linux). A leaked key must be **revoked** at the provider; deleting it from Git is not enough.
4. **Code decides, the model talks.** Scores, wins, allergy checks and limits are decided in code and tested. The model's text never decides an outcome.
5. **Every rule has a test**, and every model-facing change keeps the evals at their thresholds. If you change a prompt or the model, re-run `python evals/run.py --model real`. Re-run the cost report too (`report.py --label <name> --compare`).
6. **Never log** passwords, tokens, keys, emails, secret answers or prompts. Use `logs.info(...)` and trace events; `shared/logs.py` scrubs as a second line of defence.
7. Keep pull requests small and say what you tested.

## Making the Player build

Push a version tag, and `.github/workflows/release.yml` builds both installers, each on its own system. It installs them, plays one step of each game with the practice model, and attaches them to the GitHub Release:

```
git tag v1.0.1
git push origin v1.0.1
```

To build one locally (on the matching system; Windows also needs Inno Setup 6):

```
python player/build.py --target windows
python3 player/build.py --target linux
```

Output goes to `dist/`, or to `~/ai-arcade-build/dist` when the code sits in a synced folder such as OneDrive. To try the launcher from source without building: `python player/launcher.py --headless --practice --check` (uses pages from `nuxi generate`).

Bump `player/VERSION` with each release. The player's data lives outside the install folder, so an update keeps their players and settings.

## Troubleshooting

| Problem | Fix |
| :-- | :-- |
| `start` says a port is busy | Something else is on 3100 or 8300–8303 (perhaps an old `start`, or a Docker stack). Run `scripts/stop`, or `docker compose down`. |
| Gateway cannot reach PostgreSQL | `docker compose ps` should show postgres healthy. `DB_PORT` in `.env` must be `55432`. |
| Login works but reset mail never arrives | Mailpit must be up (http://localhost:8025), with `SMTP_HOST=localhost` and `SMTP_PORT=1025` in `.env`. |
| `password authentication failed` after changing `DB_PASSWORD` | The database keeps its first password. Change it back, or start again with `docker compose down -v` (this deletes local players). |
| A game says the key was refused | Check `LLM_PROVIDER`, `LLM_MODEL` and `LLM_API_KEY` in `.env` belong to the same provider, or set `LLM_PROVIDER=fake`. |
| CrewAI or ADK import errors | That service's environment is incomplete. Delete `.venvs/<service>` and run setup again. |
