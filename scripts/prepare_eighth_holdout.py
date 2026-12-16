"""Freeze a chronological one-eighth holdout, purging unavailable labels."""
import argparse
import copy
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def select_groups(rows, divisor=8):
    groups = {}
    for row in rows:
        groups.setdefault(row['subject_id'], []).append(row)
    if divisor < 3:
        raise ValueError('At least three chronological groups are required')
    for sid, group in groups.items():
        if sorted(r['origin'] for r in group) != [3, 4]:
            raise ValueError(f'{sid}: expected exactly two paired origins')
        if len({r['premiere'] for r in group}) != 1:
            raise ValueError(f'{sid}: inconsistent premiere')
    ordered = sorted(groups, key=lambda sid: (groups[sid][0]['premiere'], sid))
    n = math.ceil(len(ordered) / divisor)
    if len(ordered) < 3 * n:
        raise ValueError('Insufficient works')
    earliest = lambda ids: min(datetime.fromisoformat(r['forecast_cutoff']) for sid in ids for r in groups[sid])
    latest = lambda sid: max(datetime.fromisoformat(r['label_available']) for r in groups[sid])
    test = ordered[-n:]
    test_cutoff = earliest(test)
    pool = [sid for sid in ordered[:-n] if latest(sid) < test_cutoff]
    if len(pool) <= n:
        raise ValueError('Insufficient mature validation/training labels')
    val = pool[-n:]
    val_cutoff = earliest(val)
    train = [sid for sid in pool[:-n] if latest(sid) < val_cutoff]
    if len(train) < 10:
        raise ValueError('Too few training works after label-maturity purge')
    assign = {sid: split for split, ids in [('train', train), ('validation', val), ('test', test)] for sid in ids}
    reasons = {sid: ('label_not_available_before_test' if latest(sid) >= test_cutoff else 'label_not_available_before_validation') for sid in ordered if sid not in assign}
    return assign, reasons, {'source_works': len(ordered), 'divisor': divisor,
        'heldout_works': n, 'actual_holdout_fraction': n / len(ordered),
        'works_per_split': {s: sum(v == s for v in assign.values()) for s in ['train', 'validation', 'test']},
        'excluded_works': len(reasons), 'test_first_forecast': test_cutoff.isoformat(),
        'validation_first_forecast': val_cutoff.isoformat(),
        'selection': 'last ceil(N/8) works ordered by premiere and subject_id; validation is last equally-sized mature group; purge training labels not available before validation',
        'test_premiere_range': [groups[test[0]][0]['premiere'], groups[test[-1]][0]['premiere']]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--source-root', type=Path, required=True)
    ap.add_argument('--output-root', type=Path, required=True)
    ap.add_argument('--config', type=Path, required=True)
    args = ap.parse_args()
    source = args.source_root / 'data/rating_experiments'
    paths = [source / 'panel.jsonl', source / 'audit.json', args.source_root / 'configs/experiment.json']
    frozen = {str(p): sha256(p) for p in paths}
    rows = [json.loads(line) for line in paths[0].open()]
    old = json.loads(paths[1].read_text())
    assert old['dataset_sha256'] == sha256(paths[0])
    assign, reasons, protocol = select_groups(rows)
    selected = []
    for row in rows:
        sid = row['subject_id']
        if sid in assign:
            r = copy.deepcopy(row)
            r['source_split'] = r['split']
            r['split'] = assign[sid]
            selected.append(r)
    # Reuse the already-audited transition pairs only for an EXACTLY equal cohort.
    old_train = {r['subject_id'] for r in rows if r['split'] == 'train'}
    train_ids = {sid for sid, s in assign.items() if s == 'train'}
    if train_ids != old_train:
        raise ValueError('Training cohort changed: reconstruct AR(1) pairs before running')
    for earlier, later in [('train', 'validation'), ('validation', 'test')]:
        a = [r for r in selected if r['split'] == earlier]
        b = [r for r in selected if r['split'] == later]
        assert max(datetime.fromisoformat(r['label_available']) for r in a) < min(datetime.fromisoformat(r['forecast_cutoff']) for r in b)
    for r in selected:
        assert datetime.fromisoformat(r['input_latest']) <= datetime.fromisoformat(r['forecast_cutoff'])
    dest = args.output_root / 'data'
    dest.mkdir(parents=True, exist_ok=True)
    if (dest / 'protocol.json').exists():
        raise FileExistsError('Frozen protocol already exists; use a separate output directory')
    panel = dest / 'panel.jsonl'
    panel.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in selected), encoding='utf-8')
    cfg = json.loads(args.config.read_text())
    protocol.update({'source_hashes': frozen, 'source_dataset_sha256': old['dataset_sha256'],
        'dataset_sha256': sha256(panel), 'config_sha256': sha256(args.config),
        'config': cfg, 'prediction_origins': len(selected),
        'prior_test_overlap': len({sid for sid, s in assign.items() if s == 'test'} & {r['subject_id'] for r in rows if r['split'] == 'test'}),
        'interpretation': 'exploratory chronological holdout sensitivity test; all works have appeared in prior experiments; not untouched confirmation and not eight-fold CV'})
    audit = {'task': 'rating_forecast', 'target': 'platform_score_at_week12',
        'dataset_sha256': sha256(panel), 'training_rating_pairs': old['training_rating_pairs'],
        'works_per_split': protocol['works_per_split'], 'prediction_origins': len(selected)}
    (dest / 'audit.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding='utf-8')
    (dest / 'protocol.json').write_text(json.dumps(protocol, ensure_ascii=False, indent=2), encoding='utf-8')
    unique = {r['subject_id']: r for r in rows}
    import csv
    with (dest / 'cohort.csv').open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['subject_id', 'premiere', 'source_split', 'split', 'reason'])
        writer.writeheader()
        for sid in sorted(unique, key=lambda k: (unique[k]['premiere'], k)):
            r = unique[sid]
            writer.writerow({'subject_id': sid, 'premiere': r['premiere'], 'source_split': r['split'], 'split': assign.get(sid, 'excluded'), 'reason': reasons.get(sid, '')})
    assert all(sha256(p) == v for p, v in frozen.items())
    print(json.dumps(protocol, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    main()
