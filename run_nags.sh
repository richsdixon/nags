#!/usr/bin/env bash
# Generate the daily Nags snapshot, validate it, then publish it to GitHub.
set -euo pipefail

cd -- "$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")"

if [[ "$(git branch --show-current)" != main ]]; then
    echo 'Run this script on the main branch.' >&2
    exit 1
fi

input_file="$HOME/Dropbox/Horses/Dildex2/dildex2.parquet"
if [[ ! -f "$input_file" ]]; then
    echo "Missing $input_file. Make sure Dropbox has synced the latest input." >&2
    exit 1
fi

if [[ -n "${NAGS_PYTHON:-}" ]]; then
    python="$NAGS_PYTHON"
elif [[ -x .venv/bin/python ]]; then
    python="$PWD/.venv/bin/python"
elif [[ -x /tmp/nags-venv/bin/python ]]; then
    python=/tmp/nags-venv/bin/python
else
    echo 'Create the Python environment first:' >&2
    echo '  python3 -m venv .venv' >&2
    echo '  .venv/bin/pip install -r requirements.txt' >&2
    exit 1
fi

echo "Reading input: $input_file"
echo 'Generating the racecard, tables and notes...'
generation_started=$(date +%s)
rm -f tables/bookmaker_variants.json
"$python" horse_index.py --input "$input_file" --output .
if [[ "${NAGS_EXTRA_PLACES:-1}" != 0 ]]; then
    "$python" bookmaker_offers.py --output .
else
    echo 'Bookmaker extra places disabled; Tote only.'
fi
generation_finished=$(date +%s)
generation_elapsed=$((generation_finished-generation_started))
printf 'Generation finished in %dm %ds.\n' "$((generation_elapsed/60))" "$((generation_elapsed%60))"

echo 'Checking the generated snapshot...'
"$python" tests/check_outputs.py .
"$python" stamp_run.py .

outputs=(dildex2.html dildex2_mob.html index.html notes.md notes.html run_manifest.json tables/)
git add -- "${outputs[@]}"
if git diff --cached --quiet -- "${outputs[@]}"; then
    echo 'No changes to commit.'
else
    # Limit the commit to generated outputs; preserve other staged work.
    git commit --only -m 'Update racecard' -- "${outputs[@]}"
fi

# Always try the push, including when retrying after an earlier failed push.
echo 'Pushing to GitHub...'
if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
    git -c credential.helper= -c 'credential.helper=!gh auth git-credential' push origin main
else
    git push origin main
fi

echo 'Pushed successfully. GitHub Pages will update shortly:'
echo 'https://richsdixon.github.io/nags/dildex2.html'
