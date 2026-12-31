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
    'win_stake','win_return','place_stake','place_return','place_fraction','placed','settled_bets',
    'Rank','Places','favourite_pick','top_pick','within_places','race_index','Factors_in_favour',
    'Yes_rank','yes_top_pick','yes_within_places','Class','Prize']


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


def settle_selections(predictions, history, rank_mode='top'):
    if rank_mode not in ['top','within_places','candidates','all']:
        raise ValueError('Unknown Success rank mode')
    keys = ['race_key', 'Horse']
    if predictions.empty:
        raise ValueError('No held-out predictions available for the Success report')
    if not np.isfinite(predictions.predicted_prb).all() or not predictions.win.isin([0, 1]).all():
        raise ValueError('Invalid held-out predictions or win indicators')
    columns = keys + ['odds_fractional','FPos','Run','Places','Class','Prize','Race Type + Handicap','Race Group']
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
    # Fix ranks across each complete race before applying any report filters.
    test = test.sort_values(['race_key','predicted_prb','Horse'], ascending=[True,False,True], kind='stable').copy()
    test['Rank'] = test.groupby('race_key').Index.rank(method='min',ascending=False).astype(int)
    test['top_pick'] = (~test.race_key.duplicated()).astype(int)
    test['within_places'] = (test.Places.notna() & test.Rank.ge(1) & test.Rank.le(test.Places)).astype(int)
    test['race_index'] = test.groupby('race_key',sort=True).ngroup()
    take = test.top_pick.eq(1) if rank_mode=='top' else test.within_places.eq(1) if rank_mode=='within_places' else test.top_pick.eq(1)|test.within_places.eq(1)
    top = test.copy() if rank_mode in ('all','candidates') else test.loc[take].copy()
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
        rank_mode=rank_mode,
        selection_rule='Top: one highest raw prediction; within places: rounded Card rank <= Places, including cutoff ties',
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


def analyse_success(predictions, history, rank_mode='top'):
    top, meta = settle_selections(predictions, history, rank_mode)
    return analyse_settled(top,meta)


def analyse_settled(top,meta):
    meta = dict(meta)
    known = top.loc[np.isfinite(top.odds_fractional) & top.odds_fractional.ge(0)]
    known = known.assign(odds_band=np.floor(known.odds_fractional).astype(int))
    rows = [summary_band(group, band) for band,group in known.groupby('odds_band', sort=True)]
    meta['price_count'] = int(known.odds_fractional.nunique())
    meta['band_count'] = len(rows)
    meta['price_values'] = sorted(known.odds_fractional.unique().tolist())
    meta['totals'] = summary_record(top)
    return pd.DataFrame(rows, columns=list(summary_band(top.iloc[:0], 0))), meta, top


