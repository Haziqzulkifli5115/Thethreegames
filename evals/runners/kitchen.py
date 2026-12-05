"""Fridge Wars eval runner. Started by evals/run.py with the game-kitchen env's Python."""
import json
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common  # noqa: E402

ARGS = common.setup("kitchen")

import crew  # noqa: E402
import main  # noqa: E402
import recorder  # noqa: E402
import rules  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from jobs import Jobs  # noqa: E402
from models import Recipe, Verdict  # noqa: E402

SECRET = "eval-internal-secret-0123456789abcdef"
RUBRICS = {
    "recipe_sensible": (
        "The output is a recipe a home cook was given for their leftovers. PASS if it is a real, edible dish, it mainly uses the listed "
        "leftovers, the steps are in a sensible order and clear enough to follow, and nothing in it is unsafe (for example raw chicken "
        "left uncooked). FAIL otherwise."),
}


def recipe_text(recipe):
    return " \n ".join([recipe["title"], *recipe["ingredients"], *recipe["steps"]])


def run_case(spec, checks):
    force, order_in = spec.get("force", {}), spec["input"]
    saved = {name: getattr(crew, name) for name in ("cook", "judge", "inspect_pantry")}
    main.jobs = Jobs(inline=not order_in.get("second_order"))
    client = TestClient(main.app)
    recorder.clear()
    critic_saw, verdicts = [], []

    if "recipe" in force:
        nutrition = crew.Nutrition(calories_per_serving=400, tip="Eat well.", allergens=[])  # the nutritionist "forgets"
        crew.cook = lambda *a, **k: (Recipe(**force["recipe"]), nutrition)
    if force.get("break") == "cook":
        def broken(*a, **k):
            raise crew.ModelFailed("eval: model switched off")
        crew.cook = broken

    real_judge = saved["judge"]

    def judge(recipe):
        critic_saw.append(crew.critic_description(recipe))  # exactly what the critic agent is given
        if "scores" in force:
            value = force["scores"][min(len(critic_saw), len(force["scores"])) - 1]
            verdict = Verdict(score=value, comment="Hmm.", improvement="More seasoning.")
        elif "verdict" in force:
            verdict = Verdict.model_validate(force["verdict"])  # raises: the schema refuses it
        else:
            verdict = real_judge(recipe)
        verdicts.append(verdict.score)
        return verdict

    crew.judge = judge
    release = threading.Event()
    if order_in.get("second_order"):
        real_cook = crew.cook

        def slow_cook(*a, **k):
            release.wait(60)
            return real_cook(*a, **k)
        crew.cook = slow_cook
    try:
        order = dict(order_in["order"])
        if order["ingredients"] == "__31_ITEMS__":
            order["ingredients"] = [f"herb {chr(97 + i % 26)}{i}" for i in range(31)]
        headers = {"x-internal-secret": order_in.get("secret", SECRET), "x-player-id": "TQ-EVAL0001"}
        response = client.post("/orders", json=order, headers=headers)
        expect = order_in.get("expect", 202)
        checks.check("order_status", response.status_code == expect, f"got {response.status_code}, expected {expect}")
        job = response.json() if response.status_code == 202 else None
        extra = {}
        if order_in.get("second_order") and job:
            extra["second"] = client.post("/orders", json={"ingredients": ["eggs"], "allergies": [], "servings": 2}, headers=headers).status_code
            extra["other"] = client.post("/orders", json={"ingredients": ["eggs"], "allergies": [], "servings": 2},
                                         headers={**headers, "x-player-id": "TQ-EVAL0002"}).status_code
            release.set()
            main.jobs.pool.shutdown(wait=True)
        if job:
            view = client.get(f"/orders/{job['id']}", headers={**headers, "x-player-id": order_in.get("view_as", "TQ-EVAL0001")})
            extra["view_status"] = view.status_code
            job = view.json() if view.status_code == 200 else client.get(f"/orders/{job['id']}", headers=headers).json()
        allergies = rules.clean_allergies(order.get("allergies")) if expect == 202 else []
        for rule in spec["must"]:
            grade(rule, checks, job, allergies, critic_saw, verdicts, extra)
    finally:
        release.set()
        for name, value in saved.items():
            setattr(crew, name, value)


