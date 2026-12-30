# Nags

A first horse-racing index with chronological validation, a race card and evidence-backed yes/no factor tables.

**[Open the race card](https://richsdixon.github.io/nags/dildex2.html)** · [Readable model guide](https://richsdixon.github.io/nags/notes.html) · [Markdown notes](notes.md) · [Index CSV](tables/today_index.csv) · [Yes/no factors CSV](tables/today_factors_yes_no.csv)

The 0–100 index estimates percentage of rivals beaten. It is not a win probability. The card date comes from the rows labelled `Today` in the input; it is a saved snapshot, not a live feed.

## Daily run and publish

Let Dropbox sync the latest `~/Dropbox/Horses/Dildex2/dildex2.parquet`, then run:

```bash
~/git/nags/run_nags.sh
```

The script works from any directory. It generates the card, tables and notes, checks the snapshot, commits the generated outputs, and pushes `main` to GitHub. GitHub Pages then updates the public card. It stops if generation, validation, committing or pushing fails. Unchanged outputs skip the commit but still attempt the push, so rerunning also retries an earlier failed push. Other staged files are left out of the daily commit.

It uses `.venv/bin/python` when available, with the existing `/tmp/nags-venv/bin/python` as a fallback. To select another installed environment, set `NAGS_PYTHON=/path/to/python`. If neither environment exists, the script prints the setup commands below. Existing Git credentials are used, or GitHub CLI authentication when available. No automatic schedule or file watcher is installed; each manual run checks the Dropbox file. Generation time is printed in minutes/seconds, and `.cache/last_run.json` records precise elapsed seconds, models fitted and feature-cache use locally. This timing file is ignored by Git, so a repeat timing measurement does not create a publishing commit.

## Run locally

The input defaults to `~/Dropbox/Horses/Dildex2/dildex2.parquet`; no copy into the Git project is needed. The script reads the Dropbox file without modifying it. The original project-local parquet is no longer used by default. The source parquet and local model/cache files are not published.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python horse_index.py --output .
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python tests/check_outputs.py .
python -m http.server 8000
```

Open `dildex2.html` directly, or visit `http://localhost:8000/dildex2.html`. The card contains its data and needs no API or Javascript package installation. Rerun the Python pipeline after refreshing the input, then commit and push the updated outputs to publish a new snapshot. Add `--as-of YYYY-MM-DD` to enforce a particular card date. Use `--input /other/path/file.parquet` to override the default; quoted `~` paths are expanded.

`requirements-lock.txt` records the exact environment used for this first run. For an optional browser integration check with Chrome/Chromium installed, run `.venv/bin/python tests/browser_check.py dildex2.html`.

### Retrain only when history changes

Run the same command after Dropbox updates its `dildex2.parquet`. The pipeline fingerprints the historical content separately from Today:

- **Same history, new Today:** reuse the fitted models, lookback choices and validation; calculate new card features, scores, ranks and Yes/no factors.
- **Added, removed or corrected history:** refresh training and validation automatically. Reordering rows/columns or changing parquet compression alone does not trigger retraining.
- **Changed model/feature settings, CatBoost version, or missing saved artifacts:** refresh the affected training state. `--rebuild` forces a fresh run; changing only `--threads` does not retrain.

Keep **`models/` and `.cache/`** in this output directory between runs. The console says whether history changed and how many models were fitted. `run_manifest.json` records the history fingerprint, reuse decision and fitted-model list. Existing compatible first-iteration checkpoints are verified and adopted without unnecessary fitting.

Daily scoring still recalculates date-sensitive form features. With weekly history updates, it uses the last supplied historical results until the next refresh.

## Outputs

| File | Contents |
| --- | --- |
| `dildex2.html` | Compact card, filtered odds-vs-Index scatter, factors matrix, horse details, About and validation tabs (`index.html` redirects here) |
| `tables/today_index.csv` | Every declaration, index, race rank, form support and market comparison |
| `tables/today_factors_yes_no.csv` | One row per declaration with yes/no factor columns |
| `tables/today_factors.csv` | Long factor table with signed contributions, evidence and reasons |
| `tables/today_features.csv` | Exact pre-race inputs used for each runner, including historical context rates and counts |
| `tables/factor_profile_by_group.csv` | Today's average absolute contribution and yes fraction by distance/type group; descriptive attribution, not independent validation |
| `tables/lookback_selection.csv` | Distance/race-type window choices and tuning errors |
| `tables/validation_summary.csv`, `validation_by_group.csv` | Overall and segment holdout results |
| `tables/factor_validation.csv` | Joint within-race permutation evidence from the two pre-test development half-years, with date provenance |
| `tables/feature_importance.csv`, `feature_dictionary.csv` | Importance and predictor definitions |
| `tables/test_predictions.csv.gz` | Predictions and outcomes for inspection of the test period |
| `tables/data_audit.json`, `run_manifest.json` | Source audit, data hash, packages and run configuration |
| `notes.html`, `notes.md` | Readable model guide and Markdown source, including methods, checks and limitations |

Three pooled CatBoost PRB models use recent, medium and long prior form. The tuning year selects a window per distance/type segment, and the following year tests that frozen choice. Trainer/jockey course, going and horse partnerships are included. Missing `Days` is reconstructed from prior horse dates. Current-race outcomes never enter predictors, and current odds are kept as a separate comparison because historical market timestamps are unknown.

Factor labels describe associations in this model, not causal effects. Read [notes.md](notes.md) for the exact evidence threshold, missing-data treatment and validation limits.

The Scatter tab places fractional odds on a hybrid linear/log X-axis (`log1p(odds / 5)`), with ticks at 1, 2, 5, 8, 10, 12, 14, 16, 20, 25 and 50, and Index on a linear Y-axis tightly fitted to the filtered Index values. Hollow circles show other runners; filled circles mark the top index within each race. Hover or focus a marker for horse, time, course, jockey, trainer, Index and rank/runners/places. The card and scatter share the same filters. The introductory paragraph is in About. `scatter.js` contains the plot source and font/marker settings; the renderer embeds it into the HTML for offline use.

The Yes scatter tab plots the card’s Yes count against Index on linear axes, retaining the same filters and hover details. Markers have a 6px radius (twice the radius of the Odds scatter). Marker outlines use blue for fractional odds below 5, orange for 5–14 inclusive, red above 14, and grey when odds are unavailable. Race leaders have filled circles in the matching colour; other runners have hollow circles.

Click an odds-band button in the Yes scatter legend to show or hide that band independently. Disabled bands are crossed out, selections persist when switching tabs, and Reset restores every band. These legend filters apply only to the Yes scatter.

The hybrid odds scale behaves approximately linearly near zero and increasingly like a log scale at higher odds. This compresses the screen space used by odds below 1 through 5 relative to the previous pure-log scale. Tick labels and hover values remain the original fractional odds.

Both scatters provide Zoom in, Zoom out, Drag zoom and Reset zoom. Enable Drag zoom and draw around a cluster; a vertical-only drag zooms Index alone. Escape cancels a drag, and double-click restores the full view. Zoom is independent for each plot and resets when the displayed filter/band selection changes. Global Reset also clears both zooms. Index hover values use two decimal places. `zoom.js` supplies the controls and is embedded into the generated HTML.

Model notes are available as a formatted guide at `notes.html`, with a contents list, tables and glossary, alongside `notes.md`. The card renderer refreshes both from `notes_template.md` and the existing run records, preserving the readable structure on future pipeline runs.

The Factors table uses the same compact row height as the Card, with Yes count immediately after Index and a fractional Odds column. Click Index, Yes or Odds to sort numerically; click again to reverse. The shared minimum/maximum odds sliders filter the Card, Factors and both scatters, retaining the selection across tabs and combining with all other filters. Sliders step through the actual quoted odds, including odds below 1, and endpoints are inclusive. Unavailable odds remain visible at the full range and are excluded when the range is narrowed. Reset restores the full odds range.

The Success tab has side-by-side Win and Place/E/W tables for one highest raw-prediction horse per held-out race. It includes every recorded price, with Race type and Handicap dropdowns initially set to All. Success has its own independent historical-odds range, which filters both halves and the overall totals without changing Card, Factors or scatter filters. Stakes are **£1 win below 5/1; 50p win + 50p place (£1 total) at 5/1+**. Overall profit % is `(returned − staked) / staked × 100`, calculated from total stakes and returns. Standard quarter/fifth place terms are checked against Places and runners; races under five runners settle the place stake to win. Nonstandard unverified each-way terms are excluded, and dead heats split the relevant returned stake. These are estimated returns without Rule 4, commission, promotions or bookmaker payout rounding. The daily script updates `success_by_odds.csv`, `success_by_race_type.csv`, `success_summary.json` and `test_top_index.csv.gz` without refitting models. See the guide for selection, settlement and data limitations.

Success also has inclusive minimum/maximum filters for the two-decimal Index and place chance (`100 × Places / Run`). Filtering happens after the top horse is selected and before aggregation, without promoting a different horse. Prices are displayed in integer bands (`0–<1`, `1–<2`, etc.); exact prices still determine returns. The implied win percentage is the mean at actual quotes within each band. Individual settlement records embedded in the page keep these controls available offline. Reset restores both ranges to 0–100.

Every generated HTML page embeds the OFL-licensed Figtree variable fonts directly, with genuine upright and italic faces across weights 300–900. Headings, tables, form controls, tooltips, chart labels, code examples and print output use the same enforced font family. No installed font, font service or separate font folder is needed to view a generated page. Font source and license are in `fonts/`; plain CSV, JSON and Markdown files use the font selected by their viewer.

The Success Index rank selector defaults to Top ranked only (one highest raw prediction per race). Rank within places includes every horse with the rounded Card rank at most the supplied Places count, including cutoff ties. Other filters apply afterwards without reranking. Each qualifying horse has a separate £1 total stake, so within-places mode may place several bets in one race. The displayed race count remains distinct races. Both tables, profit totals and download links follow the rank selector; Reset restores top-only. Within-places audit and aggregate CSVs are generated alongside the default exports.

The Card displays Going as Gd, Sft, Yldg, Hvy and Std, with hyphenated combinations such as Gd-Sft and Sft-Hvy. Its headers use Prior and Wt v Fld, and horizontal cell padding is 8px. These are display changes; the source Going values remain intact. The Card, Factors and scatter pages share their own current-runner odds range. Success uses separate historical-odds controls and retains its selection across tabs. Reset affects the active filter set: Success Reset preserves runner-page filters, and runner-page Reset preserves Success filters.

Success has independent minimum/maximum Yes-count sliders (inclusive integers). They use historical held-out test models and the same factor-label rules as the Card, work with either rank mode and the other Success filters, and reset to the full range. Counts are cached locally so advancing Today does not repeat historical SHAP calculations. The evidence gate is fixed using only the two halves of the earlier development year; test results do not decide which families qualify for Yes. Searching slider cutoffs after viewing returns remains exploratory. Audit CSVs include Factors_in_favour.


Validation now uses the latest **complete calendar year** supported by the eligible history end date (Jan 1–Dec 31), with the preceding calendar year reserved for development. A file ending Dec 27, 2026 therefore tests 2025 and develops in 2024. An end date of Dec 31 completes that year. There is no rolling/partial-year fallback. At least 1,000 development and test runners are required, and source completeness remains an input assumption. Today-only changes never advance the validation season.

All window choices, Yes evidence gates and About shortlist thresholds are fixed before testing. The Yes gate requires permutation evidence in both halves of development, from models trained before development. `factor_rules.evidence_gate` rejects test-year evidence. `tables/tune_predictions.csv.gz` contains development predictions; `tables/shortlist_rules.csv` freezes distribution-based Index/Yes cutoffs, and `tables/shortlist_test_results.csv` applies them unchanged to test results. About displays both development coverage and held-out performance, without selecting cutoffs from returns. Arbitrary Success filtering still constitutes exploration. The season was inspected in previous iterations, so this is pipeline separation rather than a claim that the data has never been seen.

Production models are fitted separately on all eligible history, including the test year and any later partial year, for today's races. Saved backtest predictions use only pre-test models; later races can use strictly earlier results for form without refitting weights or gates. This policy change requires a one-off model rebuild; afterwards unchanged historical data reuses all models and historical SHAP caches as before.


Candidates now use historical strategy evidence separately for three price bands: £1 win below 5/1; 50p win + 50p place (£1 total) from 5/1 through 12/1; and the same each-way stake above 12/1. Quotes exactly 5 and 12 are in the middle band. Each-way eligibility requires at least five active runners, a known place count and standard verified quarter/fifth terms. Reserves, unpriced horses and non-leaders never qualify.

`bet_types.py` learns Index/Yes thresholds using only the earlier development year and applies an unchanged pass/fail confirmation check in the complete test year. Every race-type/handicap group is assessed separately within each price band; there are no pooled strategy rules or pooled vetoes. A race type with no qualified bands is excluded from Candidates altogether, with no high-score fallback. All recorded race types remain separate, including rare types. Positive small samples are not treated as evidence of sustainability. See Notes/About for sample minima, half-year/quarter stability, best-bet removal and bootstrap checks. A failed rule is not replaced using confirmation returns.

The Candidates historical matrix shows development/confirmation counts and baseline profit for each exact race-type/handicap/price group, alongside eligibility. These baselines precede additional strategy filters. Today's runner filters do not change the historical matrix. `tables/bet_type_strata.csv` contains detailed subgroup statistics; `bet_type_race_eligibility.csv` records whole-type exclusions; `bet_type_rules.csv` retains selected rules and failures; `bet_type_policy.json` records policy, all monthly-bootstrap diagnostics and a content signature. Pooled `bet_type_performance.csv` totals remain descriptive only. Policy caching depends on source, history identity, frozen predictions and historical Yes counts, so Today-only changes do not repeat this analysis or retrain models.

Qualified horse names are red throughout Card, Factors, details and scatter hovers. A Stronger badge requires a positive multiplicity-adjusted lower bootstrap ROI bound for that subgroup's confirmation result. It is not an individual expected-profit estimate. Candidates are ordered within each price band by evidence tier, then Index, Yes and Index lead; fixed per-band ranks survive filtering. Column sorting is independent of Card/Factors. Shared runner/odds filters apply; Success odds remain independent. `tables/candidates.csv` exports the full qualified list, and `candidate_summary.json` supplies the website's policy and counts. `today_index.csv` includes band, evidence tier, rule identifier, per-band and overall order, thresholds, rule confirmation results and exclusion reasons. Current quotes can move horses between bands without model fitting.

The extra strategy layer uses the confirmation year for deployment qualification; qualified-subset returns require forward verification rather than representing another independent test. Form, conditions and supporting evidence are already in Index/Yes. The historical strategy screen does not provide a calibrated win probability/fair-price model, and missing late information can still make a saved card stale. The daily command is unchanged: `./run_nags.sh`.


The Card/Factors order controls support race grouping plus a primary and secondary runner sort. Default and shared Reset order is race time ascending, then odds ascending within each race, then Index descending for equal odds; missing values are last. Column headings update the corresponding hierarchy level. Disable Keep races together for whole-card sorting. The rank filters are stacked, and reserves are always visible in grey, including alongside rank-filtered active runners; ordinary course/search/odds filters still apply. Reserves remain provisional/unranked and never become Candidates or alter active-field statistics. Candidates retain their separate evidence order, and Success settings remain independent.

Slim blue score bars replace the solid Index-cell background. Index bars are linear in the historical percentile of saved out-of-time test forecasts (p1 empty, median half, p99 full), rather than in raw Index, with values clipped outside the endpoint percentiles. Yes is linear from 0 to the snapshot's factor-family count. `table_display.js` is embedded into the portable HTML; `tables/score_display_scale.json` records the reference distribution and sample. This display work never changes model scores or requires retraining.
