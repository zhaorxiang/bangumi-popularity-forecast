"""Capacity-controlled rating models; fitting never receives a test set."""
import copy
import math
from pathlib import Path
import time
import numpy as np
import torch
from torch import nn
from sklearn.preprocessing import StandardScaler


def crps_rows(y, samples):
    x=np.sort(samples,axis=1);n=x.shape[1]
    return np.abs(x-y[:,None]).mean(1)-(x*(2*np.arange(1,n+1)-n-1)).sum(1)/(n*n)


def arrays(rows, relative=False):
    channels=11 if relative else 10
    seq=np.zeros((len(rows),4,channels));mask=np.ones((len(rows),4),bool)
    for i,r in enumerate(rows):
        x=np.array(r['seq'],dtype=float)
        if relative:
            x[:,0]=np.where(x[:,1]>0,x[:,0]-r['current_score'],0)
            x=np.column_stack([x,np.full(len(x),r['current_score'])])
        seq[i,:r['origin']]=x;mask[i,:r['origin']]=False
    return {'rows':rows,'seq':seq,'mask':mask,'current':np.array([r['current_score'] for r in rows]),
        'y':np.array([r['target_score'] for r in rows]),'delta':np.array([r['target_delta'] for r in rows])}


class Encoder(nn.Module):
    def __init__(self,width,channels=10,dropout=.1):
        super().__init__();self.input=nn.Linear(channels,width)
        self.position=nn.Parameter(torch.randn(1,4,width)*.02)
        self.layers=nn.TransformerEncoder(nn.TransformerEncoderLayer(width,4,width*2,dropout,batch_first=True),1)
    def forward(self,x,mask):
        h=self.layers(self.input(x)+self.position,src_key_padding_mask=mask)
        return h[torch.arange(len(x),device=x.device),(~mask).sum(1)-1]


class PointModel(nn.Module):
    def __init__(self,recipe,mean=0.,std=1.):
        super().__init__();d=recipe['width']
        self.encoder=Encoder(d,11 if recipe['relative_score'] else 10,recipe['dropout'])
        self.head=nn.Linear(d,1)
        if recipe['zero_head']:
            nn.init.zeros_(self.head.weight);nn.init.constant_(self.head.bias,-mean/std)
    def forward(self,x,mask):return self.head(self.encoder(x,mask))


class Denoiser(nn.Module):
    def __init__(self,recipe,steps):
        super().__init__();d=recipe['width'];self.steps=steps
        self.encoder=Encoder(d,11 if recipe['relative_score'] else 10,recipe['dropout'])
        self.head=nn.Sequential(nn.Linear(d+5,2*d),nn.SiLU(),nn.Linear(2*d,2*d),nn.SiLU(),nn.Linear(2*d,1))
    def forward(self,z,t,context):
        t=t.float()/self.steps
        emb=torch.stack([t,torch.sin(t*math.pi),torch.cos(t*math.pi),t*t],1)
        return self.head(torch.cat([context,z,emb],1))


def tensorize(a,scale,device):
    x=scale.transform(a['seq'].reshape(-1,a['seq'].shape[-1])).reshape(a['seq'].shape)
    x[a['mask']]=0
    return torch.tensor(x,dtype=torch.float32,device=device),torch.tensor(a['mask'],device=device)


def fit_inputs(train_rows,val_rows,recipe,seed):
    torch.set_num_threads(4);torch.manual_seed(seed);np.random.seed(seed)
    device=torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    train=arrays(train_rows,recipe['relative_score']);val=arrays(val_rows,recipe['relative_score'])
    scale=StandardScaler().fit(train['seq'][~train['mask']])
    mean=float(train['delta'].mean());std=max(.1,float(train['delta'].std()))
    xt,mt=tensorize(train,scale,device);xv,mv=tensorize(val,scale,device)
    target=torch.tensor((train['delta']-mean)/std,dtype=torch.float32,device=device)[:,None]
    metadata={'input_mean':scale.mean_,'input_scale':scale.scale_,'delta_mean':mean,'delta_scale':std,
        'seed':seed,'recipe':recipe,'target':'score_week12'}
    return device,train,val,xt,mt,xv,mv,target,metadata


