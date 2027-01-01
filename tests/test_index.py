import sys
import unittest
import tempfile
from unittest.mock import patch
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from horse_index import history_bounds,prior_aggregates,fractional_odds,distance_furlongs,select_windows,load_data,make_features,metrics,model,save_model,reusable_model
from catboost import CatBoostRegressor


class ChronologyTests(unittest.TestCase):
    def test_excludes_same_day_and_future(self):
        dates=np.array([1,2,2,3,100])
        lo,hi=history_bounds(dates,None,20)
        np.testing.assert_array_equal(hi,[0,1,1,3,4])
        lo,hi=history_bounds(dates,2,2)
        np.testing.assert_array_equal(lo,[0,0,0,1,4])

    def test_recent_window_moves_with_each_prediction_date(self):
        d=pd.DataFrame({'Horse':['A']*4,'RaceDate':pd.to_datetime(
            ['2025-12-01','2026-06-01','2026-06-20','2026-07-01']),
            'PRB':[0.,.5,1.,np.nan]})
        values,n=prior_aggregates(d,['Horse'],['PRB'],180,3)
        self.assertEqual(n[-1],2)
        self.assertAlmostEqual(values['PRB'][-1],.75)
        self.assertEqual(n[1],0)  # December record has expired by June.

    def test_entity_isolation_and_future_perturbation(self):
        d=pd.DataFrame({'Horse':['A','B','A','A','A'],'RaceDate':pd.to_datetime(['2020-01-01','2020-01-01','2020-01-02','2020-01-02','2020-01-03']),'PRB':[1.,0.,.2,.4,.9]})
        a,n=prior_aggregates(d,['Horse'],['PRB'],None,20)
        self.assertTrue(np.isnan(a['PRB'][0]));self.assertTrue(np.isnan(a['PRB'][1]))
        np.testing.assert_allclose(a['PRB'][2:],[1,1,1.6/3])
        d.loc[4,'PRB']=0
        b,_=prior_aggregates(d,['Horse'],['PRB'],None,20)
        np.testing.assert_allclose(a['PRB'],b['PRB'],equal_nan=True)

    def test_last_n_and_calendar_limit_both_apply(self):
        d=pd.DataFrame({'Horse':['A']*4,'RaceDate':pd.to_datetime(['2020-01-01','2020-01-02','2020-01-10','2020-01-11']),'PRB':[1.,0.,.2,np.nan]})
        a,n=prior_aggregates(d,['Horse'],['PRB'],3,2)
        self.assertTrue(np.isnan(a['PRB'][2]));self.assertAlmostEqual(a['PRB'][3],.2)
        np.testing.assert_array_equal(n,[0,1,0,1])

    def test_fractional_odds(self):
        x=fractional_odds(pd.Series(['8/11','0.727272727','evens','2','bad',None]))
        np.testing.assert_allclose(x[:4],[8/11,.727272727,1,2]);self.assertTrue(x[4:].isna().all())

    def test_distance_variants(self):
        x=distance_furlongs(pd.Series(['3m 6f','1m (Str)','1m1f','2m 1½f','6f 110yds','unknown']))
        np.testing.assert_allclose(x[:5],[30,8,9,17.5,6.5]);self.assertTrue(pd.isna(x[5]))

    def test_vectorised_history_matches_independent_reference(self):
        rng=np.random.default_rng(17)
        d=pd.DataFrame({'Horse':rng.choice(['A','B','C'],500),'RaceDate':pd.Timestamp('2020-01-01')+pd.to_timedelta(rng.integers(0,100,500),unit='D'),'PRB':rng.random(500)})
        d=d.sort_values(['RaceDate','Horse'],kind='stable').reset_index(drop=True)
        for days,cap in [(None,20),(7,3),(40,None)]:
            actual,n=prior_aggregates(d,['Horse'],['PRB'],days,cap)
            expected=[]
            counts=[]
            for _,row in d.iterrows():
                prior=d[(d.Horse==row.Horse)&(d.RaceDate<row.RaceDate)]
                if days is not None:prior=prior[prior.RaceDate>=row.RaceDate-pd.Timedelta(days=days)]
                if cap is not None:prior=prior.tail(cap)
                expected.append(prior.PRB.mean());counts.append(len(prior))
            np.testing.assert_allclose(actual['PRB'],expected,atol=1e-6,equal_nan=True)
            np.testing.assert_array_equal(n,counts)

    def test_window_selection_uses_only_tuning_targets(self):
        tune=pd.DataFrame({'segment':['A']*4,'PRB':[0.,1.,0.,1.]})
        predictions={'recent':np.array([0.,1.,0.,1.]),'medium':np.repeat(.5,4),'long':np.array([1.,0.,1.,0.])}
        selection,default=select_windows(tune,predictions)
        self.assertEqual(default,'recent');self.assertEqual(selection.iloc[0].selected_window,'recent')

    def test_rating_baseline_matches_fields_and_averages_ties(self):
        d=pd.DataFrame({'race_key':['A','A','B','B'],'PRB':[1.,0.,0.,1.],'win':[1.,0.,0.,1.],
            'market_share':[.8,.2,.8,.2],'OR':[80.,80.,np.nan,99.]})
        result=metrics(d,np.array([.8,.2,.2,.8]))
        self.assertEqual(result['fully_rated_races'],1)
        self.assertEqual(result['top_OR_win_rate_fully_rated'],.5)
        self.assertEqual(result['model_win_rate_fully_rated'],1.)


