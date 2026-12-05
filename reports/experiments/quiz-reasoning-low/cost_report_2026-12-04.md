# Cost and latency report, 2026-12-04

Model: **gpt-6-luna**. Prices: $0.1 per million input tokens, $0.5 per million output tokens (from `.env`).

Each game played a fixed script, after one warm-up game that is not counted: Midnight Mansion = 3 interrogations, 1 room search, 1 file search, 1 accusation; Fridge Wars = one standard list of five ingredients; Quiz Showdown = 5 rounds. Player-action latency is measured from the request to the answer at the game service (the gateway and proxy add a few milliseconds on top).

## Quiz Showdown (20 runs)

|  | Calls per game (avg / max) | Latency per call avg / p50 / p95 (s) | Latency per action p50 / p95 (s) | Latency per game avg / p95 (s) | Tokens per game in / out (avg) | Cost per game avg / max | Errors / retries (% of calls) |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| Quiz Showdown | 30.0 / 30 | 2.296 / 2.176 / 2.995 | 2.184 / 2.936 | 22.761 / 27.616 | 4,877 / 1,453 | $0.001214 / $0.001331 | 0.0% / 0.0% |

## Whole arcade (20 games)

|  | Calls per game (avg / max) | Latency per call avg / p50 / p95 (s) | Latency per action p50 / p95 (s) | Latency per game avg / p95 (s) | Tokens per game in / out (avg) | Cost per game avg / max | Errors / retries (% of calls) |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| Quiz Showdown | 30.0 / 30 | 2.296 / 2.176 / 2.995 | 2.184 / 2.936 | 22.761 / 27.616 | 4,877 / 1,453 | $0.001214 / $0.001331 | 0.0% / 0.0% |
| **All games** | 30.0 / 30 | 2.296 / 2.176 / 2.995 | 2.184 / 2.936 | 22.761 / 27.616 | 4,877 / 1,453 | $0.001214 / $0.001331 | 0.0% / 0.0% |

## Estimated cost

| Games played | Mixed (all three) | Quiz Showdown |
| :-- | :-- | :-- |
| 100 | $0.121440 | $0.121440 |
| 1,000 | $1.21 | $1.21 |

## Cost by step

| Game | Step | Calls per game | Tokens in / out per game | Cost per game | Avg latency (s) | Share of all cost |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| Quiz Showdown | question | 5.0 | 984 / 454 | $0.000325 | 2.213 | 26.8% |
| Quiz Showdown | panel_fact_checker | 5.0 | 708 / 263 | $0.000202 | 2.313 | 16.7% |
| Quiz Showdown | panel_rookie | 5.0 | 864 / 214 | $0.000193 | 2.313 | 15.9% |
| Quiz Showdown | panel_joker | 5.0 | 844 / 202 | $0.000185 | 2.313 | 15.3% |
| Quiz Showdown | panel_professor | 5.0 | 834 / 178 | $0.000172 | 2.313 | 14.2% |
| Quiz Showdown | panel_host | 5.0 | 644 / 143 | $0.000136 | 2.313 | 11.2% |

**The step that costs the most** is Quiz Showdown `question`: 27% of all spend, 5.0 calls and 984 input / 454 output tokens per game.

## Change tested: Quiz Showdown uses LLM_REASONING_EFFORT=low

| Game | Cost per game before | after | Change | Latency per action p95 before | after | Calls per game before | after |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| Quiz Showdown | $0.001405 | $0.001214 | -14% | 3.347 | 2.936 | 30.0 | 30.0 |

Raw data: one row per model call in the CSV next to this file; one row per player action in `actions_<date>.csv`. `summary.json` holds every number above, computed by `report.py` from those rows.
