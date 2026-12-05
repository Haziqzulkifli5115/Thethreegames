# Cost and latency report, 2026-12-04

Model: **gpt-6-luna**. Prices: $0.1 per million input tokens, $0.5 per million output tokens (from `.env`).

Each game played a fixed script, after one warm-up game that is not counted: Midnight Mansion = 3 interrogations, 1 room search, 1 file search, 1 accusation; Fridge Wars = one standard list of five ingredients; Quiz Showdown = 5 rounds. Player-action latency is measured from the request to the answer at the game service (the gateway and proxy add a few milliseconds on top).

## Midnight Mansion (20 runs)

|  | Calls per game (avg / max) | Latency per call avg / p50 / p95 (s) | Latency per action p50 / p95 (s) | Latency per game avg / p95 (s) | Tokens per game in / out (avg) | Cost per game avg / max | Errors / retries (% of calls) |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| Midnight Mansion | 5.0 / 5 | 1.537 / 1.461 / 2.199 | 1.345 / 2.199 | 7.78 / 8.702 | 1,353 / 247 | $0.000259 / $0.000294 | 0.0% / 0.0% |

## Fridge Wars (20 runs)

|  | Calls per game (avg / max) | Latency per call avg / p50 / p95 (s) | Latency per action p50 / p95 (s) | Latency per game avg / p95 (s) | Tokens per game in / out (avg) | Cost per game avg / max | Errors / retries (% of calls) |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| Fridge Wars | 3.0 / 3 | 3.683 / 2.654 / 6.971 | 11.436 / 12.583 | 11.178 / 12.367 | 2,194 / 452 | $0.000445 / $0.000500 | 0.0% / 0.0% |

## Quiz Showdown (20 runs)

|  | Calls per game (avg / max) | Latency per call avg / p50 / p95 (s) | Latency per action p50 / p95 (s) | Latency per game avg / p95 (s) | Tokens per game in / out (avg) | Cost per game avg / max | Errors / retries (% of calls) |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| Quiz Showdown | 30.0 / 30 | 2.484 / 2.296 / 3.633 | 2.266 / 3.347 | 23.938 / 26.774 | 4,877 / 1,835 | $0.001405 / $0.001483 | 0.0% / 0.0% |

## Whole arcade (60 games)

|  | Calls per game (avg / max) | Latency per call avg / p50 / p95 (s) | Latency per action p50 / p95 (s) | Latency per game avg / p95 (s) | Tokens per game in / out (avg) | Cost per game avg / max | Errors / retries (% of calls) |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| Midnight Mansion | 5.0 / 5 | 1.537 / 1.461 / 2.199 | 1.345 / 2.199 | 7.78 / 8.702 | 1,353 / 247 | $0.000259 / $0.000294 | 0.0% / 0.0% |
| Fridge Wars | 3.0 / 3 | 3.683 / 2.654 / 6.971 | 11.436 / 12.583 | 11.178 / 12.367 | 2,194 / 452 | $0.000445 / $0.000500 | 0.0% / 0.0% |
| Quiz Showdown | 30.0 / 30 | 2.484 / 2.296 / 3.633 | 2.266 / 3.347 | 23.938 / 26.774 | 4,877 / 1,835 | $0.001405 / $0.001483 | 0.0% / 0.0% |
| **All games** | 12.67 / 30 | 2.454 / 2.251 / 4.778 | 2.076 / 10.332 | 14.298 / 25.819 | 2,808 / 845 | $0.000703 / $0.001483 | 0.0% / 0.0% |

## Estimated cost

| Games played | Mixed (all three) | Midnight Mansion | Fridge Wars | Quiz Showdown |
| :-- | :-- | :-- | :-- | :-- |
| 100 | $0.070311 | $0.025865 | $0.044533 | $0.140536 |
| 1,000 | $0.703110 | $0.258650 | $0.445330 | $1.41 |

## Cost by step

| Game | Step | Calls per game | Tokens in / out per game | Cost per game | Avg latency (s) | Share of all cost |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| Quiz Showdown | question | 5.0 | 988 / 544 | $0.000371 | 2.223 | 17.6% |
| Fridge Wars | cook | 1.0 | 1,124 / 329 | $0.000277 | 6.472 | 13.1% |
| Quiz Showdown | panel_fact_checker | 5.0 | 708 / 357 | $0.000249 | 2.536 | 11.8% |
| Quiz Showdown | panel_joker | 5.0 | 843 / 268 | $0.000218 | 2.536 | 10.3% |
| Quiz Showdown | panel_rookie | 5.0 | 863 / 249 | $0.000211 | 2.536 | 10.0% |
| Quiz Showdown | panel_professor | 5.0 | 833 / 240 | $0.000203 | 2.536 | 9.6% |
| Midnight Mansion | interrogate | 3.0 | 1,114 / 140 | $0.000182 | 1.541 | 8.6% |
| Quiz Showdown | panel_host | 5.0 | 643 / 178 | $0.000153 | 2.536 | 7.3% |
| Fridge Wars | judge | 1.0 | 638 / 90 | $0.000109 | 2.617 | 5.1% |
| Fridge Wars | inspect_pantry | 1.0 | 431 / 33 | $0.000060 | 1.959 | 2.8% |
| Midnight Mansion | search_room | 1.0 | 51 / 83 | $0.000047 | 1.832 | 2.2% |
| Midnight Mansion | consult_files | 1.0 | 188 / 23 | $0.000030 | 1.228 | 1.4% |

**The step that costs the most** is Quiz Showdown `question`: 18% of all spend, 5.0 calls and 988 input / 544 output tokens per game.

## Change tested: Quiz Showdown uses LLM_REASONING_EFFORT=low

Quiz Showdown is the most expensive game (30 model calls, 1,835 output tokens per game), and its question writer is the costliest single step. The other two games pass LLM_REASONING_EFFORT=low to the model; the quiz's model setup (quiz/llm.py) did not, so every quiz call reasoned at the model's default effort, and reasoning is billed as output tokens. The change passes the same setting (plus a 30 s timeout). Re-run with the same fixed script, 20 games plus a warm-up: output tokens per game fell from 1,835 to 1,453 (-21%), cost per game from $0.001405 to $0.001214 (-14%), p95 action latency from 3.35 s to 2.94 s, with 0% errors before and after. The change is kept. Across the three games the mixed average falls from $0.000703 to about $0.000639 per game (about $0.64 per 1,000 games). Raw data: reports/experiments/quiz-reasoning-low/.

| Game | Cost per game before | after | Change | Latency per action p95 before | after | Calls per game before | after |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| Quiz Showdown | $0.001405 | $0.001214 | -14% | 3.347 | 2.936 | 30.0 | 30.0 |

Raw data: one row per model call in the CSV next to this file; one row per player action in `actions_<date>.csv`. `summary.json` holds every number above, computed by `report.py` from those rows.
