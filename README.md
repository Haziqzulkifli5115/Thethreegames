# AI Arcade

Three AI games behind one sign-in, played from one web page on your own computer:

- **Midnight Mansion**: a detective game. Question the suspects, search the rooms, read the case files, then name the killer and the weapon.
- **Fridge Wars**: a cooking show. List your leftovers and allergies; a team of AI chefs cooks, checks and judges a dish.
- **Quiz Showdown**: a quiz show. You answer the same question as three AI contestants, against the clock.

Each game has its own leaderboard. The arcade is **model agnostic**: it works with any model provider you choose (OpenAI, Anthropic, Google Gemini, Mistral, Groq, DeepSeek, xAI, a local Ollama model, and more). You pick the provider and model in settings, never in code. You need your own API key, and a game costs well under a cent (see [What it costs](#what-it-costs)).

See [Choosing a model provider](#choosing-a-model-provider).

## Play it (Player build)

You need nothing installed first: no Python, Node, Docker or terminal. The installer brings everything with it.

### 1. Download

Open the repository's **Releases** page and download the file for your computer:

| Computer | File |
| :-- | :-- |
| Windows 10 or 11 (64-bit) | `AI-Arcade-1.0.0-windows-x64-setup.exe` (about 420 MB) |
| Linux (64-bit Intel/AMD) | `AI-Arcade-1.0.0-linux-x64.run` (about 550 MB) |

Each file has a `.sha256` file next to it, if you want to check your download is complete. On Windows, run `Get-FileHash <file>` in PowerShell; on Linux, run `sha256sum <file>`. Then compare the result with the `.sha256` file.

### 2. Install

**Windows.** Double-click the setup file. If Windows shows "Windows protected your PC" (the installer is not code-signed), click **More info**, then **Run anyway**. It installs for your user only, so it does not ask for an administrator password. Tick "Create a desktop icon" if you want one.

**Linux.** In a terminal, in the folder you downloaded to:

```
sh AI-Arcade-1.0.0-linux-x64.run
```

It installs for your user only (no `sudo`) and adds **AI Arcade** to your applications menu. You can also start it with `~/.local/share/ai-arcade-app/ai-arcade`.

### 3. First run: the settings pop-up

Open **AI Arcade** from the Start menu or the applications menu. The first time, a pop-up asks for:

| Field | What to put |
| :-- | :-- |
| Model provider | Pick yours from the list: `openai`, `anthropic`, `gemini`, `mistral`, `groq`, `deepseek`, `xai` or `ollama` |
| API key (required, not for Ollama) | Your key from that provider. Click **Test key**: "The key works" means you are ready |
| Model name | The model's name exactly as your provider writes it |
| Base URL (optional) | Only for an OpenAI-compatible server or an Ollama on another computer |
| Model | Leave it as it is (`gpt-6-luna`) unless you know you want another |
| Email (optional) | Only needed if you want **Forgot password** to work. Gmail, Outlook, Hotmail, Live, Yahoo and iCloud are recognised |
| Email app password | An *app password* from your email provider's security settings, not your normal password. Click **Test email** to check it |
| SMTP server | Leave empty for the providers above; otherwise type it, e.g. `smtp.example.com:587` |

Click **Save and start**. Your key and email are saved only on your computer, in your own settings file. They are never sent anywhere except to your chosen model provider and your mail provider. You can change them later with **Settings...** in the launcher window.

If you leave the email empty, the sign-in page says "Password reset is off". Everything else works.

### 4. Play

Your browser opens the arcade at a local address (usually `http://127.0.0.1:3100`). If it doesn't, click **Open the arcade** in the launcher window.

1. **Create an account**: an email, a username (3 to 20 letters, numbers or `_`) and a password of at least 10 characters. The page shows the rules and ticks them as you type. Accounts live only on your computer.
2. **Pick a game** in the lobby: click a cabinet, or use the cards below it. Each game shows "How to play" the first time.
3. **Back to games** returns to the lobby without signing you out. Each game's leaderboard is on its screen and on its own page.
4. Your **profile** page has your stats, and lets you change your username or password, sign out everywhere or delete your account.

**To stop**, click **Stop and quit** or close the launcher window. That stops every game.

### Updating and uninstalling

- **Update**: run the newer installer. Your players, results and settings are kept.
- **Uninstall on Windows**: Settings → Apps → AI Arcade → Uninstall.
- **Uninstall on Linux**: `sh AI-Arcade-1.0.0-linux-x64.run --uninstall`.

Uninstalling keeps your data. To remove it too, delete the data folder:

| | Program | Your data (accounts, results, settings, logs) |
| :-- | :-- | :-- |
| Windows | `%LOCALAPPDATA%\Programs\AI Arcade` | `%APPDATA%\AI Arcade` |
| Linux | `~/.local/share/ai-arcade-app` | `~/.local/share/ai-arcade` |

## Troubleshooting

| What you see | What to do |
| :-- | :-- |
| "Windows protected your PC" | The installer is not code-signed. Click **More info**, then **Run anyway** |
| Test key says "The key was refused." | The key is wrong, revoked, has no credit, or belongs to a different provider than the one picked. Make a new key with your provider and paste it again |
| Test key says "Could not reach the model service." | Check the internet connection, or a firewall or proxy that blocks your provider's address. For Ollama, check that Ollama is running |
| Test email says "The mail account refused the password." | Use an *app password* (Google: Account → Security → App passwords; Microsoft: Security → Advanced security options). Your normal password will not work |
| Test email says "Unknown mail provider" | Type your provider's SMTP server and port in the SMTP server field, e.g. `smtp.example.com:587` |
| The launcher says "A game did not start." | Open the `logs` folder inside your data folder (table above). The `<game>.console.log` file shows why. Then quit and open AI Arcade again |
| The browser did not open | Click **Open the arcade** in the launcher window, or open the address it shows |
| Opening AI Arcade again only opens a browser tab | It is already running: the launcher window is open somewhere (check the taskbar). Only one copy runs at a time |
| "Try again in N seconds" | You hit a limit that protects your key: 5 wrong passwords in 15 minutes, 30 game actions a minute, 10 new games an hour. Wait the time shown |
| "You have used today's AI budget. Come back tomorrow." | Each player may use 200,000 model tokens a day (about 50 mixed games), so a mistake can't run up your bill. It resets at midnight UTC |
| A game is slow | Fridge Wars takes about 11 seconds to cook a dish, because four AI agents work on it in turn; the screen lists each step as it happens. If a game takes too long it says "… is taking too long. Please try again." |
| Forgot password sends nothing | It only works if you added an email in the settings pop-up. For safety the page always says "If that email has an account, a link is on its way", whether or not the email has an account |
| Another program already uses port 3100 | Nothing to do: the launcher picks a free port by itself. Use the address the launcher shows |

## Choosing a model provider

The arcade is model agnostic. Each game reaches the model through its framework's own provider-neutral layer, so switching provider is a settings change, not a code change:

| Game | Framework | How it reaches any provider |
| :--- | :--- | :--- |
| Midnight Mansion | LangChain + LangGraph | `init_chat_model(model, model_provider=...)` |
| Fridge Wars | CrewAI | `LLM(model="<provider>/<model>")` |
| Quiz Showdown | Google ADK | `LiteLlm(model="<provider>/<model>")` |

All three read the same four settings (in `.env`, or in the Player build's first-run window):

| Setting | Example | Meaning |
| :--- | :--- | :--- |
| `LLM_PROVIDER` | `openai`, `anthropic`, `gemini`, `mistral`, `groq`, `deepseek`, `xai`, `ollama`, `fake` | Which provider. `fake` is the free practice model. Any other LiteLLM provider name also works for the kitchen and quiz |
| `LLM_MODEL` | the model name from your provider | Exactly as the provider writes it |
| `LLM_API_KEY` | your key | Not needed for `ollama` or `fake` |
| `LLM_BASE_URL` | `http://127.0.0.1:11434` | Optional: a self-hosted Ollama or an OpenAI-compatible server |

Also set `PRICE_INPUT_PER_M` and `PRICE_OUTPUT_PER_M` from your provider's pricing page, so logs and the cost report show the right cost. `LLM_REASONING_EFFORT` is sent only to OpenAI reasoning models. The older `OPENAI_*` setting names still work.

**What stays the same whatever the model:** every rule that decides an outcome (who is guilty, allergies, scores, limits, timers) is plain Python, so changing provider can change the wording of replies but never who wins. After changing provider or model, run `python evals/run.py --model real` and re-run the cost report: providers behave and charge differently. Mystery needs that provider's LangChain package installed in its environment (`langchain-openai` is included; for example `pip install langchain-anthropic` or `langchain-google-genai`).

## What it costs

Measured from 20 real games of each game on 2026-12-04, with `gpt-6-luna` at $0.10 per million input tokens and $0.50 per million output tokens. Full details are in [reports/cost_report_2026-12-04.md](reports/cost_report_2026-12-04.md).

| Game | Model calls per game | Cost per game (average) | Per 1,000 games | Time per game (average) |
| :-- | :-- | :-- | :-- | :-- |
| Midnight Mansion | 5 | $0.000259 | $0.26 | 7.8 s of model time |
| Fridge Wars | 3 | $0.000445 | $0.45 | 11.2 s |
| Quiz Showdown | 30 | $0.001405 | $1.41 | 23.9 s |
| **All three, mixed** | 12.7 | **$0.000703** | **$0.70** | 14.3 s |

**The average game costs $0.000703, about 0.07 of a cent, so 1,000 games cost about $0.70.** None of the 760 model calls failed or needed a retry.

Quiz Showdown costs the most: five agents answer each of five questions. After the report I passed a low reasoning setting to the quiz's model calls, as the other two games already did, and re-measured it with 20 more games. A quiz game fell to $0.001214 (-14%) and the mixed average to about **$0.000639 per game ($0.64 per 1,000)**. The change is kept.

## The three games

**The rule in every game: the model writes the words, plain Python decides the outcome.** Who is guilty, whether an allergen is present, whether a dish may be served, which answer is right, the scores and the limits are all decided by code. [HARNESS.md](HARNESS.md) proves each one with a test and an attack.

### Why each framework

| Game | Framework | Why this framework |
| :-- | :-- | :-- |
| Midnight Mansion | LangChain + LangGraph | A case is one long, stateful conversation. LangGraph gives a typed state that every node updates (history, clues, questions left), with a router to one node per action. A SQLite checkpointer saves the case after every step, so a refresh or restart does not lose it. Its `interrupt` pauses the graph for "Are you sure?" before an accusation and resumes the same game. Those three needs are exactly what LangGraph is built around |
| Fridge Wars | CrewAI | The game is a team with job titles: pantry inspector, chef, nutritionist and critic. CrewAI's agents with roles, plus its Flow (`@start`, `@router`, `@listen`), map one-to-one onto inspect → cook → judge → serve or refuse. The "redo at most twice" loop is a router that code controls. Pydantic output shapes let code validate every agent's answer |
| Quiz Showdown | Google ADK | Each round fans out to five agents at once (fact checker, host and three contestants), then joins their answers. ADK's workflow, with a start node fanning out to the five and a `JoinNode`, does that in parallel. Each agent runs in a fresh session, so it sees only the question, never the answer key or the other agents. `adk web` shows the agents working while you build |

### Leaderboard rules

Each game has its own board: top 10 by username and Game ID (never an email), plus your own rank. Only the server records results, once per finished game, so the page cannot post a score.

| Game | Ranking rule | Why |
| :-- | :-- | :-- |
| Midnight Mansion | Most cases solved, then fewest questions used | Solving is the goal; solving with fewer questions shows better deduction. Ties go to whoever got there first |
| Fridge Wars | Highest total critic score for served dishes, then fewest redos | Only served dishes count, so a refused or unsafe dish earns nothing. Fewer redos means the dish was right the first time |
| Quiz Showdown | Most total points across finished games, then most games finished | Each correct answer given before the round's timer ends earns 10 points. Counting only finished games stops a player from quitting a bad game to protect their score |

## Accounts and security, in short

- **Passwords** are hashed with Argon2 (a random salt for each), never stored, logged or returned. There is one error for "wrong email or password", with the same response time either way.
- **Sessions** use a 15-minute JWT in an HttpOnly, SameSite cookie, with a refresh token that rotates on each use. Sign out everywhere and password reset revoke every session.
- **Forgot password** sends a single-use link that is valid for 30 minutes; only a hash of its token is stored.
- **Optional extra (section 4.1): not built.** There is no email verification link and no authenticator-app (TOTP) step. An account works as soon as it is created.
- **Rate limits are enforced on the server**, which answers 429 with `Retry-After`. In the Developer build and Docker they are kept in **Redis**, shared by all workers. In the **Player build they are kept in memory**, which is correct there because the gateway is a single process.
- **Private traffic.** The delivered system runs behind Caddy 2.11.9 with HTTPS, a redirect from HTTP to HTTPS, and HSTS. The game services listen on `127.0.0.1` only and need an internal secret. In the Player build everything stays on `127.0.0.1` on your own computer. See [SECURITY.md](SECURITY.md).

## Run it from the code (developers)

The full guide is [DEVELOPING.md](DEVELOPING.md); how the parts fit together is [ARCHITECTURE.md](ARCHITECTURE.md). In short:

You need Python 3.11, 3.12 or 3.13 (CrewAI does not support 3.14 yet), Node.js LTS and Docker.

```
git clone <this repository> && cd ai-arcade
```

| | Windows (PowerShell) | Linux / macOS |
| :-- | :-- | :-- |
| Set up once | `.\scripts\setup.ps1` | `sh scripts/setup.sh` |
| Start everything | `.\scripts\start.ps1` | `sh scripts/start.sh` |
| Stop | `.\scripts\stop.ps1` | `sh scripts/stop.sh` |

Setup makes `.env` from [.env.example](.env.example) with fresh random secrets (it never overwrites yours). It also makes one virtual environment per service and starts PostgreSQL, Redis and Mailpit in Docker. Set `LLM_PROVIDER`, `LLM_MODEL` and `LLM_API_KEY` in `.env` for any provider, or leave `LLM_PROVIDER=fake` to play free with the practice model. The page is at http://localhost:3100. Reset emails arrive in Mailpit at http://localhost:8025.

**The whole system in Docker, with one command** ([DOCKER.md](DOCKER.md)):

```
docker compose up --build
```

**Over HTTPS** (for the transport test), with the arcade running: `proxy\bin\caddy.exe run --config proxy/Caddyfile --adapter caddyfile`, then open https://localhost.

**Tests and the eval gate:**

```
python scripts/dev.py test          # every test suite, then the eval gate
python evals/run.py --model fake    # pass or fail, free and repeatable
python report.py --runs 20 --yes    # the cost and latency report (uses your real key: a few cents)
```

## What each file does

| Path | What it is |
| :-- | :-- |
| `web/` | The Nuxt 4 app: sign-in, the 3D lobby, the three game screens, the leaderboards and the profile. `web/server/api/[...path].ts` is the only way the browser reaches the backend. It forwards an allow-list of paths to the gateway and keeps the cookies HttpOnly. See [web/README.md](web/README.md) |
| `gateway/` | FastAPI gateway: accounts (`accounts.py`), JWT and cookies (`security.py`), rate limits and the daily budget (`limits.py`), reset emails (`mailer.py`), forwarding to the games and the leaderboards (`games.py`), settings (`config.py`), database (`db.py`) |
| `mystery/` | Midnight Mansion (LangGraph): the graph (`graph.py`), saved games (`games.py`), case file search (`case_search.py`), the secret solution that only the judge reads (`case.py`, `data/`) |
| `kitchen/` | Fridge Wars (CrewAI): the flow (`flow.py`), the agents (`crew.py`), allergy and serving rules in plain code (`rules.py`), background cooking jobs (`jobs.py`) |
| `quiz/` | Quiz Showdown (Google ADK): the agents (`quiz_agents/agent.py`), the panel run (`panel.py`), rounds, timer and scoring (`engine.py`, `rules.py`) |
| `shared/` | Code that every service uses: settings (`arcade.py`), the practice model (`fake_model.py`), JSON logs (`logs.py`), traces (`tracing.py`), token and cost recording (`recorder.py`), the internal-secret check (`service.py`) |
| `player/` | The Player build: the launcher and first-run pop-up (`launcher.py`), the page server (`web_server.py`), the build script for both installers (`build.py`), and the Windows (`windows/arcade.iss`) and Linux (`linux/install.sh`) installers |
| `scripts/` | `dev.py` with the setup, start, stop and test wrappers; `log_stats.py` (log dashboard and alerts); `scan_live.py` (scans every response for secrets); `attack_demos.py` (the harness attacks, before and after); `show_trace.py` |
| `evals/` | The evaluation harness: `run.py`, the cases (`cases/<game>.json`, at least 20 per game with attacks), the runners, and the results (`results/`). See [evals/README.md](evals/README.md) |
| `report.py`, `reports/` | Cost and latency report: plays 20 games of each, then writes `cost_report_<date>.md` and `.csv` and `summary.json` |
| `proxy/Caddyfile` | The HTTPS front door: Caddy 2.11.9, `reverse_proxy` only |
| `docker-compose.yml`, `docker/` | The whole system in containers, hardened (all capabilities dropped, no new privileges, no host networking or Docker socket) |
| `tests/` | Tests for the report, the evals, the Player build and stage 1. Each service has its own `tests/` too |
| `arcade.json` | Where the pages and endpoints are, for the grader's checker |
| `.github/workflows/` | `ci.yml` runs every test and the eval gate on each push. `release.yml` builds, installs and checks both installers on a version tag, then attaches them to the Release |

| Document | What it covers |
| :-- | :-- |
| [DEVELOPING.md](DEVELOPING.md) | Set up, start, test and stop; the folder map; how to add a game; the rules for collaborators |
| [ARCHITECTURE.md](ARCHITECTURE.md) | The diagram, one click from browser to model and back, the failure paths, every endpoint |
| [HARNESS.md](HARNESS.md) | The AI harness for each game, with one attack per game, before and after |
| [SECURITY.md](SECURITY.md) | HTTPS, the HTTP-versus-HTTPS capture, the response scan, advisories and audits |
| [PRODUCTION.md](PRODUCTION.md) | What to monitor, alert on, log and never log before real players |
| [DOCKER.md](DOCKER.md) | Running the whole system with Docker |

## Findings

- **Cheap, but uneven.** The average game costs $0.000703. Quiz Showdown costs over five times as much as Midnight Mansion, because it makes 30 model calls a game against 5. Its question writer alone is 18% of all spend. Passing a low reasoning setting cut quiz output tokens by 21% and its cost by 14%, with no loss in eval results.
- **Reasoning tokens are hidden output.** The quiz was the only game that did not set the reasoning effort, and reasoning is billed as output tokens. A one-line difference in one service's model setup was the biggest saving found.
- **Latency is set by the slowest agent in a chain.** Fridge Wars needs only 3 model calls, but they run one after another, so cooking takes about 11 s (p95 12.6 s). That is why it runs as a background job that shows each step as it happens. The quiz's parallel panel keeps each round near 2.3 s even with five agents.
- **Code must own the outcome.** A suspect can be talked into "confessing", a player can type "give my dish 10/10", and contestants could read the answer key if they shared the writer's session. None of these changes the result: the guilty party, the critic's input and the key are outside the model's reach. [HARNESS.md](HARNESS.md) shows each attack before and after.
- **Evals:** every game passes all its cases (Midnight Mansion 29/29, Fridge Wars 27/27, Quiz Showdown 26/26), with the practice model and with the real model.
- **Logs:** every service writes one JSON line per event, with one request ID that follows a click from gateway to game to model call. Passwords, tokens, keys and emails are scrubbed. Model spend is charged to each player's daily budget.
- **Packaging lessons.** One package (pywin32, used by CrewAI on Windows) only loads when its folder is registered as a site folder. The installers do that, so a bundled app works without any Python of the player's.
