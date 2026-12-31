"""Small probe only: serial raw-source replay, exact evidence comparison, audit."""
import argparse,hashlib,importlib.metadata,json,os,platform,subprocess,sys,time
from pathlib import Path
sys.dont_write_bytecode=True
from paths import external_paths
from verify import compare_evidence
HERE=Path(__file__).resolve().parent

def main():
    p=argparse.ArgumentParser();p.add_argument('--cache',required=True);p.add_argument('--out',required=True);p.add_argument('--root',default=str(HERE.parents[1]));a=p.parse_args()
    out,cache=external_paths(a.root,a.out,a.cache)
    out.mkdir(parents=True,exist_ok=True)
    env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1');runs=[]
    def run(script,*args):
        start=time.monotonic()
        result=subprocess.run([sys.executable,str(HERE/script),*map(str,args)],env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        (out/(script+'.log')).write_text(result.stdout)
        runs.append(dict(script=script,exit_code=result.returncode,seconds=round(time.monotonic()-start,3)))
        if result.returncode:raise RuntimeError(result.stdout)
    run('probe.py','--cache',cache,'--out',out/'evidence','--root',a.root)
    source_changes={}
    for file in ['points.json','sources.json','meili-points.json']:
        actual=json.loads((out/'evidence'/file).read_text());expected=json.loads((HERE/'evidence'/file).read_text())
        if file=='points.json':source_changes=compare_evidence(actual,expected)
        else:assert actual==expected,file
    run('verify.py','--cache',a.cache,'--evidence',out/'evidence','--out',out/'audit.json','--root',a.root)
    verification=dict(passed=True,exact_evidence_replay=True,source_changes=source_changes,all_subprocesses_finished=True,runs=runs,
        python=sys.version,platform=platform.platform(),packages={n:importlib.metadata.version(n) for n in ['numpy','rasterio','pyproj']},
        audit=json.loads((out/'audit.json').read_text()),
        code_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted([*HERE.glob('*.py'),*HERE.glob('*.mjs')])})
    (out/'verification.json').write_text(json.dumps(verification,indent=2)+'\n');print(json.dumps(verification,indent=2))

if __name__=='__main__':main()
