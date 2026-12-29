"""Held-out returns for one top-index selection per race, using recorded prices."""
from fractions import Fraction
from pathlib import Path
import json
import re

import numpy as np
import pandas as pd

TERM_SOURCE = 'https://helpcenter.paddypower.com/app/answers/detail/801-horse-racing-settlement-queries'
SUM_COLUMNS = ['settled_bets', 'win_only_bets', 'ew_bets', 'placed', 'win_stake', 'win_return',
    'place_stake', 'place_return', 'ew_stake', 'ew_return', 'strategy_stake', 'strategy_return',
    'quarter_bets', 'fifth_bets', 'all_to_win_bets', 'excluded_bets']
COUNT_COLUMNS = ['settled_bets', 'win_only_bets', 'ew_bets', 'placed', 'quarter_bets',
    'fifth_bets', 'all_to_win_bets', 'excluded_bets']
OBSERVATION_COLUMNS = ['odds_fractional','Index','place_chance_pct','group_index','win',
    'win_stake','win_return','place_stake','place_return','place_fraction','placed','settled_bets']


def price_label(value):
    if np.isclose(value, 1, rtol=0, atol=1e-9):
        return 'Evens'
    fraction = Fraction(float(value)).limit_denominator(1000)
    if abs(float(fraction)-value) <= 1e-8:
        return f'{fraction.numerator}/{fraction.denominator}'
    return f'{value:.9f}'.rstrip('0').rstrip('.') + '/1'


def classify_race(description, group):
    text = str(description).strip()
    lower = text.lower()
    code = str(group).strip().lower()
    if re.search(r'non[\s-]*handicap', lower):
        status = 'Non-Handicap'
    elif 'handicap' in lower:
        status = 'Handicap'
    else:
        status = {'ch':'Handicap', 'hh':'Handicap', 'fh':'Handicap',
            'cnh':'Non-Handicap', 'hnh':'Non-Handicap', 'fnh':'Non-Handicap'}.get(code, 'Unknown')
    family = re.sub(r'\s+(?:non[\s-]*)?handicap\b.*$', '', text, flags=re.I).strip()
    if not family or family.lower() in ['unknown', 'none', 'nan']:
        family = {'c':'Chase', 'h':'Hurdle', 'f':'Flat'}.get(code[:1], 'Other / unknown')
    return family, status


def place_terms(runners, places, handicap):
    """Standard terms only: nonstandard advertised place counts need explicit terms."""
    if not np.isfinite(runners) or runners < 2 or runners != int(runners):
        return np.nan, np.nan, 'Unverified runners'
    if runners < 5:
        fraction, paid = 1., 1
    elif runners < 8:
        fraction, paid = .25, 2
    elif runners < 12 or handicap == 'Non-Handicap':
        fraction, paid = .2, 3
    elif handicap == 'Handicap':
        fraction, paid = .25, 4 if runners >= 16 else 3
    else:
        return np.nan, np.nan, 'Unverified handicap status'
    if np.isfinite(places) and places != paid:
        return np.nan, places, 'Nonstandard place count: fraction unknown'
    return fraction, paid, 'All to win' if fraction == 1 else '1/4' if fraction == .25 else '1/5'


