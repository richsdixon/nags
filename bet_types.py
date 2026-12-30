"""Frozen price-band strategy discovery and separate calendar-year qualification."""
from __future__ import annotations
import hashlib
import inspect
import json
from pathlib import Path

import numpy as np
import pandas as pd
import success_report

BANDS=(
    {'key':'win','heading':'a) Straight win · below 5/1','stake':'£1 win','min_bets':200,'min_half':60},
    {'key':'mid_ew','heading':'b) Each-way mid-range · 5/1–12/1','stake':'50p win + 50p place (£1 total)','min_bets':100,'min_half':30},
    {'key':'long_ew','heading':'c) Each-way long range · above 12/1','stake':'50p win + 50p place (£1 total)','min_bets':100,'min_half':30},
)
INDEX_CUTS=(0,*range(50,91,2))
YES_CUTS=(0,*range(6,17))
BOOTSTRAP_DRAWS=5000


def odds_band(value):
    try:value=float(value)
    except (TypeError,ValueError):return ''
    if not np.isfinite(value) or value<=0:return ''
    return 'win' if value<5 else 'mid_ew' if value<=12 else 'long_ew'


def eligible_history(frame,band):
    take=frame.odds_fractional.map(odds_band).eq(band)&frame.settled_bets.eq(1)&frame.strategy_stake.gt(0)
    if band!='win':
        take &= frame.Run.ge(5)&frame.Places.notna()&frame.paid_places.ge(2)&frame.place_fraction.isin([.2,.25])
    return frame.loc[take].copy()


def qualifies(stats,band):
    minimum=next(b for b in BANDS if b['key']==band)
    return (stats['n']>=minimum['min_bets'] and stats['roi'] is not None and stats['roi']>1e-9
        and all(h['n']>=minimum['min_half'] and h['roi'] is not None and h['roi']>1e-9 for h in stats['halves'])
        and stats['positive_quarters']>=3 and stats['profit_without_best'] is not None and stats['profit_without_best']>1e-9)


def summary(frame,tests=1,bootstrap=False):
    """Cash amounts use actual quotes; half/quarter/month order follows race dates."""
    n=len(frame);stake=float(frame.strategy_stake.sum());profit=frame.strategy_profit.to_numpy(dtype=float)
    dates=pd.to_datetime(frame.RaceDate);quarters=(dates.dt.month.to_numpy()-1)//3
    half=[];quarter=[]
    for k in range(4):
        part=frame.loc[quarters==k];amount=float(part.strategy_stake.sum())
        quarter.append(dict(n=len(part),roi=100*float(part.strategy_profit.sum())/amount if amount else None))
    for is_second in [False,True]:
        part=frame.loc[(quarters>=2)==is_second];amount=float(part.strategy_stake.sum())
        half.append(dict(n=len(part),roi=100*float(part.strategy_profit.sum())/amount if amount else None))
    roi=100*float(profit.sum())/stake if stake else None
    se=100*float(profit.std(ddof=1))/np.sqrt(n) if n>1 else None
    # A single candidate per race; exact ties and dead heats were settled upstream.
    sorted_frame=frame.sort_values([c for c in ['RaceDate','Time','race_key'] if c in frame],kind='stable');losses=sorted_frame.strategy_profit.le(0).to_numpy()
    streak=longest=0
    for loss in losses:
        streak=streak+1 if loss else 0;longest=max(longest,streak)
    result=dict(n=n,stake=stake,returned=float(frame.strategy_return.sum()),profit=float(profit.sum()),roi=roi,
        wins=int(frame.win.sum()),placed=int(frame.placed.sum()),
        win_pct=100*float(frame.win.sum())/n if n else None,
        place_pct=100*float(frame.placed.sum())/n if n else None,
        win_stake=float(frame.win_stake.sum()),win_return=float(frame.win_return.sum()),
        place_stake=float(frame.place_stake.sum()),place_return=float(frame.place_return.sum()),
        halves=half,quarters=quarter,positive_quarters=sum(q['roi'] is not None and q['roi']>1e-9 for q in quarter),
        profit_without_best=float(profit.sum()-profit.max()) if n else None,
        ranking_lower=roi-1.96*se if se is not None else None,longest_nonprofit_run=longest,
        roi_low=None,roi_high=None,adjusted_lower=None)
    if bootstrap and n:
        if dates.dt.year.nunique()!=1:raise ValueError('ROI block bootstrap requires one calendar year')
        # Resample twelve calendar-month blocks, including zero-selection months.
        months=frame.assign(month=dates.dt.month.to_numpy()).groupby('month')[['strategy_profit','strategy_stake']].sum().reindex(range(1,13),fill_value=0)
        draws=np.random.default_rng(417).integers(0,12,size=(BOOTSTRAP_DRAWS,12))
        numerator=months.strategy_profit.to_numpy()[draws].sum(axis=1)
        denominator=months.strategy_stake.to_numpy()[draws].sum(axis=1)
        values=100*numerator[denominator>0]/denominator[denominator>0]
        if len(values):
            result.update(roi_low=float(np.quantile(values,.025)),roi_high=float(np.quantile(values,.975)),
                adjusted_lower=float(np.quantile(values,.05/max(1,tests))))
    return result


