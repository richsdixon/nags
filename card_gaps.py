"""Index leads within the complete active field for the card and bookmaker views."""

import numpy as np
import pandas as pd


def add_index_gaps(frame):
    """Attach Gw (leader versus second) and Gp (placed rank versus first outside)."""
    result = frame.copy()
    result['Gw'] = np.nan
    result['Gp'] = np.nan
    active = result.loc[~result.reserve & result.Index.notna()]
    for _, field in active.groupby('race_key', sort=False):
        ordered = field.sort_values(['Index', 'Horse'], ascending=[False, True], kind='stable')
        scores = ordered.Index.to_numpy(dtype=float)
        if len(scores) > 1:
            leaders = ordered.index[ordered.Rank.eq(1).fillna(False)]
            result.loc[leaders, 'Gw'] = np.round(scores[0] - scores[1], 2)
        places = pd.to_numeric(ordered.Places, errors='coerce').dropna()
        if places.empty or places.nunique() != 1:
            continue
        count = int(places.iloc[0])
        if places.iloc[0] != count or not 0 < count < len(scores):
            continue
        outside = scores[count]
        eligible = ordered.loc[ordered.Rank.le(count).fillna(False)]
        result.loc[eligible.index, 'Gp'] = (eligible.Index - outside).round(2)
    return result
