"""Default dataset: early platform-rating histories -> week-12 platform score."""
import json,math,hashlib
from pathlib import Path
from datetime import datetime,date,timedelta,timezone
ROOT=Path(__file__).resolve().parents[1]
CFG=json.loads((ROOT/'configs/experiment.json').read_text())
assert CFG['task']=='rating_forecast' and CFG['target']=='platform_score_at_week12'
assert CFG['endpoint_week']==12 and CFG['observation_weeks']==[3,4] and CFG['require_common_scored_cohort'] is True
OUT=ROOT/'data/rating_experiments'
TZ=timezone(timedelta(hours=8))
CORE=['current_score','last_score_change','mean_score_change','log_rating_count','signed_log_rating_count_change','rating_std','high_score_share','low_score_share','observed_week','is_WEB']
FULL=CORE+['log_attention','log_wish','log_doing']
SOURCE=FULL+['original','manga_adaptation','novel_adaptation','game_adaptation','source_unknown']
def slog(v):return math.copysign(math.log1p(abs(v)),v)
def valid_date(v):
    try:return date.fromisoformat(v)
    except (ValueError,TypeError):return None
def at_week(records,premiere,k):
    cutoff=datetime.combine(premiere,datetime.min.time(),TZ)+timedelta(weeks=k)
    candidates=[r for r in records if cutoff-timedelta(days=7)<r['stamp']<=cutoff]
    return candidates[-1] if candidates else None
def extract(s,stamp):
    counts=[int(s.get('score_details',{}).get(str(i),0)) for i in range(1,11)]
    assert min(counts)>=0
    n=sum(counts);mean=sum((i+1)*v for i,v in enumerate(counts))/n if n else 0
    std=math.sqrt(sum(v*((i+1)-mean)**2 for i,v in enumerate(counts))/n) if n else 0
    score=float(s.get('score',0));score=score if n and 1<=score<=10 else None
    f=s.get('favorite',{})
    return {'stamp':stamp,'score':score,'N':n,'std':std,'high':sum(counts[7:])/n if n else 0,'low':sum(counts[:4])/n if n else 0,
        'H':sum(f.values()),'wish':f.get('wish',0),'doing':f.get('doing',0),'platform':s.get('platform'),
        'date':s.get('date'),'tags':s.get('meta_tags',[])}
def split_for(d):
    for s,key in [('train','train_premiere'),('validation','validation_premiere'),('test','test_premiere')]:
        if CFG[key][0]<=d.isoformat()<=CFG[key][1]:return s
    return None
