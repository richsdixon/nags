import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from success_report import COMMON_PRICES, analyse_success, write_success


def fixture():
    records = [
        ('a', 'A', .8, 1, 6.), ('a', 'B', .4, 0, 6.),
        ('b', 'C', .7, 0, 6.), ('b', 'D', .2, 1, 1.),
        ('c', 'E', .9, 1, 1.), ('c', 'F', .3, 0, 6.),
        ('d', 'G', .8, 0, 13/8), ('d', 'H', .4, 1, 2.),
        ('e', 'I', .8, 0, 100.), ('e', 'J', .2, 1, 2.),
    ]
    frame = pd.DataFrame(records, columns=['race_key','Horse','predicted_prb','win','odds_fractional'])
    frame['RaceDate'] = '2026-01-02'
    history = frame[['race_key','Horse','odds_fractional']].assign(Type='Hist')
    return frame.drop(columns='odds_fractional'), history


class SuccessTests(unittest.TestCase):
    def test_exact_prices_counts_and_implied_probability(self):
        predictions, history = fixture()
        rows, meta, top = analyse_success(predictions, history)
        self.assertEqual(list(rows.price), [label for label, _ in COMMON_PRICES])
        six = rows.loc[rows.price.eq('6/1')].iloc[0]
        self.assertEqual((six.top_index_runners, six.wins, six.races), (2, 1, 2))
        self.assertEqual(six.win_pct, 50.)
        self.assertAlmostEqual(six.expected_win_pct, 100/7)
        self.assertAlmostEqual(six.difference_pp, 50-100/7)
        self.assertEqual(meta['test_races'], 5)
        self.assertEqual(len(top), 5)
        self.assertEqual(rows.loc[rows.price.eq('Evens'),'expected_win_pct'].iloc[0], 50)
        self.assertEqual(rows.loc[rows.price.eq('6/4'),'expected_win_pct'].iloc[0], 40)
        self.assertAlmostEqual(rows.loc[rows.price.eq('13/8'),'expected_win_pct'].iloc[0], 100/(1+13/8))

    def test_zero_wins_are_distinct_from_no_observations(self):
        rows, _, _ = analyse_success(*fixture())
        long = rows.loc[rows.price.eq('100/1')].iloc[0]
        empty = rows.loc[rows.price.eq('50/1')].iloc[0]
        self.assertEqual(long.win_pct, 0)
        self.assertEqual(long['sample'], 'Small sample')
        self.assertTrue(pd.isna(empty.win_pct))
        self.assertEqual(empty['sample'], 'No runners')
        self.assertAlmostEqual(empty.expected_win_pct, 100/51)

    def test_joint_top_uses_displayed_index_and_is_order_independent(self):
        predictions, history = fixture()
        predictions.loc[predictions.race_key.eq('a'), 'predicted_prb'] = [.800001, .800002]
        rows, meta, top = analyse_success(predictions, history)
        self.assertEqual(len(top.loc[top.race_key.eq('a')]), 2)
        self.assertEqual(meta['joint_top_races'], 1)
        self.assertEqual(rows.loc[rows.price.eq('6/1'),'top_index_runners'].iloc[0], 3)
        shuffled, shuffled_meta, _ = analyse_success(predictions.iloc[::-1], history.iloc[::-1])
        pd.testing.assert_frame_equal(rows, shuffled)
        self.assertEqual(meta, shuffled_meta)

    def test_missing_top_price_never_promotes_a_lower_rank(self):
        predictions, history = fixture()
        history.loc[history.Horse.eq('A'), 'odds_fractional'] = np.nan
        rows, meta, top = analyse_success(predictions, history)
        self.assertEqual(meta['missing_odds_runners'], 1)
        self.assertEqual(rows.loc[rows.price.eq('6/1'),'top_index_runners'].iloc[0], 1)
        self.assertNotIn('B', set(top.Horse))

    def test_nearby_prices_are_not_bucketed_and_today_cannot_supply_test_odds(self):
        predictions, history = fixture()
        history.loc[history.Horse.eq('A'), 'odds_fractional'] = 6.01
        rows, meta, _ = analyse_success(predictions, history)
        self.assertEqual(meta['other_price_runners'], 1)
        self.assertEqual(rows.loc[rows.price.eq('6/1'),'top_index_runners'].iloc[0], 1)
        history.loc[history.Horse.eq('A'), 'Type'] = 'Today'
        with self.assertRaisesRegex(ValueError, 'matched'):
            analyse_success(predictions, history)

    def test_missing_or_duplicate_join_keys_and_invalid_predictions_fail(self):
        predictions, history = fixture()
        with self.assertRaisesRegex(ValueError, 'matched'):
            analyse_success(predictions, history.iloc[1:])
        with self.assertRaises(pd.errors.MergeError):
            analyse_success(predictions, pd.concat([history, history.iloc[[0]]]))
        predictions.loc[0,'predicted_prb'] = np.nan
        with self.assertRaisesRegex(ValueError, 'Invalid'):
            analyse_success(predictions, history)

    def test_export_is_repeatable_and_uses_only_frozen_test_period(self):
        predictions, history = fixture()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp);(root/'tables').mkdir()
            predictions.to_csv(root/'tables/test_predictions.csv.gz', index=False)
            report = {'test_start':'2026-01-01', 'history_end':'2026-01-02'}
            write_success(root, history, report)
            files = [root/'tables'/name for name in ['success_by_odds.csv','success_summary.json','test_top_index.csv.gz']]
            before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in files]
            write_success(root, history, report)
            self.assertEqual(before, [hashlib.sha256(p.read_bytes()).hexdigest() for p in files])
            payload = json.loads((root/'tables/success_summary.json').read_text())
            self.assertIsNone(next(row for row in payload['rows'] if row['price']=='50/1')['win_pct'])
            with self.assertRaisesRegex(ValueError, 'beyond'):
                write_success(root, history, dict(report, history_end='2026-01-01'))


if __name__ == '__main__':
    unittest.main()
