"""Bounded two-observer audit. Outputs/cache must be outside the checkout.
Primary: native-centre bilinear GLO, exact sphere, k=0. No terrain modification.
"""
import argparse, csv, gzip, hashlib, json, math, struct, sys, time
from pathlib import Path
import numpy as np
import rasterio
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'research/namcha'))
from terrain import Terrain, forward, R, digest
HERE=Path(__file__).resolve().parent
LOCK=json.loads((HERE/'inputs.json').read_text())

def write(p,x):
    Path(p).write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def bearing(a,b):
    p,q=np.deg2rad([a['lat'],b['lat']]);l=np.deg2rad(b['lon']-a['lon'])
    return float(np.rad2deg(np.arctan2(np.sin(l)*np.cos(q),np.cos(p)*np.sin(q)-np.sin(p)*np.cos(q)*np.cos(l)))%360)
def distance(a,b):
    p,q=np.deg2rad([a['lat'],b['lat']]);dl=np.deg2rad(b['lon']-a['lon']);dp=q-p
    return float(2*R*np.arcsin(np.sqrt(np.sin(dp/2)**2+np.cos(p)*np.cos(q)*np.sin(dl/2)**2)))
def elevation(d,h,E):
    return np.rad2deg(np.arctan2((R+h)*np.cos(np.asarray(d)/R)-(R+E),(R+h)*np.sin(np.asarray(d)/R)))
def ranges(step=.5,phase=0):
    return np.unique(np.r_[.25,np.arange(.5+phase,1000,step),np.arange(1000,4000,2),np.arange(4000,45001,10)])
def trace(t,s,az,d=None,E=None):
    if d is None:d=ranges()
    if E is None:E=s['eye_absolute_m']
    lo,la=forward(s['lon'],s['lat'],az,d);h=t.sample(lo,la)
    return d,h,elevation(d,h,E),lo,la

def horizon(t,s,az,d=None,E=None):
    d,h,e,lo,la=trace(t,s,az,d,E);j=int(e.argmax())
    # Refine a sampled maximum; this does NOT guarantee the exact native-grid kink.
    a=max(.01,float(d[max(0,j-1)]));b=float(d[min(len(d)-1,j+1)])
    dd=np.linspace(a,b,401);dd,hh,ee,ll,pp=trace(t,s,az,dd,E);k=int(ee.argmax())
    return dict(azimuth_deg=float(az%360),angle_deg=float(ee[k]),distance_m=float(dd[k]),height_m=float(hh[k]),lon=float(ll[k]),lat=float(pp[k]))

def first_hit(t,s,az,angle,d=None,E=None):
    d,h,e,lo,la=trace(t,s,az,d,E);ii=np.flatnonzero(e>=angle)
    if not len(ii):return None
    j=int(ii[0]);left=0.0001 if j==0 else float(d[j-1]);right=float(d[j])
    for _ in range(35):
        mid=(left+right)/2
        _,_,v,_,_=trace(t,s,az,np.array([mid]),E)
        if v[0]>=angle:right=mid
        else:left=mid
    D=(left+right)/2;ll,pp=forward(s['lon'],s['lat'],az,D)
    return dict(distance_m=D,height_m=float(t.sample(ll,pp)),lon=float(ll),lat=float(pp))

def scene_upper(key,off):
    raw=gzip.decompress((ROOT/'public/namcha'/f'{key}.bin.gz').read_bytes())
    _,cols,n,low,high,q=struct.unpack_from('<4sIIfff',raw);idx=np.frombuffer(raw,'<u4',cols+1,24)
    tops=np.frombuffer(raw,'<u2',n,24+4*(cols+1));ds=np.frombuffer(raw,'<u2',n,24+4*(cols+1)+2*n);hs=np.frombuffer(raw,'<u2',n,24+4*(cols+1)+4*n)
    col=round((off+30)/.05);j=int(idx[col+1]-1)
    return dict(column=col,offset_deg=off,upper_deg=float(low+q*tops[j]),representative_distance_m=int(ds[j]),representative_height_m=int(hs[j]))

class Alternate:
    """Change interpolation consistently at both eye and terrain (sensitivity only)."""
    def __init__(self,t,mode):self.t=t;self.mode=mode
    def sample(self,lon,lat):
        t=self.t;x=(np.asarray(lon)-t.lon0)/t.dx;y=(np.asarray(lat)-t.lat0)/t.dy
        c=np.floor(x).astype(int);r=np.floor(y).astype(int);u=x-c;v=y-r
        if self.mode=='nearest':return t.a[np.rint(y).astype(int),np.rint(x).astype(int)]
        a=t.a[r,c];b=t.a[r,c+1];cc=t.a[r+1,c];d=t.a[r+1,c+1]
        # Diagonal NW-SE, piecewise planar on geographic grid.
        return np.where(v<=u,a+(b-a)*u+(d-b)*v,a+(d-cc)*u+(cc-a)*v)

