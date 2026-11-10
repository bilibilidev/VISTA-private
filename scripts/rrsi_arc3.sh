#!/usr/bin/env bash
# Resume-safe launcher for the RRSI + VISTA ARC-AGI-3 pilot.
#
#   scripts/rrsi_arc3.sh run        # baseline if missing, then all unsettled rounds
#   scripts/rrsi_arc3.sh baseline   # evaluate H_0 (skipped if frontier exists)
#   scripts/rrsi_arc3.sh round --t 0
#   scripts/rrsi_arc3.sh status
#   scripts/rrsi_arc3.sh stop       # stop after the current round
#   scripts/rrsi_arc3.sh resume     # alias of run
#
# Safe to re-run after Ctrl-C, a network drop, or a 402: finished trials are
# reused, an interrupted game resumes from its action log, and settled rounds
# are skipped.
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"

set -a
. "$ROOT/.env"
set +a

PY=${RRSI_PYTHON:-"$ROOT/.venv/bin/python"}
RUNS=${RRSI_RUNS:-"$ROOT/runs/arc3"}
CMD=${1:-run}
if (($# > 0)); then shift; fi

case $CMD in
  run|resume)
    if [[ -f "$RUNS/STOP" ]]; then
      printf 'STOP file present: %s\nRemove it to continue.\n' "$RUNS/STOP" >&2
      exit 1
    fi
    exec "$PY" "$ROOT/rrsi.py" --domain arc3 run "$@"
    ;;
  baseline)
    exec "$PY" "$ROOT/rrsi.py" --domain arc3 baseline "$@"
    ;;
  round)
    exec "$PY" "$ROOT/rrsi.py" --domain arc3 round "$@"
    ;;
  status)
    exec "$PY" "$ROOT/rrsi.py" --domain arc3 status
    ;;
  stop)
    mkdir -p "$RUNS"
    : > "$RUNS/STOP"
    printf 'STOP created: %s (stops after the current round)\n' "$RUNS/STOP"
    ;;
  clear-stop)
    rm -f "$RUNS/STOP"
    printf 'STOP removed\n'
    ;;
  *)
    printf 'usage: %s {run|resume|baseline|round --t N|status|stop|clear-stop}\n' \
      "$0" >&2
    exit 2
    ;;
esac
