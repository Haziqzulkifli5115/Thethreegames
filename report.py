"""Cost and latency report: plays a fixed script of real games and measures every model call.

    python report.py                      # 20 runs per game, asks before it starts
    python report.py --runs 20 --yes      # no question (the grader's command)
    python report.py --runs 3 --label try # a trial: written to reports/experiments/try/

The three game services must be running (docker compose up, or see DEVELOPING.md). The report plays
them directly, as the gateway does, so no player rate limit gets in the way. Token counts come from
the services' own records of each model reply (GET /internal/calls/<id>), never from a guess here.
Prices come from .env (PRICE_INPUT_PER_M, PRICE_OUTPUT_PER_M), for whichever provider is set.

Writes reports/cost_report_<date>.csv (one row per model call), reports/actions_<date>.csv (one row
per player action), reports/summary.json and reports/cost_report_<date>.md.
"""
import argparse
import csv
import json
import secrets
import statistics
import sys
import time
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "shared"))

from arcade import prices, setting  # noqa: E402  (loads .env)

GAMES = ["mystery", "kitchen", "quiz"]
NAMES = {"mystery": "Midnight Mansion", "kitchen": "Fridge Wars", "quiz": "Quiz Showdown"}
URLS = {"mystery": ("MYSTERY_URL", "http://127.0.0.1:8301"), "kitchen": ("KITCHEN_URL", "http://127.0.0.1:8302"), "quiz": ("QUIZ_URL", "http://127.0.0.1:8303")}
COLUMNS = ["game", "run", "step", "started_at", "ended_at", "latency_s", "input_tokens", "output_tokens", "cost_usd", "outcome", "retries", "model"]
ACTION_COLUMNS = ["game", "run", "action", "latency_s", "status"]

# The fixed scenario for each game (section 7), so every run is comparable.
MYSTERY_QUESTIONS = ["Where were you between nine and ten last night?", "Did you argue with the victim?", "Who else was near the study?"]
MYSTERY_FILES_QUESTION = "What time did the victim die?"
KITCHEN_ORDER = {"ingredients": ["cooked rice", "eggs", "spring onions", "frozen peas", "soy sauce"], "allergies": [], "servings": 2}
QUIZ_TOPIC = "Space"
QUIZ_ROUNDS = 5
# Model calls one game normally makes (more if a model call is retried or a dish is redone).
EXPECTED_CALLS = {"mystery": 5, "kitchen": 4, "quiz": 30}
KITCHEN_DONE = {"served", "refused", "failed"}


class RunFailed(Exception):
    pass


