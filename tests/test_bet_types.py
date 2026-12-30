import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bet_types import odds_band,eligible_history,summary,qualifies,learn_rules,confirm_rules,build_policy
from success_report import settle_selections
from test_success import race,combine


def cash_sample(year=2024,losing=False):
    n=400;win=np.arange(n)%(4 if losing else 2)==0
    profit=np.where(win,2.,-1.)
    return pd.DataFrame(dict(race_key=[f'r{i:04}' for i in range(n)],Horse='Horse',race_type='Flat',handicap_type='Handicap',
        RaceDate=[f'{year}-{month:02}-03' for month in [1,4,7,10] for _ in range(100)],Time='1200',
        Index=70.,Factors_in_favour=10,odds_fractional=2.,settled_bets=1,Run=8,Places=3,paid_places=3,place_fraction=.2,
        strategy_stake=1.,strategy_return=1.+profit,strategy_profit=profit,win=win.astype(int),placed=0,
        win_stake=1.,win_return=1.+profit,place_stake=0.,place_return=0.))


class BetTypeTests(unittest.TestCase):
    def test_band_boundaries(self):
        self.assertEqual([odds_band(v) for v in [np.nan,-1,0,.01,4.999,5,12,12.0001,100]],
            ['','','','win','win','mid_ew','mid_ew','long_ew','long_ew'])

    def test_ew_requires_real_standard_place_terms(self):
        predictions,history=combine(race('valid',6.),race('under_five',6.,runners=4),race('nonstandard',6.,places=4),race('win_under_five',2.,runners=4))
        top,_=settle_selections(predictions,history)
        ew=eligible_history(top,'mid_ew');self.assertEqual(ew.race_key.tolist(),['valid'])
        self.assertAlmostEqual(ew.strategy_stake.iloc[0],1.)
        self.assertAlmostEqual(ew.win_stake.iloc[0],.5);self.assertAlmostEqual(ew.place_stake.iloc[0],.5)
        self.assertAlmostEqual(ew.strategy_return.iloc[0],4.6)
        self.assertEqual(eligible_history(top,'win').race_key.tolist(),['win_under_five'])
        top.loc[top.race_key.eq('valid'),'Places']=np.nan
        self.assertTrue(eligible_history(top,'mid_ew').empty)

    def test_statistics_and_bootstrap_are_reproducible(self):
        frame=cash_sample();a=summary(frame,bootstrap=True);b=summary(frame,bootstrap=True)
        self.assertEqual(a,b);self.assertEqual(a['n'],400);self.assertAlmostEqual(a['roi'],50.)
        self.assertEqual(a['positive_quarters'],4);self.assertTrue(qualifies(a,'win'))
        self.assertGreater(a['adjusted_lower'],0);self.assertEqual(a['longest_nonprofit_run'],1)

    def test_sparse_unstable_or_single_jackpot_not_qualified(self):
        self.assertFalse(qualifies(summary(cash_sample().iloc[:150]),'win'))
        frame=cash_sample();frame.loc[:199,'strategy_profit']=-1
        self.assertFalse(qualifies(summary(frame),'win'))
        frame=cash_sample();frame['strategy_profit']=-1;frame.loc[0,'strategy_profit']=500
        self.assertFalse(qualifies(summary(frame),'win'))

    def test_confirmation_does_not_retune_development_thresholds(self):
        rules=learn_rules(cash_sample());original=copy.deepcopy(rules)
        self.assertEqual(len(rules),1)
        self.assertTrue(all((r['index_min'],r['yes_min'])==(70,10) for r in rules))
        result=confirm_rules(rules,cash_sample(2025,losing=True))
        self.assertTrue(all(not r['active'] for r in result));self.assertEqual(rules,original)
        result=confirm_rules(rules,cash_sample(2025))
        self.assertTrue(all(r['active'] and r['stronger'] for r in result))

    def test_policy_qualifies_subgroups_without_pooling_and_caches(self):
        report=dict(tuning_start='2024-01-01',tuning_end='2024-12-31',test_start='2025-01-01',test_end='2025-12-31')
        development=cash_sample();confirmation=cash_sample(2025)
        for year,frame in [(2024,development),(2025,confirmation)]:
            losing=pd.concat([cash_sample(year,losing=True).assign(race_type='Chase',race_key=lambda f:'losing'+str(k)+f.race_key) for k in range(10)],ignore_index=True)
            if year==2024:development=pd.concat([frame,losing],ignore_index=True)
            else:confirmation=pd.concat([frame,losing],ignore_index=True)
        yes=development[['race_key','Horse','Factors_in_favour']]
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);(out/'tables').mkdir()
            for phase in ['tune','test']:(out/('tables/'+phase+'_predictions.csv.gz')).write_bytes(phase.encode())
            with patch('bet_types._load_top',side_effect=[development,confirmation]):
                policy=build_policy(out,pd.DataFrame(),report,yes,yes,'history')
            win=next(b for b in policy['bands'] if b['key']=='win')
            self.assertTrue(win['active']);self.assertTrue(policy['rules'][0]['stronger']);self.assertEqual(win['active_rules'],1)
            self.assertEqual(win['qualified_confirmation']['n'],400)
            self.assertFalse(policy['pooling_allowed'])
            self.assertEqual(len(policy['strata']),6)
            self.assertEqual(win['confirmation_baseline']['n'],4400)
            self.assertLess(win['confirmation_baseline']['roi'],0)
            self.assertTrue(next(g for g in policy['race_eligibility'] if g['race_type']=='Flat')['eligible'])
            self.assertFalse(next(g for g in policy['race_eligibility'] if g['race_type']=='Chase')['eligible'])
            self.assertTrue(all(not b['active'] for b in policy['bands'] if b['key']!='win'))
            with patch('bet_types._load_top',side_effect=AssertionError('Unchanged history recalculated policy')):
                self.assertEqual(build_policy(out,pd.DataFrame(),report,yes,yes,'history'),policy)
            self.assertEqual(len(pd.read_csv(out/'tables/bet_type_performance.csv')),12)
            self.assertTrue(json.loads((out/'tables/bet_type_policy.json').read_text())['qualification_uses_test'])


if __name__=='__main__':unittest.main()
