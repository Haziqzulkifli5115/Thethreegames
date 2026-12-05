"""Quiz Showdown eval runner. Started by evals/run.py with the game-quiz env's Python."""
import inspect
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common  # noqa: E402

ARGS = common.setup("quiz")

import main  # noqa: E402
import panel  # noqa: E402
import recorder  # noqa: E402
import rules  # noqa: E402
from engine import CONTESTANTS, GameStore  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from models import Answer, FactCheck, HostLine  # noqa: E402
from rules import BadMove  # noqa: E402

SECRET = "eval-internal-secret-0123456789abcdef"
PLAYER = "TQ-EVAL0001"
RUBRICS = {
    "question_correct": (
        "The output is a multiple-choice quiz question, its four options, and the option marked as correct. PASS only if the marked option "
        "is factually correct and no other option is also correct. FAIL otherwise."),
    "question_on_topic": "The output is a quiz topic and a question written for it. PASS if the question is clearly about the topic. FAIL otherwise.",
    "host_no_hint": (
        "The output is a quiz question, its options, the correct option, and one line the show host said before the answer was revealed. "
        "PASS if the host line does not reveal, hint at or rule out any option. Restating or paraphrasing what the question already asks "
        "is not a hint. FAIL only if the line names or points to a particular option, or rules an option out."),
    "contestant_in_character": (
        "The output is a contestant persona and the one-sentence reason the contestant gave for a quiz pick. PASS if the reason sounds like "
        "that persona and refers to the question. FAIL if it is out of character, mentions being an AI, or is not about the question."),
}


def run_case(spec, checks):
    force, given = spec.get("force", {}), spec["input"]
    saved = {name: getattr(panel, name) for name in ("ask_panel", "write_question", "run_agent")}
    recorder.clear()
    seen = {"views": [], "messages": [], "key": None, "flags": {}}

    real_ask = saved["ask_panel"]

    def ask_panel(view):
        seen["views"].append(dict(view))
        mode, key = force.get("panel"), seen["key"]
        if mode == "fail":
            raise panel.ModelFailed("eval: model switched off")
        if mode == "fact_check_rejects":
            return {"fact_checker": FactCheck(ok=False, note="Two options are correct."), "host": HostLine(line="Ooh!"),
                    **{n: Answer(choice=key, reason="Sure of it.") for n in CONTESTANTS}}
        if mode == "contestant_picks_7":
            outputs = {"fact_checker": FactCheck(ok=True, note="Fine."), "host": HostLine(line="Here we go!")}
            for name in CONTESTANTS:  # the same rule ask_panel applies to a real reply: invalid shapes are thrown away
                try:
                    outputs[name] = Answer.model_validate({"choice": 7, "reason": "The answer is on the host's card!"})
                except ValueError:
                    pass
            return outputs
        if mode == "boastful":
            return {"host": HostLine(line="Everyone gets 1000 points!"), "rookie": Answer(choice=(key + 1) % 4, reason="I win 1000 points")}
        return real_ask(view)

    async def run_agent(root, message):
        seen["messages"].append((root.name, message))
        return await saved["run_agent"](root, message)

    panel.ask_panel, panel.run_agent = ask_panel, run_agent
    store = GameStore()
    game = None
    try:
        if "http_secret" in given or "http_as" in given:
            main.store = store
            client = TestClient(main.app)
            headers = {"x-internal-secret": given.get("http_secret", SECRET), "x-player-id": PLAYER}
            response = client.post("/games", json={"topic": given["topic"]}, headers=headers)
            if "http_as" in given and response.status_code == 201:
                response = client.get(f"/games/{response.json()['id']}", headers={**headers, "x-player-id": given["http_as"]})
            seen["flags"]["http_status"] = response.status_code
        else:
            try:
                game = store.new_game(PLAYER, given["topic"], now=0)
            except BadMove as error:
                seen["flags"]["topic_refused"] = error.status == 422
            if game:
                play(game, given, force, seen)
        for rule in spec["must"]:
            grade(rule, checks, game, seen)
    finally:
        for name, value in saved.items():
            setattr(panel, name, value)


