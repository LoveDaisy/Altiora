"""Trace fixed cases, sensitivities, a nearby transect, independent checks and figures."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import platform
import time
import numpy as np
import rasterio
import pyproj
from terrain import ANCHOR, GEOD, Terrain, angle, fetch, foreground_height_tests, ray, write_json
from independent import chord_check
from render import map_figure, panorama, profiles

ROOT = Path(__file__).parent


def save_profile(path, a):
    with gzip.open(path,'wt') as f:
        w=csv.writer(f)
        w.writerow(['distance_m','lon','lat','terrain_m','ray_height_m','terrain_elevation_deg'])
        for row in zip(a['s'],a['lon'],a['lat'],a['z'],a['los_z'],a['elevation']):
            w.writerow([f'{v:.10f}' if np.isfinite(v) else '' for v in row])


def sensitivity(dem, case, target):
    rows=[]
    def add(label, **kwargs):
        t=kwargs.pop('target',target)
        q,_=ray(dem,case['lon'],case['lat'],t,**kwargs)
        rows.append(dict(scenario=label,**q))
    for k in (0,.13,.25):
        add(f'k={k}',k=k,step=5)
    add('flat Earth',flat=True,step=5)
    for h in (target['dem_m'],7488.9,7528.9,7515,7556):
        add(f'target height {h:.3f}',target=target|dict(height_m=h),step=5)
    for step in (2,10,30,60,90):
        add(f'step {step}m',step=step)
    add('nearest native cells',step=5,nearest=True)
    for eye in (0,1.6,12):
        add(f'eye/model observer offset {eye}m',eye=eye,step=5)
    for shift in (30,100):
        for az in (0,90,180,270):
            lo,la,_=GEOD.fwd(target['lon'],target['lat'],az,shift)
            add(f'target moved {shift}m az {az}',target=target|dict(lon=lo,lat=la),step=5)
    add('public summit seed',target=target|dict(lon=target['source_seed_lon'],lat=target['source_seed_lat']),step=5)
    return rows


def sampler_check(dem,cache):
    # Independent rasterio nearest-cell queries at native centres, including seam.
    rows=[]
    for lon,lat in [(101.8791666667,29.5958333333),(102,29.4),(102.2844444444,29.275),
                    (101.9997222222,29.4)]:
        lon=round((lon-101)*3600)/3600+101
        lat=30-round((30-lat)*3600)/3600
        tile=101 if lon<102 else 102
        from terrain import tile_url
        with rasterio.open(Path(cache)/tile_url(tile).rsplit('/',1)[-1]) as ds:
            independent=float(next(ds.sample([(lon,lat)]))[0])
        ours=float(dem.sample(lon,lat))
        assert abs(ours-independent)<1e-5
        rows.append(dict(lon=lon,lat=lat,rasterio=independent,bilinear=ours))
    return rows


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--cache',required=True)
    p.add_argument('--search',required=True)
    p.add_argument('--out',required=True)
    p.add_argument('--cases',default=str(ROOT/'cases.json'))
    args=p.parse_args()
    start=time.monotonic()
    out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    (out/'profiles').mkdir(exist_ok=True)
    (out/'figures').mkdir(exist_ok=True)
    dem=Terrain(args.cache)
    target=dem.summit()|dict(height_m=7508.9)
    cases=[];arrays=[];sens={}
    for spec in json.loads(Path(args.cases).read_text())['cases']:
        result,a=ray(dem,spec['lon'],spec['lat'],target,step=5)
        result.update(id=spec['id'],purpose=spec['purpose'])
        dt=target|dict(height_m=target['dem_m'])
        result['dem_target'],_=ray(dem,spec['lon'],spec['lat'],dt,step=5)
        result['dem_target_ecef']=chord_check(dem,result,dt,step=2)
        result['geometric'],_=ray(dem,spec['lon'],spec['lat'],target,step=5,k=0)
        result['ecef']=chord_check(dem,result,target,step=2)
        result['ecef_nearest']=chord_check(dem,result,target,step=2,nearest=True)
        result['ecef_datum_tests']=[chord_check(dem,result,target,step=5,geoid_constant=n,differential=dn)
                                     for n,dn in ((-50,0),(50,0),(0,-20),(0,20))]
        result['ecef_datum_tests'] += [chord_check(dem,result,target,step=5,geoid_bulge=b) for b in (-20,20)]
        result['foreground_height_tests']=foreground_height_tests(
            a['s'],a['z'],result['ground_m']+result['eye_m'],result['summit_elevation_deg'])
        # Exclusion sensitivity uses the same ray samples, changing only the mask.
        result['foreground_disks']={}
        for radius in (500,1000,2000,3000,5000,10000):
            mask=(a['s']>0)&(a['s']<a['s'][-1]-radius)
            idx=int(np.argmax(np.where(mask,a['elevation'],-np.inf)))
            result['foreground_disks'][str(radius)]=dict(
                margin_arcmin=float((result['summit_elevation_deg']-a['elevation'][idx])*60),
                control_distance_m=float(a['s'][idx]))
        cases.append(result);arrays.append(a)
        sens[spec['id']]=sensitivity(dem,result,target)
        save_profile(out/'profiles'/f"{spec['id']}.csv.gz",a)
    # Fix direction and endpoints in cases.json; includes observer-height changes from DSM.
    config=json.loads(Path(args.cases).read_text())
    base=next(c for c in cases if c['id']==config['transect']['from_case'])
    tr=config['transect'];transect=[]
    for d in np.arange(tr['start_m'],tr['end_m']+.1,tr['step_m']):
        lo,la,_=GEOD.fwd(base['lon'],base['lat'],tr['azimuth_deg'],float(d))
        q,_=ray(dem,lo,la,target,step=5)
        transect.append(dict(offset_m=float(d),**q))
    with (out/'transect.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(transect[0]));w.writeheader();w.writerows(transect)
    with Path(args.search).open() as f:
        rows=list(csv.DictReader(f))
    for row in rows:
        for key in row:
            if key=='evaluated':row[key]=row[key]=='True'
            elif row[key]!='':row[key]=float(row[key])
    manifest=fetch(args.cache)
    write_json(out/'data-manifest.json',manifest)
    write_json(out/'results.json',dict(target=target,cases=cases,
                sampler_check=sampler_check(dem,args.cache),
                definition=dict(k=.13,eye_m=2,foreground_disk_m=5000,profile_step_m=5),
                versions=dict(python=platform.python_version(),numpy=np.__version__,
                              rasterio=rasterio.__version__,pyproj=pyproj.__version__)))
    write_json(out/'sensitivity.json',sens)
    # Small per-scenario table is convenient to audit without a JSON viewer.
    with (out/'sensitivity.csv').open('w') as f:
        fields=['case','scenario','strict_margin_deg','foreground_margin_deg','control_distance_m',
                'control_ray_clearance_m','summit_elevation_deg','min_interior_clearance_m']
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for case,ss in sens.items():
            for r in ss:w.writerow({key:case if key=='case' else r[key] for key in fields})
    profiles(cases,arrays,out/'figures')
    map_figure(dem,cases,target,rows,out/'figures')
    panorama(dem,cases,target,out/'figures')
    from render import COLORS, save
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(3,1,figsize=(10,8),sharex=True)
    axes[0].plot([r['offset_m'] for r in transect],[r['ground_m'] for r in transect],c='#75674e')
    axes[0].set(ylabel='DSM observer height (m)',title='Fixed geodesic transect: changing ground and intervening terrain together')
    for ax in axes[1:]:
        ax.plot([r['offset_m'] for r in transect],[r['foreground_margin_deg']*60 for r in transect],c=COLORS[0],marker='.',ms=3)
        ax.axhline(0,c='black',lw=.8)
        ax.set(ylabel='Signed margin (arcmin)')
    axes[1].set(ylim=(-40,30),title='Zoom of the visibility boundary · values outside scale are clipped')
    axes[2].set(xlabel=f"Offset from {base['id']} along azimuth {tr['azimuth_deg']:.3f}° (m)",title='Full range, including severe local blocking')
    for ax in axes:
        ax.axvline(0,c=COLORS[0],lw=.6,ls=':')
        ax.axvline(300,c=COLORS[1],lw=.6,ls=':')
    fig.tight_layout();save(fig,out/'figures'/'transect.png')
    source={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.glob('*.py')}
    write_json(out/'run.json',dict(wall_seconds=time.monotonic()-start,script_sha256=source,
                                  search_file_sha256=hashlib.sha256(Path(args.search).read_bytes()).hexdigest()))
    print(json.dumps([{k:c[k] for k in ('id','ground_m','distance_m','height_difference_m','strict_margin_deg','foreground_margin_deg','control_distance_m','ecef')} for c in cases],indent=2))

if __name__=='__main__':main()
