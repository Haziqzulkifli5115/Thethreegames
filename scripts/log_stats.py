"""A small dashboard over the structured logs (brief 9.2 and 9.3).

    python scripts/log_stats.py                      # var/logs/*.log, all days kept
    python scripts/log_stats.py --request req_8f2a...  # every line of one click, every service
    docker compose logs --no-color | python scripts/log_stats.py -   # from the Docker stack
    python scripts/log_stats.py --alerts             # exit 1 if an alert fires (for a cron job)

Shows per service: lines per level, requests, error rate, p50/p95 request latency.
Per game and model: model calls, p50/p95 call latency, tokens, cost, cost per game.
Uses only the standard library. Reads only the log lines, which hold no secrets.
"""
import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def percentile(values, p):
    if not values:
        return None
    values = sorted(values)
    k = (len(values) - 1) * p / 100
    low = int(k)
    high = min(low + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (k - low)


def rows_from(lines):
    for line in lines:
        start = line.find("{")  # docker compose prefixes lines with "gateway-1  | "
        if start < 0:
            continue
        try:
            row = json.loads(line[start:])
        except ValueError:
            continue
        if isinstance(row, dict) and "service" in row and "level" in row:
            yield row


def read(source):
    if source == "-":
        return list(rows_from(sys.stdin))
    folder = Path(source)
    rows = []
    for path in sorted(folder.glob("*.log*")):
        with open(path, encoding="utf-8", errors="replace") as lines:
            rows.extend(rows_from(lines))
    return rows


def summarise(rows):
    services = defaultdict(lambda: {"levels": Counter(), "requests": 0, "errors": 0, "rejected": 0, "latency": []})
    models = defaultdict(lambda: {"calls": 0, "failed": 0, "latency": [], "in": 0, "out": 0, "cost": 0.0, "games": set()})
    events = Counter()
    for row in rows:
        s = services[row["service"]]
        s["levels"][row["level"]] += 1
        event = row.get("event")
        if event == "request":
            s["requests"] += 1
            status = int(row.get("status") or 0)
            s["errors"] += status >= 500
            s["rejected"] += 400 <= status < 500
            if row.get("latency_ms") is not None:
                s["latency"].append(row["latency_ms"])
        elif event == "model_call":
            m = models[(row.get("game") or row["service"], row.get("model") or "?")]
            m["calls"] += 1
            m["failed"] += row.get("outcome") != "ok"
            m["latency"].append(row.get("latency_ms") or 0)
            m["in"] += row.get("input_tokens") or 0
            m["out"] += row.get("output_tokens") or 0
            m["cost"] += row.get("cost_usd") or 0
            if row.get("game_id"):
                m["games"].add(row["game_id"])
        elif event and row["level"] in ("WARNING", "ERROR"):
            events[event] += 1
    return services, models, events


def report(rows):
    services, models, events = summarise(rows)
    out = []
    out.append(f"{len(rows)} log lines\n")
    out.append(f"{'service':10} {'INFO':>6} {'WARN':>6} {'ERROR':>6} {'requests':>9} {'4xx':>5} {'5xx':>5} {'err %':>6} {'p50 ms':>7} {'p95 ms':>7}")
    for name in sorted(services):
        s = services[name]
        rate = 100 * s["errors"] / s["requests"] if s["requests"] else 0
        p50, p95 = percentile(s["latency"], 50), percentile(s["latency"], 95)
        out.append(f"{name:10} {s['levels']['INFO']:>6} {s['levels']['WARNING']:>6} {s['levels']['ERROR'] + s['levels']['CRITICAL']:>6} "
                   f"{s['requests']:>9} {s['rejected']:>5} {s['errors']:>5} {rate:>6.1f} {fmt(p50):>7} {fmt(p95):>7}")
    if models:
        out.append("")
        out.append(f"{'game':8} {'model':22} {'calls':>6} {'fail':>5} {'p50 ms':>7} {'p95 ms':>7} {'tokens in':>10} {'out':>8} {'cost $':>10} {'$ / game':>10}")
        for (game, model), m in sorted(models.items()):
            per_game = m["cost"] / len(m["games"]) if m["games"] else 0
            out.append(f"{game:8} {model[:22]:22} {m['calls']:>6} {m['failed']:>5} {fmt(percentile(m['latency'], 50)):>7} "
                       f"{fmt(percentile(m['latency'], 95)):>7} {m['in']:>10} {m['out']:>8} {m['cost']:>10.6f} {per_game:>10.6f}")
    if events:
        out.append("\nWarnings and errors by event (attacks, refusals, failed checks):")
        for event, count in events.most_common(15):
            out.append(f"  {count:>5}  {event}")
    return "\n".join(out)


def fmt(value):
    return "-" if value is None else f"{value:.0f}"


def alerts(rows, p95_ms, error_pct, daily_cost):
    services, models, _ = summarise(rows)
    fired = []
    for name, s in services.items():
        if s["requests"] >= 20:
            rate = 100 * s["errors"] / s["requests"]
            if rate > error_pct:
                fired.append(f"{name}: error rate {rate:.1f}% > {error_pct}%")
    for (game, model), m in models.items():
        p95 = percentile(m["latency"], 95)
        if p95 and p95 > p95_ms:
            fired.append(f"{game}/{model}: p95 model latency {p95:.0f} ms > {p95_ms} ms")
    by_day = defaultdict(float)
    for row in rows:
        if row.get("event") == "model_call":
            by_day[row["time"][:10]] += row.get("cost_usd") or 0
    for day, total in sorted(by_day.items()):
        if total > daily_cost:
            fired.append(f"{day}: model cost ${total:.2f} > ${daily_cost:.2f}")
    return fired


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", nargs="?", default=str(ROOT / "var" / "logs"), help="log folder, or - for stdin")
    parser.add_argument("--request", help="show every line of one click (a req_... id)")
    parser.add_argument("--alerts", action="store_true", help="check the alert rules; exit 1 if any fires")
    parser.add_argument("--p95-ms", type=float, default=10000)
    parser.add_argument("--error-pct", type=float, default=2.0)
    parser.add_argument("--daily-cost", type=float, default=5.0)
    args = parser.parse_args(argv)
    rows = read(args.source)
    if args.request:
        mine = sorted((r for r in rows if r.get("request_id") == args.request), key=lambda r: r["time"])
        for row in mine:
            print(json.dumps(row, ensure_ascii=False))
        return 0 if mine else 1
    print(report(rows))
    if args.alerts:
        fired = alerts(rows, args.p95_ms, args.error_pct, args.daily_cost)
        print("\nAlerts:" if fired else "\nAlerts: none")
        for line in fired:
            print("  " + line)
        return 1 if fired else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
