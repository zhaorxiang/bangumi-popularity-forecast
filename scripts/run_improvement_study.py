"""Train on each fold's past, freeze validation choices, then score its future."""
import argparse
import hashlib
import json
from pathlib import Path
import time
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from improvement_models import arrays, crps_rows, fit_point, fit_diffusion, predict_checkpoint


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def calibrate_point(deltas,rows,cfg):
    current=np.array([r['current_score'] for r in rows]);y=np.array([r['target_score'] for r in rows])
    origins=np.array([r['origin'] for r in rows]);alpha={}
    for t in [3,4]:
        ix=origins==t
        alpha[t]=min(cfg['alpha_grid'],key=lambda a:float(np.abs(np.clip(current[ix][None,:]+a*deltas[:,ix],1,10)-y[ix][None,:]).mean()))
    pred=np.clip(current[None,:]+deltas*np.array([alpha[t] for t in origins])[None,:],1,10)
    return alpha,float(np.abs(pred-y[None,:]).mean())


def calibrated_draws(draws,rows,alpha,spread):
    center=np.median(draws,axis=1)
    a=np.array([alpha[r['origin']] for r in rows])
    b=np.array([spread[r['origin']] for r in rows])
    current=np.array([r['current_score'] for r in rows])
    return np.clip(current[:,None]+a[:,None]*center[:,None]+b[:,None]*(draws-center[:,None]),1,10)


def calibrate_distribution(draws,rows,cfg):
    medians=np.array([np.median(x,axis=1) for x in draws])
    alpha,mae=calibrate_point(medians,rows,cfg)
    y=np.array([r['target_score'] for r in rows]);origins=np.array([r['origin'] for r in rows]);spread={}
    for t in [3,4]:
        ix=np.where(origins==t)[0];part=[rows[i] for i in ix]
        spread[t]=min(cfg['spread_grid'],key=lambda b:float(np.mean([crps_rows(y[ix],calibrated_draws(x[ix],part,alpha,{3:b,4:b})).mean() for x in draws])))
    scores=[crps_rows(y,calibrated_draws(x,rows,alpha,spread)).mean() for x in draws]
    return alpha,spread,float(np.mean(scores)),mae


def fit_ridge(train,val,test,key):
    current=lambda rows:np.array([r['current_score'] for r in rows])
    target=lambda rows:np.array([r['target_delta'] for r in rows])
    def features(rows):
        if key=='full_history':
            a=arrays(rows)
            return np.column_stack([a['seq'].reshape(len(rows),-1),a['mask']])
        return np.array([r['x_core'] for r in rows])
    xt,xv,xe=map(features,[train,val,test]);best=None
    for alpha in [.1,1,10,100,1000]:
        m=make_pipeline(StandardScaler(),Ridge(alpha=alpha)).fit(xt,target(train))
        error=float(np.abs(np.clip(current(val)+m.predict(xv),1,10)-np.array([r['target_score'] for r in val])).mean())
        if best is None or error<best[0]:best=(error,alpha,m)
    return np.clip(current(test)+best[2].predict(xe),1,10),{'alpha':best[1],'validation_MAE':best[0]}


