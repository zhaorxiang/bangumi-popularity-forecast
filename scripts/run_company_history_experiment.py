"""Compare company identity, broad historical reputation and their combination."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from rating_models import prepare,fit_neural,crps
from run_experiments import choose_ridge
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'results/company_history_v2';DEST=ROOT/'docs/experiments/004_company_history'
def run():
    OUT.mkdir(parents=True,exist_ok=True);DEST.mkdir(parents=True,exist_ok=True)
    cfg=json.loads((ROOT/'configs/experiment.json').read_text());data=json.loads((ROOT/'data/company_history_v2/audit.json').read_text())
    baseline=json.loads((ROOT/'results/rating_experiment/settings.json').read_text())
    assert baseline['dataset_sha256']==data['base_dataset_sha256'] and baseline['config']==cfg
    cfg=dict(cfg,drop_constant_inputs=True)
    rows=[json.loads(x) for x in (ROOT/'data/company_history_v2/panel.jsonl').open()]
    groups=[prepare([r for r in rows if r['split']==split]) for split in ['train','validation','test']]
    for g in groups:
        for k in ['x_identity','x_history','x_background']:g[k]=np.asarray([r[k] for r in g['rows']])
    train,val,test=groups;metrics=[];predictions=[];settings={'config':cfg,'data':data,'ridge':{}}
    def record(name,point,seed=None,samples=None):
        point=np.clip(point,1,10)
        for t in [3,4]:
            ix=np.array([i for i,r in enumerate(test['rows']) if r['origin']==t]);y=test['y'][ix]
            result={'task':'rating_week12','model':name,'seed':seed,'origin':t,'works':len(ix),'MAE':float(abs(y-point[ix]).mean()),'RMSE':float(np.sqrt(((y-point[ix])**2).mean()))}
            if samples is not None:
                lo,hi=np.quantile(samples[ix],[.05,.95],axis=1)
                result.update(CRPS=crps(y,samples[ix]),coverage90=float(((y>=lo)&(y<=hi)).mean()),width90=float((hi-lo).mean()))
            metrics.append(result)
        for i,r in enumerate(test['rows']):predictions.append({'task':'rating_week12','model':name,'seed':seed,'subject_id':r['subject_id'],'origin':r['origin'],'actual':r['target_score'],'prediction':float(point[i])})
    def persist():
        pd.DataFrame(metrics).to_csv(OUT/'metrics.csv',index=False);pd.DataFrame(predictions).to_csv(OUT/'predictions.csv',index=False)
        (OUT/'settings.json').write_text(json.dumps(settings,ensure_ascii=False,indent=2))
    for feature,name in [('x_identity','Company_ID_ridge'),('x_history','Company_history_ridge'),('x_background','Company_full_ridge')]:
        model,alpha=choose_ridge(train,val,feature);record(name,test['current']+model.predict(test[feature]));settings['ridge'][name]={'alpha':alpha}
    persist()
    for seed in cfg['seeds']:
        point,draws,detail=fit_neural(groups,cfg,seed,OUT)
        record('Company_Transformer',point,seed);record('Company_DDPM',np.median(draws,axis=1),seed,draws)
        np.savez_compressed(OUT/f'company_samples_{seed}.npz',scores=draws);settings[str(seed)]=detail;persist();print('COMPANY_HISTORY_SEED_COMPLETE',seed,flush=True)
    publish()
def publish():
    data=json.loads((ROOT/'data/company_history_v2/audit.json').read_text())
    old=pd.read_csv(ROOT/'results/rating_experiment/metrics.csv');m=pd.concat([old[old.task=='rating_week12'],pd.read_csv(OUT/'metrics.csv')],ignore_index=True)
    oldp=pd.read_csv(ROOT/'results/rating_experiment/predictions.csv');p=pd.concat([oldp[oldp.task=='rating_week12'],pd.read_csv(OUT/'predictions.csv')],ignore_index=True)
    summary=m.groupby(['model','origin'],as_index=False)[['MAE','RMSE','CRPS','coverage90','width90']].mean();summary.to_csv(DEST/'metrics.csv',index=False);p.to_csv(DEST/'predictions.csv',index=False)
    p['error']=abs(p.actual-p.prediction);ci=[];rng=np.random.default_rng(17)
    for t in [3,4]:
        table=p[p.origin==t].groupby(['subject_id','model']).error.mean().unstack()
        for model,base in [('Company_ID_ridge','Shared_rating_ARX_plus_source'),('Company_history_ridge','Shared_rating_ARX_plus_source'),('Company_full_ridge','Shared_rating_ARX_plus_source'),('Company_Transformer','Rating_Transformer'),('Company_DDPM','Rating_DDPM')]:
            d=(table[model]-table[base]).to_numpy();assert len(d)==124 and np.isfinite(d).all()
            boot=d[rng.integers(len(d),size=(2000,len(d)))].mean(1)
            ci.append({'origin':t,'model':model,'baseline':base,'MAE_difference':d.mean(),'CI95_lower':np.quantile(boot,.025),'CI95_upper':np.quantile(boot,.975)})
    pd.DataFrame(ci).to_csv(DEST/'paired_bootstrap.csv',index=False)
    for name,value in [('data_audit.json',data),('settings.json',json.loads((OUT/'settings.json').read_text()))]:(DEST/name).write_text(json.dumps(value,ensure_ascii=False,indent=2))
    evidence=[json.loads(x) for x in (ROOT/'data/company_history_v2/evidence.jsonl').open()]
    pd.DataFrame(evidence).drop(columns='history_features').to_csv(DEST/'company_evidence.csv',index=False)
    pool=[json.loads(x) for x in (ROOT/'data/company_history_v2/history_pool.jsonl').open()];pd.DataFrame(pool).to_csv(DEST/'history_pool.csv',index=False)
    def md(frame):
        return '| '+' | '.join(frame.columns)+' |\n| '+' | '.join(['---']*len(frame.columns))+' |\n'+'\n'.join('| '+' | '.join(f'{v:.4f}' if isinstance(v,float) else str(v) for v in row)+' |' for row in frame.itertuples(index=False,name=None))
    view=summary[summary.model.isin(['Current_rating','Shared_rating_ARX_plus_source','Rating_Transformer','Rating_DDPM','Company_ID_ridge','Company_history_ridge','Company_full_ridge','Company_Transformer','Company_DDPM'])]
    coverage=pd.DataFrame([{'split':s,**v} for s,v in data['coverage'].items()])
    report='# 公司历史补齐后的评分预测实验\n\n本轮仍使用383部作品、766个起点，前3／4周预测第12周评分。它在同一分支上继续试验，003保留上轮结果。\n\n## 数据真正补了什么\n\nDeepSeek核对官方职务编码67（动画制作），经独立核验后补采每个预测输入快照的作品—公司职务记录。公司采用Bangumi人物type=2的稳定ID，训练中出现一次也保留，不再只编码9家公司。缺少正式职务时才尝试旧版已留证据的公司名称代理，单独标记。\n\n历史库固定在'+data['history_observed_at']+'，早于所有当前预测时点，共'+str(data['history_works'])+'部较早的TV／WEB作品。要求至少20个评分、开播满12周，并有正式动画制作公司记录。历史分数是该历史快照当时评分，不是今天的分数，也不冒充最终评分。\n\n'+md(coverage)+'\n\n公司历史分布由其历史作品并集计算，合拍作品不重复计数，排除目标作品；小样本均分以10部伪样本向历史库总体均分收缩。全体历史作品与当前目标ID无交集。\n\n## 评分结果\n\n'+md(view)+'\n\n误差单位是评分点。神经模型为17、42、101三个种子的指标平均，参数／早停仅按验证组选择。ID回归仅加公司身份；history回归仅加7个公司历史统计；full回归及两个神经模型加入两类背景。\n\n## 如何解释\n\npaired_bootstrap.csv按作品计算与原对应模型的MAE差，负值才是改善；不能只挑一个观察周、种子或有利指标。概率预测同时评价CRPS、覆盖率和区间宽度。该测试组已经多次查看，本轮是探索性消融，仍需新季度验证。\n\n公司关联及历史作品明细见company_evidence.csv与history_pool.csv；公司标签代理不等于正式制作职务。公司历史评分会混入题材、导演、预算及观众构成，不能解释为公司的因果质量。冻结历史库牺牲时效性以获得统一、早于所有分组的背景依据；新成立或缺少历史作品的公司仍可能缺失。\n\n复现与DeepSeek来源见[实施说明](../../公司历史补齐实验说明.md)。\n'
    (DEST/'README.md').write_text(report,encoding='utf-8');print(summary.to_string(index=False),flush=True)
    from publish_company_evidence import run as publish_evidence
    publish_evidence()
if __name__=='__main__':run()
