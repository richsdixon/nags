"""Highlight strong PRB model scores using frozen development thresholds."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from success_report import classify_race


CANDIDATE_COLOUR='#08705d'
ORDER=['Index','Factors_in_favour','Candidate_index_lead','Course','Time','Horse']
ASCENDING=[False,False,False,True,True,True]


def mark_top_picks(today,raw_predictions):
    """One raw-prediction leader per race; exact ties resolved by horse name."""
    result=today.copy();result['Is_top_pick']=False
    ranked=result.assign(_raw=np.asarray(raw_predictions))
    ranked=ranked.loc[~ranked.reserve].sort_values(['race_key','_raw','Horse'],ascending=[True,False,True],kind='stable')
    result.loc[ranked.drop_duplicates('race_key').index,'Is_top_pick']=True
    return result


def add_candidates(today,rules):
    """Eligibility is fixed before UI filters; Yes is a gate, not added to Index."""
    if rules.duplicated(['race_type','handicap_type']).any():
        raise ValueError('Duplicate candidate thresholds for race type/handicap')
    lookup={(r.race_type,r.handicap_type):(r.index_min,r.yes_min) for r in rules.itertuples()}
    result=today.drop(columns=['Profit_flag','Profit_rule'],errors='ignore').copy()
    result['Is_candidate']=False
    result['Candidate_index_min']=np.nan;result['Candidate_yes_min']=np.nan
    result['Candidate_index_lead']=np.nan
    result['Candidate_rank']=pd.Series(pd.NA,index=result.index,dtype='Int64')
    second={key:float(g.Index.nlargest(2).iloc[1]) for key,g in result.loc[~result.reserve].groupby('race_key') if len(g)>=2}
    for i,row in result.iterrows():
        cuts=lookup.get(classify_race(row['Race Type + Handicap'],row['Race Group']))
        if cuts:result.loc[i,['Candidate_index_min','Candidate_yes_min']]=cuts
        if row.reserve or not row.Is_top_pick or row.race_key not in second:continue
        result.loc[i,'Candidate_index_lead']=round(float(row.Index)-second[row.race_key],2)
        if cuts and row.Index>=cuts[0] and row.Factors_in_favour>=cuts[1]:result.loc[i,'Is_candidate']=True
    ordered=result.loc[result.Is_candidate].sort_values(ORDER,ascending=ASCENDING,kind='stable')
    result.loc[ordered.index,'Candidate_rank']=np.arange(1,len(ordered)+1)
    return result


def write_candidates(out,today,rules,report):
    out=Path(out)
    if len(rules) and not pd.to_datetime(rules.development_end).lt(pd.Timestamp(report['test_start'])).all():
        raise ValueError('Candidate thresholds must be fixed before the test year')
    result=add_candidates(today,rules)
    selected=result.loc[result.Is_candidate].sort_values('Candidate_rank')
    selected.to_csv(out/'tables/candidates.csv',index=False)
    summary=dict(count=len(selected),colour=CANDIDATE_COLOUR,
        definition='One top raw-prediction horse per race meeting both race-type/handicap Index and Yes cutoffs; at least two active runners; reserves excluded',
        order='Index descending; ties: Yes descending, Index lead descending, Course, Time, Horse',
        ordering_is='Descriptive model-score order, not a winning-probability or profit estimate',
        thresholds_source='tables/shortlist_rules.csv',thresholds_use_test=False,
        development_start=report['tuning_start'],development_end=report['tuning_end'],
        rules=rules.to_dict('records'))
    (out/'tables/candidate_summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False))
    return result,summary