def fit_point(train_rows,val_rows,recipe,cfg,seed,path):
    begin=time.perf_counter()
    device,train,val,xt,mt,xv,mv,target,meta=fit_inputs(train_rows,val_rows,recipe,seed)
    model=PointModel(recipe,meta['delta_mean'],meta['delta_scale']).to(device)
    opt=torch.optim.AdamW(model.parameters(),lr=cfg['learning_rate'],weight_decay=recipe['weight_decay'])
    best=(float('inf'),None,0);wait=0;curves=[]
    for epoch in range(cfg['transformer_epochs']):
        model.train();losses=[]
        for idx in torch.randperm(len(xt),device=device).split(cfg['batch_size']):
            prediction=model(xt[idx],mt[idx])
            loss=nn.functional.l1_loss(prediction,target[idx]) if recipe['point_loss']=='mae' else nn.functional.smooth_l1_loss(prediction,target[idx])
            opt.zero_grad();loss.backward();nn.utils.clip_grad_norm_(model.parameters(),1);opt.step()
            losses.append(float(loss.detach()))
        model.eval()
        with torch.no_grad():
            tp=np.clip(train['current']+model(xt,mt)[:,0].cpu().numpy()*meta['delta_scale']+meta['delta_mean'],1,10)
            vp=np.clip(val['current']+model(xv,mv)[:,0].cpu().numpy()*meta['delta_scale']+meta['delta_mean'],1,10)
        error=float(np.abs(vp-val['y']).mean())
        curves.append({'epoch':epoch,'train_loss':float(np.mean(losses)),'train_MAE':float(np.abs(tp-train['y']).mean()),'validation_MAE':error})
        if error<best[0]:best=(error,copy.deepcopy(model.state_dict()),epoch);wait=0
        else:wait+=1
        if wait>=cfg['point_patience']:break
    model.load_state_dict(best[1]);model.eval()
    with torch.no_grad():
        td=model(xt,mt)[:,0].cpu().numpy()*meta['delta_scale']+meta['delta_mean']
        vd=model(xv,mv)[:,0].cpu().numpy()*meta['delta_scale']+meta['delta_mean']
    meta.update(state=model.state_dict(),family='Transformer',best_epoch=best[2])
    torch.save(meta,path)
    return {'val_delta':vd,'curves':curves,'best_epoch':best[2],
        'train_MAE':float(np.abs(np.clip(train['current']+td,1,10)-train['y']).mean()),
        'validation_MAE':best[0],'parameters':sum(p.numel() for p in model.parameters()),
        'seconds':time.perf_counter()-begin,'checkpoint':str(path)}


def schedule(steps,device):
    grid=torch.linspace(0,1,steps+1,device=device)
    ab=torch.cos((grid+.008)/1.008*math.pi/2)**2;ab=ab/ab[0]
    beta=(1-ab[1:]/ab[:-1]).clamp(.0001,.999);alpha=1-beta
    return beta,alpha,torch.cumprod(alpha,0)


def velocity_target(x0,noise,bar):
    return torch.sqrt(bar)*noise-torch.sqrt(1-bar)*x0


def to_clean(z,prediction,bar,parameterization):
    if parameterization=='v':return torch.sqrt(bar)*z-torch.sqrt(1-bar)*prediction
    return (z-torch.sqrt(1-bar)*prediction)/torch.sqrt(bar)


def sample(model,x,mask,count,meta,cfg):
    model.eval();output=[];device=x.device
    beta,alpha,bar=schedule(cfg['diffusion_steps'],device)
    with torch.no_grad():
        for lo in range(0,len(x),64):
            xx=x[lo:lo+64]
            context=model.encoder(xx,mask[lo:lo+64]).repeat_interleave(count,0)
            z=torch.randn(len(xx)*count,1,device=device)
            for k in reversed(range(cfg['diffusion_steps'])):
                t=torch.full((len(z),),k,device=device)
                prediction=model(z,t,context)
                x0=to_clean(z,prediction,bar[k],meta['recipe']['parameterization']).clamp(-5,5)
                prev=bar[k-1] if k else torch.tensor(1.,device=device)
                m=beta[k]*torch.sqrt(prev)/(1-bar[k])*x0+(1-prev)*torch.sqrt(alpha[k])/(1-bar[k])*z
                variance=beta[k]*(1-prev)/(1-bar[k]) if k else 0
                z=m+torch.sqrt(variance)*torch.randn_like(z) if k else m
            output.append(z.cpu().numpy().reshape(len(xx),count)*meta['delta_scale']+meta['delta_mean'])
    return np.concatenate(output)


def fixed_noise_loss(model,x,mask,delta,meta,cfg,seed):
    model.eval();torch.manual_seed(seed)
    _,_,bar=schedule(cfg['diffusion_steps'],x.device)
    target=torch.tensor((delta-meta['delta_mean'])/meta['delta_scale'],dtype=torch.float32,device=x.device)[:,None]
    with torch.no_grad():
        t=torch.randint(0,cfg['diffusion_steps'],(len(x),),device=x.device);noise=torch.randn_like(target)
        z=torch.sqrt(bar[t,None])*target+torch.sqrt(1-bar[t,None])*noise
        expected=velocity_target(target,noise,bar[t,None]) if meta['recipe']['parameterization']=='v' else noise
        return float(nn.functional.mse_loss(model(z,t,model.encoder(x,mask)),expected))


