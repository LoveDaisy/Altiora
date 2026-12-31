"""One reconstruction entry; use an output/cache directory outside the checkout."""
import argparse
import gzip
import os
from pathlib import Path
import subprocess
import sys
from terrain import fetch

ROOT=Path(__file__).resolve().parent


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--cache',required=True)
    p.add_argument('--out',required=True)
    args=p.parse_args()
    out=Path(args.out).resolve()
    checkout=ROOT.parents[1]
    if out==checkout or checkout in out.parents:
        p.error('Use a reconstruction output outside the delivery tree')
    if checkout==Path(args.cache).resolve() or checkout in Path(args.cache).resolve().parents:
        p.error('Use a cache outside the delivery tree')
    out.mkdir(parents=True,exist_ok=True)
    env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
    fetch(args.cache)
    subprocess.run([sys.executable,str(ROOT/'search.py'),'--cache',args.cache,'--out',str(out)],check=True,env=env)
    subprocess.run([sys.executable,str(ROOT/'analyze.py'),'--cache',args.cache,'--out',str(out),
                    '--search',str(out/'search.csv')],check=True,env=env)
    with (out/'search.csv').open('rb') as source,gzip.open(out/'search.csv.gz','wb') as dest:
        dest.write(source.read())
    (out/'search.csv').unlink()
    env['GONGGA_EVIDENCE_DIR']=str(out)
    subprocess.run([sys.executable,str(ROOT/'checks.py')],check=True,env=env)
    print(f'Reconstruction and verification passed: {out}')

if __name__=='__main__':main()
