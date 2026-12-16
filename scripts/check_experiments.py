"""Checks for the default rating task and strictly as-of inputs."""
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
import json
import numpy as np
from build_experiment_data import at_week
from rating_models import crps
ROOT=Path(__file__).resolve().parents[1]
cfg=json.loads((ROOT/'configs/experiment.json').read_text())
assert cfg['task']=='rating_forecast' and cfg['target']=='platform_score_at_week12'
tz=timezone(timedelta(hours=8));cutoff=datetime(2026,1,22,tzinfo=tz)
assert at_week([{'stamp':cutoff-timedelta(seconds=1),'score':7},{'stamp':cutoff+timedelta(seconds=1),'score':1}],date(2026,1,1),3)['score']==7
assert at_week([{'stamp':cutoff-timedelta(days=7)}],date(2026,1,1),3) is None
assert crps(np.array([7.]),np.array([[7.,7.]]))==0
assert abs(crps(np.array([7.]),np.array([[8.,8.]]))-1)<1e-12
panel=ROOT/'data/rating_experiments/panel.jsonl'
if panel.exists():
    rows=[json.loads(x) for x in panel.open()]
    ids={}
    for r in rows:
        assert r['origin'] in [3,4] and len(r['seq'])==r['origin']
        assert 'future_g' not in r and 'endpoint_H' not in r
        assert 1<=r['current_score']<=10 and 1<=r['target_score']<=10
        assert abs(r['current_score']+r['target_delta']-r['target_score'])<1e-10
        ids.setdefault((r['split'],r['origin']),set()).add(r['subject_id'])
    for s in ['train','validation','test']:assert ids[s,3]==ids[s,4]
print('PASS rating target, as-of boundaries, common cohort, score bounds and CRPS')
