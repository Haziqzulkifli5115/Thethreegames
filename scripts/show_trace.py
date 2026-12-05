"""Show everything that happened in one game, cooking job or quiz round.

    python scripts/show_trace.py <mystery game id | kitchen job id | quiz game id[:rN]>

Reads var/traces/*.jsonl (or TRACE_DIR). A quiz game id shows all its rounds.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))

import tracing as trace  # noqa: E402

SKIP = {"time", "service", "trace_id", "kind", "event", "step", "request_id"}


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    rows = trace.read(sys.argv[1])
    if not rows:
        print(f"No trace found for {sys.argv[1]} in {trace.trace_dir()}")
        return 1
    for row in rows:
        what = row.get("event") or f"model {row.get('step')}"
        extra = ", ".join(f"{k}={v}" for k, v in row.items() if k not in SKIP)
        print(f"{row['time'][11:23]}  {row['service']:<8} {row.get('trace_id', '')[-6:]:>6}  {what:<22} {extra}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
