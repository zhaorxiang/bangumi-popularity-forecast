"""Run full collection with persistent progress, bounded retries and visible failures."""
import json,subprocess,sys,time
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'data/enrichment'
OUT.mkdir(parents=True,exist_ok=True)
state={'started_at':datetime.now(timezone.utc).isoformat(),'pid':__import__('os').getpid(),'status':'running','phases':[]}
def persist():
    (OUT/'collection_status.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
with (OUT/'collection.log').open('a',encoding='utf-8',buffering=1) as log:
    for task in ('inventory','metadata','comments','snapshots','features'):
        state['phase']=task;persist()
        cmd=[sys.executable,str(ROOT/'scripts'/('build_snapshot_features.py' if task=='features' else 'enrich_data.py'))]
        if task!='features':cmd.append(task)
        code=1
        for attempt in range(3):
            code=subprocess.run(cmd,cwd=ROOT,stdout=log,stderr=log).returncode
            if code==0:break
            time.sleep(5)
        state['phases'].append({'task':task,'returncode':code});persist()
        if code:
            state['status']='failed';persist();raise SystemExit(code)
    expected=len(json.loads((OUT/'candidates.json').read_text())['subjects'])
    archives=len(json.loads((OUT/'archive_inventory.json').read_text())['assets'])
    observed={'metadata':len(list((OUT/'metadata').glob('*.json'))),'comments':len(list((OUT/'comments').glob('*.json'))),'weekly':len(list((OUT/'weekly').glob('*/manifest.json')))}
    state.update(status='collected_pending_validation' if observed['metadata']>=expected and observed['comments']>=expected and observed['weekly']==archives else 'incomplete',
        expected_subjects=expected,expected_archives=archives,observed=observed,
        note='Sentiment batch and feature eligibility audit are separate stages; historical comments remain excluded.')
    persist()
