"""Retrieve official archived company credits using ZIP byte ranges, not current staff APIs."""
import argparse,concurrent.futures,csv,hashlib,io,json,zipfile
from pathlib import Path
from datetime import datetime,timezone
import requests
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'data/company_history'
class RangeFile(io.RawIOBase):
    def __init__(self,url,size):self.url=url;self.size=size;self.pos=0;self.cache=b'';self.start=0;self.session=requests.Session();self.bytes=0
    def seekable(self):return True
    def readable(self):return True
    def tell(self):return self.pos
    def seek(self,offset,whence=0):
        self.pos=offset if whence==0 else self.pos+offset if whence==1 else self.size+offset
        if self.pos<0:raise ValueError('negative position')
        return self.pos
    def read(self,n=-1):
        n=self.size-self.pos if n<0 else min(n,self.size-self.pos)
        if n<=0:return b''
        if not(self.start<=self.pos and self.pos+n<=self.start+len(self.cache)):
            end=min(self.size,self.pos+max(n,4*1024*1024))
            response=self.session.get(self.url,headers={'Range':f'bytes={self.pos}-{end-1}'},timeout=(30,120));response.raise_for_status()
            if response.status_code!=206 or response.headers.get('Content-Range')!=f'bytes {self.pos}-{end-1}/{self.size}':raise ValueError('Server did not honor exact range')
            self.start=self.pos;self.cache=response.content;self.bytes+=len(self.cache)
            if len(self.cache)!=end-self.pos:raise ValueError('Truncated range')
        value=self.cache[self.pos-self.start:self.pos-self.start+n];self.pos+=len(value);return value
def extract(asset,ids,history=False):
    stamp=asset['asset_name'][5:-4];directory=OUT/stamp;directory.mkdir(parents=True,exist_ok=True)
    manifest=directory/'manifest.json'
    if manifest.exists():return {'stamp':stamp,'cached':True}
    local=OUT/asset['asset_name'];whole=False;reader=None
    if history and not local.exists():
        temporary=local.with_suffix('.part');digest=hashlib.sha256()
        with requests.get(asset['source_url'],stream=True,timeout=(30,120)) as response:
            response.raise_for_status()
            with temporary.open('wb') as f:
                for chunk in response.iter_content(4*1024*1024):f.write(chunk);digest.update(chunk)
        if temporary.stat().st_size!=int(asset['size']) or digest.hexdigest()!=asset['archive_sha256']:raise ValueError('Full history archive failed SHA256/size checks')
        temporary.replace(local)
    if local.exists():
        assert local.stat().st_size==int(asset['size']) and hashlib.sha256(local.read_bytes()).hexdigest()==asset['archive_sha256'];whole=True;z=zipfile.ZipFile(local)
    else:reader=RangeFile(asset['source_url'],int(asset['size']));z=zipfile.ZipFile(reader)
    companies={}
    with z.open('person.jsonlines') as f:
        for line in f:
            p=json.loads(line)
            if p['type']==2:companies[p['id']]={k:p.get(k) for k in ['id','name','infobox']}
    credits=[]
    with z.open('subject-persons.jsonlines') as f:
        for line in f:
            p=json.loads(line)
            if p['position']==67 and p['person_id'] in companies and (history or p['subject_id'] in ids):credits.append(p)
    (directory/'companies.json').write_text(json.dumps(companies,ensure_ascii=False))
    (directory/'company_credits.json').write_text(json.dumps(credits,ensure_ascii=False))
    if history:
        with z.open('subject.jsonlines') as f,(directory/'anime.jsonl').open('w') as output:
            for line in f:
                p=json.loads(line)
                if p['type']==2:output.write(json.dumps({k:p.get(k) for k in ['id','name','name_cn','date','score','score_details','platform']},ensure_ascii=False)+'\n')
    members={i.filename:{'CRC32':i.CRC,'uncompressed_size':i.file_size} for i in z.infolist() if i.filename in ['person.jsonlines','subject-persons.jsonlines']+(['subject.jsonlines'] if history else [])}
    z.close()
    proof={'asset':asset,'exported_at':datetime.strptime(stamp,'%Y-%m-%d.%H%M%SZ').replace(tzinfo=timezone.utc).isoformat(),'members':members,'member_CRC_checked_by_zipfile':True,'whole_archive_sha256_verified':whole,'range_bytes':reader.bytes if reader else 0,'position':67,'company_type':2,'target_subjects':sorted(ids),'history':history}
    manifest.write_text(json.dumps(proof,ensure_ascii=False,indent=2));return {'stamp':stamp,'companies':len(companies),'credits':len(credits),'download_MB':round(proof['range_bytes']/1e6,2)}
def run():
    OUT.mkdir(parents=True,exist_ok=True);assets=list(csv.DictReader((ROOT/'benchmarks/source_index/source_manifest.csv').open()));index={a['asset_name'][5:-4]:a for a in assets}
    rows=[json.loads(x) for x in (ROOT/'data/rating_experiments/panel.jsonl').open()];ids={r['subject_id'] for r in rows}
    first=assets[0];print(extract(first,ids,True),flush=True)
    stamps={datetime.fromisoformat(r['input_latest']).strftime('%Y-%m-%d.%H%M%SZ') for r in rows}
    remaining=[index[s] for s in sorted(stamps) if s!=first['asset_name'][5:-4]];failures=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        jobs={pool.submit(extract,a,ids):a['asset_name'] for a in remaining}
        for future in concurrent.futures.as_completed(jobs):
            try:print(future.result(),flush=True)
            except Exception as e:failures.append({'asset':jobs[future],'error':str(e)});print('FAILED',jobs[future],type(e).__name__,flush=True)
    (OUT/'collection_audit.json').write_text(json.dumps({'expected_snapshots':len(stamps|{first['asset_name'][5:-4]}),'failed':failures,'complete':not failures},indent=2))
    if failures:raise RuntimeError('Incomplete snapshots; rerun to resume')
if __name__=='__main__':run()
