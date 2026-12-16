"""LEGACY: archived heat/growth benchmark; not the current rating task."""
"""Recompute saved scores and add explicitly post-run diagnostic baselines."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score,brier_score_loss
from legacy_run_experiments import project,mae,crps
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'results/first_experiment'
rows=[json.loads(x) for x in (ROOT/'data/experiments/panel.jsonl').open()]
train=[r for r in rows if r['split']=='train'];val=[r for r in rows if r['split']=='validation'];test=[r for r in rows if r['split']=='test']
pred=pd.read_csv(OUT/'predictions.csv');metrics=pd.read_csv(OUT/'metrics.csv')
checks=[]
for _,r in metrics[metrics.task.isin(['growth','growth_probability'])].iterrows():
    for h in [1,2,4]:
        part=pred[(pred.task=='growth')&(pred.model==r['model'])&(pred.horizon==h)]
        if not pd.isna(r.get('seed')):part=part[part.seed==r['seed']]
        assert len(part)==len(test),(r['model'],h,len(part))
        recalculated=mae(part.actual,part.prediction)
        assert abs(recalculated-r[f'MAE_h{h}'])<1e-7,(r['model'],h)
        checks.append((r['model'],h))
interval_checks=0
for _,r in metrics[metrics.task=='growth_probability'].iterrows():
    for h in [1,2,4]:
        part=pred[(pred.task=='growth')&(pred.model==r['model'])&(pred.horizon==h)&(pred.seed==r['seed'])]
        coverage=((part.actual>=part.lo90)&(part.actual<=part.hi90)).mean()
        assert abs(coverage-r[f'coverage90_h{h}'])<1e-10
        assert abs((part.hi90-part.lo90).mean()-r[f'width90_h{h}'])<1e-7
        interval_checks+=1
crps_checks=0
for path in OUT.glob('ddpm_paths_*.npz'):
    samples=np.load(path)['paths'][:5,:,:2].sum(2)
    y=np.array([sum(r['future_g'][:2]) for r in test[:5]])
    direct=np.mean(np.abs(samples-y[:,None]))-.5*np.mean(np.abs(samples[:,:,None]-samples[:,None,:]))
    assert abs(direct-crps(y,samples))<1e-8
    crps_checks+=1
diagnostics=[];diagnostic_preds=[]
for name in ['Last_growth','Recent2_mean_growth']:
    g=np.array([np.diff(r['history_H'])[-1] if name=='Last_growth' else np.diff(r['history_H'])[-2:].mean() for r in test])
    paths=project(np.repeat(g[:,None],4,1),np.array([r['H'] for r in test]))
    record={'task':'post_run_growth_diagnostic','model':name}
    for h in [1,2,4]:
        y=np.array([sum(r['future_g'][:h]) for r in test]);p=paths[:,:h].sum(1);record[f'MAE_h{h}']=mae(y,p)
        for i,r in enumerate(test):diagnostic_preds.append({'task':'growth','model':name,'subject_id':r['subject_id'],'origin':r['origin'],'horizon':h,'actual':y[i],'prediction':p[i]})
    diagnostics.append(record)
# A single raw-scale baseline mixes different TV/WEB hot thresholds. Diagnose that explicitly.
settings=json.loads((OUT/'settings.json').read_text());u={int(k):v for k,v in settings['hot_thresholds'].items()}
def label(rs):return np.array([int(r['endpoint_H']>=u[int(r['x'][-1])]) for r in rs])
def x(rs):return np.array([[np.log1p(r['H'])-np.log1p(u[int(r['x'][-1])]),r['origin'],r['x'][-1]] for r in rs])
best=None
for c in [.01,.1,1,10]:
    m=make_pipeline(StandardScaler(),LogisticRegression(C=c,max_iter=1000)).fit(x(train),label(train))
    loss=brier_score_loss(label(val),m.predict_proba(x(val))[:,1])
    if best is None or loss<best[0]:best=(loss,m,c)
pp=best[1].predict_proba(x(test))[:,1];yy=label(test)
for origin in [3,4,6,8]:
    for subgroup in ['all','not_yet_hot']:
        idx=np.array([i for i,r in enumerate(test) if r['origin']==origin and (subgroup=='all' or max(r['history_H'])<u[int(r['x'][-1])])])
        if not len(idx):continue
        diagnostics.append({'task':'post_run_hot_diagnostic','model':'Type_normalized_current_scale','origin':origin,'subgroup':subgroup,'n':len(idx),
            'positive_rate':float(yy[idx].mean()),'AP':float(average_precision_score(yy[idx],pp[idx])) if yy[idx].sum() else None,'Brier':float(brier_score_loss(yy[idx],pp[idx]))})
pd.DataFrame(diagnostics).to_csv(OUT/'post_run_diagnostics.csv',index=False)
pd.DataFrame(diagnostic_preds).to_csv(OUT/'diagnostic_predictions.csv',index=False)
rng=np.random.default_rng(17);rating=pred[pred.task=='rating_week12'].copy();rating['error']=abs(rating.actual-rating.prediction)
cis=[]
for origin in [3,4]:
    table=rating[rating.origin==origin].groupby(['subject_id','model']).error.mean().unstack()
    for name in table:
        if name=='Current_rating':continue
        diff=(table[name]-table.Current_rating).dropna().to_numpy()
        samples=diff[rng.integers(len(diff),size=(2000,len(diff)))].mean(1)
        cis.append({'model':name,'origin':origin,'works':len(diff),'paired_MAE_difference':float(diff.mean()),'CI95_lower':float(np.quantile(samples,.025)),'CI95_upper':float(np.quantile(samples,.975))})
pd.DataFrame(cis).to_csv(OUT/'rating_paired_bootstrap.csv',index=False)
(OUT/'score_audit.json').write_text(json.dumps({'saved_growth_score_checks':len(checks),'interval_coverage_width_checks':interval_checks,'independent_pairwise_CRPS_checks':crps_checks,'all_passed':True,
    'post_run_diagnostics':'Additional recent-growth and type-normalized scale baselines added after observing primary results. Hyperparameters still selected only on validation. These do not replace the frozen primary results.',
    'cold_burst_events':json.loads((OUT/'burst_audit.json').read_text())['counts']},indent=2),encoding='utf-8')
print('Verified',len(checks),'saved growth scores');print(pd.DataFrame(diagnostics).to_string(index=False));print(pd.DataFrame(cis).to_string(index=False))
