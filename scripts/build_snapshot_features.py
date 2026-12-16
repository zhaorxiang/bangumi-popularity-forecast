"""Build auditable snapshot features; no train/test split or model fitting."""
import csv,json,math
from collections import defaultdict
from datetime import datetime,timezone,timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
source=ROOT/'data/enrichment/weekly';target=ROOT/'data/enrichment/snapshot_features.csv'
FIELDS=['subject_id','snapshot_at','air_date_as_recorded','platform','score_platform','rating_total','score_arithmetic','rating_std','rating_high_share_8_10','rating_low_share_1_4','collection_total','scheduled_main_episodes_by_snapshot','episode_dates_known','source_tags_as_recorded','historical_availability_verified','archive_manifest']
FIELDS += [f'rating_{i}' for i in range(1,11)]
rows=[]
for directory in sorted(source.iterdir()):
    manifest=directory/'manifest.json'
    if not manifest.exists():continue
    snapshot=datetime.strptime(directory.name,'%Y-%m-%d.%H%M%SZ').replace(tzinfo=timezone.utc)
    day=snapshot.astimezone(timezone(timedelta(hours=8))).date()
    eps=defaultdict(list)
    if (directory/'episodes.jsonl').exists():
        for line in (directory/'episodes.jsonl').open():
            e=json.loads(line)
            if e.get('type')==0:eps[e['subject_id']].append(e.get('airdate',''))
    for line in (directory/'subjects.jsonl').open():
        s=json.loads(line)
        if s.get('type')!=2:continue
        counts=[int(s.get('score_details',{}).get(str(i),0)) for i in range(1,11)]
        n=sum(counts);mean=sum((i+1)*v for i,v in enumerate(counts))/n if n else None
        variance=sum(v*((i+1)-mean)**2 for i,v in enumerate(counts))/n if n else None
        dates=[]
        for value in eps.get(s['id'],[]):
            try:dates.append(datetime.strptime(value,'%Y-%m-%d').date())
            except (ValueError,TypeError):pass
        row={'subject_id':s['id'],'snapshot_at':snapshot.isoformat(),'air_date_as_recorded':s.get('date',''),
            'platform':s.get('platform'),'score_platform':s.get('score') if n else None,
            'rating_total':n,'score_arithmetic':mean,'rating_std':math.sqrt(variance) if n else None,
            'rating_high_share_8_10':sum(counts[7:])/n if n else None,'rating_low_share_1_4':sum(counts[:4])/n if n else None,
            'collection_total':sum(s.get('favorite',{}).values()),
            'scheduled_main_episodes_by_snapshot':sum(d<=day for d in dates) if dates else None,
            'episode_dates_known':len(dates),'source_tags_as_recorded':json.dumps(s.get('meta_tags',[]),ensure_ascii=False),
            'historical_availability_verified':False,'archive_manifest':str(manifest.relative_to(ROOT))}
        row.update({f'rating_{i+1}':v for i,v in enumerate(counts)});rows.append(row)
with target.open('w',encoding='utf-8',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=FIELDS);writer.writeheader();writer.writerows(rows)
print('FEATURE_ROWS',len(rows),'(scheduled episode dates, NOT verified actual broadcast progress)')
