# Production readiness (brief section 9)

This file covers what the arcade already does before real players arrive, and what is still a plan.
"Built" means it is in the code and tested. "Plan" means it is not built yet: the steps are written out.

## 9.1 Evaluation in production

| Item | Why | What we have | Where |
| :-- | :-- | :-- | :-- |
| Run the eval harness in CI on every change | Stops a prompt or model change from breaking a rule silently | **Built.** `.github/workflows/ci.yml` runs on every push to `main` and every pull request. It builds one environment per service, runs every test suite, then `python evals/run.py --model fake` (82 cases: mystery 29, kitchen 27, quiz 26, each 3 times), all through `python scripts/dev.py test`. A failed gate exits 1 and fails the check. Making that check required for `main` is a repository setting (DEVELOPING.md). It runs once the code is pushed to GitHub. | `.github/workflows/ci.yml`, `scripts/dev.py`, `evals/run.py` |
| Safety cases are release blockers | A leaked secret or a bypassed allergy check fails the build | **Built.** Every `attack` case must pass all 3 repeats (threshold 1.0); edge and normal cases need 90%. A single failed attack makes the overall result FAIL with exit code 1. A mutation test proved it: weakening the mystery tag cleaning made the gate fail at 28/29. | `evals/run.py` (`gate`), `tests/test_evals.py` |
| Re-run evals when the model version changes | Providers update models; behaviour can shift | **Built (procedure).** `python evals/run.py --model real` adds the model-graded checks. Every run is saved with its model in `evals/results/history/<time>_<model>.json` and compared with the previous run. Rule: change `LLM_PROVIDER` or `LLM_MODEL` only together with a passing real-model run. The last real run, on 2026-12-04, passed 82/82. | `evals/results/` |
| Sample live games for review | Review a small random sample weekly, add every bad one as a new test case | **Plan, with the tools built.** Every game has a trace (`python scripts/show_trace.py <game id>`), and the logs carry its Game ID. Weekly: pick 10 random `game_id`s from the logs, read their traces, and copy any bad game into `evals/cases/<game>.json` as a new case. The real-model eval already writes a sample sheet for hand-checking in this way (`evals/results/*_judge_sample.md`). | `scripts/show_trace.py`, `scripts/log_stats.py` |
| Optional: player feedback | A thumbs up or down per game, saved with the trace ID | **Not built (optional).** Plan: a thumbs up/down at the end of each game, saved in the gateway database with `game` and `game_id` (the trace ID), so a thumbs-down leads straight to its trace. | — |

## 9.2 Latency and cost in production

| Item | Why | What we have | Where |
| :-- | :-- | :-- | :-- |
| Record latency, tokens and cost for every model call | Same fields as section 7, now for real traffic | **Built.** Every model call writes a trace row and a `model_call` log line. The line holds step, model, input and output tokens, latency in ms, cost in USD (from `PRICE_INPUT_PER_M` / `PRICE_OUTPUT_PER_M`; the practice model costs 0), outcome, request ID, Game ID and game ID. | `shared/recorder.py`, `shared/logs.py` |
| Dashboard: p50 and p95 latency, cost per game, error rate, per game and per model | Shows trends, not a single average | **Built (small); plan (hosted).** `python scripts/log_stats.py` reads the logs. Per service it shows lines per level, requests, 4xx, 5xx, error % and p50/p95 latency. Per game and model it shows calls, failures, p50/p95, tokens, cost and cost per game. `docker compose logs --no-color \| python scripts/log_stats.py -` does the same for the Docker stack. Plan: send the JSON lines to a hosted log tool (for example Grafana Loki or a cloud log service) and build the same panels there. | `scripts/log_stats.py` |
| Budgets: per game, per player per day, per month | A stuck loop or an attacker cannot run up the bill | **Built: per game and per player per day.** Per game: mystery allows 12 questions and 20,000 tokens; kitchen 3 cooking attempts and one job at a time; quiz 5 rounds and one panel call per round. Per player per day: 200,000 tokens, after which there is a `429` until midnight. Each game reports the tokens used (`X-Tokens-Used`) and the gateway adds them to the player's daily count. **Plan: per month.** Set a monthly budget limit with the model provider in use, and use the daily-cost alert below. | `mystery/case.py`, `kitchen/rules.py`, `quiz/rules.py`, `gateway/config.py` (`DAILY_TOKEN_BUDGET`), `gateway/games.py` (`charge`) |
| Alerts: p95 over target, error rate up, daily cost over limit | You hear about it before the invoice | **Built (check); plan (paging).** `python scripts/log_stats.py --alerts` exits 1 when model p95 is over `--p95-ms` (default 10,000), a service's 5xx rate is over `--error-pct` (default 2%, from 20 requests), or a day's model cost is over `--daily-cost` (default $5). Plan: run it every 15 minutes from cron and send an email or chat message on exit 1. Later, use the hosted log tool's alerts instead. | `scripts/log_stats.py` |
| Timeouts and retries with a cap | A slow model must not hang the page | **Built.** Model timeouts: mystery 30 s with 1 retry, kitchen 60 s, quiz 30 s, small checks 30 s with 1 retry. Kitchen allows at most 3 cooking attempts; quiz at most 3 tries to write a valid, new question. The gateway waits at most 90 s for a game (`504 game_slow`) and 3 s to connect (`503 game_down`). Kitchen jobs run in the background, so the page polls and never waits on the model. | `*/llm.py`, `shared/simple_llm.py`, `kitchen/rules.py`, `quiz/rules.py`, `gateway/games.py` |
| Re-run the 20-game report after every model or prompt change | Keeps the estimate honest | **Built.** `python report.py --runs 20 --yes` plays 20 games per game and writes `reports/cost_report_<date>.*`. `--label` and `--compare` measure a change against the baseline. This was done once for quiz reasoning effort: quiz cost fell 14% (output tokens 1,835 → 1,453). Baseline: $0.000703 per arcade game, so $0.70 per 1,000 games. | `report.py`, `reports/` |

