import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from candidates import mark_top_picks,add_candidates,write_candidates


class CandidateTests(unittest.TestCase):
    def rules(self):
        return pd.DataFrame([dict(race_type='Flat',handicap_type='Handicap',index_min=70,yes_min=10,development_end='2024-12-31')])

    def runners(self):
        return pd.DataFrame({'race_key':['a','a','a','b','b','c','c'],
            'Horse':['Z','A','Reserve','B','Rival B','C','Rival C'],'reserve':[False,False,True,False,False,False,False],
            'Index':[73.24,73.24,99.,80.,70.,75.,65.],'Factors_in_favour':[12,12,12,10,8,9,8],
            'Course':['Course']*7,'Time':[1200,1200,1200,1300,1300,1400,1400],
            'odds_fractional':[np.nan,3.,3.,3.,4.,2.,3.],
            'Race Type + Handicap':['Flat Handicap']*7,'Race Group':['Fh']*7})

    def top(self):
        return mark_top_picks(self.runners(),[.73245,.73244,.99,.8,.7,.75,.65])

    def test_raw_leader_not_rounded_ties_or_reserves(self):
        frame=self.top();self.assertEqual(frame.Is_top_pick.tolist(),[True,False,False,True,False,True,False])
        frame=add_candidates(frame,self.rules())
        self.assertEqual(frame.Is_candidate.tolist(),[True,False,False,True,False,False,False])
        self.assertEqual(frame.loc[frame.Is_candidate].sort_values('Candidate_rank').Horse.tolist(),['B','Z'])
        self.assertEqual(frame.loc[0,'Candidate_index_lead'],0.)

    def test_both_thresholds_inclusive_and_odds_not_required(self):
        frame=self.top();frame.loc[0,['Index','Factors_in_favour']]=[70.,10.]
        frame.loc[1,'Index']=69.
        result=add_candidates(frame,self.rules())
        self.assertTrue(result.Is_candidate.iloc[0])
        frame.loc[0,'Factors_in_favour']=9
        self.assertFalse(add_candidates(frame,self.rules()).Is_candidate.iloc[0])

    def test_missing_group_has_no_candidate(self):
        frame=self.top();frame.loc[0,'Race Type + Handicap']='Chase Handicap'
        self.assertFalse(add_candidates(frame,self.rules()).Is_candidate.iloc[0])

    def test_strength_order_uses_yes_then_lead_for_index_ties(self):
        frame=self.top();frame.loc[[0,3,5],'Index']=80.;frame.loc[[0,3,5],'Factors_in_favour']=12
        # B's lead is 10; C's is 15; Z's is 6.76.
        result=add_candidates(frame,self.rules())
        self.assertEqual(result.loc[result.Is_candidate].sort_values('Candidate_rank').Horse.tolist(),['C','B','Z'])
        frame.loc[3,'Factors_in_favour']=13
        result=add_candidates(frame,self.rules())
        self.assertEqual(result.loc[result.Is_candidate].sort_values('Candidate_rank').Horse.tolist(),['B','C','Z'])

    def test_single_runner_and_all_reserves_do_not_qualify(self):
        frame=self.top().iloc[[0,2]].copy()
        self.assertFalse(add_candidates(frame,self.rules()).Is_candidate.any())
        frame['reserve']=True
        self.assertFalse(mark_top_picks(frame,[.8,.9]).Is_top_pick.any())

    def test_exact_prediction_ties_use_horse_name(self):
        frame=mark_top_picks(self.runners(),[.73245,.73245,.99,.8,.7,.75,.65])
        self.assertFalse(frame.Is_top_pick.iloc[0]);self.assertTrue(frame.Is_top_pick.iloc[1])

    def test_duplicate_rules_rejected(self):
        with self.assertRaisesRegex(ValueError,'Duplicate'):
            add_candidates(self.top(),pd.concat([self.rules(),self.rules()],ignore_index=True))

    def test_exports_and_date_separation(self):
        report=dict(tuning_start='2024-01-01',tuning_end='2024-12-31',test_start='2025-01-01')
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);(out/'tables').mkdir()
            result,summary=write_candidates(out,self.top(),self.rules(),report)
            self.assertEqual(summary['count'],2);self.assertFalse(summary['thresholds_use_test'])
            self.assertEqual(pd.read_csv(out/'tables/candidates.csv').Horse.tolist(),['B','Z'])
            rules=self.rules();rules.loc[0,'development_end']='2025-01-01'
            with self.assertRaisesRegex(ValueError,'before'):
                write_candidates(out,self.top(),rules,report)


if __name__=='__main__':unittest.main()
