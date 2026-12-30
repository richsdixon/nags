"""Freeze descriptive shortlist thresholds using development predictions only."""
from math import ceil
from pathlib import Path
import pandas as pd
from success_report import settle_selections, summary_record


def write_shortlist_rules(out, history, report, yes_counts):
    out = Path(out)
    predictions = pd.read_csv(out/'tables/tune_predictions.csv.gz')
    dates = pd.to_datetime(predictions.RaceDate)
    if not (dates.ge(pd.Timestamp(report['tuning_start'])) & dates.lt(pd.Timestamp(report['test_start']))).all():
        raise ValueError('Shortlist development predictions must precede the test year')
    top, _ = settle_selections(predictions, history)
    top = top.merge(yes_counts[['race_key','Horse','Factors_in_favour']],on=['race_key','Horse'],validate='one_to_one',how='left')
    if top.Factors_in_favour.isna().any():
        raise ValueError('Missing development Yes counts')
    rows = []
    for (race_type,handicap_type),sample in top.groupby(['race_type','handicap_type']):
        if len(sample) < 100:
            continue
        index_cut = ceil(sample.Index.quantile(.75))
        yes_cut = ceil(sample.Factors_in_favour.quantile(.75))
        matching = sample.Index.ge(index_cut) & sample.Factors_in_favour.ge(yes_cut)
        rows.append(dict(race_type=race_type,handicap_type=handicap_type,index_min=index_cut,yes_min=yes_cut,
            development_start=report['tuning_start'],development_end=str((pd.Timestamp(report['test_start'])-pd.Timedelta(days=1)).date()),
            development_top_picks=len(sample),development_matches=int(matching.sum()),
            rule='Separate upper quartiles, rounded up; both required; at least 100 development top picks'))
    columns=['race_type','handicap_type','index_min','yes_min','development_start','development_end',
        'development_top_picks','development_matches','rule']
    rules = pd.DataFrame(rows,columns=columns)
    rules.to_csv(out/'tables/shortlist_rules.csv',index=False)
    return rules


def evaluate_shortlist(top, rules, test_start):
    """Apply already frozen thresholds; test outcomes only measure the result."""
    if len(rules) and not pd.to_datetime(rules.development_end).lt(pd.Timestamp(test_start)).all():
        raise ValueError('Shortlist thresholds must be established before the test year')
    results=[]
    for row in rules.to_dict('records'):
        sample=top.loc[top.race_type.eq(row['race_type']) & top.handicap_type.eq(row['handicap_type'])
            & top.Index.ge(row['index_min']) & top.Factors_in_favour.ge(row['yes_min'])]
        results.append({**row,**summary_record(sample)})
    return results
