"""Held-out win and place returns by cumulative model-chance threshold."""
from pathlib import Path

import numpy as np
import pandas as pd


GROUPS = ('Ch', 'Cnh', 'Fh', 'Fnh', 'Hh', 'Hnh')


def build_curves(out):
    out = Path(out)
    cols = ['race_key', 'Horse', 'Race Group', 'odds_fractional',
            'win_credit', 'place_credit', 'place_fraction']
    results = pd.read_csv(out / 'tables/test_success_candidates.csv.gz', usecols=cols)
    chances = pd.read_csv(out / 'tables/relative_chance_test.csv.gz',
                          usecols=['race_key', 'Horse', 'win_chance', 'place_chance'])
    rows = results.merge(chances, on=['race_key', 'Horse'], validate='one_to_one')
    rows = rows.loc[rows['Race Group'].isin(GROUPS)].copy()
    curves = []
    for metric, chance, credit, payout in (
        ('win', 'win_chance', 'win_credit', 1 + rows.odds_fractional),
        ('place', 'place_chance', 'place_credit', 1 + rows.odds_fractional * rows.place_fraction),
    ):
        price_ok = (rows.odds_fractional.ge(0) & rows.odds_fractional.lt(5)
                    if metric == 'win' else rows.odds_fractional.ge(5))
        eligible = rows.loc[price_ok & rows[chance].notna() & payout.notna() & rows[credit].notna()].copy()
        eligible['chance_pct'] = eligible[chance].clip(0, 1) * 100
        eligible['return'] = payout.loc[eligible.index] * eligible[credit]
        for group in GROUPS:
            group_rows = eligible.loc[eligible['Race Group'].eq(group)]
            for threshold in range(0, 101, 5):
                selected = group_rows.loc[group_rows.chance_pct.ge(threshold)]
                bets = len(selected)
                returned = float(selected['return'].sum())
                curves.append({'metric': metric, 'race_group': group,
                               'threshold_pct': threshold, 'bets': bets,
                               'races': int(selected.race_key.nunique()),
                               'staked': float(bets), 'returned': returned,
                               'profit': returned - bets,
                               'roi_pct': 100 * (returned / bets - 1) if bets else np.nan})
    frame = pd.DataFrame(curves)
    frame.to_csv(out / 'tables/roi_by_probability_threshold.csv', index=False, float_format='%.6f')
    return frame
