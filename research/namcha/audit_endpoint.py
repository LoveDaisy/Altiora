"""Cheap second-input endpoint audit; never treats the second DEM as truth."""
import argparse
import gzip
import json
from pathlib import Path
import urllib.request
import time
import numpy as np
from terrain import Terrain,SEED,digest,write_json,image_extent

SKADI='https://elevation-tiles-prod.s3.amazonaws.com/skadi/N29/N29E095.hgt.gz'


def audit(cache,out):
    cache=Path(cache);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    path=cache/'N29E095.hgt.gz'
    if not path.exists():
        start=time.monotonic()
        with urllib.request.urlopen(SKADI,timeout=20) as src,open(path.with_suffix('.part'),'wb') as dst:
            while b:=src.read(65536):
                if time.monotonic()-start>120:raise TimeoutError('bounded Skadi download exceeded 120s')
                dst.write(b)
        path.with_suffix('.part').rename(path)
    sha=digest(path)
    lock=out/'endpoint_audit.json'
    if lock.exists():assert json.loads(lock.read_text())['skadi_source']['sha256']==sha
    a=np.frombuffer(gzip.open(path,'rb').read(),dtype='>i2');n=int(np.sqrt(a.size));a=a.reshape(n,n)
    assert n==3601 and a.min()>-32768
    t=Terrain(cache);maxima=[]
    yy=t.lat0+np.arange(t.a.shape[0])*t.dy;xx=t.lon0+np.arange(t.a.shape[1])*t.dx
    for w in [.012,.02,.04,.06,.1]:
        mask=(abs(yy[:,None]-SEED[1])<w)&(abs(xx[None,:]-SEED[0])<w)
        r,c=np.unravel_index(np.where(mask,t.a,-np.inf).argmax(),t.a.shape)
        maxima.append(dict(search_halfwidth_deg=w,lon=float(xx[c]),lat=float(yy[r]),height_m=float(t.a[r,c])))
    sy=30-np.arange(n)/(n-1);sx=95+np.arange(n)/(n-1)
    mask=(abs(sy[:,None]-SEED[1])<.02)&(abs(sx[None,:]-SEED[0])<.02)
    r,c=np.unravel_index(np.where(mask,a,-32768).argmax(),a.shape)
    points=[]
    for name,lo,la in [('geonames',*SEED),('wikipedia',95.05583,29.62917),('native_surface_max',t.summit['lon'],t.summit['lat'])]:
        ri,ci=int(round((30-la)*(n-1))),int(round((lo-95)*(n-1)))
        points.append(dict(name=name,lon=lo,lat=la,glo30_bilinear_m=float(t.sample(lo,la)),
                           skadi_nearest_m=int(a[ri,ci]),skadi_sample_lon=float(sx[ci]),skadi_sample_lat=float(sy[ri])))
    write_json(lock,dict(skadi_source=dict(url=SKADI,sha256=sha,bytes=path.stat().st_size,
        format='3601x3601 big-endian int16; HGT postings; mixed SRTM/GMTED product, not independently surveyed truth',
        vertical_datum='not harmonized; SRTM component uses EGM96, mixed product not assumed to be EGM2008'),
        native_search_maxima=maxima,skadi_local_max=dict(lon=float(sx[c]),lat=float(sy[r]),height_m=int(a[r,c])),
        named_points=points,nominal_height_m=7782))
    # Compact sampled cross-section between gazetteer seed and native surface max.
    from pyproj import Geod
    g=Geod(ellps='WGS84');az,_,D=g.inv(*SEED,t.summit['lon'],t.summit['lat'])
    d=np.linspace(0,D,201);lo,la,_=g.fwd(np.full_like(d,SEED[0]),np.full_like(d,SEED[1]),np.full_like(d,az),d)
    sg=a[np.rint((30-la)*(n-1)).astype(int),np.rint((lo-95)*(n-1)).astype(int)]
    with open(out/'endpoint_transect.csv','w') as f:
        f.write('distance_m,lon,lat,glo30_m,skadi_nearest_m\n')
        for v in zip(d,lo,la,t.sample(lo,la),sg):f.write(','.join(f'{x:.6f}' for x in v)+'\n')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,(ax,bx)=plt.subplots(1,2,figsize=(10,4))
    x=(xx>95.035)&(xx<95.085);y=(yy>29.615)&(yy<29.66)
    z=t.a[np.ix_(y,x)];ax.imshow(z,extent=image_extent(xx[x][0],yy[y][0],t.dx,t.dy,z.shape),cmap='terrain',origin='upper',aspect=1/np.cos(np.deg2rad(SEED[1])))
    for p in points:
        ax.plot(p['lon'],p['lat'],'r+');ax.annotate(p['name'],(p['lon'],p['lat']),fontsize=6)
    ax.set(title='Native GLO-30 near named endpoint',xlabel='Longitude',ylabel='Latitude')
    bx.plot(d,t.sample(lo,la),label='GLO-30, bilinear');bx.plot(d,sg,label='Skadi, nearest');bx.axhline(7782,color='red',ls='--',label='Nominal 7782m (not DSM surface)')
    bx.set(xlabel='Distance from GeoNames seed to DSM maximum (m)',ylabel='Height (m)',title='Endpoint mismatch dominates fine LOS margins');bx.legend(fontsize=7)
    fig.text(.01,.01,'Derived Copernicus GLO-30 and Mapzen/USGS terrain data. Attribution and datum limits: README.',fontsize=6)
    fig.tight_layout(rect=[0,.03,1,1]);fig.savefig(out.parent/'figures'/'endpoint_audit.png',dpi=150);plt.close(fig)
    print('endpoint audit',D,'m displacement; sha',sha)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--cache',required=True);p.add_argument('--out',required=True)
    a=p.parse_args();audit(a.cache,a.out)