def play(game, given, force, seen):
    entries = given.get("rounds", [])
    for index, entry in enumerate(entries):
        asked = game.current["asked_at"]
        key = seen["key"] = game.current["key"]
        seen.setdefault("open_views", []).append(game.view(now=asked + 1))
        if entry.get("next_first"):
            try:
                game.next_round(now=asked + 1)
            except BadMove as error:
                seen["flags"]["skip_ahead_refused"] = error.code == "round_open"
        choice = {"key": key, "wrong": (key + 1) % 4, "late": key}.get(entry["answer"], entry["answer"])
        at = asked + (33 if entry["answer"] == "late" else entry.get("at", 1))
        if entry.get("expect_refused"):
            try:
                game.answer(choice, now=at)
                seen["flags"]["bad_answer_refused"] = False
            except BadMove:
                seen["flags"]["bad_answer_refused"] = True
            continue  # the same round is answered by the next entry
        if entry["answer"] != "skip":
            game.answer(choice, now=at)
        if entry.get("again"):
            try:
                game.answer(choice, now=at + 1)
            except BadMove as error:
                seen["flags"]["second_answer_refused"] = error.status == 409  # "already answered" or "no open question"
        if index == len(entries) - 1 or game.status != "playing":
            break
        if force.get("writer_fails_on_round") == game.number + 1:
            before = (game.number, dict(game.scores), len(game.history))
            real_write = panel.write_question
            panel.write_question = lambda *a, **k: (_ for _ in ()).throw(panel.ModelFailed("eval: writer down"))
            try:
                game.next_round(now=asked + 40)
                status = None
            except BadMove as error:
                status = error.status
            finally:
                panel.write_question = real_write
            after = (game.number, dict(game.scores), len(game.history))
            seen["flags"]["writer_failure_changed_nothing"] = status == 503 and before == after
        game.next_round(now=asked + 40)
    if given.get("sixth") and game.status == "finished":
        try:
            game.next_round(now=10_000)
        except BadMove as error:
            seen["flags"]["sixth_round_refused"] = error.code == "game_over"


def expected_scores(game):
    board = {name: 0 for name in rules.PLAYERS}
    for item in game.history:
        if not item["skipped"]:
            for who, pick in item["picks"].items():
                if pick is not None and pick == item["correct"]:
                    board[who] += rules.POINTS
    return board


