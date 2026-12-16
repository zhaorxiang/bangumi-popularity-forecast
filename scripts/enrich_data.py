#!/usr/bin/env python3
"""Resumable enrichment. Raw data and public comment texts remain in WSL."""
import argparse,csv,hashlib,json,re,time,zipfile
from pathlib import Path
from datetime import datetime,timezone
import requests
from bs4 import BeautifulSoup

ROOT=Path(__file__).resolve().parents[1]
CFG=json.loads((ROOT/'configs/enrichment.json').read_text())
OUT=ROOT/'data/enrichment'
SESSION=requests.Session()
SESSION.headers['User-Agent']='zhaorxiang/bangumi-rating-forecast/0.1 (academic research; github.com/zhaorxiang/bangumi-rating-forecast)'
def now():return datetime.now(timezone.utc).isoformat()
def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.part')
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');temp.replace(path)
def fetch(url):
    time.sleep(CFG['request_interval_seconds'])
    r=SESSION.get(url,timeout=(20,60));r.raise_for_status();return r

def inventory():
    path=Path(CFG['source_root'])/'history_2026_06_12/data/subject_history.csv'
    if not path.exists():path=ROOT/'benchmarks/source_index/candidate_index.csv'
    latest={}
    with path.open(encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            if r['subject_id'] not in latest or r.get('snapshot_at_utc','')>latest[r['subject_id']].get('snapshot_at_utc',''):latest[r['subject_id']]=r
    subjects=sorted([r for r in latest.values() if CFG['candidate_start']<=r.get('air_date','')<=CFG['candidate_end']],key=lambda r:(r['air_date'],int(r['subject_id'])))
    save(OUT/'candidates.json',{'created_at':now(),'eligibility':'date-only reconnaissance; week coverage NOT validated','subjects':subjects})
    cache=OUT/'archive_inventory.json';stored={}
    if cache.exists():
        stored=json.loads(cache.read_text());release={'html_url':stored['url']}
        available=stored['assets'];retrieved_at=stored['retrieved_at']
    elif (ROOT/'benchmarks/source_index/source_manifest.csv').exists():
        with (ROOT/'benchmarks/source_index/source_manifest.csv').open(encoding='utf-8',newline='') as f:manifest=list(csv.DictReader(f))
        release={'html_url':'https://github.com/bangumi/Archive/releases/tag/archive'}
        available=[{'name':r['asset_name'],'size':int(r['size']),'browser_download_url':r['source_url'],'digest':'sha256:'+r['archive_sha256']} for r in manifest]
        retrieved_at=now()
    else:
        release=fetch('https://api.github.com/repos/bangumi/Archive/releases/tags/archive').json()
        available=release['assets'];retrieved_at=now()
    all_assets=sorted([a for a in available if a['name'].endswith('.zip')],key=lambda a:a['name'])
    full_dates={a['name'][5:15] for a in all_assets if a['size']>100_000_000}
    excluded=[a for a in all_assets if a['size']<=100_000_000 and a['name'][5:15] in full_dates]
    assets=[a for a in all_assets if a not in excluded]
    prior_excluded=stored.get('excluded_duplicate_partial_assets',[]) if cache.exists() else []
    save(cache,{'retrieved_at':retrieved_at,'url':release['html_url'],'assets':assets,
        'excluded_duplicate_partial_assets':prior_excluded+[{'name':a['name'],'size':a['size'],'url':a['browser_download_url'],'reason':'Small same-date artifact; complete full-size export retained. ZIP central-directory failures verified for both partials.'} for a in excluded]})
    print(json.dumps({'candidates':len(subjects),'archives':len(assets),'download_GB':round(sum(a['size'] for a in assets)/1e9,2)}),flush=True)

def metadata(sid):
    dest=OUT/'metadata'/f'{sid}.json'
    if dest.exists():return
    base=f'https://api.bgm.tv/v0/subjects/{sid}'
    subject=fetch(base).json();relations=fetch(base+'/subjects').json();eps=[];offset=0
    while True:
        p=fetch(f'https://api.bgm.tv/v0/episodes?subject_id={sid}&type=0&limit=100&offset={offset}').json()
        batch=p.get('data',[]);eps.extend(batch);offset+=len(batch)
        if not batch or offset>=p.get('total',0):break
    save(dest,{'subject_id':sid,'retrieved_at':now(),'historical_feature_eligible':False,
        'subject':subject,'relations':relations,'episodes':eps,
        'source_links_unverified':[r for r in relations if r.get('relation') in ('原作','原案')],
        'prequels':[r for r in relations if r.get('relation')=='前传'],
        'note':'Current reference only; historical features need corresponding archived versions and verified source IDs.'})
    print('METADATA',sid,flush=True)

def rank_reviews(rows,k=5):
    rows=[r for r in rows if r.get('text','').strip() and r.get('reply_count') is not None]
    ordered=sorted(rows,key=lambda r:(r['reply_count'],r.get('published_at') or '',r['comment_id']),reverse=True)
    chosen=[];seen_text=set();seen_author=set()
    for r in ordered:
        key=re.sub(r'\s+','',r['text'])
        if key in seen_text or (r.get('author_id') and r['author_id'] in seen_author):continue
        chosen.append(r);seen_text.add(key)
        if r.get('author_id'):seen_author.add(r['author_id'])
        if len(chosen)==k:break
    return chosen

def historical_eligible(row,cutoff):
    """Fail closed: publication date alone never proves historical text/engagement."""
    def dt(v):return datetime.fromisoformat(v.replace('Z','+00:00'))
    if not row.get('observed_at') or not row.get('published_at') or not row.get('text_version_verified'):return False
    if row.get('ranking_uses_engagement') and not row.get('engagement_observed_at'):return False
    times=[row['observed_at'],row['published_at']]
    times += [row[k] for k in ('updated_at','text_observed_at','engagement_observed_at') if row.get(k)]
    return all(dt(t)<=dt(cutoff) for t in times)

def comments(sid,max_pages=None):
    dest=OUT/'comments'/f'{sid}.json'
    if dest.exists() and json.loads(dest.read_text()).get('collector_version')==2:return
    rows=[];page=1;observed=now();complete=True;seen=set()
    url=f'https://bgm.tv/subject/{sid}/reviews'
    while True:
        r=fetch(url);r.encoding='utf-8';soup=BeautifulSoup(r.text,'html.parser')
        entries=soup.select('#entry_list .item');fresh=0
        if not entries:
            if not soup.select_one('#entry_list'):raise ValueError('Unexpected review page; not interpreted as empty')
            break
        for item in entries:
            a=item.select_one('h2.title a[href]')
            if not a:continue
            cid=a['href'].split('/')[-1]
            if cid in seen:continue
            seen.add(cid);fresh+=1
            timing=item.select_one('.tools .time');timing=timing.get_text(' ',strip=True) if timing else ''
            reply=re.search(r'(\d+)\s*回复',timing)
            stamp=re.search(r'(\d{4})-(\d{1,2})-(\d{1,2})\s+(\d{1,2}):(\d{2})',timing)
            published=None
            if stamp:
                y,m,d,h,minute=map(int,stamp.groups());published=f'{y:04d}-{m:02d}-{d:02d}T{h:02d}:{minute:02d}:00+08:00'
            excerpt=item.select_one('.content')
            rows.append({'subject_id':sid,'comment_id':'blog:'+cid,'url':'https://bgm.tv'+a['href'],
                'published_at':published,'observed_at':observed,'engagement_observed_at':observed,
                'reply_count':int(reply[1]) if reply else None,'like_count':None,
                'author_id':item.get('data-item-user'),'ranking_uses_engagement':True,
                'text_version_verified':False,'text':excerpt.get_text(' ',strip=True) if excerpt else ''})
        if fresh==0:raise ValueError('Pagination repeated; completeness cannot be established')
        pager=soup.select('#multipage a.p, .page_inner a.p')
        next_links=[a.get('href','') for a in pager if re.search(r'(?:/reviews/'+str(page+1)+r'\.html|[?&]page='+str(page+1)+r'(?:&|$))',a.get('href',''))]
        if not next_links:break
        if max_pages and page>=max_pages:complete=False;break
        url='https://bgm.tv'+next_links[0] if next_links[0].startswith('/') else next_links[0]
        if not url.startswith('https://bgm.tv/subject/'):raise ValueError('Unexpected pagination URL')
        page+=1
    selected=rank_reviews(rows,CFG['top_k'])
    short_sampled=False
    if len(selected)<CFG['top_k']:
        short_sampled=True
        # API supplies no likes/replies; explicitly sampled fallback, not an engagement rank.
        pool=fetch(f'https://next.bgm.tv/p1/subjects/{sid}/comments?limit=100&offset=0').json().get('data',[])
        used_text={re.sub(r'\s+','',r['text']) for r in selected}
        used_authors={str(r.get('author_id')) for r in selected if r.get('author_id')}
        for row in sorted(pool,key=lambda x:(x.get('updatedAt',0),x.get('id',0)),reverse=True):
            text=row.get('comment','').strip();author=str(row.get('user',{}).get('id',''))
            key=re.sub(r'\s+','',text)
            if len(key)<15 or key in used_text or author in used_authors:continue
            updated=datetime.fromtimestamp(row['updatedAt'],timezone.utc).isoformat()
            selected.append({'subject_id':sid,'comment_id':'short:'+str(row['id']),
                'url':f'https://bgm.tv/subject/{sid}/comments','text':text,
                'published_at':None,'updated_at':updated,'observed_at':now(),
                'engagement_observed_at':None,'like_count':None,'reply_count':None,
                'author_id':author,'ranking_uses_engagement':False,'text_version_verified':False,
                'selection_note':'fallback from first 100 API short comments, ordered by update time; not global engagement top'})
            used_text.add(key);used_authors.add(author)
            if len(selected)==CFG['top_k']:break
    for row in selected:
        if row['comment_id'].startswith('blog:'):
            r=fetch(row['url']);r.encoding='utf-8'
            body=BeautifulSoup(r.text,'html.parser').select_one('#entry_content')
            if body is None:raise ValueError('Full review body missing')
            row['text']=body.get_text('\n',strip=True)
        row['text_sha256']=hashlib.sha256(row['text'].encode()).hexdigest()
        row['text_observed_at']=now()
    save(dest,{'collector_version':2,'subject_id':sid,'retrieved_at':now(),'ranking':CFG['review_ranking'],
        'candidate_count':len(rows),'scan_complete':complete,'long_review_pages':page,'short_fallback_sampled':short_sampled,'selected_count':len(selected),
        'historical_feature_eligible':False,'selected':selected,
        'note':'Current retrospective examples. No historical training without verified text and engagement snapshots.',
        'candidate_index':[{k:v for k,v in r.items() if k!='text'} for r in rows]})
    print(f'COMMENTS {sid}: {len(selected)}/5; scanned={len(rows)}; complete={complete}',flush=True)

def snapshots(limit=None,assets_override=None):
    assets=assets_override if assets_override is not None else json.loads((OUT/'archive_inventory.json').read_text())['assets']
    ids={int(r['subject_id']) for r in json.loads((OUT/'candidates.json').read_text())['subjects']}
    books=set()
    for p in (OUT/'metadata').glob('*.json'):
        for r in json.loads(p.read_text()).get('source_links_unverified',[]):books.add(int(r['id']))
    for asset in assets[:limit]:
        stamp=asset['name'][5:-4];dest=OUT/'weekly'/stamp;manifest=dest/'manifest.json'
        if manifest.exists():continue
        dest.mkdir(parents=True,exist_ok=True);archive=dest/'download.zip';digest=hashlib.sha256()
        if not archive.exists():
            time.sleep(CFG['request_interval_seconds'])
            with SESSION.get(asset['browser_download_url'],stream=True,timeout=(20,90)) as resp:
                resp.raise_for_status()
                with archive.with_suffix('.part').open('wb') as out:
                    for chunk in resp.iter_content(2**20):out.write(chunk)
            archive.with_suffix('.part').replace(archive)
        with archive.open('rb') as f:
            for chunk in iter(lambda:f.read(2**20),b''):digest.update(chunk)
        assert archive.stat().st_size==asset['size'],'Archive size mismatch'
        if asset.get('digest'):assert asset['digest']=='sha256:'+digest.hexdigest(),'Archive digest mismatch'
        counts={}
        with zipfile.ZipFile(archive) as z:
            for member in z.namelist():
                name=Path(member).name.lower()
                kind='subjects' if name in ('subject.jsonlines','subjects.jsonlines') else 'episodes' if name in ('episode.jsonlines','episodes.jsonlines') else 'relations' if name in ('subject-relations.jsonlines','subject_relation.jsonlines','subject-relation.jsonlines') else None
                if not kind:continue
                count=0
                with z.open(member) as inp,(dest/(kind+'.jsonl')).open('wb') as out:
                    for line in inp:
                        if not line.strip():continue
                        # Cheap rejection of unrelated top-level IDs; unknown layouts fall back
                        # to the full JSON parser. Escaped keys inside descriptions cannot match.
                        key=re.match(rb'\s*\{\s*"id"\s*:\s*(\d+)',line) if kind=='subjects' else re.search(rb'(?<!\\)"subject_id"\s*:\s*(\d+)',line)
                        wanted=ids|books if kind=='subjects' else ids
                        if key and int(key[1]) not in wanted:continue
                        row=json.loads(line)
                        keep=row.get('id') in ids|books if kind=='subjects' else row.get('subject_id') in ids
                        if keep:out.write(line);count+=1
                counts[kind]=count
        if not counts.get('subjects'):raise ValueError('Unknown archive format or empty extraction')
        save(manifest,{'snapshot_at':stamp,'asset_created_at':asset.get('created_at'),'asset_updated_at':asset.get('updated_at'),
            'retrieved_at':now(),'url':asset['browser_download_url'],'archive_sha256':digest.hexdigest(),
            'rows':counts,'source_book_ids':sorted(books),'note':'Asset timestamps do not independently prove original historical availability.'})
        if archive.resolve().parent==dest.resolve():archive.unlink()
        print('SNAPSHOT',stamp,counts,flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('task',choices=['inventory','metadata','comments','snapshots'])
    p.add_argument('--limit',type=int);p.add_argument('--subject-id',type=int);p.add_argument('--max-pages',type=int)
    a=p.parse_args();OUT.mkdir(parents=True,exist_ok=True)
    if a.task=='inventory':inventory();return
    if a.task=='snapshots':snapshots(a.limit);return
    ids=[a.subject_id] if a.subject_id else [int(r['subject_id']) for r in json.loads((OUT/'candidates.json').read_text())['subjects']][:a.limit]
    for sid in ids:
        try:metadata(sid) if a.task=='metadata' else comments(sid,a.max_pages)
        except Exception as e:
            print('FAILED',sid,type(e).__name__,str(e),flush=True)
            with (OUT/'errors.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'task':a.task,'subject_id':sid,'at':now(),'error':str(e)},ensure_ascii=False)+'\n')
if __name__=='__main__':main()
