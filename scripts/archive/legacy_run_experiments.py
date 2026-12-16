"""LEGACY: archived heat/growth benchmark; not the current rating task."""
"""Frozen temporal cohort experiment: statistical baselines, Transformer, conditional DDPM."""
import argparse,copy,json,math,time,warnings
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge,LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.metrics import average_precision_score,brier_score_loss,precision_score,recall_score
from statsmodels.tsa.arima.model import ARIMA
import torch
from torch import nn
ROOT=Path(__file__).resolve().parents[2]
CFG=json.loads((ROOT/'configs/archive/experiment_growth.json').read_text())
RESULT=ROOT/'results/first_experiment';RESULT.mkdir(parents=True,exist_ok=True)
def inverse(x):return np.sign(x)*np.expm1(np.clip(np.abs(x),0,16))
def transform(x):return np.sign(x)*np.log1p(np.abs(x))
def project(g,H):
    g=np.asarray(g).copy();level=np.asarray(H).copy()
    for k in range(4):
        nxt=np.maximum(0,level+g[...,k]);g[...,k]=nxt-level;level=nxt
    return g
def mae(y,p):return float(np.mean(np.abs(np.asarray(y)-np.asarray(p))))
def growth_metrics(y,p,H):
    pred=project(p,H)
    return {f'MAE_h{h}':mae(y[:,:h].sum(1),pred[:,:h].sum(1)) for h in [1,2,4]}
def arrays(rows):
    X=np.asarray([r['x'] for r in rows],float)
    seq=np.zeros((len(rows),8,10));mask=np.ones((len(rows),8),bool)
    for i,r in enumerate(rows):
        seq[i,:r['origin']]=r['seq'];mask[i,:r['origin']]=False
    return {'rows':rows,'X':X,'XB':np.asarray([r['x_ip'] for r in rows],float),
        'seq':seq,'mask':mask,'y':np.asarray([r['future_g'] for r in rows],float),
        'H':np.asarray([r['H'] for r in rows],float)}
def ridge_fit(A,B,y,score):
    best=None
    for alpha in [0.1,1,10,100,1000]:
        m=make_pipeline(StandardScaler(),Ridge(alpha=alpha));m.fit(A,y)
        loss=score(m.predict(B))
        if best is None or loss<best[0]:best=(loss,m,alpha)
    return best[1],best[2]
class Encoder(nn.Module):
    def __init__(self):
        super().__init__();self.input=nn.Linear(10,32);self.position=nn.Parameter(torch.randn(1,8,32)*0.02)
        self.encoder=nn.TransformerEncoder(nn.TransformerEncoderLayer(32,4,64,0.1,batch_first=True),num_layers=1)
    def forward(self,x,mask):
        h=self.encoder(self.input(x)+self.position,src_key_padding_mask=mask)
        last=(~mask).sum(1)-1
        return h[torch.arange(len(x),device=x.device),last]
class Forecast(nn.Module):
    def __init__(self,outputs=4):super().__init__();self.enc=Encoder();self.head=nn.Linear(32,outputs)
    def forward(self,x,mask):return self.head(self.enc(x,mask))
class Denoiser(nn.Module):
    def __init__(self):super().__init__();self.enc=Encoder();self.net=nn.Sequential(nn.Linear(40,64),nn.SiLU(),nn.Linear(64,64),nn.SiLU(),nn.Linear(64,4))
    def forward(self,noisy,t,context):
        t=t.float()/CFG['diffusion_steps'];t=torch.stack([t,torch.sin(t*math.pi),torch.cos(t*math.pi),t*t],1)
        return self.net(torch.cat([context,noisy,t],1))
