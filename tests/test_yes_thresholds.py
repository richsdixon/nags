import unittest

import numpy as np
import pandas as pd

from yes_thresholds import calibrated_mask, fit_thresholds, threshold_values


class RelativeYesTests(unittest.TestCase):
    def test_factor_scale_floor_support_and_development_cutoff(self):
        frame=pd.DataFrame({'RaceDate':pd.Timestamp('2025-11-01'),'reserve':False},index=range(240))
        factors=['Form','Race conditions']
        windows=['recent']*220+['medium']*20
        effects=np.column_stack([np.arange(1,241)/100,np.full(240,.05)])
        support=np.full((240,2),5)
        support[219,0]=0
        reliable={(w,f):True for w in windows for f in factors}
        report={'tuning_start':'2024-12-28','tuning_end':'2025-12-27','test_start':'2025-12-28'}
        policy=fit_thresholds(frame,windows,factors,effects,support,reliable,report)
        self.assertAlmostEqual(threshold_values(policy,['recent'],'Form')[0],np.quantile(effects[:219,0],.50))
        self.assertGreater(threshold_values(policy,['medium'],'Form')[0],1)
        self.assertEqual(threshold_values(policy,['recent'],'Race conditions')[0],.1)
        result=calibrated_mask(frame.iloc[:3],'Form',[1.5,1.75,3],[3,3,0],[True]*3,[1.75]*3)
        np.testing.assert_array_equal(result,[False,False,False])
        frame.loc[0,'RaceDate']=pd.Timestamp(report['test_start'])
        with self.assertRaises(ValueError):
            fit_thresholds(frame,windows,factors,effects,support,reliable,report)
