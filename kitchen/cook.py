import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from jobs import Jobs, OrderError


def main():
    parser = argparse.ArgumentParser(description="Cook one Fridge Wars dish in the terminal.")
    parser.add_argument("ingredients", help='Comma-separated leftovers, e.g. "cooked rice, eggs, spring onions"')
    parser.add_argument("--allergy", action="append", default=[], help="An allergy, e.g. --allergy dairy (repeat for more)")
    parser.add_argument("--servings", type=int, default=2)
    args = parser.parse_args()

    kitchen = Jobs(inline=True)
    try:
        job = kitchen.start("local-player", [i.strip() for i in args.ingredients.split(",")], args.allergy, args.servings)
    except OrderError as error:
        print("! " + error.message)
        return 1

    print(*job["progress"], sep="\n")
    if job["set_aside"]:
        print("Set aside:", ", ".join(job["set_aside"]))
    for round_ in job["rounds"]:
        print(f"  Attempt {round_['attempt']}: score {round_['score']} - {round_['comment']}")
    print(f"\nResult: {job['status'].upper()}")
    if job["recipe"]:
        recipe = job["recipe"]
        print(f"\n{recipe['title']}\n")
        print(*("- " + i for i in recipe["ingredients"]), sep="\n")
        print()
        print(*(f"{n}. {s}" for n, s in enumerate(recipe["steps"], 1)), sep="\n")
        print(f"\n{job['nutrition']['calories_per_serving']} kcal per serving. Tip: {job['nutrition']['tip']}")
    if job["reason"]:
        print("Reason:", job["reason"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