def train_deep(train,val,test,seed,do_diffusion=True,epochs=None):
    torch.manual_seed(seed);np.random.seed(seed)
    device=torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    torch.set_num_threads(4)
    scale=StandardScaler().fit(train['seq'][~train['mask']])
    ym=transform(train['y']).mean(0);ys=transform(train['y']).std(0).clip(0.1)
    tensors=[]
    for a in [train,val,test]:
        x=scale.transform(a['seq'].reshape(-1,10)).reshape(-1,8,10);x[a['mask']]=0
        tensors.append((torch.tensor(x,dtype=torch.float32,device=device),torch.tensor(a['mask'],device=device),
            torch.tensor((transform(a['y'])-ym)/ys,dtype=torch.float32,device=device)))
    xt,mt,yt=tensors[0];xv,mv,yv=tensors[1];xe,me,ye=tensors[2]
    model=Forecast().to(device);opt=torch.optim.AdamW(model.parameters(),lr=0.001,weight_decay=0.01)
    best=(float('inf'),None,0);wait=0;history=[]
    for epoch in range(epochs or CFG['transformer_epochs']):
        model.train()
        for idx in torch.randperm(len(xt),device=device).split(128):
            loss=nn.functional.smooth_l1_loss(model(xt[idx],mt[idx]),yt[idx])
            opt.zero_grad();loss.backward();nn.utils.clip_grad_norm_(model.parameters(),1);opt.step()
        model.eval()
        with torch.no_grad():pred=inverse(model(xv,mv).cpu().numpy()*ys+ym)
        score=growth_metrics(val['y'],pred,val['H'])['MAE_h2'];history.append({'epoch':epoch,'val_MAE_h2':score})
        if score<best[0]:best=(score,copy.deepcopy(model.state_dict()),epoch);wait=0
        else:wait+=1
        if wait>=20:break
    model.load_state_dict(best[1]);model.eval()
    with torch.no_grad():pred=inverse(model(xe,me).cpu().numpy()*ys+ym)
    torch.save({'state':model.state_dict(),'input_mean':scale.mean_,'input_scale':scale.scale_,'target_mean':ym,'target_scale':ys,'seed':seed},RESULT/f'transformer_{seed}.pt')
    result={'Transformer':pred};details={'seed':seed,'device':str(device),'transformer_best_epoch':best[2],'history':history}
    if not do_diffusion:return result,details
    model=Denoiser().to(device);opt=torch.optim.AdamW(model.parameters(),lr=0.001,weight_decay=0.01)
    steps=CFG['diffusion_steps']
    grid=torch.linspace(0,1,steps+1,device=device)
    cosine=torch.cos((grid+0.008)/1.008*math.pi/2)**2
    cosine=cosine/cosine[0]
    beta=(1-cosine[1:]/cosine[:-1]).clamp(0.0001,0.999)
    alpha=1-beta;bar=torch.cumprod(alpha,0)
    def sample(x,mask,count):
        model.eval()
        with torch.no_grad():
            outputs=[]
            for lo in range(0,len(x),64):
                xx=x[lo:lo+64];mm=mask[lo:lo+64];n=len(xx)
                context=model.enc(xx,mm).repeat_interleave(count,0)
                z=torch.randn(n*count,4,device=device)
                for k in reversed(range(steps)):
                    t=torch.full((len(z),),k,device=device)
                    noise=model(z,t,context)
                    x0=((z-torch.sqrt(1-bar[k])*noise)/torch.sqrt(bar[k])).clamp(-5,5)
                    prev=bar[k-1] if k else torch.tensor(1.,device=device)
                    mean=beta[k]*torch.sqrt(prev)/(1-bar[k])*x0+(1-prev)*torch.sqrt(alpha[k])/(1-bar[k])*z
                    variance=beta[k]*(1-prev)/(1-bar[k]) if k else 0
                    z=mean+torch.sqrt(variance)*torch.randn_like(z) if k else mean
                outputs.append(inverse(z.cpu().numpy().reshape(n,count,4)*ys+ym))
            return np.concatenate(outputs)
    best=(float('inf'),None,0);wait=0
    for epoch in range(epochs or CFG['diffusion_epochs']):
        model.train()
        for idx in torch.randperm(len(xt),device=device).split(128):
            t=torch.randint(0,steps,(len(idx),),device=device);noise=torch.randn_like(yt[idx])
            z=torch.sqrt(bar[t,None])*yt[idx]+torch.sqrt(1-bar[t,None])*noise
            loss=nn.functional.mse_loss(model(z,t,model.enc(xt[idx],mt[idx])),noise)
            opt.zero_grad();loss.backward();nn.utils.clip_grad_norm_(model.parameters(),1);opt.step()
        if epoch%10==0:
            torch.manual_seed(seed+999)
            samples=sample(xv,mv,50);score=crps(val['y'][:,:2].sum(1),project(samples,val['H'][:,None])[:,:,:2].sum(2))
            if score<best[0]:best=(score,copy.deepcopy(model.state_dict()),epoch);wait=0
            else:wait+=1
            if wait>=4:break
    model.load_state_dict(best[1]);torch.manual_seed(seed+2000)
    samples=project(sample(xe,me,CFG['diffusion_samples']),test['H'][:,None])
    # Median of aggregate samples is calculated at each horizon, never by adding marginal medians.
    result['DDPM_samples']=samples
    torch.save({'state':model.state_dict(),'input_mean':scale.mean_,'input_scale':scale.scale_,'target_mean':ym,'target_scale':ys,'seed':seed},RESULT/f'ddpm_{seed}.pt')
    details['ddpm_best_epoch']=best[2];details['ddpm_val_CRPS_h2']=best[0]
    details['ddpm_denoised_clip_standardized']=5
    return result,details
