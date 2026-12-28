# Horse index — iteration 1

Card date: **2026-12-28**. `Type == Today` is authoritative; `--as-of` optionally verifies the date. London clock at execution: 2026-12-28 (match: True).

## What the number means

`Index = 100 × clip(predicted PRB, 0, 1)`. PRB is percentage of rivals beaten, so 70 means a model expectation of beating about 70% of the field. It is **not a win probability**. Rank is within each race; reserves receive provisional scores but are excluded from rank, field comparisons and leader selection. No staking or profitability claim is made.

## Learning and validation

A CatBoost regression (depth 5, learning rate 0.07, 128 numeric borders, L2 8) learns nonlinear relationships and interactions, including `DistGroup × Race Group`, from every eligible historical row. All six race groups share a pooled model: segments have their own historical contexts and validation-selected lookbacks, rather than unreliable separate models for tiny groups. The repeated `Race Type + Handicap` column is also supplied. Three candidate models use entity records from: recent = 180 days / last 3 horse appearances; medium = 730 days / last 6; long = all prior dates / last 20. Non-horse contexts use the time horizon without a last-N cap. Model training always uses all eligible prior training rows; horizon selection limits form/context memory, not the training corpus. A last-20 cap is a search boundary, not proof that older horse runs have no value.

Models trained before 2025-01-01 predict the tuning year up to 2026-01-01. Group squared error, shrunk towards pooled error with 1,000 runners, chooses the window. Models then trained before 2026-01-01 predict the untouched test period through 2026-12-27. Window choices never use test results. When an early-year card has fewer than 1,000 results in the current year, the pipeline uses the preceding full rolling year as the test period and the year before it for tuning. Production models needed by today's segments are finally fitted to all eligible history through 2026-12-27. Features for each held-out race may use earlier results within that period; models/selection remain frozen. This represents a sequential daily forecast with known previous-day results, not a forecast of the whole year on January 1.

Test PRB RMSE: **0.3071**, neutral 0.5 predictor: **0.3296**. Model top-ranked winner rate: **27.7%**; historical market-favourite rate: **34.7%**. Market odds may be starting prices, so that comparison has a later information advantage. Metrics are predictive diagnostics, not a return-on-investment backtest. Full group metrics, tuning results and feature importance are in `tables/`.

On 8,996 test races with an official rating for every runner, the model's top horse achieved mean PRB 0.649, versus 0.549 for the top official rating. Corresponding winner rates: 23.5% and 17.3%. Joint top official ratings are averaged within each race, representing a random choice among ties. This is a matched-field comparison; unrated fields are excluded.

`tables/today_features.csv` contains the exact predictor values supplied to the selected model for every card runner. `tables/factor_profile_by_group.csv` summarises today's absolute contribution sizes and yes fractions by distance/type group; it describes current-card attribution, not separately validated predictive importance for that group.

## Predictor coverage

Every supplied column is handled, but identifiers and outcomes are not legitimate same-race predictors:

| Source | Treatment |
| --- | --- |
| RaceID | Date + course + time + ID form a race key for grouping, audit and output; never fitted numerically. |
| Type | Historical/training vs card partition only. |
| RaceDate, Time | Chronological cutoff; calendar month/year and scheduled minutes as race context. |
| Course, Race, Class, AgeLimit, Prize, Run, Dist, Going, Race Type + Handicap, Race Group, DistGroup, Places | Pre-race features, with context records and nonlinear interactions. Run uses active declarations for today's field, excluding explicitly named reserves. Invalid class 0/47/50 becomes missing. Race name is categorical plus maiden/novice/graded/etc indicators. |
| Horse, Trainer, Jockey | Categorical identities plus strictly prior entity and combination performance. No fuzzy name matching. |
| Draw | Raw/relative stall and course × segment × going × stall-third history. |
| Age, Weight, Allow, OR | Numeric, field-relative age/weight/rating and ranks; historical weight/rating changes; segment-conditioned age, weight and allowance records. Weight is taken as carried lbs as supplied; allowance is separate, not subtracted a second time. Missing allowance assumes zero. |
| Aid | Normalised whitespace; current code, first-use marker, horse-with-aid, trainer-with-aid and aid-in-segment history. |
| Days | Reconstructed from prior observed horse dates for both train and card because history is almost entirely missing. Supplied card Days is exported for comparison, not substituted into the trained feature. Missing history remains missing. |
| FPos, TotalBtn, PRB | PRB is target; finishing position, placed/win flags and beaten lengths enter only strictly prior horse records. TotalBtn is treated as supplied beaten lengths; integer rounding and source ambiguity limit precision. It is also scaled per furlong. |
| Odds, Favs | Only prior horse average odds, favourite flag and performance minus odds-implied pairwise PRB enter the primary index. Current odds are a separate card/CSV market comparison. Numeric source odds are fractional profit odds (decimal return = 1 + value); fractional strings and evens also supported. Favs is an historical first/second-favourite indicator; today's market rank is computed from available odds. |
| No | Saddlecloth number is displayed and used for identification, not fitted: it often encodes weight/rating ordering and is not an independent performance measurement. |