def learn_rules(development):
    """Choose at most one rule per band/scope, using development outcomes only."""
    rules=[]
    for band in BANDS:
        pool=eligible_history(development,band['key'])
        cohorts=[(typ,hand,g) for (typ,hand),g in pool.groupby(['race_type','handicap_type'],sort=True)]
        for typ,hand,frame in cohorts:
            if len(frame)<band['min_bets']:continue
            ix=frame.Index.to_numpy();yes=frame.Factors_in_favour.to_numpy();p=frame.strategy_profit.to_numpy()
            q=(pd.to_datetime(frame.RaceDate).dt.month.to_numpy()-1)//3
            best=None
            for cut in INDEX_CUTS:
                for count in YES_CUTS:
                    take=(ix>=cut)&(yes>=count);n=int(take.sum())
                    if n<band['min_bets']:continue
                    values=p[take];qq=q[take];halves=[values[qq<2],values[qq>=2]]
                    if min(map(len,halves))<band['min_half'] or min(float(x.sum()) for x in halves)<=1e-9:continue
                    if values.sum()-values.max()<=1e-9 or sum(values[qq==k].sum()>1e-9 for k in range(4))<3:continue
                    lower=100*(values.mean()-1.96*values.std(ddof=1)/np.sqrt(n))
                    score=(float(lower),n,cut,count)
                    if best is None or score>best[0]:best=(score,cut,count,take)
            if best:
                _,cut,count,take=best
                rules.append(dict(id=f"{band['key']}|{typ}|{hand}|{cut}|{count}",band=band['key'],
                    race_type=typ,handicap_type=hand,index_min=cut,yes_min=count,
                    development=summary(frame.loc[take],bootstrap=True)))
    return rules


def rule_subset(pool,rule):
    take=pool.Index.ge(rule['index_min'])&pool.Factors_in_favour.ge(rule['yes_min'])
    if rule['race_type']=='All race types':raise ValueError('Pooled strategy rules are not allowed')
    take &= pool.race_type.eq(rule['race_type'])&pool.handicap_type.eq(rule['handicap_type'])
    return pool.loc[take]


def confirm_rules(rules,confirmation):
    """Only accept/reject frozen rules; no runner-up is fitted to confirmation returns."""
    output=[]
    for original in rules:
        rule=dict(original);pool=eligible_history(confirmation,rule['band'])
        stats=summary(rule_subset(pool,rule),tests=max(1,len(rules)),bootstrap=True)
        rule['confirmation']=stats;rule['active']=bool(qualifies(stats,rule['band']))
        rule['stronger']=bool(rule['active'] and stats['adjusted_lower'] is not None and stats['adjusted_lower']>0)
        rule['status']='Stronger support' if rule['stronger'] else 'Supported' if rule['active'] else 'Failed confirmation'
        output.append(rule)
    return output


def _load_top(out,history,phase,yes,start,end):
    predictions=pd.read_csv(Path(out)/('tables/'+phase+'_predictions.csv.gz'))
    if not pd.to_datetime(predictions.RaceDate).between(pd.Timestamp(start),pd.Timestamp(end)).all():
        raise ValueError('Bet-type predictions outside designated period')
    top,_=success_report.settle_selections(predictions,history)
    top=top.merge(yes[['race_key','Horse','Factors_in_favour']],on=['race_key','Horse'],how='left',validate='one_to_one')
    if top.Factors_in_favour.isna().any():raise ValueError('Missing historical Yes counts')
    return top


