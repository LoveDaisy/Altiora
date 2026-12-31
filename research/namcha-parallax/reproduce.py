"""Fresh/hash-locked inputs, sequential single-thread probes and evidence comparison.
python reproduce.py --cache /exclusive/raw --out /exclusive/rebuilt
"""
import argparse,hashlib,json,os,platform,tempfile,subprocess,sys,time,urllib.request
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]

def main():
    p=argparse.ArgumentParser();p.add_argument('--cache',required=True);p.add_argument('--out',required=True);a=p.parse_args();cache=Path(a.cache).resolve();out=Path(a.out).resolve()
    for d in [cache,out]:
        if d.is_relative_to(ROOT):raise ValueError('cache/output must be external to checkout')
        d.mkdir(parents=True,exist_ok=True)
    lock=json.loads((HERE/'inputs.json').read_text());sources=[*lock['sources'],*lock['masks'].values()]
    for x in sources:
        dest=cache/x['url'].split('/')[-1]
        if not dest.exists():
            part=dest.with_suffix('.part');start=time.monotonic()
            with urllib.request.urlopen(x['url'],timeout=20) as src,part.open('wb') as f:
                while chunk:=src.read(65536):
                    if time.monotonic()-start>120:raise TimeoutError(x['url'])
                    f.write(chunk)
            part.rename(dest)
        if hashlib.sha256(dest.read_bytes()).hexdigest()!=x['sha256']:raise ValueError('Cannot reproduce locked source: '+str(dest))
    env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1',MPLCONFIGDIR=str(out/'mpl-cache'))
    records=[]
    for script,args in [('probe.py',['--cache',str(cache),'--out',str(out)]),('independent.py',['--cache',str(cache),'--out',str(out)]),('figures.py',['--out',str(out)]),('export.py',['--out',str(out)]),('verify.py',['--out',str(out),'--replay']),('test_endpoint.py',[])]:
        start=time.monotonic()
        with (out/(script+'.log')).open('w') as log:r=subprocess.run([sys.executable,str(HERE/script),*args],stdout=log,stderr=subprocess.STDOUT,env=env,timeout=120)
        records.append(dict(script=script,seconds=time.monotonic()-start,exit_code=r.returncode))
        if r.returncode:raise RuntimeError(f'{script} failed, see {out/(script+".log")}')
    # Negative control: reject poisoned same-name cache before any geometric work.
    with tempfile.TemporaryDirectory(prefix='negative-owned-',dir=out) as owned:
        bad=Path(owned)/'cache';bad.mkdir();(bad/sources[0]['url'].split('/')[-1]).write_bytes(b'wrong source')
        reject=subprocess.run([sys.executable,str(HERE/'probe.py'),'--cache',str(bad),'--out',str(Path(owned)/'output')],env=env,text=True,capture_output=True,timeout=20)
        (out/'negative-control.log').write_text(reject.stderr)
        assert reject.returncode!=0 and 'Cannot reproduce locked source' in reject.stderr
    report=dict(passed=True,all_subprocesses_finished=True,negative_cache_rejected=True,runs=records,python=sys.version,platform=platform.platform(),input_bytes=sum(x['bytes'] for x in sources),code_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [*sorted(HERE.glob('*.py')),HERE/'inputs.json',HERE/'endpoint-regression.json',ROOT/'research/namcha/terrain.py',ROOT/'research/namcha/independent.py']})
    import numpy,rasterio,pyproj,matplotlib
    report['packages']={x.__name__:x.__version__ for x in [numpy,rasterio,pyproj,matplotlib]}
    (out/'verification.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
