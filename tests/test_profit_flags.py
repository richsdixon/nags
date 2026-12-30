import copy
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from profit_flags import period_stats, passes, learn_candidates, confirm_candidates, mark_top_picks, apply_profit_flags


def sample(profit=.2,n=400,year=2024):
    return pd.DataFrame(dict(race_key=['r'+str(i) for i in range(n)],race_type='Flat',handicap_type='Handicap',
        Index=70.,Factors_in_favour=10,settled_bets=1,strategy_stake=1.,strategy_return=1.+profit,strategy_profit=profit,
        RaceDate=[f'{year}-01-03']*(n//2)+[f'{year}-07-03']*(n-n//2)))


class ProfitFlagTests(unittest.TestCase):
    def test_supported_positive_both_halves_qualifies_and_sparse_samples_do_not(self):
        self.assertTrue(passes(period_stats(sample()),'orange'))
        self.assertTrue(passes(period_stats(sample()),'red'))
        self.assertFalse(passes(period_stats(sample(n=50)),'orange'))
        self.assertFalse(passes(period_stats(sample(n=150)),'red'))
        frame=sample();frame.loc[:199,'strategy_profit']=-.1
        self.assertFalse(passes(period_stats(frame),'orange'))

    def test_one_lucky_win_does_not_qualify_for_red(self):
        frame=sample(profit=-1.);frame.loc[0,'strategy_profit']=450.
        self.assertFalse(passes(period_stats(frame),'red'))

    def test_unsettled_bets_do_not_inflate_support(self):
        frame=sample(n=100);frame.loc[:10,'settled_bets']=0
        stats=period_stats(frame);self.assertEqual(stats['n'],89)
        self.assertFalse(passes(stats,'orange'))

    def test_threshold_search_uses_development_and_rejects_failed_test_without_retuning(self):
        candidates,trials=learn_candidates(sample())
        self.assertEqual(len(candidates),2)
        self.assertGreater(trials,1)
        for row in candidates:self.assertEqual((row['index_min'],row['yes_min']),(70,10))
        before=copy.deepcopy(candidates)
        results=confirm_candidates(candidates,sample(profit=-.2,year=2025))
        self.assertTrue(all(not row['active'] for row in results))
        self.assertEqual(candidates,before)
        self.assertEqual([(r['index_min'],r['yes_min']) for r in results],[(70,10),(70,10)])
        results=confirm_candidates(candidates,sample(profit=.3,year=2025))
        self.assertTrue(all(row['active'] for row in results))

    def test_search_adjustment_is_more_conservative(self):
        frame=sample();frame['strategy_profit']=np.tile([-.8,1.2],200)
        self.assertLess(period_stats(frame,1260)['search_lower'],period_stats(frame,1)['search_lower'])

    def runners(self):
        return pd.DataFrame({'race_key':['race']*3,'Horse':['Z','A','Reserve'],'reserve':[False,False,True],
            'Index':[73.24,73.24,99.],'Factors_in_favour':[12,12,12],'odds_fractional':[3.,3.,3.],
            'Race Type + Handicap':['Flat Handicap']*3,'Race Group':['Fh']*3})

    def report(self):
        return {'rules':[dict(tier=tier,active=True,race_type='Flat',handicap_type='Handicap',index_min=70,yes_min=10) for tier in ['orange','red']]}

    def test_only_one_raw_leader_not_rounded_ties_and_red_has_priority(self):
        runners=mark_top_picks(self.runners(),[.73245,.73244,.99])
        self.assertEqual(runners.Is_top_pick.tolist(),[True,False,False])
        flagged=apply_profit_flags(runners,self.report())
        self.assertEqual(flagged.Profit_flag.tolist(),['red','',''])
        self.assertIn('Index >= 70',flagged.Profit_rule.iloc[0])

    def test_exact_raw_ties_use_name_and_missing_odds_do_not_qualify(self):
        runners=mark_top_picks(self.runners(),[.73245,.73245,.99])
        self.assertEqual(runners.Is_top_pick.tolist(),[False,True,False])
        runners.loc[1,'odds_fractional']=np.nan
        self.assertTrue(apply_profit_flags(runners,self.report()).Profit_flag.eq('').all())

    def test_inactive_or_unmatched_rules_do_not_colour_horses(self):
        runners=mark_top_picks(self.runners(),[.73245,.73244,.99]);report=self.report()
        for r in report['rules']:r['active']=False
        self.assertTrue(apply_profit_flags(runners,report).Profit_flag.eq('').all())
        report=self.report()
        for r in report['rules']:r['race_type']='Chase'
        self.assertTrue(apply_profit_flags(runners,report).Profit_flag.eq('').all())


if __name__=='__main__':unittest.main()
