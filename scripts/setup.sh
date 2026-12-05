#!/bin/sh
# Developer build: see DEVELOPING.md. Runs: python3 scripts/dev.py setup
exec python3 "$(dirname "$0")/dev.py" setup "$@"
