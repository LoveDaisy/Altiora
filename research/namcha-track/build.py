"""Rebuild bounded track in external output/cache; all numeric libraries one thread."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import time
import urllib.request

for key in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:
    os.environ[key]='1'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
HERE=Path(__file__).resolve().parent; ROOT=HERE.parents[1]
from geometry import distance,bearing,elevation,horizon,first_hit,station,masks,los
from terrain import Terrain
from compute import ray
import audit


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,v): Path(p).write_text(json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n')
def checked_inputs(cache):
    lock=json.loads((HERE/'inputs.json').read_text())
    for name,expected in lock['references'].items():
        if sha(ROOT/name)!=expected: raise ValueError('Locked reference mismatch: '+name)
    for src in lock['sources']:
        dest=cache/src['url'].split('/')[-1]
        if not dest.exists():
            started=time.monotonic();part=dest.with_suffix('.part')
            with urllib.request.urlopen(src['url'],timeout=20) as stream,part.open('wb') as f:
                while chunk:=stream.read(65536):
                    if time.monotonic()-started>120: raise TimeoutError(src['url'])
                    f.write(chunk)
            part.rename(dest)
        if sha(dest)!=src['sha256']: raise ValueError('Locked source mismatch: '+str(dest))
    return lock


def run(cache,out):
    started=time.monotonic();cache=Path(cache).resolve();out=Path(out).resolve()
    if cache.is_relative_to(ROOT) or out.is_relative_to(ROOT): raise ValueError('External paths required')
    cache.mkdir(parents=True,exist_ok=True);out.mkdir(parents=True,exist_ok=True)
    lock=checked_inputs(cache);t=Terrain(cache);t.summit=lock['target']
    spec=importlib.util.spec_from_file_location('scene_builder',ROOT/'scripts/namcha/build_scene.py')
    builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
    prior=json.loads((ROOT/'research/namcha-parallax/evidence/results.json').read_text())
    stations=[]
    for i,identity in enumerate(lock['stations']):
        s=station(t,identity);s['eye_m']=2.;s['kind']='ground_plus_2m'
        s['distance_from_A_m']=distance(lock['stations'][0],s)
        s['heading_change_from_A_deg']=s['azimuth_deg']-prior['stations']['max_line']['azimuth_deg']
        assert abs(s['ground_m']-prior['evolution'][i]['ground_m'])<1e-6
        stations.append(s)
    raised=dict(stations[0]);raised.update(id='A_raised_to_B_eye',kind='hypothetical_raised_eye',
        eye_absolute_m=stations[-1]['eye_absolute_m'],eye_m=stations[-1]['eye_absolute_m']-stations[0]['ground_m'])
    raised['target_angle_deg']=float(elevation(raised['target_distance_m'],t.summit['height_m'],raised['eye_absolute_m']))
    controls=[raised]
    for s in [*stations,*controls]:
        s['relative10']=horizon(t,s,s['azimuth_deg']+10)
        s['first_hits']={str(a):first_hit(t,s,s['azimuth_deg']+10,a) for a in [9,10]}
        s['points']={}
        for name,p in lock['targets'].items():
            az=bearing(s,p);angle=float(elevation(distance(s,p),p['height_m'],s['eye_absolute_m']))
            off=(az-s['azimuth_deg']+180)%360-180
            s['points'][name]=dict(azimuth_deg=az,relative_deg=off,elevation_deg=angle,
                distance_m=distance(s,p),column_float=(off+30)/.05,
                normalized_x=(off+30)/60,normalized_y_from_36_deg=(36-angle)/48,
                in_buffer=bool(-30<=off<=30 and -12<=angle<=36),los=los(t,s,p))
        if s['id'] in ['s00','s12']:
            key='max_line' if s['id']=='s00' else 'max_stencil'
            path=ROOT/'public/namcha'/f'{key}.bin.gz'
            s['surface']=dict(url=f'/namcha/{key}.bin.gz',sha256=sha(path),bytes=path.stat().st_size,reused=True)
        else:
            case,_=ray(t,s['lon'],s['lat'],eye=s['eye_m'],step=1)
            ref=builder.encode(t,s['id'],case,s['eye_m'],out)
            path=out/ref['surface_file']
            s['surface']=dict(url='/namcha-track/'+ref['surface_file'],sha256=ref['surface_sha256'],bytes=path.stat().st_size,reused=False)
            # encode's central profile is not needed by track consumers.
            (out/(s['id']+'.json')).unlink()
        s['source_support']=masks(cache,s)
    independent=audit.run(cache,[*stations,*controls],lock['targets'])
    write(out/'independent.json',dict(checks=independent,note='Same DSM, independent uncropped sampling and Cartesian geometry; WGS84 heights approximate, no geoid transform.'))
    write(out/'track.json',dict(schema=1,stations=stations,controls=controls,targets=lock['targets'],target=lock['target'],
        projection=json.loads((ROOT/'public/namcha/scene.json').read_text())['projection'],
        target_source_support={k:masks(cache,p) for k,p in lock['targets'].items()},
        source_lock=dict(repository_path='research/namcha-track/inputs.json',sha256=sha(HERE/'inputs.json')),
        identity_note='13 finite nonuniform spherical destinations; not an accessible walking path. Relative +10 follows each proxy heading.'))
    versions=[*HERE.glob('*.py'),HERE/'inputs.json',ROOT/'scripts/namcha/build_scene.py',ROOT/'research/namcha/terrain.py',ROOT/'research/namcha/compute.py',ROOT/'research/namcha/independent.py',ROOT/'research/namcha-parallax/probe.py',ROOT/'research/namcha-parallax/independent.py']
    import numpy,rasterio,pyproj
    write(out/'run.json',dict(seconds=time.monotonic()-started,source_sha256={str(p.relative_to(ROOT)):sha(p) for p in versions},
        packages={m.__name__:m.__version__ for m in [numpy,rasterio,pyproj]},python=sys.version,threads=1,all_checks_finished=True))
    print('finished seconds',time.monotonic()-started,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--cache',required=True);p.add_argument('--out',required=True);a=p.parse_args()
    run(a.cache,a.out)
