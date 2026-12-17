"""Independent background provenance, label isolation and checkpoint checks."""
import hashlib,json
from datetime import datetime,timedelta
from pathlib import Path
import numpy as np
import pandas as pd
import torch
from rating_models import RatingTransformer,prepare,crps
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'results/background_experiment';DEST=ROOT/'docs/experiments/003_background'
rows=[json.loads(x) for x in (ROOT/'data/background/panel.jsonl').open()]
settings=json.loads((OUT/'settings.json').read_text())
assert settings['data']['panel_sha256']==hashlib.sha256((ROOT/'data/background/panel.jsonl').read_bytes()).hexdigest()
evidence=[json.loads(x) for x in (ROOT/'data/background/evidence.jsonl').open()]
base=[json.loads(x) for x in (ROOT/'data/rating_experiments/panel.jsonl').open()]
assert len(rows)==len(base)==len(evidence)==766
premieres={};types={}
for path in sorted((ROOT/'data/enrichment/weekly').glob('*/subjects.jsonl')):
    for line in path.open():
        s=json.loads(line);types[s['id']]=s.get('type')
        if s.get('date') and s['id'] not in premieres:
            try:premieres[s['id']]=datetime.fromisoformat(s['date']+'T00:00:00+08:00')
            except ValueError:pass
contributor_checks=0
for r,b,e in zip(rows,base,evidence):
    for k in ['subject_id','origin','split','forecast_cutoff','input_latest','target_score','target_delta']:assert r[k]==b[k]
    assert [s[:10] for s in r['seq']]==b['seq'] and r['x_background'][:len(b['x_source'])]==b['x_source']
    assert datetime.fromisoformat(e['observed_at'])<=datetime.fromisoformat(e['cutoff'])
    scores=[]
    for c in e['prior_works']:
        assert c['subject_id']!=r['subject_id'] and types[c['subject_id']]==2
        assert premieres[c['subject_id']]+timedelta(weeks=12)<=datetime.fromisoformat(e['observed_at'])
        assert datetime.fromisoformat(c['observed_at'])<=datetime.fromisoformat(e['observed_at'])
        assert c['N']>=20 and 1<=c['score']<=10
        scores.append(c['score']);contributor_checks+=1
    assert e['prior_mean_rating']==(sum(scores)/len(scores) if scores else None)
metrics=pd.read_csv(OUT/'metrics.csv');pred=pd.read_csv(OUT/'predictions.csv');test=prepare([r for r in rows if r['split']=='test'])
lookup={(r['subject_id'],r['origin']):r['target_score'] for r in test['rows']}
for _,p in pred.iterrows():assert p.actual==lookup[p.subject_id,p.origin]
point_checks=distribution_checks=checkpoint_checks=0
for _,r in metrics.iterrows():
    p=pred[(pred.model==r['model'])&(pred.origin==r['origin'])]
    if not pd.isna(r.seed):p=p[p.seed==r.seed]
    assert len(p)==124 and p.prediction.between(1,10).all()
    assert abs(abs(p.prediction-p.actual).mean()-r.MAE)<1e-10
    assert abs(np.sqrt(((p.prediction-p.actual)**2).mean())-r.RMSE)<1e-10
    point_checks+=1
for seed in [17,42,101]:
    state=torch.load(OUT/f'rating_transformer_{seed}.pt',map_location='cpu');model=RatingTransformer(test['seq'].shape[-1]);model.load_state_dict(state['state']);model.eval()
    xx=(test['seq']-state['input_mean'])/state['input_scale'];xx[test['mask']]=0
    with torch.no_grad():p=np.clip(test['current']+model(torch.tensor(xx,dtype=torch.float32),torch.tensor(test['mask']))[:,0].numpy()*state['delta_scale']+state['delta_mean'],1,10)
    saved=pred[(pred.model=='Background_Transformer')&(pred.seed==seed)].set_index(['subject_id','origin'])
    assert max(abs(p[i]-saved.loc[(r['subject_id'],r['origin'])].prediction) for i,r in enumerate(test['rows']))<1e-4
    checkpoint_checks+=1
    samples=np.load(OUT/f'background_ddpm_samples_{seed}.npz')['scores']
    assert samples.shape==(248,100) and np.isfinite(samples).all() and samples.min()>=1 and samples.max()<=10
    ddpm=pred[(pred.model=='Background_DDPM')&(pred.seed==seed)].set_index(['subject_id','origin'])
    assert max(abs(np.median(samples[i])-ddpm.loc[(r['subject_id'],r['origin'])].prediction) for i,r in enumerate(test['rows']))<1e-10
    for origin in [3,4]:
        ix=np.array([i for i,r in enumerate(test['rows']) if r['origin']==origin]);y=test['y'][ix]
        row=metrics[(metrics.model=='Background_DDPM')&(metrics.seed==seed)&(metrics.origin==origin)].iloc[0]
        lo,hi=np.quantile(samples[ix],[.05,.95],axis=1)
        assert abs(crps(y,samples[ix])-row.CRPS)<1e-10
        assert abs(((y>=lo)&(y<=hi)).mean()-row.coverage90)<1e-10
        assert abs((hi-lo).mean()-row.width90)<1e-10
        distribution_checks+=1
base_test=prepare([r for r in base if r['split']=='test'])
base_pred=pd.read_csv(ROOT/'results/rating_experiment/predictions.csv');base_checkpoint_checks=0
for seed in [17,42,101]:
    state=torch.load(ROOT/f'results/rating_experiment/rating_transformer_{seed}.pt',map_location='cpu')
    model=RatingTransformer();model.load_state_dict(state['state']);model.eval()
    xx=(base_test['seq']-state['input_mean'])/state['input_scale'];xx[base_test['mask']]=0
    with torch.no_grad():p=np.clip(base_test['current']+model(torch.tensor(xx,dtype=torch.float32),torch.tensor(base_test['mask']))[:,0].numpy()*state['delta_scale']+state['delta_mean'],1,10)
    saved=base_pred[(base_pred.model=='Rating_Transformer')&(base_pred.seed==seed)].set_index(['subject_id','origin'])
    assert max(abs(p[i]-saved.loc[(r['subject_id'],r['origin'])].prediction) for i,r in enumerate(base_test['rows']))<1e-4
    base_checkpoint_checks+=1
audit={'all_passed':True,'unchanged_rating_origins':len(rows),'prior_contributor_checks':contributor_checks,'point_metric_checks':point_checks,'DDPM_distribution_checks':distribution_checks,'checkpoint_prediction_checks':checkpoint_checks,'original_default_model_regression_checks':base_checkpoint_checks,'panel_sha256':hashlib.sha256((ROOT/'data/background/panel.jsonl').read_bytes()).hexdigest()}
(DEST/'audit.json').write_text(json.dumps(audit,indent=2));print(json.dumps(audit))