def settle_selections(predictions, history):
    keys = ['race_key', 'Horse']
    if predictions.empty:
        raise ValueError('No held-out predictions available for the Success report')
    if not np.isfinite(predictions.predicted_prb).all() or not predictions.win.isin([0, 1]).all():
        raise ValueError('Invalid held-out predictions or win indicators')
    columns = keys + ['odds_fractional','FPos','Run','Places','Race Type + Handicap','Race Group']
    historical = history.loc[history.Type.eq('Hist'), columns]
    test = predictions.drop(columns=[c for c in columns if c not in keys], errors='ignore').merge(
        historical, on=keys, how='left', validate='one_to_one', indicator=True)
    if not test['_merge'].eq('both').all():
        raise ValueError('Some held-out horses could not be matched to historical settlement data')
    test = test.drop(columns='_merge')
    if not test.groupby('race_key').Run.transform('size').eq(test.Run).all():
        raise ValueError('Success returns require complete held-out race fields')
    if test.FPos.isna().any() or not test.win.eq(test.FPos.eq(1).astype(int)).all():
        raise ValueError('Historical finish positions disagree with the saved test outcomes')
    classification = [classify_race(a,b) for a,b in zip(test['Race Type + Handicap'], test['Race Group'])]
    test[['race_type','handicap_type']] = pd.DataFrame(classification, index=test.index)
    terms = [place_terms(a,b,c) for a,b,c in zip(test.Run, test.Places, test.handicap_type)]
    test[['place_fraction','paid_places','place_terms']] = pd.DataFrame(terms, index=test.index)
    test['place_fraction'] = pd.to_numeric(test.place_fraction)
    test['paid_places'] = pd.to_numeric(test.paid_places)
    # Split the returned stake as well as winnings in a dead heat.
    winners = test.win.groupby(test.race_key).transform('sum')
    if winners.lt(1).any():
        raise ValueError('Every held-out race must contain a winner')
    test['win_credit'] = test.win / winners
    ties = test.groupby(['race_key','FPos']).Horse.transform('size')
    ahead = test.groupby('race_key').FPos.rank(method='min') - 1
    test['place_credit'] = ((test.paid_places-ahead)/ties).clip(0,1).where(test.FPos.le(test.paid_places), 0)
    test['Index'] = (100*test.predicted_prb.clip(0,1)).round(2)
    display_ties = test.Index.eq(test.groupby('race_key').Index.transform('max')).groupby(test.race_key).sum()
    # One bet per race. Never use price or outcome to break a prediction tie.
    top = test.sort_values(['race_key','predicted_prb','Horse'], ascending=[True,False,True], kind='stable').drop_duplicates('race_key').copy()
    top['Rank'] = 1
    # Field coverage, not a model probability that this particular horse places.
    top['place_chance_pct'] = (100*top.Places/top.Run).where(
        top.Places.ge(0) & top.Places.le(top.Run) & top.Run.gt(0))
    top['odds_fractional'] = pd.to_numeric(top.odds_fractional, errors='coerce')
    known = np.isfinite(top.odds_fractional) & top.odds_fractional.ge(0)
    each_way = top.odds_fractional.ge(5)
    settled = known & (~each_way | top.place_fraction.notna())
    top['settled_bets'] = settled.astype(int)
    top['excluded_bets'] = (~settled).astype(int)
    top['ew_bets'] = (settled & each_way).astype(int)
    top['win_only_bets'] = (settled & ~each_way).astype(int)
    top['win_stake'] = np.where(settled, np.where(each_way,.5,1.), 0.)
    top['place_stake'] = .5*top.ew_bets
    top['win_return'] = (top.win_stake*(1+top.odds_fractional)*top.win_credit).fillna(0)
    top['place_return'] = (top.place_stake*(1+top.odds_fractional*top.place_fraction)*top.place_credit).fillna(0)
    top['placed'] = (top.ew_bets.eq(1) & top.place_credit.gt(0)).astype(int)
    top['ew_stake'] = top.ew_bets.astype(float)
    top['ew_return'] = (top.win_return+top.place_return).where(top.ew_bets.eq(1), 0.)
    top['strategy_stake'] = top.win_stake+top.place_stake
    top['strategy_return'] = top.win_return+top.place_return
    top['strategy_profit'] = top.strategy_return-top.strategy_stake
    for name, fraction in [('quarter_bets',.25),('fifth_bets',.2),('all_to_win_bets',1.)]:
        top[name] = (top.ew_bets.eq(1) & top.place_fraction.eq(fraction)).astype(int)
    meta = dict(test_start=str(pd.to_datetime(test.RaceDate).min().date()),
        test_end=str(pd.to_datetime(test.RaceDate).max().date()), test_runners=len(test),
        test_races=int(test.race_key.nunique()), top_index_runners=len(top),
        joint_top_races=int(display_ties.gt(1).sum()), missing_odds_runners=int((~known).sum()),
        unverified_ew_runners=int((known & each_way & ~settled).sum()),
        selection_rule='One highest raw prediction per race; exact ties use Horse name',
        stake_rule='GBP 1 win below 5/1; GBP 0.50 win + GBP 0.50 place at 5/1 and above',
        terms_source=TERM_SOURCE)
    return top, meta


