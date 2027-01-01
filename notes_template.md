# Horse index: the model guide

**Iteration 1 · Card date: $card_date**

[Open the race card](https://richsdixon.github.io/nags/dildex2.html) · [Read the formatted guide](https://richsdixon.github.io/nags/notes.html) · [Download the data audit](tables/data_audit.json)

## 1. Read this first

The Index estimates **what percentage of the field a horse will beat**. A score of **70** means an expectation of beating about **70% of its rivals**.

It is **not a 70% chance of winning**. The Index is a finishing-performance measure, and the notes make no staking or profitability claim.

| Item | How to read it |
| --- | --- |
| Index | A 0–100 estimate of percentage of rivals beaten. Higher is better. |
| Rank | The horse's Index rank **within its race**. |
| Pl | Places for the selected bookmaker. Dark red marks a matched extra-place offer. |
| Yes count | The number of factor families that meet the advantage and evidence rules in section 6. |
| Reserve | A provisional score. Reserves are excluded from race rank, field comparisons and leader selection. |

The exact calculation is:

```text
Index = 100 × clip(predicted PRB, 0, 1)
```

`PRB` means percentage of rivals beaten. `clip` limits the prediction to the range 0–1 before converting it to the 0–100 Index.

The optional **Places by** menu starts at **Tote**, the place count supplied in the parquet card. During the daily run, the script reads [Extra Place Offers Today](https://matchedbettingblog.com/extra-place-offers-today/) only when its printed date equals the card date. It matches Sky Bet, Ladbrokes, William Hill and bet365 by course and off time, checks any minimum-runner condition against the active card field, and otherwise keeps the Tote count. Each bookmaker view reruns today's Index and Yes scoring with the saved models and applies the frozen Candidate rules to its own place counts and published each-way fraction. The historical Success test and its returns retain their original place terms; bookmaker-offer Candidate returns are not independently backtested. If the source is absent or stale, the menu is omitted. For a Tote-only run, use `NAGS_EXTRA_PLACES=0 ./run_nags.sh`. The page is a daily snapshot and does not fetch changing offers after publication.

## 2. Data used for this snapshot

| Measure | This run |
| --- | ---: |
| Input rows, including the card | $input_rows |
| Eligible historical runners | $historical_rows |
| Eligible historical races | $historical_races |
| Historical date range | $historical_start to $historical_end |
| Card declarations | $today_rows |
| Explicitly labelled reserves | $reserves |
| Active declarations | $active_rows |

### Which date counts as “today”?

Rows labelled `Type == Today` define the card. The optional `--as-of` argument verifies that their date is the one requested.

| Date check | Recorded value |
| --- | --- |
| Card date | $card_date |
| London clock date at execution | $clock_date |
| Card date matched that clock date | $clock_matches |

This is a saved snapshot, not a live feed. Updating the input does not automatically update the published page.

### What was removed?

| Data-quality action | Removed |
| --- | ---: |
| Exact duplicate rows | $exact_duplicates |
| Races with conflicting duplicate runners | $conflicting_races |
| Incomplete or invalid-result races | $invalid_races |

For a historical race to be eligible, it must have unique horses, a field size matching `Run`, and at least one winner. Missing results are not invented. Dead heats with multiple winners are retained.

The source has already converted original non-finisher codes into numeric last positions. Those original codes cannot be recovered.

## 3. How the model learns

### One pooled model for each candidate memory window

CatBoost regression learns nonlinear relationships and interactions from every eligible training row. This includes the combination **`DistGroup × Race Group`**.

The six main race groups share pooled models. Each distance/type segment has its own historical contexts and validation-selected memory window; the approach avoids fitting unreliable separate models to tiny segments. The full `Race Type + Handicap` column is also supplied, alongside its shorthand `Race Group`.

The main model settings are:

| Setting | Value |
| --- | ---: |
| Trees | $trees |
| Tree depth | $depth |
| Learning rate | $learning_rate |
| Numeric borders | $borders |
| L2 regularisation | $l2 |
| Random seed | $seed |

The full configuration and package versions are in [run_manifest.json](run_manifest.json).

### Three memory windows are compared

| Candidate | Historical time window | Maximum prior horse appearances |
| --- | --- | ---: |
| Recent | 180 days | 3 |
| Medium | 730 days | 6 |
| Long | All earlier dates | 20 |

Both limits apply to horse-specific histories: a record must be within the time window and within the last N appearances. **Non-horse contexts use the time horizon without a last-N cap.**

The memory window limits the form/context information supplied for a prediction. It does **not** limit the model's training corpus: training still uses all eligible earlier training rows.

The last-20 limit is a search boundary, not evidence that a horse's older runs have no value. The selected windows and candidate errors are in [lookback_selection.csv](tables/lookback_selection.csv).

### Windows are chosen before the final test

| Stage | Model training data | Prediction period | Purpose |
| --- | --- | --- | --- |
| Tune | Before $tuning_start | $tuning_start to before $test_start | Choose a window for each distance/type segment. |
| Test | Before $test_start | $test_start through $test_end | Assess frozen models, windows, Yes rules and shortlist thresholds. |
| Card | Before $test_start | The card dated $card_date | Reuse the frozen models, window choices and Yes rules, with all form available before the card date. |

Window selection uses each group's squared prediction error, **shrunk towards pooled error with 1,000 runners**. This reduces the influence of noisy results in small groups. Test results do not choose the windows.

The **rolling test** is the last 12 months ending on the latest eligible result, **$test_start through $test_end**. The preceding 12 months ($tuning_start through $tuning_end) are development. All older eligible data can support model fitting. Both development and test require at least 1,000 runners. Advancing Today alone leaves the cutoff and saved models fixed. Adding historical results advances the cutoff and brings older results into the training archive.

Window choices, Yes evidence and candidate eligibility use earlier data. The test reports Index accuracy and betting returns. These dates overlap previous analyses. A future holdout remains valuable.

### How recent form stays available without seeing the future

For every development, test and Card race, form uses results strictly before that race date. Earlier results within the test year can inform later predictions, but never refit the model or choose its windows, Yes thresholds or candidate eligibility. Same-day and future results are excluded. Lookback windows move with each race date; rest days count from the latest available earlier run. Today's card therefore uses the latest available horse, trainer, jockey and partnership records. Models and decision rules remain learned before the test year. Current declarations, ratings and conditions are used; current odds screen bets. This replaces the earlier implementation that incorrectly froze the form archive at the test cutoff.

## 4. What validation found

### Overall test performance

The test covers **$test_races races** and **$test_runners runners**.

| Measure | Model | Comparison |
| --- | ---: | ---: |
| PRB prediction error: RMSE, lower is better | $model_rmse | $neutral_rmse for a neutral PRB prediction of 0.5 |
| Winner rate of the top-ranked horse | $model_win | $market_win for the historical market favourite |

$neutral_comparison $market_comparison

**The market comparison has an information-timing limitation:** historical odds may be starting prices, giving that benchmark later information than a pre-race snapshot. These measures are predictive diagnostics, not a return-on-investment backtest.

Full segment results are in [validation_by_group.csv](tables/validation_by_group.csv). Overall results are in [validation_summary.csv](tables/validation_summary.csv).

### Favourite Pick comparison on Success

The right-hand summary selects one horse with the unique lowest recorded fractional odds in each complete test race. Any race tied for lowest odds has no Favourite Pick. At prices below 5/1 it stakes £1 win. At 5/1 and above it stakes 50p win plus 50p place if standard terms can be verified. Only the Success Odds Range filters Favourite Pick. Race type, handicap, Index, Yes count, place chance and both rank dropdowns affect the left-hand pick alone. Its heading changes to Index Pick, Yes Pick or Index + Yes Pick. All, Win and Place (E/W) summaries report separate stakes and returns using the underlying settled rows. The Favourite Pick CSV lists the distinct selected horses, including any with unavailable each-way settlement.

### Comparison with official ratings

This comparison uses the **same $rated_races test races** for both methods, with an official rating available for every runner. Unrated fields are excluded.

| Measure for each method's top horse | Model | Highest official rating |
| --- | ---: | ---: |
| Mean PRB achieved | $model_rated_prb | $or_prb |
| Winner rate | $model_rated_win | $or_win |

When several horses share the top official rating, their results are averaged within the race. This represents a random choice among those tied horses.

### Success: win, place and each-way returns

The **Success** tab uses the frozen held-out predictions from $test_start through $test_end. **Index Rank** defaults to **Top Rank**, selecting one horse per race by highest unrounded predicted PRB. **Place Rank** selects every horse whose rounded Card Index rank is between 1 and the supplied Places count. Card ranks use minimum ranks for ties, so a cutoff tie can include more horses than the place count. **Yes Rank** starts at **Any rank**. Its **Top Rank** orders the full field by held-out Yes count, then the unrounded Index; if the two top horses remain tied, the race is omitted. Its **Place Rank** takes the first Places horses in that order and omits a race if the boundary is still tied. Missing place counts cannot qualify for either Place Rank mode. The Index and Yes dropdowns can be combined, with **Any rank** disabling that rank constraint. The rounded Index and both Yes selection flags remain in the audit export. Ranks and eligibility are fixed across the complete race before race-type, handicap, Index, chance or price filters, so filtering never promotes or reranks a horse. Each qualifying horse is a separate bet; multiple horses in a race therefore increase that race’s total stake in Place Rank mode. The race count is distinct races, while Selections counts bets.

Prices are grouped into integer bands using the floor of the actual fractional quote: `0–<1`, `1–<2`, `2–<3`, and so on. Lower bounds are included; upper bounds are excluded. Every recorded price is included, including odds-on quotes. Stakes and settlement still use the exact quote, not a band representative. Missing prices are excluded from returns, without selecting a replacement horse. Race-type and handicap selectors start at All and preserve other recorded race types. Filters recompute totals from the selected stakes and returns, rather than averaging row percentages. Success-only minimum/maximum inputs select the two-decimal Card Index and `100 × Places / Run`. Both endpoints are inclusive. Place chance is field coverage from the supplied count, rather than a horse-specific model probability; it uses full precision. Missing place chances remain in the default full range and are excluded when that range is narrowed. Filters apply after the selected rank rule and before grouping into odds bands, and never rerank a race. Compact individual settlement records embedded in the page allow the controls to work offline.

Success also has a Race Class checklist with Classes 1–7 and **No class** for races without a recorded class, including many Irish races. All classes are selected by default. The Prize minimum/maximum inputs use the recorded race prize in pounds, with one-pound arrow steps. Narrowing the Prize range excludes races whose prize is missing; the full range retains them. Both filters affect the left-hand historical pick only. The Favourite Pick remains filtered solely by the Success odds range.

| Price | Win stake | Place stake | Total stake per horse |
| --- | --- | --- | --- |
| Below 5/1 | £1.00 | £0.00 | £1.00 |
| 5/1 and above | £0.50 | £0.50 | £1.00 |

For fractional price `o`, a successful win stake `s` returns `s × (1 + o)`. With place fraction `f`, a successful place stake returns `s × (1 + f × o)`. Returned stakes are included. A winning each-way selection pays both components. The Win half shows the actual win-component stakes and returns; the Place half shows the place leg and combined each-way returns at 5/1+. Profit % is `100 × (returned − staked) / staked`; the overall figure combines the mixed strategy above. Values retain full precision until display.

Place fractions follow [standard settlement terms](https://helpcenter.paddypower.com/app/answers/detail/801-horse-racing-settlement-queries):

| Actual runners | Race condition | Fraction | Paid positions |
| --- | --- | --- | --- |
| Fewer than 5 | Any | Place leg settles to win | 1 |
| 5–7 | Any | 1/4 | 2 |
| 8–11 | Any | 1/5 | 3 |
| 12–15 | Handicap | 1/4 | 3 |
| 16+ | Handicap | 1/4 | 4 |
| 8+ | Non-handicap | 1/5 | 3 |

The supplied `Places` is checked against these terms; a missing count is inferred from standard terms. A nonstandard advertised count does not identify the bookmaker's fraction, so an each-way selection with unverified terms is excluded from returns and counted explicitly. Race descriptions identify handicap status, with shorthand Race Group as a fallback; non-handicaps are identified before handicaps.

Dead-heat settlement divides the relevant returned stake: win credit is one divided by the winner count; place credit is the number of remaining paid positions divided by the number tied at that position, capped at one. Full race results are used for these calculations. Win and place frequencies count qualifying outcomes, while cash returns use the fractional credit.

These are **estimated historical returns** at the recorded quote, which may be a starting price with an unknown capture time. Rule 4, commission, promotions and bookmaker payout rounding are not reconstructed. Implied win % is the average of `100 / (1 + actual fractional odds)` over the selected horses in each band, before bookmaker margin; it is not computed from the band midpoint or lower bound. Fewer than 30 selections is marked as a small sample, without asserting statistical significance.

The Success **Yes count** sliders select an inclusive integer range of confirmed factor advantages and combine with the Index and Yes rank choices, Index, place chance, race type and Success odds. Reset restores the full range. Historical counts use the saved **test-period models trained before the test period**, their original window choices and chronologically available form features. Family SHAP effects are centred across complete race fields and passed through the same `factor_rules.py` thresholds, support requirements, observed-measurement checks and reserve exclusions as the Card.

The family-evidence gate follows the Card definition: confirmation in **both halves of the earlier development year**, using the development models trained before that year. It never reads test-year outcomes. Historical labels are cached against the training signature, held-out model files, predictions, evidence and rule source. Changing Today alone reuses those counts without repeating historical SHAP or fitting models. Selection audit CSVs include `Factors_in_favour`. The Success Yes slider now applies a rule established before the test year; searching for a favourable slider cutoff after seeing test returns remains exploratory.

### Model-score reference combinations

The About table derives separate upper-quartile Index and Yes cutoffs from one top horse per development race, rounds each cutoff up, and requires both. Only race-type/handicap groups with at least 100 development top picks qualify. The procedure is fixed in advance and does not optimise returns. The values in [shortlist_rules.csv](tables/shortlist_rules.csv) are learned from $tuning_start through $tuning_end; [shortlist_test_results.csv](tables/shortlist_test_results.csv) applies them unchanged to $test_start through $test_end. Test win rates and profit % measure the rule, including losses; they do not choose or revise it. Development predictions and held-out-model Yes counts are computed separately from test predictions. These reference scores do not establish future profitability and do not, by themselves, qualify the current bet-type Candidates.

This is post-processing of existing test predictions, not model fitting or lookback selection. The daily script refreshes the tables automatically. The runner export includes place terms, dead-heat credits, component stakes, returns and profit for audit.

## 5. Which predictors are used?

Every supplied column is handled. Identifiers and results have different roles from information available before a race.

### Race and runner information

| Source fields | Treatment |
| --- | --- |
| `Course`, `Race`, `Class`, `AgeLimit`, `Prize`, `Run`, `Dist`, `Going`, `Race Type + Handicap`, `Race Group`, `DistGroup`, `Places` | Pre-race features, historical contexts and nonlinear interactions. Today's field comparisons use active declarations, excluding explicitly labelled reserves. |
| `Race` | Both a categorical race name and indicators for maiden, novice, listed, graded, claiming, apprentice and similar race descriptions. |
| `Class` | Invalid values 0, 47 and 50 become missing. |
| `Horse`, `Trainer`, `Jockey` | Categorical identities, plus strictly prior performance for entities and their combinations. No fuzzy name matching. |
| `Draw` | Raw and relative stall position, plus course × distance/type segment × going × stall-third history. |
| `Age` | Age, age relative to rivals, age rank and age/segment context. |
| `Weight` | Carried pounds, field-relative weight and rank, changes from prior weight, and weight/segment context. |
| `Allow` | A separate jockey-allowance feature and segment context. Weight is taken as total carried pounds as supplied, so allowance is not subtracted a second time. Missing allowance assumes zero. |
| `OR` | Official rating, field-relative rating and rank, and historical rating changes. |
| `Aid` | Whitespace-normalised code, first-use marker, horse-with-aid, trainer-with-aid and aid-in-segment histories. |
| `Days` | Reconstructed from prior observed horse dates for both history and card, because historical Days is almost entirely missing. Supplied card Days is exported for comparison rather than substituted into the trained feature. Missing history stays missing. |

### Past results and market information

| Source fields | Treatment |
| --- | --- |
| `PRB` | The prediction target; also used in strictly prior historical records. |
| `FPos` | Prior finishing position and win/placed flags. Never a same-race predictor. |
| `TotalBtn` | Prior beaten lengths as supplied, also scaled per furlong. Its integer rounding and source ambiguity limit precision. Never a same-race predictor. |
| `Odds`, `Favs` | Prior horse average odds, favourite flag, and performance minus odds-implied pairwise PRB enter the primary Index. Favs indicates historical first/second-favourite status. |
| Current odds | A separate card/CSV comparison, not a direct predictor in the primary Index. Today's market rank is computed from available odds. |

Numeric odds are **fractional profit odds**: decimal return equals `1 + value`. Fractional strings and evens are supported too.

### Identifiers, dates and control fields

| Source fields | Treatment |
| --- | --- |
| `RaceID` | Combined with date, course and time for grouping, audit and output. Never fitted as a numeric predictor. |
| `Type` | Separates historical/training rows from card rows. |
| `RaceDate`, `Time` | Establish chronological cutoffs; calendar month/year and scheduled minutes also provide race context. |
| `No` | Saddlecloth number is displayed and used for identification. It is not fitted: it can encode weight/rating ordering and is not an independent performance measurement. |

### Historical combinations

For each context below, the model receives **prior PRB, win/place rates and the amount of supporting history**.

| Context family | Records used |
| --- | --- |
| Horse suitability | Horse overall; horse/distance; horse/race group; horse/distance × race group; horse/course; horse/going. |
| Trainer | Trainer overall; trainer/course; trainer/going; trainer/distance × race group. |
| Jockey | Jockey overall; jockey/course; jockey/going; jockey/distance × race group. |
| Partnerships | Horse/trainer; horse/jockey; trainer/jockey. |
| Other conditions | Draw, age, weight, allowance and rest contexts; headgear contexts including horse/aid and trainer/aid. |

Sparse horse contexts are shrunk towards fixed neutral priors using **5–8 pseudo-runners**. Larger contexts use **20–40**.

| Prior | Fixed value |
| --- | ---: |
| PRB | 0.5 |
| Win rate | 0.1 |
| Place rate | 0.3 |

These values regularise sparse records; they are not estimates of a particular race's win probability. Counts accompany rates so the model can learn their reliability. Unknown categories are explicit, and missing numbers use the sentinel `-999`, outside normal ranges.

### What was most important in the fitted models?

The leading aggregate importance families in this run were:

$top_families

Model importance measures split/prediction contribution. It does not establish independent statistical significance or a causal effect.

[Feature dictionary](tables/feature_dictionary.csv) · [Full feature importance](tables/feature_importance.csv) · [Exact inputs for today's horses](tables/today_features.csv)

## 6. What makes a factor “Yes”?

### Start with the contribution

Exact CatBoost SHAP contributions are grouped into **16 factor families**. They sum to the raw prediction minus the model baseline.

For the factor table, each family's contribution is centred across the **active rivals in the same race**. A positive number is a comparative advantage, measured in Index points.

This is an explanation of the model, not proof that changing weight, rating, trainer, jockey or another factor would cause that outcome. Correlated families can share importance, and SHAP attribution is model-specific.

### All the relevant checks must pass

| Check | Requirement for Yes |
| --- | --- |
| Comparative advantage | Race-relative contribution **above the factor and form-window threshold**, with a minimum of **0.10 Index points**. |
| Held-out evidence | Jointly shuffling the family's runner features within held-out races must worsen mean squared error by more than **1.96 race-level standard errors**, in **both halves of the pre-test development year**. The models used for this evidence were trained before that development year; test outcomes never enter the gate. |
| Supporting history | Meet the family-specific minimum below. |
| Current information | Rating, weight, age, draw and freshness cannot receive Yes if their corresponding current measurement is unavailable—even if missingness has a positive model contribution. |
| Declaration status | The horse must not be a reserve. |

The threshold is the 50th percentile of supported positive contributions from the earlier development period. For a factor and form window with fewer than 200 examples, the rule pools reference effects from the same factor across windows. If the pooled factor also has fewer than 200 positive examples, it uses the 0.10-point floor. A contribution must strictly exceed the final threshold. The same evidence checks and support minimums apply. The Index itself is unchanged.

The rolling test applies the two Yes rules to identical Index forecasts and compares the complete candidate screens, with the original and revised eligibility groups each determined in development. The median-positive-effect rule marks above-typical positive factor effects. The test results show the practical trade-off in coverage and returns. [Thresholds](tables/yes_thresholds.csv) · [Yes frequency](tables/yes_factor_comparison.csv) · [Betting comparison](tables/yes_policy_comparison.csv)

### Minimum supporting history

| Family | Minimum context runs |
| --- | ---: |
| Form | 2 |
| Horse distance, course, going or race type | 1 |
| Trainer or jockey | 20 |
| Partnerships | 3 |
| Draw | 30 |
| Aids | 10 |
| Rating, weight, age, allowance, freshness and general race conditions | No additional context minimum: these families also use direct pre-race measurements. |

If a family contains several contexts, support is the **maximum** of their counts, not the sum of overlapping records.

### How much confidence should you put in a Yes?

The evidence diagnostic uses up to **1,200 complete, reproducibly sampled races per window and period**. Evidence is pooled across segments assigned to that window; it is not a separate predictive claim for every small distance/type segment.

The development checks use **one permutation**, with **no multiple-testing correction**. Each window/family must pass separately in the first and second six-month halves of the development period. The gate is then frozen before the test year. Provenance columns record actual sampled validation dates and the model training cutoff; the code rejects evidence from the test year or later. These checks support prediction rather than causality, and future confirmation remains valuable. Small groups with no evidence in one half cannot qualify.

### No does not automatically mean bad

No means **no demonstrated advantage under this rule**. The reason distinguishes:

- No positive comparative contribution.
- A predictor family not confirmed in both pre-test development halves.
- Insufficient context runs.
- An unavailable current measurement.
- Reserve status.

[Factor evidence](tables/factor_validation.csv) · [Today's contributions and reasons](tables/today_factors.csv) · [Yes/no matrix](tables/today_factors_yes_no.csv)

### Win and each-way candidates

Up to one option per bet type per race. The win screen requires a quote below 5/1, at least three Index points over the second horse and at least as many Yeses. The each-way screen searches all runners priced at 5/1 or above that rank within the supplied places on raw prediction. It selects the highest Index within 12 points of the leader that exceeds the field median Yes count. The each-way race must have at least five runners and standard terms that match the supplied places. Win stakes are £1. Each-way stakes are 50p win and 50p place.

Each bet type, race type and handicap group needs at least 60 development bets and development profit of at least −15%. This is a minimum history and loss filter for an exploratory shortlist. It allows moderate historical losses. The rolling test reports the unchanged rule's results, including the frequency that a settled ticket made a profit. The group test profit shown for today's horse describes all historical qualifiers in that subgroup. Raw prediction breaks rounded Index ties, then horse name. Filters only hide existing picks. Red names mark candidates. The default order is Index, then Yes, within each bet type.

The standout route measures the size of the lead separately. Win compares Index with the second-ranked horse and Yes with the highest other Yes count. Each-way compares with the highest Index and highest Yes outside the paid places. A horse qualifies on the race screen and shows either a lead of 10 Index points, or a lead of at least three Yeses and at least three Index points. Both leads take priority. The standout route is assessed separately within bet type, race type and handicap status, with the same development sample and return limits. A supported standout gets the slot before a regular qualifier. An unsupported standout appears in the purple review list. The test reports the results of the combined rule and each route. The new comparison follows inspection of earlier summaries, so forward results are needed for a fresh evaluation.

[Standout diagnostics](tables/standout_diagnostics.csv) · [Standout bets](tables/standout_backtest.csv.gz) · [Today’s standouts to review](tables/standouts_to_review.csv)

The frozen diagnostics compare these screens to their respective baselines and split by lead size, Yes versus the second horse, Index and market position, place counts, price bands, distance and class. Baseline win considers the leader at odds below 5/1. Baseline each-way takes the highest Index from eligible quotes within the paid places, before the closeness and Yes screens. The published breakdowns are descriptive. Small samples carry a warning. No additional rule was added for distance or class. Class is already a Race conditions input, and class-change comparisons use the existing difference against average prior class. Missing current or prior class is kept separate. Handicap and race type remain separate for eligibility.

[Current candidates](tables/candidates.csv) · [Candidate group results](tables/candidate_review.json) · [Held-out test bets](tables/candidate_test_bets.csv.gz) · [Detailed diagnostics](tables/candidate_diagnostics.csv)

### Card ordering, reserves and visual score bars

The two rank filters are stacked vertically. Reserves no longer have a separate visibility toggle: their names are mid-grey throughout Card, Factors, details and scatter hovers. They remain provisional and unranked, excluded from active-field comparisons and Candidates. Rank filters keep reserves visible alongside the qualifying active horses; ordinary course/race/search/odds filters still apply.

Card and Factors start with **race time ascending**, then **odds ascending within each complete race**. Equal odds use Course, race identity and horse name for deterministic ordering. Column headings choose the race or runner sort order; the top panel retains only the Races Grouped toggle. Races stay together unless **Races Grouped** is turned off; that switch permits whole-card sorting. The top-panel fractional odds range uses number inputs with one-unit arrow steps; typed values can be fractional. Missing values remain last in either direction. Column headings update the appropriate race/runner level, and Reset restores the default hierarchy. Candidates keep their independent evidence-based order; their header sorting remains available. Success filters and Reset remain independent.

Index and Yes cells retain their numerical values with a rounded blue bar behind the black number. Historical Index reference points use all $test_runners frozen test-period runner predictions from $test_start through $test_end, clipped to 0–100 and rounded to the exported two-decimal Index. Bars map percentile 1 to 0% width, percentile 50 to 50%, and percentile 99 to 100%, interpolating between the 99 percentile knots and clipping outside them. This is **linear in historical percentile**, so the actual median Index is half-full; it is not a linear raw-Index scale or a win probability. Yes bars map zero to no fill and the complete snapshot factor-family count to full width (currently 16). These are visual indicators only and do not change Index, Yes, ranks, forecasts or candidate qualification. Reference values and sample dates are exported in [score_display_scale.json](tables/score_display_scale.json).

## 7. How missing distance bands were recovered

Missing bands were recovered for **$inferred_history historical runners** and **$inferred_today card runners**. Existing supplied bands are preserved.

Distances are parsed from miles, furlongs and yards, then assigned using the observed source boundaries:

| Band | Distance in furlongs |
| --- | --- |
| Sprint | Below 7 |
| 7f | 7 to below 8 |
| Mile | 8 to below 10 |
| Middle | 10 to below 13 |
| Long | 13 to below 16 |
| Long2m | 16 to below 20 |
| Long2m3 | 20 to below 24 |
| Long3m — added in this iteration | 24 and above: three miles and further |

The original band is retained in `DistGroup_source`; inference is flagged in `DistGroup_inferred`. **Unresolved bands remaining: $unresolved_bands.**

## 8. Limits to keep in mind

### Timing and field information

- No feature history uses future results or results from the current calendar date.
- Historical fields are assumed to contain actual runners. A pre-race declared field can differ.
- The data does not prove when historical race attributes, ratings, going or market information were captured.

### Coverage and identity

- Exact names are used after whitespace normalisation. Spelling or syndicate changes can fragment histories; no fuzzy matching is applied.
- Pedigree, sectional times, speed information, track configuration, weather and paddock information are unavailable.
- Source quality and the finite memory-window grid limit the conclusions.

### Stability and live use

- The file spans a long period. Segment backtest results are available, but stability should also be checked on future real daily snapshots.
- If a reserve is promoted, update the input and rerun. Withdrawn horses also need removing from the source.
- Snapshot odds coverage may be incomplete. Market shares use available odds and are **not calibrated win probabilities**.
- Predictive performance does not demonstrate betting profitability.

## 9. Where to inspect the detail

| File | What it contains |
| --- | --- |
| [shortlist_rules.csv](tables/shortlist_rules.csv) | Frozen pre-test Index/Yes combinations and development coverage. |
| [shortlist_test_results.csv](tables/shortlist_test_results.csv) | Unchanged shortlist combinations assessed over the rolling test year. |
| [tune_predictions.csv.gz](tables/tune_predictions.csv.gz) | Earlier development predictions used for selecting windows and shortlist thresholds. |
| [today_index.csv](tables/today_index.csv) | Card declarations, scores, ranks, supporting history and market comparison. |
| [today_factors_yes_no.csv](tables/today_factors_yes_no.csv) | The wide yes/no table. |
| [today_factors.csv](tables/today_factors.csv) | Contributions, validation status and reasons for each horse/factor. |
| [today_features.csv](tables/today_features.csv) | Exact predictor values supplied to the selected model for each card runner. |
| [factor_profile_by_group.csv](tables/factor_profile_by_group.csv) | Today's absolute contribution sizes and yes fractions by distance/type group. This describes current-card attribution, not separately validated group predictive importance. |
| [lookback_selection.csv](tables/lookback_selection.csv) | Candidate errors and the selected memory window for each segment. |
| [validation_summary.csv](tables/validation_summary.csv) | Overall tuning and test results. |
| [validation_by_group.csv](tables/validation_by_group.csv) | Test results by distance/type segment. |
| [factor_validation.csv](tables/factor_validation.csv) | Held-out permutation evidence. |
| [feature_importance.csv](tables/feature_importance.csv) | Fitted-model importance by feature and family. |
| [feature_dictionary.csv](tables/feature_dictionary.csv) | Feature-to-family mapping. |
| [test_predictions.csv.gz](tables/test_predictions.csv.gz) | Test-period predictions and outcomes for inspection. |
| [success_by_odds.csv](tables/success_by_odds.csv) | Win, place and each-way returns in integer odds bands, with component stakes and profit percentages. |
| [test_top_index.csv.gz](tables/test_top_index.csv.gz) | Default top-only selections, with prices, results, place terms, settlement credits, stakes and returns. |
| [success_by_race_type.csv](tables/success_by_race_type.csv) | Odds-band results for each race-type/handicap combination. |
| [test_rank_within_places.csv.gz](tables/test_rank_within_places.csv.gz) | Every Card-rank-within-places selection and its settlement; dedicated within-places band and race-type CSVs are also generated. |
| [success_summary.json](tables/success_summary.json) | Embedded band summaries, race-type/handicap cohorts and compact individual records for Index/place-chance filtering. |
| [data_audit.json](tables/data_audit.json) | Counts, dates and data-quality decisions. |
| [run_manifest.json](run_manifest.json) | Data/source hashes, run arguments, model parameters and package versions. |

## 10. Reproduce or update the card

The default input is `~/Dropbox/Horses/Dildex2/dildex2.parquet`. Let Dropbox sync the file, then run from the project directory:

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python horse_index.py --output . --as-of $card_date
python -m http.server 8000
```

Open `dildex2.html` directly, or visit `http://localhost:8000/dildex2.html`. `index.html` redirects there. The card data is embedded, so direct file viewing works.

Updating is a **manual rerun** after replacing the parquet. Publication is not automatically scheduled.

The Card abbreviates Going labels for display (Gd, Sft, Yldg, Hvy, Std and hyphenated combinations), uses Prior and Wt v Fld headings, and keeps narrower horizontal padding. Source values and predictors retain their original meanings. Success has a separate historical-odds filter; the Card, Factors and scatters share a current-runner odds filter. Neither range changes the other. Reset clears only the active page’s filter set.

### Caches, settings and verification

| Item | Behaviour |
| --- | --- |
| History check | A content fingerprint of the historical rows before the card date, using every supplied column. Added, removed or corrected historical rows change it. Row order, column order and parquet compression do not. |
| Daily update | When only Today changes, reuse the fitted models, window choices, factor evidence and validation tables. Rebuild current-card features as needed, then calculate fresh scores, ranks and Yes/no factors. |
| Feature cache | Uses the complete input-file SHA-256 and feature-source hash. A new card may invalidate these calculations without invalidating the trained models. |
| Training cache | Uses the history fingerprint, feature and learning code, statistical model settings, validation dates and CatBoost version. Changes to these, or missing required saved artifacts, refresh the training state. Compatible individual checkpoints can still be reused during recovery. |
| `--rebuild` | Forces a fresh run. |
| `--iterations` | Changes the trained model and therefore triggers retraining. This run used $trees trees and seed $seed. |
| `--threads` | Controls CPU use for fitting and scoring. Changing it alone does not trigger retraining. |
| Environment | Versions are recorded in `run_manifest.json` and `requirements-lock.txt`. A different environment may produce slightly different models. |

The daily `run_nags.sh` reads the Dropbox path directly, prints generation time and publishes the outputs. `--input PATH` can override the Python default. No automatic watcher is installed. `.cache/last_run.json` records elapsed seconds, model fits and feature-cache hits/builds locally; it is not published. Unchanged history still requires current-card feature/scoring work, but reuses trained models and historical evaluation.

Keep **both `models/` and `.cache/`** between runs. They hold the fitted models and the matching historical validation state. These directories are local and ignored by Git; the original parquet and fitted models are not published. The existing first-iteration models can be adopted without fitting only after their training rows, feature calculations, learning rules, settings and library version are verified to match.

The console reports whether history changed and how many models were fitted. `run_manifest.json` records `history_sha256`, `training_signature`, and a `training` section with the reason, whether models and validation were reused, the fitted-model list and the date of the historical training snapshot.

If history is refreshed weekly, the rolling cutoff moves with each historical refresh. Between refreshes the available results stay fixed, but form windows move with the card date and rest days use the latest available appearance before that date.

`tests/test_index.py` covers same-date/future exclusion, odds and distance conversion, entity isolation, quarantine and chronology/window-selection contracts. `tests/test_history_cache.py` checks historical additions, corrections and deletions, parquet rewrites and date changes. Its integration check forbids fitting while advancing Today, then verifies that adding history causes fitting. The repository also includes snapshot-consistency and browser checks.

## 11. Glossary

| Term | Meaning here |
| --- | --- |
| PRB | Percentage of rivals beaten; the model's prediction target. |
| RMSE | Root mean squared prediction error. Lower values mean more accurate PRB predictions. |
| Segment | A `DistGroup × Race Group` combination. |
| Pooled model | A model sharing information across race groups, while using group-specific features and contexts. |
| Context | A historical combination such as trainer/course or horse/going. |
| Support | The number of eligible earlier runs backing a historical context. |
| Shrinkage | Pulling a sparse estimate towards a common prior to reduce noise. |
| SHAP contribution | A model-specific attribution of part of a prediction to a feature or family. |
| Permutation check | Shuffling related features and checking whether held-out prediction error worsens. |
| Holdout | Races excluded from fitting the model that predicts them. Development holdouts can guide choices; the final test year only assesses frozen choices. |
| Evidence gate | A pass/fail rule for whether a factor family is allowed to qualify for Yes. Here it must pass the permutation check in both pre-test development halves. |

## Relative Card: race-relative chances

The Relative Card adds estimated Win % and Place % to the same runners and filters as Card. A coherent conversion fitted on development races uses each horse's Index alongside every active rival's Index. Win chances add to 100% across a complete race. Place chances add to its supplied Places count and include winners. A horse with an Index of 85 can therefore have a higher chance against rivals scored 50, 40, 30, 20 than against rivals scored 80, 75, 70, 65. Larger fields create more possible winners; the model handles their full score distribution. Reserves are excluded. Missing place counts leave Place % blank. This conversion is checked on the final held-out year and is separate from the Index and Yes rules. It is an estimate, not a guaranteed betting edge; current odds do not determine it. [Relative-chance calibration](tables/relative_chance_model.json) · [Held-out audit](tables/relative_chance_test.csv.gz)
