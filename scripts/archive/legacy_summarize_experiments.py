"""LEGACY: archived heat/growth benchmark; not the current rating task."""
"""Publish aggregate experiment evidence, keeping raw data, weights and reviews local."""
import hashlib,json,platform,shutil
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import torch
ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'results/first_experiment'
DEST=ROOT/'docs/archive/heat_experiment_001';DEST.mkdir(parents=True,exist_ok=True)
for filename in ['post_run_diagnostics.csv','rating_paired_bootstrap.csv','score_audit.json','burst_audit.json']:
    if (SOURCE/filename).exists():shutil.copyfile(SOURCE/filename,DEST/filename)
metrics=pd.read_csv(SOURCE/'metrics.csv');pred=pd.read_csv(SOURCE/'predictions.csv')
audit=json.loads((ROOT/'data/experiments/audit.json').read_text())
if 'global_counts' in audit:
    (DEST/'data_counts.json').write_text(json.dumps({'global':audit['global_counts'],'rating_by_split':audit['rating_counts']},ensure_ascii=False,indent=2),encoding='utf-8')
    pd.DataFrame(audit['global_coverage']).to_csv(DEST/'global_coverage.csv',index=False)
panel=[json.loads(x) for x in (ROOT/'data/experiments/panel.jsonl').open()]
metric_cols=['MAE_h1','MAE_h2','MAE_h4','CRPS_h2','coverage90_h2','width90_h2']
aggregate=metrics[metrics.task.str.startswith('growth')].groupby('model')[metric_cols].mean()
aggregate.to_csv(DEST/'growth_metrics.csv')
metrics[~metrics.task.str.startswith('growth')].to_csv(DEST/'rating_classification_metrics.csv',index=False)
config=json.loads((ROOT/'configs/archive/experiment_growth.json').read_text())
fingerprint=hashlib.sha256((ROOT/'data/experiments/panel.jsonl').read_bytes()).hexdigest()
environment={'python':platform.python_version(),'torch':torch.__version__,'cuda':torch.cuda.is_available(),
    'device':torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU',
    'dataset_sha256':fingerprint,'numpy':np.__version__,'pandas':pd.__version__,'config':config}
(DEST/'reproducibility.json').write_text(json.dumps(environment,indent=2),encoding='utf-8')
coverage=pd.DataFrame(audit['coverage'])
coverage.groupby('split').agg(candidate_works=('subject_id','count'),week12_present=('has_week12','sum'),premiere_revision_seen=('premiere_revision_seen','sum')).to_csv(DEST/'coverage.csv')
table=pd.DataFrame([{'split':s,'complete_works':audit['works_per_split'][s],
    'rows':sum(r['split']==s for r in panel),
    'earliest_input':min((r['input_latest'] for r in panel if r['split']==s),default=''),
    'latest_week12_label':max((r['label_available'] for r in panel if r['split']==s),default='')} for s in ['train','validation','test']])
table.to_csv(DEST/'cohorts.csv',index=False)
# Paired work-block bootstrap: averaging model seeds first, not treating overlapping origins as independent.
rng=np.random.default_rng(17);cis=[]
growth=pred[(pred.task=='growth')&(pred.horizon==2)].copy()
growth['error']=abs(growth.actual-growth.prediction)
work_errors=growth.groupby(['model','subject_id']).error.mean().unstack(0)
base='Mean_growth_ARIMA_010_drift'
for name in work_errors:
    aligned=work_errors[[base,name]].dropna() if name!=base else None
    if aligned is None or len(aligned)<2:continue
    diff=(aligned[name]-aligned[base]).to_numpy()
    boot=diff[rng.integers(len(diff),size=(2000,len(diff)))].mean(1)
    cis.append({'model':name,'baseline':base,'works':len(diff),'paired_MAE_difference':float(diff.mean()),'CI95_lower':float(np.quantile(boot,.025)),'CI95_upper':float(np.quantile(boot,.975))})
pd.DataFrame(cis).to_csv(DEST/'paired_work_bootstrap.csv',index=False)
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'figure.dpi':130})
fig,ax=plt.subplots(figsize=(9,4.5))
for name,row in aggregate.iterrows():
    ax.plot([1,2,4],[row[f'MAE_h{h}'] for h in [1,2,4]],marker='o',label=name)
ax.set(xlabel='Forecast horizon (weeks)',xticks=[1,2,4],ylabel='MAE of cumulative net growth (users)',title='Held-out premiere cohort: forecast horizon comparison')
ax.legend(fontsize=7,loc='upper left',bbox_to_anchor=(1.02,1));fig.tight_layout();fig.savefig(DEST/'horizon_mae.png',bbox_inches='tight');plt.close(fig)
rating=metrics[metrics.task=='rating_week12']
if len(rating):
    fig,ax=plt.subplots(figsize=(7,4))
    for name,g in rating.groupby('model'):
        g=g.groupby('origin',as_index=False).MAE.mean()
        ax.plot(g.origin,g.MAE,marker='o',label=name)
    ax.set(xlabel='Observed weeks since premiere',ylabel='MAE (rating points)',xticks=[3,4],title='Predicting week-12 platform rating')
    ax.legend(fontsize=8);fig.tight_layout();fig.savefig(DEST/'rating_mae.png');plt.close(fig)
