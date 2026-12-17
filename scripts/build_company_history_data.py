"""Version 2: archived official production-company IDs and a pre-cohort history pool."""
import collections,csv,hashlib,json,math
from datetime import datetime,timedelta
from pathlib import Path
from build_background_data import key,fields,entities
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'data/company_history_v2'
def build():
    OUT.mkdir(parents=True,exist_ok=True);source=ROOT/'data/company_history'
    collection=json.loads((source/'collection_audit.json').read_text());assert collection['complete']
    earliest=sorted(source.glob('*/manifest.json'))[0].parent
    first=json.loads((earliest/'manifest.json').read_text());history_at=first['exported_at']
    assert first['history'] and first['whole_archive_sha256_verified']
    production=collections.defaultdict(set)
    for c in json.loads((earliest/'company_credits.json').read_text()):
        if c['position']==67:production[c['subject_id']].add(c['person_id'])
    pool={};company_works=collections.defaultdict(set)
    for line in (earliest/'anime.jsonl').open():
        s=json.loads(line)
        try:d=datetime.fromisoformat(s['date']+'T00:00:00+08:00')
        except (ValueError,TypeError):continue
        n=sum((s.get('score_details') or {}).values());rating=s.get('score') or 0
        if s.get('platform') not in [1,5,'TV','WEB'] or d+timedelta(weeks=12)>datetime.fromisoformat(history_at) or n<20 or not 1<=rating<=10 or not production[s['id']]:continue
        pool[s['id']]={'subject_id':s['id'],'premiere':s['date'],'score':rating,'N':n,'company_ids':sorted(production[s['id']])}
        for company in production[s['id']]:company_works[company].add(s['id'])
    assert len(pool)>100
    global_mean=sum(s['score'] for s in pool.values())/len(pool)
    rows=[json.loads(x) for x in (ROOT/'data/rating_experiments/panel.jsonl').open()]
    old={(e['subject_id'],e['origin']):e for e in [json.loads(x) for x in (ROOT/'data/background/evidence.jsonl').open()]}
    assert not set(pool).intersection(r['subject_id'] for r in rows)
    cached={};evidence=[];all_companies={}
    annotations=json.loads((ROOT/'benchmarks/background_annotations/accepted_studio_entities.json').read_text());aliases=annotations['studio_aliases']
    def canonical(name):return key(aliases.get(name,name))
    for r in rows:
        stamp=datetime.fromisoformat(r['input_latest']).strftime('%Y-%m-%d.%H%M%SZ');directory=source/stamp
        if stamp not in cached:
            manifest=json.loads((directory/'manifest.json').read_text());assert datetime.fromisoformat(manifest['exported_at'])<=datetime.fromisoformat(r['input_latest'])
            companies={int(k):v for k,v in json.loads((directory/'companies.json').read_text()).items()};credits=collections.defaultdict(set);name_index=collections.defaultdict(set)
            for cid,c in companies.items():
                all_companies[cid]=c['name'];name_index[canonical(c['name'])].add(cid)
                for alias in entities(fields(c.get('infobox') or '').get('别名','')):name_index[canonical(alias)].add(cid)
            for c in json.loads((directory/'company_credits.json').read_text()):
                if c['position']==67 and c['person_id'] in companies:credits[c['subject_id']].add(c['person_id'])
            cached[stamp]=(credits,name_index)
        credits,name_index=cached[stamp];ids=set(credits[r['subject_id']]);mode='official_position_67'
        if not ids:
            mode='archived_name_proxy'
            for name in old[r['subject_id'],r['origin']]['studios']:
                matches=name_index.get(canonical(name),set())
                if len(matches)==1:ids.update(matches)
                elif not matches:
                    # Preserve an archived studio name even if no official Person ID exists.
                    # Negative deterministic local IDs never borrow another company's history.
                    cid=-int(hashlib.sha256(canonical(name).encode()).hexdigest()[:12],16)
                    ids.add(cid);all_companies[cid]=name
        past=set().union(*(company_works[c] for c in ids)) if ids else set()
        scores=[pool[s]['score'] for s in sorted(past)];n=len(scores)
        mean=sum(scores)/n if n else global_mean
        std=(sum((s-mean)**2 for s in scores)/n)**.5 if n else 0
        # Smoothing constants fixed before the new experiment; no test-label fitting.
        vector=[float(bool(ids)),math.log1p(n),(sum(scores)+10*global_mean)/(n+10),std,
                sum(s>=8 for s in scores)/n if n else 0,float(not n),math.log1p(len(ids))]
        evidence.append({'subject_id':r['subject_id'],'origin':r['origin'],'split':r['split'],'observed_at':r['input_latest'],'company_ids':sorted(ids),'company_names':[all_companies[c] for c in sorted(ids)],
            'mode':mode if ids else 'missing','credit_manifest':str((directory/'manifest.json').relative_to(ROOT)),
            'history_observed_at':history_at,'prior_work_count':n,'prior_mean_rating':mean if n else None,'prior_work_ids_sha256':hashlib.sha256(json.dumps(sorted(past)).encode()).hexdigest(),'history_features':vector})
    vocab=sorted({c for e in evidence if e['split']=='train' for c in e['company_ids']})
    for r,e in zip(rows,evidence):
        identity=[float(c in e['company_ids']) for c in vocab]+[float(any(c not in vocab for c in e['company_ids']))]
        full=e['history_features']+identity
        r['x_identity']=r['x_source']+identity;r['x_history']=r['x_source']+e['history_features'];r['x_background']=r['x_source']+full
        r['seq']=[s+full for s in r['seq']]
    for name,values in [('panel.jsonl',rows),('evidence.jsonl',evidence),('history_pool.jsonl',list(pool.values()))]:
        with (OUT/name).open('w') as f:
            for value in values:f.write(json.dumps(value,ensure_ascii=False)+'\n')
    audit={'task':'rating_forecast','version':2,'base_dataset_sha256':hashlib.sha256((ROOT/'data/rating_experiments/panel.jsonl').read_bytes()).hexdigest(),
        'panel_sha256':hashlib.sha256((OUT/'panel.jsonl').read_bytes()).hexdigest(),'history_pool_sha256':hashlib.sha256((OUT/'history_pool.jsonl').read_bytes()).hexdigest(),
        'history_observed_at':history_at,'history_works':len(pool),'history_company_count':sum(bool(v) for v in company_works.values()),'global_prior_mean':global_mean,'shrinkage_pseudo_works':10,
        'company_vocabulary':vocab,'company_names':all_companies,'history_feature_names':['company_known','log_prior_works','smoothed_prior_mean','prior_std','prior_high_share','prior_missing','log_coproducers'],
        'coverage':{s:{'origins':sum(e['split']==s for e in evidence),'official_company_known':sum(e['split']==s and e['mode']=='official_position_67' for e in evidence),'any_company_known':sum(e['split']==s and bool(e['company_ids']) for e in evidence),'prior_history_known':sum(e['split']==s and e['prior_work_count']>0 for e in evidence)} for s in ['train','validation','test']},
        'limitations':['All company history ratings frozen at the first pre-cohort archive, not all-time final scores.','TV/WEB works with 20 ratings and 12-week maturity proxy only.','Fallback name/tag matching is kept separate from official production credits; negative IDs identify unmatched archived name proxies, not official Persons.','Company history is an association, not a causal measure of quality.','Rare training companies now retain separate IDs; unseen test companies still require history or an unseen flag.']}
    (OUT/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in audit.items() if k not in ['company_names','company_vocabulary']},ensure_ascii=False),flush=True)
if __name__=='__main__':build()
