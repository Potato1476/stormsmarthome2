#!/usr/bin/env bash
# Một lượt ablation: đo tài nguyên (ablation_measure) + độ trễ hoàn tất (ablation_poll) song song.
#   ./tools/ablation_run.sh <config> <run>
set -euo pipefail
cd "$(dirname "$0")/.."
T=$(python3 -c 'import time; print(time.time())')
python3 tools/ablation_poll.py --config "$1" --run "$2" --t-start "$T" &
PP=$!
python3 tools/ablation_measure.py --config "$1" --run "$2"
wait $PP
