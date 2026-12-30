"""Price-band historical-evidence candidates, separate from PRB model fitting."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from success_report import classify_race,place_terms
from bet_types import BANDS,odds_band

CANDIDATE_COLOUR='#a12432'
BAND_ORDER={b['key']:i for i,b in enumerate(BANDS)}


def mark_top_picks(today,raw_predictions):
    result=today.copy();result['Is_top_pick']=False
    ranked=result.assign(_raw=np.asarray(raw_predictions))
    ranked=ranked.loc[~ranked.reserve].sort_values(['race_key','_raw','Horse'],ascending=[True,False,True],kind='stable')
    result.loc[ranked.drop_duplicates('race_key').index,'Is_top_pick']=True
    return result


def add_candidates(today,policy):
    result=today.drop(columns=['Profit_flag','Profit_rule'],errors='ignore').copy()
    result['Is_candidate']=False
    result['Candidate_band']=result.odds_fractional.map(odds_band)
    for name in ['Candidate_rule_id','Candidate_evidence','Candidate_exclusion','Candidate_scope']:result[name]=''
    for name in ['Candidate_index_min','Candidate_yes_min','Candidate_index_lead','Rule_confirmation_roi','Rule_confirmation_n']:result[name]=np.nan
    for name in ['Candidate_rank','Candidate_global_rank']:result[name]=pd.Series(pd.NA,index=result.index,dtype='Int64')
    active=result.loc[~result.reserve]
    field_count=active.groupby('race_key').size().to_dict()
    second={key:float(g.Index.nlargest(2).iloc[1]) for key,g in active.groupby('race_key') if len(g)>=2}
    bands={b['key']:b for b in policy['bands']}
    for i,row in result.iterrows():
        if row.reserve or not row.Is_top_pick:continue
        band=row.Candidate_band
        if row.race_key not in second:result.loc[i,'Candidate_exclusion']='Fewer than two active runners';continue
        result.loc[i,'Candidate_index_lead']=round(float(row.Index)-second[row.race_key],2)
        if not band:result.loc[i,'Candidate_exclusion']='Usable positive odds unavailable';continue
        typ,hand=classify_race(row['Race Type + Handicap'],row['Race Group'])
        result.loc[i,'Candidate_scope']=typ+(' Hcp' if hand=='Handicap' else ' Non-Hcp' if hand=='Non-Handicap' else ' '+hand)
        group_eligibility=next((g for g in policy.get('race_eligibility',[]) if (g['race_type'],g['handicap_type'])==(typ,hand)),None)
        if group_eligibility and not group_eligibility['eligible']:
            result.loc[i,'Candidate_exclusion']=typ+' '+hand+' excluded across all three price bands: no rule qualified';continue
        if band!='win':
            fraction,places,_=place_terms(field_count[row.race_key],row.Places,hand)
            if field_count[row.race_key]<5 or not np.isfinite(row.Places) or fraction not in [.2,.25] or not np.isfinite(places) or places<2:
                result.loc[i,'Candidate_exclusion']='Verified each-way place terms unavailable';continue
        if not bands.get(band,{}).get('active',False):
            result.loc[i,'Candidate_exclusion']='No historically qualified strategy in this price band';continue
        matches=[r for r in policy['rules'] if r['active'] and r['band']==band
            and (r['race_type'],r['handicap_type'])==(typ,hand)
            and row.Index>=r['index_min'] and row.Factors_in_favour>=r['yes_min']]
        if not matches:result.loc[i,'Candidate_exclusion']='No supported rule matched this race type and scores';continue
        chosen=max(matches,key=lambda r:(bool(r['stronger']),r['confirmation']['adjusted_lower'] if r['confirmation']['adjusted_lower'] is not None else -np.inf,r['confirmation']['n'],r['id']))
        result.loc[i,'Is_candidate']=True
        result.loc[i,['Candidate_rule_id','Candidate_evidence']]=[chosen['id'],'stronger' if chosen['stronger'] else 'supported']
        result.loc[i,['Candidate_index_min','Candidate_yes_min']]=[chosen['index_min'],chosen['yes_min']]
        result.loc[i,['Rule_confirmation_roi','Rule_confirmation_n']]=[chosen['confirmation']['roi'],chosen['confirmation']['n']]
    ordered=result.loc[result.Is_candidate].assign(_band=lambda f:f.Candidate_band.map(BAND_ORDER),_stronger=lambda f:f.Candidate_evidence.eq('stronger'))
    ordered=ordered.sort_values(['_band','_stronger','Index','Factors_in_favour','Candidate_index_lead','Course','Time','Horse'],ascending=[True,False,False,False,False,True,True,True],kind='stable')
    result.loc[ordered.index,'Candidate_global_rank']=np.arange(1,len(ordered)+1)
    for _,group in ordered.groupby('Candidate_band',sort=False):result.loc[group.index,'Candidate_rank']=np.arange(1,len(group)+1)
    return result


def write_candidates(out,today,policy,report):
    out=Path(out)
    if pd.Timestamp(policy['development_end'])>=pd.Timestamp(policy['confirmation_start']):raise ValueError('Candidate thresholds must precede confirmation')
    result=add_candidates(today,policy)
    selected=result.loc[result.Is_candidate].sort_values('Candidate_global_rank')
    selected.to_csv(out/'tables/candidates.csv',index=False)
    bands=[dict(b,card_count=int(selected.Candidate_band.eq(b['key']).sum())) for b in policy['bands']]
    summary=dict(count=len(selected),colour=CANDIDATE_COLOUR,version=2,
        definition='One raw-prediction leader per race meeting a historically qualified rule in its price band; reserves excluded; EW requires known standard place terms and at least five active runners',
        order='Price band, stronger evidence first, then Index descending; ties: Yes, Index lead, Course, Time, Horse',
        ordering_is='Historical strategy evidence and model-score order, not individual expected profit',
        thresholds_source='tables/bet_type_rules.csv',thresholds_use_test=False,qualification_uses_test=True,
        development_start=policy['development_start'],development_end=policy['development_end'],
        confirmation_start=policy['confirmation_start'],confirmation_end=policy['confirmation_end'],
        bands=bands,rules=policy['rules'],strata=policy.get('strata',[]),race_eligibility=policy.get('race_eligibility',[]),pooling_allowed=False,policy_signature=policy['signature'])
    (out/'tables/candidate_summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False))
    return result,summary
