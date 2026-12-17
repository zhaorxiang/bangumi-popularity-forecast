"""Recompute frozen-backbone calibration metrics and distribution translations."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from rating_models import crps
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'results/company_fusion';DEST=ROOT/'docs/experiments/005_company_fusion'
def run():
    rows=[json.loads(x) for x in (ROOT/'data/rating_experiments/panel.jsonl').open()];test=[r for r in rows if r['split']=='test'];lookup={(r['subject_id'],r['origin']):r['target_score'] for r in test}
    settings=json.loads((OUT/'settings.json').read_text());m=pd.read_csv(OUT/'seed_metrics.csv');p=pd.read_csv(OUT/'predictions.csv')
    assert len(settings['settings'])==18
    for s in settings['settings']:assert s['alpha'] in [.1,1,10,100,1000] and s['weight'] in [0,.25,.5,1]
    for _,r in p.iterrows():assert r.actual==lookup[r.subject_id,r.origin] and 1<=r.prediction<=10
    point_checks=probability_checks=translation_checks=0
    for _,r in m.iterrows():
        q=p[(p.model==r['model'])&(p.seed==r.seed)&(p.origin==r.origin)]
        assert len(q)==124 and not q.duplicated(['subject_id','origin']).any()
        assert abs(abs(q.prediction-q.actual).mean()-r.MAE)<1e-10 and abs(np.sqrt(((q.prediction-q.actual)**2).mean())-r.RMSE)<1e-10;point_checks+=1
    y=np.array([r['target_score'] for r in test])
    for seed in [17,42,101]:
        original=np.load(ROOT/f'results/rating_experiment/rating_ddpm_samples_{seed}.npz')['scores']
        for label in ['control','history','full']:
            name=f'Fusion_DDPM_{label}';scores=np.load(OUT/f'{name}_{seed}.npz')['scores'];assert scores.shape==(248,100) and np.isfinite(scores).all() and scores.min()>=1 and scores.max()<=10
            # All interior draws in each row must share one additive correction.
            for base,current in zip(original,scores):
                interior=(current>1+1e-9)&(current<10-1e-9)
                if interior.any():
                    shift=np.median(current[interior]-base[interior]);assert np.max(abs(np.clip(base+shift,1,10)-current))<1e-9
                translation_checks+=1
            saved=p[(p.model==name)&(p.seed==seed)].set_index(['subject_id','origin'])
            assert max(abs(np.median(scores[i])-saved.loc[(r['subject_id'],r['origin'])].prediction) for i,r in enumerate(test))<1e-10
            direct=np.abs(scores[:5]-y[:5,None]).mean()-.5*np.abs(scores[:5,:,None]-scores[:5,None,:]).mean();assert abs(direct-crps(y[:5],scores[:5]))<1e-10
            for t in [3,4]:
                ix=np.array([i for i,r in enumerate(test) if r['origin']==t]);r=m[(m.model==name)&(m.seed==seed)&(m.origin==t)].iloc[0];lo,hi=np.quantile(scores[ix],[.05,.95],axis=1)
                assert abs(crps(y[ix],scores[ix])-r.CRPS)<1e-10 and abs(((y[ix]>=lo)&(y[ix]<=hi)).mean()-r.coverage90)<1e-10 and abs((hi-lo).mean()-r.width90)<1e-10;probability_checks+=1
    result={'all_passed':True,'point_metric_checks':point_checks,'distribution_checks':probability_checks,'translated_distribution_rows_checked':translation_checks,'validation_selected_settings':len(settings['settings'])}
    (DEST/'audit.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
if __name__=='__main__':run()