def fit_diffusion(train_rows,val_rows,recipe,cfg,seed,path):
    begin=time.perf_counter()
    device,train,val,xt,mt,xv,mv,target,meta=fit_inputs(train_rows,val_rows,recipe,seed)
    torch.manual_seed(seed+1000)
    model=Denoiser(recipe,cfg['diffusion_steps']).to(device)
    opt=torch.optim.AdamW(model.parameters(),lr=cfg['learning_rate'],weight_decay=recipe['weight_decay'])
    _,_,bar=schedule(cfg['diffusion_steps'],device)
    best=(float('inf'),None,0);wait=0;curves=[]
    for epoch in range(cfg['diffusion_epochs']):
        model.train();losses=[]
        for idx in torch.randperm(len(xt),device=device).split(cfg['batch_size']):
            t=torch.randint(0,cfg['diffusion_steps'],(len(idx),),device=device);noise=torch.randn_like(target[idx])
            z=torch.sqrt(bar[t,None])*target[idx]+torch.sqrt(1-bar[t,None])*noise
            expected=velocity_target(target[idx],noise,bar[t,None]) if recipe['parameterization']=='v' else noise
            loss=nn.functional.mse_loss(model(z,t,model.encoder(xt[idx],mt[idx])),expected)
            opt.zero_grad();loss.backward();nn.utils.clip_grad_norm_(model.parameters(),1);opt.step()
            losses.append(float(loss.detach()))
        if epoch%cfg['diffusion_validation_every']==0:
            state=torch.random.get_rng_state();cuda_state=torch.cuda.get_rng_state() if device.type=='cuda' else None
            train_noise=fixed_noise_loss(model,xt,mt,train['delta'],meta,cfg,seed+800)
            val_noise=fixed_noise_loss(model,xv,mv,val['delta'],meta,cfg,seed+801)
            torch.manual_seed(seed+999)
            draws=np.clip(val['current'][:,None]+sample(model,xv,mv,cfg['validation_samples'],meta,cfg),1,10)
            score=float(crps_rows(val['y'],draws).mean())
            torch.random.set_rng_state(state)
            if cuda_state is not None:torch.cuda.set_rng_state(cuda_state)
            curves.append({'epoch':epoch,'train_loss':float(np.mean(losses)),
                'train_fixed_noise_MSE':train_noise,'validation_fixed_noise_MSE':val_noise,'validation_CRPS':score})
            if score<best[0]:best=(score,copy.deepcopy(model.state_dict()),epoch);wait=0
            else:wait+=1
            if wait>=cfg['diffusion_patience']:break
    model.load_state_dict(best[1]);torch.manual_seed(seed+999)
    vd=sample(model,xv,mv,cfg['test_samples'],meta,cfg)
    torch.manual_seed(seed+998)
    td=sample(model,xt,mt,50,meta,cfg)
    meta.update(state=model.state_dict(),family='DDPM',best_epoch=best[2])
    torch.save(meta,path)
    return {'val_draws':vd,'curves':curves,'best_epoch':best[2],
        'train_CRPS':float(crps_rows(train['y'],np.clip(train['current'][:,None]+td,1,10)).mean()),
        'validation_CRPS':float(crps_rows(val['y'],np.clip(val['current'][:,None]+vd,1,10)).mean()),
        'validation_checkpoint_CRPS':best[0],'parameters':sum(p.numel() for p in model.parameters()),
        'seconds':time.perf_counter()-begin,'checkpoint':str(path)}


def predict_checkpoint(path,rows,cfg):
    meta=torch.load(path,map_location='cpu')
    device=torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    a=arrays(rows,meta['recipe']['relative_score'])
    scale=StandardScaler();scale.mean_=meta['input_mean'];scale.scale_=meta['input_scale'];scale.var_=scale.scale_**2;scale.n_features_in_=len(scale.mean_)
    x,mask=tensorize(a,scale,device)
    if meta['family']=='Transformer':
        model=PointModel(meta['recipe']).to(device);model.load_state_dict(meta['state']);model.eval()
        with torch.no_grad():return model(x,mask)[:,0].cpu().numpy()*meta['delta_scale']+meta['delta_mean']
    model=Denoiser(meta['recipe'],cfg['diffusion_steps']).to(device);model.load_state_dict(meta['state'])
    torch.manual_seed(meta['seed']+2000)
    return sample(model,x,mask,cfg['test_samples'],meta,cfg)