def summary_record(frame, odds=None):
    count = len(frame)
    row = dict(top_index_runners=count, races=int(frame.race_key.nunique()), wins=int(frame.win.sum()))
    row.update({name: int(frame[name].sum()) if name in COUNT_COLUMNS else float(frame[name].sum()) for name in SUM_COLUMNS})
    row['win_pct'] = 100*row['wins']/count if count else None
    row['place_pct'] = 100*row['placed']/row['ew_bets'] if row['ew_bets'] else None
    for prefix in ['win','place','ew','strategy']:
        stake, returned = row[prefix+'_stake'], row[prefix+'_return']
        row[prefix+'_profit'] = returned-stake
        row[prefix+'_profit_pct'] = 100*(returned-stake)/stake if stake else None
    row['sample'] = 'No runners' if not count else 'Small sample' if count < 30 else '30+ runners'
    if odds is not None:
        row.update(price=price_label(odds), odds_fractional=float(odds), expected_win_pct=100/(1+odds))
        row['difference_pp'] = row['win_pct']-row['expected_win_pct'] if count else None
    return row


def summary_band(frame, band):
    """Presentation bands never replace the actual quote used for settlement."""
    row = summary_record(frame)
    row.update(odds_band=int(band), price=f'{int(band)}–<{int(band)+1}',
        band_min=float(band), band_max_exclusive=float(band)+1,
        implied_win_pct_sum=float((100/(1+frame.odds_fractional)).sum()))
    row['expected_win_pct'] = row['implied_win_pct_sum']/len(frame) if len(frame) else None
    row['difference_pp'] = row['win_pct']-row['expected_win_pct'] if len(frame) else None
    return row


def analyse_success(predictions, history):
    top, meta = settle_selections(predictions, history)
    known = top.loc[np.isfinite(top.odds_fractional) & top.odds_fractional.ge(0)]
    known = known.assign(odds_band=np.floor(known.odds_fractional).astype(int))
    rows = [summary_band(group, band) for band,group in known.groupby('odds_band', sort=True)]
    meta['price_count'] = int(known.odds_fractional.nunique())
    meta['band_count'] = len(rows)
    meta['price_values'] = sorted(known.odds_fractional.unique().tolist())
    meta['totals'] = summary_record(top)
    return pd.DataFrame(rows, columns=list(summary_band(top.iloc[:0], 0))), meta, top


def write_success(out, history, report):
    out = Path(out)
    predictions = pd.read_csv(out/'tables/test_predictions.csv.gz')
    dates = pd.to_datetime(predictions.RaceDate)
    if not dates.ge(pd.Timestamp(report['test_start'])).all():
        raise ValueError('Success predictions precede the frozen test period')
    if 'history_end' in report and not dates.le(pd.Timestamp(report['history_end'])).all():
        raise ValueError('Success predictions extend beyond the historical test period')
    table, meta, top = analyse_success(predictions, history)
    groups, detailed = [], []
    for (race_type, handicap_type), cohort in top.groupby(['race_type','handicap_type'], sort=True):
        known = cohort.loc[np.isfinite(cohort.odds_fractional) & cohort.odds_fractional.ge(0)]
        known = known.assign(odds_band=np.floor(known.odds_fractional).astype(int))
        records = [summary_band(frame, band) for band,frame in known.groupby('odds_band',sort=True)]
        groups.append(dict(race_type=race_type, handicap_type=handicap_type, rows=records, totals=summary_record(cohort)))
        detailed.extend(dict(race_type=race_type, handicap_type=handicap_type, **row) for row in records)
    table.to_csv(out/'tables/success_by_odds.csv',index=False)
    pd.DataFrame(detailed, columns=['race_type','handicap_type',*table.columns]).to_csv(out/'tables/success_by_race_type.csv',index=False)
    top.to_csv(out/'tables/test_top_index.csv.gz',index=False,compression={'method':'gzip','mtime':0})
    group_lookup = {(group['race_type'],group['handicap_type']):i for i,group in enumerate(groups)}
    observations = top.assign(group_index=[group_lookup[(a,b)] for a,b in zip(top.race_type,top.handicap_type)])
    values = json.loads(observations[OBSERVATION_COLUMNS].to_json(orient='values',double_precision=15))
    payload = dict(rows=json.loads(table.to_json(orient='records')),meta=meta,groups=groups,
        observations=dict(columns=OBSERVATION_COLUMNS,values=values))
    (out/'tables/success_summary.json').write_text(json.dumps(payload,separators=(',',':'),allow_nan=False))
    return payload
