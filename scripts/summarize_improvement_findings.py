"""Readable findings, pooled tolerance metrics and the negative secondary study."""
import argparse
import json
from pathlib import Path
import shutil
import numpy as np
import pandas as pd


def main():
    p=argparse.ArgumentParser();p.add_argument('--study-root',type=Path,required=True)
    p.add_argument('--publish-dir',type=Path,required=True);a=p.parse_args();root=a.study_root;out=root/'report'
    audit=json.loads((out/'audit.json').read_text());assert audit['all_passed']
    assert json.loads((root/'hit_actions/audit.json').read_text())['all_passed']
    summary=pd.read_csv(out/'summary.csv')
    pred=pd.read_csv(out/'predictions.csv',dtype={'seed':str})
    controls=[];control_predictions=[]
    for fold,g in pred[pred.model=='capacity_TF_original32'].groupby('fold'):
        c=g.groupby(['subject_id','origin']).agg(prediction=('prediction','mean'),actual=('actual','first')).reset_index()
        c['fold']=fold;c['model']='Original32_ensemble_TF';c['seed']='ensemble'
        control_predictions.append(c)
        for origin,part in c.groupby('origin'):
            error=abs(part.prediction-part.actual)
            controls.append({'fold':fold,'model':'Original32_ensemble_TF','origin':origin,'works':len(part),
                'MAE':float(error.mean()),'RMSE':float(np.sqrt(np.mean(error**2))),
                'hit_within_0_5':float(np.mean(error<=.5+1e-12))})
    control_predictions=pd.concat(control_predictions,ignore_index=True)
    control_predictions.to_csv(out/'original_ensemble_control_predictions.csv',index=False)
    pd.DataFrame(controls).to_csv(out/'original_ensemble_control_metrics.csv',index=False)
    pred=pd.concat([pred,control_predictions],ignore_index=True)
    summary=pd.concat([summary,pd.DataFrame(controls)],ignore_index=True)
    quarter=summary[summary.fold!='primary48']
    pooled=[]
    for (model,origin),g in quarter.groupby(['model','origin']):
        item={'model':model,'origin':origin,'works':int(g.works.sum())}
        for key in ['MAE','RMSE','hit_within_0_5','CRPS','coverage90','width90']:
            item[key]=float(np.average(g[key],weights=g.works)) if g[key].notna().all() else np.nan
        pooled.append(item)
    pooled=pd.DataFrame(pooled)
    qpred=pred[pred.fold!='primary48'].copy();qpred['squared_error']=(qpred.prediction-qpred.actual)**2
    rmses=qpred.groupby(['model','origin','seed']).squared_error.mean().pow(.5).groupby(['model','origin']).mean()
    pooled['RMSE']=[float(rmses.loc[r.model,r.origin]) for r in pooled.itertuples()]
    pooled.to_csv(out/'quarterly_pooled.csv',index=False)
    rng=np.random.default_rng(20261217)
    pred['hit']=(abs(pred.actual-pred.prediction)<=.5+1e-12).astype(float)
    hit_ci=[]
    for origin in [3,4]:
        tab=pred[(pred.fold!='primary48')&(pred.origin==origin)].groupby(['fold','subject_id','model']).hit.mean().unstack()
        for model in ['Selected_TF','Ensemble_TF','Selected_DDPM','Ensemble_DDPM']:
            d=tab[model]-tab.Current_rating;blocks=[g.to_numpy() for _,g in d.groupby(level='fold')]
            draws=sum(b[rng.integers(len(b),size=(4000,len(b)))].sum(1) for b in blocks)/len(d)
            hit_ci.append({'origin':origin,'model':model,'works':len(d),'hit_rate_difference':float(d.mean()),
                'CI95_lower':float(np.quantile(draws,.025)),'CI95_upper':float(np.quantile(draws,.975))})
    pd.DataFrame(hit_ci).to_csv(out/'paired_hit_rate_intervals.csv',index=False)
    auxiliary=pd.read_csv(root/'hit_actions/summary.csv')
    aux_pred=pd.read_csv(root/'hit_actions/predictions.csv',dtype={'seed':str})
    for row in pd.read_csv(root/'hit_actions/metrics_by_seed.csv',dtype={'seed':str}).itertuples():
        g=aux_pred[(aux_pred.fold==row.fold)&(aux_pred.model==row.model)&(aux_pred.seed==row.seed)&(aux_pred.origin==row.origin)]
        assert len(g)==row.works
        assert abs(np.sqrt(np.mean((g.prediction-g.actual)**2))-row.RMSE)<1e-10
    auxiliary.to_csv(out/'secondary_hit_actions.csv',index=False)
    aux_pred.to_csv(out/'secondary_hit_predictions.csv',index=False)
    shutil.copy2(root/'hit_action_plan.json',out/'secondary_hit_action_plan.json')
    def metric(model,t,key):return float(pooled[(pooled.model==model)&(pooled.origin==t)].iloc[0][key])
    table=['| 方法 | 第3周MAE | 第4周MAE | 第3周±0.5命中率 | 第4周±0.5命中率 |','|---|---:|---:|---:|---:|']
    labels=[('评分直接延续','Current_rating'),('完整历史Ridge','Ridge_full_history'),('原32维Transformer集成对照','Original32_ensemble_TF'),
        ('验证选型Transformer','Selected_TF'),('三种子Transformer集成','Ensemble_TF'),
        ('验证选型DDPM','Selected_DDPM'),('三种子DDPM混合分布','Ensemble_DDPM')]
    for label,model in labels:
        table.append(f'| {label} | {metric(model,3,"MAE"):.4f} | {metric(model,4,"MAE"):.4f} | {metric(model,3,"hit_within_0_5"):.1%} | {metric(model,4,"hit_within_0_5"):.1%} |')
    lower=100*(1-metric('Ensemble_TF',3,'MAE')/metric('Current_rating',3,'MAE'))
    later=100*(1-metric('Ensemble_TF',4,'MAE')/metric('Current_rating',4,'MAE'))
    diagnostics=pd.read_csv(out/'training_diagnostics.csv')
    dd=diagnostics[(diagnostics.fold=='primary48')&(diagnostics.family=='DDPM')].groupby('recipe').mean(numeric_only=True)
    controls_text=[]
    for origin in [3,4]:
        chosen=pred[(pred.fold!='primary48')&(pred.origin==origin)&pred.model.isin(['Ensemble_TF','Original32_ensemble_TF'])].copy()
        chosen['error']=abs(chosen.actual-chosen.prediction)
        tab=chosen.pivot(index=['fold','subject_id'],columns='model',values='error')
        d=tab.Ensemble_TF-tab.Original32_ensemble_TF;blocks=[g.to_numpy() for _,g in d.groupby(level='fold')]
        draws=sum(b[rng.integers(len(b),size=(4000,len(b)))].sum(1) for b in blocks)/len(d)
        controls_text.append(f'第{origin}周相对同样集成的原32维模型，MAE差{d.mean():+.5f}分、95%区间[{np.quantile(draws,.025):+.4f}, {np.quantile(draws,.975):+.4f}]')
    report=f'''# 主要发现：容量、过拟合与能否超过评分延续

本轮在同一实验分支完成96次拟合：四个配方、两个模型家族、三个种子、四组时间划分。模型与收缩系数均由各组验证资料选择，main未改动。全部原始成绩、失败配方及学习曲线保留。[完整实验](README.md)

## 结果到什么程度

三个季度是105、117、124部不同作品，共346部；原48部检查与三季度重叠，因此未重复计入合并成绩。下表按作品数加权，单模型先平均种子指标；集成模型从合并预测重新评分。导出的合并RMSE另从全部季度逐条预测重算，再平均种子结果。

{chr(10).join(table)}

Transformer集成在三个季度、两个起点的MAE均低于评分延续，合并下降约{lower:.1f}%／{later:.1f}%。按作品重抽样的MAE差区间支持当前三个时间批次上的改善。但是第4周命中率没有提高；第2季度的两个起点命中率还低于延续。命中率差区间见`paired_hit_rate_intervals.csv`，不能由MAE改善推导命中率也稳定提高。

同样集成的原32维Transformer也取得接近的MAE。新组合相对这一更强对照的差值区间跨零，尚未证明更准确；不能将相对评分延续的全部收益归因于改模型。参数减少是明确事实，预测点估计接近不等于完成了正式等效或非劣检验。

DDPM混合分布的第3周MAE合并有温和改善，但第4周差值区间仍跨零，命中率也未稳定胜过延续。因此没有得出“两个模型在所有指标都稳定胜出”的结论。密度预测、点预测与命中决策是不同问题。

## 是参数太大，还是太小

- 同条件容量对照：Transformer参数为729／9057／34497，DDPM为1233／15681／60033。只比较small8、original32、large64时，训练损失、dropout、预算和扩散目标一致。
- 在原48部划分的DDPM对照中，参数增大时训练CRPS从约{dd.loc['small8','train_CRPS']:.3f}降到{dd.loc['large64','train_CRPS']:.3f}，同为50样本的验证CRPS却从约{dd.loc['small8','validation_CRPS_matched50']:.3f}升到{dd.loc['large64','validation_CRPS_matched50']:.3f}，支持更大容量可能过拟合的解释。匹配样本数只用于诊断，未重新选择配方。
- Transformer在同一划分的验证MAE为0.3861／0.3636／0.3639：缩到729参数反而更差，增到34497参数也未带来明显收益。更大的网络训练到后期，训练误差继续下降而验证误差回升；早停有必要。
- 这些现象说明既有过拟合风险，也不能无限缩小。当前证据不支持“只要扩大网络就能解决”，也不支持将问题全部归因于参数规模。

## 哪些改动更有用

验证期在三个季度均选择2497参数的anchored16 Transformer，约为原模型的28%。该配方同时采用MAE损失、零评分修正初始化、更强正则，以及相对当前评分的输入表示；所以它是组合改进，尚未识别每个组件的单独贡献。收缩是保留基线的验证选项；Transformer仅在二季度第3周采用0.75，其余季度起点均选1，不能把整体收益都归于收缩。三种子集成进一步降低了当前测试批次的平均误差。

为区分组合改动与单纯集成，补充了原32维模型的同样三种子平均对照，未用于重选配方：{'；'.join(controls_text)}。该补充属于结果解释，完整逐作品预测另存。

DDPM采用v目标的小模型在前三组划分被验证选中，但三季度选择了较大模型；其容量需求没有跨所有时间段一致。v参数化、校准与集成有局部改善，未证明普遍超越基线。[方法依据与论文适用范围](方法依据.md)

## 专门针对半分命中率的补充

补充分析固定原±0.5阈值：Transformer按验证命中率选修正和配方；DDPM从已有预测分布中选择半分范围内概率质量最大的点，平局时靠近当前评分。该分析在主容量实验期间另外记录方案，单独保存，不冒充原MAE实验的预先主指标。

这项尝试仍未在三个季度稳定提高命中率。部分验证选择直接退回评分延续；DDPM的命中最优动作也会受分布失准影响。这一负面结果保留在`secondary_hit_actions.csv`，没有继续根据测试成绩搜索新阈值。

## 应怎样表述

可以说：在三个回顾性时间批次上，较小且更保守的Transformer配方及集成取得一致方向的MAE改善；模型容量不是唯一因素，损失目标、正则、当前评分参照与验证选择都很重要。

仍应说明：这些历史档案已经被探索过；三个季度的作品不代表所有未来作品。候选ID由后期资料发现，完整12周及有效评分筛选可能遗漏删除、缺档和早期无人评分的作品；历史导出时刻近似可用时刻，首播日期固定于首次有效归档。这些限制仍被继承。当前是更完整的回顾性稳健性证据，不能改称从未见过的独立确认，也不能宣称命中率全面领先。
'''
    (out/'主要发现.md').write_text(report,encoding='utf-8')
    shutil.copy2(Path(__file__).resolve().parents[1]/'docs/评分模型改进依据.md',out/'方法依据.md')
    a.publish_dir.mkdir(parents=True,exist_ok=True)
    for path in out.iterdir():
        if path.is_file():shutil.copy2(path,a.publish_dir/path.name)
    print(pooled[pooled.model.isin(['Current_rating','Ensemble_TF','Ensemble_DDPM'])][['model','origin','MAE','hit_within_0_5']].to_string(index=False),flush=True)


if __name__=='__main__':main()
