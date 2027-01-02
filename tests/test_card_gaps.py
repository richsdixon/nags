import unittest

import pandas as pd

from card_gaps import add_index_gaps


class CardGapTests(unittest.TestCase):
    def test_leader_place_cutoff_and_bookmaker_places(self):
        rows = pd.DataFrame([
            {'race_key': 'r', 'Horse': 'A', 'Index': 80., 'Rank': 1, 'Places': 2, 'reserve': False},
            {'race_key': 'r', 'Horse': 'B', 'Index': 70., 'Rank': 2, 'Places': 2, 'reserve': False},
            {'race_key': 'r', 'Horse': 'C', 'Index': 60., 'Rank': 3, 'Places': 2, 'reserve': False},
            {'race_key': 'r', 'Horse': 'D', 'Index': 50., 'Rank': 4, 'Places': 2, 'reserve': False},
            {'race_key': 'r', 'Horse': 'Reserve', 'Index': 90., 'Rank': pd.NA, 'Places': 2, 'reserve': True},
        ])
        tote = add_index_gaps(rows).set_index('Horse')
        self.assertEqual(tote.loc['A', 'Gw'], 10)
        self.assertEqual(tote.loc['A', 'Gp'], 20)
        self.assertEqual(tote.loc['B', 'Gp'], 10)
        self.assertTrue(pd.isna(tote.loc['C', 'Gp']))
        self.assertTrue(pd.isna(tote.loc['Reserve', 'Gw']))
        self.assertTrue(pd.isna(tote.loc['Reserve', 'Gp']))
        offered = rows.copy()
        offered['Places'] = 3
        sky = add_index_gaps(offered).set_index('Horse')
        self.assertEqual(sky.loc['A', 'Gp'], 30)
        self.assertEqual(sky.loc['B', 'Gp'], 20)
        self.assertEqual(sky.loc['C', 'Gp'], 10)
        self.assertTrue(pd.isna(sky.loc['D', 'Gp']))

    def test_ties_and_no_outside_runner(self):
        rows = pd.DataFrame([
            {'race_key': 'tie', 'Horse': 'A', 'Index': 80., 'Rank': 1, 'Places': 2, 'reserve': False},
            {'race_key': 'tie', 'Horse': 'B', 'Index': 80., 'Rank': 1, 'Places': 2, 'reserve': False},
            {'race_key': 'tie', 'Horse': 'C', 'Index': 70., 'Rank': 3, 'Places': 2, 'reserve': False},
        ])
        scored = add_index_gaps(rows)
        self.assertEqual(scored.Gw.iloc[0], 0)
        self.assertEqual(scored.Gw.iloc[1], 0)
        self.assertEqual(scored.Gp.iloc[0], 10)
        self.assertEqual(scored.Gp.iloc[1], 10)
        rows['Places'] = 3
        self.assertTrue(add_index_gaps(rows).Gp.isna().all())
        boundary = pd.DataFrame([
            {'race_key': 'boundary', 'Horse': 'A', 'Index': 80., 'Rank': 1, 'Places': 2, 'reserve': False},
            {'race_key': 'boundary', 'Horse': 'B', 'Index': 70., 'Rank': 2, 'Places': 2, 'reserve': False},
            {'race_key': 'boundary', 'Horse': 'C', 'Index': 70., 'Rank': 2, 'Places': 2, 'reserve': False},
            {'race_key': 'boundary', 'Horse': 'D', 'Index': 60., 'Rank': 4, 'Places': 2, 'reserve': False},
        ])
        placed = add_index_gaps(boundary)
        self.assertEqual(placed.loc[placed.Horse.eq('C'), 'Gp'].iloc[0], 0)


if __name__ == '__main__':
    unittest.main()
