"""Discover pre-test Index/Yes rules; confirm once, without trying test-period runners-up."""
from __future__ import annotations
import hashlib
import inspect
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm
import success_report

INDEX_CUTS=tuple(range(50,91,2))
YES_CUTS=tuple(range(5,15))
TIERS=('orange','red')
COLOURS={'orange':'#a34c00','red':'#a12432'}


def period_stats(frame, search_trials=1):
    """One £1-stake candidate per race; no unpriced/unsettled bets enter returns."""
    frame=frame.loc[frame.settled_bets.eq(1)&frame.strategy_stake.gt(0)].copy()
    profit=frame.strategy_profit.to_numpy(dtype=float)
    count=len(frame);stake=float(frame.strategy_stake.sum())
    roi=100*float(profit.sum())/stake if stake else None
    se=100*float(profit.std(ddof=1))/np.sqrt(count) if count>1 else None
    z=float(norm.isf(.05/max(1,search_trials)))
    halves=pd.to_datetime(frame.RaceDate).dt.month.ge(7)
    half_stats=[]
    for half in [False,True]:
        part=frame.loc[halves.eq(half)];amount=float(part.strategy_stake.sum())
        half_stats.append({'n':len(part),'roi':100*float(part.strategy_profit.sum())/amount if amount else None})
    return dict(n=count,stake=stake,returned=float(frame.strategy_return.sum()),roi=roi,
        lower95=roi-1.96*se if se is not None else None,
        search_lower=roi-z*se if se is not None else None,
        search_trials=search_trials,half1=half_stats[0],half2=half_stats[1],
        profit_without_best=float(profit.sum()-profit.max()) if count else None)


def passes(stats, tier):
    if stats['roi'] is None:return False
    if tier=='orange':
        return (stats['n']>=100 and stats['roi']>0
            and all(h['n']>=30 and h['roi'] is not None and h['roi']>0 for h in [stats['half1'],stats['half2']]))
    if tier=='red':
        return (stats['n']>=200 and stats['roi']>=10 and stats['search_lower'] is not None
            and stats['search_lower']>0 and stats['profit_without_best']>0
            and all(h['n']>=60 and h['roi'] is not None and h['roi']>=5 for h in [stats['half1'],stats['half2']]))
    raise ValueError('Unknown colour tier')


def learn_candidates(development):
    """Select at most one rule per tier/group, using only earlier development data."""
    groups=list(development.groupby(['race_type','handicap_type'],sort=True))
    groups=[(key,g) for key,g in groups if len(g)>=100 and key[1] in {'Handicap','Non-Handicap'}]
    trials=max(1,len(groups)*len(INDEX_CUTS)*len(YES_CUTS))
    candidates=[]
    for (race_type,handicap_type),frame in groups:
        best={}
        for index_min in INDEX_CUTS:
            for yes_min in YES_CUTS:
                cohort=frame.loc[frame.Index.ge(index_min)&frame.Factors_in_favour.ge(yes_min)]
                if len(cohort)<100:continue
                stats=period_stats(cohort,trials)
                for tier in TIERS:
                    if not passes(stats,tier):continue
                    score=(stats['lower95'],stats['n'],index_min,yes_min)
                    if tier not in best or score>best[tier][0]:
                        best[tier]=(score,dict(tier=tier,race_type=race_type,handicap_type=handicap_type,
                            index_min=index_min,yes_min=yes_min,development=stats))
        candidates.extend(best[tier][1] for tier in TIERS if tier in best)
    return candidates,trials


def confirm_candidates(candidates, test):
    """Pass/fail only: test returns never replace a failed rule with a different cutoff."""
    results=[]
    for candidate in candidates:
        row=dict(candidate)
        cohort=test.loc[test.race_type.eq(row['race_type'])&test.handicap_type.eq(row['handicap_type'])
            &test.Index.ge(row['index_min'])&test.Factors_in_favour.ge(row['yes_min'])]
        # Family-wise adjustment covers all frozen tests, including unsuccessful ones.
        row['confirmation']=period_stats(cohort,max(1,len(candidates)))
        row['active']=bool(passes(row['confirmation'],row['tier']))
        row['status']='Qualified' if row['active'] else 'Failed confirmation; no colour'
        results.append(row)
    return results


def _top_with_yes(out,history,phase,counts,start,end):
    pred=pd.read_csv(Path(out)/('tables/'+phase+'_predictions.csv.gz'))
    dates=pd.to_datetime(pred.RaceDate)
    if not dates.between(pd.Timestamp(start),pd.Timestamp(end)).all():
        raise ValueError('Colour-rule predictions outside their designated period')
    top,_=success_report.settle_selections(pred,history)
    top=top.merge(counts[['race_key','Horse','Factors_in_favour']],on=['race_key','Horse'],how='left',validate='one_to_one')
    if top.Factors_in_favour.isna().any():raise ValueError('Missing Yes counts for colour-rule evaluation')
    return top


