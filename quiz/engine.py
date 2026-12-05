import threading
import time
import uuid

import panel
import rules
import tracing as trace
from rules import BadMove

CONTESTANTS = ["rookie", "professor", "joker"]


class Game:
    def __init__(self, topic, owner):
        self.id = uuid.uuid4().hex
        self.owner = owner
        try:
            self.topic = rules.clean_topic(topic)
        except BadMove as error:
            trace.event("quiz", "input_rejected", player=owner, code=error.code)
            raise
        self.lock = threading.Lock()
        self.number = 0
        self.scores = {name: 0 for name in rules.PLAYERS}
        self.history = []
        self.current = None
        self.status = "playing"

    def round_open(self):
        return self.current is not None and not self.current["finished"]

    def next_round(self, now=None):
        now = time.time() if now is None else now
        if self.status != "playing":
            raise BadMove("This game is over.", 409, "game_over")
        if self.round_open():
            if rules.in_time(self.current["asked_at"], now):
                raise BadMove("Answer this question first, or wait for the timer.", 409, "round_open")
            self.finish_round(now)
            if self.status != "playing":
                return
        with trace.span(f"{self.id}:r{self.number + 1}"):
            self._write_round(now)

    def _write_round(self, now):
        already = [r["question"] for r in self.history]
        question = None
        asked = {q.strip().lower() for q in already}
        for _ in range(rules.QUESTION_TRIES):
            try:
                written = panel.write_question(self.topic, already)
            except panel.ModelFailed:
                continue
            if written.question.strip().lower() in asked:  # code, not the prompt, stops repeats
                trace.event("quiz", "question_repeated", round=self.number + 1)
                continue
            question = written
            break
        if question is None:
            trace.event("quiz", "writer_failed", tries=rules.QUESTION_TRIES, state_changed=False)
            raise BadMove("The question writer is stuck. Nothing was lost, so try again.", 503, "model_failed")
        question = rules.shuffled(question)
        self.number += 1
        self.current = {
            "number": self.number, "question": question.question, "options": question.options,
            "key": question.correct, "asked_at": now, "player_choice": None, "late": False, "finished": False,
        }

    def answer(self, choice, now=None):
        now = time.time() if now is None else now
        if self.status != "playing" or not self.round_open():
            raise BadMove("There is no open question.", 409, "no_round")
        if self.current["player_choice"] is not None or self.current["late"]:
            raise BadMove("You already answered this question.", 409, "already_answered")
        if not isinstance(choice, int) or not 0 <= choice <= 3:
            raise BadMove("Pick one of the four options.")
        if rules.in_time(self.current["asked_at"], now):
            self.current["player_choice"] = choice
        else:
            self.current["late"] = True
        self.finish_round(now)

    def finish_round(self, now=None):
        with trace.span(f"{self.id}:r{self.current['number']}"):
            self._finish_round(now)

    def _finish_round(self, now=None):
        current = self.current
        public = {"question": current["question"], "options": current["options"]}
        try:
            outputs = panel.ask_panel(public)
        except panel.ModelFailed:
            outputs = {}
            trace.event("quiz", "panel_failed", scoreboard_kept=True)
        fact = outputs.get("fact_checker")
        skipped = fact is not None and not fact.ok
        picks = {"player": current["player_choice"]}
        reasons = {}
        for name in CONTESTANTS:
            answer = outputs.get(name)
            picks[name] = answer.choice if answer else None
            reasons[name] = answer.reason if answer else "No answer."
        before = dict(self.scores)
        if not skipped:
            self.scores = rules.score(self.scores, current["key"], picks)
        trace.event("quiz", "round_skipped" if skipped else "round_scored", late=current["late"],
                    points={who: self.scores[who] - before.get(who, 0) for who in self.scores},
                    valid_picks=sum(p is not None for p in picks.values()))
        host = outputs.get("host")
        self.history.append({
            "number": current["number"], "question": current["question"], "options": current["options"],
            "correct": current["key"], "picks": picks, "reasons": reasons, "late": current["late"],
            "skipped": skipped, "fact_check": fact.note if fact else "",
            "host": host.line if host else "And the answer is...",
        })
        current["finished"] = True
        if self.number >= rules.ROUNDS:
            self.status = "finished"

    def view(self, now=None):
        now = time.time() if now is None else now
        open_round = None
        if self.round_open():
            left = rules.ANSWER_SECONDS - (now - self.current["asked_at"])
            open_round = {
                "number": self.current["number"],
                "question": self.current["question"],
                "options": self.current["options"],
                "seconds_left": max(0, int(left)),
            }
        result = None
        if self.status == "finished":
            result = {"outcome": "finished", "points": self.scores["player"], "effort": rules.ROUNDS}
        return {
            "id": self.id, "topic": self.topic, "status": self.status, "round": self.number, "rounds_total": rules.ROUNDS,
            "scores": dict(self.scores), "current": open_round, "history": list(self.history), "result": result,
        }


class GameStore:
    def __init__(self):
        self.games = {}
        self.lock = threading.Lock()

    def new_game(self, owner, topic, now=None):
        game = Game(topic, owner)
        game.next_round(now)
        with self.lock:
            self.games[game.id] = game
        return game

    def get(self, game_id, owner):
        game = self.games.get(game_id or "")
        if game is None or game.owner != owner:
            raise BadMove("Game not found.", 404, "not_found")
        return game
