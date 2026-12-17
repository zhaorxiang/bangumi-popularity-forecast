"""Exploratory frozen-backbone residual correction with an explicit no-company control."""
import json,math
from pathlib import Path
import numpy as np
import pandas as pd
import torch
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from rating_models import prepare,RatingTransformer,RatingDenoiser,crps
ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'results/rating_experiment';OUT=ROOT/'results/company_fusion';DEST=ROOT/'docs/experiments/005_company_fusion'
def restore_inputs(state,groups,device):
    result=[]
    for g in groups:
        x=(g['seq']-state['input_mean'])/state['input_scale'];x[g['mask']]=0
        result.append((torch.tensor(x,dtype=torch.float32,device=device),torch.tensor(g['mask'],device=device)))
    return result
def original_predictions(groups,seed):
    device=torch.device('cuda' if torch.cuda.is_available() else 'cpu');torch.set_num_threads(4)
    tf=torch.load(BASE/f'rating_transformer_{seed}.pt',map_location=device);model=RatingTransformer().to(device);model.load_state_dict(tf['state']);model.eval();inputs=restore_inputs(tf,groups,device);points=[]
    with torch.no_grad():
        for g,(x,m) in zip(groups,inputs):points.append(np.clip(g['current']+model(x,m)[:,0].cpu().numpy()*tf['delta_scale']+tf['delta_mean'],1,10))
    dd=torch.load(BASE/f'rating_ddpm_{seed}.pt',map_location=device);steps=50;model=RatingDenoiser(steps).to(device);model.load_state_dict(dd['state']);model.eval();inputs=restore_inputs(dd,groups,device)
    grid=torch.linspace(0,1,steps+1,device=device);ab=torch.cos((grid+.008)/1.008*math.pi/2)**2;ab=ab/ab[0];beta=(1-ab[1:]/ab[:-1]).clamp(.0001,.999);alpha=1-beta;bar=torch.cumprod(alpha,0);samples=[]
    for split,(g,(x,mask)) in enumerate(zip(groups,inputs)):
        if split==2:samples.append(np.load(BASE/f'rating_ddpm_samples_{seed}.npz')['scores']);continue
        torch.manual_seed(seed+3000+split);output=[]
        with torch.no_grad():
            for lo in range(0,len(x),64):
                xx=x[lo:lo+64];context=model.encoder(xx,mask[lo:lo+64]).repeat_interleave(100,0);z=torch.randn(len(xx)*100,1,device=device)
                for k in reversed(range(steps)):
                    noise=model(z,torch.full((len(z),),k,device=device),context);x0=((z-torch.sqrt(1-bar[k])*noise)/torch.sqrt(bar[k])).clamp(-5,5);prev=bar[k-1] if k else torch.tensor(1.,device=device)
                    mean=beta[k]*torch.sqrt(prev)/(1-bar[k])*x0+(1-prev)*torch.sqrt(alpha[k])/(1-bar[k])*z;variance=beta[k]*(1-prev)/(1-bar[k]) if k else 0
                    z=mean+torch.sqrt(variance)*torch.randn_like(z) if k else mean
                output.append(z.cpu().numpy().reshape(len(xx),100)*dd['delta_scale']+dd['delta_mean'])
        samples.append(np.clip(g['current'][:,None]+np.concatenate(output),1,10))
    return points,samples
