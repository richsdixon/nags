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
KEYS = ['race_key', 'Horse']
GROUPS = ['Bet_type', 'race_type', 'handicap_type']
BETS = ('Win', 'Each-way')


def screen(frame):
    """Pick at most one horse per bet type from the full active field."""
    active = frame.loc[~frame.reserve].copy()
    active = active.sort_values(['race_key', 'raw_prediction', 'Horse'], ascending=[True, False, True])
    group = active.groupby('race_key', sort=False)
    active['model_order'] = group.cumcount() + 1
    active['active_runners'] = group.Horse.transform('size')
    active['Index_gap'] = (group.Index.transform('first') - active.Index).round(2)
    active['Yes_above_median'] = active.Factors_in_favour - group.Factors_in_favour.transform('median')
    active['market_rank'] = group.odds_fractional.rank(method='min')
    leaders = active.loc[active.model_order.eq(1)].copy()
    seconds = active.loc[active.model_order.eq(2)].set_index('race_key')
    leaders['Index_lead'] = (leaders.Index - leaders.race_key.map(seconds.Index)).round(2)
    leaders['Yes_lead'] = leaders.Factors_in_favour - leaders.race_key.map(seconds.Factors_in_favour)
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
    possible = pd.concat([win, ew], ignore_index=True)
    baseline = possible.drop_duplicates(['race_key','Bet_type'])
    selected = possible.loc[possible.Screen].drop_duplicates(['race_key','Bet_type'])
    return baseline.copy(), selected.copy()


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
    if path.exists() and (out/'tables/candidate_diagnostics.csv').exists() and (out/'tables/candidate_test_bets.csv.gz').exists():
        saved = json.loads(path.read_text())
        if saved.get('signature') == signature:
            return saved
    dev_base, dev = screen(historical_frame(out,history,'tune',yes_dev,class_changes))
    dev_groups = {key:outcome_stats(group) for key,group in dev.groupby(GROUPS)}
    allowed = {key for key,stats in dev_groups.items()
               if stats['bets']>=MIN_BETS and stats['profit_pct']>=MIN_ROI}
    # Only the already fixed strategy is applied to the held-out outcomes.
    test_base, test = screen(historical_frame(out,history,'test',yes_test,class_changes))
    test_groups = {key:outcome_stats(group) for key,group in test.groupby(GROUPS)}
    groups = []
    for key in sorted(dev_groups.keys() | test_groups.keys()):
        groups.append(dict(zip(GROUPS,key), eligible=key in allowed,
                           development=dev_groups.get(key,outcome_stats(dev.iloc[:0])),
                           test=test_groups.get(key,outcome_stats(test.iloc[:0]))))
    test['development_eligible'] = pd.MultiIndex.from_frame(test[GROUPS]).isin(allowed)
    deployed = test.loc[test.development_eligible]
    test.to_csv(out/'tables/candidate_test_bets.csv.gz',index=False,compression={'method':'gzip','mtime':0})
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
    result = {'signature':signature, 'version':3, 'minimum_bets':MIN_BETS,'minimum_development_roi':MIN_ROI,
              'development_start':report['tuning_start'],'development_end':report['tuning_end'],
              'test_start':report['test_start'],'test_end':report['test_end'], 'groups':groups,
              'test_races':report['test']['races'], 'test_selected_races':int(deployed.race_key.nunique()),
              'distance_review':{'paired':len(pairs),'covered':len(covered),'positive_both':repeated},
              'diagnostics':[r for r in diagnostics if r['period']=='Test' and r['race_type']=='All race types'],
              'totals':{bet:outcome_stats(deployed.loc[deployed.Bet_type.eq(bet)]) for bet in BETS}}
    path.write_text(json.dumps(result,indent=2))
    return result


def write_review_candidates(out, today, raw_predictions, review):
    today = today.copy()
    today['raw_prediction'] = pd.Series(raw_predictions)
    classes = [classify_race(a,b) for a,b in zip(today['Race Type + Handicap'],today['Race Group'])]
    today[['race_type','handicap_type']] = pd.DataFrame(classes,index=today.index)
    today['place_fraction'] = [place_terms(a,b,c)[0] for a,b,c in zip(today.field_size,today.Places,today.handicap_type)]
    _, proposed = screen(today)
    groups = {(g['Bet_type'],g['race_type'],g['handicap_type']):g for g in review['groups'] if g['eligible']}
    proposed['support'] = [groups.get(tuple(row)) for row in proposed[GROUPS].to_numpy()]
    picks = proposed.loc[proposed.support.notna()].copy()
    picks['Candidate_band'] = np.where(picks.Bet_type.eq('Win'),'win','each_way')
    picks['Candidate_scope'] = picks.race_type+' / '+picks.handicap_type
    picks['Candidate_development_n'] = [g['development']['bets'] for g in picks.support]
    picks['Candidate_development_roi'] = [g['development']['profit_pct'] for g in picks.support]
    picks['Candidate_test_n'] = [g['test']['bets'] for g in picks.support]
    picks['Candidate_test_roi'] = [g['test']['profit_pct'] for g in picks.support]
    picks['Candidate_test_profitable_pct'] = [g['test']['profitable_pct'] for g in picks.support]
    picks = picks.sort_values(['Candidate_band','Index','Factors_in_favour','Course','Time','Horse'],
                              ascending=[False,False,False,True,True,True])
    picks['Candidate_rank'] = picks.groupby('Candidate_band').cumcount()+1
    picks['Is_candidate'] = True
    columns = ['Candidate_band','Candidate_scope','Candidate_rank','Candidate_development_n','Candidate_development_roi',
               'Candidate_test_n','Candidate_test_roi','Candidate_test_profitable_pct','Index_lead','Index_gap','Is_candidate']
    picks.drop(columns=['support','raw_prediction']).to_csv(out/'tables/candidates.csv',index=False)
    today = today.drop(columns=['raw_prediction','race_type','handicap_type','place_fraction']).merge(
        picks[KEYS+columns],how='left',on=KEYS,validate='one_to_one')
    today['Is_candidate'] = today.Is_candidate.eq(True)
    summary = {**review,'count':len(picks),'card_races':int(today.race_key.nunique()),
               'card_selected_races':int(picks.race_key.nunique()),
               'thresholds_use_test':False,'qualification_uses_test':False}
    (out/'tables/candidate_summary.json').write_text(json.dumps(summary,indent=2))
    return today, summary
