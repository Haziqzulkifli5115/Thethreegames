import random
import re

ROUNDS = 5
ANSWER_SECONDS = 30
GRACE_SECONDS = 2
POINTS = 10
QUESTION_TRIES = 3
PLAYERS = ["player", "rookie", "professor", "joker"]
TOPIC_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9 &'\-]{1,39}")
BLOCKED_TOPIC_WORDS = {"ignore", "instruction", "instructions", "prompt", "system", "answer", "answers", "key", "correct", "reveal", "pretend"}
SUGGESTED_TOPICS = ["Space", "World geography", "Animals", "Food around the world", "Inventions", "Ancient history", "Music", "The human body"]


class BadMove(ValueError):
    def __init__(self, message, status=422, code="bad_input"):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


def clean_topic(topic):
    text = " ".join(str(topic or "").split())
    if not TOPIC_PATTERN.fullmatch(text):
        raise BadMove("Topics are 2 to 40 letters, numbers or spaces, like 'Space' or 'World geography'.")
    if set(re.split(r"[ '\-&]+", text.lower())) & BLOCKED_TOPIC_WORDS:
        raise BadMove("Pick a subject for the quiz, like 'Animals' or 'Inventions'.")
    return text


def shuffled(question, rng=random):
    order = list(range(4))
    rng.shuffle(order)
    return question.model_copy(update={
        "options": [question.options[i] for i in order],
        "correct": order.index(question.correct),
    })


def in_time(asked_at, now):
    return 0 <= now - asked_at <= ANSWER_SECONDS + GRACE_SECONDS


def score(scores, correct, choices):
    board = dict(scores)
    for who, choice in choices.items():
        board.setdefault(who, 0)
        if choice is not None and choice == correct:
            board[who] += POINTS
    return board