For horse, distance, race group, distance × race group, course, going, trainer, jockey, trainer/course, trainer/going, trainer/segment, jockey/course, jockey/going, jockey/segment, horse/trainer, horse/jockey, trainer/jockey, draw context, age context, weight context, allowance context, rest context and headgear contexts, we compute prior PRB, win/place rates and support. Horse contexts shrink towards fixed PRB 0.5/win 0.1/place 0.3 priors using 5–8 pseudo-runners; larger contexts use 20–40. These are regularisers, not estimates of the race's win probability. Counts accompany rates so the model can learn their reliability. Unknown categories are explicit; missing numbers use -999, outside normal ranges.

## What “Yes” means

The factor table groups exact CatBoost SHAP contributions into 16 readable families. Contributions sum to the raw prediction minus the model baseline. Each factor's contribution is centred across active rivals in that race; a positive number is a comparative advantage measured in PRB index points. It does not prove a causal effect (in particular for weight, rating, jockey and trainer).

“Yes” requires a positive race-relative contribution above 0.10 index points and held-out evidence: jointly shuffling that family's runner features within held-out races must worsen mean squared error by more than 1.96 race-level standard errors in **both** tuning and test periods. Minimum context support is also required: form 2 runs; horse distance/course/going/type 1; trainer/jockey 20; partnerships 3; draw 30; aids 10. Where a family has several contexts, support is the maximum of its context counts, not their overlapping sum. Rating, weight, age, allowance, freshness and general race-condition families have no additional context minimum because they also contain direct pre-race measurements. The diagnostic uses up to 1,200 complete, reproducibly sampled races per window/period. Evidence is pooled across the segments assigned that window, not asserted separately for every small segment. “No” means no demonstrated advantage under this rule; the reason distinguishes unfavourable contribution, unvalidated predictor, insufficient context and reserve status. No does not necessarily mean harmful. SHAP attribution is model-specific and correlated families can share importance. The evidence checks are exploratory, use one permutation, and have no multiple-testing correction. The reported test score measures the unchanged index; the test-informed explanation labels need confirmation on a future holdout.

Rating, weight, age, draw and freshness cannot receive Yes when the corresponding current measurement is unavailable, even if the model assigns a positive contribution to missingness.

Top model importance families: Race conditions, Form, Trainer, Partnerships, Race type, Rating, Jockey, Freshness. Model importance measures split/prediction contribution, not independent or causal significance.

## Data hygiene and limitations

Input: 1,328,555 rows. Exact duplicates removed: 2,199; conflicting-duplicate races removed: 6; incomplete/invalid result races removed: 258. Eligible history: 1,323,336 runners in 140,030 races. Card: 513 rows including 9 explicitly labelled reserves. Dead heats with multiple winners are retained. Historical fields must have unique horses, matching Run and at least one winner; no attempts are made to invent missing results. Original non-finisher codes have already been converted to numeric last positions in the source and cannot be recovered.

Missing distance bands were recovered for 68,904 historical and 56 card runners. Existing supplied bands are preserved. Missing values use parsed miles/furlongs/yards and the observed source boundaries: Sprint below 7f; 7f from 7 to below 8; Mile 8 to below 10; Middle 10 to below 13; Long 13 to below 16; Long2m 16 to below 20; Long2m3 20 to below 24; new Long3m 24f and above. The original band is retained as `DistGroup_source` and imputation is flagged. Remaining unresolved bands: 0. Thus three-mile-and-further races are explicitly modelled as a distance group.

All history bounds end strictly before the prediction date, including same-day trainer/jockey records. Prior sums never see future records. Historic race fields are assumed to describe actual runners; a pre-race declared field may differ. Names are exact after whitespace normalisation, so spelling changes/syndicate changes can fragment histories. No pedigree, sectional time, speed, track configuration, weather or paddock information is available. There is no proof of the timestamp at which historical race attributes, ratings, going or market data were captured. Source quality and the finite candidate horizon grid limit conclusions. The file spans a long period; backtest stability is shown by segment but should also be checked on future real daily snapshots. Reserves require rerunning the pipeline if promoted and withdrawn horses must be removed in the source. Snapshot odds coverage can be incomplete; market shares use available odds and are not calibrated win probabilities.

## Reproduce / update

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python horse_index.py --input dildex2.parquet --output . --as-of 2026-12-28
python -m http.server 8000
```

Open `dildex2.html` directly or via the local server (`index.html` redirects there). All card data is embedded, so direct file viewing works. Updating is a manual rerun after replacing the parquet; publication is not automatically scheduled. Dependencies actually used are recorded in `run_manifest.json` and `requirements-lock.txt`; a new environment may produce slightly different models. Caches and model binaries are local/ignored; data SHA-256 and feature source hash invalidate feature caches, and model parameters also invalidate fitted-model caches. `--rebuild` forces a fresh run. `--iterations` and `--threads` control runtime. This run used 220 trees and seed 417. `tests/test_index.py` checks same-date/future exclusion, odds and distance conversion, entity isolation, quarantine and chronology/window selection contracts. No original parquet or fitted model is published.
