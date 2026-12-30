import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from factor_rules import yes_mask


class FactorRuleTests(unittest.TestCase):
    def test_strict_effect_validation_support_and_reserve_gates(self):
        frame=pd.DataFrame({'reserve':[False,False,False,True,False]})
        actual=yes_mask(frame,'Trainer',[.11,.1,.3,.4,.5],[20,20,19,100,50],[True,True,True,True,False])
        np.testing.assert_array_equal(actual,[True,False,False,False,False])

    def test_missing_current_measurements_cannot_receive_yes(self):
        for factor,column in [('Rating','OR'),('Weight','Weight'),('Age','Age'),('Draw','Draw'),('Freshness','rest_days')]:
            frame=pd.DataFrame({'reserve':[False,False],column:[np.nan,1.]})
            with self.subTest(factor=factor):
                np.testing.assert_array_equal(yes_mask(frame,factor,[.5,.5],[100,100],True),[False,True])

    def test_families_without_context_minimum_accept_zero_support(self):
        frame=pd.DataFrame({'reserve':[False]})
        np.testing.assert_array_equal(yes_mask(frame,'Race conditions',[.11],[0],True),[True])





class EvidenceGateTests(unittest.TestCase):
    def fixture(self):
        return pd.DataFrame([dict(window='recent',factor='Form',phase=phase,positive_evidence=True,
            validation_start=begin,validation_end=end,model_training_end='2023-12-31')
            for phase,begin,end in [('pretest_h1','2024-01-01','2024-06-30'),('pretest_h2','2024-07-01','2024-12-31')]])

    def test_both_pretest_halves_required(self):
        from factor_rules import evidence_gate
        data=self.fixture()
        self.assertTrue(evidence_gate(data,'2025-01-01')[('recent','Form')])
        self.assertFalse(evidence_gate(data.iloc[:1],'2025-01-01')[('recent','Form')])
        data.loc[1,'positive_evidence']=False
        self.assertFalse(evidence_gate(data,'2025-01-01')[('recent','Form')])

    def test_test_year_or_training_overlap_is_rejected(self):
        from factor_rules import evidence_gate
        for column,value in [('validation_end','2025-01-01'),('phase','test'),('model_training_end','2024-01-01')]:
            data=self.fixture();data.loc[0,column]=value
            with self.subTest(column=column),self.assertRaisesRegex(ValueError,'earlier held-out'):
                evidence_gate(data,'2025-01-01')

if __name__=='__main__':unittest.main()
