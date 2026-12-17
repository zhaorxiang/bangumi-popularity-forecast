"""Prepare a frozen all-cohort pool and purged temporal experiments."""
import argparse
import copy
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def temporal_split(rows, start, end, val_n):
    groups = {}
    for r in rows:
        groups.setdefault(r['subject_id'], []).append(r)
    ordered = sorted(groups, key=lambda sid: (groups[sid][0]['premiere'], sid))
    test = [sid for sid in ordered if start <= groups[sid][0]['premiere'] <= end]
    if not test:
        raise ValueError('Empty temporal test cohort')
    cutoff = min(datetime.fromisoformat(r['forecast_cutoff']) for sid in test for r in groups[sid])
    matured = lambda sid, t: max(datetime.fromisoformat(r['label_available']) for r in groups[sid]) < t
    pool = [sid for sid in ordered if groups[sid][0]['premiere'] < start and matured(sid, cutoff)]
    if len(pool) <= val_n:
        raise ValueError('Not enough earlier matured validation works')
    val = pool[-val_n:]
    vc = min(datetime.fromisoformat(r['forecast_cutoff']) for sid in val for r in groups[sid])
    train = [sid for sid in pool[:-val_n] if matured(sid, vc)]
    if len(train) < 30:
        raise ValueError('Insufficient matured training works')
    assignment = {sid:s for s,ids in [('train',train),('validation',val),('test',test)] for sid in ids}
    result = []
    for row in rows:
        if row['subject_id'] in assignment:
            r = copy.deepcopy(row)
            r['split'] = assignment[row['subject_id']]
            result.append(r)
    check_split(result)
    return result


def check_split(rows):
    ids = {s:{r['subject_id'] for r in rows if r['split']==s} for s in ['train','validation','test']}
    assert not (ids['train'] & ids['validation'] or ids['train'] & ids['test'] or ids['validation'] & ids['test'])
    for split in ids:
        a = [r for r in rows if r['split']==split]
        assert len(a)==2*len(ids[split])
        assert {r['subject_id'] for r in a if r['origin']==3}=={r['subject_id'] for r in a if r['origin']==4}
    for early,late in [('train','validation'),('validation','test')]:
        assert max(datetime.fromisoformat(r['label_available']) for r in rows if r['split']==early) < min(datetime.fromisoformat(r['forecast_cutoff']) for r in rows if r['split']==late)
    for r in rows:
        assert datetime.fromisoformat(r['input_latest']) <= datetime.fromisoformat(r['forecast_cutoff'])
    return {s:len(v) for s,v in ids.items()}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source-root',type=Path,required=True)
    p.add_argument('--prior-experiment',type=Path,required=True)
    p.add_argument('--output-root',type=Path,required=True)
    p.add_argument('--config',type=Path,required=True)
    a=p.parse_args()
    out=a.output_root
    if (out/'protocol.json').exists():
        raise FileExistsError('Study already frozen; use a new output root')
    cfg=json.loads(a.config.read_text())
    branch=Path(__file__).resolve().parents[1]
    module_path=branch/'scripts/build_experiment_data.py'
    spec=importlib.util.spec_from_file_location('rating_pool_builder',module_path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    module.ROOT=a.source_root
    module.OUT=out/'pool'
    module.CFG=dict(module.CFG,train_premiere=['2025-06-04','2026-09-16'],
                    validation_premiere=['2100-01-01','2100-01-02'],test_premiere=['2101-01-01','2101-01-02'])
    module.build()
    pool=[json.loads(line) for line in (out/'pool/panel.jsonl').open()]
    for r in pool:r['split']='pool'
    (out/'pool/panel.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in pool),encoding='utf-8')
    audit=json.loads((out/'pool/audit.json').read_text())
    audit.pop('training_rating_pairs',None)
    audit['dataset_sha256']=sha(out/'pool/panel.jsonl')
    audit['usage']='pool only; never fit directly; use frozen per-fold split panels'
    (out/'pool/audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
    primary=[json.loads(line) for line in (a.prior_experiment/'data/panel.jsonl').open()]
    panels={'primary48':primary}
    for fold in cfg['temporal_tests']:
        panels[fold['name']]=temporal_split(pool,fold['premiere_start'],fold['premiere_end'],cfg['validation_works'])
    folds={}
    for name,rows in panels.items():
        path=out/'folds'/name
        path.mkdir(parents=True,exist_ok=True)
        panel=path/'panel.jsonl'
        panel.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
        counts=check_split(rows)
        folds[name]={'counts':counts,'panel_sha256':sha(panel)}
        print(name,counts,flush=True)
    source_files=[a.prior_experiment/'data/panel.jsonl',a.prior_experiment/'data/protocol.json',a.source_root/'data/rating_experiments/panel.jsonl',a.source_root/'configs/experiment.json']
    protocol={'created_at_utc':datetime.now(timezone.utc).isoformat(),'config':cfg,'config_sha256':sha(a.config),
        'pool_works':len({r['subject_id'] for r in pool}),'folds':folds,
        'source_hashes':{str(f):sha(f) for f in source_files},
        'code_hashes':{str(f.relative_to(branch)):sha(f) for f in [module_path,branch/'scripts/prepare_improvement_study.py',branch/'scripts/improvement_models.py',branch/'scripts/run_improvement_study.py']},
        'selection_policy':'Fit candidates using only train and validation, save selection.json before evaluating any test predictions; report every prespecified capacity.'}
    (out/'protocol.json').write_text(json.dumps(protocol,ensure_ascii=False,indent=2),encoding='utf-8')
    snapshot=out/'source'
    for rel in protocol['code_hashes']:
        target=snapshot/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(branch/rel,target)
    (snapshot/'configs').mkdir(exist_ok=True)
    shutil.copy2(a.config,snapshot/'configs/improvement_study.json')
    print('FROZEN',out/'protocol.json',flush=True)


if __name__=='__main__':main()
