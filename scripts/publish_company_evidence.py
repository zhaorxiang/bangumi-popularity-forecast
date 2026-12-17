"""Publish compact credit/source ledgers without raw archives or application secrets."""
import csv,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];DEST=ROOT/'docs/experiments/004_company_history'
def run():
    rows=[];credits=[]
    for p in sorted((ROOT/'data/company_history').glob('*/manifest.json')):
        m=json.loads(p.read_text());a=m['asset']
        rows.append({'snapshot':p.parent.name,'exported_at':m['exported_at'],'source_url':a['source_url'],'expected_archive_sha256':a['archive_sha256'],'whole_archive_sha256_verified':m['whole_archive_sha256_verified'],'member_CRC_checked':m['member_CRC_checked_by_zipfile'],'range_bytes':m['range_bytes'],'person_CRC32':m['members']['person.jsonlines']['CRC32'],'credits_CRC32':m['members']['subject-persons.jsonlines']['CRC32']})
        if not m['history']:
            for c in json.loads((p.parent/'company_credits.json').read_text()):credits.append({'snapshot':p.parent.name,**{k:c[k] for k in ['person_id','subject_id','position']}})
    for name,values in [('source_manifest.csv',rows),('official_company_credits.csv',credits)]:
        with (DEST/name).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(values[0]),lineterminator='\n');w.writeheader();w.writerows(values)
    supplement=ROOT/'benchmarks/company_history_v2/current_company_references.json'
    if supplement.exists():
        lookup={r['subject_id']:r for r in json.loads(supplement.read_text())['records']};metadata=[]
        for line in (ROOT/'data/company_history_v2/evidence.jsonl').open():
            e=json.loads(line);ref=lookup.get(e['subject_id'],{})
            metadata.append({'subject_id':e['subject_id'],'origin':e['origin'],'split':e['split'],'asof_company_names':json.dumps(e['company_names'],ensure_ascii=False),'asof_mode':e['mode'],'asof_observed_at':e['observed_at'],'current_reference_studios':json.dumps(ref.get('animation_studios',[]),ensure_ascii=False),'current_reference_review_status':ref.get('review_status','not_requested'),'current_reference_sources':json.dumps([s['url'] for s in ref.get('sources',[])],ensure_ascii=False),'current_reference_historical_eligible':False})
        with (DEST/'background_metadata.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(metadata[0]),lineterminator='\n');w.writeheader();w.writerows(metadata)
    print('Published',len(rows),'source snapshots and',len(credits),'official company credits')
if __name__=='__main__':run()
