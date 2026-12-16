"""Default experiment: predict platform rating at week12, never attention growth."""
import argparse,json,warnings,hashlib
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge,LogisticRegression
from sklearn.metrics import average_precision_score,brier_score_loss
from statsmodels.tsa.arima.model import ARIMA
from rating_models import prepare,crps,fit_neural
ROOT=Path(__file__).resolve().parents[1]
CFG=json.loads((ROOT/'configs/experiment.json').read_text())
OUT=ROOT/'results/rating_experiment'
def choose_ridge(train,val,key):
    best=None
    for alpha in [.1,1,10,100,1000]:
        m=make_pipeline(StandardScaler(),Ridge(alpha=alpha));m.fit(train[key],train['delta'])
        p=np.clip(val['current']+m.predict(val[key]),1,10)
        score=np.abs(val['y']-p).mean()
        if best is None or score<best[0]:best=(score,m,alpha)
    return best[1],best[2]
def run(statistical_only=False, panel_path=None, output_dir=None, config_path=None):
    cfg=json.loads(Path(config_path).read_text()) if config_path else CFG
    out=Path(output_dir) if output_dir else OUT
    out.mkdir(parents=True,exist_ok=True)
    panel=Path(panel_path) if panel_path else ROOT/'data/rating_experiments/panel.jsonl'
    rows=[json.loads(x) for x in panel.open()]
    audit=json.loads((panel.parent/'audit.json').read_text())
    assert audit['task']=='rating_forecast' and audit['dataset_sha256']==hashlib.sha256(panel.read_bytes()).hexdigest()
    groups=[prepare([r for r in rows if r['split']==s]) for s in ['train','validation','test']]
    train,val,test=groups
    assert all(len(g['rows'])>=10 for g in groups)
    metrics=[];predictions=[];settings={'task':'rating_forecast','target':'platform_score_at_week12','dataset_sha256':audit['dataset_sha256'],'config':cfg}
    def record(name,p,seed=None,samples=None):
        p=np.clip(np.asarray(p),1,10)
        for t in [3,4]:
            ix=np.array([i for i,r in enumerate(test['rows']) if r['origin']==t]);y=test['y'][ix]
            item={'task':'rating_week12','model':name,'seed':seed,'origin':t,'works':len(ix),'MAE':float(np.abs(y-p[ix]).mean()),'RMSE':float(np.sqrt(np.mean((y-p[ix])**2)))}
            if samples is not None:
                lo,hi=np.quantile(samples[ix],[.05,.95],axis=1)
                item.update(CRPS=crps(y,samples[ix]),coverage90=float(np.mean((y>=lo)&(y<=hi))),width90=float(np.mean(hi-lo)))
            metrics.append(item)
        for i,r in enumerate(test['rows']):
            row={'task':'rating_week12','model':name,'seed':seed,'subject_id':r['subject_id'],'origin':r['origin'],'current_score':r['current_score'],'actual':r['target_score'],'prediction':p[i]}
            if samples is not None:row.update(lo90=float(np.quantile(samples[i],.05)),hi90=float(np.quantile(samples[i],.95)))
            predictions.append(row)
    def persist():
        pd.DataFrame(metrics).to_csv(out/'metrics.csv',index=False)
        pd.DataFrame(predictions).to_csv(out/'predictions.csv',index=False)
        (out/'settings.json').write_text(json.dumps(settings,ensure_ascii=False,indent=2),encoding='utf-8')
    record('Current_rating',test['current'])
    drift=[];arma=[];fallback=0
    for r in test['rows']:
        h=r['score_history'];changes=[h[j]-h[j-1] for j in range(1,len(h)) if h[j] is not None and h[j-1] is not None]
        drift.append(r['current_score']+(12-r['origin'])*(np.mean(changes) if changes else 0))
        try:
            if len(h)<4 or any(v is None for v in h):raise ValueError('short/missing history')
            with warnings.catch_warnings(record=True):
                model=ARIMA(h,order=(1,0,0),trend='c').fit()
            if not model.mle_retvals.get('converged',False):raise ValueError('not converged')
            value=float(model.forecast(12-r['origin'])[-1])
            if not np.isfinite(value):raise ValueError('nonfinite forecast')
            arma.append(value)
        except Exception:fallback+=1;arma.append(r['current_score'])
    record('Mean_rating_change_ARIMA010_drift',drift)
    record('ARIMA100_with_persistence_fallback',arma)
    pairs=np.asarray(audit['training_rating_pairs'])
    ar=Ridge(alpha=1).fit(pairs[:,0,None],pairs[:,1])
    p=[]
    for r in test['rows']:
        value=r['current_score']
        for _ in range(12-r['origin']):value=float(np.clip(ar.predict([[value]])[0],1,10))
        p.append(value)
    record('Pooled_rating_AR1',p);settings['ARIMA']={'order':[1,0,0],'minimum_states':4,'fallback':fallback,'total':len(arma)}
    ridge=None
    for key,name in [('x_core','Rating_only_ridge'),('x_full','Shared_rating_ARX'),('x_source','Shared_rating_ARX_plus_source')]:
        model,alpha=choose_ridge(train,val,key);record(name,test['current']+model.predict(test[key]))
        settings[name]={'alpha':alpha}
        if key=='x_full':ridge=model
    # Discrete outcomes are high rating / rating decline, never popularity.
    for outcome in ['high_rating','rating_drop']:
        yy=[(g['y']>=cfg['high_rating_threshold']).astype(int) if outcome=='high_rating' else ((g['y']-g['current'])<=-cfg['rating_drop_threshold']).astype(int) for g in groups]
        if len(np.unique(yy[0]))<2:
            settings[outcome]={'not_fitted':'single training class'};continue
        best=None
        for c in [.01,.1,1,10]:
            m=make_pipeline(StandardScaler(),LogisticRegression(C=c,max_iter=1000)).fit(train['x_full'],yy[0])
            loss=brier_score_loss(yy[1],m.predict_proba(val['x_full'])[:,1])
            if best is None or loss<best[0]:best=(loss,m,c)
        pp=best[1].predict_proba(test['x_full'])[:,1];settings[outcome]={'C':best[2],'training_positive_count':int(yy[0].sum())}
        for t in [3,4]:
            ix=np.array([i for i,r in enumerate(test['rows']) if r['origin']==t]);y=yy[2][ix]
            metrics.append({'task':outcome,'model':'Logistic_rating','origin':t,'works':len(ix),'positives':int(y.sum()),'positive_rate':float(y.mean()),'AP':float(average_precision_score(y,pp[ix])) if y.sum() else None,'Brier':float(brier_score_loss(y,pp[ix]))})
        for i,r in enumerate(test['rows']):predictions.append({'task':outcome,'model':'Logistic_rating','subject_id':r['subject_id'],'origin':r['origin'],'actual':int(yy[2][i]),'prediction':pp[i]})
    residual=train['delta']-ridge.predict(train['x_full'])
    for seed in cfg['seeds']:
        rng=np.random.default_rng(seed)
        calibration=residual[rng.integers(len(residual),size=(len(val['rows']),cfg['diffusion_samples']))]
        best=None
        for factor in [.5,1,1.5,2]:
            draws=np.clip(val['current'][:,None]+ridge.predict(val['x_full'])[:,None]+factor*calibration,1,10)
            score=crps(val['y'],draws)
            if best is None or score<best[0]:best=(score,factor)
        draws=np.clip(test['current'][:,None]+ridge.predict(test['x_full'])[:,None]+best[1]*residual[rng.integers(len(residual),size=(len(test['rows']),cfg['diffusion_samples']))],1,10)
        record('Rating_ARX_residual_bootstrap',np.median(draws,1),seed,draws)
        np.savez_compressed(out/f'rating_bootstrap_samples_{seed}.npz',scores=draws)
        settings[f'bootstrap_{seed}']={'validation_scale':best[1]}
    persist()
    if not statistical_only:
        for seed in cfg['seeds']:
            point,draws,detail=fit_neural(groups,cfg,seed,out)
            record('Rating_Transformer',point,seed);record('Rating_DDPM',np.median(draws,1),seed,draws)
            np.savez_compressed(out/f'rating_ddpm_samples_{seed}.npz',scores=draws)
            settings[f'neural_{seed}']=detail;persist();print('RATING_SEED_COMPLETE',seed,flush=True)
    print(pd.DataFrame(metrics).to_string(index=False),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--statistical-only',action='store_true')
    p.add_argument('--panel',type=Path)
    p.add_argument('--output-dir',type=Path)
    p.add_argument('--config',type=Path)
    a=p.parse_args()
    run(a.statistical_only,a.panel,a.output_dir,a.config)
