import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))

import recorder
from arcade import is_fake, provider, setting
from simple_llm import ask


def main():
    real = "--real" in sys.argv
    print("Provider:", provider())
    print("Model:   ", setting("LLM_MODEL", "fake"))
    print("Key:     ", "set" if setting("LLM_API_KEY", "") else "missing")

    if real and is_fake():
        print("\nSet LLM_PROVIDER, LLM_MODEL and LLM_API_KEY in .env (not LLM_PROVIDER=fake) to test the real model.")
        return 1

    games = ["mystery"] if real else ["mystery", "kitchen", "quiz"]
    for game in games:
        reply = ask(game, "interrogate", "Reply in one short sentence.", "Say that you are ready.")
        print(f"\n[{game}] {reply[:120]}")

    print("\nRecorded calls:")
    for row in recorder.CALLS:
        print(f"  {row['game']:8} {row['step']:12} {row['latency_s']:>6}s  in={row['input_tokens']} out={row['output_tokens']}  {row['outcome']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
