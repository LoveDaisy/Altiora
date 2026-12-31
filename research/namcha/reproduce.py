"""Rebuild in an external task-owned output directory; compare semantic results."""
import argparse,csv,hashlib,json,os,platform,subprocess,sys,time
from pathlib import Path

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]


def equivalent(actual,expected,path=''):
    if isinstance(expected,dict):
        assert actual.keys()==expected.keys(),path+' keys'
        for k in expected:equivalent(actual[k],expected[k],path+'/'+k)
    elif isinstance(expected,list):
        assert len(actual)==len(expected),path+' length'
        for i,(a,e) in enumerate(zip(actual,expected)):equivalent(a,e,path+'/'+str(i))
    elif isinstance(expected,(int,float)) and not isinstance(expected,bool):
        assert abs(actual-expected)<=max(1e-5,abs(expected)*1e-9),(path,actual,expected)
    else:assert actual==expected,(path,actual,expected)


def main():
    p=argparse.ArgumentParser();p.add_argument('--cache',required=True);p.add_argument('--out',required=True)
    p.add_argument('--reference',default=str(HERE));a=p.parse_args()
    cache=Path(a.cache).resolve();out=Path(a.out).resolve();ref=Path(a.reference).resolve()
    if cache.is_relative_to(REPO) or out.is_relative_to(REPO):raise ValueError('cache/out must be outside this worktree')
    out.mkdir(parents=True,exist_ok=True);start=time.monotonic();runs=[]
    env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
    def run(script,*args):
        begin=time.monotonic()
        r=subprocess.run([sys.executable,str(HERE/script),*map(str,args)],env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        (out/(script.replace('.py','')+f'-{len(runs)}.log')).write_text(r.stdout)
        runs.append(dict(script=script,seconds=round(time.monotonic()-begin,3),exit_code=r.returncode))
        if r.returncode:raise RuntimeError(r.stdout)
    for name,rel in [('native','results'),('geonames7782','scenarios/geonames7782'),('wiki7782','scenarios/wiki7782'),('native7782','scenarios/native7782')]:
        dest=out/rel;reference=ref/rel
        run('compute.py','--cache',cache,'--out',dest,'--lock',reference/'manifest.json','--target',name)
        run('independent.py','--cache',cache,'--out',dest)
        for file in ['curves.json','cases.json','independent.json']:
            equivalent(json.loads((dest/file).read_text()),json.loads((reference/file).read_text()),str(dest/file))
        for file in reference.glob('*_profile.csv'):
            assert (dest/file.name).read_bytes()==file.read_bytes(),file.name
    run('render.py','--cache',cache,'--out',out/'results')
    run('audit_endpoint.py','--cache',cache,'--out',out/'results')
    equivalent(json.loads((out/'results/endpoint_audit.json').read_text()),json.loads((ref/'results/endpoint_audit.json').read_text()),'endpoint_audit')
    run('followup.py','--cache',cache,'--out',out)
    for file in ['followup.json','source_mask_runs.json']:
        equivalent(json.loads((out/'results'/file).read_text()),json.loads((ref/'results'/file).read_text()),file)
    run('verify_window.py','--cache',cache,'--results',out/'results','--out',out/'window-verification.json')
    for file in ['geonames_followup_transect.csv','peakwiki_followup_transect.csv']:
        equivalent([list(map(float,row)) for row in csv.reader((out/'results'/file).read_text().splitlines()[1:])],
                   [list(map(float,row)) for row in csv.reader((ref/'results'/file).read_text().splitlines()[1:])],file)
    run('export.py','--root',out)
    env['NAMCHA_CACHE']=str(cache);env['NAMCHA_RESULTS']=str(out/'results')
    r=subprocess.run([sys.executable,'-m','unittest','-v','test_method'],cwd=HERE,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (out/'tests.log').write_text(r.stdout)
    assert r.returncode==0,r.stdout
    evidence=dict(semantic_comparison_passed=True,all_subprocesses_finished=True,test_exit_code=r.returncode,runs=runs,
                  elapsed_seconds=round(time.monotonic()-start,3),python=sys.version,platform=platform.platform(),
                  source_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(HERE.glob('*.py'))})
    (out/'verification.json').write_text(json.dumps(evidence,indent=2)+'\n')
    print(json.dumps(evidence,indent=2))

if __name__=='__main__':main()
