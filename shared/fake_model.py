import json

FAKE_ANSWERS = {
    "mystery": {
        "interrogate": "I have told you everything I know, detective. Ask the others where they were while the piano was playing.",
        "search_room": "The blizzard rattles the windows, and the old floorboards creak under your feet.",
        "consult_files": "The police notes put the time of death between 23:40 and 00:05. [police_notes.md]",
    },
    "kitchen": {
        "inspect_pantry": json.dumps({"usable": ["cooked rice", "eggs", "spring onions", "frozen peas", "butter"], "rejected": []}),
        "cook": json.dumps({
            "title": "Leftover Fried Rice",
            "ingredients": ["2 cups cooked rice", "2 eggs", "3 spring onions", "1 cup frozen peas", "1 tbsp butter"],
            "steps": ["Melt the butter in a hot pan.", "Scramble the eggs and set aside.", "Fry the rice and peas for 4 minutes.", "Fold in the eggs and spring onions."],
        }),
        "nutrition": json.dumps({"calories_per_serving": 420, "tip": "Add a handful of greens for fibre."}),
        "judge": json.dumps({"score": 8, "comment": "Simple and well balanced.", "improvement": "Season with a little soy sauce."}),
    },
    "quiz": {
        "question": json.dumps({
            "question": "Which planet is known as the Red Planet?",
            "options": ["Venus", "Jupiter", "Mars", "Mercury"],
            "correct": 2,
        }),
        "answer": json.dumps({"choice": 2, "reason": "Iron oxide on its surface makes it look red."}),
        "host": json.dumps({"line": "Pens down, contestants! Let's see who knows their planets."}),
        "fact_check": json.dumps({"ok": True, "note": "The question is clear and has exactly one correct option."}),
    },
}


# More practice questions, so a five-round practice game never repeats itself. The right option
# is always number 2 (before the shuffle), like the first one, so tests can rely on it.
FAKE_QUIZ_QUESTIONS = [json.loads(FAKE_ANSWERS["quiz"]["question"])] + [
    {"question": "Which is the largest planet in our solar system?", "options": ["Saturn", "Neptune", "Jupiter", "Earth"], "correct": 2},
    {"question": "What is the closest star to Earth?", "options": ["Sirius", "Polaris", "The Sun", "Vega"], "correct": 2},
    {"question": "Which planet has the most famous rings?", "options": ["Mars", "Uranus", "Saturn", "Venus"], "correct": 2},
    {"question": "What do we call a rock from space that lands on Earth?", "options": ["Comet", "Nebula", "Meteorite", "Quasar"], "correct": 2},
    {"question": "Which planet is closest to the Sun?", "options": ["Venus", "Earth", "Mercury", "Mars"], "correct": 2},
]


def fake_question(already_asked=()):
    asked = {q.strip().lower() for q in already_asked}
    fresh = [q for q in FAKE_QUIZ_QUESTIONS if q["question"].lower() not in asked] or FAKE_QUIZ_QUESTIONS
    return json.dumps(fresh[0])


def fake_reply(game, step=None):
    answers = FAKE_ANSWERS[game]
    if step in answers:
        return answers[step]
    return next(iter(answers.values()))


def fake_usage(prompt, reply):
    return max(1, len(prompt) // 4), max(1, len(reply) // 4)
