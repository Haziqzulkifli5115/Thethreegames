import json
from pathlib import Path

DATA = Path(__file__).parent / "data"

MAX_QUESTIONS = 12
MAX_QUESTION_LENGTH = 200
MAX_TOKENS_PER_GAME = 20000

PUBLIC = json.loads((DATA / "case.json").read_text(encoding="utf-8"))
SUSPECTS = {s["id"]: s for s in PUBLIC["suspects"]}
ROOMS = {r["id"]: r for r in PUBLIC["rooms"]}
WEAPONS = {w["id"]: w for w in PUBLIC["weapons"]}
CLUES = {clue["id"]: clue["text"] for room in PUBLIC["rooms"] for clue in room["clues"]}


def clue_texts(clue_ids):
    return [CLUES[clue_id] for clue_id in clue_ids if clue_id in CLUES]


def public_view():
    return {
        "title": PUBLIC["title"],
        "intro": PUBLIC["intro"],
        "victim": PUBLIC["victim"],
        "suspects": [{"id": s["id"], "name": s["name"], "role": s["role"]} for s in PUBLIC["suspects"]],
        "rooms": [{"id": r["id"], "name": r["name"]} for r in PUBLIC["rooms"]],
        "weapons": PUBLIC["weapons"],
        "max_questions": MAX_QUESTIONS,
        "max_question_length": MAX_QUESTION_LENGTH,
    }


def judge(suspect_id, weapon_id):
    solution = json.loads((DATA / "solution.json").read_text(encoding="utf-8"))
    return suspect_id == solution["killer"] and weapon_id == solution["weapon"]
