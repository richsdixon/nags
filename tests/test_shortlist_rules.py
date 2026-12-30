import copy
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from shortlist_rules import write_shortlist_rules, evaluate_shortlist
from about_guide import shortlist_guide
from test_success import race, combine


class ShortlistSeparationTests(unittest.TestCase):
    def fixture(self):
        predictions,history=combine(*(race('race'+str(i),odds=2.) for i in range(120)))
        predictions['RaceDate']='2024-04-01'
        counts=predictions[['race_key','Horse']].copy()
        counts['Factors_in_favour']=[8+(i//8)%4 for i in range(len(counts))]
        predictions.loc[predictions.Horse.eq('Horse 00'),'predicted_prb']=[.60+i*.002 for i in range(120)]
        return predictions,history,counts

    def test_thresholds_ignore_test_predictions_and_outcomes(self):
        predictions,history,counts=self.fixture()
        report={'tuning_start':'2024-01-01','test_start':'2025-01-01'}
        future,history_future=race('future',finish=8)
        future['RaceDate']='2025-07-01'
        all_history=pd.concat([history,history_future],ignore_index=True)
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);(out/'tables').mkdir()
            predictions.to_csv(out/'tables/tune_predictions.csv.gz',index=False)
            future.to_csv(out/'tables/test_predictions.csv.gz',index=False)
            first=write_shortlist_rules(out,all_history,report,counts)
            self.assertEqual(len(first),1)
            self.assertEqual(first.iloc[0].index_min,78)
            self.assertEqual(first.iloc[0].yes_min,11)
            all_history.loc[all_history.race_key.eq('future'),'FPos']=1
            future['predicted_prb']=0.
            future.to_csv(out/'tables/test_predictions.csv.gz',index=False)
            second=write_shortlist_rules(out,all_history,report,counts)
            pd.testing.assert_frame_equal(first,second)
            predictions.loc[0,'RaceDate']='2025-01-01'
            predictions.to_csv(out/'tables/tune_predictions.csv.gz',index=False)
            with self.assertRaisesRegex(ValueError,'precede'):
                write_shortlist_rules(out,all_history,report,counts)

    def test_test_results_do_not_change_about_thresholds(self):
        rule=dict(race_type='Flat',handicap_type='Handicap',index_min=67,yes_min=10,
            development_top_picks=1000,development_matches=100,development_end='2024-12-31')
        meta=dict(development_start='2024-01-01',development_end='2024-12-31',test_start='2025-01-01',test_end='2025-12-31',shortlist_rules=[rule])
        data={'meta':meta,'observations':{'columns':['Index'],'values':[[99]]}}
        first=shortlist_guide(data)
        changed=copy.deepcopy(data);changed['observations']['values']=[[1],[100]]
        self.assertEqual(shortlist_guide(changed),first)
        self.assertIn('Development matches / total',first)
        self.assertIn('>67</td>',first)

    def test_evaluation_rejects_test_informed_thresholds(self):
        bad=pd.DataFrame([dict(development_end='2025-01-01')])
        with self.assertRaisesRegex(ValueError,'before'):
            evaluate_shortlist(pd.DataFrame(),bad,'2025-01-01')


if __name__=='__main__':unittest.main()
