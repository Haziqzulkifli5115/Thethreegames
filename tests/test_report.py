"""report.py: every number in summary.json can be recomputed from the CSV it writes."""
import csv
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import report  # noqa: E402


def call(game, run, step, start, seconds, tokens_in, tokens_out, outcome="ok", retries=0):
    return {"game": game, "run": run, "step": step,
            "started_at": f"2026-12-04T10:00:{start:06.3f}+00:00", "ended_at": f"2026-12-04T10:00:{start + seconds:06.3f}+00:00",
            "latency_s": seconds, "input_tokens": tokens_in, "output_tokens": tokens_out,
            "cost_usd": report.cost_of(tokens_in, tokens_out, 0.10, 0.50), "outcome": outcome, "retries": retries, "model": "m"}


ROWS = [
    call("mystery", 1, "interrogate", 0, 1.0, 400, 30), call("mystery", 1, "search_room", 2, 0.5, 100, 20),
    call("mystery", 2, "interrogate", 10, 3.0, 420, 40, retries=1), call("mystery", 2, "search_room", 14, 0.7, 90, 10, outcome="error"),
    call("quiz", 1, "question", 20, 2.0, 150, 120),
]
ACTIONS = [{"game": "mystery", "run": 1, "action": "interrogate", "latency_s": 1.1, "status": 200},
           {"game": "mystery", "run": 2, "action": "interrogate", "latency_s": 3.2, "status": 200}]


def test_percentile_matches_linear_interpolation():
    assert report.percentile([1, 2, 3, 4], 0.5) == 2.5
    assert report.percentile([1, 2, 3, 4, 5], 0.95) == pytest.approx(4.8)
    assert report.percentile([7], 0.95) == 7


def test_cost_is_tokens_times_price():
    assert report.cost_of(1_000_000, 0, 0.10, 0.50) == 0.10
    assert report.cost_of(0, 1_000_000, 0.10, 0.50) == 0.50
    assert report.cost_of(412, 96, 0.10, 0.50) == pytest.approx(0.0000892)


def test_game_numbers():
    s = report.summarise_game([r for r in ROWS if r["game"] == "mystery"], ACTIONS)
    assert s["runs"] == 2 and s["calls_avg"] == 2 and s["calls_max"] == 2
    assert s["tokens_in_avg"] == (500 + 510) / 2 and s["tokens_out_avg"] == (50 + 50) / 2
    assert s["latency_game_avg"] == pytest.approx((2.5 + 4.7) / 2)
    assert s["error_rate"] == 0.25 and s["retry_rate"] == 0.25
    assert s["cost_game_max"] == pytest.approx(report.cost_of(510, 50, 0.10, 0.50))
    assert s["latency_action_p50"] == pytest.approx(2.15)


def test_summary_recomputes_from_the_written_csv(tmp_path):
    summary = report.summarise(ROWS, ACTIONS, 0.10, 0.50, "m", "2026-12-04")
    for key in ("price_input_per_m", "price_output_per_m", "model", "date", "mystery", "quiz", "cost_per_100_games"):
        assert key in summary
    for name in ("runs", "calls_avg", "latency_call_avg", "latency_call_p50", "latency_call_p95", "latency_game_avg",
                 "latency_game_p95", "tokens_in_avg", "tokens_out_avg", "cost_game_avg", "cost_game_max", "error_rate"):
        assert name in summary["mystery"]
    path = tmp_path / "calls.csv"
    report.write_csv(path, report.COLUMNS, ROWS)
    with open(path, encoding="utf-8") as f:
        back = list(csv.DictReader(f))
    assert list(back[0]) == report.COLUMNS
    assert "e-" not in path.read_text(encoding="utf-8"), "costs are written with fixed decimals"
    again = report.summarise(back, ACTIONS, 0.10, 0.50, "m", "2026-12-04")
    assert json.dumps(again, sort_keys=True) == json.dumps(summary, sort_keys=True)
    for row in back:
        expected = (int(row["input_tokens"]) * 0.10 + int(row["output_tokens"]) * 0.50) / 1e6
        assert float(row["cost_usd"]) == pytest.approx(expected, abs=1e-8)


def test_cost_per_100_and_1000_games():
    summary = report.summarise(ROWS, ACTIONS, 0.10, 0.50, "m", "2026-12-04")
    assert summary["cost_per_1000_games"] == pytest.approx(summary["arcade"]["cost_game_avg"] * 1000, abs=1e-6)
    assert summary["arcade"]["runs"] == 3


def test_spending_limit_stops_early(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "ROOT", tmp_path)
    monkeypatch.setattr(report, "check_services", lambda secret: None)
    monkeypatch.setattr(report, "setting", lambda name, default=None: "x" * 32 if name == "INTERNAL_SECRET" else (default or ""))
    played = []

    def fake_play(game, run, secret, price_in, price_out, actions):
        played.append((game, run))
        return [call(game, run, "step", run, 1.0, 1_000_000, 0)], None  # $0.10 each

    monkeypatch.setattr(report, "play_one", fake_play)
    code = report.main(["--runs", "20", "--yes", "--max-cost", "0.35", "--games", "mystery"])
    assert code == 2 and len(played) == 4  # warm-up + 3 runs reach $0.40
    summary = json.loads((tmp_path / "reports" / "summary.json").read_text())
    assert "spending limit" in summary["stopped_early"] and summary["mystery"]["runs"] == 3


def test_markdown_has_every_section():
    summary = report.summarise(ROWS, ACTIONS, 0.10, 0.50, "m", "2026-12-04")
    text = report.markdown(summary, ROWS, [], None, change={"label": "shorter prompt", "before": summary, "after": summary})
    for part in ("Midnight Mansion", "Whole arcade", "Estimated cost", "| 1,000 |", "costs the most", "Change tested: shorter prompt"):
        assert part in text
