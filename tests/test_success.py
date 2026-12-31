import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from success_report import analyse_success, classify_race, place_terms, price_label, write_success


def race(key='a',odds=6.,runners=8,finish=1,handicap=False,places=None,family='Flat'):
    if places is None:
        places=1 if runners<5 else 2 if runners<8 else 4 if handicap and runners>=16 else 3
    positions=list(range(1,runners+1));positions[0],positions[finish-1]=positions[finish-1],positions[0]
    records=[]
    for i,position in enumerate(positions):
        records.append(dict(race_key=key,Horse=f'Horse {i:02}',predicted_prb=.9 if i==0 else .5-i*.001,
            win=int(position==1),RaceDate='2026-01-02',odds_fractional=odds if i==0 else 9.,
            Type='Hist',FPos=position,Run=runners,Places=places,Class=4,Prize=5000,
            **{'Race Type + Handicap':family+(' Handicap' if handicap else ' Non-Handicap'),
               'Race Group':family[0]+('h' if handicap else 'nh')}))
    data=pd.DataFrame(records)
    return data[['race_key','Horse','predicted_prb','win','RaceDate']],data.drop(columns=['predicted_prb','win','RaceDate'])


def combine(*races):
    return tuple(pd.concat(parts,ignore_index=True) for parts in zip(*races))


