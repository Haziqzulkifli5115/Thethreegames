import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import rules
from engine import GameStore
from rules import BadMove

LETTERS = "ABCD"


def show_round(view):
    current = view["current"]
    print(f"\n--- Round {current['number']} of {view['rounds_total']}  ({current['seconds_left']}s) ---")
    print(current["question"])
    for letter, option in zip(LETTERS, current["options"]):
        print(f"  {letter}. {option}")


def show_result(round_):
    print(f"\nHost: {round_['host']}")
    if round_["skipped"]:
        print(f"The fact checker threw this question out: {round_['fact_check']} No points this round.")
    print(f"Correct answer: {LETTERS[round_['correct']]}. {round_['options'][round_['correct']]}")
    for who, pick in round_["picks"].items():
        mark = "-" if pick is None else LETTERS[pick]
        note = "" if who == "player" else f"  ({round_['reasons'][who]})"
        late = " (too late!)" if who == "player" and round_["late"] else ""
        print(f"  {who:10} {mark}{late}{note}")


def main():
    print("Topics you could try: " + ", ".join(rules.SUGGESTED_TOPICS))
    store = GameStore()
    while True:
        try:
            game = store.new_game("local-player", input("Pick a topic > "))
            break
        except BadMove as error:
            print("! " + error.message)
    while game.status == "playing":
        show_round(game.view())
        raw = input("Your answer (A-D) > ").strip().upper()
        choice = LETTERS.index(raw) if raw in LETTERS and raw else -1
        try:
            game.answer(choice if choice >= 0 else 0, time.time() if choice >= 0 else time.time() + 999)
        except BadMove as error:
            print("! " + error.message)
            continue
        show_result(game.history[-1])
        print("Scores:", ", ".join(f"{k} {v}" for k, v in game.scores.items()))
        if game.status == "playing":
            try:
                game.next_round()
            except BadMove as error:
                print("! " + error.message)
                return 1
    print("\nFinal scores:", ", ".join(f"{k} {v}" for k, v in sorted(game.scores.items(), key=lambda kv: -kv[1])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