def run():
    OUT.mkdir(parents=True,exist_ok=True);DEST.mkdir(parents=True,exist_ok=True)
    base=[json.loads(x) for x in (ROOT/'data/rating_experiments/panel.jsonl').open()];new=[json.loads(x) for x in (ROOT/'data/company_history_v2/panel.jsonl').open()]
    groups=[prepare([r for r in base if r['split']==s]) for s in ['train','validation','test']];newgroups=[[r for r in new if r['split']==s] for s in ['train','validation','test']]
    for g,rr in zip(groups,newgroups):assert [(r['subject_id'],r['origin']) for r in g['rows']]==[(r['subject_id'],r['origin']) for r in rr]
    metrics=[];predictions=[];settings={'experiment':'exploratory frozen backbone residual correction','alpha_grid':[.1,1,10,100,1000],'weight_grid':[0,.25,.5,1],'training_residuals':'in-sample backbone residuals; not out-of-fold','settings':[]}
    for seed in [17,42,101]:
        tf,draws=original_predictions(groups,seed)
        for backbone,raw in [('Transformer',tf),('DDPM',draws)]:
            central=raw if backbone=='Transformer' else [np.median(v,axis=1) for v in raw]
            residual=groups[0]['y']-central[0]
            for feature,label in [('x_source','control'),('x_history','history'),('x_background','full')]:
                xx=[np.asarray([r[feature] for r in rr]) for rr in newgroups];best=None
                for alpha in settings['alpha_grid']:
                    model=make_pipeline(StandardScaler(),Ridge(alpha=alpha)).fit(xx[0],residual);correction=model.predict(xx[1])
                    for weight in settings['weight_grid']:
                        candidate=np.clip(raw[1]+weight*correction if backbone=='Transformer' else raw[1]+weight*correction[:,None],1,10)
                        loss=abs(groups[1]['y']-candidate).mean() if backbone=='Transformer' else crps(groups[1]['y'],candidate)
                        if best is None or loss<best[0]:best=(loss,model,alpha,weight)
                correction=best[3]*best[1].predict(xx[2]);prediction=np.clip(raw[2]+correction if backbone=='Transformer' else raw[2]+correction[:,None],1,10);name=f'Fusion_{backbone}_{label}'
                settings['settings'].append({'seed':seed,'model':name,'alpha':best[2],'weight':best[3],'validation_loss':float(best[0])})
                point=prediction if backbone=='Transformer' else np.median(prediction,axis=1)
                if backbone=='DDPM':np.savez_compressed(OUT/f'{name}_{seed}.npz',scores=prediction)
                for t in [3,4]:
                    ix=np.array([i for i,r in enumerate(groups[2]['rows']) if r['origin']==t]);y=groups[2]['y'][ix]
                    result={'model':name,'seed':seed,'origin':t,'works':len(ix),'MAE':float(abs(y-point[ix]).mean()),'RMSE':float(np.sqrt(((y-point[ix])**2).mean()))}
                    if backbone=='DDPM':
                        lo,hi=np.quantile(prediction[ix],[.05,.95],axis=1);result.update(CRPS=crps(y,prediction[ix]),coverage90=float(((y>=lo)&(y<=hi)).mean()),width90=float((hi-lo).mean()))
                    metrics.append(result)
                for i,r in enumerate(groups[2]['rows']):predictions.append({'model':name,'seed':seed,'subject_id':r['subject_id'],'origin':r['origin'],'actual':r['target_score'],'prediction':float(point[i])})
        print('FUSION_SEED_COMPLETE',seed,flush=True)
    for parent in [OUT,DEST]:
        pd.DataFrame(metrics).to_csv(parent/'seed_metrics.csv',index=False);pd.DataFrame(predictions).to_csv(parent/'predictions.csv',index=False);(parent/'settings.json').write_text(json.dumps(settings,indent=2))
    summary=pd.DataFrame(metrics).groupby(['model','origin'],as_index=False)[['MAE','RMSE','CRPS','coverage90','width90']].mean();summary.to_csv(DEST/'metrics.csv',index=False)
    original=pd.read_csv(BASE/'predictions.csv');original=original[(original.task=='rating_week12')&original.model.isin(['Rating_Transformer','Rating_DDPM'])]
    allpred=pd.concat([original,pd.DataFrame(predictions)],ignore_index=True);allpred['error']=abs(allpred.actual-allpred.prediction);ci=[];rng=np.random.default_rng(17)
    for t in [3,4]:
        tab=allpred[allpred.origin==t].groupby(['subject_id','model']).error.mean().unstack()
        for b in ['Transformer','DDPM']:
            for label in ['control','history','full']:
                name=f'Fusion_{b}_{label}'
                for reference in [f'Rating_{b}',f'Fusion_{b}_control']:
                    if reference==name:continue
                    d=(tab[name]-tab[reference]).to_numpy();boot=d[rng.integers(len(d),size=(2000,len(d)))].mean(1);ci.append({'origin':t,'model':name,'baseline':reference,'MAE_difference':d.mean(),'CI95_lower':np.quantile(boot,.025),'CI95_upper':np.quantile(boot,.975)})
    pd.DataFrame(ci).to_csv(DEST/'paired_bootstrap.csv',index=False);print(summary.to_string(index=False),flush=True)
if __name__=='__main__':run()