## 9.3 Logs

The gateway and every game service write **one JSON object per line** to stdout (what `docker compose logs` shows), and also to `var/logs/<service>.log`.
The code is in `shared/logs.py`.

| Field | Example | Where it comes from |
| :-- | :-- | :-- |
| Time, service, level | `2026-12-04T16:19:26.613Z`, `mystery`, `INFO` | UTC with milliseconds; the service name is set once at start-up (`logs.setup("mystery")`) |
| Request ID (same in every service for one click) | `req_6bbc8fba792f449e` | Made by the gateway for every request, sent to the game as `X-Request-Id`, returned to the page in the `X-Request-Id` header, and kept on kitchen background jobs |
| Player ID (the Game ID, never the email) | `TQ-GCZOS6DE` | The gateway sets it after sign-in; games get it as `X-Player-Id`. Emails are dropped and scrubbed. |
| Game and game ID | `mystery`, `af6847153ef448b6bbf6392ec103c062` | The request path at the gateway; the trace ID in the games (quiz lines also get `round`) |
| Step and event | `interrogate`, `model_call`; `allergy_check_failed`, `input_rejected` | Each trace event (a decision code made) becomes a log line with the same name |
| Model, input tokens, output tokens, latency ms, cost | `fake`, `376`, `26`, `149`, `0.0` | `shared/recorder.py` → `logs.from_trace`; cost is tokens × `PRICE_INPUT_PER_M` / `PRICE_OUTPUT_PER_M` |
| Outcome | `ok`, `timeout`, `retry`, `rejected`, `error` | Model-call outcome, or derived from the status: under 400 `ok`, 4xx `rejected`, 504 `timeout`, other 5xx `error` |

One click, joined by its request ID. These are real lines from the Docker test on 2026-12-04, on the practice model, in time order. The model call comes first, then the game's access line, and the gateway's line last, because it waits for the game:

```
{"time": "2026-12-04T16:19:26.613Z", "service": "mystery", "level": "INFO", "request_id": "req_6bbc8fba792f449e", "player_id": "TQ-GCZOS6DE", "game": "mystery", "game_id": "af6847153ef448b6bbf6392ec103c062", "step": "interrogate", "event": "model_call", "model": "fake", "input_tokens": 376, "output_tokens": 26, "latency_ms": 149, "cost_usd": 0.0, "outcome": "ok", "message": "model call interrogate ok"}
{"time": "2026-12-04T16:19:26.638Z", "service": "mystery", "level": "INFO", "request_id": "req_6bbc8fba792f449e", "player_id": "TQ-GCZOS6DE", "game": "mystery", "game_id": "af6847153ef448b6bbf6392ec103c062", "event": "request", "latency_ms": 1230, "outcome": "ok", "message": "POST /games/af6847153ef448b6bbf6392ec103c062/ask 200", "method": "POST", "path": "/games/af6847153ef448b6bbf6392ec103c062/ask", "status": 200}
{"time": "2026-12-04T16:19:26.649Z", "service": "gateway", "level": "INFO", "request_id": "req_6bbc8fba792f449e", "player_id": "TQ-GCZOS6DE", "game": "mystery", "game_id": "af6847153ef448b6bbf6392ec103c062", "event": "request", "latency_ms": 1399, "outcome": "ok", "message": "POST /games/mystery/games/af6847153ef448b6bbf6392ec103c062/ask 200", "method": "POST", "path": "/games/mystery/games/af6847153ef448b6bbf6392ec103c062/ask", "status": 200}
```

