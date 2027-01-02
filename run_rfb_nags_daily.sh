#!/usr/bin/env bash
# Download today's card, rebuild the parquet, then generate and publish Nags.
set -euo pipefail

export TZ=Europe/London

nags_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
nags_python="${NAGS_PYTHON:-$nags_dir/.venv/bin/python}"
download_python="${NAGS_DOWNLOAD_PYTHON:-$nags_python}"
card_date=$(date +%y%m%d)
card_file="$nags_dir/cards/${card_date}racecard.csv"

echo "$(date '+%Y-%m-%d %H:%M:%S %Z') Starting Nags daily run"
"$download_python" "$nags_dir/download_rfb_racecard.py"
if [[ ! -s "$card_file" ]]; then
    echo "Missing or empty racecard: $card_file" >&2
    exit 1
fi

"$nags_python" "$nags_dir/build_dildex2.py" --card "$card_file"
NAGS_PYTHON="$nags_python" "$nags_dir/run_nags.sh"
echo "$(date '+%Y-%m-%d %H:%M:%S %Z') Nags daily run complete"
