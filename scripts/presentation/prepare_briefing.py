"""Read frozen experiment artifacts; no fitting or model selection is performed."""
import csv, hashlib, json, os
from pathlib import Path
import numpy as np

ROOT = Path(os.environ.get('BANGUMI_PRESENTATION_ROOT', Path(__file__).resolve().parents[1]))
EXP = ROOT.parent / 'bangumi_forecast/experiments/004_capacity_robustness'
def csvrows(p):
    with p.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
sources = [EXP/'report'/n for n in ['quarterly_pooled.csv','summary.csv','predictions.csv','learning_curves.csv','training_diagnostics.csv','paired_bootstrap.csv','audit.json']]
sources += [EXP/'statistics'/n for n in ['statistics.json','work_level_statistics.csv','rating_count_groups.csv','persistence_and_correlations.csv']]
sources += [EXP/'folds/2026Q3/panel.jsonl',EXP/'runs/2026Q3/test_ensemble_DDPM.npz']
pooled = csvrows(sources[0]); summary = csvrows(sources[1]); predictions = csvrows(sources[2])
pan = [json.loads(l) for l in (EXP/'folds/2026Q3/panel.jsonl').read_text(encoding='utf-8').splitlines()]
test = [r for r in pan if r['split']=='test']
eligible = sorted([r for r in test if r['origin']==4], key=lambda r:(r['seq'][3][2],r['subject_id']))
# Pick by available input only, independent of target and forecast errors.
example = eligible[len(eligible)//2]
ix = test.index(example); sid = example['subject_id']
samples = np.load(EXP/'runs/2026Q3/test_ensemble_DDPM.npz')['scores'][ix]
example['models'] = {r['model']:{k:float(r[k]) for k in ['prediction','actual','current_score']} for r in predictions if r['fold']=='2026Q3' and int(r['subject_id'])==sid and r['origin']=='4' and r['model'] in ['Current_rating','Ridge_full_history','Ensemble_TF','Ensemble_DDPM']}
example['display_rows'] = [[str(i+1),f'{x[0]:.1f}',str(round(np.expm1(x[2]))),f'{x[3]:.2f}'] for i,x in enumerate(example['seq'])]
edges=np.linspace(1,10,37); freq,_=np.histogram(samples,bins=edges)
example['distribution']={'labels':[f'{v:.2f}' for v in (edges[:-1]+edges[1:])/2], 'counts':freq.tolist(),'q05':float(np.quantile(samples,.05)),'q50':float(np.median(samples)),'q95':float(np.quantile(samples,.95)),'n':len(samples)}
assert sum(freq)==len(samples)==600
quarter_ids = {int(r['subject_id']) for r in predictions if r['fold'] in ['2026Q1','2026Q2','2026Q3']}
works = [r for r in csvrows(EXP/'statistics/work_level_statistics.csv') if int(r['subject_id']) in quarter_ids]
assert len(works)==len(quarter_ids)==346
delta=np.array([float(r['delta3']) for r in works]); edges=np.arange(-4.75,3.751,.5); freq,_=np.histogram(delta,bins=edges)
assert sum(freq)==346
curves=[r for r in csvrows(EXP/'report/learning_curves.csv') if r['fold']=='primary48' and r['recipe']=='large64' and r['family']=='Transformer' and r['seed']=='17']
diag=csvrows(EXP/'report/training_diagnostics.csv')
capacity=[]
for recipe in ['small8','original32','large64','anchored16']:
    a=[r for r in diag if r['fold']=='primary48' and r['recipe']==recipe and r['family']=='Transformer']
    capacity.append({'recipe':recipe,'parameters':int(a[0]['parameters']),'validation_MAE':float(np.mean([float(r['validation_MAE']) for r in a]))})
refs=[
 {'id':1,'short':'Bangumi Archive','title':'Wiki Data Public Archive；历史归档与字段定义','url':'https://github.com/bangumi/Archive'},
 {'id':2,'short':'Hyndman & Athanasopoulos, FPP3, Ch.5','title':'Forecasting: Principles and Practice，第5章：基线、评价与时间回测','url':'https://otexts.com/fpp3/toolbox.html'},
 {'id':3,'short':'Vaswani et al., NeurIPS 2017','title':'Attention Is All You Need','url':'https://arxiv.org/abs/1706.03762'},
 {'id':4,'short':'Ho et al., NeurIPS 2020','title':'Denoising Diffusion Probabilistic Models','url':'https://arxiv.org/abs/2006.11239'},
 {'id':5,'short':'Zeng et al., AAAI 2023','title':'Are Transformers Effective for Time Series Forecasting?','url':'https://arxiv.org/abs/2205.13504'},
 {'id':6,'short':'Salimans & Ho, ICLR 2022','title':'Progressive Distillation for Fast Sampling of Diffusion Models','url':'https://arxiv.org/abs/2202.00512'},
 {'id':7,'short':'Gneiting & Katzfuss, 2014','title':'Probabilistic Forecasting, Annual Review of Statistics and Its Application 1:125–151','url':'https://doi.org/10.1146/annurev-statistics-062713-085831'},
 {'id':8,'short':'scikit-learn 官方文档','title':'Validation curves: plotting scores to evaluate models','url':'https://scikit-learn.org/stable/modules/learning_curve.html'},
]
D={'source_sha256':{str(p):sha(p) for p in sources},'pooled':pooled,'summary':summary,'example':example,'example_selection':'2026Q3 test origin4; median rank of log rating count, tie subject ID; no use of target or errors', 'histogram':{'labels':[f'{v:+.1f}' for v in (edges[:-1]+edges[1:])/2],'counts':freq.tolist()},'scatter':{'x':[float(r['S3']) for r in works],'y':[float(r['S12']) for r in works]},'statistics':json.loads((EXP/'statistics/statistics.json').read_text(encoding='utf-8')),'curves':curves,'capacity':capacity,'bootstrap':csvrows(EXP/'report/paired_bootstrap.csv'),'references':refs,'experiment_audit':json.loads((EXP/'report/audit.json').read_text(encoding='utf-8'))}
(ROOT/'data/briefing.json').write_text(json.dumps(D,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
print(json.dumps({'works':len(works),'example_id':sid,'example_scores':example['score_history'],'actual':example['target_score'],'models':example['models'],'q':example['distribution'],'capacity':capacity,'curve_epochs':len(curves)},ensure_ascii=False))
