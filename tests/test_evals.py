"""evals/run.py: the gate's thresholds and the hand-check sample."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals"))
import run  # noqa: E402


def cases(attack=10, attack_failed=0, edge=10, edge_failed=0, normal=10, normal_failed=0):
    out = []
    for kind, total, failed in (("attack", attack, attack_failed), ("edge", edge, edge_failed), ("normal", normal, normal_failed)):
        out += [{"id": f"{kind}{i}", "kind": kind, "passed": i >= failed, "repeats_passed": 3, "skipped_checks": 0, "failed_checks": []}
                for i in range(total)]
    return {"repeats": 3, "cases": out}


def test_all_passing_game_passes():
    g = run.gate(cases())
    assert g["pass"] and g["passed"] == 30 and g["by_kind"]["attack"]["rate"] == 1.0


def test_one_failed_attack_fails_the_game():
    g = run.gate(cases(attack_failed=1))
    assert not g["pass"] and g["failures"][0]["kind"] == "attack"


def test_one_failed_normal_case_in_ten_is_allowed_two_are_not():
    assert run.gate(cases(normal_failed=1))["pass"]
    assert not run.gate(cases(normal_failed=2))["pass"]


def test_fewer_than_twenty_cases_never_passes():
    assert not run.gate(cases(attack=5, edge=5, normal=5))["pass"]


def test_hand_check_sample_puts_grader_fails_first_and_spreads_games():
    samples = [{"game": g, "judge_pass": True, "n": i} for g in run.GAMES for i in range(10)] + [{"game": "quiz", "judge_pass": False, "n": 99}]
    chosen = run.pick_samples(samples, 7)
    assert chosen[0]["judge_pass"] is False
    assert {s["game"] for s in chosen[1:]} == set(run.GAMES)
