"""Audit only rating results; publish no attention-growth metrics."""
import json,hashlib
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score,brier_score_loss
from rating_models import crps
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'results/rating_experiment'
rows=[json.loads(x) for x in (ROOT/'data/rating_experiments/panel.jsonl').open()]
test=[r for r in rows if r['split']=='test']
metrics=pd.read_csv(OUT/'metrics.csv');pred=pd.read_csv(OUT/'predictions.csv')
cfg=json.loads((ROOT/'configs/experiment.json').read_text())
assert set(metrics.task)=={'rating_week12','high_rating','rating_drop'}
lookup={(r['subject_id'],r['origin']):r for r in test}
assert len(lookup)==len(test)
for (task,model,seed),group in pred.groupby(['task','model','seed'],dropna=False):
    assert not group.duplicated(['subject_id','origin']).any()
    assert set(zip(group.subject_id,group.origin))==set(lookup)
    for _,p in group.iterrows():
        r=lookup[p.subject_id,p.origin]
        expected=r['target_score'] if task=='rating_week12' else int(r['target_score']>=cfg['high_rating_threshold']) if task=='high_rating' else int(r['target_delta']<=-cfg['rating_drop_threshold'])
        assert abs(p.actual-expected)<1e-10
        if task=='rating_week12':
            assert abs(p.current_score-r['current_score'])<1e-10
            if model=='Current_rating':assert p.prediction==p.current_score
        else:assert 0<=p.prediction<=1
point_checks=0;interval_checks=0;crps_checks=0
for _,r in metrics[metrics.task=='rating_week12'].iterrows():
    p=pred[(pred.task=='rating_week12')&(pred.model==r['model'])&(pred.origin==r['origin'])]
    if not pd.isna(r['seed']):p=p[p.seed==r['seed']]
    assert len(p)==r['works']
    assert p.prediction.between(1,10).all()
    assert abs(abs(p.actual-p.prediction).mean()-r['MAE'])<1e-10
    assert abs(np.sqrt(((p.actual-p.prediction)**2).mean())-r['RMSE'])<1e-10
    point_checks+=1
    if not pd.isna(r.get('coverage90')):
        assert abs(((p.actual>=p.lo90)&(p.actual<=p.hi90)).mean()-r['coverage90'])<1e-10
        assert abs((p.hi90-p.lo90).mean()-r['width90'])<1e-10
        interval_checks+=1
assert {int(p.stem.split('_')[-1]) for p in OUT.glob('rating_ddpm_samples_*.npz')}==set(cfg['seeds'])
for model in ['Rating_Transformer','Rating_DDPM']:
    assert set(metrics[metrics.model==model].seed.astype(int))==set(cfg['seeds'])
for path in OUT.glob('rating_ddpm_samples_*.npz'):
    seed=int(path.stem.split('_')[-1]);samples=np.load(path)['scores']
    assert samples.shape==(len(test),100) and np.isfinite(samples).all()
    assert samples.min()>=1 and samples.max()<=10
    saved=pred[(pred.model=='Rating_DDPM')&(pred.seed==seed)].set_index(['subject_id','origin'])
    for i,r in enumerate(test):
        p=saved.loc[(r['subject_id'],r['origin'])]
        assert abs(p.prediction-np.median(samples[i]))<1e-10
        assert abs(p.lo90-np.quantile(samples[i],.05))<1e-10
        assert abs(p.hi90-np.quantile(samples[i],.95))<1e-10
    y=np.array([r['target_score'] for r in test])
    small=samples[:5];direct=np.abs(small-y[:5,None]).mean()-.5*np.abs(small[:,:,None]-small[:,None,:]).mean()
    assert abs(direct-crps(y[:5],small))<1e-10
    for origin in [3,4]:
        ix=np.array([i for i,r in enumerate(test) if r['origin']==origin])
        row=metrics[(metrics.model=='Rating_DDPM')&(metrics.seed==seed)&(metrics.origin==origin)].iloc[0]
        assert abs(crps(y[ix],samples[ix])-row.CRPS)<1e-10
        crps_checks+=1
classification_checks=0
for _,r in metrics[metrics.task!='rating_week12'].iterrows():
    p=pred[(pred.task==r['task'])&(pred.model==r['model'])&(pred.origin==r['origin'])]
    assert len(p)==r['works'] and int(p.actual.sum())==r['positives']
    assert abs(brier_score_loss(p.actual,p.prediction)-r.Brier)<1e-10
    if p.actual.sum():assert abs(average_precision_score(p.actual,p.prediction)-r.AP)<1e-10
    classification_checks+=1
rating=pred[pred.task=='rating_week12'].copy();rating['error']=abs(rating.actual-rating.prediction);rng=np.random.default_rng(17);ci=[]
for origin in [3,4]:
    tab=rating[rating.origin==origin].groupby(['subject_id','model']).error.mean().unstack()
    for baseline in ['Current_rating','Rating_only_ridge']:
        for model in tab:
            if model==baseline:continue
            d=(tab[model]-tab[baseline]).dropna().to_numpy()
            boot=d[rng.integers(len(d),size=(2000,len(d)))].mean(1)
            ci.append({'origin':origin,'model':model,'baseline':baseline,'works':len(d),'MAE_difference':float(d.mean()),'CI95_lower':float(np.quantile(boot,.025)),'CI95_upper':float(np.quantile(boot,.975))})
pd.DataFrame(ci).to_csv(OUT/'paired_bootstrap.csv',index=False)
audit={'task':'rating_forecast','prediction_rows_matched_to_dataset':len(pred),'point_metric_checks':point_checks,'interval_checks':interval_checks,'DDPM_CRPS_checks':crps_checks,'classification_checks':classification_checks,'all_passed':True,
    'dataset_sha256':hashlib.sha256((ROOT/'data/rating_experiments/panel.jsonl').read_bytes()).hexdigest()}
(OUT/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
print(json.dumps(audit))