def station(t,s):
    s=dict(s);s['ground_m']=float(t.sample(s['lon'],s['lat']));s['eye_absolute_m']=s['ground_m']+2
    s['azimuth_deg']=bearing(s,LOCK['target']);s['target_distance_m']=distance(s,LOCK['target'])
    s['target_angle_deg']=float(elevation(s['target_distance_m'],LOCK['target']['height_m'],s['eye_absolute_m']))
    return s

def masks(cache,p):
    result={}
    for kind,source in LOCK['masks'].items():
        with rasterio.open(Path(cache)/source['url'].split('/')[-1]) as ds:
            x,y=ds.transform*(.5,.5);c=(p['lon']-x)/ds.transform.a;r=(p['lat']-y)/ds.transform.e
            cc,rr=int(np.floor(c)),int(np.floor(r));v=ds.read(1,window=rasterio.windows.Window(cc,rr,2,2))
            result[kind]=dict(rows=[rr,rr+1],cols=[cc,cc+1],values=v.tolist(),weights=[[(1-(r-rr))*(1-(c-cc)),(1-(r-rr))*(c-cc)],[(r-rr)*(1-(c-cc)),(r-rr)*(c-cc)]])
    source=LOCK['sources'][1]
    with rasterio.open(Path(cache)/source['url'].split('/')[-1]) as ds:
        cells=ds.read(1,window=rasterio.windows.Window(cc,rr,2,2))
        result['DEM']=dict(values=cells.tolist(),sample_m=float(np.sum(cells*np.array(result['FLM']['weights']))))
    return result

