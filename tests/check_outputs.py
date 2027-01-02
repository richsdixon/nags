"""Check consistency of a generated snapshot: python tests/check_outputs.py ."""
import hashlib
import json
import math
import sys
from pathlib import Path
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def main():
    out=Path(sys.argv[1] if len(sys.argv)>1 else '.')
    d=pd.read_csv(out/'tables/today_index.csv')
    f=pd.read_csv(out/'tables/today_factors.csv')
    wide=pd.read_csv(out/'tables/today_factors_yes_no.csv')
    features=pd.read_csv(out/'tables/today_features.csv',keep_default_na=False)
    audit=json.loads((out/'tables/data_audit.json').read_text())
    manifest=json.loads((out/'run_manifest.json').read_text())
    assert len(d)==audit['today_rows']==len(wide)==len(features)
    assert d.Type.eq('Today').all() and d.Index.between(0,100).all()
    assert d[['PRB','FPos','TotalBtn']].isna().all().all()
    assert d.loc[d.reserve,'Rank'].isna().all()
    assert d.loc[~d.reserve,'Rank'].notna().all()
    assert {'Gw','Gp'}.issubset(d.columns)
    assert d.loc[d.reserve,['Gw','Gp']].isna().all().all()
    for _,field in d.loc[~d.reserve].groupby('race_key'):
        ordered=field.sort_values(['Index','Horse'],ascending=[False,True],kind='stable')
        places=int(ordered.Places.iloc[0])
        second=ordered.Index.iloc[1] if len(ordered)>1 else None
        outside=ordered.Index.iloc[places] if 0<places<len(ordered) else None
        for row in ordered.itertuples(index=False):
            if row.Rank==1 and second is not None:
                assert math.isclose(row.Gw,row.Index-second,abs_tol=.001)
            else:
                assert pd.isna(row.Gw)
            if row.Rank<=places and outside is not None:
                assert math.isclose(row.Gp,row.Index-outside,abs_tol=.001)
            else:
                assert pd.isna(row.Gp)
    assert 'Course' in wide and 'Course in favour' in wide
    assert wide.columns.is_unique and wide.iloc[:,4:].isin(['Yes','No']).all().all()
    assert not f.duplicated(['RaceID','Horse','factor']).any()
    assert len(f)==len(d)*f.factor.nunique()
    assert f.In_favour.isin(['Yes','No']).all()
    yes=f.loc[f.In_favour.eq('Yes')]
    # A raw advantage just above the threshold can round to the same three decimals.
    assert f.threshold_points.ge(.1).all()
    assert yes.validated.all() and yes.contribution_points.ge(yes.threshold_points).all()
    joined=yes.merge(d,on=['RaceID','Horse'],validate='many_to_one')
    assert not joined.reserve.any()
    for family,column in {'Rating':'OR','Weight':'Weight','Age':'Age','Draw':'Draw','Freshness':'rest_days'}.items():
        assert joined.loc[joined.factor.eq(family),column].notna().all()
    counts=f.groupby(['RaceID','Horse']).In_favour.agg(lambda a:a.eq('Yes').sum())
    assert all(int(counts.loc[(r.RaceID,r.Horse)])==r.Factors_in_favour for _,r in d.iterrows())
    expected=(~d.reserve).groupby(d.race_key).sum()
    assert all(int(r.field_size)==expected.loc[r.race_key] for _,r in d.iterrows())
    assert not features.duplicated(['RaceID','Horse']).any()
    assert set(zip(features.RaceID,features.Horse))==set(zip(d.RaceID,d.Horse))
    assert features.notna().all().all() and features.ne('').all().all()
    for name in ['dildex2.html','notes.md','fonts/OFL.txt']:
        assert (out/name).exists(),name
    assert hashlib.sha256((out/'horse_index.py').read_bytes()).hexdigest()==manifest['source_file_sha256']
    test=pd.read_csv(out/'tables/test_predictions.csv.gz')
    assert len(test)==manifest['validation']['test']['runners']
    assert pd.to_datetime(test.RaceDate).lt(pd.Timestamp(audit['card_date'])).all()
    report=manifest['validation']
    assert report['validation_policy']=='rolling_12_months_chronological_form'
    start=pd.Timestamp(report['test_start']);end=pd.Timestamp(report['test_end'])
    assert start==(end+pd.Timedelta(days=1))-pd.DateOffset(years=1)
    assert pd.Timestamp(report['training_end'])==start-pd.Timedelta(days=1)
    assert pd.Timestamp(audit['date_range'][1])==end
    thresholds=pd.read_csv(out/'tables/yes_thresholds.csv')
    assert pd.to_datetime(thresholds.development_end).lt(start).all()
    assert not thresholds.duplicated(['window','factor']).any()
    comparison=pd.read_csv(out/'tables/yes_factor_comparison.csv')
    assert comparison.relative_yes.le(comparison.legacy_yes).all()
    assert pd.to_datetime(test.RaceDate).between(start,end).all()
    development=pd.read_csv(out/'tables/tune_predictions.csv.gz')
    assert pd.to_datetime(development.RaceDate).between(pd.Timestamp(report['tuning_start']),start-pd.Timedelta(days=1)).all()
    from factor_rules import evidence_gate
    evidence=pd.read_csv(out/'tables/factor_validation.csv')
    gate=evidence_gate(evidence,report['test_start'])
    assert all(bool(row.validated)==gate.get((row.window,row.factor),False) for row in f.itertuples())
    rules=pd.read_csv(out/'tables/shortlist_rules.csv')
    assert pd.to_datetime(rules.development_end).lt(start).all()
    assert rules.development_top_picks.ge(100).all()
    success=pd.read_csv(out/'tables/success_by_odds.csv')
    top=pd.read_csv(out/'tables/test_top_index.csv.gz')
    summary=json.loads((out/'tables/success_summary.json').read_text())
    rank_one=test.sort_values(['race_key','predicted_prb','Horse'],ascending=[True,False,True]).drop_duplicates('race_key')
    assert set(zip(top.race_key,top.Horse))==set(zip(rank_one.race_key,rank_one.Horse))
    assert top.Rank.eq(1).all() and len(top)==summary['meta']['top_index_runners']==test.race_key.nunique()
    assert not top.race_key.duplicated().any()
    within=pd.read_csv(out/'tables/test_rank_within_places.csv.gz')
    assert summary['meta']['yes_available'] and not summary['meta']['yes_evidence_uses_test']
    assert top.Factors_in_favour.between(0,summary['meta']['yes_factor_count']).all()
    assert within.Factors_in_favour.between(0,summary['meta']['yes_factor_count']).all()
    yes_column=summary['observations']['columns'].index('Factors_in_favour')
    assert all(isinstance(row[yes_column],(int,float)) and float(row[yes_column]).is_integer() and 0<=row[yes_column]<=summary['meta']['yes_factor_count'] for row in summary['observations']['values'])
    displayed=(100*test.predicted_prb.clip(0,1)).round(2)
    ranks=displayed.groupby(test.race_key).rank(method='min',ascending=False)
    places=test.race_key.map(top.set_index('race_key').Places)
    expected_within=test.loc[ranks.le(places)]
    assert set(zip(within.race_key,within.Horse))==set(zip(expected_within.race_key,expected_within.Horse))
    assert within.Rank.le(within.Places).all()
    assert len(within)==summary['meta']['within_places_runners']
    assert math.isclose(within.strategy_stake.sum(),summary['meta']['within_places_totals']['strategy_stake'],abs_tol=1e-7)
    assert math.isclose(within.strategy_return.sum(),summary['meta']['within_places_totals']['strategy_return'],abs_tol=1e-7)
    assert all((pd.isna(a) and pd.isna(b)) or math.isclose(a,b,abs_tol=1e-8) for a,b in zip(top.place_chance_pct,100*top.Places/top.Run))
    packed=summary['observations'];top_flag=packed['columns'].index('top_pick');packed_top=[row for row in packed['values'] if row[top_flag]==1];assert len(packed_top)==len(top)
    chance=packed['columns'].index('place_chance_pct');index_column=packed['columns'].index('Index')
    assert all((pd.isna(a) and pd.isna(b)) or math.isclose(a,b,abs_tol=1e-8) for a,b in zip(top.place_chance_pct,[row[chance] for row in packed_top]))
    assert top.Index.tolist()==[row[index_column] for row in packed_top]
    assert top.loc[top.odds_fractional.lt(5)&top.settled_bets.eq(1),'win_stake'].eq(1).all()
    assert top.loc[top.ew_bets.eq(1),'win_stake'].eq(.5).all() and top.loc[top.ew_bets.eq(1),'place_stake'].eq(.5).all()
    assert top.strategy_stake.eq(top.win_stake+top.place_stake).all()
    assert all(math.isclose(a,b,abs_tol=1e-9) for a,b in zip(top.strategy_return,top.win_return+top.place_return))
    from shortlist_rules import evaluate_shortlist
    expected_rules=evaluate_shortlist(top,rules,report['test_start'])
    actual_rules=pd.read_csv(out/'tables/shortlist_test_results.csv')
    for expected_rule,actual_rule in zip(expected_rules,actual_rules.to_dict('records')):
        for key in ['race_type','handicap_type','index_min','yes_min','top_index_runners','wins']:
            assert expected_rule[key]==actual_rule[key]
        if expected_rule['strategy_profit_pct'] is not None:
            assert math.isclose(expected_rule['strategy_profit_pct'],actual_rule['strategy_profit_pct'],abs_tol=1e-8)
    candidate_summary=json.loads((out/'tables/candidate_summary.json').read_text())
    assert summary['meta']['candidates']==candidate_summary
    assert not candidate_summary['thresholds_use_test']
    assert not candidate_summary['qualification_uses_test']
    candidates=pd.read_csv(out/'tables/candidates.csv')
    assert len(candidates)==candidate_summary['count']==d.Is_candidate.sum()
    assert candidates.Is_candidate.all() and not candidates.reserve.any()
    assert not candidates.duplicated(['race_key','Bet_type']).any()
    assert set(zip(candidates.race_key,candidates.Horse))==set(zip(d.loc[d.Is_candidate,'race_key'],d.loc[d.Is_candidate,'Horse']))
    for g in candidate_summary['groups']:
        dev=g['development']
        assert g['eligible']==(dev['bets']>=candidate_summary['minimum_bets'] and dev['profit_pct']>=candidate_summary['minimum_development_roi'])
    win=candidates.loc[candidates.Bet_type.eq('Win')]
    ew=candidates.loc[candidates.Bet_type.eq('Each-way')]
    assert win.Is_top_pick.all() and win.Index_lead.ge(3).all() and win.Yes_lead.ge(0).all()
    assert ew.odds_fractional.ge(5).all() and ew.model_order.le(ew.Places).all()
    assert ew.Index_gap.le(12).all() and ew.Yes_above_median.gt(0).all()
    watch=pd.read_csv(out/'tables/standouts_to_review.csv')
    assert set(zip(watch.race_key,watch.Horse))==set(zip(d.loc[d.Is_standout_review,'race_key'],d.loc[d.Is_standout_review,'Horse']))
    assert not set(zip(watch.race_key,watch.Horse)) & set(zip(candidates.race_key,candidates.Horse))
    assert (watch.Signal_index.ge(10) | (watch.Signal_yes.ge(3)&watch.Signal_index.ge(3))).all()
    for g in candidate_summary['standout_groups']:
        dev=g['development']
        assert g['eligible']==(dev['bets']>=candidate_summary['minimum_bets'] and dev['profit_pct']>=candidate_summary['minimum_development_roi'])
    bets=pd.read_csv(out/'tables/candidate_test_bets.csv.gz')
    assert not bets.duplicated(['race_key','Bet_type']).any()
    assert pd.to_datetime(bets.RaceDate).between(start,end).all()
    for name, record in candidate_summary['totals'].items():
        sample=bets.loc[bets.Bet_type.eq(name)&bets.development_eligible]
        assert len(sample)==record['bets']
        assert math.isclose(sample.strategy_return.sum(),record['returned'],abs_tol=0.0001)

    totals=summary['meta']['totals']
    assert math.isclose(top.strategy_stake.sum(),totals['strategy_stake'],abs_tol=1e-7)
    assert math.isclose(top.strategy_return.sum(),totals['strategy_return'],abs_tol=1e-7)
    assert math.isclose(totals['strategy_profit_pct'],100*(totals['strategy_return']-totals['strategy_stake'])/totals['strategy_stake'],abs_tol=1e-9)
    assert len(test)==summary['meta']['test_runners'] and test.race_key.nunique()==summary['meta']['test_races']
    for row in success.itertuples(index=False):
        cohort=top.loc[top.odds_fractional.ge(row.odds_band)&top.odds_fractional.lt(row.odds_band+1)]
        assert len(cohort)==row.top_index_runners and cohort.win.sum()==row.wins
        assert math.isclose(row.strategy_return,cohort.strategy_return.sum(),abs_tol=1e-7)
        assert math.isclose(row.place_return,cohort.place_return.sum(),abs_tol=1e-7)
        assert math.isclose(row.expected_win_pct,(100/(cohort.odds_fractional+1)).mean(),abs_tol=1e-9)
        assert math.isclose(row.win_pct,100*row.wins/len(cohort),abs_tol=1e-9) if len(cohort) else pd.isna(row.win_pct)
    curves=pd.read_csv(out/'tables/roi_by_probability_threshold.csv')
    assert len(curves)==2*6*21
    assert curves.groupby(['metric','race_group']).bets.diff().dropna().le(0).all()
    relative=pd.read_csv(out/'tables/relative_chance_test.csv.gz',usecols=['race_key','Horse','win_chance','place_chance'])
    settlement=pd.read_csv(out/'tables/test_success_candidates.csv.gz',usecols=['race_key','Horse','Race Group','odds_fractional','win_credit','place_credit','place_fraction'])
    joined=settlement.merge(relative,on=['race_key','Horse'],validate='one_to_one')
    for metric,chance,credit in [('win','win_chance','win_credit'),('place','place_chance','place_credit')]:
        price_ok=(joined.odds_fractional.ge(0)&joined.odds_fractional.lt(5)
                  if metric=='win' else joined.odds_fractional.ge(5))
        sample=joined.loc[joined['Race Group'].eq('Fnh')&price_ok&joined[chance].ge(.15)].copy()
        if metric=='place':sample=sample.loc[sample.place_fraction.notna()]
        payout=1+sample.odds_fractional*(sample.place_fraction if metric=='place' else 1)
        row=curves.loc[curves.metric.eq(metric)&curves.race_group.eq('Fnh')&curves.threshold_pct.eq(15)].iloc[0]
        assert row.bets==len(sample) and row.races==sample.race_key.nunique()
        assert math.isclose(row.returned,(payout*sample[credit]).sum(),abs_tol=.0001)
    print(f"Snapshot checks passed: {len(d)} declarations, {len(f)} factor rows, {len(features.columns)-3} model inputs, {len(test):,} test predictions")


if __name__=='__main__':main()
