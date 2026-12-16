"""Default publication: early-rating -> week12-rating experiment."""
import json,platform
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import torch
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'results/rating_experiment';DEST=ROOT/'docs/experiments/002_rating'
DEST.mkdir(parents=True,exist_ok=True)
data=json.loads((ROOT/'data/rating_experiments/audit.json').read_text())
m=pd.read_csv(OUT/'metrics.csv');p=pd.read_csv(OUT/'predictions.csv')
p.to_csv(DEST/'rating_predictions.csv',index=False)
main=m[m.task=='rating_week12'].groupby(['model','origin'],as_index=False).agg(works=('works','first'),MAE=('MAE','mean'),RMSE=('RMSE','mean'),CRPS=('CRPS','mean'),coverage90=('coverage90','mean'),width90=('width90','mean'))
main.to_csv(DEST/'rating_metrics.csv',index=False);m[m.task!='rating_week12'].to_csv(DEST/'rating_outcome_classification.csv',index=False)
pd.DataFrame(data['coverage']).to_csv(DEST/'data_coverage.csv',index=False)
rows=[json.loads(x) for x in (ROOT/'data/rating_experiments/panel.jsonl').open()]
unique={r['subject_id']:r for r in rows}
pd.DataFrame([{k:r[k] for k in ['subject_id','split','premiere']} for r in unique.values()]).to_csv(DEST/'cohort_ids.csv',index=False)
counts={'task':'rating_forecast','global_candidates':data['global_candidates'],'complete12':data['complete12'],'rating_eligible':data['rating_eligible'],'works_per_split':data['works_per_split'],'prediction_origins':data['prediction_origins']}
(DEST/'data_counts.json').write_text(json.dumps(counts,ensure_ascii=False,indent=2),encoding='utf-8')
for name in ['audit.json','settings.json']:
    (DEST/name).write_text((OUT/name).read_text(),encoding='utf-8')
