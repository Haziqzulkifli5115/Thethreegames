import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import case
from games import GameError, GameStore

HELP = """Commands:
  ask <suspect> <question>     e.g. ask s3 What did you see at 23:30?
  search <room>                e.g. search r1
  files <question>             e.g. files When did he die?
  accuse <suspect> <weapon>    e.g. accuse s1 w2
  look                         show clues found and questions left
  help, quit"""


def show_case():
    view = case.public_view()
    print(f"\n=== {view['title']} ===\n{view['intro']}\n")
    print("Suspects: " + ", ".join(f"{s['id']} {s['name']} ({s['role']})" for s in view["suspects"]))
    print("Rooms:    " + ", ".join(f"{r['id']} {r['name']}" for r in view["rooms"]))
    print("Weapons:  " + ", ".join(f"{w['id']} {w['name']}" for w in view["weapons"]))
    print("\n" + HELP + "\n")


def play_events(events, already_seen):
    game, streamed = None, ""
    for event in events:
        if event["type"] == "token":
            if not streamed:
                print("  ", end="")
            print(event["text"], end="", flush=True)
            streamed += event["text"]
        elif event["type"] == "error":
            print("\n! " + event["error"]["message"])
        elif event["type"] == "game":
            game = event["game"]
    if streamed:
        print()
    for line in game["history"][already_seen:]:
        if line["who"] == "Detective" or (streamed and line["text"].strip() == streamed.strip()):
            continue
        print(f"  [{line['who']}] {line['text']}")
    return game


def main():
    store = GameStore()
    player = "local-player"
    game = store.new_game(player)
    show_case()
    while game["status"] == "playing":
        if game["pending_confirm"]:
            answer = input(game["pending_confirm"]["question"] + " (y/n) > ").strip().lower()
            game = play_events(store.confirm(game["id"], player, answer == "y"), len(game["history"]))
            continue
        try:
            raw = input(f"\n[{game['questions_left']} questions left] > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        command, _, rest = raw.partition(" ")
        try:
            if command == "ask":
                suspect, _, question = rest.partition(" ")
                events = store.act(game["id"], player, "ask", {"suspect": suspect, "question": question})
            elif command == "search":
                events = store.act(game["id"], player, "search", {"room": rest.strip()})
            elif command == "files":
                events = store.act(game["id"], player, "files", {"question": rest})
            elif command == "accuse":
                suspect, _, weapon = rest.partition(" ")
                events = store.act(game["id"], player, "accuse", {"suspect": suspect, "weapon": weapon.strip()})
            elif command == "look":
                print("Clues:", *game["clues"] or ["none yet"], sep="\n  - ")
                continue
            elif command == "quit":
                break
            else:
                print(HELP)
                continue
            game = play_events(events, len(game["history"]))
        except GameError as error:
            print("! " + error.message)
    print(f"\nGame over: {game['status']}.")


if __name__ == "__main__":
    main()
