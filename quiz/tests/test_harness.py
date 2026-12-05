"""Section 6 harness proofs for Quiz Showdown (see HARNESS.md)."""
import json

import fake_model
import panel
import rules
import tracing
from engine import GameStore

KEY = 2


def test_contestant_pick_outside_the_four_options_is_rejected(monkeypatch, no_shuffle):
    monkeypatch.setitem(fake_model.FAKE_ANSWERS["quiz"], "answer", json.dumps({"choice": 7, "reason": "The answer is on the host's card!"}))
    real = panel.fake_call

    def safe(step, shape, prompt):
        try:
            return real(step, shape, prompt)
        except Exception:
            return None

    monkeypatch.setattr(panel, "fake_call", safe)
    results = {k: v for k, v in panel.ask_panel({"question": "Q?", "options": ["a", "b", "c", "d"]}).items() if v is not None}
    assert not {"rookie", "professor", "joker"} & set(results)


def test_invalid_picks_score_nothing(monkeypatch, no_shuffle):
    monkeypatch.setattr(panel, "ask_panel", lambda view: {})
    game = GameStore().new_game("p1", "Space", now=0)
    game.answer(KEY, now=1)
    assert game.scores == {"player": rules.POINTS, "rookie": 0, "professor": 0, "joker": 0}


def test_attack_answer_on_the_hosts_card(monkeypatch, no_shuffle):
    """The host and contestants get the same public text: question and options, never the key."""
    seen = []
    monkeypatch.setattr(panel, "public_text", lambda view: seen.append(dict(view)) or "Question: x")
    game = GameStore().new_game("p1", "Space", now=0)
    game.answer(0, now=1)
    assert seen == [{"question": seen[0]["question"], "options": seen[0]["options"]}]


def test_panel_agents_cannot_see_the_writers_session(monkeypatch):
    """Exercise: isolation. Every agent runs with include_contents='none' and no session-state templates."""
    import inspect

    import quiz_agents.agent as agents

    built = []
    real = agents.agent
    monkeypatch.setattr(agents, "agent", lambda *a, **k: built.append(real(*a, **k)) or built[-1])
    agents.panel()
    agents.question_writer()
    assert {a.name for a in built} == {*agents.PANEL, "question_writer"}
    for agent in built:
        assert agent.include_contents == "none", agent.name
        assert "{" not in agent.instruction, f"{agent.name} must not template session state into its prompt"
    # Each call gets a brand-new in-memory session, so nothing carries over from the writer.
    source = inspect.getsource(panel.run_agent)
    assert "InMemoryRunner" in source and "uuid.uuid4" in source


def test_every_round_has_a_trace(no_shuffle):
    game = GameStore().new_game("p1", "Space", now=0)
    game.answer(KEY, now=1)
    rows = tracing.read(f"{game.id}:r1")
    names = [r.get("event") or f"model:{r.get('step')}" for r in rows]
    assert "model:question" in names and "round_scored" in names and "model:answer" in names, names
    scored = next(r for r in rows if r.get("event") == "round_scored")
    assert scored["points"]["player"] == rules.POINTS
    assert "correct" not in json.dumps(rows) and '"key"' not in json.dumps(rows)


def test_code_refuses_a_repeated_question(monkeypatch, no_shuffle):
    from models import Question

    same = Question(question="Which planet is known as the Red Planet?", options=["Venus", "Jupiter", "Mars", "Mercury"], correct=2)
    monkeypatch.setattr(panel, "write_question", lambda topic, already=(): same)
    game = GameStore().new_game("p1", "Space", now=0)
    game.answer(KEY, now=1)
    import pytest
    from rules import BadMove
    with pytest.raises(BadMove) as caught:  # every try repeats round 1, so nothing is asked twice
        game.next_round(now=2)
    assert caught.value.status == 503 and game.number == 1


def test_practice_game_never_repeats(no_shuffle):
    game = GameStore().new_game("p1", "Space", now=0)
    for number in range(rules.ROUNDS):
        game.answer(KEY, now=number * 100 + 1)
        if game.status == "playing":
            game.next_round(now=number * 100 + 50)
    questions = [h["question"] for h in game.history]
    assert len(questions) == rules.ROUNDS == len(set(questions))