(DEST/'paired_bootstrap.csv').write_text((OUT/'paired_bootstrap.csv').read_text(),encoding='utf-8')
(DEST/'reproducibility.json').write_text(json.dumps({'task':'rating_forecast','dataset_sha256':data['dataset_sha256'],'config':data['config'],'python':platform.python_version(),'torch':torch.__version__,'device':torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU'},indent=2),encoding='utf-8')
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'figure.dpi':130})
fig,ax=plt.subplots(figsize=(8,4.5))
for name in ['Current_rating','Rating_only_ridge','Shared_rating_ARX','Rating_Transformer','Rating_DDPM']:
    g=main[main.model==name];ax.plot(g.origin,g.MAE,marker='o',label=name)
ax.set(xlabel='Observed weeks',xticks=[3,4],ylabel='MAE (rating points)',title='Week-12 platform rating forecast')
ax.legend(fontsize=8);fig.tight_layout();fig.savefig(DEST/'rating_mae.png');plt.close(fig)
fig,axes=plt.subplots(1,2,figsize=(10,4))
for name in ['Rating_ARX_residual_bootstrap','Rating_DDPM']:
    g=main[main.model==name];axes[0].plot(g.origin,g.CRPS,marker='o',label=name);axes[1].plot(g.origin,g.coverage90,marker='o',label=name)
axes[0].set(title='Rating distribution CRPS',ylabel='CRPS (rating points)',xticks=[3,4],xlabel='Observed weeks')
axes[1].set(title='90% rating interval coverage',ylabel='Coverage',xticks=[3,4],xlabel='Observed weeks');axes[1].axhline(.9,color='gray',linestyle='--');axes[1].legend(fontsize=7)
fig.tight_layout();fig.savefig(DEST/'rating_uncertainty.png');plt.close(fig)
def md(frame):
    lines=['| '+' | '.join(map(str,frame.columns))+' |','| '+' | '.join(['---']*len(frame.columns))+' |']
    for _,r in frame.iterrows():lines.append('| '+' | '.join('' if pd.isna(v) else f'{v:.4f}' if isinstance(v,(float,np.floating)) else str(v) for v in r)+' |')
    return '\n'.join(lines)
cohorts=pd.DataFrame([{'split':s,'works':n,'prediction_origins':2*n} for s,n in data['works_per_split'].items()])
base=main[main.model=='Current_rating'].set_index('origin')
tf=main[main.model=='Rating_Transformer'].set_index('origin')
ci=pd.read_csv(OUT/'paired_bootstrap.csv')
tfci=ci[(ci.model=='Rating_Transformer')&(ci.baseline=='Current_rating')].set_index('origin')
ddpmci=ci[(ci.model=='Rating_DDPM')&(ci.baseline=='Current_rating')]
tf_values='／'.join(f'{tf.loc[t,"MAE"]:.4f}' for t in [3,4])
gains='／'.join(f'{100*(1-tf.loc[t,"MAE"]/base.loc[t,"MAE"]):.1f}%' for t in [3,4])
intervals='和'.join(f'[{tfci.loc[t,"CI95_lower"]:.4f},{tfci.loc[t,"CI95_upper"]:.4f}]' for t in [3,4])
ddpm_note='DDPM点预测改善的区间包含0，不宣称其点预测显著优于基线。' if ((ddpmci.CI95_lower<=0)&(ddpmci.CI95_upper>=0)).any() else 'DDPM点预测相对基线的配对区间见paired_bootstrap.csv。'
report=f"""# 评分专版实验：前3／4周预测第12周平台评分

当前默认任务只有评分预测。表中所有连续预测误差均以评分点计量；分类目标为高评分或评分下降。历史热度实验位于docs/archive，不作为本实验成绩。

## 数据

{data['global_candidates']}部候选中{data['complete12']}部具备完整12周数值记录，{data['rating_eligible']}部同时在第3／4／12周有有效评分。本评分专版采用共同评分队列：

{md(cohorts)}

训练／验证／测试使用固定首播日期段，并留出第12周标签成熟间隔。同一作品第3周和第4周均可评分，比较对象一致。当前共{data['prediction_origins']}个预测起点；样本是作品×起点，不是同样数量的独立作品。旧混合实验的390部、773起点不再作为本版样本数。

## 平台评分预测

深度及抽样模型汇总种子17、42、101平均，参数与检查点只在验证数据选择。MAE、RMSE越小越好。

{md(main[['model','origin','works','MAE','RMSE']])}

![评分预测误差](rating_mae.png)

ARIMA只在四个评分均有效且拟合通过时使用(1,0,0)，否则回退当前评分。三四周历史很短，回退比例与设置见settings.json；不能把回退版本称为充分估计的复杂ARIMA。

## 评分概率分布

DDPM直接生成第12周评分变化，再还原到1—10分；它不预测关注净增。统计对照用评分回归及训练期评分残差抽样，残差尺度只用验证CRPS选择。CRPS、覆盖和宽度同时报告。

{md(main[main.CRPS.notna()][['model','origin','CRPS','coverage90','width90']])}

![评分概率评价](rating_uncertainty.png)

## 评分相关分类

高评分定义为第12周评分≥8.0；评分下降定义为相对当前下降≥0.5分。两个阈值在本评分专版配置中固定。概率成绩及正例数见rating_outcome_classification.csv。AP不等于分类准确率。

## 核验、解释与限制

audit.json记录逐条预测与数据标签匹配、评分边界、分类指标、区间及独立CRPS检查。paired_bootstrap.csv按作品重抽样，深度模型先平均种子误差；置信区间不代表其他季度，也未覆盖全部训练随机性。该时间外测试组此前已在旧实验中查看；本版属于探索性回测，仍需未使用的新季度确认。

Transformer在本测试集的MAE为{tf_values}，相对当前评分基线降低约{gains}。按作品配对重抽样，相对该基线的MAE差95%区间分别为{intervals}。{ddpm_note}概率模型的CRPS、覆盖和宽度须一并解释；本轮DDPM覆盖不足，需要保留这一限制。

本任务预测平台口碑，不是客观作品质量。后续未播内容可能带来新信息，模型不能保证提前知道。第4周预测更准也会少一周提前量。完整队列筛选、后期候选ID发现、首次归档首播日期固定、以导出时间近似可用时间都是限制。原作类型标签可以作消融；开播前原作人气、当前评论情绪仍未进入历史特征。rating_predictions.csv发布逐条数值预测，便于复查，不含评论正文。

默认命令及定义见[评分方案](../../评分预测方案.md)和[运行说明](../../实验运行说明.md)。方法参考：[时间序列预测工具](https://otexts.com/fpp3/toolbox.html)、[TimeGrad的条件扩散预测思想](https://proceedings.mlr.press/v139/rasul21a.html)、[DDPM](https://arxiv.org/abs/2006.11239)、[Improved DDPM的余弦调度](https://arxiv.org/abs/2102.09672)。本项目预测一个终点的标量评分，未复现完整TimeGrad。
"""
(DEST/'README.md').write_text(report,encoding='utf-8')
print('Published rating-only report:',DEST)