def run_fold(root,name,cfg,protocol):
    dest=root/'runs'/name;dest.mkdir(parents=True,exist_ok=True)
    if (dest/'completed.json').exists():
        print('RESUME completed fold',name,flush=True);return
    panel=root/'folds'/name/'panel.jsonl'
    assert sha(panel)==protocol['folds'][name]['panel_sha256']
    rows=[json.loads(line) for line in panel.open()]
    train=[r for r in rows if r['split']=='train'];val=[r for r in rows if r['split']=='validation']
    fits={};training=[];curves=[]
    for recipe in cfg['recipes']:
        label=recipe['name'];fits[label]={'Transformer':[],'DDPM':[]}
        for family,fit in [('Transformer',fit_point),('DDPM',fit_diffusion)]:
            for seed in cfg['seeds']:
                path=dest/f'{family}_{label}_{seed}.pt'
                cache=dest/f'{family}_{label}_{seed}.npz';meta=dest/f'{family}_{label}_{seed}.json'
                if path.exists() and cache.exists() and meta.exists():
                    info=json.loads(meta.read_text());info.update(dict(np.load(cache)))
                else:
                    print('FIT',name,family,label,seed,flush=True)
                    info=fit(train,val,recipe,cfg,seed,path)
                    array_key='val_delta' if family=='Transformer' else 'val_draws'
                    np.savez_compressed(cache,**{array_key:info[array_key]})
                    meta.write_text(json.dumps({k:v for k,v in info.items() if k!=array_key},indent=2),encoding='utf-8')
                fits[label][family].append(info)
                base={'fold':name,'recipe':label,'family':family,'seed':seed}
                training.append(dict(base,**{k:v for k,v in info.items() if k not in ['val_delta','val_draws','curves']}))
                curves.extend(dict(base,**c) for c in info['curves'])
                print('FIT_DONE',name,family,label,seed,info['best_epoch'],flush=True)
                pd.DataFrame(training).to_csv(dest/'training_diagnostics.csv',index=False)
                pd.DataFrame(curves).to_csv(dest/'learning_curves.csv',index=False)
    choices={};candidates=[]
    for recipe in cfg['recipes']:
        label=recipe['name'];f=fits[label]
        alpha,mae=calibrate_point(np.array([i['val_delta'] for i in f['Transformer']]),val,cfg)
        candidates.append({'family':'Transformer','recipe':label,'validation_score':mae,
            'parameters':f['Transformer'][0]['parameters'],'alpha':alpha})
        alpha,spread,score,mae=calibrate_distribution([i['val_draws'] for i in f['DDPM']],val,cfg)
        candidates.append({'family':'DDPM','recipe':label,'validation_score':score,'validation_point_MAE':mae,
            'parameters':f['DDPM'][0]['parameters'],'alpha':alpha,'spread':spread})
    for family in ['Transformer','DDPM']:
        choices[family]=min([r for r in candidates if r['family']==family],key=lambda r:(r['validation_score'],r['parameters']))
    selection={'fold':name,'panel_sha256':sha(panel),'config':cfg,'candidates':candidates,'selected':choices,
        'test_evaluation_started':False,'selection_uses':'training plus validation only; no test labels passed to fitting or selection'}
    selection_path=dest/'selection.json'
    if selection_path.exists():
        existing=json.loads(selection_path.read_text())
        assert existing['selected']==json.loads(json.dumps(choices)), 'Selection changed on resume'
    else:selection_path.write_text(json.dumps(selection,indent=2),encoding='utf-8')
    # The selection file is now immutable. Test rows are evaluated only below.
    test=[r for r in rows if r['split']=='test'];predictions=[];metrics=[]
    current=np.array([r['current_score'] for r in test]);actual=np.array([r['target_score'] for r in test])
    def record(model,p,seed='deterministic',samples=None):
        p=np.clip(p,1,10)
        for origin in [3,4]:
            ix=np.array([r['origin']==origin for r in test]);error=np.abs(p[ix]-actual[ix])
            item={'fold':name,'model':model,'seed':str(seed),'origin':origin,'works':int(ix.sum()),
                'MAE':float(error.mean()),'RMSE':float(np.sqrt(np.mean(error**2))),
                'hit_within_0_5':float(np.mean(error<=cfg['hit_tolerance']+1e-12))}
            if samples is not None:
                lo,hi=np.quantile(samples[ix],[.05,.95],axis=1)
                item.update(CRPS=float(crps_rows(actual[ix],samples[ix]).mean()),coverage90=float(np.mean((actual[ix]>=lo)&(actual[ix]<=hi))),width90=float(np.mean(hi-lo)))
            metrics.append(item)
        for i,r in enumerate(test):
            item={'fold':name,'model':model,'seed':str(seed),'subject_id':r['subject_id'],'origin':r['origin'],
                'actual':r['target_score'],'current_score':r['current_score'],'prediction':float(p[i])}
            if samples is not None:item.update(lo90=float(np.quantile(samples[i],.05)),hi90=float(np.quantile(samples[i],.95)))
            predictions.append(item)
    record('Current_rating',current)
    ridge_settings={}
    for key,label in [('core','Ridge_core'),('full_history','Ridge_full_history')]:
        p,detail=fit_ridge(train,val,test,key);record(label,p);ridge_settings[label]=detail
    (dest/'ridge_selection.json').write_text(json.dumps(ridge_settings,indent=2),encoding='utf-8')
    ensembles={'Transformer':[],'DDPM':[]}
    for recipe in cfg['recipes']:
        label=recipe['name']
        for family in ['Transformer','DDPM']:
            for seed in cfg['seeds']:
                path=dest/f'{family}_{label}_{seed}.pt'
                prediction=predict_checkpoint(path,test,cfg)
                if family=='Transformer':
                    record('capacity_TF_'+label,current+prediction,seed)
                else:
                    draws=np.clip(current[:,None]+prediction,1,10)
                    record('capacity_DDPM_'+label,np.median(draws,axis=1),seed,draws)
                    np.savez_compressed(dest/f'test_DDPM_{label}_{seed}.npz',delta=prediction,scores=draws)
                if label==choices[family]['recipe']:
                    alpha=choices[family]['alpha']
                    if family=='Transformer':
                        p=np.clip(current+prediction*np.array([alpha[r['origin']] for r in test]),1,10)
                        record('Selected_TF',p,seed);ensembles[family].append(p)
                    else:
                        draws=calibrated_draws(prediction,test,alpha,choices[family]['spread'])
                        record('Selected_DDPM',np.median(draws,axis=1),seed,draws)
                        ensembles[family].append(draws)
                        np.savez_compressed(dest/f'test_selected_DDPM_{seed}.npz',scores=draws)
    record('Ensemble_TF',np.mean(ensembles['Transformer'],axis=0),'ensemble')
    samples=np.concatenate(ensembles['DDPM'],axis=1)
    record('Ensemble_DDPM',np.median(samples,axis=1),'ensemble',samples)
    np.savez_compressed(dest/'test_ensemble_DDPM.npz',scores=samples)
    pd.DataFrame(metrics).to_csv(dest/'metrics.csv',index=False)
    pd.DataFrame(predictions).to_csv(dest/'predictions.csv',index=False)
    completed={'fold':name,'selection_sha256':sha(selection_path),'predictions_sha256':sha(dest/'predictions.csv'),
        'works':protocol['folds'][name]['counts'],'test_evaluation_followed_selection':True}
    (dest/'completed.json').write_text(json.dumps(completed,indent=2),encoding='utf-8')
    print('FOLD_COMPLETE',name,flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--study-root',type=Path,required=True);a=p.parse_args()
    root=a.study_root;protocol=json.loads((root/'protocol.json').read_text());cfg=protocol['config']
    branch=Path(__file__).resolve().parents[1]
    for rel,expected in protocol['code_hashes'].items():assert sha(branch/rel)==expected,rel
    for path,expected in protocol['source_hashes'].items():assert sha(path)==expected,path
    start=time.perf_counter()
    for name in protocol['folds']:run_fold(root,name,cfg,protocol)
    print('STUDY_COMPLETE_SECONDS',time.perf_counter()-start,flush=True)


if __name__=='__main__':main()
