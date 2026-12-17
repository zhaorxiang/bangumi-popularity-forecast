"""Diagnostic ablation: remove sparsely supported prior-reputation features."""
import json,csv
from pathlib import Path
import numpy as np
import pandas as pd
from rating_models import prepare
from run_experiments import choose_ridge
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'results/background_experiment';DEST=ROOT/'docs/experiments/003_background'
def run():
    rows=[json.loads(x) for x in (ROOT/'data/background/panel.jsonl').open()];groups=[]
    for split in ['train','validation','test']:
        g=prepare([r for r in rows if r['split']==split]);width=len(g['rows'][0]['x_source'])
        g['identity']=np.delete(np.array([r['x_background'] for r in g['rows']]),[width+1,width+2,width+3],axis=1);groups.append(g)
    train,val,test=groups;model,alpha=choose_ridge(train,val,'identity');p=np.clip(test['current']+model.predict(test['identity']),1,10);new=[];points=[]
    for t in [3,4]:
        ix=np.array([i for i,r in enumerate(test['rows']) if r['origin']==t]);y=test['y'][ix]
        new.append({'task':'rating_week12','model':'Company_identity_ridge','seed':None,'origin':t,'works':len(ix),'MAE':abs(y-p[ix]).mean(),'RMSE':np.sqrt(((y-p[ix])**2).mean())})
    for i,r in enumerate(test['rows']):points.append({'task':'rating_week12','model':'Company_identity_ridge','seed':None,'subject_id':r['subject_id'],'origin':r['origin'],'actual':r['target_score'],'prediction':p[i]})
    for filename,newrows in [('metrics.csv',new),('predictions.csv',points)]:
        old=pd.read_csv(OUT/filename);pd.concat([old[old.model!='Company_identity_ridge'],pd.DataFrame(newrows)],ignore_index=True).to_csv(OUT/filename,index=False)
    settings=json.loads((OUT/'settings.json').read_text());settings['company_identity_only']={'alpha':alpha,'excluded':['log_prior_works','prior_mean_rating','prior_missing']}
    for parent in [OUT,DEST]:(parent/'settings.json').write_text(json.dumps(settings,ensure_ascii=False,indent=2))
    full=pd.concat([pd.read_csv(ROOT/'results/rating_experiment/metrics.csv'),pd.read_csv(OUT/'metrics.csv')],ignore_index=True);full=full[full.task=='rating_week12']
    full.groupby(['model','origin'],as_index=False)[['MAE','RMSE','CRPS','coverage90','width90']].mean().to_csv(DEST/'metrics.csv',index=False)
    both=pd.concat([pd.read_csv(ROOT/'results/rating_experiment/predictions.csv'),pd.read_csv(OUT/'predictions.csv')],ignore_index=True);both[both.task=='rating_week12'].to_csv(DEST/'predictions.csv',index=False)
    ci=pd.read_csv(DEST/'paired_bootstrap.csv');ci=ci[ci.model!='Company_identity_ridge'];added=[];rng=np.random.default_rng(29)
    for t in [3,4]:
        q=both[(both.task=='rating_week12')&(both.origin==t)].copy();q['error']=abs(q.actual-q.prediction);tab=q.groupby(['subject_id','model']).error.mean().unstack()
        d=(tab.Company_identity_ridge-tab.Shared_rating_ARX_plus_source).to_numpy();boot=d[rng.integers(len(d),size=(2000,len(d)))].mean(1)
        added.append({'origin':t,'model':'Company_identity_ridge','baseline':'Shared_rating_ARX_plus_source','MAE_difference':d.mean(),'CI95_lower':np.quantile(boot,.025),'CI95_upper':np.quantile(boot,.975)})
    pd.concat([ci,pd.DataFrame(added)],ignore_index=True).to_csv(DEST/'paired_bootstrap.csv',index=False)
    text=(DEST/'README.md').read_text().split('\n## 诊断消融')[0]
    values='\n'.join(f'| {row["origin"]} | {row["MAE"]:.4f} | {row["RMSE"]:.4f} |' for row in new)
    text+='\n## 诊断消融：去掉稀疏公司历史口碑\n\n首次完整背景实验完成后，发现历史口碑在训练组仅4个起点可用，故增加诊断性岭回归，删除历史作品数、均分及对应缺失标志，保留公司身份和资料记录标志。此消融在看到首轮结果后提出，不是预注册验证。\n\n| 观察周 | 仅公司身份回归MAE | RMSE |\n| --- | --- | --- |\n'+values+'\n\n其相对原加原作类型回归的改善很小，配对区间见CSV，不能宣称显著提升。完整背景版Transformer和DDPM在本测试组均变差，不推荐以本版替代原评分模型。DDPM覆盖变高同时区间变宽、CRPS变差，不以覆盖率单项宣布改进。\n\n背景采集、标注与复现见[实施说明](../../背景信息实验说明.md)。完整数据按起点的证据见background_evidence.csv；公司标签代理不能作为正式制作职务证明。\n'
    (DEST/'README.md').write_text(text)
    from plot_background_results import run as plot
    plot()
    (DEST/'README.md').write_text(text+'\n![背景信息消融的评分误差](background_mae.png)\n')
    with (DEST/'background_evidence.csv').open('w',newline='') as f:
        keys=['subject_id','origin','split','cutoff','observed_at','studios','credit_studios','studio_tag_evidence','directors','studio_evidence','director_evidence','source','prior_works','prior_mean_rating']
        writer=csv.DictWriter(f,fieldnames=keys,lineterminator='\n');writer.writeheader()
        for line in (ROOT/'data/background/evidence.jsonl').open():
            row=json.loads(line);writer.writerow({k:json.dumps(row[k],ensure_ascii=False) if isinstance(row[k],list) else row[k] for k in keys})
    print(pd.DataFrame(new).to_string(index=False))
if __name__=='__main__':run()