class SuccessTests(unittest.TestCase):
    def test_every_observed_price_and_implied_win_rate(self):
        rows,meta,top=analyse_success(*combine(race('a',.5),race('b',2.5),race('c',5.5),race('d',100.)))
        self.assertEqual(list(rows.odds_band),[0,2,5,100])
        self.assertEqual(meta['price_count'],4)
        self.assertEqual(meta['top_index_runners'],meta['test_races'])
        self.assertAlmostEqual(rows.loc[rows.odds_band.eq(5),'expected_win_pct'].iloc[0],100/6.5)
        self.assertEqual(price_label(1.),'Evens');self.assertEqual(price_label(.03030303),'1/33')

    def test_integer_bands_use_lower_inclusive_upper_exclusive_edges(self):
        rows,meta,top=analyse_success(*combine(race('a',.9999),race('b',1.),race('c',1.9999),race('d',2.)))
        self.assertEqual(rows.set_index('odds_band').top_index_runners.to_dict(),{0:1,1:2,2:1})
        self.assertEqual(meta['price_count'],4);self.assertEqual(meta['band_count'],3)
        self.assertAlmostEqual(rows.strategy_return.sum(),top.strategy_return.sum())
        self.assertAlmostEqual(top.loc[top.race_key.eq('c'),'win_return'].iloc[0],2.9999)

    def test_implied_probability_is_mean_at_actual_quotes_within_band(self):
        rows,_,_=analyse_success(*combine(race('a',1.),race('b',1.5),race('c',1.875)))
        self.assertEqual(len(rows),1)
        self.assertAlmostEqual(rows.expected_win_pct.iloc[0],sum(100/(1+value) for value in [1.,1.5,1.875])/3)
        self.assertNotAlmostEqual(rows.expected_win_pct.iloc[0],50.)

    def test_place_chance_uses_source_places_over_runners(self):
        _,_,top=analyse_success(*combine(race('a',runners=8),race('b',runners=16,handicap=True),race('c',runners=7)))
        by=top.set_index('race_key')
        self.assertEqual(by.loc['a','place_chance_pct'],37.5)
        self.assertEqual(by.loc['b','place_chance_pct'],25.)
        self.assertAlmostEqual(by.loc['c','place_chance_pct'],200/7)
        self.assertTrue(top.place_chance_pct.eq(100*top.Places/top.Run).all())

    def test_rank_within_places_includes_every_qualifying_horse(self):
        predictions,history=race()
        predictions.loc[:3,'predicted_prb']=[.9,.8,.7,.6]
        _,meta,selected=analyse_success(predictions,history,rank_mode='within_places')
        self.assertEqual(list(selected.Rank),[1,2,3])
        self.assertEqual(len(selected),3)
        self.assertTrue(selected.Rank.le(selected.Places).all())
        self.assertEqual(meta['totals']['strategy_stake'],3.)
        self.assertEqual(meta['totals']['races'],1)
        self.assertAlmostEqual(meta['totals']['strategy_return'],7.4)
        self.assertEqual(len(analyse_success(predictions,history)[2]),1)

    def test_within_places_uses_card_rounding_and_includes_cutoff_ties(self):
        predictions,history=race()
        predictions.loc[:3,'predicted_prb']=[.9,.800001,.800002,.79999999]
        _,_,selected=analyse_success(predictions,history,rank_mode='within_places')
        self.assertEqual(list(selected.Rank),[1,2,2,2])
        self.assertEqual(len(selected),4)
        self.assertTrue(selected.within_places.eq(1).all())

    def test_within_places_requires_a_supplied_place_count(self):
        predictions,history=race();history['Places']=np.nan
        rows,meta,selected=analyse_success(predictions,history,rank_mode='within_places')
        self.assertTrue(selected.empty);self.assertTrue(rows.empty)
        self.assertEqual(meta['totals']['strategy_stake'],0)
        self.assertEqual(len(analyse_success(predictions,history)[2]),1)

    def test_stakes_are_one_pound_win_or_fifty_pence_each_way(self):
        _,meta,top=analyse_success(*combine(race('a',4.5),race('b',5.),race('c',6.)))
        self.assertEqual(top.set_index('race_key').win_stake.to_dict(),{'a':1.,'b':.5,'c':.5})
        self.assertEqual(top.set_index('race_key').place_stake.to_dict(),{'a':0.,'b':.5,'c':.5})
        self.assertTrue(top.strategy_stake.eq(1.).all())
        self.assertEqual(meta['totals']['strategy_stake'],3.)

    def test_fifth_odds_place_and_both_winning_legs(self):
        _,meta,top=analyse_success(*combine(race('a',6.,finish=2),race('b',6.,finish=1)))
        by=top.set_index('race_key')
        self.assertAlmostEqual(by.loc['a','win_return'],0.)
        self.assertAlmostEqual(by.loc['a','place_return'],1.1)
        self.assertAlmostEqual(by.loc['b','win_return'],3.5)
        self.assertAlmostEqual(by.loc['b','strategy_return'],4.6)
        self.assertAlmostEqual(meta['totals']['strategy_profit_pct'],100*(1.1+4.6-2)/2)

    def test_quarter_odds_and_exact_threshold_rules(self):
        for runners,handicap,places,fraction in [(5,False,2,.25),(7,False,2,.25),(8,False,3,.2),
                (11,True,3,.2),(12,True,3,.25),(15,True,3,.25),(16,True,4,.25),(16,False,3,.2)]:
            with self.subTest(runners=runners,handicap=handicap):
                self.assertEqual(place_terms(runners,places,'Handicap' if handicap else 'Non-Handicap')[:2],(fraction,places))
        _,_,top=analyse_success(*race(odds=6.,runners=6,finish=2))
        self.assertAlmostEqual(top.place_return.iloc[0],1.25)

    def test_small_fields_settle_place_leg_to_win(self):
        _,_,top=analyse_success(*combine(race('a',6.,runners=4,finish=1),race('b',6.,runners=4,finish=2)))
        by=top.set_index('race_key')
        self.assertEqual(by.loc['a','place_terms'],'All to win')
        self.assertEqual(by.loc['a','strategy_return'],7.)
        self.assertEqual(by.loc['b','strategy_return'],0.)

    def test_unknown_nonstandard_terms_are_not_invented(self):
        rows,meta,top=analyse_success(*combine(race('a',6.,runners=12,handicap=True,places=4),race('b',2.,runners=12,handicap=True,places=4)))
        by=top.set_index('race_key')
        self.assertEqual(by.loc['a','strategy_stake'],0.)
        self.assertEqual(by.loc['b','strategy_stake'],1.)
        self.assertEqual(meta['unverified_ew_runners'],1)
        self.assertEqual(meta['totals']['excluded_bets'],1)
        self.assertTrue(np.isnan(place_terms(12,3,'Unknown')[0]))

    def test_dead_heat_win_splits_returned_stake(self):
        predictions,history=race(odds=6.)
        history.loc[1,'FPos']=1;predictions.win=history.FPos.eq(1).astype(int)
        _,_,top=analyse_success(predictions,history)
        self.assertEqual(top.win_credit.iloc[0],.5)
        self.assertAlmostEqual(top.win_return.iloc[0],1.75)
        self.assertAlmostEqual(top.place_return.iloc[0],1.1)
        self.assertAlmostEqual(top.strategy_return.iloc[0],2.85)

    def test_dead_heat_at_place_boundary_shares_available_slot(self):
        predictions,history=race(odds=6.,finish=3)
        history.loc[3,'FPos']=3;predictions.win=history.FPos.eq(1).astype(int)
        _,_,top=analyse_success(predictions,history)
        self.assertEqual(top.place_credit.iloc[0],.5)
        self.assertAlmostEqual(top.place_return.iloc[0],.55)

    def test_one_top_selection_per_race_ignores_price_and_outcome_for_ties(self):
        predictions,history=race(odds=6.)
        predictions.loc[:1,'predicted_prb']=[.800001,.800002]
        rows,meta,top=analyse_success(predictions,history)
        self.assertEqual(len(top),1);self.assertEqual(top.Horse.iloc[0],'Horse 01')
        self.assertEqual(meta['joint_top_races'],1)
        predictions.loc[:1,'predicted_prb']=.8
        first=analyse_success(predictions,history)
        second=analyse_success(predictions.iloc[::-1],history.iloc[::-1])
        self.assertEqual(first[2].Horse.iloc[0],'Horse 00')
        pd.testing.assert_frame_equal(first[0],second[0])

    def test_missing_price_never_promotes_another_runner(self):
        predictions,history=race();history.loc[0,'odds_fractional']=np.nan
        rows,meta,top=analyse_success(predictions,history)
        self.assertTrue(rows.empty);self.assertEqual(top.Horse.iloc[0],'Horse 00')
        self.assertEqual(meta['missing_odds_runners'],1);self.assertEqual(meta['totals']['strategy_stake'],0.)

    def test_incomplete_or_unmatched_history_and_invalid_predictions_fail(self):
        predictions,history=race()
        with self.assertRaisesRegex(ValueError,'matched'):analyse_success(predictions,history.iloc[1:])
        with self.assertRaisesRegex(ValueError,'complete'):analyse_success(predictions.iloc[1:],history)
        with self.assertRaises(pd.errors.MergeError):analyse_success(predictions,pd.concat([history,history.iloc[[0]]]))
        predictions.loc[0,'predicted_prb']=np.nan
        with self.assertRaisesRegex(ValueError,'Invalid'):analyse_success(predictions,history)

    def test_race_categories_preserve_non_handicap_and_other_types(self):
        self.assertEqual(classify_race('Chase Non-Handicap','Cnh'),('Chase','Non-Handicap'))
        self.assertEqual(classify_race('Hurdle Chase','Hnh'),('Hurdle Chase','Non-Handicap'))
        self.assertEqual(classify_race('Flat Handicap','Fh'),('Flat','Handicap'))

    def test_exports_are_repeatable_and_aggregates_match_selection_returns(self):
        predictions,history=combine(race('a',6.,family='Chase',handicap=True),race('b',2.,family='Hurdle'))
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'tables').mkdir();predictions.to_csv(root/'tables/test_predictions.csv.gz',index=False)
            report={'test_start':'2026-01-01','history_end':'2026-01-02'}
            payload=write_success(root,history,report)
            files=[root/'tables'/name for name in ['success_by_odds.csv','success_by_race_type.csv','success_summary.json','test_top_index.csv.gz']]
            before=[hashlib.sha256(p.read_bytes()).hexdigest() for p in files];write_success(root,history,report)
            self.assertEqual(before,[hashlib.sha256(p.read_bytes()).hexdigest() for p in files])
            self.assertEqual(sum(group['totals']['strategy_stake'] for group in payload['groups']),2.)
            self.assertAlmostEqual(sum(row['strategy_return'] for row in payload['rows']),payload['meta']['totals']['strategy_return'])
            packed=payload['observations'];index=packed['columns'].index('Index');chance=packed['columns'].index('place_chance_pct')
            top_flag=packed['columns'].index('top_pick')
            packed_top=[row for row in packed['values'] if row[top_flag]==1]
            self.assertEqual(len(packed_top),2)
            self.assertTrue(all(row[index]==90 for row in packed_top))
            self.assertGreater(len(packed['values']),len(packed_top))
            self.assertTrue(all(row[chance]==37.5 for row in packed['values']))
            with self.assertRaisesRegex(ValueError,'beyond'):write_success(root,history,dict(report,history_end='2026-01-01'))

    def test_yes_rank_uses_index_tiebreak_and_omits_unresolved_boundaries(self):
        predictions,history=combine(race('a',2.,runners=5,places=2),race('b',2.,runners=5,places=2),race('c',2.,runners=5,places=2))
        yes_values={'a':[5,5,4,2,1],'b':[5,5,4,2,1],'c':[5,4,4,2,1]}
        predicted={'a':[.9,.8,.7,.6,.5],'b':[.9,.9,.7,.6,.5],'c':[.9,.8,.8,.6,.5]}
        for key,values in predicted.items():
            predictions.loc[predictions.race_key.eq(key),'predicted_prb']=values
        yes_counts=predictions[['race_key','Horse']].copy()
        yes_counts['Factors_in_favour']=[yes_values[key][int(horse[-2:])] for key,horse in zip(yes_counts.race_key,yes_counts.Horse)]
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'tables').mkdir();predictions.to_csv(root/'tables/test_predictions.csv.gz',index=False)
            payload=write_success(root,history,{'test_start':'2026-01-01','history_end':'2026-01-02'},yes_counts=yes_counts)
            obs=payload['observations'];records=pd.DataFrame(obs['values'],columns=obs['columns'])
            self.assertEqual(records.groupby('race_index').yes_top_pick.sum().tolist(),[1,0,1])
            self.assertEqual(records.groupby('race_index').yes_within_places.sum().tolist(),[2,2,0])
            self.assertEqual(payload['meta']['yes_top_tied_races_excluded'],1)
            self.assertEqual(payload['meta']['yes_place_tied_races_excluded'],1)


if __name__=='__main__':unittest.main()