def run(cache,out):
    started=time.monotonic();out=Path(out).resolve();cache=Path(cache).resolve()
    if out.is_relative_to(ROOT) or cache.is_relative_to(ROOT):raise ValueError('external output/cache required')
    out.mkdir(parents=True,exist_ok=True)
    for path,expected in LOCK['scene_files'].items():
        if digest(ROOT/path)!=expected:raise ValueError('Cannot reproduce locked scene: '+path)
    identity=[]
    for x in [*LOCK['sources'],*LOCK['masks'].values()]:
        p=cache/x['url'].split('/')[-1]
        if digest(p)!=x['sha256']:raise ValueError('Cannot reproduce locked source: '+str(p))
        identity.append(dict(url=x['url'],sha256=digest(p),bytes=p.stat().st_size))
    t=Terrain(cache);ss={k:station(t,s) for k,s in LOCK['stations'].items()};A,B=ss.values()
    report=dict(inputs=identity,stations=ss,separation_m=distance(A,B),heading_change_deg=B['azimuth_deg']-A['azimuth_deg'])
    offsets=np.round(np.arange(-30,30.001,.1),5);rows=[]
    for key,s in ss.items():
        for off in offsets:
            r=horizon(t,s,s['azimuth_deg']+off);rows.append(dict(station=key,offset_deg=float(off),**r))
    with open(out/'horizons.csv','w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    report['scene_horizon_errors']={}
    for key in ss:
        raw=gzip.decompress((ROOT/'public/namcha'/f'{key}.bin.gz').read_bytes())
        _,cols,n,low,high,q=struct.unpack_from('<4sIIfff',raw)
        idx=np.frombuffer(raw,'<u4',cols+1,24);top=np.frombuffer(raw,'<u2',n,24+4*(cols+1))
        errors=[dict(offset_deg=x['offset_deg'],scene_minus_refined_deg=float(low+q*top[int(idx[round((x['offset_deg']+30)/.05)+1]-1)]-x['angle_deg'])) for x in rows if x['station']==key]
        report['scene_horizon_errors'][key]=dict(min=min(errors,key=lambda x:x['scene_minus_refined_deg']),max=max(errors,key=lambda x:x['scene_minus_refined_deg']))
    report['directions']={}
    for key,s in ss.items():
        report['directions'][key]=[]
        for off in [0,2,5,8,9,10,11,12,15,20,25]:
            az=s['azimuth_deg']+off;r=horizon(t,s,az)
            report['directions'][key].append(dict(offset_deg=off,horizon=r,scene=scene_upper(key,off),first_hits={str(a):first_hit(t,s,az,a) for a in [5,9,10,11,12,14]}))
    report['fixed_bearings']=[]
    for off in [0,5,8,9,10,11,12,15,20]:
        az=A['azimuth_deg']+off
        report['fixed_bearings'].append(dict(azimuth_deg=az,offset_from_A_deg=off,A=horizon(t,A,az),B=horizon(t,B,az)))
    # Two identifiable points, kept at identical geographic coordinates across observers.
    near=horizon(t,A,A['azimuth_deg']+10);far=horizon(t,B,B['azimuth_deg']+10)
    report['targets']={'near_A10':near,'far_B10':far,'proxy_endpoint':LOCK['target']}
    report['target_roles']={'near_A10':'sampled-control-endpoint-sensitive','far_B10':'sampled-control-endpoint-sensitive'}
    report['targets']['near_front_A10']=first_hit(t,A,A['azimuth_deg']+10,near['angle_deg']-.5)
    report['targets']['far_front_B10']=first_hit(t,B,B['azimuth_deg']+10,far['angle_deg']-.05)
    for off in [5,10,15,20]:
        for key,s in ss.items():
            az=s['azimuth_deg']+off;hh=horizon(t,s,az);hit=first_hit(t,s,az,hh['angle_deg']-.5)
            if hit:report['targets'][f'{key}_slope{off}']=hit
    report['sampling']=[]
    for key,s in ss.items():
        az=s['azimuth_deg']+10
        for step in [.25,.5,1,2,5]:
            for phase in [0,step/2]:
                report['sampling'].append(dict(station=key,step_m=step,phase_m=phase,**horizon(t,s,az,ranges(step,phase))))
        for mode in ['triangle','nearest']:
            alt=Alternate(t,mode);s2=station(alt,s)
            report['sampling'].append(dict(station=key,interpolation=mode,eye_absolute_m=s2['eye_absolute_m'],**horizon(alt,s2,az)))
    report['evolution']=[]
    for f in [0,.0625,.125,.15625,.1875,.21875,.25,.375,.5,.625,.75,.875,1]:
        # Short geodesic segment, not a surveyed accessible path.
        lo,la=forward(A['lon'],A['lat'],bearing(A,B),distance(A,B)*f)
        s=station(t,dict(lon=float(lo),lat=float(la)));az=s['azimuth_deg']+10
        q=dict(fraction=float(f),**s)
        q['relative10']=horizon(t,s,az)
        q['fixed_A10']=horizon(t,s,A['azimuth_deg']+10)
        q['fixed_A_height_valid']=A['eye_absolute_m']>s['ground_m']
        q['fixed_A_height']=horizon(t,s,A['azimuth_deg']+10,E=A['eye_absolute_m']) if q['fixed_A_height_valid'] else None
        q['fixed_B_height']=horizon(t,s,A['azimuth_deg']+10,E=B['eye_absolute_m'])
        front=report['targets']['far_front_B10']
        q['far_target_angle_deg']=float(elevation(distance(s,front),front['height_m'],s['eye_absolute_m']))
        # Explicit interior-only diagnostic, NOT a full target visibility classification.
        D=distance(s,front);azf=bearing(s,front);d=np.unique(np.r_[ranges()[ranges()<D-1],D-1])
        q['far_front_interior1m_angular_margin_deg']=q['far_target_angle_deg']-horizon(t,s,azf,d)['angle_deg']
        report['evolution'].append(q)
    report['eye_height_controls']=[]
    for key,s in ss.items():
        for E in [A['eye_absolute_m'],B['eye_absolute_m'],s['ground_m']+1,s['ground_m']+3]:
            valid=E>s['ground_m']
            report['eye_height_controls'].append(dict(station=key,eye_absolute_m=E,above_surface=valid,relative10=horizon(t,s,s['azimuth_deg']+10,E=E) if valid else None,fixed_A10=horizon(t,s,A['azimuth_deg']+10,E=E) if valid else None))
    report['support_masks']={name:masks(cache,p) for name,p in {'A':A,'B':B,**report['targets']}.items()}
    report['position_sensitivity']=[]
    for key,s in ss.items():
        for az in [0,90,180,270]:
            lo,la=forward(s['lon'],s['lat'],az,5);q=station(t,dict(lon=float(lo),lat=float(la)))
            report['position_sensitivity'].append(dict(station=key,offset_bearing_deg=az,offset_m=5,**q,relative10=horizon(t,q,q['azimuth_deg']+10)))
    # Compact ray profiles: preserve exact controls + 5m near / 50m far for illustration only.
    profiles=[]
    for key,s in ss.items():
        d=np.unique(np.r_[np.arange(.5,501,.5),np.arange(505,4001,5),np.arange(4050,45001,50),report['targets']['near_A10']['distance_m'],report['targets']['far_B10']['distance_m']])
        d,h,e,lo,la=trace(t,s,s['azimuth_deg']+10,d)
        profiles.extend(dict(station=key,distance_m=float(a),height_m=float(b),angle_deg=float(c)) for a,b,c in zip(d,h,e))
    with open(out/'profiles10.csv','w') as f:
        w=csv.DictWriter(f,fieldnames=list(profiles[0]));w.writeheader();w.writerows(profiles)
    report['seconds']=time.monotonic()-started
    write(out/'results.json',report)
    print(json.dumps({k:report[k] for k in ['separation_m','heading_change_deg','seconds']}),flush=True)
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--cache',required=True);p.add_argument('--out',required=True);a=p.parse_args();run(a.cache,a.out)
