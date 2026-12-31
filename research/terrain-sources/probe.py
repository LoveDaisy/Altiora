"""Bounded, serial provenance probe for the *used* GLO objects and supports.

Raw inputs/out must be outside the checkout. No radial scan or scene changes.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import time
import urllib.request
import sys
sys.dont_write_bytecode=True
from paths import external_paths

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
BASE='https://copernicus-dem-30m.s3.amazonaws.com/'


def sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()


def read(path):return json.loads(Path(path).read_text())


def write(path,obj):Path(path).write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+'\n')


def download(url,cache,expected=None):
    path=cache/url.rsplit('/',1)[-1]
    headers={}
    if not path.exists():
        start=time.monotonic();tmp=path.with_suffix('.part')
        with urllib.request.urlopen(url,timeout=20) as src,open(tmp,'wb') as dst:
            headers={k:src.headers.get(k) for k in ['ETag','Last-Modified','Content-Length']}
            while b:=src.read(65536):
                if time.monotonic()-start>120:raise TimeoutError(url)
                dst.write(b)
        tmp.rename(path)
    digest=sha(path)
    if expected and digest!=expected:raise ValueError('Cannot reproduce locked object: '+url)
    return path,dict(url=url,sha256=digest,bytes=path.stat().st_size,download_headers=headers)


def supports(lon,lat,lon0,lat0,dx,dy):
    """Bilinear weights on the pixel-centre lattice; remove only roundoff zeros."""
    x,y=(lon-lon0)/dx,(lat-lat0)/dy
    x=round(x) if abs(x-round(x))<1e-7 else x
    y=round(y) if abs(y-round(y))<1e-7 else y
    c,r=math.floor(x),math.floor(y);u,v=x-c,y-r
    return [dict(row=r+dr,col=c+dc,weight=float((v if dr else 1-v)*(u if dc else 1-u)))
        for dr in [0,1] for dc in [0,1] if (v if dr else 1-v)*(u if dc else 1-u)>0]


class Tile:
    def __init__(self,name,cache,expected,lock):
        self.name=name;self.paths={};self.sources={};self.cells={}
        for kind in ['DEM','FLM','EDM']:
            file=name.replace('_DEM','_'+kind)+'.tif'
            url=BASE+name+('/' if kind=='DEM' else '/AUXFILES/')+file
            old=lock.get(name,{}).get(kind,{})
            want=expected if kind=='DEM' else old.get('sha256')
            path,record=download(url,cache,want)
            if old and record['sha256']!=old['sha256']:raise ValueError('source version changed: '+url)
            if old:record['download_headers']=old['download_headers']
            with rasterio.open(path) as s:
                geometry=dict(crs=str(s.crs),shape=list(s.shape),transform=list(s.transform)[:6],tags=s.tags())
                if kind=='DEM':
                    self.geometry=geometry;self.lon0,self.lat0=s.xy(0,0);self.dx,self.dy=s.transform.a,s.transform.e
                elif any(geometry[k]!=self.geometry[k] for k in ['crs','shape','transform']):
                    raise ValueError('mask/DEM grid mismatch: '+url)
            self.paths[kind]=path;self.sources[kind]=dict(**record,geometry=geometry)

    def annotate(self,vertices):
        r0=min(p['row'] for p in vertices);r1=max(p['row'] for p in vertices)
        c0=min(p['col'] for p in vertices);c1=max(p['col'] for p in vertices)
        if r0<0 or c0<0 or r1>=self.geometry['shape'][0] or c1>=self.geometry['shape'][1]:raise ValueError('out of tile')
        window=Window(c0,r0,c1-c0+1,r1-r0+1)
        arrays={}
        for k,path in self.paths.items():
            with rasterio.open(path) as s:arrays[k]=s.read(1,window=window)
        for p in vertices:
            r,c=p['row'],p['col'];key=f'{r},{c}'
            values={k:float(a[r-r0,c-c0]) if k=='DEM' else int(a[r-r0,c-c0]) for k,a in arrays.items()}
            self.cells[key]=dict(row=r,col=c,lon=self.lon0+c*self.dx,lat=self.lat0+r*self.dy,**values)
            p['cell']=key
        return dict(tile=self.name,vertices=vertices,
            native_weighted_height_m=sum(self.cells[p['cell']]['DEM']*p['weight'] for p in vertices),
            classes={k:sorted({self.cells[p['cell']][k] for p in vertices}) for k in ['FLM','EDM']})

    def at(self,lon,lat):return self.annotate(supports(lon,lat,self.lon0,self.lat0,self.dx,self.dy))


def main():
    p=argparse.ArgumentParser();p.add_argument('--cache',required=True);p.add_argument('--out',required=True);p.add_argument('--root',default=str(ROOT))
    a=p.parse_args();root=Path(a.root).resolve()
    cache,out=external_paths(a.root,a.cache,a.out)
    for path in [cache,out]:
        path.mkdir(parents=True,exist_ok=True)
    global np,rasterio,Window
    import numpy as np
    import rasterio
    from rasterio.windows import Window
    lock=read(HERE/'evidence/sources.json') if (HERE/'evidence/sources.json').exists() else {}
    tiles={}
    for record in read(root/'research/gongga/data-manifest.json'):
        name=record['url'].split('/')[-2];tiles[name]=Tile(name,cache,record['sha256'],lock)
    meta=read(root/'public/data/meili.json');name=meta['source'].split('/')[-2]
    tiles[name]=Tile(name,cache,lock.get(name,{}).get('DEM',{}).get('sha256'),lock)
    gongga=read(root/'research/gongga/results.json');points=[]
    def add_gongga(id,lon,lat,definition,expected=None):
        tile=next(t for n,t in tiles.items() if f'E{math.floor(lon):03d}_' in n and 'N29_' in n)
        result=dict(id=id,lon=lon,lat=lat,definition=definition,support=tile.at(lon,lat))
        if expected is not None:
            result['reference_height_m']=expected
            error=abs(result['support']['native_weighted_height_m']-expected)
            if error>1e-5:raise ValueError('used Gongga DEM support differs: '+id)
            result['height_difference_m']=error
        points.append(result)
    t=gongga['target'];add_gongga('gongga_summit',t['lon'],t['lat'],'native summit sample; 7508.9m point target is a separate height hypothesis',t['dem_m'])
    for c in gongga['cases'][:2]:
        tag='gongga_'+c['id']
        add_gongga(tag+'_eye',c['lon'],c['lat'],'results.json ground under 2m eye',c['ground_m'])
        add_gongga(tag+'_control',c['control_lon'],c['control_lat'],'maximum foreground elevation excluding only last 5km',c['control_ground_m'])
        # A's blocked native summit is controlled near the peak. B's global
        # minimum is at the eye: use A/B final near-peak profile maxima as well.
        q=c['dem_target_ecef']
        add_gongga(tag+'_native_target_min',q['min_lon'],q['min_lat'],'independent ECEF minimum clearance to native-height summit')
        import csv,gzip
        with gzip.open(root/f"research/gongga/profiles/{c['id']}.csv.gz",'rt') as f:rows=list(csv.DictReader(f))
        near=[v for v in rows if 0<float(v['distance_m'])<c['distance_m']-1e-5 and c['distance_m']-float(v['distance_m'])<5000]
        top=max(near,key=lambda v:float(v['terrain_elevation_deg']))
        add_gongga(tag+'_near_peak',float(top['lon']),float(top['lat']),'highest terrain elevation angle in retained final-5km profile (exact endpoint excluded)',float(top['terrain_m']))
    extraction=json.loads(subprocess.check_output(['node',str(HERE/'meili-points.mjs'),str(root)],text=True))
    write(out/'meili-points.json',extraction)
    tile=tiles[name]
    native_path=tile.paths['DEM']
    with rasterio.open(native_path) as ds:
        source=ds.read(1,window=Window(*meta['sourceWindow']))
    derived=np.rint(source[::2,::2]).astype('<u2')
    if hashlib.sha256(derived.tobytes()).hexdigest()!=meta['sha256']:raise ValueError('Meili full stride/rounding chain does not match delivered bytes')
    if derived.tobytes()!=(root/'public/data/meili.u16').read_bytes():raise ValueError('Meili binary identity mismatch')
    c0,r0,_,_=meta['sourceWindow']
    for point in extraction['points']:
        verts=[]
        for v in point['mesh_support']['vertices']:
            r,c=r0+2*v['row'],c0+2*v['col']
            if int(derived[v['row'],v['col']])!=v['height_m']:raise ValueError('mesh vertex identity')
            verts.append(dict(row=r,col=c,weight=v['weight'],derived_row=v['row'],derived_col=v['col'],rounded_height_m=v['height_m']))
        points.append(dict(id='meili_'+point['id'],definition=point['definition'],lon=point['lon'],lat=point['lat'],
            support=tile.annotate(verts),mesh_point=point))
    p=meta['nativeSummit'];native_support=tile.at(p['lon'],p['lat'])
    if abs(native_support['native_weighted_height_m']-p['height'])>1e-6:raise ValueError('native Meili summit identity')
    points.append(dict(id='meili_native_summit',lon=p['lon'],lat=p['lat'],
        definition='native local maximum before stride two; not the displayed summit vertex',support=native_support))
    input_files=['research/gongga/results.json','research/gongga/data-manifest.json',
        'research/gongga/profiles/A.csv.gz','research/gongga/profiles/B.csv.gz','public/data/meili.json','public/data/meili.u16']
    source_files=['src/model.js','src/mesh-section.js','scripts/build_terrain.py']
    report=dict(method='exact positive interpolation support; original material faces for deformed Meili points',
        source_version='AWS GLO-30 hosted objects, retrieved 2026-12-26; SHA256 identifies bytes, no inferred internal release number',
        meili_chain=dict(full_delivered_grid_rebuilt=True,shape=list(derived.shape),sha256=meta['sha256'],
            processing=meta['processing'],source_window=meta['sourceWindow'],peak_clearance_deg=extraction['peak_clearance_deg']),
        input_files={f:sha(root/f) for f in input_files},
        source_versions={f:sha(root/f) for f in source_files},points=points,
        cells={n:list(t.cells.values()) for n,t in tiles.items()})
    write(out/'sources.json',{n:t.sources for n,t in tiles.items()});write(out/'points.json',report)
    for point in points:print(point['id'],point['support']['classes'],len(point['support']['vertices']))

if __name__=='__main__':main()
