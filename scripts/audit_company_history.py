"""Audit company-history provenance, time cutoffs, targets and numerical outputs."""
import collections,hashlib,json
from datetime import datetime,timedelta
from pathlib import Path
import numpy as np
import pandas as pd
import torch
from rating_models import prepare,RatingTransformer,crps
ROOT=Path(__file__).resolve().parents[1];DATA=ROOT/'data/company_history_v2';OUT=ROOT/'results/company_history_v2';DEST=ROOT/'docs/experiments/004_company_history'
def run():
    data=json.loads((DATA/'audit.json').read_text());settings=json.loads((OUT/'settings.json').read_text())
    assert settings['data']['panel_sha256']==data['panel_sha256']==hashlib.sha256((DATA/'panel.jsonl').read_bytes()).hexdigest()
    assert data['history_pool_sha256']==hashlib.sha256((DATA/'history_pool.jsonl').read_bytes()).hexdigest()
    assert json.loads((ROOT/'benchmarks/company_history_v2/verified_staff_positions.json').read_text())['animation_production']['position']==67
    rows=[json.loads(x) for x in (DATA/'panel.jsonl').open()];base=[json.loads(x) for x in (ROOT/'data/rating_experiments/panel.jsonl').open()];evidence=[json.loads(x) for x in (DATA/'evidence.jsonl').open()]
    pool={v['subject_id']:v for v in [json.loads(x) for x in (DATA/'history_pool.jsonl').open()]};assert len(pool)==data['history_works']==4925
    assert not set(pool).intersection(r['subject_id'] for r in base)
    earliest=sorted((ROOT/'data/company_history').glob('*/manifest.json'))[0].parent;manifest=json.loads((earliest/'manifest.json').read_text());assert manifest['whole_archive_sha256_verified']
    hist={v['id']:v for v in [json.loads(x) for x in (earliest/'anime.jsonl').open()]};production=collections.defaultdict(set)
    for c in json.loads((earliest/'company_credits.json').read_text()):
        if c['position']==67:production[c['subject_id']].add(c['person_id'])
    company_works=collections.defaultdict(set)
    for sid,p in pool.items():
        s=hist[sid];assert p['score']==s['score'] and p['N']==sum(s['score_details'].values())>=20
        assert datetime.fromisoformat(p['premiere']+'T00:00:00+08:00')+timedelta(weeks=12)<=datetime.fromisoformat(data['history_observed_at'])
        assert set(p['company_ids'])==production[sid]
        for c in p['company_ids']:company_works[c].add(sid)
    cached={};vocab=data['company_vocabulary'];assert vocab==sorted({c for e in evidence if e['split']=='train' for c in e['company_ids']})
    for r,b,e in zip(rows,base,evidence):
        for k in ['subject_id','split','origin','current_score','target_score','target_delta','input_latest','forecast_cutoff']:assert r[k]==b[k]
        assert [s[:10] for s in r['seq']]==b['seq']
        assert datetime.fromisoformat(data['history_observed_at'])<=datetime.fromisoformat(r['input_latest'])<=datetime.fromisoformat(r['forecast_cutoff'])
        path=ROOT/e['credit_manifest']
        if path not in cached:
            m=json.loads(path.read_text());assert m['position']==67 and m['company_type']==2 and m['member_CRC_checked_by_zipfile'];credits=collections.defaultdict(set)
            for c in json.loads((path.parent/'company_credits.json').read_text()):
                if c['position']==67:credits[c['subject_id']].add(c['person_id'])
            cached[path]=(m,credits)
        m,credits=cached[path];assert datetime.fromisoformat(m['exported_at'])<=datetime.fromisoformat(r['input_latest'])
        if e['mode']=='official_position_67':assert set(e['company_ids'])==credits[r['subject_id']] and all(c>0 for c in e['company_ids'])
        past=set().union(*(company_works[c] for c in e['company_ids'])) if e['company_ids'] else set();assert len(past)==e['prior_work_count']
        assert hashlib.sha256(json.dumps(sorted(past)).encode()).hexdigest()==e['prior_work_ids_sha256']
        scores=[pool[s]['score'] for s in sorted(past)];n=len(scores);mean=sum(scores)/n if n else data['global_prior_mean'];std=(sum((s-mean)**2 for s in scores)/n)**.5 if n else 0
        vector=[float(bool(e['company_ids'])),np.log1p(n),(sum(scores)+10*data['global_prior_mean'])/(n+10),std,sum(s>=8 for s in scores)/n if n else 0,float(not n),np.log1p(len(e['company_ids']))]
        assert np.max(np.abs(np.asarray(vector)-e['history_features']))<1e-10
        identity=[float(c in e['company_ids']) for c in vocab]+[float(any(c not in vocab for c in e['company_ids']))]
        assert np.allclose(r['x_background'],r['x_source']+vector+identity)
    test=prepare([r for r in rows if r['split']=='test']);lookup={(r['subject_id'],r['origin']):r['target_score'] for r in test['rows']}
    metrics=pd.read_csv(OUT/'metrics.csv');pred=pd.read_csv(OUT/'predictions.csv');point_checks=distribution_checks=checkpoint_checks=0
    for _,p in pred.iterrows():assert p.actual==lookup[p.subject_id,p.origin] and 1<=p.prediction<=10
    for _,m in metrics.iterrows():
        p=pred[(pred.model==m['model'])&(pred.origin==m.origin)]
        if not pd.isna(m.seed):p=p[p.seed==m.seed]
        assert len(p)==124 and abs(abs(p.actual-p.prediction).mean()-m.MAE)<1e-10
        assert abs(np.sqrt(((p.actual-p.prediction)**2).mean())-m.RMSE)<1e-10;point_checks+=1
    for seed in [17,42,101]:
        state=torch.load(OUT/f'rating_transformer_{seed}.pt',map_location='cpu');model=RatingTransformer(test['seq'].shape[-1]);model.load_state_dict(state['state']);model.eval()
        xx=(test['seq']-state['input_mean'])/state['input_scale'];xx[test['mask']]=0;xx[...,state['constant_input_mask']]=0
        with torch.no_grad():p=np.clip(test['current']+model(torch.tensor(xx,dtype=torch.float32),torch.tensor(test['mask']))[:,0].numpy()*state['delta_scale']+state['delta_mean'],1,10)
        saved=pred[(pred.model=='Company_Transformer')&(pred.seed==seed)].set_index(['subject_id','origin'])
        assert max(abs(p[i]-saved.loc[(r['subject_id'],r['origin'])].prediction) for i,r in enumerate(test['rows']))<1e-4;checkpoint_checks+=1
        samples=np.load(OUT/f'company_samples_{seed}.npz')['scores'];assert samples.shape==(248,100) and np.isfinite(samples).all() and samples.min()>=1 and samples.max()<=10
        direct=np.abs(samples[:5]-test['y'][:5,None]).mean()-.5*np.abs(samples[:5,:,None]-samples[:5,None,:]).mean();assert abs(direct-crps(test['y'][:5],samples[:5]))<1e-10
        for t in [3,4]:
            ix=np.array([i for i,r in enumerate(test['rows']) if r['origin']==t]);m=metrics[(metrics.model=='Company_DDPM')&(metrics.seed==seed)&(metrics.origin==t)].iloc[0];lo,hi=np.quantile(samples[ix],[.05,.95],axis=1);y=test['y'][ix]
            assert abs(crps(y,samples[ix])-m.CRPS)<1e-10 and abs(((y>=lo)&(y<=hi)).mean()-m.coverage90)<1e-10
            assert abs((hi-lo).mean()-m.width90)<1e-10;distribution_checks+=1
    result={'all_passed':True,'history_works_checked':len(pool),'unchanged_origins_checked':len(rows),'point_metric_checks':point_checks,'distribution_checks':distribution_checks,'checkpoint_prediction_checks':checkpoint_checks,'panel_sha256':data['panel_sha256']}
    (DEST/'audit.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
if __name__=='__main__':run()
