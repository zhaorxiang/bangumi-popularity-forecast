"""Neural models whose sole numerical target is week-12 platform rating."""
import copy,math
import numpy as np
import torch
from torch import nn
from sklearn.preprocessing import StandardScaler
def crps(y,samples):
    samples=np.sort(samples,axis=1);n=samples.shape[1];w=2*np.arange(1,n+1)-n-1
    return float(np.mean(np.abs(samples-y[:,None]).mean(1)-(samples*w).sum(1)/(n*n)))
def prepare(rows):
    seq=np.zeros((len(rows),4,len(rows[0]["seq"][0])));mask=np.ones((len(rows),4),bool)
    for i,r in enumerate(rows):seq[i,:r['origin']]=r['seq'];mask[i,:r['origin']]=False
    return {'rows':rows,'seq':seq,'mask':mask,'current':np.array([r['current_score'] for r in rows]),'y':np.array([r['target_score'] for r in rows]),
        'delta':np.array([r['target_delta'] for r in rows]),'x_core':np.array([r['x_core'] for r in rows]),'x_full':np.array([r['x_full'] for r in rows]),'x_source':np.array([r['x_source'] for r in rows])}
class Encoder(nn.Module):
    def __init__(self,input_dim=10):
        super().__init__();self.input=nn.Linear(input_dim,32);self.position=nn.Parameter(torch.randn(1,4,32)*.02)
        self.layers=nn.TransformerEncoder(nn.TransformerEncoderLayer(32,4,64,.1,batch_first=True),1)
    def forward(self,x,mask):
        hidden=self.layers(self.input(x)+self.position,src_key_padding_mask=mask)
        return hidden[torch.arange(len(x),device=x.device),(~mask).sum(1)-1]
class RatingTransformer(nn.Module):
    def __init__(self,input_dim=10):super().__init__();self.encoder=Encoder(input_dim);self.head=nn.Linear(32,1)
    def forward(self,x,mask):return self.head(self.encoder(x,mask))
class RatingDenoiser(nn.Module):
    def __init__(self,steps,input_dim=10):
        super().__init__();self.steps=steps;self.encoder=Encoder(input_dim)
        self.head=nn.Sequential(nn.Linear(37,64),nn.SiLU(),nn.Linear(64,64),nn.SiLU(),nn.Linear(64,1))
    def forward(self,z,t,context):
        t=t.float()/self.steps
        emb=torch.stack([t,torch.sin(t*math.pi),torch.cos(t*math.pi),t*t],1)
        return self.head(torch.cat([context,z,emb],1))
