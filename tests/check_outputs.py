"""Check consistency of a generated snapshot: python tests/check_outputs.py ."""
import hashlib
import json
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
    print(f"Snapshot checks passed: {len(d)} declarations, {len(f)} factor rows, {len(features.columns)-3} model inputs, {len(test):,} test predictions")


if __name__=='__main__':main()
