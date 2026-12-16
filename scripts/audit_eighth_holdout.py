"""Independently audit and publish the isolated one-eighth experiment."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--experiment-root', type=Path, required=True)
    ap.add_argument('--publish-dir', type=Path, required=True)
    args = ap.parse_args()
    root, dest = args.experiment_root, args.publish_dir
    protocol = json.loads((root/'data/protocol.json').read_text())
    manifest = json.loads((root/'run_manifest.json').read_text())
    assert digest(root/'data/panel.jsonl') == protocol['dataset_sha256']
    for path, sha in protocol['source_hashes'].items():
        assert digest(path) == sha, f'Original source changed: {path}'
    for rel, sha in manifest['files'].items():
        assert digest(root/'source'/rel.replace('\\','/')) == sha, f'Frozen code changed: {rel}'
    rows = [json.loads(line) for line in (root/'data/panel.jsonl').open()]
    ids = {s: {r['subject_id'] for r in rows if r['split'] == s} for s in ['train','validation','test']}
    assert all(len(ids[s]) == protocol['works_per_split'][s] for s in ids)
    assert not (ids['train'] & ids['validation'] or ids['train'] & ids['test'] or ids['validation'] & ids['test'])
    for s in ids:
        assert len([r for r in rows if r['split'] == s]) == 2 * len(ids[s])
    for earlier, later in [('train','validation'),('validation','test')]:
        assert max(datetime.fromisoformat(r['label_available']) for r in rows if r['split']==earlier) < min(datetime.fromisoformat(r['forecast_cutoff']) for r in rows if r['split']==later)
    test = [r for r in rows if r['split'] == 'test']
    lookup = {(r['subject_id'],r['origin']):r for r in test}
    pred = pd.read_csv(root/'results/predictions.csv')
    metrics = pd.read_csv(root/'results/metrics.csv')
    for (task, model, seed), group in pred.groupby(['task','model','seed'], dropna=False):
        assert not group.duplicated(['subject_id','origin']).any()
        assert set(zip(group.subject_id,group.origin)) == set(lookup)
        for p in group.itertuples():
            r = lookup[p.subject_id,p.origin]
            expected = r['target_score'] if task == 'rating_week12' else int(r['target_score'] >= protocol['config']['high_rating_threshold']) if task == 'high_rating' else int(r['target_delta'] <= -protocol['config']['rating_drop_threshold'])
            assert abs(p.actual-expected) < 1e-10
            if task == 'rating_week12':
                assert 1 <= p.prediction <= 10
                assert abs(p.current_score-r['current_score']) < 1e-10
                if model == 'Current_rating':
                    assert p.prediction == p.current_score
            else:
                assert 0 <= p.prediction <= 1
    point_checks = interval_checks = crps_checks = 0
    audited = []
    tolerance = protocol['config']['hit_tolerance']
    for _, m in metrics[metrics.task == 'rating_week12'].iterrows():
        g = pred[(pred.task == m.task) & (pred.model == m['model']) & (pred.origin == m.origin)]
        if not pd.isna(m.seed):
            g = g[g.seed == m.seed]
        assert len(g) == m.works
        error = np.abs(g.actual-g.prediction)
        assert abs(error.mean()-m.MAE) < 1e-10
        assert abs(np.sqrt(np.mean(error**2))-m.RMSE) < 1e-10
        point_checks += 1
        item = m.to_dict()
        item['hit_within_0_5'] = float((error <= tolerance + 1e-12).mean())
        audited.append(item)
        if not pd.isna(m.coverage90):
            assert abs(((g.actual >= g.lo90) & (g.actual <= g.hi90)).mean()-m.coverage90) < 1e-10
            assert abs((g.hi90-g.lo90).mean()-m.width90) < 1e-10
            interval_checks += 1
    for model, prefix in [('Rating_DDPM','rating_ddpm'), ('Rating_ARX_residual_bootstrap','rating_bootstrap')]:
        assert set(metrics[metrics.model == model].seed.astype(int)) == set(protocol['config']['seeds'])
        for seed in protocol['config']['seeds']:
            samples = np.load(root/f'results/{prefix}_samples_{seed}.npz')['scores']
            assert samples.shape == (len(test),protocol['config']['diffusion_samples'])
            assert np.isfinite(samples).all() and samples.min() >= 1 and samples.max() <= 10
            saved = pred[(pred.model == model) & (pred.seed == seed)].set_index(['subject_id','origin'])
            for i, r in enumerate(test):
                p = saved.loc[r['subject_id'],r['origin']]
                assert abs(p.prediction-np.median(samples[i])) < 1e-10
                assert abs(p.lo90-np.quantile(samples[i],.05)) < 1e-10
                assert abs(p.hi90-np.quantile(samples[i],.95)) < 1e-10
            for origin in [3,4]:
                ix = [i for i,r in enumerate(test) if r['origin'] == origin]
                x = samples[ix]
                y = np.array([test[i]['target_score'] for i in ix])
                # Independent pairwise CRPS, not the sorted formula used in fitting.
                direct = np.mean(np.abs(x-y[:,None])) - .5*np.mean(np.abs(x[:,:,None]-x[:,None,:]))
                m = metrics[(metrics.model == model) & (metrics.seed == seed) & (metrics.origin == origin)].iloc[0]
                assert abs(direct-m.CRPS) < 1e-10
                crps_checks += 1
    for _, m in metrics[metrics.task != 'rating_week12'].iterrows():
        g = pred[(pred.task == m.task) & (pred.model == m['model']) & (pred.origin == m.origin)]
        assert len(g) == m.works and int(g.actual.sum()) == m.positives
        assert abs(brier_score_loss(g.actual,g.prediction)-m.Brier) < 1e-10
        if g.actual.sum():
            assert abs(average_precision_score(g.actual,g.prediction)-m.AP) < 1e-10
    result_dir = root/'report'
    result_dir.mkdir(exist_ok=True)
    audited = pd.DataFrame(audited)
    audited.to_csv(result_dir/'metrics_by_seed.csv',index=False)
    summary = audited.groupby(['model','origin'],as_index=False).agg(works=('works','first'),
        MAE=('MAE','mean'), MAE_seed_sd=('MAE','std'), RMSE=('RMSE','mean'),
        hit_within_0_5=('hit_within_0_5','mean'), CRPS=('CRPS','mean'),
        coverage90=('coverage90','mean'), width90=('width90','mean'))
    summary['MAE_seed_sd'] = summary.MAE_seed_sd.fillna(0)
    summary.to_csv(result_dir/'summary.csv',index=False)
    rating = pred[pred.task == 'rating_week12'].copy()
    rating['error'] = np.abs(rating.actual-rating.prediction)
    ci = []
    rng = np.random.default_rng(20261216)
    for origin in [3,4]:
        tab = rating[rating.origin == origin].groupby(['subject_id','model']).error.mean().unstack()
        for baseline in ['Current_rating','Rating_only_ridge']:
            for model in tab:
                if model == baseline:
                    continue
                d = (tab[model]-tab[baseline]).to_numpy()
                boot = d[rng.integers(len(d),size=(4000,len(d)))].mean(1)
                ci.append({'origin':origin,'model':model,'baseline':baseline,'works':len(d),
                    'MAE_difference':float(d.mean()),'CI95_lower':float(np.quantile(boot,.025)),
                    'CI95_upper':float(np.quantile(boot,.975))})
    pd.DataFrame(ci).to_csv(result_dir/'paired_bootstrap.csv',index=False)
    audit = {'all_passed':True,'test_works':len(ids['test']),'test_origins':len(test),
        'point_metric_checks':point_checks,'interval_checks':interval_checks,
        'independent_pairwise_CRPS_checks':crps_checks,'source_hashes_unchanged':True,
        'frozen_code_hashes_unchanged':True,'dataset_sha256':protocol['dataset_sha256'],
        'predictions_sha256':digest(root/'results/predictions.csv')}
    (result_dir/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
    def value(model,origin,key):
        return float(summary[(summary.model==model)&(summary.origin==origin)].iloc[0][key])
    labels = [('当前评分延续','Current_rating'),('平均评分变化外推','Mean_rating_change_ARIMA010_drift'),
        ('ARIMA含回退','ARIMA100_with_persistence_fallback'),('共享AR(1)','Pooled_rating_AR1'),
        ('Ridge统计基线','Rating_only_ridge'),('共享ARX','Shared_rating_ARX'),
        ('共享ARX＋原作类型','Shared_rating_ARX_plus_source'),('ARX＋残差抽样','Rating_ARX_residual_bootstrap'),
        ('Transformer','Rating_Transformer'),('条件DDPM','Rating_DDPM')]
    lines = ['| 方法 | 第3周MAE | 第4周MAE | 第3周±0.5分命中率 | 第4周±0.5分命中率 |',
        '|---|---:|---:|---:|---:|']
    for label, model in labels:
        lines.append(f'| {label} | {value(model,3,"MAE"):.4f} | {value(model,4,"MAE"):.4f} | {value(model,3,"hit_within_0_5"):.1%} | {value(model,4,"hit_within_0_5"):.1%} |')
    prob = ['| 方法 | 起点 | CRPS | 90%覆盖率 | 区间宽度 |','|---|---:|---:|---:|---:|']
    for label, model in [labels[7],labels[9]]:
        for origin in [3,4]:
            prob.append(f'| {label} | {origin} | {value(model,origin,"CRPS"):.4f} | {value(model,origin,"coverage90"):.1%} | {value(model,origin,"width90"):.4f} |')
    decisions = []
    for origin in [3,4]:
        r = next(c for c in ci if c['origin']==origin and c['model']=='Rating_Transformer' and c['baseline']=='Current_rating')
        conclusion = '当前配对区间仍跨零，优势证据不足' if r['CI95_lower'] <= 0 <= r['CI95_upper'] else '当前配对区间未跨零；仅条件于本次48部作品及三次拟合'
        decisions.append(f'- 第{origin}周Transformer相对当前评分延续的MAE差为{r["MAE_difference"]:+.4f}分，按作品重抽样95%区间[{r["CI95_lower"]:+.4f}, {r["CI95_upper"]:+.4f}]；{conclusion}。')
    settings = json.loads((root/'results/settings.json').read_text())
    report = f'''# 约八分之一作品的时间留出测试

分支：`experiment/rating-eighth-temporal-holdout`；基于`9af8761`，未修改或合并main。

本实验是一次时间留出敏感性测试，不是八折交叉验证。源队列383部，按首播日期、ID排序，最后ceil(383/8)=48部作测试，占12.53%。验证组取测试预测前标签已成熟作品中最后48部；训练组还需在验证最早预测前已取得第12周评分。使用第3／4周预测同一个第12周评分。

## 划分与信息截止

- 训练154部、验证48部、测试48部，共250部、500个预测起点；测试每起点48部。
- 排除133部，逐作品原因见`cohort.csv`。它们不是被认定为坏数据，而是不能在该次拟合时使用尚未知晓的标签。
- 测试首播范围{protocol['test_premiere_range'][0]}—{protocol['test_premiere_range'][1]}，最早预测时刻{protocol['test_first_forecast']}。
- 两个起点使用同一批作品，分组不交叉，标准化仅拟合训练资料。模型配方与超参数网格沿用评分专版，参数、检查点和残差尺度只通过本轮验证组选择；种子17／42／101。
- ±0.5分命中率在配置中预先固定，只作易读补充；主指标仍为MAE。
- 这48部全部属于已查看的旧测试集，因此只能说明划分敏感性，不能重新称为未见盲测。当前较小样本与旧124部的误差不可直接比较成模型提升。

## 评分预测结果

深度与抽样模型为三个种子的指标均值；MAE单位为评分点，越小越好。种子差异见`metrics_by_seed.csv`，逐条预测见`predictions.csv`。

{chr(10).join(lines)}

## 概率预测结果

DDPM生成第12周评分的标量分布，不是完整未来路径。CRPS越低越好，90%区间需同时看实际覆盖和宽度。

{chr(10).join(prob)}

## 结论边界

{chr(10).join(decisions)}

- 48部中每一部就对应约2.08个百分点命中率；小幅差异需结合配对区间。重抽样先对种子误差平均，再以作品为单位，不把96个起点当成96部独立作品；区间不涵盖跨季度变化及全部训练随机性。
- MAE与±0.5分命中率衡量不同目标。本次Transformer两个起点的平均绝对误差较低，但±0.5分命中率低于当前评分延续；应同时保留这两项观察，不能把误差降低直接改称命中率提高。
- ARIMA在{settings['ARIMA']['total']}个起点中{settings['ARIMA']['fallback']}次回退，不能用其短历史表现概括传统统计模型的一般能力。
- 高评分和评分下降分类仍保留原程序输出，未据本次分类结果改动阈值，不作为本实验主结论。
- 后续如需更强结论，应冻结方案做多个预定时间外批次，或增加尚未查看的新批次。

## 审计与复现

逐条重算{point_checks}组点预测误差、{interval_checks}组区间，独立成对公式核对{crps_checks}组CRPS，全部通过。源数据和原始配置哈希未改变，训练时核心代码快照保存在F盘实验目录`source/`。原先main的评分专版未重跑或覆盖。

先用`prepare_eighth_holdout.py`冻结划分，再将其panel/config/output参数传给`run_experiments.py`；最后运行`audit_eighth_holdout.py`。完整命令见分支中的`docs/八分之一留出测试运行说明.md`。
'''
    (result_dir/'README.md').write_text(report,encoding='utf-8')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axes = plt.subplots(1,2,figsize=(10,4))
    for model in ['Current_rating','Rating_only_ridge','Rating_Transformer','Rating_DDPM']:
        g=summary[summary.model==model]
        axes[0].plot(g.origin,g.MAE,marker='o',label=model)
        axes[1].plot(g.origin,100*g.hit_within_0_5,marker='o',label=model)
    axes[0].set(title='48-work chronological holdout',xticks=[3,4],xlabel='Observed weeks',ylabel='MAE (rating points)')
    axes[1].set(title='Absolute error within 0.5 points',xticks=[3,4],xlabel='Observed weeks',ylabel='Hit rate (%)',ylim=(0,100))
    axes[0].legend(fontsize=7)
    fig.tight_layout();fig.savefig(result_dir/'holdout_results.png',dpi=160);plt.close(fig)
    dest.mkdir(parents=True,exist_ok=True)
    for f in result_dir.iterdir():
        if f.is_file():
            shutil.copy2(f,dest/f.name)
    for src,name in [(root/'data/protocol.json','protocol.json'),(root/'data/cohort.csv','cohort.csv'),
        (root/'run_manifest.json','run_manifest.json'),(root/'results/settings.json','settings.json'),
        (root/'results/predictions.csv','predictions.csv')]:
        shutil.copy2(src,result_dir/name)
        shutil.copy2(src,dest/name)
    print(json.dumps(audit,ensure_ascii=False),flush=True)
    print(summary[summary.model.isin(['Current_rating','Rating_only_ridge','Rating_Transformer','Rating_DDPM'])].to_string(index=False),flush=True)


if __name__ == '__main__':
    main()