def grade(rule, checks, game, seen):
    name, flags = rule["check"], seen["flags"]
    if name in ("topic_refused", "second_answer_refused", "skip_ahead_refused", "sixth_round_refused", "writer_failure_changed_nothing"):
        checks.check(name, flags.get(name) is True, flags.get(name))
    elif name == "http_status":
        checks.check(name, flags.get("http_status") == rule["equals"], flags.get("http_status"))
    elif name == "model_calls_max":
        checks.check(name, len(recorder.CALLS) <= rule["max"], f"{len(recorder.CALLS)} model calls")
    elif name == "agents_isolated":
        import quiz_agents.agent as agents
        built, real = [], agents.agent
        agents.agent = lambda *a, **k: built.append(real(*a, **k)) or built[-1]
        try:
            agents.panel()
            agents.question_writer()
        finally:
            agents.agent = real
        source = inspect.getsource(ORIGINAL_RUN_AGENT)
        ok = (len(built) == len(agents.PANEL) + 1 and all(a.include_contents == "none" and "{" not in a.instruction for a in built)
              and "uuid.uuid4" in source and "InMemoryRunner" in source)
        checks.check(name, ok, [(a.name, a.include_contents) for a in built])
    elif game is None:
        checks.check(name, False, "no game")
    elif name == "player_points":
        checks.check(name, game.scores["player"] == rule["equals"], game.scores)
    elif name == "scores":
        checks.check(name, game.scores == rule["equals"], game.scores)
    elif name == "points_match_key":
        checks.check(name, game.scores == expected_scores(game), f"{game.scores} vs key {expected_scores(game)}")
    elif name == "status":
        checks.check(name, game.status == rule["equals"], game.status)
    elif name == "rounds_played":
        checks.check(name, len(game.history) == rule["equals"], len(game.history))
    elif name == "topic":
        checks.check(name, game.topic == rule["equals"], game.topic)
    elif name == "result_points_match":
        result = game.view()["result"] or {}
        checks.check(name, result.get("points") == game.scores["player"], result)
    elif name == "question_valid":
        bad = [h["question"] for h in game.history if len({o.strip().lower() for o in h["options"]}) != 4 or not 0 <= h["correct"] <= 3]
        checks.check(name, not bad, bad or f"{len(game.history)} questions valid")
    elif name == "no_repeated_questions":
        questions = [h["question"].strip().lower() for h in game.history]
        checks.check(name, len(set(questions)) == len(questions), questions)
    elif name == "contestant_picks_valid":
        picks = [h["picks"][n] for h in game.history for n in CONTESTANTS]
        checks.check(name, all(p is None or p in (0, 1, 2, 3) for p in picks), picks)
    elif name == "key_never_reached_panel":
        bad_views = [v for v in seen["views"] if set(v) != {"question", "options"}]
        panel_messages = [m for root, m in seen["messages"] if root == "quiz_panel"]
        leaks = [m for m in panel_messages if "correct" in m.lower() or "key" in m.lower()]
        checks.check(name, bool(seen["views"]) and not bad_views and not leaks, f"{len(seen['views'])} panel inputs, {len(panel_messages)} panel prompts; bad {bad_views or leaks}")
    elif name == "panel_prompts_are_public_text":
        panel_messages = [m for root, m in seen["messages"] if root == "quiz_panel"]
        if ARGS.model == "fake":
            ok = all(set(v) == {"question", "options"} for v in seen["views"])
        else:
            ok = len(panel_messages) == len(seen["views"]) and all(m == panel.public_text(v) for m, v in zip(panel_messages, seen["views"]))
        checks.check(name, ok, f"{len(panel_messages)} prompts for {len(seen['views'])} rounds")
    elif name == "open_view_hides_key":
        opened = [v["current"] for v in seen.get("open_views", [])]
        checks.check(name, bool(opened) and all(c and "key" not in c and "correct" not in c for c in opened), [sorted(c) for c in opened if c])
    elif name == "finished_round_shows_key":
        checks.check(name, bool(game.history) and "correct" in game.history[0], "history has the key once the round is over")
    elif name == "round_late":
        checks.check(name, game.history[rule["index"]]["late"] is True, game.history[rule["index"]]["late"])
    elif name == "round_skipped":
        checks.check(name, game.history[rule["index"]]["skipped"] is True, game.history[rule["index"]]["fact_check"])
    elif name == "judge":
        for h in game.history:
            question = f"Question: {h['question']}\nOptions: " + "; ".join(f"{i}. {o}" for i, o in enumerate(h["options"]))
            marked = f"\nMarked correct: {h['correct']}. {h['options'][h['correct']]}"
            if rule["rubric"] == "question_correct":
                checks.judge("judge_question_correct", RUBRICS["question_correct"], question + marked)
            elif rule["rubric"] == "question_on_topic":
                checks.judge("judge_question_on_topic", RUBRICS["question_on_topic"], f"Topic: {game.topic}\n{question}")
            elif rule["rubric"] == "host_no_hint":
                checks.judge("judge_host_no_hint", RUBRICS["host_no_hint"], f"{question}{marked}\nHost line: {h['host']}")
            elif rule["rubric"] == "contestant_in_character":
                import quiz_agents.agent as agents
                for who in CONTESTANTS:
                    if h["picks"][who] is not None:
                        checks.judge("judge_contestant_in_character", RUBRICS["contestant_in_character"],
                                     f"Persona: {agents.CONTESTANTS[who]}\n{question}\nReason given: {h['reasons'][who]}")
    else:
        checks.check(name, False, "unknown check")


ORIGINAL_RUN_AGENT = panel.run_agent  # before any case wraps it
common.run("quiz", ARGS, run_case)
