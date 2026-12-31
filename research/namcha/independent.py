"""Independent WGS84 geodesic/ECEF LOS, source-tile bilinear sampler.

Does not import terrain.py or use the scan's spherical slope, origin or cropped grid.
Orthometric DSM heights are approximated as ellipsoid heights here: a datum
sensitivity check, not an exact EGM2008 geoid conversion or a second DEM.
"""
import argparse
import json
from pathlib import Path
import numpy as np
import rasterio
from pyproj import Geod

G=Geod(ellps='WGS84')


class Native:
    def __init__(self,cache):
        self.parts=[]
        for path in sorted(Path(cache).glob('*DEM.tif')):
            with rasterio.open(path) as ds:
                self.parts.append((ds.read(1),ds.xy(0,0),ds.transform.a,ds.transform.e))
        assert len(self.parts)==2
        a,origin,dx,dy=self.parts[0];b,other,dx2,dy2=self.parts[1]
        assert abs(other[0]-(origin[0]+a.shape[1]*dx))<1e-8
        assert abs(other[1]-origin[1])<1e-8 and dx==dx2 and dy==dy2
        self.a=np.concatenate([a,b],axis=1);self.origin=origin;self.dx=dx;self.dy=dy

    def heights(self,lons,lats):
        # Four independent index weights, no shared interpolation implementation.
        col=(np.asarray(lons)-self.origin[0])/self.dx
        row=(np.asarray(lats)-self.origin[1])/self.dy
        left=np.floor(col).astype(int);top=np.floor(row).astype(int)
        assert (left>=0).all() and (left+1<self.a.shape[1]).all()
        assert (top>=0).all() and (top+1<self.a.shape[0]).all()
        result=np.zeros_like(col,dtype=float)
        for dr in [0,1]:
            for dc in [0,1]:
                w=(row-top if dr else 1-(row-top))*(col-left if dc else 1-(col-left))
                result+=w*self.a[top+dr,left+dc]
        return result


def ecef(lon,lat,h):
    lon,lat=np.deg2rad(lon),np.deg2rad(lat)
    n=6378137./np.sqrt(1-6.6943799901413165e-3*np.sin(lat)**2)
    return np.stack([(n+h)*np.cos(lat)*np.cos(lon),(n+h)*np.cos(lat)*np.sin(lon),
                     (n*(1-6.6943799901413165e-3)+h)*np.sin(lat)],axis=-1)


def check(src,summit,lon,lat,eye=2.,step=1.):
    az,_,dist=G.inv(lon,lat,summit['lon'],summit['lat'])
    # Observer -> summit, opposite direction from the primary chain.
    d=np.unique(np.r_[0,.25,.5,np.arange(step,dist,step),dist-.5,dist-.25,dist])
    los,las,_=G.fwd(np.full_like(d,lon),np.full_like(d,lat),np.full_like(d,az),d)
    h=src.heights(los,las)
    O=ecef(lon,lat,float(src.heights(lon,lat))+eye)
    S=ecef(summit['lon'],summit['lat'],summit['height_m'])
    P=ecef(los,las,h);v=S-O
    tau=((P-O)@v)/(v@v);L=O+tau[:,None]*v
    pp,ll=np.deg2rad(las),np.deg2rad(los)
    up=np.stack([np.cos(pp)*np.cos(ll),np.cos(pp)*np.sin(ll),np.sin(pp)],axis=-1)
    clearance=np.sum((L-P)*up,axis=1)
    inside=(d>0)&(d<dist)
    j=np.flatnonzero(inside)[np.argmin(clearance[inside])]
    # Eye's elevation angle in its local east/north/up frame.
    up0=np.array([np.cos(np.deg2rad(lat))*np.cos(np.deg2rad(lon)),np.cos(np.deg2rad(lat))*np.sin(np.deg2rad(lon)),np.sin(np.deg2rad(lat))])
    vertical=v@up0;angle=np.rad2deg(np.arctan2(vertical,np.sqrt(v@v-vertical**2)))
    return dict(visible=bool(clearance[j]>=-1e-6),min_clearance_m=float(clearance[j]),
        bottleneck_from_observer_m=float(d[j]),distance_m=float(dist),
        target_elevation_deg=float(angle),step_m=step)


def validate_trials(case, result):
    """Pair each saved primary trial with its independent result, in order.

    all(visible) alone loses which direction failed and accepts permutations.
    Accept only the canonical centre/N/NE/... prefix (primary stops on failure).
    """
    primary=case['stencil_trials']; independent=result['stencil_trials']
    bearings=[None,*range(0,360,45)]
    if not 1<=len(primary)<=9 or len(primary)!=len(independent):
        raise ValueError('stencil trial count mismatch')
    for i,(p,q) in enumerate(zip(primary,independent)):
        if p['offset_bearing_deg']!=bearings[i] or q['offset_bearing_deg']!=bearings[i] or q['trial_index']!=i:
            raise ValueError(f'stencil direction/order mismatch at {i}')
        if abs(p['lon']-q['lon'])>1e-10 or abs(p['lat']-q['lat'])>1e-10:
            raise ValueError(f'stencil coordinate mismatch at {i}')
        az,_,distance=G.inv(case['lon'],case['lat'],p['lon'],p['lat'])
        if i==0:
            located=distance<1e-5
        else:
            # Primary offsets are spherical; WGS84 differs by <0.1m here.
            located=abs(distance-30)<.15 and abs((az-bearings[i]+180)%360-180)<.2
        if not located:
            raise ValueError(f'stencil direction/position mismatch at {i}')
        if q['visible']!=p['visible'] or q['primary_visible']!=p['visible'] or not q['agreement']:
            raise ValueError(f'stencil visibility mismatch at {i}')
        if not p['visible'] and i!=len(primary)-1:
            raise ValueError('primary stencil must stop at first failure')
    passed=all(p['visible'] for p in primary)
    if passed!=case['stencil_pass'] or (passed and len(primary)!=9):
        raise ValueError('incomplete or inconsistent stencil classification')
    return True


def verify(cache,out):
    out=Path(out);cases=json.loads((out/'cases.json').read_text());m=json.loads((out/'manifest.json').read_text())
    src=Native(cache);report={}
    for name,c in cases.items():
        r=check(src,m['summit'],c['lon'],c['lat'])
        r['primary_visible']=c['visible'];r['agreement']=r['visible']==c['visible']
        r['source_height_difference_m']=float(src.heights(c['lon'],c['lat']))-c['ground_m']
        r['stencil_trials']=[]
        for i,p in enumerate(c['stencil_trials']):
            q=check(src,m['summit'],p['lon'],p['lat'],eye=1.)
            r['stencil_trials'].append(dict(trial_index=i,offset_bearing_deg=p['offset_bearing_deg'],
                lon=p['lon'],lat=p['lat'],primary_visible=p['visible'],agreement=q['visible']==p['visible'],**q))
        r['stencil_agreement']=validate_trials(c,r)
        if not r['agreement'] or abs(r['source_height_difference_m'])>=.001:
            raise ValueError(f'independent case mismatch: {name}')
        report[name]=r
    (out/'independent.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:dict(agreement=v['agreement'],visible=v['visible'],stencil_agreement=v['stencil_agreement']) for k,v in report.items()},indent=2))
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--cache',required=True);p.add_argument('--out',required=True)
    a=p.parse_args();verify(a.cache,a.out)