def write_success(out, history, report, yes_counts=None):
    out = Path(out)
    predictions = pd.read_csv(out/'tables/test_predictions.csv.gz')
    dates = pd.to_datetime(predictions.RaceDate)
    if not dates.ge(pd.Timestamp(report['test_start'])).all():
        raise ValueError('Success predictions precede the frozen test period')
    if ('test_end' in report or 'history_end' in report) and not dates.le(pd.Timestamp(report.get('test_end',report.get('history_end')))).all():
        raise ValueError('Success predictions extend beyond the historical test period')
    candidates, metadata = settle_selections(predictions,history,'candidates')
    if yes_counts is not None:
        if yes_counts.duplicated(['race_key','Horse']).any():raise ValueError('Duplicate held-out Yes counts')
        candidates=candidates.merge(yes_counts[['race_key','Horse','Factors_in_favour']],on=['race_key','Horse'],how='left',validate='one_to_one')
        if candidates.Factors_in_favour.isna().any():raise ValueError('Missing historical Yes counts for Success selections')
    else:
        candidates['Factors_in_favour']=np.nan
    # Rank the complete race before any Success filters. Index breaks equal Yes
    # counts; an exact Index tie at the selection boundary excludes that race.
    candidates = candidates.sort_values(['race_key','Factors_in_favour','predicted_prb'],
        ascending=[True,False,False],kind='stable').copy()
    candidates['Yes_rank'] = candidates.groupby('race_key').cumcount()+1
    previous = candidates.groupby('race_key')[['Factors_in_favour','predicted_prb']].shift(1)
    candidates['yes_boundary_tie'] = (candidates.Factors_in_favour.eq(previous.Factors_in_favour)
        & candidates.predicted_prb.eq(previous.predicted_prb))
    unresolved_top = set(candidates.loc[candidates.Yes_rank.eq(2)&candidates.yes_boundary_tie,'race_key'])
    places = pd.to_numeric(candidates.Places,errors='coerce')
    unresolved_places = set(candidates.loc[candidates.yes_boundary_tie &
        candidates.Yes_rank.eq(places+1),'race_key'])
    candidates['yes_top_pick'] = (candidates.Yes_rank.eq(1)&~candidates.race_key.isin(unresolved_top)).astype(int)
    candidates['yes_within_places'] = (candidates.Yes_rank.le(places)&places.ge(1)
        &~candidates.race_key.isin(unresolved_places)).astype(int)
    if yes_counts is None:
        candidates[['yes_top_pick','yes_within_places']] = 0
    metadata['yes_available']=yes_counts is not None
    dictionary=out/'tables/feature_dictionary.csv'
    metadata['yes_factor_count']=int(pd.read_csv(dictionary).factor.nunique()) if dictionary.exists() else 16
    metadata['yes_definition']='Frozen test models; Card rules; evidence confirmed in both pre-test development halves'
    metadata['yes_evidence_uses_test']=False
    metadata['validation_policy']=report.get('validation_policy','specified_holdout')
    metadata['observed_test_start']=metadata['test_start']
    metadata['observed_test_end']=metadata['test_end']
    if 'test_end' in report:
        metadata['test_start']=report['test_start']
        metadata['test_end']=report['test_end']
    metadata['development_start']=report.get('tuning_start')
    metadata['development_end']=report.get('tuning_end')
    top = candidates.loc[candidates.top_pick.eq(1)].copy()
    within = candidates.loc[candidates.within_places.eq(1)].copy()
    metadata.update(rank_mode='top',top_index_runners=len(top),
        missing_odds_runners=int((~np.isfinite(top.odds_fractional)|top.odds_fractional.lt(0)).sum()),
        unverified_ew_runners=int((top.odds_fractional.ge(5)&top.settled_bets.eq(0)).sum()))
    rules_path=out/'tables/shortlist_rules.csv'
    if rules_path.exists():
        from shortlist_rules import evaluate_shortlist
        rules=pd.read_csv(rules_path)
        results=evaluate_shortlist(top,rules,report['test_start'])
        result_columns=[*rules.columns,*summary_record(top.iloc[:0]).keys()]
        pd.DataFrame(results,columns=result_columns).to_csv(out/'tables/shortlist_test_results.csv',index=False)
        metadata['shortlist_rules']=rules.to_dict('records')
        metadata['shortlist_results']=json.loads(pd.DataFrame(results).to_json(orient='records',double_precision=15))
    table, meta, top = analyse_settled(top,metadata)
    within_table, within_meta, _ = analyse_settled(within,dict(metadata,rank_mode='within_places',top_index_runners=len(within)))
    meta.update(candidate_runners=len(candidates),within_places_runners=len(within),
        within_places_totals=within_meta['totals'],
        yes_top_runners=int(candidates.yes_top_pick.sum()),
        yes_within_places_runners=int(candidates.yes_within_places.sum()),
        yes_top_tied_races_excluded=len(unresolved_top),
        yes_place_tied_races_excluded=len(unresolved_places))
    known = candidates.loc[np.isfinite(candidates.odds_fractional)&candidates.odds_fractional.ge(0)]
    meta['price_values'] = sorted(known.odds_fractional.unique().tolist())
    groups, detailed = [], []
    within_detailed = []
    for (race_type, handicap_type), all_cohort in candidates.groupby(['race_type','handicap_type'], sort=True):
        cohort = all_cohort.loc[all_cohort.top_pick.eq(1)]
        known = cohort.loc[np.isfinite(cohort.odds_fractional) & cohort.odds_fractional.ge(0)]
        known = known.assign(odds_band=np.floor(known.odds_fractional).astype(int))
        records = [summary_band(frame, band) for band,frame in known.groupby('odds_band',sort=True)]
        groups.append(dict(race_type=race_type, handicap_type=handicap_type, rows=records, totals=summary_record(cohort)))
        detailed.extend(dict(race_type=race_type, handicap_type=handicap_type, **row) for row in records)
        within_cohort = all_cohort.loc[all_cohort.within_places.eq(1)]
        known_within = within_cohort.loc[np.isfinite(within_cohort.odds_fractional)&within_cohort.odds_fractional.ge(0)].copy()
        known_within['odds_band'] = np.floor(known_within.odds_fractional).astype(int)
        within_detailed.extend(dict(race_type=race_type,handicap_type=handicap_type,**summary_band(frame,band))
            for band,frame in known_within.groupby('odds_band',sort=True))
    table.to_csv(out/'tables/success_by_odds.csv',index=False)
    pd.DataFrame(detailed, columns=['race_type','handicap_type',*table.columns]).to_csv(out/'tables/success_by_race_type.csv',index=False)
    top.to_csv(out/'tables/test_top_index.csv.gz',index=False,compression={'method':'gzip','mtime':0})
    within_table.to_csv(out/'tables/success_within_places_by_odds.csv',index=False)
    pd.DataFrame(within_detailed,columns=['race_type','handicap_type',*table.columns]).to_csv(out/'tables/success_within_places_by_race_type.csv',index=False)
    within.to_csv(out/'tables/test_rank_within_places.csv.gz',index=False,compression={'method':'gzip','mtime':0})
    candidates.loc[candidates.yes_top_pick.eq(1)].to_csv(out/'tables/test_top_yes.csv.gz',index=False,
        compression={'method':'gzip','mtime':0})
    candidates.loc[candidates.yes_within_places.eq(1)].to_csv(out/'tables/test_yes_rank_within_places.csv.gz',index=False,
        compression={'method':'gzip','mtime':0})
    candidates.to_csv(out/'tables/test_success_candidates.csv.gz',index=False,
        compression={'method':'gzip','mtime':0})
    # A joint lowest recorded price does not produce a favourite selection.
    priced = candidates.odds_fractional.where(candidates.odds_fractional.ge(0))
    lowest = priced.groupby(candidates.race_key).transform('min')
    favourite = priced.notna() & priced.eq(lowest)
    joint = favourite.groupby(candidates.race_key).transform('sum').gt(1)
    candidates['favourite_pick'] = (favourite & ~joint).astype(int)
    meta['joint_favourite_races_excluded'] = int(candidates.loc[favourite & joint,'race_key'].nunique())
    candidates.loc[candidates.favourite_pick.eq(1)].to_csv(out/'tables/test_favourite_pick.csv.gz',index=False,
        compression={'method':'gzip','mtime':0})
    group_lookup = {(group['race_type'],group['handicap_type']):i for i,group in enumerate(groups)}
    observations = candidates.assign(group_index=[group_lookup[(a,b)] for a,b in zip(candidates.race_type,candidates.handicap_type)])
    values = json.loads(observations[OBSERVATION_COLUMNS].to_json(orient='values',double_precision=15))
    candidate_path=out/'tables/candidate_summary.json'
    if candidate_path.exists():meta['candidates']=json.loads(candidate_path.read_text())
    payload = dict(rows=json.loads(table.to_json(orient='records')),meta=meta,groups=groups,
        observations=dict(columns=OBSERVATION_COLUMNS,values=values))
    (out/'tables/success_summary.json').write_text(json.dumps(payload,separators=(',',':'),allow_nan=False))
    return payload