test4=sorted([r for r in panel if r['split']=='test' and r['origin']==4],key=lambda r:(r['H'],r['subject_id']))
cases=[test4[int((len(test4)-1)*q)]['subject_id'] for q in [.1,.5,.9]]
fig,axes=plt.subplots(1,3,figsize=(13,3.8))
for sid,ax in zip(cases,axes):
    sub=growth[growth.subject_id==sid]
    truth=sub.groupby('origin').actual.first()
    ax.plot(truth.index,truth.values,'k-o',label='Actual next-2-week growth')
    for name in [base,'Pooled_ARX','Transformer','Conditional_DDPM']:
        g=sub[sub.model==name].groupby('origin').prediction.mean()
        if len(g):ax.plot(g.index,g.values,marker='.',label=name)
    ax.set(title=f'Subject {sid}',xlabel='Forecast origin (week)',ylabel='Net growth (users)')
axes[-1].legend(fontsize=6);fig.tight_layout();fig.savefig(DEST/'prespecified_cases.png');plt.close(fig)
def markdown(frame):
    cols=list(frame.columns);lines=['| '+' | '.join(map(str,cols))+' |','| '+' | '.join(['---']*len(cols))+' |']
    for _,r in frame.iterrows():lines.append('| '+' | '.join('' if pd.isna(v) else f'{v:.4f}' if isinstance(v,(float,np.floating)) else str(v) for v in r)+' |')
    return '\n'.join(lines)
report=f"""# 首轮真实数据实验

本报告由脚本生成。主要评价未来1／2／4周的关注净增；评分任务另列。没有将当前评论、当前原作评分或当前API统计回填历史输入。数据指纹与固定配置见reproducibility.json。

全库完整性、实际使用范围及模型输入输出，先看[数据与模型说明](../../数据与模型说明.md)。逐作品完整性清单见global_coverage.csv，汇总口径见data_counts.json。“完整”仅指规定周记录与相应评分条件，不代表原作、评论等所有增强信息均已完整。

## 样本与时间

已使用{audit['snapshots']}份有效历史导出（多份同周导出按决策时点取最近可用者，不当作额外独立周）。完整作品队列：

{markdown(table[['split','complete_works','rows']])}

数据筛选前覆盖见coverage.csv。第1—12周完整队列存在缺失选择偏差。首播日期固定为首次有效历史记录，修订标记保留。原始候选来自后期月快照，未覆盖被删除或未保留的全部作品。历史公开时间近似为导出时间，未独立核实；这些限制影响现实部署解释。

## 关注增长

单位为平台标记人数，不是播放量。深度模型汇总预定随机种子平均；不同预测起点的重叠窗口不当作独立作品。

{markdown(aggregate.reset_index())}

![不同预测跨度](horizon_mae.png)

两周MAE相对平均增速的配对差及按作品重抽样的95%区间见paired_work_bootstrap.csv，负值表示该模型误差更小。区间只反映当前时间外队列的抽样波动，不能替代多个未来批次检验。概率预测同时查看CRPS、覆盖率、宽度，不能只用更宽区间证明更好。

## 评分与热门识别

详见rating_classification_metrics.csv。评分基线为当前分数直接延续；无评分记录不计分。热门门槛只在训练作品上拟合，按TV／WEB区分。not_yet_hot子组要求截至预测时点历史规模均未达到训练门槛，用于检查成绩是否主要来自已经热门的作品。原作消融仅使用历史归档的改编类型标签，不等于已经检验了原作粉丝人数。

![评分预测误差](rating_mae.png)

{markdown(rating.groupby(['model','origin'],as_index=False).agg(n=('n','first'),MAE=('MAE','mean')))}

评分配对区间见rating_paired_bootstrap.csv：深度模型先按作品平均三个种子的误差，再按作品重抽样；区间并不覆盖所有训练随机性或未来季度变化。

## 结果核查与追加诊断

audit_results.py从逐条保存的预测重算了42个增长MAE，均与汇总一致。追加的最近增速、最近两周平均增速和按类型门槛归一化的当前规模模型见post_run_diagnostics.csv。这些诊断是在观察首轮结果后增加，超参数仍只用验证数据选择，但不是预注册主实验，不能隐去时间顺序。

核查动机：单一原始规模基线把TV／WEB混在一起，而热门阈值又按类型区分，容易夸大全特征模型相对它的增益。应优先对照类型归一化的当前规模诊断，不能仅根据最弱基线宣称增长轨迹或原作标签显著有效。

预定“当前低关注＋未来增长超过同类年龄q90＋至少2倍近期增长”的严格突增定义，在训练、验证和测试中均无正例。详见burst_audit.json。程序没有强行拟合单类分类器；这批数据不能支持该定义下的黑马预警成绩。需要更多真实事件或在独立开发数据中重新论证定义，不能在本测试集上调到有正例后宣称验证成功。

## 预定案例

按测试作品第4周关注规模的10%、50%、90%位置选例，未按预测误差挑选：{cases}。

![预定案例](prespecified_cases.png)

## 方法与复现

见../../实验运行说明.md。模型训练和概率采样使用{environment['device']}。ARIMA短历史回退、检查点与参数保存在本地settings.json；数据、权重和评论正文不上传。研究者应结合本报告的实际数值写结论，不能预设Transformer或DDPM获胜。

参考：[滚动回测与概率评分](https://otexts.com/fpp3/toolbox.html)、[TimeGrad](https://proceedings.mlr.press/v139/rasul21a.html)、[Improved DDPM](https://arxiv.org/abs/2102.09672)、[Bangumi归档](https://github.com/bangumi/Archive)。
"""
(DEST/'README.md').write_text(report,encoding='utf-8')
print('Published aggregate evidence to',DEST)
