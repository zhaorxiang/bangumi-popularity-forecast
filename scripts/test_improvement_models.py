"""Check denoising algebra, baseline initialization and unavailable-score handling."""
import unittest
import numpy as np
import torch
from improvement_models import velocity_target,to_clean,PointModel,arrays


class ImprovementChecks(unittest.TestCase):
    def test_v_and_epsilon_recover_identical_clean_target(self):
        torch.manual_seed(17);x=torch.randn(20,1);noise=torch.randn_like(x)
        bar=torch.linspace(.001,.999,20)[:,None]
        z=torch.sqrt(bar)*x+torch.sqrt(1-bar)*noise
        v=velocity_target(x,noise,bar)
        torch.testing.assert_close(to_clean(z,v,bar,'v'),x,atol=1e-6,rtol=1e-6)
        torch.testing.assert_close(to_clean(z,noise,bar,'epsilon'),x,atol=1e-5,rtol=1e-5)

    def test_zero_head_starts_at_current_rating(self):
        r={'width':16,'relative_score':True,'dropout':.2,'zero_head':True}
        model=PointModel(r,mean=-.3,std=.7);model.eval()
        with torch.no_grad():delta=model(torch.zeros(2,4,11),torch.zeros(2,4,dtype=torch.bool))[:,0]*.7-.3
        torch.testing.assert_close(delta,torch.zeros_like(delta),atol=1e-7,rtol=0)

    def test_relative_features_keep_missing_rating_distinct(self):
        row={'origin':3,'seq':[[0,0,0,0,0,0,0,0,0,.25],[7,1,0,0,0,0,0,0,0,.5],[8,1,0,0,0,0,0,0,0,.75]],
            'current_score':8,'target_score':7.5,'target_delta':-.5}
        a=arrays([row],True)
        np.testing.assert_equal(a['seq'][0,:3,0],[0,-1,0])
        np.testing.assert_equal(a['seq'][0,:3,10],[8,8,8])
        np.testing.assert_equal(a['mask'],[[False,False,False,True]])


if __name__=='__main__':unittest.main()
