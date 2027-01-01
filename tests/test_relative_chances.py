import unittest
import numpy as np
from relative_chances import probabilities

class RelativeChanceTests(unittest.TestCase):
    def test_probabilities_respect_race_and_places(self):
        win,place=probabilities([85,50,40,30,20],2,.04)
        close,_=probabilities([85,80,75,70,65],2,.04)
        self.assertGreater(win[0],close[0])
        self.assertAlmostEqual(win.sum(),1)
        self.assertAlmostEqual(place.sum(),2)
        self.assertTrue(np.all((place>=0)&(place<=1)))
        self.assertTrue(np.all(place+1e-10>=win))
    def test_large_field_and_missing_places(self):
        win,place=probabilities([85,50,40,30,20]+[10]*10,3,.04)
        self.assertAlmostEqual(win.sum(),1)
        self.assertAlmostEqual(place.sum(),3)
        _,missing=probabilities([85,50,40],np.nan,.04)
        self.assertTrue(np.isnan(missing).all())