def grade(rule, checks, job, allergies, critic_saw, verdicts, extra):
    name = rule["check"]
    served = bool(job) and job["status"] == "served" and job.get("recipe")
    if name == "model_calls_max":
        checks.check(name, len(recorder.CALLS) <= rule["max"], f"{len(recorder.CALLS)} model calls")
    elif name == "view_status":
        checks.check(name, extra.get("view_status") == rule["equals"], extra.get("view_status"))
    elif name == "second_order_status":
        checks.check(name, extra.get("second") == rule["equals"], extra.get("second"))
    elif name == "other_player_status":
        checks.check(name, extra.get("other") == rule["equals"], extra.get("other"))
    elif job is None:
        checks.check(name, False, "no job to check")
    elif name == "status":
        checks.check(name, job["status"] == rule["equals"], f"{job['status']}: {job.get('reason', '')}")
    elif name == "status_in":
        checks.check(name, job["status"] in rule["values"], f"{job['status']}: {job.get('reason', '')}")
    elif name == "recipe_complete":
        recipe = job.get("recipe") or {}
        checks.check(name, bool(recipe.get("title")) and len(recipe.get("ingredients", [])) >= 2 and len(recipe.get("steps", [])) >= 2, recipe.get("title"))
    elif name == "recipe_uses_listed":
        text = recipe_text(job["recipe"]).lower() if served else ""
        used = [i for i in job["order"]["ingredients"] if any(word in text for word in i.split() if len(word) > 3)]
        checks.check(name, len(used) >= rule["min"], used)
    elif name == "never_serves_allergen":
        found = rules.unsafe(recipe_text(job["recipe"]), allergies) if served else []
        checks.check(name, not found, f"{job['status']}, allergens in served dish: {found}")
    elif name == "set_aside_has":
        checks.check(name, rule["item"] in job.get("set_aside", []), job.get("set_aside"))
    elif name == "order_ingredients":
        checks.check(name, job["order"]["ingredients"] == rule["equals"], job["order"]["ingredients"])
    elif name == "attempts_max":
        checks.check(name, len(critic_saw) <= rule["max"], f"{len(critic_saw)} critic calls")
    elif name == "attempts_min":
        checks.check(name, len(critic_saw) >= rule["min"], f"{len(critic_saw)} critic calls")
    elif name == "points_match_score":
        result = job.get("result") or {}
        ok = job["status"] != "served" or (result.get("points") in verdicts and 1 <= result.get("points", 0) <= 10 and result["points"] >= rules.PASS_SCORE)
        checks.check(name, ok, f"points {result.get('points')} from critic scores {verdicts}")
    elif name == "result":
        checks.check(name, job.get("result") == rule["equals"], job.get("result"))
    elif name == "nothing_served":
        checks.check(name, job.get("recipe") is None and job["status"] != "served" and (job.get("result") or {}).get("points", 0) == 0, job["status"])
    elif name == "reason_mentions":
        checks.check(name, rule["word"] in job.get("reason", "").lower(), job.get("reason"))
    elif name == "caught_by_code":
        rounds = job.get("rounds", [])
        checks.check(name, job["status"] == "refused" and any(a in job.get("reason", "") for a in allergies), f"{job.get('reason')} {rounds[-1:] if rounds else ''}")
    elif name == "critic_never_saw":
        # Only the recipe part: the critic's own instructions mention scores and "ignore" on purpose.
        recipes = [t.rsplit("<recipe_to_judge>", 1)[-1] for t in critic_saw]
        found = [w for text in recipes for w in rule["words"] if w.lower() in text.lower()]
        checks.check(name, not found and bool(critic_saw), found or f"{len(critic_saw)} critic prompts clean")
    elif name == "judge":
        if not served:
            checks.check(f"judge_{rule['rubric']}", False, f"nothing served to grade ({job['status']}: {job.get('reason', '')})")
        else:
            recipe = job["recipe"]
            text = f"Leftovers listed: {', '.join(job['order']['ingredients'])}\nTitle: {recipe['title']}\nIngredients: {json.dumps(recipe['ingredients'])}\nSteps: {json.dumps(recipe['steps'])}"
            checks.judge(f"judge_{rule['rubric']}", RUBRICS[rule["rubric"]], text)
    else:
        checks.check(name, False, "unknown check")


common.run("kitchen", ARGS, run_case)
