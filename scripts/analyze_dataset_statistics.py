"""Post-hoc descriptive statistics, never used to refit or select a model."""
import argparse,hashlib,json,shutil
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import pearsonr,spearmanr

def main():
    p=argparse.ArgumentParser();p.add_argument('--study-root',type=Path,required=True);p.add_argument('--publish-dir',type=Path,required=True);a=p.parse_args()
    root=a.study_root;out=root/'statistics';out.mkdir(exist_ok=True)
    rows=[json.loads(x) for x in (root/'pool/panel.jsonl').open()]
    primary=[json.loads(x) for x in (root/'folds/primary48/panel.jsonl').open()]
    trainids={r['subject_id'] for r in primary if r['split']=='train'}
    testids=set()
    for f in ['2026Q1','2026Q2','2026Q3']:
        rr=[json.loads(x) for x in (root/'folds'/f/'panel.jsonl').open()]
        ids={r['subject_id'] for r in rr if r['split']=='test'}
        assert not testids&ids;testids|=ids
    records=[]
    for r in rows:
        if r['origin']!=4:continue
        x=r['seq'];s3=x[2][0];s4=r['current_score'];s12=r['target_score']
        records.append({'subject_id':r['subject_id'],'premiere':r['premiere'],'S3':s3,'S4':s4,'S12':s12,
            'delta3':s12-s3,'delta4':s12-s4,'rating_count3':int(round(np.expm1(x[2][2]))),
            'rating_disagreement3':x[2][3]})
    data=pd.DataFrame(records);assert len(data)==616 and not data.subject_id.duplicated().any()
    assert data[['S3','S4','S12']].ge(1).all().all() and data[['S3','S4','S12']].le(10).all().all()
    subsets={'primary_training154':data[data.subject_id.isin(trainids)],'quarterly_test346':data[data.subject_id.isin(testids)],'all_eligible616':data}
    summaries=[];correlations=[];paired=[]
    rng=np.random.default_rng(20261217)
    for label,g in subsets.items():
        for column in ['S3','S4','S12','delta3','delta4','rating_count3','rating_disagreement3']:
            v=g[column].to_numpy();q=np.quantile(v,[.05,.25,.5,.75,.95])
            summaries.append({'subset':label,'variable':column,'works':len(g),'mean':float(v.mean()),'sample_sd':float(v.std(ddof=1)),
                'min':float(v.min()),'q05':q[0],'q25':q[1],'median':q[2],'q75':q[3],'q95':q[4],'max':float(v.max())})
        for origin in [3,4]:
            delta=g[f'delta{origin}'].to_numpy();score=g[f'S{origin}'].to_numpy()
            correlations.append({'subset':label,'origin':origin,'works':len(g),'pearson_score_vs_S12':float(pearsonr(score,g.S12)[0]),
                'spearman_score_vs_S12':float(spearmanr(score,g.S12)[0]),'MAE_if_persistence':float(np.abs(delta).mean()),
                'hit_within_0_5':float(np.mean(np.abs(delta)<=.5+1e-12)),'exactly_unchanged':float(np.mean(np.abs(delta)<1e-10)),
                'drop_over_0_5':float(np.mean(delta<-.5-1e-12)),'rise_over_0_5':float(np.mean(delta>.5+1e-12))})
        d=(np.abs(g.delta4)-np.abs(g.delta3)).to_numpy()
        boot=d[rng.integers(len(d),size=(5000,len(d)))].mean(1)
        paired.append({'subset':label,'works':len(g),'mean_abs_error_difference_week4_minus_week3':float(d.mean()),
            'CI95_lower':float(np.quantile(boot,.025)),'CI95_upper':float(np.quantile(boot,.975)),
            'spearman_rating_count_vs_abs_future_change':float(spearmanr(g.rating_count3,abs(g.delta3))[0]),
            'spearman_vote_disagreement_vs_abs_future_change':float(spearmanr(g.rating_disagreement3,abs(g.delta3))[0])})
    pd.DataFrame(summaries).to_csv(out/'descriptive_statistics.csv',index=False)
    pd.DataFrame(correlations).to_csv(out/'persistence_and_correlations.csv',index=False)
    pd.DataFrame(paired).to_csv(out/'paired_week_comparison.csv',index=False)
    data.to_csv(out/'work_level_statistics.csv',index=False)
    q1,q3=np.quantile(subsets['primary_training154'].rating_count3,[.25,.75]);groups=[]
    for label,g in subsets.items():
        categories=np.where(g.rating_count3<=q1,'low',np.where(g.rating_count3>=q3,'high','middle'))
        for category in ['low','middle','high']:
            part=g[categories==category]
            groups.append({'subset':label,'count_group':category,'works':len(part),'mean_abs_change3':float(abs(part.delta3).mean()),
                'median_abs_change3':float(abs(part.delta3).median()),'training_q25':q1,'training_q75':q3})
    pd.DataFrame(groups).to_csv(out/'rating_count_groups.csv',index=False)
    # Verify that this explanatory analysis uses the same test cohort as the model report.
    metrics=pd.read_csv(root/'report/quarterly_pooled.csv')
    for origin in [3,4]:
        r=next(r for r in correlations if r['subset']=='quarterly_test346' and r['origin']==origin)
        m=metrics[(metrics.model=='Current_rating')&(metrics.origin==origin)].iloc[0]
        assert abs(r['MAE_if_persistence']-m.MAE)<1e-12 and abs(r['hit_within_0_5']-m.hit_within_0_5)<1e-12
    result={'interpretation':'post-hoc descriptive analysis; not model selection; correlations are across works and do not establish causation',
        'subsets':{k:len(v) for k,v in subsets.items()},'summary':summaries,'correlations':correlations,'paired_comparisons':paired,
        'rating_count_groups':groups,'pool_sha256':hashlib.sha256((root/'pool/panel.jsonl').read_bytes()).hexdigest(),
        'checks_passed':True}
    (out/'statistics.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    g=subsets['quarterly_test346'];fig,axes=plt.subplots(1,2,figsize=(10,4))
    low=np.floor(g[['delta3','delta4']].min().min()*10)/10-.05
    high=np.ceil(g[['delta3','delta4']].max().max()*10)/10+.15
    bins=np.arange(low,high,.1)
    for t,color in [(3,'#087E8B'),(4,'#CF7A28')]:axes[0].hist(g[f'delta{t}'],bins=bins,histtype='step',linewidth=1.8,color=color,label=f'Week {t} to 12')
    axes[0].axvline(0,color='gray',linestyle='--');axes[0].set(xlabel='Future rating change',ylabel='Works',title='Most changes are small; some are large');axes[0].legend()
    axes[1].scatter(g.S3,g.S12,s=13,alpha=.35,color='#087E8B');axes[1].plot([1,10],[1,10],color='gray',linestyle='--')
    axes[1].set(xlabel='Week-3 rating',ylabel='Week-12 rating',title='346 distinct quarterly test works',xlim=(1,10),ylim=(1,10))
    fig.tight_layout();fig.savefig(out/'rating_statistics.png',dpi=160);plt.close(fig)
    # Histogram tails must remain visible; record observations outside displayed bins.
    result['histogram_outside_bins']={str(t):int(((g[f'delta{t}']<bins[0])|(g[f'delta{t}']>bins[-1])).sum()) for t in [3,4]}
    assert all(n==0 for n in result['histogram_outside_bins'].values())
    (out/'statistics.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    a.publish_dir.mkdir(parents=True,exist_ok=True)
    for f in out.iterdir():
        if f.is_file():shutil.copy2(f,a.publish_dir/f.name)
    print(json.dumps({'correlations':correlations,'paired_comparisons':paired,'count_groups':groups,'outside_bins':result['histogram_outside_bins']},ensure_ascii=False),flush=True)

if __name__=='__main__':main()
