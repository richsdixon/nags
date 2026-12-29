"""Held-out win frequency of rank-one horses at exact fractional prices."""
from pathlib import Path
import json

import numpy as np
import pandas as pd


COMMON_PRICES = [('Evens', 1.0), ('6/4', 1.5), ('13/8', 13/8), ('15/8', 15/8)] + [
    (f'{price}/1', float(price)) for price in [2, 3, 4, 5, 6, 7, 8, 10, 12, 14, 16, 20, 25, 50, 100]
]


def analyse_success(predictions, history):
    """Rank complete held-out fields before examining prices; retain joint rank one."""
    keys = ['race_key', 'Horse']
    if predictions.empty:
        raise ValueError('No held-out predictions available for the Success report')
    if not np.isfinite(predictions.predicted_prb).all() or not predictions.win.isin([0, 1]).all():
        raise ValueError('Invalid held-out predictions or win indicators')
    historical = history.loc[history.Type.eq('Hist'), keys + ['odds_fractional']]
    test = predictions.drop(columns=['odds_fractional'], errors='ignore').merge(
        historical, on=keys, how='left', validate='one_to_one', indicator=True)
    if not test['_merge'].eq('both').all():
        raise ValueError('Some held-out horses could not be matched to historical odds')
    test = test.drop(columns='_merge')
    test['Index'] = (100 * test.predicted_prb.clip(0, 1)).round(2)
    test['Rank'] = test.groupby('race_key').Index.rank(method='min', ascending=False).astype(int)
    top = test.loc[test.Rank.eq(1)].copy()
    top['odds_fractional'] = pd.to_numeric(top.odds_fractional, errors='coerce')
    known = np.isfinite(top.odds_fractional) & top.odds_fractional.ge(0)
    listed = np.zeros(len(top), dtype=bool)
    rows = []
    for label, odds in COMMON_PRICES:
        # Exact quoted price, allowing only floating-point representation noise.
        take = np.isclose(top.odds_fractional, odds, rtol=0, atol=1e-9)
        listed |= take
        selected = top.loc[take]
        count = len(selected)
        wins = int(selected.win.sum())
        expected = 100 / (1 + odds)
        observed = 100 * wins / count if count else None
        rows.append(dict(price=label, odds_fractional=odds, top_index_runners=count,
            races=int(selected.race_key.nunique()), wins=wins, win_pct=observed,
            expected_win_pct=expected, difference_pp=observed-expected if count else None,
            sample='No runners' if count == 0 else 'Small sample' if count < 30 else '30+ runners'))
    counts = top.groupby('race_key').size()
    meta = dict(test_start=str(pd.to_datetime(test.RaceDate).min().date()),
        test_end=str(pd.to_datetime(test.RaceDate).max().date()), test_runners=len(test),
        test_races=int(test.race_key.nunique()), top_index_runners=len(top),
        joint_top_races=int(counts.gt(1).sum()), listed_price_runners=int(listed.sum()),
        other_price_runners=int((known & ~listed).sum()), missing_odds_runners=int((~known).sum()))
    return pd.DataFrame(rows), meta, top


def write_success(out, history, report):
    """Cheap post-processing, independent of model fitting and the training cache."""
    out = Path(out)
    predictions = pd.read_csv(out/'tables/test_predictions.csv.gz')
    dates = pd.to_datetime(predictions.RaceDate)
    if not dates.ge(pd.Timestamp(report['test_start'])).all():
        raise ValueError('Success predictions precede the frozen test period')
    if 'history_end' in report and not dates.le(pd.Timestamp(report['history_end'])).all():
        raise ValueError('Success predictions extend beyond the historical test period')
    table, meta, top = analyse_success(predictions, history)
    table.to_csv(out/'tables/success_by_odds.csv', index=False)
    top.to_csv(out/'tables/test_top_index.csv.gz', index=False,
        compression={'method': 'gzip', 'mtime': 0})
    payload = dict(rows=json.loads(table.to_json(orient='records')), meta=meta)
    (out/'tables/success_summary.json').write_text(json.dumps(payload, indent=2))
    return payload