def write_profit_flags(out,history,report,development_yes,test_yes):
    out=Path(out);path=out/'tables/horse_colour_rules.json'
    if pd.Timestamp(report['tuning_end'])>=pd.Timestamp(report['test_start']):
        raise ValueError('Colour-rule development must precede confirmation')
    digest=hashlib.sha256(Path(__file__).read_bytes()+inspect.getsource(success_report).encode())
    manifest=out/'run_manifest.json'
    history_signature=json.loads(manifest.read_text()).get('history_sha256') if manifest.exists() else None
    if history_signature:
        digest.update(history_signature.encode())
    else:
        digest.update(pd.util.hash_pandas_object(history,index=False).to_numpy().tobytes())
    for phase,counts in [('tune',development_yes),('test',test_yes)]:
        digest.update((out/('tables/'+phase+'_predictions.csv.gz')).read_bytes())
        digest.update(pd.util.hash_pandas_object(counts[['race_key','Horse','Factors_in_favour']],index=False).to_numpy().tobytes())
    digest.update(json.dumps({key:report[key] for key in ['tuning_start','tuning_end','test_start','test_end']},sort_keys=True).encode())
    signature=digest.hexdigest()
    if path.exists() and (out/'tables/horse_colour_rules.csv').exists():
        saved=json.loads(path.read_text())
        if saved.get('signature')==signature:return saved
    dev=_top_with_yes(out,history,'tune',development_yes,report['tuning_start'],report['tuning_end'])
    candidates,trials=learn_candidates(dev)
    test=_top_with_yes(out,history,'test',test_yes,report['test_start'],report['test_end'])
    rules=confirm_candidates(candidates,test)
    payload=dict(signature=signature,version=1,colours=COLOURS,
        development_start=report['tuning_start'],development_end=report['tuning_end'],
        confirmation_start=report['test_start'],confirmation_end=report['test_end'],
        grid=dict(index=list(INDEX_CUTS),yes=list(YES_CUTS)),search_trials=trials,
        selection='One highest raw-prediction horse per complete race; exact ties by horse name',
        staking='GBP 1 win below 5/1; GBP 0.50 win plus GBP 0.50 place at 5/1+',
        selection_rule='One candidate per tier/group: greatest development lower95, then sample size, Index and Yes cutoff; no test-period runners-up',
        orange_rule='At least 100 settled bets; 30 per half-year; positive ROI overall and in both halves, in development and confirmation',
        red_rule='At least 200 bets; 60 per half-year; ROI >=10% overall, >=5% each half; positive multiplicity-adjusted approximate lower bound; profitable after removing largest win; in both periods',
        qualification_uses_test=True,rules=rules,
        interpretation='2025 (or the selected test year) is a pass/fail deployment check, not another independent evaluation of the qualified subset. Future returns must confirm the flags. Bounds are normal approximations, not guarantees; threshold searching remains exploratory.')
    path.write_text(json.dumps(payload,indent=2,allow_nan=False))
    rows=[dict(tier=r['tier'],race_type=r['race_type'],handicap_type=r['handicap_type'],index_min=r['index_min'],yes_min=r['yes_min'],
        development_n=r['development']['n'],development_roi=r['development']['roi'],
        confirmation_n=r['confirmation']['n'],confirmation_roi=r['confirmation']['roi'],active=r['active'],status=r['status']) for r in rules]
    pd.DataFrame(rows,columns=['tier','race_type','handicap_type','index_min','yes_min','development_n','development_roi','confirmation_n','confirmation_roi','active','status']).to_csv(out/'tables/horse_colour_rules.csv',index=False)
    return payload


def mark_top_picks(today,raw_predictions):
    result=today.copy();result['Is_top_pick']=False
    ranked=result.assign(_raw=np.asarray(raw_predictions))
    ranked=ranked.loc[~ranked.reserve].sort_values(['race_key','_raw','Horse'],ascending=[True,False,True],kind='stable')
    result.loc[ranked.drop_duplicates('race_key').index,'Is_top_pick']=True
    return result


def apply_profit_flags(today,report):
    result=today.copy();result['Profit_flag']='';result['Profit_rule']=''
    active=[r for r in report['rules'] if r['active']]
    for i,row in result.iterrows():
        if row.reserve or not row.Is_top_pick or not np.isfinite(row.odds_fractional) or row.odds_fractional<0:continue
        group=success_report.classify_race(row['Race Type + Handicap'],row['Race Group'])
        matches=[r for r in active if (r['race_type'],r['handicap_type'])==group
            and row.Index>=r['index_min'] and row.Factors_in_favour>=r['yes_min']]
        if not matches:continue
        chosen=max(matches,key=lambda r:r['tier']=='red')
        result.loc[i,'Profit_flag']=chosen['tier']
        result.loc[i,'Profit_rule']=f"{chosen['race_type']} {chosen['handicap_type']}: Index >= {chosen['index_min']}, Yes >= {chosen['yes_min']}"
    return result