def crps(y,samples):
    s=np.sort(samples,axis=1);n=s.shape[1];weights=(2*np.arange(1,n+1)-n-1)
    return float(np.mean(np.mean(np.abs(s-y[:,None]),1)-np.sum(s*weights,1)/(n*n)))
def train_rating(groups,seed,epochs=None):
    torch.manual_seed(seed);device=torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    subset=[arrays(g[3]) for g in groups]
    scale=StandardScaler().fit(subset[0]['seq'][~subset[0]['mask']])
    tensors=[]
    for data,g in zip(subset,groups):
        x=scale.transform(data['seq'].reshape(-1,10)).reshape(-1,8,10);x[data['mask']]=0
        tensors.append((torch.tensor(x,dtype=torch.float32,device=device),torch.tensor(data['mask'],device=device)))
    delta=groups[0][2]-groups[0][1];mean=delta.mean();std=max(delta.std(),.1)
    target=torch.tensor((delta-mean)/std,dtype=torch.float32,device=device)
    model=Forecast(1).to(device);opt=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.01)
    best=(float('inf'),None,0);wait=0
    for epoch in range(epochs or CFG['transformer_epochs']):
        model.train()
        for idx in torch.randperm(len(target),device=device).split(128):
            loss=nn.functional.smooth_l1_loss(model(tensors[0][0][idx],tensors[0][1][idx])[:,0],target[idx])
            opt.zero_grad();loss.backward();nn.utils.clip_grad_norm_(model.parameters(),1);opt.step()
        model.eval()
        with torch.no_grad():p=np.clip(groups[1][1]+model(*tensors[1])[:,0].cpu().numpy()*std+mean,1,10)
        error=mae(groups[1][2],p)
        if error<best[0]:best=(error,copy.deepcopy(model.state_dict()),epoch);wait=0
        else:wait+=1
        if wait>=20:break
    model.load_state_dict(best[1]);model.eval()
    with torch.no_grad():p=np.clip(groups[2][1]+model(*tensors[2])[:,0].cpu().numpy()*std+mean,1,10)
    torch.save({'state':model.state_dict(),'input_mean':scale.mean_,'input_scale':scale.scale_,'target_mean':mean,'target_scale':std,'seed':seed},RESULT/f'rating_transformer_{seed}.pt')
    return p,{'best_epoch':best[2],'validation_MAE':best[0]}
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--deep',action='store_true');parser.add_argument('--seed',type=int,action='append');parser.add_argument('--epochs',type=int)
    a=parser.parse_args()
    rows=[json.loads(line) for line in (ROOT/'data/experiments/panel.jsonl').open()]
    groups=[arrays([r for r in rows if r['split']==s]) for s in ['train','validation','test']]
    train,val,test=groups
    assert all(len(g['rows'])>=10 for g in groups),'Insufficient mature temporal cohorts; collect more weeks'
    print('COHORTS',[len(g['rows']) for g in groups],flush=True)
    scores=[];predictions=[];settings={}
    def record(name,p,seed=None):
        p=project(p,test['H'])
        scores.append({'task':'growth','model':name,'seed':seed,**growth_metrics(test['y'],p,test['H'])})
        for i,r in enumerate(test['rows']):
            for h in [1,2,4]:
                predictions.append({'task':'growth','model':name,'seed':seed,'subject_id':r['subject_id'],'origin':r['origin'],'horizon':h,'actual':test['y'][i,:h].sum(),'prediction':p[i,:h].sum()})
    means=np.asarray([np.diff(r['history_H']).mean() for r in test['rows']])
    record('Mean_growth_ARIMA_010_drift',np.repeat(means[:,None],4,1))
    # Pooled AR(1): deduplicated within-work lag pairs, never concatenating works.
    pairs={}
    for r in train['rows']:
        gs=np.diff(r['history_H'])
        for j in range(1,len(gs)):pairs[(r['subject_id'],j)]=(gs[j-1],gs[j])
    lag=np.array(list(pairs.values()))
    ar=Ridge(alpha=1).fit(transform(lag[:,0,None]),transform(lag[:,1]))
    previous=transform(np.asarray([np.diff(r['history_H'])[-1] for r in test['rows']]))[:,None];paths=[]
    for j in range(4):previous=ar.predict(previous)[:,None];paths.append(inverse(previous[:,0]))
    record('Pooled_AR1',np.stack(paths,1))
    for key,name in [('X','Pooled_ARX'),('XB','Pooled_ARX_plus_source_tags')]:
        model,alpha=ridge_fit(train[key],val[key],transform(train['y']),lambda p:growth_metrics(val['y'],inverse(p),val['H'])['MAE_h2'])
        record(name,inverse(model.predict(test[key])));settings[name]={'alpha':alpha}
    paths=[];fallback=0;convergence=0
    for r in test['rows']:
        h=r['history_H'];drift=np.diff(h).mean()
        try:
            if len(h)<6:raise ValueError('too short')
            with warnings.catch_warnings(record=True) as ww:
                fit=ARIMA(h,order=(1,1,0),trend='t').fit()
            if not fit.mle_retvals.get('converged',False):raise ValueError('not converged')
            convergence+=sum('converg' in str(w.message).lower() for w in ww)
            levels=np.asarray(fit.forecast(4));paths.append(np.diff(np.r_[h[-1],levels]))
        except Exception:fallback+=1;paths.append([drift]*4)
    record('ARIMA_110_with_drift_fallback',np.asarray(paths));settings['ARIMA']={'fallback_windows':fallback,'total_windows':len(paths),'convergence_warnings':convergence}
    # Rating task is separately scored; it does not replace popularity.
    rg=[]
    for group in groups:
        keep=[i for i,r in enumerate(group['rows']) if r['score'] is not None and r['endpoint_score'] is not None and r['origin'] in [3,4]]
        rg.append((group['X'][keep],np.array([group['rows'][i]['score'] for i in keep]),np.array([group['rows'][i]['endpoint_score'] for i in keep]),[group['rows'][i] for i in keep],group['XB'][keep]))
    if all(len(g[0])>=10 for g in rg):
        rt,rv,re=rg
        rating_preds={'Current_rating':re[1]}
        for name,key,cols in [('Rating_history_ridge',0,[4,5,9,10,11,12]),('Rating_full_ridge',0,list(range(rt[0].shape[1]))),('Rating_plus_source_tags',4,list(range(rt[4].shape[1])))]:
            model,alpha=ridge_fit(rt[key][:,cols],rv[key][:,cols],rt[2]-rt[1],lambda p:mae(rv[2],np.clip(rv[1]+p,1,10)))
            rating_preds[name]=np.clip(re[1]+model.predict(re[key][:,cols]),1,10)
            settings[name]={'alpha':alpha}
        for name,p in rating_preds.items():
            for origin in [3,4]:
                idx=[i for i,r in enumerate(re[3]) if r['origin']==origin]
                scores.append({'task':'rating_week12','model':name,'origin':origin,'n':len(idx),'MAE':mae(re[2][idx],p[idx])})
            for i,r in enumerate(re[3]):predictions.append({'task':'rating_week12','model':name,'subject_id':r['subject_id'],'origin':r['origin'],'actual':re[2][i],'prediction':p[i]})
    # Thresholds use unique training works, separately for TV/WEB.
    unique={r['subject_id']:r for r in train['rows']};thresholds={}
    for platform in [0,1]:
        hh=[r['endpoint_H'] for r in unique.values() if int(r['x'][-1])==platform]
        thresholds[platform]=float(np.quantile(hh,.8))
    def labels(group):return np.array([int(r['endpoint_H']>=thresholds[int(r['x'][-1])]) for r in group['rows']])
    yt,yv,ye=map(labels,groups)
    for name,key,cols in [('Current_scale_logistic','X',[0]),('Logistic_full','X',list(range(train['X'].shape[1]))),('Logistic_plus_source_tags','XB',list(range(train['XB'].shape[1])))]:
        best=None
        for c in [.01,.1,1,10]:
            m=make_pipeline(StandardScaler(),LogisticRegression(C=c,max_iter=1000))
            m.fit(train[key][:,cols],yt)
            b=brier_score_loss(yv,m.predict_proba(val[key][:,cols])[:,1])
            if best is None or b<best[0]:best=(b,m,c)
        p=best[1].predict_proba(test[key][:,cols])[:,1];settings[name]={'C':best[2]}
        for origin in [3,4,6,8]:
            for subgroup in ['all','not_yet_hot']:
                idx=np.array([i for i,r in enumerate(test['rows']) if r['origin']==origin and (subgroup=='all' or max(r['history_H'])<thresholds[int(r['x'][-1])])],dtype=int)
                if not len(idx):continue
                y=ye[idx];pp=p[idx]
                scores.append({'task':'hot_week12','model':name,'origin':origin,'subgroup':subgroup,'n':len(idx),'positive_rate':float(y.mean()),'AP':float(average_precision_score(y,pp)) if y.sum() else None,'Brier':float(brier_score_loss(y,pp)),
                    'precision_at_05':float(precision_score(y,pp>=.5,zero_division=0)),'recall_at_05':float(recall_score(y,pp>=.5,zero_division=0))})
        for i,r in enumerate(test['rows']):
            predictions.append({'task':'hot_week12','model':name,'subject_id':r['subject_id'],'origin':r['origin'],'actual':int(ye[i]),'prediction':p[i],'not_yet_hot':max(r['history_H'])<thresholds[int(r['x'][-1])]})
    settings['hot_thresholds']=thresholds
    if a.deep:
        for seed in a.seed or CFG['seeds']:
            result,details=train_deep(train,val,test,seed,epochs=a.epochs)
            record('Transformer',result['Transformer'],seed)
            samples=result['DDPM_samples']
            sc={'task':'growth_probability','model':'Conditional_DDPM','seed':seed}
            # A competitive distribution baseline uses train-only signed-log ARX residual vectors.
            ridge,alpha=ridge_fit(train['X'],val['X'],transform(train['y']),lambda p:growth_metrics(val['y'],inverse(p),val['H'])['MAE_h2'])
            residuals=transform(train['y'])-ridge.predict(train['X'])
            rng=np.random.default_rng(seed)
            drawn=residuals[rng.integers(len(residuals),size=(len(test['rows']),CFG['diffusion_samples']))]
            empirical=project(inverse(ridge.predict(test['X'])[:,None,:]+drawn),test['H'][:,None])
            for name,paths in [('Conditional_DDPM',samples),('ARX_residual_bootstrap',empirical)]:
                sc={'task':'growth_probability','model':name,'seed':seed}
                for h in [1,2,4]:
                    agg=paths[:,:,:h].sum(2);y=test['y'][:,:h].sum(1);lo,hi=np.quantile(agg,[.05,.95],axis=1)
                    sc.update({f'MAE_h{h}':mae(y,np.median(agg,axis=1)),f'CRPS_h{h}':crps(y,agg),f'coverage90_h{h}':float(np.mean((y>=lo)&(y<=hi))),f'width90_h{h}':float(np.mean(hi-lo))})
                    for i,r in enumerate(test['rows']):predictions.append({'task':'growth','model':name,'seed':seed,'subject_id':r['subject_id'],'origin':r['origin'],'horizon':h,'actual':y[i],'prediction':np.median(agg[i]),'lo90':lo[i],'hi90':hi[i]})
                scores.append(sc)
            settings[f'deep_{seed}']=details
            if all(len(g[0])>=10 for g in rg):
                pp,rr=train_rating(rg,seed,epochs=a.epochs)
                settings[f'rating_transformer_{seed}']=rr
                for origin in [3,4]:
                    idx=[i for i,r in enumerate(rg[2][3]) if r['origin']==origin]
                    scores.append({'task':'rating_week12','model':'Rating_Transformer','seed':seed,'origin':origin,'n':len(idx),'MAE':mae(rg[2][2][idx],pp[idx])})
                for i,r in enumerate(rg[2][3]):predictions.append({'task':'rating_week12','model':'Rating_Transformer','seed':seed,'subject_id':r['subject_id'],'origin':r['origin'],'actual':rg[2][2][i],'prediction':pp[i]})
            np.savez_compressed(RESULT/f'ddpm_paths_{seed}.npz',paths=samples)
            pd.DataFrame(scores).to_csv(RESULT/'metrics.csv',index=False)
            pd.DataFrame(predictions).to_csv(RESULT/'predictions.csv',index=False)
            (RESULT/'settings.json').write_text(json.dumps(settings,indent=2),encoding='utf-8')
            print('DEEP_COMPLETE',seed,flush=True)
    pd.DataFrame(scores).to_csv(RESULT/'metrics.csv',index=False)
    pd.DataFrame(predictions).to_csv(RESULT/'predictions.csv',index=False)
    (RESULT/'settings.json').write_text(json.dumps(settings,indent=2),encoding='utf-8')
    print(pd.DataFrame(scores).to_string(index=False),flush=True)
if __name__=='__main__':main()