def build_policy(out,history,report,development_yes,test_yes,history_sha):
    out=Path(out);path=out/'tables/bet_type_policy.json'
    if pd.Timestamp(report['tuning_end'])>=pd.Timestamp(report['test_start']):raise ValueError('Development must precede confirmation')
    digest=hashlib.sha256(Path(__file__).read_bytes()+inspect.getsource(success_report).encode()+history_sha.encode())
    for phase,yes in [('tune',development_yes),('test',test_yes)]:
        digest.update((out/('tables/'+phase+'_predictions.csv.gz')).read_bytes())
        digest.update(pd.util.hash_pandas_object(yes[['race_key','Horse','Factors_in_favour']],index=False).to_numpy().tobytes())
    digest.update(json.dumps({k:report[k] for k in ['tuning_start','tuning_end','test_start','test_end']},sort_keys=True).encode())
    signature=digest.hexdigest()
    artifacts=['bet_type_performance.csv','bet_type_rules.csv','bet_type_strata.csv','bet_type_race_eligibility.csv']
    if path.exists() and all((out/'tables'/name).exists() for name in artifacts):
        cached=json.loads(path.read_text())
        if cached.get('signature')==signature:return cached
    development=_load_top(out,history,'tune',development_yes,report['tuning_start'],report['tuning_end'])
    frozen=learn_rules(development)
    confirmation=_load_top(out,history,'test',test_yes,report['test_start'],report['test_end'])
    rules=confirm_rules(frozen,confirmation)
    bands=[];performance=[];strata=[];stratum_export=[]
    groups=sorted(set(zip(development.race_type,development.handicap_type))|set(zip(confirmation.race_type,confirmation.handicap_type)))
    for spec in BANDS:
        key=spec['key'];dev=eligible_history(development,key);test=eligible_history(confirmation,key)
        band_strata=[]
        for typ,hand in groups:
            d=dev.loc[dev.race_type.eq(typ)&dev.handicap_type.eq(hand)]
            t=test.loc[test.race_type.eq(typ)&test.handicap_type.eq(hand)]
            ds=summary(d,bootstrap=True);ts=summary(t,tests=max(1,len(rules)),bootstrap=True)
            own=[r for r in rules if r['band']==key and (r['race_type'],r['handicap_type'])==(typ,hand)]
            active=any(r['active'] for r in own)
            status=('Qualified' if active else 'Insufficient samples' if min(len(d),len(t))<spec['min_bets'] else
                'No stable profitable pre-test rule' if not own else 'Pre-test rule failed confirmation')
            record=dict(band=key,race_type=typ,handicap_type=hand,development_baseline=ds,confirmation_baseline=ts,
                active=active,stronger=any(r['active'] and r['stronger'] for r in own),status=status,
                frozen_rules=len(own),active_rules=sum(r['active'] for r in own),min_bets=spec['min_bets'])
            band_strata.append(record);strata.append(record)
            for phase,stats in [('development',ds),('confirmation',ts)]:
                stratum_export.append(dict(band=key,race_type=typ,handicap_type=hand,phase=phase,n=stats['n'],roi=stats['roi'],
                    roi_low=stats['roi_low'],roi_high=stats['roi_high'],stake=stats['stake'],returned=stats['returned'],
                    wins=stats['wins'],placed=stats['placed'],longest_nonprofit_run=stats['longest_nonprofit_run'],qualified=active,status=status))
        selected=[r for r in rules if r['band']==key and r['active']]
        unions={}
        for phase,pool in [('development',dev),('confirmation',test)]:
            pieces=[rule_subset(pool,r) for r in selected]
            union=pd.concat(pieces).drop_duplicates(['race_key','Horse']) if pieces else pool.iloc[:0]
            unions[phase]=summary(union,bootstrap=True)
        # These aggregates are descriptive only; a pooled loss never vetoes a subgroup.
        active=bool(selected)
        baseline_dev=summary(dev,bootstrap=True);baseline_test=summary(test,bootstrap=True)
        reason=('Only independently qualified race-type/handicap groups may supply selections' if active else
            'No race-type/handicap group qualified in this price band')
        bands.append(dict(**spec,active=active,reason=reason,
            development_baseline=baseline_dev,confirmation_baseline=baseline_test,
            qualified_development=unions['development'],qualified_confirmation=unions['confirmation'],strata=band_strata,
            frozen_rules=sum(r['band']==key for r in rules),active_rules=len(selected),
            excluded_development=int(development.odds_fractional.map(odds_band).eq(key).sum()-len(dev)),
            excluded_confirmation=int(confirmation.odds_fractional.map(odds_band).eq(key).sum()-len(test))))
        for phase,stats in [('development_baseline',baseline_dev),('confirmation_baseline',baseline_test),('qualified_development',unions['development']),('qualified_confirmation',unions['confirmation'])]:
            performance.append(dict(band=key,sample=phase,n=stats['n'],stake=stats['stake'],returned=stats['returned'],profit=stats['profit'],roi=stats['roi'],roi_low=stats['roi_low'],roi_high=stats['roi_high'],wins=stats['wins'],placed=stats['placed'],longest_nonprofit_run=stats['longest_nonprofit_run'],band_active=active))
    race_eligibility=[]
    for typ,hand in groups:
        allowed=[b['key'] for b in BANDS if any(r['active'] and r['band']==b['key'] and (r['race_type'],r['handicap_type'])==(typ,hand) for r in rules)]
        race_eligibility.append(dict(race_type=typ,handicap_type=hand,eligible=bool(allowed),eligible_bands=allowed,
            status='Eligible only in the listed price bands' if allowed else 'Excluded across all three bands: no rule qualified'))
    payload=dict(version=2,signature=signature,development_start=report['tuning_start'],development_end=report['tuning_end'],
        confirmation_start=report['test_start'],confirmation_end=report['test_end'],
        grid=dict(index=list(INDEX_CUTS),yes=list(YES_CUTS)),bootstrap_draws=BOOTSTRAP_DRAWS,
        bands=bands,rules=rules,strata=strata,race_eligibility=race_eligibility,qualification_uses_test=True,
        pooling_allowed=False,
        rule_selection='One best development ranking-lower-score rule per price band and race-type/handicap group; no pooled strategy and no confirmation-period runner-up',
        support='Positive overall and in both halves; at least three profitable quarters; profitable without best-returning bet; 200/60 win support or 100/30 EW support per year/half within the same race-type/handicap group',
        uncertainty='Indicative calendar-month block-bootstrap ROI intervals; 12 months resampled with replacement; not a forecast interval or proof of a sustainable edge',
        stronger='Confirmation one-sided 5% lower bootstrap bound above zero, adjusted across all submitted subgroup rules; no pooled band veto',
        limitation='Confirmation accepts/rejects this additional selection layer; accepted-subset returns are not another independent test. Historical prices may be SP. Future results must confirm any selections.')
    path.write_text(json.dumps(payload,indent=2,allow_nan=False))
    pd.DataFrame(performance).to_csv(out/'tables/bet_type_performance.csv',index=False)
    pd.DataFrame(stratum_export).to_csv(out/'tables/bet_type_strata.csv',index=False)
    pd.DataFrame([dict(r,eligible_bands=','.join(r['eligible_bands'])) for r in race_eligibility]).to_csv(out/'tables/bet_type_race_eligibility.csv',index=False)
    flat=[dict(id=r['id'],band=r['band'],race_type=r['race_type'],handicap_type=r['handicap_type'],index_min=r['index_min'],yes_min=r['yes_min'],development_n=r['development']['n'],development_roi=r['development']['roi'],confirmation_n=r['confirmation']['n'],confirmation_roi=r['confirmation']['roi'],active=r['active'],stronger=r['stronger'],status=r['status']) for r in rules]
    pd.DataFrame(flat,columns=['id','band','race_type','handicap_type','index_min','yes_min','development_n','development_roi','confirmation_n','confirmation_roi','active','stronger','status']).to_csv(out/'tables/bet_type_rules.csv',index=False)
    return payload
