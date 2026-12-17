"""Recompute every test metric and document capacity and time robustness."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil
import numpy as np
import pandas as pd
import torch
from improvement_models import arrays
from prepare_improvement_study import check_split


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def direct_crps(y,x):
    first=np.abs(x-y[:,None]).mean()
    second=np.mean([np.abs(r[:,None]-r[None,:]).mean() for r in x])
    return float(first-.5*second)


def main():
    p=argparse.ArgumentParser();p.add_argument('--study-root',type=Path,required=True)
    p.add_argument('--publish-dir',type=Path,required=True);a=p.parse_args()
    root=a.study_root;protocol=json.loads((root/'protocol.json').read_text());cfg=protocol['config']
    for rel,expected in protocol['code_hashes'].items():assert sha(root/'source'/rel)==expected
    for path,expected in protocol['source_hashes'].items():assert sha(path)==expected
    allmetrics=[];allpred=[];training=[];curves=[];selection_rows=[]
    point_checks=interval_checks=crps_checks=normalization_checks=0;panels={}
    for fold,spec in protocol['folds'].items():
        dest=root/'runs'/fold;done=json.loads((dest/'completed.json').read_text())
        assert done['selection_sha256']==sha(dest/'selection.json')
        assert done['predictions_sha256']==sha(dest/'predictions.csv')
        assert (dest/'selection.json').stat().st_mtime_ns <= (dest/'predictions.csv').stat().st_mtime_ns
        panel=root/'folds'/fold/'panel.jsonl';assert sha(panel)==spec['panel_sha256']
        rows=[json.loads(x) for x in panel.open()];assert check_split(rows)==spec['counts'];panels[fold]=rows
        test=[r for r in rows if r['split']=='test'];lookup={(r['subject_id'],r['origin']):r for r in test}
        train=[r for r in rows if r['split']=='train']
        pred=pd.read_csv(dest/'predictions.csv',dtype={'seed':str})
        metrics=pd.read_csv(dest/'metrics.csv',dtype={'seed':str})
        for (model,seed),g in pred.groupby(['model','seed']):
            assert not g.duplicated(['subject_id','origin']).any()
            assert set(zip(g.subject_id,g.origin))==set(lookup)
            for item in g.itertuples():
                r=lookup[item.subject_id,item.origin]
                assert abs(item.actual-r['target_score'])<1e-10
                assert abs(item.current_score-r['current_score'])<1e-10
                assert 1<=item.prediction<=10
                if model=='Current_rating':assert item.prediction==item.current_score
        for _,m in metrics.iterrows():
            g=pred[(pred.model==m['model'])&(pred.seed==m.seed)&(pred.origin==m.origin)]
            assert len(g)==m.works
            err=np.abs(g.prediction-g.actual)
            assert abs(err.mean()-m.MAE)<1e-10
            assert abs(np.sqrt(np.mean(err**2))-m.RMSE)<1e-10
            assert abs(np.mean(err<=cfg['hit_tolerance']+1e-12)-m.hit_within_0_5)<1e-10
            point_checks+=1
            if not pd.isna(m.get('coverage90')):
                assert abs(((g.actual>=g.lo90)&(g.actual<=g.hi90)).mean()-m.coverage90)<1e-10
                assert abs((g.hi90-g.lo90).mean()-m.width90)<1e-10
                interval_checks+=1
        selection=json.loads((dest/'selection.json').read_text())
        for family in ['Transformer','DDPM']:
            winner=min([c for c in selection['candidates'] if c['family']==family],key=lambda c:(c['validation_score'],c['parameters']))
            assert winner==selection['selected'][family]
            selection_rows.append({'fold':fold,**winner})
        diag=pd.read_csv(dest/'training_diagnostics.csv');training.append(diag)
        curves.append(pd.read_csv(dest/'learning_curves.csv'))
        for row in diag.itertuples():
            checkpoint=torch.load(row.checkpoint,map_location='cpu')
            prepared=arrays(train,checkpoint['recipe']['relative_score'])
            known=prepared['seq'][~prepared['mask']]
            np.testing.assert_allclose(checkpoint['input_mean'],known.mean(axis=0),atol=1e-10,rtol=1e-10)
            assert abs(checkpoint['delta_mean']-prepared['delta'].mean())<1e-12
            assert sum(v.numel() for v in checkpoint['state'].values())==row.parameters
            normalization_checks+=1
            if row.family=='DDPM':
                validation=[r for r in rows if r['split']=='validation']
                vd=np.load(dest/f'DDPM_{row.recipe}_{row.seed}.npz')['val_draws'][:,:50]
                vy=np.array([r['target_score'] for r in validation])
                vc=np.array([r['current_score'] for r in validation])
                diag.loc[row.Index,'validation_CRPS_matched50']=direct_crps(vy,np.clip(vc[:,None]+vd,1,10))
        sample_sets={}
        for recipe in cfg['recipes']:
            label=recipe['name']
            for seed in cfg['seeds']:
                path=dest/f'test_DDPM_{label}_{seed}.npz'
                sample_sets['capacity_DDPM_'+label,str(seed)]=np.load(path)['scores']
        selected=[]
        for seed in cfg['seeds']:
            sample=np.load(dest/f'test_selected_DDPM_{seed}.npz')['scores'];selected.append(sample)
            sample_sets['Selected_DDPM',str(seed)]=sample
        ens=np.load(dest/'test_ensemble_DDPM.npz')['scores']
        np.testing.assert_array_equal(ens,np.concatenate(selected,axis=1))
        sample_sets['Ensemble_DDPM','ensemble']=ens
        for (model,seed),x in sample_sets.items():
            assert x.shape[0]==len(test) and np.isfinite(x).all() and x.min()>=1 and x.max()<=10
            saved=pred[(pred.model==model)&(pred.seed==seed)].set_index(['subject_id','origin'])
            for i,r in enumerate(test):
                item=saved.loc[r['subject_id'],r['origin']]
                assert abs(item.prediction-np.median(x[i]))<1e-10
                assert abs(item.lo90-np.quantile(x[i],.05))<1e-10
                assert abs(item.hi90-np.quantile(x[i],.95))<1e-10
            for origin in [3,4]:
                ix=np.array([r['origin']==origin for r in test]);y=np.array([r['target_score'] for r in test])[ix]
                m=metrics[(metrics.model==model)&(metrics.seed==seed)&(metrics.origin==origin)].iloc[0]
                assert abs(direct_crps(y,x[ix])-m.CRPS)<1e-10;crps_checks+=1
        ensemble=pred[pred.model=='Ensemble_TF'].set_index(['subject_id','origin']).prediction
        single=pred[pred.model=='Selected_TF'].groupby(['subject_id','origin']).prediction.mean()
        np.testing.assert_allclose(ensemble.sort_index(),single.sort_index(),atol=1e-10)
        allpred.append(pred);allmetrics.append(metrics)
    # Only the three quarterly test cohorts are independent of each other.
    quarterly=[f['name'] for f in cfg['temporal_tests']]
    sets=[{r['subject_id'] for r in panels[f] if r['split']=='test'} for f in quarterly]
    assert all(not sets[i]&sets[j] for i in range(len(sets)) for j in range(i))
    out=root/'report';out.mkdir(exist_ok=True)
    pred=pd.concat(allpred,ignore_index=True);metrics=pd.concat(allmetrics,ignore_index=True)
    diag=pd.concat(training,ignore_index=True);trace=pd.concat(curves,ignore_index=True)
    metrics.to_csv(out/'metrics_by_seed.csv',index=False);pred.to_csv(out/'predictions.csv',index=False)
    diag.to_csv(out/'training_diagnostics.csv',index=False);trace.to_csv(out/'learning_curves.csv',index=False)
    pd.DataFrame(selection_rows).to_csv(out/'validation_selections.csv',index=False)
    aggregate=metrics.groupby(['fold','model','origin'],as_index=False).agg(works=('works','first'),MAE=('MAE','mean'),
        MAE_seed_sd=('MAE','std'),RMSE=('RMSE','mean'),hit_within_0_5=('hit_within_0_5','mean'),
        CRPS=('CRPS','mean'),coverage90=('coverage90','mean'),width90=('width90','mean'))
    aggregate['MAE_seed_sd']=aggregate.MAE_seed_sd.fillna(0)
    aggregate.to_csv(out/'summary.csv',index=False)
    rng=np.random.default_rng(20261217);ci=[]
    errors=pred.copy();errors['error']=np.abs(errors.prediction-errors.actual)
    chosen=['Selected_TF','Ensemble_TF','Selected_DDPM','Ensemble_DDPM']
    for fold in list(protocol['folds'])+['quarterly_pooled']:
        source=errors[errors.fold.isin(quarterly)] if fold=='quarterly_pooled' else errors[errors.fold==fold]
        for origin in [3,4]:
            tab=source[source.origin==origin].groupby(['fold','subject_id','model']).error.mean().unstack()
            for baseline in ['Current_rating','Ridge_full_history']:
                for model in chosen:
                    diff=tab[model]-tab[baseline]
                    blocks=[g.to_numpy() for _,g in diff.groupby(level='fold')]
                    resamples=sum(b[rng.integers(len(b),size=(4000,len(b)))].sum(axis=1) for b in blocks)/len(diff)
                    ci.append({'fold':fold,'origin':origin,'model':model,'baseline':baseline,'works':len(diff),
                        'MAE_difference':float(diff.mean()),'CI95_lower':float(np.quantile(resamples,.025)),
                        'CI95_upper':float(np.quantile(resamples,.975))})
    pd.DataFrame(ci).to_csv(out/'paired_bootstrap.csv',index=False)
    # Reproduce the old point-model control on the identical primary split.
    prior=Path(next(path for path in protocol['source_hashes'] if path.endswith('/003_eighth_holdout/data/panel.jsonl'))).parents[1]
    old=pd.read_csv(prior/'results/predictions.csv')
    old=old[old.model=='Rating_Transformer'].copy();old['seed']=old.seed.astype(int).astype(str)
    control=pred[(pred.fold=='primary48')&(pred.model=='capacity_TF_original32')]
    joined=old.merge(control,on=['subject_id','origin','seed'],suffixes=('_old','_new'))
    assert len(joined)==96*len(cfg['seeds'])
    control_difference=float(np.max(np.abs(joined.prediction_old-joined.prediction_new)))
    assert control_difference<2e-5,'Original control failed to reproduce; inspect implementation'
    audit={'all_passed':True,'folds':list(protocol['folds']),'unique_quarterly_test_works':sum(len(s) for s in sets),
        'point_metric_checks':point_checks,'interval_checks':interval_checks,'independent_CRPS_checks':crps_checks,
        'training_only_normalization_checks':normalization_checks,'original_point_control_max_difference':control_difference,
        'protocol_sha256':sha(root/'protocol.json'),'source_hashes_unchanged':True}
    (out/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
    publish_report(out,root,cfg,protocol,aggregate,diag,trace,ci,audit)
    a.publish_dir.mkdir(parents=True,exist_ok=True)
    for file in out.iterdir():
        if file.is_file():shutil.copy2(file,a.publish_dir/file.name)
    shutil.copy2(root/'protocol.json',a.publish_dir/'protocol.json')
    print(json.dumps(audit,ensure_ascii=False),flush=True)


def publish_report(out,root,cfg,protocol,summary,diag,trace,ci,audit):
    def row(fold,model,origin):return summary[(summary.fold==fold)&(summary.model==model)&(summary.origin==origin)].iloc[0]
    labels=[('评分延续','Current_rating'),('完整历史Ridge','Ridge_full_history'),('原32维Transformer','capacity_TF_original32'),
        ('验证选择Transformer＋收缩','Selected_TF'),('三种子Transformer集成','Ensemble_TF'),
        ('原32维DDPM','capacity_DDPM_original32'),('验证选择DDPM＋校准','Selected_DDPM'),('三种子DDPM混合分布','Ensemble_DDPM')]
    lines=['| 测试批次 | 方法 | 第3周MAE | 第4周MAE | 第3周±0.5命中 | 第4周±0.5命中 |','|---|---|---:|---:|---:|---:|']
    for fold in protocol['folds']:
        for label,model in labels:
            a,b=row(fold,model,3),row(fold,model,4)
            lines.append(f'| {fold} | {label} | {a.MAE:.4f} | {b.MAE:.4f} | {a.hit_within_0_5:.1%} | {b.hit_within_0_5:.1%} |')
    cap=['| 批次 | 家族 | 配方 | 参数量 | 训练指标 | 验证指标 | 最佳轮数均值 |','|---|---|---|---:|---:|---:|---:|']
    for (fold,family,recipe),g in diag.groupby(['fold','family','recipe']):
        trainkey,valkey=('train_MAE','validation_MAE') if family=='Transformer' else ('train_CRPS','validation_CRPS_matched50')
        cap.append(f'| {fold} | {family} | {recipe} | {int(g.parameters.iloc[0])} | {g[trainkey].mean():.4f} | {g[valkey].mean():.4f} | {g.best_epoch.mean():.1f} |')
    conclusions=[]
    for origin in [3,4]:
        for model in ['Selected_TF','Ensemble_TF','Selected_DDPM','Ensemble_DDPM']:
            r=next(r for r in ci if r['fold']=='quarterly_pooled' and r['origin']==origin and r['model']==model and r['baseline']=='Current_rating')
            wins=sum(row(f,model,origin).MAE<row(f,'Current_rating',origin).MAE for f in ['2026Q1','2026Q2','2026Q3'])
            conclusions.append(f'- 第{origin}周{model}在{wins}/3个季度的MAE低于评分延续；合并差值{r["MAE_difference"]:+.4f}分，按季度内作品重抽样95%区间[{r["CI95_lower"]:+.4f}, {r["CI95_upper"]:+.4f}]。')
    selection=json.loads((root/'runs/primary48/selection.json').read_text())
    report=f'''# Transformer与DDPM容量、训练配方及时间稳健性实验

沿用`experiment/rating-eighth-temporal-holdout`分支，main未修改。原003实验完整保留。本轮在查看新成绩前冻结全部配方、种子、校准网格和四组数据划分，`protocol.json`保存来源与代码哈希。

## 研究问题与设计

原模型Transformer9057参数、DDPM15681参数；154部独立训练作品只产生308个重叠预测起点。绝对参数量小不等于没有过拟合，也不能只因成绩不佳认定容量不足。

- small8／original32／large64固定单层、4头、Huber点损失、epsilon扩散目标、dropout0.1、weight decay0.01，主要检验宽度及随之变化的前馈和去噪容量。
- anchored16是组合配方：16维、dropout0.2、weight decay0.05；点预测改为MAE损失并以零评分修正初始化；评分输入相对当前评分表示，同时保留当前绝对评分；DDPM尝试v参数化。组合收益不能全部归于其中一个组件。
- 每个配方、家族、数据折使用种子17／42／101，共96次拟合。保存每轮学习曲线、训练和验证误差、固定噪声损失、最佳轮次和参数量。该实验比较的是容量与轮次曲线，没有额外宣称做过样本量学习曲线。
- 验证期在0、0.25、0.5、0.75、1中选择评分修正的收缩系数；DDPM再以CRPS选择展宽系数。点预测取0等于评分延续；DDPM取0只将分布中心锚到当前评分，仍保留不确定性。配方和系数按各折验证资料选择，`selection.json`落盘后才计算测试成绩，所有预定容量的测试成绩仍完整公开。
- 新增读取相同完整历史的Ridge对照。MAE仍为主指标，±0.5命中率、RMSE及概率评价一并保留。

## 时间划分

完整评分池616部、1232个起点；池本身不可直接拟合。primary48沿用原003的154／48／48；2026Q1为125／48／105，Q2为239／48／117，Q3为353／48／124。每折均按真实标签可得时间清除尚未成熟的训练与验证作品，两个起点使用同一批作品。

三个季度测试队列彼此不重叠，共346部。primary48与Q3重叠，不能合计成第四个独立测试折。此前已查看的队列和方法探索不能重新叫作未见确认；本轮是冻结规则后的回顾性稳健性研究。三个季度仍不足以代表所有年份和站点。

## 测试结果

Selected模型为每种子指标均值，Ensemble为三个点模型平均或三个DDPM样本集合并后重新评分，二者不能混写。

{chr(10).join(lines)}

## 跨季度判断

{chr(10).join(conclusions)}

配对区间先对单作品的种子误差平均，再在各季度内重抽作品，条件于这些时间批次和已训练模型；不包含所有季度冲击或全部训练随机性。不得仅用低于零的合并均值宣布跨期稳定获胜，还应检查各折方向和命中率。

## 容量与拟合诊断

Transformer列为评分MAE，DDPM列的训练与验证均使用50个场景计算CRPS，不能横向比较两个家族的绝对值。原用于配方选择的200样本验证CRPS另存`training_diagnostics.csv`；匹配50样本的验证列仅用于诊断，不重新选型。训练指标在选择的检查点上计算。测试结果不能用于修改配方。

{chr(10).join(cap)}

训练下降而验证回升可支持过拟合解释；训练、验证一起变差还可能涉及优化或信息不足。更宽模型在部分折改善，不能被扩大成普遍欠拟合；不同季节分布也会影响训练—验证差距。具体曲线见`learning_curves.csv`及图。

## 审计与材料

逐条重算{audit['point_metric_checks']}组点指标、{audit['interval_checks']}组区间，并以独立成对样本公式核对{audit['independent_CRPS_checks']}组CRPS；{audit['training_only_normalization_checks']}个检查点核对训练期归一化。原32维点模型在primary48上复现003预测，最大差{audit['original_point_control_max_difference']:.2g}分。来源哈希保持一致。

`summary.csv`保存完整成绩；`training_diagnostics.csv`和`learning_curves.csv`解释容量与训练过程；`validation_selections.csv`记录每折选型；`paired_bootstrap.csv`给差值区间。模型权重、验证抽样、测试概率样本和核心代码快照保存在F盘004实验目录。参考依据见分支`docs/评分模型改进依据.md`。
'''
    (out/'README.md').write_text(report,encoding='utf-8')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,2,figsize=(11,4))
    for model in ['Current_rating','Ridge_full_history','Selected_TF','Ensemble_TF','Selected_DDPM']:
        for j,origin in enumerate([3,4]):
            g=summary[(summary.model==model)&(summary.origin==origin)&(summary.fold!='primary48')].sort_values('fold')
            axes[j].plot(g.fold,g.MAE,marker='o',label=model)
            axes[j].set(title=f'Week-{origin} to week-12 rating',ylabel='MAE (rating points)')
    axes[0].legend(fontsize=7);fig.tight_layout();fig.savefig(out/'temporal_robustness.png',dpi=160);plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(11,4))
    for recipe in ['small8','original32','large64','anchored16']:
        g=trace[(trace.fold=='primary48')&(trace.family=='Transformer')&(trace.recipe==recipe)&(trace.seed==cfg['seeds'][0])].sort_values('epoch')
        axes[0].plot(g.epoch,g.train_MAE,label=recipe);axes[1].plot(g.epoch,g.validation_MAE,label=recipe)
    axes[0].set(title=f'Primary48, seed {cfg["seeds"][0]}: training MAE',xlabel='Epoch',ylabel='MAE')
    axes[1].set(title=f'Primary48, seed {cfg["seeds"][0]}: validation MAE',xlabel='Epoch',ylabel='MAE');axes[0].legend(fontsize=8)
    fig.tight_layout();fig.savefig(out/'capacity_learning_curves.png',dpi=160);plt.close(fig)


if __name__=='__main__':main()
