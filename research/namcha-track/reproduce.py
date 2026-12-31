"""Remote serial rebuild and comparison to the retained product identity."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

if not __debug__:
    raise RuntimeError('Reproduction requires assertions: remove -O/-OO and PYTHONOPTIMIZE')

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]


def prepare_paths(cache,out):
    cache=cache.resolve();out=out.resolve()
    for path in [cache,out]:
        if path.is_relative_to(ROOT) or ROOT.is_relative_to(path):
            raise ValueError('External task-owned cache/output required: '+str(path))
    if cache.is_relative_to(out) or out.is_relative_to(cache):
        raise ValueError('Cache and output must be separate, non-overlapping directories')
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError('Rebuild output must be empty and task-owned; choose a fresh directory: '+str(out))
    cache.mkdir(parents=True,exist_ok=True)
    out.mkdir(parents=True,exist_ok=True)
    return cache,out


def run():
    p=argparse.ArgumentParser();p.add_argument('--cache',required=True,type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args()
    a.cache,a.out=prepare_paths(a.cache,a.out)
    env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1',MPLCONFIGDIR=str(a.out/'mpl-cache'))
    records=[]
    for name,args in [('build.py',['--cache',str(a.cache),'--out',str(a.out)]),
                      ('sensitivity.py',['--cache',str(a.cache),'--out',str(a.out/'sensitivity.json')]),
                      ('figures.py',['--data',str(a.out),'--out',str(a.out/'figures')]),
                      ('export.py',['--data',str(a.out),'--out',str(a.out/'tables')]),
                      ('verify.py',['--data',str(a.out),'--write',str(a.out/'offline.json')])]:
        start=time.monotonic()
        with (a.out/(name+'.log')).open('w') as f:
            result=subprocess.run([sys.executable,str(HERE/name),*args],env=env,stdout=f,stderr=subprocess.STDOUT,timeout=600)
        records.append(dict(script=name,seconds=time.monotonic()-start,exit_code=result.returncode))
        if result.returncode:raise RuntimeError('Failed: '+str(a.out/(name+'.log')))
    # A poisoned same-name cache must fail before it can silently sign a new lock.
    with tempfile.TemporaryDirectory(prefix='negative-owned-',dir=a.out) as temporary:
        owned=Path(temporary);cache=owned/'raw';cache.mkdir()
        first=json.loads((HERE/'inputs.json').read_text())['sources'][0]
        (cache/first['url'].split('/')[-1]).write_bytes(b'poisoned DEM')
        result=subprocess.run([sys.executable,str(HERE/'build.py'),'--cache',str(cache),'--out',str(owned/'out')],env=env,capture_output=True,text=True,timeout=20)
        if result.returncode == 0 or 'Locked source mismatch' not in result.stderr:
            raise RuntimeError('Poisoned cache was not rejected as expected: '+result.stderr)
        (a.out/'negative-cache.log').write_text(result.stderr)
    (a.out/'replay.json').write_text(json.dumps(dict(passed=True,runs=records,poisoned_cache_rejected=True,all_subprocesses_finished=True),indent=2)+'\n')
    print('Rebuild, strict product comparison, offline replay and poisoned-cache rejection passed.')


if __name__=='__main__':run()
