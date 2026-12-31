"""Negative probe using real cached COGs, without running a heavy reconstruction."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

REPO=Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0,str(REPO/'research/gongga'))
from terrain import tile_url
import rasterio

p=argparse.ArgumentParser();p.add_argument('--cache',required=True);p.add_argument('--work',required=True);args=p.parse_args()
work=Path(args.work).resolve()
if work==REPO or REPO in work.parents:p.error('Use external temporary directory')
work.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory(prefix='identity-',dir=work) as tmp:
    cache=Path(tmp)/'cache';cache.mkdir()
    for lon in (101,102):
        name=tile_url(lon).rsplit('/',1)[-1]
        if lon==101:
            bad=cache/name;shutil.copyfile(Path(args.cache)/name,bad)
            with bad.open('r+b') as f:
                f.seek(100000);byte=f.read(1);f.seek(100000);f.write(bytes([byte[0]^1]))
            with rasterio.open(bad) as ds:
                assert ds.shape==(3600,3600)
                print(f'Same dimensions retained: {ds.shape}; bytes={bad.stat().st_size}',flush=True)
        else:(cache/name).symlink_to((Path(args.cache)/name).resolve())
    for script in ('research/gongga/reproduce.py','scripts/gongga/build_scene.py'):
        out=Path(tmp)/Path(script).stem
        run=subprocess.run([sys.executable,str(REPO/script),'--cache',str(cache),'--out',str(out)],capture_output=True,text=True)
        assert run.returncode!=0,(script,run.stdout,run.stderr)
        assert 'Cannot reproduce this version: input identity mismatch' in run.stderr,run.stderr
        assert not (out/'scene.json').exists()
        assert not (out/'results.json').exists()
        print(f'{script}: exit={run.returncode}; rejected same-size source before computing',flush=True)
        print(run.stderr.splitlines()[-1],flush=True)
print('Both real-input negative probes passed; exclusive corrupted copy removed')
