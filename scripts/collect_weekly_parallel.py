"""Prioritise historical weekly snapshots for experiments; resumable, four workers."""
import argparse,json,time
from concurrent.futures import ProcessPoolExecutor,as_completed
import enrich_data as e
def collect(asset):
    import requests
    e.SESSION=requests.Session()
    e.SESSION.headers['User-Agent']='zhaorxiang/bangumi-popularity-forecast/0.1 academic research'
    for attempt in range(3):
        try:e.snapshots(assets_override=[asset]);return {'asset':asset['name'],'ok':True}
        except Exception as exc:
            error=repr(exc)
            time.sleep(2**attempt)
    return {'asset':asset['name'],'ok':False,'error':error}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--workers',type=int,default=4);p.add_argument('--limit',type=int)
    a=p.parse_args()
    assets=json.loads((e.OUT/'archive_inventory.json').read_text())['assets'][:a.limit]
    results=[]
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        for future in as_completed([pool.submit(collect,x) for x in assets]):
            result=future.result();results.append(result);print(json.dumps(result),flush=True)
            e.save(e.OUT/'weekly_collection_status.json',{'requested':len(assets),'finished':len(results),'results':results})
