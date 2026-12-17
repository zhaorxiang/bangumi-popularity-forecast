import unittest
import numpy as np
from evaluate_hit_actions import interval_action

class FixedToleranceActionTests(unittest.TestCase):
    def test_interval_action_can_differ_from_median(self):
        x=np.array([[6.]*4+[7.]*3+[8.]*4])
        point=interval_action(x,np.array([7.]))[0]
        self.assertEqual(point,6.5)
        self.assertGreater(np.mean(abs(x[0]-point)<=.5),np.mean(abs(x[0]-np.median(x[0]))<=.5))
    def test_exact_baseline_on_constant_samples(self):
        np.testing.assert_equal(interval_action(np.full((2,200),7.),np.array([7.,7.])),[7.,7.])
    def test_actions_respect_rating_bounds(self):
        point=interval_action(np.array([[1.,1.,1.1],[9.9,10.,10.]]),np.array([1.,10.]))
        np.testing.assert_equal(point,[1.,10.])

if __name__=='__main__':unittest.main()
