"""Paired rating experiment: same cohort/cutoffs/seeds, archived background added."""
import json,hashlib
from pathlib import Path
import numpy as np
import pandas as pd
from rating_models import prepare,fit_neural,crps
from run_experiments import choose_ridge
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'results/background_experiment';OUT.mkdir(parents=True,exist_ok=True)
DEST=ROOT/'docs/experiments/003_background';DEST.mkdir(parents=True,exist_ok=True)
def run():
    cfg=json.loads((ROOT/'configs/experiment.json').read_text());audit=json.loads((ROOT/'data/background/audit.json').read_text())
    base=json.loads((ROOT/'results/rating_experiment/settings.json').read_text())
    assert base['dataset_sha256']==audit['base_dataset_sha256'] and cfg==base['config']
    assert audit['deepseek_annotations_present'], 'Run and validate the requested DeepSeek annotation first.'
    rows=[json.loads(x) for x in (ROOT/'data/background/panel.jsonl').open()]
    groups=[prepare([r for r in rows if r['split']==s]) for s in ['train','validation','test']]
    for g in groups:g['x_background']=np.array([r['x_background'] for r in g['rows']])
    train,val,test=groups;metrics=[];predictions=[];settings={'config':cfg,'data':audit}
    def record(name,p,seed=None,samples=None):
        p=np.clip(p,1,10)
        for t in [3,4]:
            ix=np.array([i for i,r in enumerate(test['rows']) if r['origin']==t]);y=test['y'][ix]
            m={'task':'rating_week12','model':name,'seed':seed,'origin':t,'works':len(ix),'MAE':float(np.abs(y-p[ix]).mean()),'RMSE':float(np.sqrt(((y-p[ix])**2).mean()))}
            if samples is not None:
                lo,hi=np.quantile(samples[ix],[.05,.95],axis=1);m.update(CRPS=crps(y,samples[ix]),coverage90=float(((y>=lo)&(y<=hi)).mean()),width90=float((hi-lo).mean()))
            metrics.append(m)
        for i,r in enumerate(test['rows']):predictions.append({'task':'rating_week12','model':name,'seed':seed,'subject_id':r['subject_id'],'origin':r['origin'],'actual':r['target_score'],'prediction':float(p[i])})
    def persist():
        pd.DataFrame(metrics).to_csv(OUT/'metrics.csv',index=False);pd.DataFrame(predictions).to_csv(OUT/'predictions.csv',index=False)
        (OUT/'settings.json').write_text(json.dumps(settings,ensure_ascii=False,indent=2))
    model,alpha=choose_ridge(train,val,'x_background');record('Background_ridge',test['current']+model.predict(test['x_background']));settings['ridge_alpha']=alpha;persist()
    for seed in cfg['seeds']:
        point,draws,detail=fit_neural(groups,cfg,seed,OUT)
        record('Background_Transformer',point,seed);record('Background_DDPM',np.median(draws,axis=1),seed,draws)
        np.savez_compressed(OUT/f'background_ddpm_samples_{seed}.npz',scores=draws)
        settings[str(seed)]=detail;persist();print('BACKGROUND_SEED_COMPLETE',seed,flush=True)
    m=pd.concat([pd.read_csv(ROOT/'results/rating_experiment/metrics.csv'),pd.DataFrame(metrics)],ignore_index=True)
    p=pd.concat([pd.read_csv(ROOT/'results/rating_experiment/predictions.csv'),pd.DataFrame(predictions)],ignore_index=True)
    m=m[m.task=='rating_week12'];p=p[p.task=='rating_week12'].copy();p['error']=abs(p.actual-p.prediction)
    # Recompute every new numerical score from saved rows.
    for row in metrics:
        q=p[(p.model==row['model'])&(p.origin==row['origin'])]
        if row['seed'] is not None:q=q[q.seed==row['seed']]
        assert len(q)==row['works'] and abs(q.error.mean()-row['MAE'])<1e-10
    ci=[];rng=np.random.default_rng(17)
    for t in [3,4]:
        tab=p[p.origin==t].groupby(['subject_id','model']).error.mean().unstack()
        for model,baseline in [('Background_ridge','Shared_rating_ARX_plus_source'),('Background_Transformer','Rating_Transformer'),('Background_DDPM','Rating_DDPM')]:
            d=(tab[model]-tab[baseline]).to_numpy();assert len(d)==124 and np.isfinite(d).all()
            boot=d[rng.integers(len(d),size=(2000,len(d)))].mean(1)
            ci.append({'origin':t,'model':model,'baseline':baseline,'MAE_difference':d.mean(),'CI95_lower':np.quantile(boot,.025),'CI95_upper':np.quantile(boot,.975)})
    summary=m.groupby(['model','origin'],as_index=False)[['MAE','RMSE','CRPS','coverage90','width90']].mean()
    summary.to_csv(DEST/'metrics.csv',index=False);pd.DataFrame(ci).to_csv(DEST/'paired_bootstrap.csv',index=False)
    p.drop(columns='error').to_csv(DEST/'predictions.csv',index=False)
    for filename,value in [('settings.json',settings),('data_audit.json',audit),('audit.json',{'new_point_metric_checks':len(metrics),'all_passed':True})]:
        (DEST/filename).write_text(json.dumps(value,ensure_ascii=False,indent=2))
    def md(df):return '| '+' | '.join(df.columns)+' |\n| '+' | '.join(['---']*len(df.columns))+' |\n'+'\n'.join('| '+' | '.join(f'{v:.4f}' if isinstance(v,float) else str(v) for v in row)+' |' for row in df.itertuples(index=False,name=None))
    table=summary[summary.model.isin(['Current_rating','Shared_rating_ARX_plus_source','Background_ridge','Rating_Transformer','Background_Transformer','Rating_DDPM','Background_DDPM'])]
    (DEST/'README.md').write_text('# 背景信息消融：评分预测\n\n同一383部作品、766个起点，目标仍为第12周平台评分。基准结果从002_rating的同哈希数据实验读取；背景模型使用同一配置、验证选择与三个种子重新训练。\n\n'+md(table)+'\n\n公司身份只由训练组建立出现至少3部作品的词表，其余标为未见公司；导演当前仅使用是否记录的标志，不声称学习具体导演能力。历史风评是同公司已开播满12周、评分人数≥20的已收集作品在起点前的评分均值，排除目标作品；并非全站公司履历。每个贡献作品和快照保存在WSL的evidence.jsonl。输入字段缺失不让AI猜测补齐。\n\n公司别名由DeepSeek Harness在F盘工作区辅助整理并留存调用证据；实际接受的映射见data_audit。文本风评尚未作为模型输入，未核实时间版本的当前评论继续排除。\n\nMAE差及作品配对区间见paired_bootstrap.csv；负值代表背景版改善。概率误差、区间覆盖及宽度同时报告。当前同一测试组此前已查看，此为探索性消融，不能以此宣布背景信息普遍有效。\n',encoding='utf-8')
    print(summary.to_string(index=False),flush=True)
if __name__=='__main__':
    run()
    from run_background_identity import run as identity_ablation
    identity_ablation()
