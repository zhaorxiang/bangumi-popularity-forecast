"""As-of archived studio/director facts and observed prior-work reputation."""
import bisect,collections,hashlib,json,math,re,unicodedata
from datetime import datetime,timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'data/background';OUT.mkdir(parents=True,exist_ok=True)
def fields(text):
    result={}
    # An infobox field ends at the next field or final template delimiter.
    for m in re.finditer(r'^\|([^=\r\n]+)\s*=\s*(.*?)(?=^\|[^=\r\n]+=|\}\}\s*$|\Z)',text,re.M|re.S):
        result[m[1].strip()]=m[2].strip()
    return result
def entities(value):
    value=re.sub(r'\[([^\[\]]+)\]',lambda m:m[1].split('|')[-1],value)
    return sorted(set(unicodedata.normalize('NFKC',s).strip(' {}\r\n') for s in re.split(r'[、，,；;\n]+',value) if s.strip(' {}\r\n')))
def key(s):return re.sub(r'\s+','',unicodedata.normalize('NFKC',s)).casefold()
def build():
    annotation_path=OUT/'studio_entities.json'
    if not annotation_path.exists() and (ROOT/'benchmarks/background_annotations/accepted_studio_entities.json').exists():
        annotation_path.write_bytes((ROOT/'benchmarks/background_annotations/accepted_studio_entities.json').read_bytes())
    annotation=json.loads(annotation_path.read_text()) if annotation_path.exists() else {}
    aliases=annotation.get('studio_aliases',{});studio_tags=annotation.get('studio_tags',{})
    assert all(isinstance(k,str) and isinstance(v,str) and v.strip() for mapping in [aliases,studio_tags] for k,v in mapping.items())
    histories=collections.defaultdict(list);premieres={};companies=set()
    for p in sorted((ROOT/'data/enrichment/weekly').glob('*/subjects.jsonl')):
        stamp=datetime.strptime(p.parent.name,'%Y-%m-%d.%H%M%SZ').isoformat()+'+00:00'
        for line in p.open():
            s=json.loads(line);sid=s['id'];f=fields(s.get('infobox',''))
            credits=entities(f.get('动画制作',''));companies.update(credits)
            tags=[v['name'] for v in s.get('tags',[])];tag_evidence=[v for v in tags if v in studio_tags]
            studios=sorted(set(credits+[studio_tags[v] for v in tag_evidence]))
            histories[sid].append({'stamp':stamp,'score':s.get('score',0),'N':sum(s.get('score_details',{}).values()),'studios':studios,
                'director':entities(f.get('导演','')),'studio_evidence':f.get('动画制作',''),'director_evidence':f.get('导演',''),
                'source':str(p.relative_to(ROOT)),'tags':s.get('meta_tags',[]),'raw_tags':tags,'tag_evidence':tag_evidence,'credit_studios':credits})
            if s.get('date') and sid not in premieres:
                try:premieres[sid]=datetime.fromisoformat(s['date']+'T00:00:00+08:00')
                except ValueError:pass
    (OUT/'company_names.json').write_text(json.dumps(sorted(companies),ensure_ascii=False,indent=2))
    assert isinstance(aliases,dict) and all(isinstance(k,str) and isinstance(v,str) for k,v in aliases.items())
    def normalized(v):return key(aliases.get(v,v))
    def latest(sid,stamp):
        h=histories[sid];j=bisect.bisect_right([v['stamp'] for v in h],stamp)-1
        return h[j] if j>=0 else None
    rows=[json.loads(x) for x in (ROOT/'data/rating_experiments/panel.jsonl').open()]
    evidence=[];background=[];annotation_tokens=set()
    for r in rows:
        stamp=r['input_latest'];subject=latest(r['subject_id'],stamp);assert subject and subject['stamp']<=stamp
        annotation_tokens.update(subject['raw_tags'])
        studios={normalized(s) for s in subject['studios']};past=[];contributors=[]
        for sid,premiere in premieres.items():
            if sid==r['subject_id'] or premiere+timedelta(weeks=12)>datetime.fromisoformat(stamp):continue
            h=latest(sid,stamp)
            if not h or h['N']<20 or not 1<=h['score']<=10 or not studios.intersection(normalized(s) for s in h['studios']):continue
            assert h['stamp']<=stamp
            past.append(h['score']);contributors.append({'subject_id':sid,'observed_at':h['stamp'],'score':h['score'],'N':h['N']})
        value=[float(bool(studios)),math.log1p(len(past)),sum(past)/len(past) if past else 0,float(not past),float(bool(subject['director']))]
        evidence.append({'subject_id':r['subject_id'],'origin':r['origin'],'split':r['split'],'cutoff':r['forecast_cutoff'],'observed_at':subject['stamp'],
            'studios':subject['studios'],'studio_keys':sorted(studios),'directors':subject['director'],
            'studio_evidence':subject['studio_evidence'],'director_evidence':subject['director_evidence'],'source':subject['source'],
            'studio_tag_evidence':subject['tag_evidence'],'credit_studios':subject['credit_studios'],
            'prior_works':contributors,'prior_mean_rating':sum(past)/len(past) if past else None})
        background.append(value)
    (OUT/'entity_input.json').write_text(json.dumps({'infobox_company_names':sorted(companies),'tag_tokens':sorted(annotation_tokens)},ensure_ascii=False,indent=2))
    frequency=collections.Counter(s for e in evidence if e['split']=='train' and e['origin']==3 for s in e['studio_keys'])
    vocab=sorted(s for s,n in frequency.items() if n>=3)
    for r,e,value in zip(rows,evidence,background):
        vector=value+[float(s in e['studio_keys']) for s in vocab]+[float(any(s not in vocab for s in e['studio_keys']))]
        r['x_background']=r['x_source']+vector
        r['seq']=[s+vector for s in r['seq']]
    with (OUT/'panel.jsonl').open('w') as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')
    with (OUT/'evidence.jsonl').open('w') as f:
        for e in evidence:f.write(json.dumps(e,ensure_ascii=False)+'\n')
    audit={'task':'rating_forecast','works':len({r['subject_id'] for r in rows}),'origins':len(rows),'company_names':len(companies),
        'studio_vocabulary':vocab,'feature_names':['studio_known','log_prior_works','prior_mean_rating','prior_missing','director_known']+['studio:'+s for s in vocab]+['unseen_studio'],
        'coverage':{s:{'origins':sum(e['split']==s for e in evidence),'studio_known':sum(e['split']==s and bool(e['studios']) for e in evidence),'credit_studio_known':sum(e['split']==s and bool(e['credit_studios']) for e in evidence),'tag_proxy_known':sum(e['split']==s and bool(e['studio_tag_evidence']) for e in evidence),'prior_reputation_known':sum(e['split']==s and bool(e['prior_works']) for e in evidence)} for s in ['train','validation','test']},
        'deepseek_annotations_present':annotation_path.exists(),'annotation_sha256':hashlib.sha256(annotation_path.read_bytes()).hexdigest() if annotation_path.exists() else None,'base_dataset_sha256':hashlib.sha256((ROOT/'data/rating_experiments/panel.jsonl').read_bytes()).hexdigest(),
        'panel_sha256':hashlib.sha256((OUT/'panel.jsonl').read_bytes()).hexdigest(),
        'limitations':['Prior reputation covers collected candidate works only, not all studio history.','12 weeks since premiere is a maturity proxy, not verified completion.','AI-recognized studio tags are unverified credit proxies; infobox credits are recorded separately.','Studio aliases are model-assisted metadata, not a quality judgement.','Missing studio/reputation is explicitly marked, not imputed with current web reputation.']}
    (OUT/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2));print(json.dumps(audit,ensure_ascii=False),flush=True)
if __name__=='__main__':build()
