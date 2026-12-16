"""Record core code hashes before fitting the isolated experiment."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--worktree', type=Path, required=True)
    p.add_argument('--experiment-root', type=Path, required=True)
    a = p.parse_args()
    dest = a.experiment_root/'run_manifest.json'
    if dest.exists():
        raise FileExistsError('Do not overwrite frozen run metadata')
    names = ['scripts/run_experiments.py','scripts/rating_models.py',
             'scripts/prepare_eighth_holdout.py','configs/eighth_holdout.json']
    files = {}
    for name in names:
        sha = hashlib.sha256((a.worktree/name).read_bytes()).hexdigest()
        assert sha == hashlib.sha256((a.experiment_root/'source'/name).read_bytes()).hexdigest()
        files[name] = sha
    manifest = {'base_commit':'9af8761','branch':'experiment/rating-eighth-temporal-holdout',
                'started_at_utc':datetime.now(timezone.utc).isoformat(),'files':files}
    dest.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Frozen core code hashes before model fitting.')
