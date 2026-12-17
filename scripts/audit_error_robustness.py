"""Audit saved forecasts without training or selecting models on test scores."""
import csv, json, statistics
from pathlib import Path
from collections import defaultdict
root=Path(__file__).resolve().parents[1]
source=root/'docs/experiments/002_rating/rating_predictions.csv'
groups=defaultdict(list)
with source.open(newline='',encoding='utf-8') as f:
    for row in csv.DictReader(f):
        if row['task'] != 'rating_week12': continue
        if row['origin'] not in ('3','4'): raise ValueError('Unexpected origin')
        error=float(row['prediction'])-float(row['actual'])
        groups[(row['model'],row['seed'],row['origin'])].append((row['subject_id'],error))
output=[]
for (model,seed,origin), pairs in sorted(groups.items()):
    ids=[i for i,e in pairs]
    if len(ids)!=len(set(ids)): raise ValueError('Duplicate work within model/seed/origin')
    errors=[e for i,e in pairs]; absolute=sorted(abs(e) for e in errors)
    n=len(errors)
    output.append(dict(model=model,seed=seed,origin=origin,n=n,mae=statistics.mean(absolute),rmse=(statistics.mean(e*e for e in errors))**.5,bias=statistics.mean(errors),median_absolute_error=statistics.median(absolute),p90_absolute_error=absolute[max(0,__import__('math').ceil(.9*n)-1)],errors_over_1_point=sum(e>1 for e in absolute)))
folder=root/'docs/experiments/006_error_robustness'; folder.mkdir(parents=True,exist_ok=True)
with (folder/'metrics.csv').open('w',newline='',encoding='utf-8') as f:
    w=csv.DictWriter(f,fieldnames=list(output[0]),lineterminator="\n");w.writeheader();w.writerows(output)
(folder/'audit.json').write_text(json.dumps(dict(source=str(source.relative_to(root)),groups=len(output),rows=sum(x['n'] for x in output),unit='Bangumi rating points',quantile='nearest rank',notes='Seeds are reported separately; repeated seeds are not independent subjects. Diagnostic only; no tuning on these results.'),indent=2),encoding='utf-8')
print(json.dumps(dict(groups=len(output),rows=sum(x['n'] for x in output))))
