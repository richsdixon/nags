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


if __name__=='__main__':unittest.main()
