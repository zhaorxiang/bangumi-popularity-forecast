"""Secondary fixed-tolerance decision rules, without changing trained models."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
from improvement_models import predict_checkpoint


def interval_action(samples,current,radius=.5):
    """Maximize empirical probability inside a fixed-width interval; tie to current."""
    actions=[]
    for values,anchor in zip(samples,current):
        x=np.sort(values);best=(-1,float('inf'),0.);j=0
        for i in range(len(x)):
            j=max(j,i)
            while j+1<len(x) and x[j+1]-x[i]<=2*radius+1e-12:j+=1
            low=max(1.,x[j]-radius);high=min(10.,x[i]+radius)
            if low>high+1e-12:continue
            action=float(np.clip(anchor,low,high));distance=abs(action-anchor);count=j-i+1
            if count>best[0] or (count==best[0] and distance<best[1]-1e-12):best=(count,distance,action)
        actions.append(best[2])
    return np.array(actions)


def main():
    p=argparse.ArgumentParser();p.add_argument('--study-root',type=Path,required=True)
    p.add_argument('--freeze-only',action='store_true');a=p.parse_args();root=a.study_root
    protocol=json.loads((root/'protocol.json').read_text());cfg=protocol['config']
    plan_path=root/'hit_action_plan.json'
    if a.freeze_only:
        if plan_path.exists():raise FileExistsError('Secondary action plan already frozen')
        plan={'created_at_utc':datetime.now(timezone.utc).isoformat(),'radius':cfg['hit_tolerance'],
            'code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'TF':'Select correction alpha and recipe using validation hit rate; tie by validation MAE then fewer parameters. Threshold and alpha grid unchanged.',
            'DDPM':'Use existing validation-CRPS-selected density; choose the point maximizing posterior mass within +/-0.5, tie toward current rating.',
            'scope':'Secondary decision-loss analysis added during the capacity study, not part of original MAE recipe selection. No model retraining and no new test-based hyperparameter choices.'}
        plan_path.write_text(json.dumps(plan,indent=2),encoding='utf-8');print('FROZEN HIT ACTION PLAN',flush=True);return
    plan=json.loads(plan_path.read_text());assert plan['code_sha256']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    metrics=[];predictions=[];selections={};out=root/'hit_actions';out.mkdir(exist_ok=True)
    for fold in protocol['folds']:
        dest=root/'runs'/fold;assert (dest/'completed.json').exists()
        rows=[json.loads(x) for x in (root/'folds'/fold/'panel.jsonl').open()]
        val=[r for r in rows if r['split']=='validation'];test=[r for r in rows if r['split']=='test']
        vc=np.array([r['current_score'] for r in val]);vy=np.array([r['target_score'] for r in val]);vo=np.array([r['origin'] for r in val])
        candidates=[]
        for recipe in cfg['recipes']:
            label=recipe['name'];delta=np.array([np.load(dest/f'Transformer_{label}_{seed}.npz')['val_delta'] for seed in cfg['seeds']])
            alpha={}
            for origin in [3,4]:
                ix=vo==origin
                alpha[origin]=min(cfg['alpha_grid'],key=lambda a:(-float(np.mean(np.abs(np.clip(vc[ix][None,:]+a*delta[:,ix],1,10)-vy[ix][None,:])<=plan['radius']+1e-12)),float(np.mean(np.abs(np.clip(vc[ix][None,:]+a*delta[:,ix],1,10)-vy[ix][None,:])))))
            vp=np.clip(vc[None,:]+delta*np.array([alpha[t] for t in vo])[None,:],1,10)
            params=json.loads((dest/f'Transformer_{label}_{cfg["seeds"][0]}.json').read_text())['parameters']
            candidates.append({'recipe':label,'alpha':alpha,'validation_hit':float(np.mean(np.abs(vp-vy[None,:])<=plan['radius']+1e-12)),
                'validation_MAE':float(np.mean(np.abs(vp-vy[None,:]))),'parameters':params})
        choice=min(candidates,key=lambda c:(-c['validation_hit'],c['validation_MAE'],c['parameters']))
        selections[fold]={'selected':choice,'candidates':candidates}
        selection_path=out/f'{fold}_validation_selection.json'
        text=json.dumps(selections[fold],indent=2)
        if selection_path.exists():assert json.loads(selection_path.read_text())==json.loads(text)
        else:selection_path.write_text(text,encoding='utf-8')
        current=np.array([r['current_score'] for r in test]);actual=np.array([r['target_score'] for r in test])
        def record(model,p,seed):
            for origin in [3,4]:
                ix=np.array([r['origin']==origin for r in test]);err=np.abs(actual[ix]-p[ix])
                metrics.append({'fold':fold,'model':model,'seed':str(seed),'origin':origin,'works':int(ix.sum()),
                    'MAE':float(err.mean()),'RMSE':float(np.sqrt(np.mean(err**2))),'hit_within_0_5':float(np.mean(err<=plan['radius']+1e-12))})
            for i,r in enumerate(test):predictions.append({'fold':fold,'model':model,'seed':str(seed),'subject_id':r['subject_id'],'origin':r['origin'],'actual':r['target_score'],'prediction':float(p[i])})
        record('Current_rating',current,'deterministic');points=[]
        for seed in cfg['seeds']:
            delta=predict_checkpoint(dest/f'Transformer_{choice["recipe"]}_{seed}.pt',test,cfg)
            point=np.clip(current+delta*np.array([choice['alpha'][r['origin']] for r in test]),1,10)
            points.append(point);record('Hit_selected_TF',point,seed)
            draws=np.load(dest/f'test_selected_DDPM_{seed}.npz')['scores']
            record('DDPM_interval_action',interval_action(draws,current,plan['radius']),seed)
        record('Ensemble_hit_TF',np.mean(points,axis=0),'ensemble')
        draws=np.load(dest/'test_ensemble_DDPM.npz')['scores']
        record('Ensemble_DDPM_interval_action',interval_action(draws,current,plan['radius']),'ensemble')
    m=pd.DataFrame(metrics);pred=pd.DataFrame(predictions)
    for row in m.itertuples():
        g=pred[(pred.fold==row.fold)&(pred.model==row.model)&(pred.seed==row.seed)&(pred.origin==row.origin)]
        assert len(g)==row.works
        error=np.abs(g.actual-g.prediction)
        assert abs(error.mean()-row.MAE)<1e-10
        assert abs(np.mean(error<=plan['radius']+1e-12)-row.hit_within_0_5)<1e-10
    m.to_csv(out/'metrics_by_seed.csv',index=False);pred.to_csv(out/'predictions.csv',index=False)
    summary=m.groupby(['fold','model','origin'],as_index=False).agg(works=('works','first'),MAE=('MAE','mean'),RMSE=('RMSE','mean'),hit_within_0_5=('hit_within_0_5','mean'))
    summary.to_csv(out/'summary.csv',index=False)
    (out/'audit.json').write_text(json.dumps({'all_passed':True,'metric_checks':len(m),'plan_sha256':hashlib.sha256(plan_path.read_bytes()).hexdigest()},indent=2),encoding='utf-8')
    print(summary.to_string(index=False),flush=True)


if __name__=='__main__':main()
