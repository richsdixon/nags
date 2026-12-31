"""Fixed win and each-way screens, with a separate rolling profitability audit."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from success_report import classify_race, place_terms, settle_selections

MIN_BETS = 60
MIN_ROI = -15.0
MIN_WIN_LEAD = 3.0
MAX_EW_GAP = 12.0
STANDOUT_INDEX = 10.0
STANDOUT_YES = 3
MIN_PLACE_LEAD = 3.0
KEYS = ['race_key', 'Horse']
GROUPS = ['Bet_type', 'race_type', 'handicap_type']
BETS = ('Win', 'Each-way')


def signal_rows(frame):
    """Pick at most one horse per bet type from the full active field."""
    active = frame.loc[~frame.reserve].copy()
    active = active.sort_values(['race_key', 'raw_prediction', 'Horse'], ascending=[True, False, True])
    group = active.groupby('race_key', sort=False)
    active['model_order'] = group.cumcount() + 1
    active['active_runners'] = group.Horse.transform('size')
    active['Index_gap'] = (group.Index.transform('first') - active.Index).round(2)
    active['Yes_above_median'] = active.Factors_in_favour - group.Factors_in_favour.transform('median')
    active['market_rank'] = group.odds_fractional.rank(method='min')
    outside = active.loc[active.model_order.gt(active.Places)].groupby('race_key')
    active['Place_index_lead'] = (active.Index - active.race_key.map(outside.Index.max())).round(2)
    active['Place_yes_lead'] = active.Factors_in_favour - active.race_key.map(outside.Factors_in_favour.max())
    leaders = active.loc[active.model_order.eq(1)].copy()
    seconds = active.loc[active.model_order.eq(2)].set_index('race_key')
    leaders['Index_lead'] = (leaders.Index - leaders.race_key.map(seconds.Index)).round(2)
    leaders['Yes_lead'] = leaders.Factors_in_favour - leaders.race_key.map(seconds.Factors_in_favour)
    best_other_yes = active.loc[active.model_order.gt(1)].groupby('race_key').Factors_in_favour.max()
    leaders['Win_yes_lead'] = leaders.Factors_in_favour - leaders.race_key.map(best_other_yes)
    win = leaders.loc[leaders.odds_fractional.gt(0)&leaders.odds_fractional.lt(5)].copy()
    win['Bet_type'] = 'Win'
    win['Screen'] = win.Index_lead.ge(MIN_WIN_LEAD) & win.Yes_lead.ge(0)
    price = active.odds_fractional.ge(5) & np.isfinite(active.odds_fractional)
    terms = active.active_runners.ge(5)&active.Places.ge(2)&active.place_fraction.isin([.2,.25])
    ew = active.loc[price & terms & active.model_order.le(active.Places)].copy()
    ew['Bet_type'] = 'Each-way'
    ew['Screen'] = ew.Index_gap.le(MAX_EW_GAP) & ew.Yes_above_median.gt(0)
    # Baseline picks the strongest Index among priced runners within places.
    # The screen may choose a different runner when that runner fails the Yes check.
    win['Signal_index'] = win.Index_lead
    win['Signal_yes'] = win.Win_yes_lead
    ew['Signal_index'] = ew.Place_index_lead
    ew['Signal_yes'] = ew.Place_yes_lead
    return pd.concat([win, ew], ignore_index=True)


def screen_sets(frame):
    possible = signal_rows(frame)
    keys = ['race_key','Bet_type']
    baseline = possible.drop_duplicates(keys).copy()
    selected = possible.loc[possible.Screen].copy()
    a = selected.Signal_index.ge(STANDOUT_INDEX)
    b = selected.Signal_yes.ge(STANDOUT_YES)
    clear = selected.Signal_index.ge(MIN_PLACE_LEAD)
    selected['Signal'] = np.select([a&b,a,b&clear], ['Both leads','Index lead','Yes lead'], default='Ordinary')
    ordinary = selected.drop_duplicates(keys).copy()
    standouts = selected.loc[selected.Signal.ne('Ordinary')].copy()
    standouts['Signal_order'] = np.where(standouts.Signal.eq('Both leads'),0,1)
    standouts = standouts.sort_values(['Signal_order','raw_prediction','Horse'],ascending=[True,False,True]).drop_duplicates(keys)
    return baseline, ordinary, standouts


def screen(frame):
    baseline, ordinary, _ = screen_sets(frame)
    return baseline, ordinary


def combine_routes(ordinary, standouts, base_groups, standout_groups):
    """Use the supported standout route first, then the regular route within each race."""
    ordinary = ordinary.copy()
    standouts = standouts.copy()
    ordinary['Candidate_route'] = 'Regular'
    standouts['Candidate_route'] = 'Standout'
    ordinary['support'] = [base_groups.get(tuple(row)) for row in ordinary[GROUPS].to_numpy()]
    standouts['support'] = [standout_groups.get(tuple(row)) for row in standouts[GROUPS].to_numpy()]
    keys = ['race_key','Bet_type']
    accepted = pd.concat([standouts.loc[standouts.support.notna()],ordinary.loc[ordinary.support.notna()]]).drop_duplicates(keys)
    watch = standouts.loc[standouts.support.isna() & ~pd.MultiIndex.from_frame(standouts[KEYS]).isin(pd.MultiIndex.from_frame(accepted[KEYS]))].copy()
    return accepted, watch


def outcome_stats(frame):
    stake = float(len(frame))
    returned = float(frame.strategy_return.sum())
    return {'bets': int(stake), 'wins': int(frame.win.sum()), 'places': int(frame.placed.sum()),
            'stake': stake, 'returned': round(returned, 4),
            'profit_pct': round(100*(returned-stake)/stake, 4) if stake else None,
            'profitable_pct': round(100*frame.strategy_return.gt(1+1e-9).mean(), 4) if stake else None}


def historical_frame(out, history, phase, yes, class_changes):
    predictions = pd.read_csv(out/'tables'/f'{phase}_predictions.csv.gz')
    data, _ = settle_selections(predictions, history, 'all')
    data = data.merge(yes[KEYS+['Factors_in_favour']], on=KEYS, validate='one_to_one')
    if len(data) != len(predictions):
        raise ValueError('Missing held-out Yes counts')
    data = data.merge(class_changes, on=KEYS, validate='one_to_one', how='left')
    data['reserve'] = False
    data['raw_prediction'] = data.predicted_prb
    data['DistGroup'] = data.segment.str.rsplit(' / ', n=1).str[-1]
    return data


def split_diagnostics(baseline, selected, phase):
    rows = []
    for sample, data in [('Baseline', baseline), ('Screen', selected)]:
        if data.empty:
            continue
        overall = data.assign(race_type='All race types',handicap_type='All')
        data = pd.concat([data,overall],ignore_index=True)
        data['Price_band'] = np.select([data.odds_fractional.lt(5),data.odds_fractional.le(12)],
                                     ['Below 5/1','5/1 to 12/1'],default='Above 12/1')
        data['Class_move'] = np.select([data.Class_change.ge(.5),data.Class_change.le(-.5),data.Class_change.notna()],
                                     ['Down in class','Up in class','Similar class'],default='Unclassified or no prior class')
        data['Crowding'] = np.select([data.Index_lead.ge(MIN_WIN_LEAD),data.Index_lead.ge(0)],
                                    ['Clear Index lead','Close Index lead'],default='Each-way route')
        data['Yes_vs_second'] = np.select([data.Yes_lead.gt(0),data.Yes_lead.eq(0),data.Yes_lead.lt(0)],
                                         ['More Yes','Equal Yes','Fewer Yes'], default='Not applicable')
        data['Model_role'] = np.where(data.model_order.eq(1),'Index leader','Behind Index leader')
        data['Market_role'] = np.where(data.market_rank.eq(1),'Market favourite','Behind market favourite')
        dimensions = [[], ['DistGroup'], ['Class_move'], ['Price_band'], ['Crowding'], ['Crowding','Yes_vs_second'], ['Model_role'],
                      ['Places','Model_role'], ['Places','Model_role','Price_band'], ['Places','Market_role','Price_band']]
        for extra in dimensions:
            for keys, group in data.groupby(GROUPS+extra, dropna=False):
                names = dict(zip(GROUPS+extra,keys))
                label = ' / '.join(f'{name}={names[name]}' for name in extra) or 'All in group'
                rows.append({'period': phase, 'sample': sample, **{name:names[name] for name in GROUPS},
                             'breakdown':label, **outcome_stats(group), 'small_sample':len(group)<MIN_BETS})
    return rows


def build_review(out, history, report, yes_dev, yes_test, class_changes, history_sha):
    path = out/'tables/candidate_review.json'
    digest = hashlib.sha256(Path(__file__).read_bytes()+Path(__file__).with_name('success_report.py').read_bytes()+history_sha.encode())
    for phase, yes in [('tune',yes_dev),('test',yes_test)]:
        digest.update((out/'tables'/f'{phase}_predictions.csv.gz').read_bytes())
        digest.update(pd.util.hash_pandas_object(yes[KEYS+['Factors_in_favour']],index=False).to_numpy().tobytes())
    digest.update(pd.util.hash_pandas_object(class_changes,index=False).to_numpy().tobytes())
    signature = digest.hexdigest()
    if path.exists() and (out/'tables/candidate_diagnostics.csv').exists() and (out/'tables/candidate_test_bets.csv.gz').exists() and all((out/'tables'/f).exists() for f in ['standout_backtest.csv.gz','standout_diagnostics.csv']):
        saved = json.loads(path.read_text())
        if saved.get('signature') == signature:
            return saved
    dev_base, dev, dev_standout = screen_sets(historical_frame(out,history,'tune',yes_dev,class_changes))
    test_base, test, test_standout = screen_sets(historical_frame(out,history,'test',yes_test,class_changes))

    def evidence(development, heldout):
        early = {key:outcome_stats(group) for key,group in development.groupby(GROUPS)}
        late = {key:outcome_stats(group) for key,group in heldout.groupby(GROUPS)}
        empty = outcome_stats(heldout.iloc[:0])
        return [dict(zip(GROUPS,key), eligible=key in early and early[key]['bets']>=MIN_BETS
                     and early[key]['profit_pct']>=MIN_ROI,
                     development=early.get(key,empty), test=late.get(key,empty))
                for key in sorted(early.keys() | late.keys())]

    groups = evidence(dev,test)
    standout_groups = evidence(dev_standout,test_standout)
    deployed, _ = combine_routes(test,test_standout,eligible_groups(groups),eligible_groups(standout_groups))
    deployed = deployed.drop(columns='support').assign(development_eligible=True)
    deployed.to_csv(out/'tables/candidate_test_bets.csv.gz',index=False,compression={'method':'gzip','mtime':0})
    standout_audit = pd.concat([dev_standout.assign(period='Development'),test_standout.assign(period='Test')])
    standout_audit.to_csv(out/'tables/standout_backtest.csv.gz',index=False,compression={'method':'gzip','mtime':0})
    comparisons = []
    for period, regular, standout in [('Development',dev,dev_standout),('Test',test,test_standout)]:
        for label, cohort in [('Regular baseline',regular),('Ordinary signal',regular.loc[regular.Signal.eq('Ordinary')]),('All standouts',standout),
                              *list(standout.groupby('Signal'))]:
            for key, group in cohort.groupby(GROUPS):
                comparisons.append(dict(zip(GROUPS,key),period=period,signal=label,**outcome_stats(group)))
    pd.DataFrame(comparisons).to_csv(out/'tables/standout_diagnostics.csv',index=False)
    diagnostics = split_diagnostics(dev_base,dev,'Development') + split_diagnostics(test_base,test,'Test')
    pd.DataFrame(diagnostics).to_csv(out/'tables/candidate_diagnostics.csv',index=False)
    by_distance = {(r['period'], *(r[k] for k in GROUPS), r['breakdown']):r for r in diagnostics
                   if r['race_type']!='All race types' and r['sample']=='Screen' and r['breakdown'].startswith('DistGroup=')}
    pairs = [(r, by_distance[('Test',*key[1:])]) for key,r in by_distance.items()
             if key[0]=='Development' and ('Test',*key[1:]) in by_distance]
    covered = [(a,b) for a,b in pairs if min(a['bets'],b['bets'])>=MIN_BETS]
    repeated = [{'bet':a['Bet_type'],'race_type':a['race_type'],'handicap':a['handicap_type'],
                 'distance':a['breakdown'].split('=',1)[1], 'development_bets':a['bets'],
                 'development_profit':a['profit_pct'], 'test_bets':b['bets'], 'test_profit':b['profit_pct']}
                for a,b in covered if a['profit_pct']>0 and b['profit_pct']>0]
    result = {'signature':signature, 'version':4,'standout_groups':standout_groups, 'minimum_bets':MIN_BETS,'minimum_development_roi':MIN_ROI,
              'development_start':report['tuning_start'],'development_end':report['tuning_end'],
              'test_start':report['test_start'],'test_end':report['test_end'], 'groups':groups,
              'test_races':report['test']['races'], 'test_selected_races':int(deployed.race_key.nunique()),
              'distance_review':{'paired':len(pairs),'covered':len(covered),'positive_both':repeated},
              'diagnostics':[r for r in diagnostics if r['period']=='Test' and r['race_type']=='All race types'],
              'totals':{bet:outcome_stats(deployed.loc[deployed.Bet_type.eq(bet)]) for bet in BETS}}
    path.write_text(json.dumps(result,indent=2))
    return result


def eligible_groups(groups):
    return {tuple(g[key] for key in GROUPS):g for g in groups if g['eligible']}


def write_review_candidates(out, today, raw_predictions, review, place_fractions=None):
    today = today.copy()
    today['raw_prediction'] = pd.Series(raw_predictions)
    classes = [classify_race(a,b) for a,b in zip(today['Race Type + Handicap'],today['Race Group'])]
    today[['race_type','handicap_type']] = pd.DataFrame(classes,index=today.index)
    today['place_fraction'] = [place_terms(a,b,c)[0] for a,b,c in zip(today.field_size,today.Places,today.handicap_type)]
    if place_fractions:
        offered=today.race_key.map(place_fractions)
        today.loc[offered.notna(),'place_fraction']=offered.loc[offered.notna()]
    _, ordinary, standouts = screen_sets(today)
    picks, watch = combine_routes(ordinary,standouts,eligible_groups(review['groups']),eligible_groups(review['standout_groups']))
    all_evidence = {tuple(g[key] for key in GROUPS):g for g in review['standout_groups']}
    watch['support'] = [all_evidence.get(tuple(row)) for row in watch[GROUPS].to_numpy()]
    watch['Test_bets'] = [g['test']['bets'] if g else 0 for g in watch.support]
    watch['Test_profit_pct'] = [g['test']['profit_pct'] if g else None for g in watch.support]
    watch_columns = KEYS+['RaceID','Course','Time','Bet_type','Race Group','Index','Factors_in_favour','odds_fractional',
                           'model_order','Places','Signal','Signal_index','Signal_yes','Test_bets','Test_profit_pct']
    watch = watch.sort_values(['Signal_order','Signal_index','Signal_yes'],ascending=[True,False,False])
    watch[watch_columns].to_csv(out/'tables/standouts_to_review.csv',index=False)
    picks['Candidate_band'] = np.where(picks.Bet_type.eq('Win'),'win','each_way')
    picks['Candidate_scope'] = picks.race_type+' / '+picks.handicap_type
    picks['Candidate_development_n'] = [g['development']['bets'] for g in picks.support]
    picks['Candidate_development_roi'] = [g['development']['profit_pct'] for g in picks.support]
    picks['Candidate_test_n'] = [g['test']['bets'] for g in picks.support]
    picks['Candidate_test_roi'] = [g['test']['profit_pct'] for g in picks.support]
    picks['Candidate_test_profitable_pct'] = [g['test']['profitable_pct'] for g in picks.support]
    picks = picks.sort_values(['Candidate_band','Candidate_route','Index','Factors_in_favour','Course','Time','Horse'],
                              ascending=[False,False,False,False,True,True,True])
    picks['Candidate_rank'] = picks.groupby('Candidate_band').cumcount()+1
    picks['Is_candidate'] = True
    columns = ['Candidate_band','Candidate_scope','Candidate_rank','Candidate_development_n','Candidate_development_roi',
               'Candidate_test_n','Candidate_test_roi','Candidate_test_profitable_pct','Index_lead','Index_gap','Candidate_route','Signal','Signal_index','Signal_yes','Is_candidate']
    picks.drop(columns=['support','raw_prediction']).to_csv(out/'tables/candidates.csv',index=False)
    today = today.drop(columns=['raw_prediction','race_type','handicap_type','place_fraction']).merge(
        picks[KEYS+columns],how='left',on=KEYS,validate='one_to_one')
    today['Is_candidate'] = today.Is_candidate.eq(True)
    today['Is_standout_review'] = pd.MultiIndex.from_frame(today[KEYS]).isin(pd.MultiIndex.from_frame(watch[KEYS]))
    summary = {**review,'standouts_to_review':json.loads(watch[watch_columns].to_json(orient='records')),'count':len(picks),'card_races':int(today.race_key.nunique()),
               'card_selected_races':int(picks.race_key.nunique()),
               'thresholds_use_test':False,'qualification_uses_test':False}
    (out/'tables/candidate_summary.json').write_text(json.dumps(summary,indent=2))
    return today, summary