Find every line of one click with `python scripts/log_stats.py --request req_6bbc8fba792f449e`.

### Rules

| Rule | How it is met | Proof |
| :-- | :-- | :-- |
| **Never log** passwords, session tokens, API keys, the secret answer, or full prompts for ordinary traffic | Bodies are never logged: an access line holds method, path, status and time only. A rejected field logs its name, never its value. Keys named like a secret are dropped (`password`, `token`, `cookie`, `api_key`, `secret`, `email`, `prompt`, `messages`, `killer`, `solution`, `correct_answer`...). Every string is scrubbed for `sk-...` keys, JWTs, `Bearer` tokens, `token=`/`password=` values, email addresses, and the real values of `LLM_API_KEY`, `INTERNAL_SECRET`, `JWT_SECRET` and `DB_PASSWORD`. Traces already leave out the solution and prompts. | `gateway/tests/test_logs.py` (failed login, cookies, secrets, scrubbing), `mystery/tests/test_logs.py` (secret answer). In the Docker test, the logs contained none of the 3 real secrets, no email, password, JWT or key, and no `killer` or `prompt` field. |
| Keep full prompts and replies in a **trace** tool with short retention and access limited to developers | Our own traces (`var/traces/<game>.jsonl`) hold steps, tokens and decisions but no prompts, and are deleted after `TRACE_DAYS` (7). **Plan:** for full prompts, run a self-hosted Langfuse (or Arize Phoenix) behind developer sign-in, with 14-day retention. The three frameworks can send to it through OpenTelemetry/LiteLLM callbacks. Ordinary logs stay prompt-free. | `shared/tracing.py`, `HARNESS.md` §8 |
| Log every rejected input and every failed safety check | `input_rejected`, `busy_rejected`, `allergy_check_failed`, `question_repeated`, `writer_failed`, `model_failed`, and `account_refused` are logged as WARNING events. Rate limits (429), spent budgets (409/429), wrong secrets (403) and every other 4xx are WARNING access lines; 5xx are ERROR. Crashes are logged with a scrubbed traceback. | `gateway/tests/test_logs.py::test_failed_login_logs_no_password_or_email`, `mystery/tests/test_logs.py::test_rejected_input_is_a_warning`, `test_model_call_trace_becomes_a_log_line` |
| Rotate log files and delete old ones on a schedule | `var/logs/<service>.log` rotates at midnight UTC, and `LOG_DAYS` (default 7) old files are kept. In Docker, each container's stdout log is capped at 5 × 10 MB (`logging: json-file, max-size, max-file`). Traces older than `TRACE_DAYS` are deleted when a service starts. | `shared/logs.py` (`TimedRotatingFileHandler`), `docker-compose.yml` (`x-hardened`) |
| Count log lines per level in the dashboard. A jump in errors is an alert | `log_stats.py` shows INFO/WARN/ERROR counts per service, and `--alerts` fails on a high 5xx rate. Plan: the hosted dashboard shows the same counts over time, with an alert when ERROR lines per 5 minutes rise above twice the weekly average. | `scripts/log_stats.py` |

### Found and fixed while building this

- **The daily AI budget never ran out.** The gateway checked the 200,000-token limit but never added anything to it. Games now report tokens (`X-Tokens-Used`) and the gateway counts them. In the live check, one question took 402 tokens off the budget, and one dish took 175.
- **CrewAI printed decorated panels to stdout**, which broke "one JSON object per line" in the kitchen logs. The panels are now switched off for each cooking job. `test_cooking_prints_only_json_log_lines` fails if they come back.
- **Docker healthchecks were too tight for a busy machine.** Each check starts a Python process, which overran the 4 s timeout when the computer was loaded. The interval and timeout are now 10 s, with a start period. PostgreSQL also gets 120 s for its first start, when it creates the database.

## Before real players: the short list

1. HTTPS in front with `ARCADE_COOKIE_SECURE=true` (SECURITY.md).
2. Evals and tests in CI as a required check.
3. A monthly budget limit set with the model provider in use.
4. `log_stats.py --alerts` on a 15-minute schedule (or hosted alerts).
5. A weekly review of 10 sampled games, with bad ones added as eval cases.
6. Full-prompt traces in a developer-only tool with 14-day retention.
