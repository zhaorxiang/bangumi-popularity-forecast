"""LEGACY: archived heat/growth benchmark; not the current rating task."""
"""Construct relative-age panels with as-of inputs and explicit label maturity."""
import json,math
from pathlib import Path
from datetime import datetime,date,timedelta,timezone
ROOT=Path(__file__).resolve().parents[2]
CFG=json.loads((ROOT/'configs/archive/experiment_growth.json').read_text())
OUT=ROOT/'data/experiments';OUT.mkdir(parents=True,exist_ok=True)
TZ=timezone(timedelta(hours=8))
def slog(x):return math.copysign(math.log1p(abs(x)),x)
def valid_date(s):
    try:return date.fromisoformat(s)
    except (ValueError,TypeError):return None
def extract(s,stamp):
    counts=[int(s.get('score_details',{}).get(str(i),0)) for i in range(1,11)]
    assert min(counts)>=0
    n=sum(counts);mean=sum((i+1)*v for i,v in enumerate(counts))/n if n else 0
    std=math.sqrt(sum(v*((i+1)-mean)**2 for i,v in enumerate(counts))/n) if n else 0
    fav=s.get('favorite',{})
    return {'stamp':stamp,'H':sum(fav.values()),'N':n,'score':float(s.get('score',0)) if n else None,
        'std':std,'high':sum(counts[7:])/n if n else 0,'low':sum(counts[:4])/n if n else 0,
        'wish':fav.get('wish',0),'doing':fav.get('doing',0),'platform':s.get('platform'),
        'tags':s.get('meta_tags',[]),'date':s.get('date','')}
def at_week(records,premiere,k):
    cutoff=datetime.combine(premiere,datetime.min.time(),TZ)+timedelta(weeks=k)
    eligible=[r for r in records if cutoff-timedelta(days=7)<r['stamp']<=cutoff]
    return eligible[-1] if eligible else None
def split_for(d):
    for split,key in [('train','train_premiere'),('validation','validation_premiere'),('test','test_premiere')]:
        if CFG[key][0]<=d.isoformat()<=CFG[key][1]:return split
    return None
