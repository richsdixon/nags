# NAGS automatic daily run — handover

## Schedule and flow

At 08:30 Europe/London each day, cron runs `~/git/nags/run_rfb_nags_daily.sh` with a lock. The runner stops if any step fails:

1. `download_rfb_racecard.py` uses the private browser login in `~/nags/.racingformbook-browser/` to download today's `YYMMDDracecard.csv` into `~/git/nags/cards/`.
2. `build_dildex2.py` joins that exact card to `~/Dropbox/Horses/Hist/hist.parquet` and atomically replaces `~/Dropbox/Horses/Dildex2/dildex2.parquet`. Older cards are ignored.
3. `run_nags.sh` generates and validates the pages, adds a London-time completion stamp, then commits and pushes generated outputs to GitHub.

The current cron entry is:

```cron
30 8 * * * /usr/bin/flock -n /tmp/rfb_nags_daily.lock /bin/bash /home/richd/git/nags/run_rfb_nags_daily.sh >> /home/richd/nags/rfb_nags_daily.log 2>&1
```

The runner and downloader are tracked in Git. The private login profile and log stay in `~/nags/` outside the public repository; older script copies there are no longer used. The Python environment is `~/git/nags/.venv/`, with Playwright installed through `requirements.txt`. The downloader uses installed Google Chrome. The model cache (`models/` and `.cache/`) is also local and excluded from Git; copying it to a compatible computer saves retraining time.

## Verification and recovery

The complete runner succeeded from its former `/home/richd/nags/` location on 01/01/27, and the scheduled 02/01/27 run also completed successfully. The tracked runner was then tested manually on 02/01/27 from the Git repository with its own Python environment: it downloaded the card, rebuilt the Parquet, reused saved models, passed the snapshot checks and pushed the pages. The log is `~/nags/rfb_nags_daily.log`.

If the login expires, refresh it interactively:

```bash
~/git/nags/.venv/bin/python ~/git/nags/download_rfb_racecard.py --login
```

To run the full pipeline manually:

```bash
bash ~/git/nags/run_rfb_nags_daily.sh
```

On a new computer, clone the repository, sync `hist.parquet` from Dropbox, create `.venv` with `requirements.txt`, install Chrome, sign in to RacingFormBook, configure GitHub push authentication, and set the machine timezone and cron entry. Disable the former computer's cron job before enabling the replacement.
