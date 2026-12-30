import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from candidates import mark_top_picks,add_candidates,write_candidates
from bet_types import BANDS


def policy():
    rules=[dict(id=b['key'],band=b['key'],active=True,stronger=False,race_type='Flat',handicap_type='Handicap',
        index_min=70,yes_min=10,confirmation=dict(roi=5.,n=250,adjusted_lower=-1.)) for b in BANDS]
    return dict(signature='policy',development_start='2024-01-01',development_end='2024-12-31',
        confirmation_start='2025-01-01',confirmation_end='2025-12-31',bands=[dict(b,active=True) for b in BANDS],rules=rules)


class CandidateTests(unittest.TestCase):
    def runners(self):
        return pd.DataFrame({'race_key':['a','a','a','b','b','c','c'],'Horse':['Z','A','Reserve','B','Rival B','C','Rival C'],
            'reserve':[False,False,True,False,False,False,False],'Index':[73.24,73.24,99.,80.,70.,75.,65.],
            'Factors_in_favour':[12,12,12,10,8,11,8],'Course':['Course']*7,'Time':[1200,1200,1200,1300,1300,1400,1400],
            'odds_fractional':[3.,3.,3.,3.,4.,3.,3.],'Places':[1]*7,
            'Race Type + Handicap':['Flat Handicap']*7,'Race Group':['Fh']*7})

    def top(self):return mark_top_picks(self.runners(),[.73245,.73244,.99,.8,.7,.75,.65])

    def test_only_raw_leaders_not_reserves_or_rounded_ties(self):
        result=add_candidates(self.top(),policy())
        self.assertEqual(result.Is_candidate.tolist(),[True,False,False,True,False,True,False])
        self.assertEqual(result.loc[result.Is_candidate].sort_values('Candidate_global_rank').Horse.tolist(),['B','C','Z'])
        self.assertEqual(result.loc[0,'Candidate_index_lead'],0.)

    def test_thresholds_inclusive_and_missing_odds_excluded(self):
        frame=self.top();frame.loc[0,['Index','Factors_in_favour']]=[70.,10.];frame.loc[1,'Index']=69.
        self.assertTrue(add_candidates(frame,policy()).Is_candidate.iloc[0])
        frame.loc[0,'odds_fractional']=np.nan
        self.assertFalse(add_candidates(frame,policy()).Is_candidate.iloc[0])

    def test_stronger_evidence_before_model_index(self):
        p=policy();p['rules'].append(dict(p['rules'][0],id='stronger',stronger=True,index_min=73,yes_min=12,confirmation=dict(roi=8.,n=300,adjusted_lower=1.)))
        result=add_candidates(self.top(),p)
        self.assertEqual(result.loc[result.Is_candidate].sort_values('Candidate_global_rank').Horse.tolist(),['Z','B','C'])
        self.assertEqual(result.Candidate_evidence.iloc[0],'stronger')

    def test_each_way_requires_five_active_runners_and_verified_places(self):
        frame=self.top();frame.loc[0,'odds_fractional']=5.
        self.assertFalse(add_candidates(frame,policy()).Is_candidate.iloc[0])
        extra=pd.concat([frame.iloc[[1]].assign(Horse='Extra '+str(i)) for i in range(3)],ignore_index=True)
        frame=pd.concat([frame,extra],ignore_index=True);frame.loc[frame.race_key.eq('a'),'Places']=2
        result=add_candidates(frame,policy());self.assertTrue(result.Is_candidate.iloc[0]);self.assertEqual(result.Candidate_band.iloc[0],'mid_ew')
        frame.loc[frame.race_key.eq('a'),'Places']=3
        self.assertFalse(add_candidates(frame,policy()).Is_candidate.iloc[0])

    def test_band_and_rule_must_both_qualify(self):
        p=policy();p['bands'][0]['active']=False
        self.assertFalse(add_candidates(self.top(),p).Is_candidate.any())
        p=policy()
        for r in p['rules']:r['active']=False
        self.assertFalse(add_candidates(self.top(),p).Is_candidate.any())

    def test_no_promotion_of_other_horse_and_exact_ties_by_name(self):
        frame=mark_top_picks(self.runners(),[.73245,.73245,.99,.8,.7,.75,.65])
        self.assertTrue(frame.Is_top_pick.iloc[1]);self.assertFalse(frame.Is_top_pick.iloc[0])
        frame.loc[1,'odds_fractional']=np.nan
        result=add_candidates(frame,policy());self.assertFalse(result.Is_candidate.iloc[0]);self.assertFalse(result.Is_candidate.iloc[1])

    def test_exports_and_date_separation(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);(out/'tables').mkdir()
            result,summary=write_candidates(out,self.top(),policy(),{})
            self.assertEqual(summary['count'],3);self.assertFalse(summary['thresholds_use_test']);self.assertTrue(summary['qualification_uses_test'])
            self.assertEqual(pd.read_csv(out/'tables/candidates.csv').Horse.tolist(),['B','C','Z'])
            p=policy();p['development_end']='2025-01-01'
            with self.assertRaisesRegex(ValueError,'precede'):write_candidates(out,self.top(),p,{})


if __name__=='__main__':unittest.main()
