import copy
import io
import json
import sys
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import horse_index as h
from history_cache import frame_fingerprint,history_identity,training_identity,validation_dates


class HistoryIdentityTests(unittest.TestCase):
    def fixture(self):
        return pd.DataFrame({'Type':['Hist','Hist','Today'],'RaceDate':pd.to_datetime(['2026-12-26','2026-12-27','2026-12-28']),
            'Horse':['A','B','C'],'PRB':[.2,.8,np.nan],'RaceID':pd.Series([9007199254740992,9007199254740993,3],dtype='Int64')})

    def identity(self,frame):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'input.parquet';frame.to_parquet(p,index=False);return history_identity(p)

    def test_today_date_entries_prices_and_order_do_not_change_history(self):
        raw=self.fixture();expected=self.identity(raw)
        changed=raw.copy();changed.loc[2,'RaceDate']=pd.Timestamp('2027-01-02');changed.loc[2,'Horse']='Different entry'
        changed['Odds']=[None,None,99.]
        # Column addition is historical schema data too; compare like-for-like schema.
        raw['Odds']=[None,None,1.];expected=self.identity(raw)
        self.assertEqual(expected,self.identity(changed))
        self.assertEqual(expected,self.identity(raw.iloc[::-1,::-1].reset_index(drop=True)))

    def test_additions_corrections_and_deletions_are_detected(self):
        raw=self.fixture();expected=self.identity(raw)
        corrected=raw.copy();corrected.loc[0,'PRB']=.3
        self.assertNotEqual(expected,self.identity(corrected))
        self.assertNotEqual(expected,self.identity(raw.drop(index=0)))
        added=pd.concat([raw,raw.iloc[[0]].assign(Horse='Another horse')],ignore_index=True)
        self.assertNotEqual(expected,self.identity(added))

    def test_large_integer_ids_are_not_rounded(self):
        raw=self.fixture();other=raw.copy();other.loc[0,'RaceID']=9007199254740993
        self.assertNotEqual(self.identity(raw),self.identity(other))

    def test_rewriting_parquet_encoding_does_not_change_identity(self):
        raw=self.fixture()
        with tempfile.TemporaryDirectory() as tmp:
            a=Path(tmp)/'a.parquet';b=Path(tmp)/'b.parquet'
            raw.to_parquet(a,compression='snappy',index=False)
            raw.to_parquet(b,compression='gzip',index=False)
            self.assertEqual(history_identity(a),history_identity(b))

    def test_validation_anchor_stays_on_history_across_new_year(self):
        d=pd.DataFrame({'Type':['Hist','Today'],'RaceDate':pd.to_datetime(['2026-12-27','2026-12-28'])})
        before=validation_dates(d);d.loc[1,'RaceDate']=pd.Timestamp('2027-01-02')
        self.assertEqual(before,validation_dates(d))

    def test_training_identity_excludes_runtime_threads(self):
        dates=(pd.Timestamp('2025-01-01'),pd.Timestamp('2026-01-01'),pd.Timestamp('2026-12-28'))
        one=training_identity('history','features','code',{'iterations':220,'thread_count':1},'version',dates)
        self.assertEqual(one,training_identity('history','features','code',{'iterations':220,'thread_count':4},'version',dates))
        self.assertNotEqual(one,training_identity('history','features','code',{'iterations':221,'thread_count':1},'version',dates))


def synthetic_races():
    rows=[]
    for year in [2023,2024,2025,2026]:
        for race in range(90):
            for horse in range(12):
                position=(horse+race)%12+1
                rows.append(dict(RaceID=year*1000+race,Course='Course '+str(race%2),RaceDate=pd.Timestamp(year=year,month=1,day=1)+pd.Timedelta(days=race),
                    Time='1200',Race='Test Handicap',Type='Hist',Class='4',AgeLimit='4YO plus',Prize=5000,Run=12,Dist='1m',Going='Good',
                    FPos=str(position),TotalBtn=(position-1)*2,No=str(horse+1),Horse='Horse '+str(horse),Draw=horse+1,
                    Odds=str(2+horse),Age='5',Weight=str(126+horse),Favs='Fav' if horse==0 else None,Aid='p' if horse%2 else None,
                    Trainer='Trainer '+str(horse%3),Jockey='Jockey '+str(horse%4),Allow=None,OR=70+horse,Days=None,
                    **{'Race Type + Handicap':'Flat Handicap','Race Group':'Fh','PRB':(12-position)/11,'Places':3,'DistGroup':'Mile'}))
    today=pd.DataFrame(rows[-12:]).copy();today['RaceDate']=pd.Timestamp('2026-04-01');today['Type']='Today';today['RaceID']=1
    today[['FPos','TotalBtn','PRB']]=None
    return pd.concat([pd.DataFrame(rows),today],ignore_index=True)