class PipelineTests(unittest.TestCase):
    def fixture(self):
        rows=[]
        for day,kind,race in [('2026-01-01','Hist',1),('2026-01-03','Hist',2),('2026-01-05','Today',1)]:
            for i,horse in enumerate(['A','B']):
                rows.append(dict(RaceID=race,Course='Test',RaceDate=pd.Timestamp(day),Time='1200',Race='Handicap',Type=kind,
                    Class='4',AgeLimit='4YO plus',Prize=5000,Run=2,Dist='1m',Going='Good',FPos=str(i+1),TotalBtn=i*2,
                    No=str(i+1),Horse=horse,Draw=i+1,Odds=str(i+1),Age='4',Weight=str(130+i),Favs='Fav' if i==0 else None,
                    Aid=None,Trainer='Trainer',Jockey='Jockey '+horse,Allow=None,OR=80+i,Days=None,
                    **{'Race Type + Handicap':'Flat Handicap','Race Group':'Fh','PRB':float(1-i),'Places':1,'DistGroup':'Mile'}))
        return pd.DataFrame(rows)

    def load(self,raw):
        with patch('horse_index.pd.read_parquet',return_value=raw.copy()):return load_data('fixture','2026-01-05')

    def test_today_outcomes_and_odds_cannot_enter_index_features(self):
        raw=self.fixture();d,_=self.load(raw);x,_,_=make_features(d,'recent')
        raw.loc[raw.Type.eq('Today'),['PRB','FPos','TotalBtn','Odds']]=[.1,'99',999,'999']
        changed,_=self.load(raw);xx,_,_=make_features(changed,'recent')
        pd.testing.assert_frame_equal(x,xx)
        self.assertTrue(changed.loc[changed.Type.eq('Today'),['PRB','FPos','TotalBtn']].isna().all().all())
        self.assertEqual(d.loc[d.Type.eq('Today'),'rest_days'].tolist(),[2.,2.])

    def test_recent_test_year_results_update_later_form_only(self):
        # The fixed model cutoff is before these races. A later race must still
        # receive earlier test-year results, for horse and shared connections.
        raw=self.fixture();d,_=self.load(raw);before,_,_=make_features(d,'recent')
        changed=raw.copy()
        day=changed.RaceDate.eq(pd.Timestamp('2026-01-03'))
        changed.loc[day,'PRB']=.25
        dd,_=self.load(changed);after,_,_=make_features(dd,'recent')
        past=d.RaceDate.le(pd.Timestamp('2026-01-03'))
        pd.testing.assert_frame_equal(before.loc[past],after.loc[past])
        today=d.Type.eq('Today')
        for col in ['horse_PRB','trainer_PRB','jockey_PRB','horse_trainer_PRB','horse_jockey_PRB','trainer_jockey_PRB']:
            self.assertFalse(before.loc[today,col].equals(after.loc[today,col]),col)
        self.assertEqual(after.loc[today,'horse_n'].tolist(),[2.,2.])
        self.assertEqual(after.loc[today,'rest_days'].tolist(),[2.,2.])

    def test_conflicting_duplicate_quarantines_entire_race(self):
        raw=self.fixture();conflict=raw.iloc[[0]].copy();conflict['FPos']='2'
        d,audit=self.load(pd.concat([raw,conflict],ignore_index=True))
        self.assertEqual(audit['conflicting_duplicate_races_removed'],1)
        self.assertFalse(d.RaceDate.eq(pd.Timestamp('2026-01-01')).any())

    def test_as_of_mismatch_is_rejected(self):
        with patch('horse_index.pd.read_parquet',return_value=self.fixture()):
            with self.assertRaisesRegex(ValueError,'not requested'):load_data('fixture','2026-01-06')

    def test_missing_long_distance_group_is_recovered(self):
        raw=self.fixture();raw['Dist']='3m 2f';raw['DistGroup']=None
        d,audit=self.load(raw)
        self.assertTrue(d.DistGroup.eq('Long3m').all())
        self.assertTrue(d.DistGroup_inferred.all())
        self.assertEqual(audit['distance_bands_inferred_today'],2)

    def test_model_checkpoint_retains_predictions_and_importance(self):
        x=pd.DataFrame({'rating':[70.,80.,90.,75.,85.,95.],'horse':['A','B','C','A','B','C']})
        m=model(5,1);m.fit(x,[.1,.5,.9,.2,.6,1.],cat_features=['horse'])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'model.cbm';save_model(m,path,'fixture')
            self.assertTrue(reusable_model(path,'fixture'));self.assertFalse(reusable_model(path,'different-data'))
            restored=CatBoostRegressor();restored.load_model(str(path))
            np.testing.assert_allclose(m.predict(x),restored.predict(x))
            self.assertEqual(len(restored.get_feature_importance(type='PredictionValuesChange')),len(x.columns))


if __name__=='__main__':
    unittest.main()
