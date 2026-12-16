"""LEGACY: archived heat/growth benchmark; not the current rating task."""
"""Synthetic integration fixture only, not an experiment result."""
import tempfile
from pathlib import Path
import numpy as np
import legacy_run_experiments as m
rng=np.random.default_rng(17)
def data(n):
    x=rng.normal(size=(n,8,10));mask=np.zeros((n,8),bool);mask[:,4:]=True
    return {'seq':x,'mask':mask,'y':rng.normal(4,2,(n,4)),'H':np.ones(n)*100}
with tempfile.TemporaryDirectory(prefix='bangumi-smoke-') as work:
    m.RESULT=Path(work)
    result,detail=m.train_deep(data(32),data(8),data(8),9999,epochs=2)
    assert result['Transformer'].shape==(8,4)
    assert result['DDPM_samples'].shape==(8,m.CFG['diffusion_samples'],4)
    assert np.isfinite(result['DDPM_samples']).all()
    print('PASS synthetic GPU end-to-end fit/sample; device=',detail['device'])
