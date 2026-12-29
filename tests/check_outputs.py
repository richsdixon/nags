"""Check consistency of a generated snapshot: python tests/check_outputs.py ."""
import hashlib
import json
import math
import sys
from pathlib import Path
import pandas as pd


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
    assert 'Course' in wide and 'Course in favour' in wide
    assert wide.columns.is_unique and wide.iloc[:,4:].isin(['Yes','No']).all().all()
    assert not f.duplicated(['RaceID','Horse','factor']).any()
    assert len(f)==len(d)*f.factor.nunique()
    assert f.In_favour.isin(['Yes','No']).all()
    yes=f.loc[f.In_favour.eq('Yes')]
    # Contributions are exported to three decimals; a raw value just above .1 rounds to .100.
    assert yes.validated.all() and yes.contribution_points.ge(.1).all()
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
    success=pd.read_csv(out/'tables/success_by_odds.csv')
    top=pd.read_csv(out/'tables/test_top_index.csv.gz')
    summary=json.loads((out/'tables/success_summary.json').read_text())
    rank_one=test.sort_values(['race_key','predicted_prb','Horse'],ascending=[True,False,True]).drop_duplicates('race_key')
    assert set(zip(top.race_key,top.Horse))==set(zip(rank_one.race_key,rank_one.Horse))
    assert top.Rank.eq(1).all() and len(top)==summary['meta']['top_index_runners']==test.race_key.nunique()
    assert not top.race_key.duplicated().any()
    within=pd.read_csv(out/'tables/test_rank_within_places.csv.gz')
    assert summary['meta']['yes_available'] and summary['meta']['yes_evidence_uses_test']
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
    print(f"Snapshot checks passed: {len(d)} declarations, {len(f)} factor rows, {len(features.columns)-3} model inputs, {len(test):,} test predictions")


if __name__=='__main__':main()