def build():
    histories={};premieres={};snapshot_count=0
    for directory in sorted((ROOT/'data/enrichment/weekly').iterdir()):
        if not (directory/'manifest.json').exists():continue
        stamp=datetime.strptime(directory.name,'%Y-%m-%d.%H%M%SZ').replace(tzinfo=timezone.utc)
        snapshot_count+=1
        for line in (directory/'subjects.jsonl').open(encoding='utf-8'):
            s=json.loads(line)
            if s.get('type')!=2 or s.get('platform') not in [1,5,'TV','WEB']:continue
            sid=s['id'];histories.setdefault(sid,[]).append(extract(s,stamp))
            d=valid_date(s.get('date'))
            if d and sid not in premieres:premieres[sid]=d
    rows=[];coverage=[];global_coverage=[]
    for sid,records in histories.items():
        if sid not in premieres:continue
        d=premieres[sid];split=split_for(d)
        weeks={k:at_week(records,d,k) for k in range(1,13)}
        endpoint=weeks[12]
        complete=all(weeks.values())
        rated=complete and all(weeks[k]['score'] is not None for k in [3,4,12])
        global_coverage.append({'subject_id':sid,'premiere_as_first_archived':d.isoformat(),
            'fixed_split':split or 'outside_fixed_splits','available_week_count':sum(v is not None for v in weeks.values()),
            'complete_week1_to12':complete,'rating_at3_4_12_complete':rated})
        if not split:continue
        coverage.append({'subject_id':sid,'split':split,'premiere':d.isoformat(),'available_weeks':[k for k,v in weeks.items() if v],
            'has_week12':bool(endpoint),'premiere_revision_seen':any(r['date'] and r['date']!=d.isoformat() for r in records)})
        if any(weeks[k] is None for k in range(1,13)):continue
        for t in CFG['origins']:
            if not endpoint or any(weeks[k] is None for k in range(1,t+5)):continue
            history=[weeks[k] for k in range(1,t+1)];cur=history[-1];deltas=[history[k]['H']-history[k-1]['H'] for k in range(1,t)]
            seq=[]
            for k,r in enumerate(history):
                seq.append([math.log1p(r['H']),slog(deltas[k-1]) if k else 0,math.log1p(r['N']),
                    r['score'] if r['score'] is not None else 0,int(r['score'] is not None),r['std'],r['high'],r['low'],
                    math.log1p(r['wish']),math.log1p(r['doing'])])
            static=[math.log1p(cur['H']),slog(deltas[-1]),slog(sum(deltas)/len(deltas)),
                slog(deltas[-1]-deltas[-2]) if len(deltas)>1 else 0,
                cur['score'] if cur['score'] is not None else 0,math.log1p(cur['N']),cur['std'],cur['high'],cur['low'],
                cur['score']-history[-2]['score'] if cur['score'] is not None and history[-2]['score'] is not None else 0,
                slog(cur['N']-history[-2]['N']),t,int(cur['platform'] in [5,'WEB'])]
            tags=cur['tags']
            extra=[int(tag in tags) for tag in ['原创','漫画改','小说改','游戏改']]
            future=[weeks[k]['H']-weeks[k-1]['H'] for k in range(t+1,t+5)]
            # Every model sees the same contiguous histories and all-four-step label panel.
            rows.append({'subject_id':sid,'split':split,'premiere':d.isoformat(),'origin':t,'seq':seq,
                'x':static,'x_ip':static+extra,'H':cur['H'],'score':cur['score'],'N':cur['N'],
                'future_g':future,'endpoint_H':endpoint['H'],'endpoint_score':endpoint['score'],
                'input_latest':cur['stamp'].isoformat(),'forecast_cutoff':(datetime.combine(d,datetime.min.time(),TZ)+timedelta(weeks=t)).isoformat(),
                'label_available':endpoint['stamp'].isoformat(),'growth_label_available':weeks[t+4]['stamp'].isoformat(),
                'history_H':[r['H'] for r in history]})
    # Frozen cohort boundaries must purge future labels even when inputs precede the split.
    for earlier,later in [('train','validation'),('validation','test')]:
        old=[r for r in rows if r['split']==earlier];new=[r for r in rows if r['split']==later]
        if old and new:assert max(datetime.fromisoformat(r['label_available']) for r in old)<min(datetime.fromisoformat(r['forecast_cutoff']) for r in new),'Immature labels cross split'
    for r in rows:assert datetime.fromisoformat(r['input_latest'])<=datetime.fromisoformat(r['forecast_cutoff'])
    ids={s:{r['subject_id'] for r in rows if r['split']==s} for s in ['train','validation','test']}
    assert not(ids['train']&ids['validation'] or ids['train']&ids['test'] or ids['validation']&ids['test'])
    with (OUT/'panel.jsonl').open('w',encoding='utf-8') as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')
    used=set().union(*ids.values())
    for g in global_coverage:g['included_in_first_experiment']=g['subject_id'] in used
    global_counts={'candidate_ids_observed':len(histories),'with_valid_archived_premiere':len(premieres),
        'complete_week1_to12':sum(g['complete_week1_to12'] for g in global_coverage),
        'complete_week1_to12_and_ratings_at3_4_12':sum(g['rating_at3_4_12_complete'] for g in global_coverage),
        'used_in_first_experiment':len(used),
        'complete_outside_fixed_splits':sum(g['complete_week1_to12'] and not g['included_in_first_experiment'] for g in global_coverage)}
    rating_counts={}
    for split in ids:
        selected=[r for r in rows if r['split']==split and r['origin'] in [3,4] and r['score'] is not None and r['endpoint_score'] is not None]
        rating_counts[split]={'distinct_works':len({r['subject_id'] for r in selected}),'windows':len(selected),
            'week3_works':sum(r['origin']==3 for r in selected),'week4_works':sum(r['origin']==4 for r in selected)}
    audit={'snapshots':snapshot_count,'rows':len(rows),'works_per_split':{k:len(v) for k,v in ids.items()},'config':CFG,'coverage':coverage,
        'global_counts':global_counts,'global_coverage':global_coverage,'rating_counts':rating_counts,
        'limitations':['Export-time availability is assumed, not proven.','Cohort IDs were discovered from later monthly snapshots; deleted/unlisted works may be missing.','First valid archived premiere is fixed; revised dates flagged, not silently replaced.','No current comments or current IP statistics used.','Four-step-complete and week12-complete panel; missingness and coverage reported.']}
    (OUT/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:audit[k] for k in ['snapshots','rows','works_per_split']},ensure_ascii=False))
if __name__=='__main__':build()