def fit_neural(groups,cfg,seed,out):
    torch.set_num_threads(4);torch.manual_seed(seed);np.random.seed(seed)
    device=torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    train,val,test=groups
    scale=StandardScaler().fit(train['seq'][~train['mask']]);mean=train['delta'].mean();std=max(.1,train['delta'].std())
    tensors=[]
    for g in groups:
        x=scale.transform(g['seq'].reshape(-1,g['seq'].shape[-1])).reshape(-1,4,g['seq'].shape[-1]);x[g['mask']]=0
        if cfg.get('drop_constant_inputs',False):x[...,scale.var_<1e-12]=0
        tensors.append((torch.tensor(x,dtype=torch.float32,device=device),torch.tensor(g['mask'],device=device)))
    xt,mt=tensors[0];xv,mv=tensors[1];xe,me=tensors[2]
    target=torch.tensor((train['delta']-mean)/std,dtype=torch.float32,device=device)[:,None]
    model=RatingTransformer(xt.shape[-1]).to(device);opt=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.01)
    best=(float('inf'),None,0);wait=0
    for epoch in range(cfg['transformer_epochs']):
        model.train()
        for idx in torch.randperm(len(xt),device=device).split(64):
            loss=nn.functional.smooth_l1_loss(model(xt[idx],mt[idx]),target[idx])
            opt.zero_grad();loss.backward();nn.utils.clip_grad_norm_(model.parameters(),1);opt.step()
        model.eval()
        with torch.no_grad():p=np.clip(val['current']+model(xv,mv)[:,0].cpu().numpy()*std+mean,1,10)
        error=float(np.abs(p-val['y']).mean())
        if error<best[0]:best=(error,copy.deepcopy(model.state_dict()),epoch);wait=0
        else:wait+=1
        if wait>=20:break
    model.load_state_dict(best[1]);model.eval()
    with torch.no_grad():point=np.clip(test['current']+model(xe,me)[:,0].cpu().numpy()*std+mean,1,10)
    common={'input_mean':scale.mean_,'input_scale':scale.scale_,'delta_mean':mean,'delta_scale':std,'seed':seed,'target':'score_week12'}
    if cfg.get('drop_constant_inputs',False):common['constant_input_mask']=scale.var_<1e-12
    torch.save(dict(common,state=model.state_dict()),out/f'rating_transformer_{seed}.pt')
    detail={'seed':seed,'device':str(device),'transformer_best_epoch':best[2],'transformer_val_MAE':best[0]}
    torch.manual_seed(seed+1000)
    steps=cfg['diffusion_steps'];model=RatingDenoiser(steps,xt.shape[-1]).to(device);opt=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.01)
    grid=torch.linspace(0,1,steps+1,device=device);ab=torch.cos((grid+.008)/1.008*math.pi/2)**2;ab=ab/ab[0]
    beta=(1-ab[1:]/ab[:-1]).clamp(.0001,.999);alpha=1-beta;bar=torch.cumprod(alpha,0)
    def sample(x,mask,count):
        model.eval();output=[]
        with torch.no_grad():
            for lo in range(0,len(x),64):
                xx=x[lo:lo+64];context=model.encoder(xx,mask[lo:lo+64]).repeat_interleave(count,0)
                z=torch.randn(len(xx)*count,1,device=device)
                for k in reversed(range(steps)):
                    t=torch.full((len(z),),k,device=device);noise=model(z,t,context)
                    x0=((z-torch.sqrt(1-bar[k])*noise)/torch.sqrt(bar[k])).clamp(-5,5)
                    prev=bar[k-1] if k else torch.tensor(1.,device=device)
                    m=beta[k]*torch.sqrt(prev)/(1-bar[k])*x0+(1-prev)*torch.sqrt(alpha[k])/(1-bar[k])*z
                    variance=beta[k]*(1-prev)/(1-bar[k]) if k else 0
                    z=m+torch.sqrt(variance)*torch.randn_like(z) if k else m
                output.append(z.cpu().numpy().reshape(len(xx),count)*std+mean)
        return np.concatenate(output)
    best=(float('inf'),None,0);wait=0
    for epoch in range(cfg['diffusion_epochs']):
        model.train()
        for idx in torch.randperm(len(xt),device=device).split(64):
            t=torch.randint(0,steps,(len(idx),),device=device);noise=torch.randn_like(target[idx])
            z=torch.sqrt(bar[t,None])*target[idx]+torch.sqrt(1-bar[t,None])*noise
            loss=nn.functional.mse_loss(model(z,t,model.encoder(xt[idx],mt[idx])),noise)
            opt.zero_grad();loss.backward();nn.utils.clip_grad_norm_(model.parameters(),1);opt.step()
        if epoch%10==0:
            state=torch.random.get_rng_state();cuda_state=torch.cuda.get_rng_state() if device.type=='cuda' else None
            torch.manual_seed(seed+999)
            draws=np.clip(val['current'][:,None]+sample(xv,mv,50),1,10);score=crps(val['y'],draws)
            torch.random.set_rng_state(state)
            if cuda_state is not None:torch.cuda.set_rng_state(cuda_state)
            if score<best[0]:best=(score,copy.deepcopy(model.state_dict()),epoch);wait=0
            else:wait+=1
            if wait>=4:break
    model.load_state_dict(best[1]);torch.manual_seed(seed+2000)
    draws=np.clip(test['current'][:,None]+sample(xe,me,cfg['diffusion_samples']),1,10)
    torch.save(dict(common,state=model.state_dict(),denoised_clip=5),out/f'rating_ddpm_{seed}.pt')
    detail.update(ddpm_best_epoch=best[2],ddpm_val_CRPS=best[0])
    return point,draws,detail