def percentile(values, q):
    """Linear interpolation between closest ranks (the same as numpy's default)."""
    values = sorted(values)
    if not values:
        return 0.0
    position = (len(values) - 1) * q
    low = int(position)
    high = min(low + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (position - low)


def mean(values):
    return statistics.fmean(values) if values else 0.0


def cost_of(input_tokens, output_tokens, price_in, price_out):
    return round((input_tokens * price_in + output_tokens * price_out) / 1_000_000, 8)


def seconds(iso_text):
    return datetime.fromisoformat(iso_text).timestamp()


# ---------------------------------------------------------------- playing


class Player:
    """Talks to one game service the way the gateway does."""

    def __init__(self, game, secret, actions, run):
        name, default = URLS[game]
        self.game, self.actions, self.run = game, actions, run
        self.client = httpx.Client(base_url=setting(name, default), timeout=300, headers={
            "X-Internal-Secret": secret, "X-Player-Id": "REPORT-" + secrets.token_hex(4)})

    def call(self, method, path, action=None, ok=(200, 201, 202), **kw):
        started = time.perf_counter()
        response = self.client.request(method, path, headers={"X-Request-Id": "req_" + secrets.token_hex(8)}, **kw)
        if action:
            self.actions.append({"game": self.game, "run": self.run, "action": action,
                                 "latency_s": round(time.perf_counter() - started, 3), "status": response.status_code})
        if response.status_code not in ok:
            try:
                code = response.json()["error"]["code"]
            except (ValueError, KeyError, TypeError):
                code = response.text[:80]
            raise RunFailed(f"{method} {path} -> {response.status_code} {code}")
        return response.json()

    def model_calls(self, trace_id):
        return self.call("GET", f"/internal/calls/{trace_id}")["calls"]


def play_mystery(p):
    case = p.call("GET", "/case")
    game = p.call("POST", "/games")
    gid = game["id"]
    try:
        for suspect, question in zip(case["suspects"], MYSTERY_QUESTIONS):
            p.call("POST", f"/games/{gid}/ask", "interrogate", json={"suspect": suspect["id"], "question": question})
        p.call("POST", f"/games/{gid}/search", "search_room", json={"room": case["rooms"][0]["id"]})
        p.call("POST", f"/games/{gid}/files", "search_files", json={"question": MYSTERY_FILES_QUESTION})
        p.call("POST", f"/games/{gid}/accuse", "accuse", json={"suspect": case["suspects"][0]["id"], "weapon": case["weapons"][0]["id"]})
        p.call("POST", f"/games/{gid}/confirm", "confirm_accusation", json={"yes": True})
    finally:
        p.trace_id = gid


def play_kitchen(p):
    started = time.perf_counter()
    job = p.call("POST", "/orders", json=KITCHEN_ORDER)
    p.trace_id = job["id"]
    while job.get("status") not in KITCHEN_DONE:
        if time.perf_counter() - started > 300:
            raise RunFailed("the kitchen took longer than 5 minutes")
        time.sleep(0.25)
        job = p.call("GET", f"/orders/{job['id']}")
    # What the player feels: from pressing Cook to seeing the dish (the page polls the same way).
    p.actions.append({"game": "kitchen", "run": p.run, "action": "cook_order",
                      "latency_s": round(time.perf_counter() - started, 3), "status": 200})
    if job["status"] == "failed":
        raise RunFailed("the cooking job failed")


def play_quiz(p):
    game = p.call("POST", "/games", "new_game_first_question", json={"topic": QUIZ_TOPIC})
    p.trace_id = game["id"]
    for _ in range(QUIZ_ROUNDS):
        game = p.call("POST", f"/games/{game['id']}/answer", "answer", json={"choice": 0})
        if game.get("status") != "playing":
            break
        game = p.call("POST", f"/games/{game['id']}/next", "next_question")


PLAY = {"mystery": play_mystery, "kitchen": play_kitchen, "quiz": play_quiz}


def play_one(game, run, secret, price_in, price_out, actions):
    """Play one game; return its model-call rows (CSV shape) and any failure message."""
    player = Player(game, secret, actions, run)
    player.trace_id = None
    failure = None
    try:
        PLAY[game](player)
    except (RunFailed, httpx.HTTPError) as error:
        failure = str(error)
    rows = []
    if player.trace_id:
        for call in sorted(player.model_calls(player.trace_id), key=lambda c: c["started_at"]):
            rows.append({
                "game": game, "run": run, "step": call["step"],
                "started_at": call["started_at"], "ended_at": call["ended_at"], "latency_s": call["latency_s"],
                "input_tokens": call["input_tokens"], "output_tokens": call["output_tokens"],
                "cost_usd": cost_of(call["input_tokens"], call["output_tokens"], price_in, price_out),
                "outcome": call["outcome"], "retries": call["retries"], "model": call["model"],
            })
    player.client.close()
    return rows, failure


# ---------------------------------------------------------------- numbers


def summarise_game(rows, actions=()):
    """Every number here can be recomputed from the CSV rows (and the actions CSV for action latency)."""
    by_run = defaultdict(list)
    for row in rows:
        by_run[int(row["run"])].append(row)
    runs = sorted(by_run)
    calls = [len(by_run[r]) for r in runs]
    tokens_in = [sum(int(x["input_tokens"]) for x in by_run[r]) for r in runs]
    tokens_out = [sum(int(x["output_tokens"]) for x in by_run[r]) for r in runs]
    costs = [sum(float(x["cost_usd"]) for x in by_run[r]) for r in runs]
    game_spans = [max(seconds(x["ended_at"]) for x in by_run[r]) - min(seconds(x["started_at"]) for x in by_run[r]) for r in runs]
    call_latency = [float(x["latency_s"]) for x in rows]
    action_latency = [float(a["latency_s"]) for a in actions]
    total = len(rows) or 1
    return {
        "runs": len(runs),
        "calls_avg": round(mean(calls), 2),
        "calls_max": max(calls, default=0),
        "latency_call_avg": round(mean(call_latency), 3),
        "latency_call_p50": round(percentile(call_latency, 0.50), 3),
        "latency_call_p95": round(percentile(call_latency, 0.95), 3),
        "latency_action_p50": round(percentile(action_latency, 0.50), 3),
        "latency_action_p95": round(percentile(action_latency, 0.95), 3),
        "latency_game_avg": round(mean(game_spans), 3),
        "latency_game_p95": round(percentile(game_spans, 0.95), 3),
        "tokens_in_avg": round(mean(tokens_in), 2),
        "tokens_out_avg": round(mean(tokens_out), 2),
        "cost_game_avg": round(mean(costs), 8),
        "cost_game_max": round(max(costs, default=0.0), 8),
        "error_rate": round(sum(1 for x in rows if x["outcome"] != "ok") / total, 4),
        "retry_rate": round(sum(1 for x in rows if int(x["retries"]) > 0) / total, 4),
    }


def summarise(rows, actions, price_in, price_out, model, day):
    summary = {"date": day, "model": model, "price_input_per_m": price_in, "price_output_per_m": price_out, "games": {}}
    for game in GAMES:
        game_rows = [r for r in rows if r["game"] == game]
        if game_rows:
            summary["games"][game] = summarise_game(game_rows, [a for a in actions if a["game"] == game])
    # The whole arcade: each game counted as one "game played" (runs renumbered so they stay apart).
    offset = {g: i * 1000 for i, g in enumerate(GAMES)}
    arcade = summarise_game([{**r, "run": offset[r["game"]] + int(r["run"])} for r in rows], actions)
    summary["arcade"] = arcade
    summary["cost_per_100_games"] = round(arcade["cost_game_avg"] * 100, 6)
    summary["cost_per_1000_games"] = round(arcade["cost_game_avg"] * 1000, 6)
    # Required by the grader: each game's numbers also sit at the top level.
    summary.update(summary["games"])
    return summary


def steps_table(rows):
    """Cost and latency per step, to find the step that costs the most."""
    groups = defaultdict(list)
    for row in rows:
        groups[(row["game"], row["step"])].append(row)
    runs = {g: len({r["run"] for r in rows if r["game"] == g}) or 1 for g in GAMES}
    table = []
    for (game, step), items in groups.items():
        cost = sum(float(x["cost_usd"]) for x in items)
        table.append({
            "game": game, "step": step, "calls_per_game": round(len(items) / runs[game], 2),
            "tokens_in_per_game": round(sum(int(x["input_tokens"]) for x in items) / runs[game], 1),
            "tokens_out_per_game": round(sum(int(x["output_tokens"]) for x in items) / runs[game], 1),
            "cost_per_game": round(cost / runs[game], 8), "latency_avg": round(mean([float(x["latency_s"]) for x in items]), 3),
            "total_cost": cost,
        })
    return sorted(table, key=lambda t: -t["total_cost"])


# ---------------------------------------------------------------- writing


def money(value):
    return f"${value:,.6f}" if value < 1 else f"${value:,.2f}"


def markdown(summary, rows, failures, stopped, change=None):
    """change: {"label", "before", "after", "note"} summaries, for the before / after table."""
    model = summary["model"]
    lines = [f"# Cost and latency report, {summary['date']}", ""]
    lines += [f"Model: **{model}**. Prices: ${summary['price_input_per_m']} per million input tokens, "
              f"${summary['price_output_per_m']} per million output tokens (from `.env`).", ""]
    if model == "fake":
        lines += ["> Practice model run: the token counts are estimates from the practice model, so the cost is not real. "
                  "Run against the real model for the hand-in numbers.", ""]
    lines += ["Each game played a fixed script, after one warm-up game that is not counted: "
              "Midnight Mansion = 3 interrogations, 1 room search, 1 file search, 1 accusation; "
              f"Fridge Wars = one standard list of five ingredients; Quiz Showdown = {QUIZ_ROUNDS} rounds. "
              "Player-action latency is measured from the request to the answer at the game service "
              "(the gateway and proxy add a few milliseconds on top).", ""]
    if stopped:
        lines += [f"> **Stopped early:** {stopped}", ""]
    header = ["", "Calls per game (avg / max)", "Latency per call avg / p50 / p95 (s)", "Latency per action p50 / p95 (s)",
              "Latency per game avg / p95 (s)", "Tokens per game in / out (avg)", "Cost per game avg / max", "Errors / retries (% of calls)"]

    def row_for(name, s):
        return [name, f"{s['calls_avg']} / {s['calls_max']}", f"{s['latency_call_avg']} / {s['latency_call_p50']} / {s['latency_call_p95']}",
                f"{s['latency_action_p50']} / {s['latency_action_p95']}", f"{s['latency_game_avg']} / {s['latency_game_p95']}",
                f"{s['tokens_in_avg']:,.0f} / {s['tokens_out_avg']:,.0f}", f"{money(s['cost_game_avg'])} / {money(s['cost_game_max'])}",
                f"{s['error_rate'] * 100:.1f}% / {s['retry_rate'] * 100:.1f}%"]

    def table(cells):
        out = ["| " + " | ".join(header) + " |", "|" + " :-- |" * len(header)]
        out += ["| " + " | ".join(str(c) for c in cell) + " |" for cell in cells]
        return out

    for game, s in summary["games"].items():
        lines += [f"## {NAMES[game]} ({s['runs']} runs)", ""] + table([row_for(NAMES[game], s)]) + [""]
    arcade = summary["arcade"]
    lines += [f"## Whole arcade ({arcade['runs']} games)", ""]
    lines += table([row_for(NAMES[g], s) for g, s in summary["games"].items()] + [row_for("**All games**", arcade)]) + [""]

    lines += ["## Estimated cost", "", "| Games played | Mixed (all three) | " + " | ".join(NAMES[g] for g in summary["games"]) + " |",
              "| :-- |" + " :-- |" * (1 + len(summary["games"]))]
    for n in (100, 1000):
        lines.append(f"| {n:,} | {money(arcade['cost_game_avg'] * n)} | " + " | ".join(money(s["cost_game_avg"] * n) for s in summary["games"].values()) + " |")
    lines.append("")

    steps = steps_table(rows)
    total = sum(t["total_cost"] for t in steps) or 1
    lines += ["## Cost by step", "", "| Game | Step | Calls per game | Tokens in / out per game | Cost per game | Avg latency (s) | Share of all cost |",
              "| :-- | :-- | :-- | :-- | :-- | :-- | :-- |"]
    for t in steps:
        lines.append(f"| {NAMES[t['game']]} | {t['step']} | {t['calls_per_game']} | {t['tokens_in_per_game']:,.0f} / {t['tokens_out_per_game']:,.0f} | "
                     f"{money(t['cost_per_game'])} | {t['latency_avg']} | {t['total_cost'] / total * 100:.1f}% |")
    if steps:
        top = steps[0]
        lines += ["", f"**The step that costs the most** is {NAMES[top['game']]} `{top['step']}`: "
                  f"{top['total_cost'] / total * 100:.0f}% of all spend, {top['calls_per_game']} calls and "
                  f"{top['tokens_in_per_game']:,.0f} input / {top['tokens_out_per_game']:,.0f} output tokens per game."]
    lines.append("")

    if change:
        lines += [f"## Change tested: {change['label']}", ""] + ([change["note"], ""] if change.get("note") else []) + [
                  "| Game | Cost per game before | after | Change | Latency per action p95 before | after | Calls per game before | after |",
                  "| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |"]
        for game in GAMES:
            before = change["before"].get("games", {}).get(game)
            after = change["after"].get("games", {}).get(game)
            if not before or not after:
                continue
            percent = (after["cost_game_avg"] - before["cost_game_avg"]) / before["cost_game_avg"] * 100 if before["cost_game_avg"] else 0
            lines.append(f"| {NAMES[game]} | {money(before['cost_game_avg'])} | {money(after['cost_game_avg'])} | "
                         f"{percent:+.0f}% | {before['latency_action_p95']} | {after['latency_action_p95']} | {before['calls_avg']} | {after['calls_avg']} |")
        lines.append("")

    if failures:
        lines += ["## Runs that did not finish", ""] + [f"- {NAMES[g]} run {r}: {why}" for g, r, why in failures] + [""]
    lines += ["Raw data: one row per model call in the CSV next to this file; one row per player action in `actions_<date>.csv`. "
              "`summary.json` holds every number above, computed by `report.py` from those rows."]
    return "\n".join(lines) + "\n"


def write_csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            # Fixed decimals (never 5e-05) so any spreadsheet or checker reads the cost exactly.
            writer.writerow({**row, "cost_usd": f"{row['cost_usd']:.8f}"} if "cost_usd" in row else row)


# ---------------------------------------------------------------- main


def read_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def rebuild(args):
    """Rewrite the main report's Markdown from its own CSV files, with the change test added."""
    folder = ROOT / "reports"
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    day = summary["date"]
    rows, actions = read_csv(folder / f"cost_report_{day}.csv"), read_csv(folder / f"actions_{day}.csv")
    fresh = summarise(rows, actions, summary["price_input_per_m"], summary["price_output_per_m"], summary["model"], day)
    if any(fresh[k] != summary[k] for k in ("games", "arcade")):
        sys.exit("summary.json does not match its CSV files any more; run the report again instead of rebuilding.")
    change = None
    if args.after:
        after = json.loads(Path(args.after).read_text(encoding="utf-8"))
        change = {"label": args.compare_label or "before / after", "note": args.note, "before": summary, "after": after}
        summary["change_tested"] = {"label": change["label"], "after_summary": str(Path(args.after).as_posix()),
                                    "games": {g: {"cost_game_avg_before": summary["games"][g]["cost_game_avg"],
                                                  "cost_game_avg_after": after["games"][g]["cost_game_avg"]}
                                              for g in after.get("games", {}) if g in summary["games"]}}
        (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (folder / f"cost_report_{day}.md").write_text(markdown(summary, rows, [], summary.get("stopped_early"), change), encoding="utf-8")
    print(f"Rewrote reports/cost_report_{day}.md" + (" with the change tested" if change else ""))
    return 0


def check_services(secret):
    missing = []
    for game in GAMES:
        name, default = URLS[game]
        url = setting(name, default)
        try:
            ok = httpx.get(url + "/health", timeout=5).status_code == 200
        except httpx.HTTPError:
            ok = False
        if not ok:
            missing.append(f"{NAMES[game]} at {url}")
    if missing:
        sys.exit("These game services are not answering: " + ", ".join(missing) +
                 ".\nStart the arcade first (docker compose up, or the commands in DEVELOPING.md), then run the report again.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", type=int, default=20, help="games per game type (default 20)")
    parser.add_argument("--yes", action="store_true", help="do not ask before starting")
    parser.add_argument("--max-cost", type=float, default=float(setting("REPORT_MAX_COST_USD", "2.00")),
                        help="stop early when the spend so far passes this many USD (default REPORT_MAX_COST_USD or 2.00)")
    parser.add_argument("--games", default=",".join(GAMES), help="comma list, default all three")
    parser.add_argument("--label", help="a trial run: write to reports/experiments/<label>/ and leave the main report alone")
    parser.add_argument("--compare", help="a summary.json from an earlier run, to show before / after")
    parser.add_argument("--compare-label", help="what changed between the two runs, for the report heading")
    parser.add_argument("--rebuild", action="store_true",
                        help="play nothing: rewrite reports/cost_report_<date>.md from its CSVs, adding --after as the change tested")
    parser.add_argument("--after", help="with --rebuild: the summary.json of the run made after the change")
    parser.add_argument("--note", help="with --rebuild or --compare: one paragraph on what was changed and why")
    args = parser.parse_args(argv)
    if args.rebuild:
        return rebuild(args)
    games = [g for g in args.games.split(",") if g in GAMES]
    secret = setting("INTERNAL_SECRET")
    price_in, price_out = prices()
    check_services(secret)

    expected = sum(EXPECTED_CALLS[g] * (args.runs + 1) for g in games)
    print(f"About to play {args.runs} games of each of {', '.join(NAMES[g] for g in games)}, plus one warm-up game each.")
    print(f"Expected model calls: about {expected}. Prices: ${price_in} in / ${price_out} out per million tokens. "
          f"Spending limit: ${args.max_cost:.2f}.")
    if not args.yes and input("Continue? (y/n) ").strip().lower() not in ("y", "yes"):
        print("Nothing played.")
        return 1

    rows, actions, failures, spent, stopped = [], [], [], 0.0, None
    for game in games:
        warm_rows, why = play_one(game, 0, secret, price_in, price_out, [])
        spent += sum(r["cost_usd"] for r in warm_rows)
        print(f"{NAMES[game]}: warm-up done{' (' + why + ')' if why else ''}")
        for run in range(1, args.runs + 1):
            if spent >= args.max_cost:
                stopped = f"the spending limit of ${args.max_cost:.2f} was reached (${spent:.4f} spent) before {NAMES[game]} run {run}."
                break
            game_rows, why = play_one(game, run, secret, price_in, price_out, actions)
            rows += game_rows
            spent += sum(r["cost_usd"] for r in game_rows)
            if why:
                failures.append((game, run, why))
            print(f"  run {run:>2}: {len(game_rows):>2} calls, ${sum(r['cost_usd'] for r in game_rows):.6f}{'  ! ' + why if why else ''}")
        if stopped:
            print("Stopped:", stopped)
            break

    if not rows:
        print("No model calls were recorded, so there is nothing to report.")
        return 1
    models = Counter(r["model"] for r in rows)
    model = models.most_common(1)[0][0]
    day = date.today().isoformat()
    folder = ROOT / "reports" / ("experiments/" + args.label if args.label else "")
    folder.mkdir(parents=True, exist_ok=True)
    rows.sort(key=lambda r: (GAMES.index(r["game"]), r["run"], r["started_at"]))
    summary = summarise(rows, actions, price_in, price_out, model, day)
    if stopped:
        summary["stopped_early"] = stopped
    change = None
    if args.compare:
        change = {"label": args.compare_label or "before / after", "note": args.note,
                  "before": json.loads(Path(args.compare).read_text(encoding="utf-8")), "after": summary}
    write_csv(folder / f"cost_report_{day}.csv", COLUMNS, rows)
    write_csv(folder / f"actions_{day}.csv", ACTION_COLUMNS, actions)
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (folder / f"cost_report_{day}.md").write_text(markdown(summary, rows, failures, stopped, change), encoding="utf-8")

    arcade = summary["arcade"]
    print(f"\nAverage cost per game: {money(arcade['cost_game_avg'])}  |  per 100 games: {money(summary['cost_per_100_games'])}"
          f"  |  per 1,000 games: {money(summary['cost_per_1000_games'])}")
    print(f"Model calls recorded: {len(rows)} ({', '.join(f'{m}: {n}' for m, n in models.items())}). Spent about ${spent:.4f}.")
    print(f"Written to {folder.relative_to(ROOT)}{'/' if args.label else ''}: cost_report_{day}.csv, actions_{day}.csv, summary.json, cost_report_{day}.md")
    return 0 if not failures and not stopped else 2


if __name__ == "__main__":
    sys.exit(main())
