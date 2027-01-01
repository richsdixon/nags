import unittest

import pandas as pd

from candidate_review import combine_routes, screen, screen_sets
from horse_index import prior_aggregates


class CandidateReviewTests(unittest.TestCase):
    def test_win_and_each_way_can_pick_different_horses_in_three_place_race(self):
        runners = pd.DataFrame({
            'race_key': ['race'] * 8, 'Horse': list('ABCDEFGH'), 'reserve': False,
            'Index': [76, 70, 67, 65, 60, 52, 42, 29],
            'Factors_in_favour': [9, 7, 8, 3, 3, 1, 1, 0],
            'odds_fractional': [2, 4, 16, 12, 14, 20, 33, 50],
            'Places': 3, 'place_fraction': .2,
        })
        runners['raw_prediction'] = runners.Index/100
        _, picks = screen(runners)
        self.assertEqual(picks.set_index('Bet_type').Horse.to_dict(), {'Win': 'A', 'Each-way': 'C'})
        runners.loc[1, ['Index', 'raw_prediction']] = [75, .75]
        _, picks = screen(runners)
        self.assertEqual(picks.set_index('Bet_type').Horse.to_dict(), {'Each-way': 'C'})
        runners['Places'] = 2
        _, picks = screen(runners)
        self.assertTrue(picks.empty)

    def test_each_way_standout_uses_outside_place_rivals_and_separate_support(self):
        runners = pd.DataFrame({
            'race_key':['race']*8, 'Horse':list('ABCDEFGH'), 'reserve':False,
            'Index':[68.75,52.77,48.89,44.80,44.60,43.85,42.99,38.82],
            'Factors_in_favour':[11,5,5,4,6,5,5,5], 'odds_fractional':[10,25,2.25,33,3,12,7,5.5],
            'Places':3, 'place_fraction':.2, 'race_type':'Flat','handicap_type':'Handicap',
        })
        runners['raw_prediction'] = runners.Index/100
        _, regular, standouts = screen_sets(runners)
        row = standouts.iloc[0]
        self.assertEqual((row.Horse,row.Signal,row.Signal_index,row.Signal_yes),('A','Both leads',23.95,5))
        accepted, review = combine_routes(regular,standouts,{}, {})
        self.assertTrue(accepted.empty)
        self.assertEqual(review.Horse.tolist(),['A'])
        accepted, review = combine_routes(regular,standouts,{}, {('Each-way','Flat','Handicap'):{'eligible':True}})
        self.assertEqual(accepted.Horse.tolist(),['A'])
        self.assertTrue(review.empty)

    def test_held_out_results_enter_only_later_form(self):
        rows = pd.DataFrame({'Horse': ['A']*4+['B'], 'RaceDate': pd.to_datetime(
            ['2025-12-26','2025-12-28','2026-03-01','2026-12-30','2026-12-30']),
            'PRB': [.25,.9,.65,None,None]})
        for days in [None,180]:
            history,n = prior_aggregates(rows,['Horse'],['PRB'],days,20)
            self.assertAlmostEqual(history['PRB'][1],.25)
            self.assertAlmostEqual(history['PRB'][2],.575)
            self.assertEqual(n.tolist(), [0,1,2,3 if days is None else 0,0])
            changed = rows.copy()
            changed.loc[1:2,'PRB'] = [0,1]
            other,_ = prior_aggregates(changed,['Horse'],['PRB'],days,20)
            self.assertEqual(history['PRB'][1],other['PRB'][1])
            self.assertNotEqual(history['PRB'][2],other['PRB'][2])