class HistoryCacheIntegrationTests(unittest.TestCase):
    def test_today_only_changes_never_fit_and_new_history_does(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);source=out/'input.parquet';raw=synthetic_races();raw.to_parquet(source,index=False)
            args=Namespace(input=str(source),output=str(out),as_of='2026-04-01',iterations=3,threads=1,rebuild=False)
            calls=[];original=CatBoostRegressor.fit
            def tracked_fit(instance,*a,**kw):calls.append(True);return original(instance,*a,**kw)
            with patch('render_card.render'),patch.object(CatBoostRegressor,'fit',new=tracked_fit),redirect_stdout(io.StringIO()):h.run(args)
            self.assertGreater(len(calls),0)
            first=json.loads((out/'run_manifest.json').read_text());first_report=copy.deepcopy(first['validation'])
            raw.loc[raw.Type.eq('Today'),'RaceDate']=pd.Timestamp('2026-04-02')
            raw.loc[raw.Type.eq('Today'),'Odds']='99'
            raw=raw.iloc[::-1,::-1].reset_index(drop=True);raw.to_parquet(source,index=False,compression='gzip')
            args.as_of='2026-04-02';args.threads=2
            with patch('render_card.render'),patch('success_yes.Pool',side_effect=AssertionError('Today-only update recomputed historical SHAP')),patch.object(CatBoostRegressor,'fit',side_effect=AssertionError('Today-only update attempted fitting')),redirect_stdout(io.StringIO()):h.run(args)
            second=json.loads((out/'run_manifest.json').read_text())
            self.assertEqual(first['history_sha256'],second['history_sha256'])
            self.assertEqual(first['training_signature'],second['training_signature'])
            self.assertEqual(first_report,second['validation'])
            self.assertTrue(second['training']['reused_models']);self.assertTrue(second['training']['validation_reused'])
            self.assertEqual(second['training']['models_trained'],[])
            output=pd.read_csv(out/'tables/today_index.csv')
            self.assertTrue(pd.to_datetime(output.RaceDate).eq('2026-04-02').all())
            last_permitted=raw.loc[raw.Type.eq('Hist') & raw.RaceDate.lt(pd.Timestamp(first_report['test_start'])),'RaceDate'].max()
            self.assertTrue(output.rest_days.eq((pd.Timestamp('2026-04-02')-last_permitted).days).all())
            result=raw.loc[raw.Type.eq('Today')].copy();result['Type']='Hist';result['RaceDate']=pd.Timestamp('2026-04-01')
            result['FPos']=[str(i+1) for i in range(12)];result['PRB']=[(11-i)/11 for i in range(12)];result['TotalBtn']=list(range(12))
            raw=pd.concat([raw,result],ignore_index=True);raw.to_parquet(source,index=False)
            calls.clear()
            with patch('render_card.render'),patch.object(CatBoostRegressor,'fit',new=tracked_fit),redirect_stdout(io.StringIO()):h.run(args)
            third=json.loads((out/'run_manifest.json').read_text())
            self.assertGreater(len(calls),0)
            self.assertNotEqual(second['history_sha256'],third['history_sha256'])
            self.assertEqual(third['training']['reason'],'history_changed')

            # Losing a required pre-test model must repair the cache, not score
            # with a stale model from another historical snapshot.
            directory=out/'models'/third['training_signature']
            missing=next(directory.glob('*_test.cbm'));missing.unlink()
            calls.clear()
            with patch('render_card.render'),patch.object(CatBoostRegressor,'fit',new=tracked_fit),redirect_stdout(io.StringIO()):h.run(args)
            repaired=json.loads((out/'run_manifest.json').read_text())
            self.assertTrue(missing.exists());self.assertEqual(len(calls),1)
            self.assertEqual(repaired['training']['reason'],'missing_training_artifact')

            args.rebuild=True;calls.clear()
            with patch('render_card.render'),patch.object(CatBoostRegressor,'fit',new=tracked_fit),redirect_stdout(io.StringIO()):h.run(args)
            forced=json.loads((out/'run_manifest.json').read_text())
            self.assertGreater(len(calls),1)
            self.assertEqual(forced['training']['reason'],'forced_rebuild')





class RollingSeasonTests(unittest.TestCase):
    def dates(self,last):
        return validation_dates(pd.DataFrame({'Type':['Hist','Today'],'RaceDate':pd.to_datetime([last,'2027-01-03'])}))

    def test_rolling_window_tracks_history_date(self):
        self.assertEqual(self.dates('2026-12-27'),tuple(pd.to_datetime(['2024-12-28','2025-12-28','2026-12-28'])))
        self.assertNotEqual(self.dates('2026-01-02'),self.dates('2026-12-27'))

    def test_december_31_completes_the_season(self):
        self.assertEqual(self.dates('2026-12-31'),tuple(pd.to_datetime(['2025-01-01','2026-01-01','2027-01-01'])))

if __name__=='__main__':unittest.main()