def build():
    histories={};premieres={};exports=[]
    for p in sorted((ROOT/'data/enrichment/weekly').glob('*/manifest.json')):
        stamp=datetime.strptime(p.parent.name,'%Y-%m-%d.%H%M%SZ').replace(tzinfo=timezone.utc);exports.append(stamp.isoformat())
        for line in (p.parent/'subjects.jsonl').open(encoding='utf-8'):
            s=json.loads(line)
            if s.get('type')!=2 or s.get('platform') not in [1,5,'TV','WEB']:continue
            sid=s['id'];histories.setdefault(sid,[]).append(extract(s,stamp));d=valid_date(s.get('date'))
            if d and sid not in premieres:premieres[sid]=d
    rows=[];coverage=[];pairs={}
    for sid,records in histories.items():
        if sid not in premieres:continue
        d=premieres[sid];split=split_for(d);w={k:at_week(records,d,k) for k in range(1,13)}
        full=all(w.values());rated=full and all(w[k]['score'] is not None for k in [3,4,12])
        coverage.append({'subject_id':sid,'premiere':d.isoformat(),'split':split or 'outside_fixed_splits','complete12':full,'rating_eligible':rated,
            'date_revision_seen':any(r['date'] and r['date']!=d.isoformat() for r in records)})
        if not rated or not split:continue
        if split=='train':
            for k in range(2,13):
                if w[k-1]['score'] is not None and w[k]['score'] is not None:pairs[(sid,k)]=[w[k-1]['score'],w[k]['score']]
        for t in CFG['observation_weeks']:
            history=[w[k] for k in range(1,t+1)];cur=history[-1]
            changes=[history[j]['score']-history[j-1]['score'] for j in range(1,t) if history[j]['score'] is not None and history[j-1]['score'] is not None]
            last=cur['score']-history[-2]['score'] if history[-2]['score'] is not None else 0
            core=[cur['score'],last,sum(changes)/len(changes) if changes else 0,math.log1p(cur['N']),slog(cur['N']-history[-2]['N']),
                cur['std'],cur['high'],cur['low'],t,int(cur['platform'] in [5,'WEB'])]
            fullx=core+[math.log1p(cur['H']),math.log1p(cur['wish']),math.log1p(cur['doing'])]
            tags=[int(tag in cur['tags']) for tag in ['原创','漫画改','小说改','游戏改']]
            seq=[[r['score'] or 0,int(r['score'] is not None),math.log1p(r['N']),r['std'],r['high'],r['low'],
                math.log1p(r['H']),math.log1p(r['wish']),math.log1p(r['doing']),j/4] for j,r in enumerate(history,start=1)]
            rows.append({'subject_id':sid,'split':split,'premiere':d.isoformat(),'origin':t,'seq':seq,'x_core':core,'x_full':fullx,
                'x_source':fullx+tags+[int(not any(tags))],'current_score':cur['score'],'target_score':w[12]['score'],
                'target_delta':w[12]['score']-cur['score'],'score_history':[r['score'] for r in history],
                'forecast_cutoff':(datetime.combine(d,datetime.min.time(),TZ)+timedelta(weeks=t)).isoformat(),
                'input_latest':cur['stamp'].isoformat(),'label_available':w[12]['stamp'].isoformat()})
    ids={s:{r['subject_id'] for r in rows if r['split']==s} for s in ['train','validation','test']}
    assert not(ids['train']&ids['validation'] or ids['train']&ids['test'] or ids['validation']&ids['test'])
    for early,later in [('train','validation'),('validation','test')]:
        a=[r for r in rows if r['split']==early];b=[r for r in rows if r['split']==later]
        if a and b:assert max(datetime.fromisoformat(r['label_available']) for r in a)<min(datetime.fromisoformat(r['forecast_cutoff']) for r in b)
    for r in rows:
        assert len(r['seq'])==r['origin'] and 1<=r['target_score']<=10
        assert datetime.fromisoformat(r['input_latest'])<=datetime.fromisoformat(r['forecast_cutoff'])
    OUT.mkdir(parents=True,exist_ok=True)
    with (OUT/'panel.jsonl').open('w',encoding='utf-8') as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')
    audit={'task':'rating_forecast','target':'platform_score_at_week12','config':CFG,'exports':len(exports),
        'global_candidates':len(histories),'complete12':sum(r['complete12'] for r in coverage),'rating_eligible':sum(r['rating_eligible'] for r in coverage),
        'works_per_split':{s:len(v) for s,v in ids.items()},'prediction_origins':len(rows),'coverage':coverage,
        'feature_names':{'core':CORE,'full':FULL,'source':SOURCE},'training_rating_pairs':list(pairs.values()),
        'dataset_sha256':hashlib.sha256((OUT/'panel.jsonl').read_bytes()).hexdigest(),
        'limitations':['Complete12 and common scored cohort are restrictive selection conditions.','First archived premiere date is fixed, revisions flagged.','Export timestamp approximates historical availability.','IDs discovered in later monthly snapshots.','Current comments and current original-work scores are excluded.']}
    (OUT/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:audit[k] for k in ['task','global_candidates','complete12','rating_eligible','works_per_split','prediction_origins']},ensure_ascii=False))
if __name__=='__main__':build()
