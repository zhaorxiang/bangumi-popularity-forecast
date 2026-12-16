"""LEGACY: archived heat/growth benchmark; not the current rating task."""
"""Exploratory low-attention burst warning; fixed definitions, train-only thresholds."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score,brier_score_loss
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'results/first_experiment';OUT.mkdir(parents=True,exist_ok=True)
rows=[json.loads(s) for s in (ROOT/'data/experiments/panel.jsonl').open()]
train=[r for r in rows if r['split']=='train']
pairs={}
for r in train:
    for j,g in enumerate(np.diff(r['history_H']),start=2):pairs[(r['subject_id'],j)]=(int(r['x'][-1]),j,g)
    for j,g in enumerate(r['future_g'],start=r['origin']+1):pairs[(r['subject_id'],j)]=(int(r['x'][-1]),j,g)
upper={};floor={};mid={}
for kind in [0,1]:
    allg=[g for p,t,g in pairs.values() if p==kind]
    positive=[g for g in allg if g>0]
    floor[kind]=max(1.,float(np.median(positive))) if positive else 1.
    for t in range(2,13):
        gs=[g for p,age,g in pairs.values() if p==kind and age==t]
        upper[(kind,t)]=max(0.,float(np.quantile(gs if len(gs)>=10 else allg,.9)))
    for t in range(3,9):
        hh=[r['H'] for r in train if int(r['x'][-1])==kind and r['origin']==t]
        mid[(kind,t)]=float(np.median(hh))
def select(r):
    kind=int(r['x'][-1]);t=r['origin'];history=np.diff(r['history_H'])
    if r['H']>mid[(kind,t)]:return None
    # No H0: acceleration at week2 cannot be established; start prior-burst checks at week3.
    for k in range(1,len(history)):
        previous=np.maximum(0,history[max(0,k-2):k]).mean()
        if history[k]>0 and history[k]>=max(upper[(kind,k+2)],2*max(previous,floor[kind])):return None
    base=np.maximum(0,history[-2:]).mean();event=None
    for j,g in enumerate(r['future_g'][:2],start=1):
        if g>0 and g>=max(upper[(kind,t+j)],2*max(base,floor[kind])):
            event=t+j;break
    return {'row':r,'label':int(event is not None),'event_week':event}
groups=[]
for s in ['train','validation','test']:
    selected=[select(r) for r in rows if r['split']==s];groups.append([r for r in selected if r is not None])
counts={s:{'windows':len(g),'works':len({v['row']['subject_id'] for v in g}),'positive_windows':sum(v['label'] for v in g),
    'independent_events':len({(v['row']['subject_id'],v['event_week']) for v in g if v['label']})} for s,g in zip(['train','validation','test'],groups)}
audit={'definition':'current H <= training same-type, same-age median; no observed prior burst since week3; future2 growth >= training age q90 AND >=2*max(recent positive-growth mean, training positive-growth median floor)',
    'counts':counts,'first_week_limitation':'No H0; acceleration at week2 cannot be checked.',
    'floor':floor,'upper':{str(k):v for k,v in upper.items()},'ordinary_threshold':{str(k):v for k,v in mid.items()}}
metrics=[];predictions=[]
if all(len(g)>=10 for g in groups) and len({v['label'] for v in groups[0]})==2:
    x=[np.array([v['row']['x'] for v in g]) for g in groups];y=[np.array([v['label'] for v in g]) for g in groups]
    for name,cols in [('Growth_only_logistic',[0,1,2,3,11,12]),('Full_logistic',list(range(x[0].shape[1])))]:
        best=None
        for c in [.01,.1,1,10]:
            model=make_pipeline(StandardScaler(),LogisticRegression(C=c,max_iter=1000))
            model.fit(x[0][:,cols],y[0]);p=model.predict_proba(x[1][:,cols])[:,1]
            score=brier_score_loss(y[1],p)
            if best is None or score<best[0]:best=(score,model,c)
        pp=best[1].predict_proba(x[2][:,cols])[:,1]
        for origin in [3,4,6,8]:
            idx=np.array([i for i,v in enumerate(groups[2]) if v['row']['origin']==origin],dtype=int)
            if not len(idx):continue
            yy=y[2][idx];p=pp[idx];k=min(5,len(idx))
            metrics.append({'model':name,'origin':origin,'n':len(idx),'positives':int(yy.sum()),'positive_rate':float(yy.mean()),
                'AP':float(average_precision_score(yy,p)) if yy.sum() else None,'Brier':float(brier_score_loss(yy,p)),
                'Precision_at5':float(yy[np.argsort(-p)[:k]].mean()),'top_k':k,'C':best[2]})
        correct={}
        for i,v in enumerate(groups[2]):
            r=v['row'];predictions.append({'model':name,'subject_id':r['subject_id'],'origin':r['origin'],'actual':v['label'],'event_week':v['event_week'],'probability':pp[i]})
            if v['label'] and pp[i]>=.5:
                key=(r['subject_id'],v['event_week']);correct[key]=max(correct.get(key,0),v['event_week']-r['origin'])
        audit[name]={'events_warned_at05':len(correct),'total_eligible_test_events':counts['test']['independent_events'],
            'mean_lead_if_warned':float(np.mean(list(correct.values()))) if correct else None,'validation_C':best[2]}
else:audit['not_fitted_reason']='Insufficient eligible cohorts or only one training label class.'
(OUT/'burst_audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
pd.DataFrame(metrics).to_csv(OUT/'burst_metrics.csv',index=False)
pd.DataFrame(predictions).to_csv(OUT/'burst_predictions.csv',index=False)
print(json.dumps(audit,ensure_ascii=False,indent=2))
