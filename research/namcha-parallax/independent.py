"""Independent uncropped native sampling + ECEF/ENU and WGS84 geodesic checks.
No import from probe.py, terrain.py or scene geometry. Same DSM is NOT truth validation.
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
from pyproj import Geod
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'research/namcha'))
from independent import Native, ecef
# Executed as a script: this file is __main__, imported independent is the prior native sampler.
G=Geod(ellps='WGS84');R=6371008.8

def sphere_xyz(lon,lat,h):
    l,p=np.deg2rad(lon),np.deg2rad(lat)
    return np.stack([(R+h)*np.cos(p)*np.cos(l),(R+h)*np.cos(p)*np.sin(l),(R+h)*np.sin(p)],axis=-1)
def frame(lon,lat):
    l,p=np.deg2rad(lon),np.deg2rad(lat)
    return np.array([-np.sin(l),np.cos(l),0]),np.array([-np.sin(p)*np.cos(l),-np.sin(p)*np.sin(l),np.cos(p)]),np.array([np.cos(p)*np.cos(l),np.cos(p)*np.sin(l),np.sin(p)])
def angles(O,P,lon,lat):
    east,north,up=frame(lon,lat);v=P-O
    return np.rad2deg(np.arctan2(v@up,np.hypot(v@east,v@north)))
def common(src,s,target,ellipsoid):
    lon,lat=s['lon'],s['lat'];tl,tp=target['lon'],target['lat'];H=target['height_m']
    az,_,D=G.inv(lon,lat,tl,tp)
    if not ellipsoid:
        l,p,q=np.deg2rad([tl-lon,lat,tp]);az=np.rad2deg(np.arctan2(np.sin(l)*np.cos(q),np.cos(p)*np.sin(q)-np.sin(p)*np.cos(q)*np.cos(l)))
        D=2*R*np.arcsin(np.sqrt(np.sin((q-p)/2)**2+np.cos(p)*np.cos(q)*np.sin(l/2)**2))
    def coordinates(d):
        if ellipsoid:
            lo,la,_=G.fwd(np.full_like(d,lon),np.full_like(d,lat),np.full_like(d,az),d)
            return lo,la
        east,north,up=frame(lon,lat);tangent=east*np.sin(np.deg2rad(az))+north*np.cos(np.deg2rad(az))
        unit=np.cos(d[:,None]/R)*up+np.sin(d[:,None]/R)*tangent
        return np.rad2deg(np.arctan2(unit[:,1],unit[:,0])),np.rad2deg(np.arctan2(unit[:,2],np.hypot(unit[:,0],unit[:,1])))
    # Terminal offsets span 10 micrometres to 1m, including review's 3mm witness.
    offsets=np.unique(np.r_[np.geomspace(1e-5,1,1025),.003])
    d=np.unique(np.r_[.25,.5,np.arange(1,min(1000,D),.5),np.arange(1000,D,1),D-offsets]);d=d[(d>0)&(d<D-1e-6)]
    # Include each native-grid crossing in the final metre, independently indexed.
    ends=np.array([max(0,D-1),D]);lo,la=coordinates(ends)
    for values,origin,spacing,axis in [(lo,src.origin[0],src.dx,0),(la,src.origin[1],src.dy,1)]:
        a,b=(values-origin)/spacing
        for index in range(int(np.ceil(min(a,b))),int(np.floor(max(a,b)))+1):
            left,right=ends
            for _ in range(45):
                mid=(left+right)/2;value=(coordinates(np.array([mid]))[axis][0]-origin)/spacing
                if (value<index)==(a<b):left=mid
                else:right=mid
            crossing=(left+right)/2
            if crossing<D-1e-6:d=np.r_[d,crossing]
    d=np.unique(d);lo,la=coordinates(d)
    xyz=ecef if ellipsoid else sphere_xyz
    O=xyz(lon,lat,float(src.heights(lon,lat))+2);T=xyz(tl,tp,H);P=xyz(lo,la,src.heights(lo,la))
    v=T-O;tau=((P-O)@v)/(v@v);L=O+tau[:,None]*v
    l,p=np.deg2rad(lo),np.deg2rad(la);up=np.stack([np.cos(p)*np.cos(l),np.cos(p)*np.sin(l),np.sin(p)],axis=-1)
    clear=np.sum((L-P)*up,axis=1);j=int(clear.argmin());interior=(d>30)&(d<D-30)
    jj=int(np.flatnonzero(interior)[np.argmin(clear[interior])]) if interior.any() else j
    first=np.flatnonzero(clear<0)
    return dict(geometry='WGS84' if ellipsoid else 'sphere-ECEF',distance_m=float(D),azimuth_deg=float(az%360),target_angle_deg=float(angles(O,T,lon,lat)),visible=bool(clear[j]>=-1e-5),min_clearance_m=float(clear[j]),control_distance_m=float(d[j]),control_lon=float(lo[j]),control_lat=float(la[j]),terminal_min_clearance_m=float(clear[d>D-1].min()),terminal_offsets_m=[1e-5,1.0],native_terminal_grid_crossings_included=True,interior30_clearance_m=float(clear[jj]),first_negative_sample_m=float(d[first[0]]) if len(first) else None)

def run(cache,out):
    out=Path(out);r=json.loads((out/'results.json').read_text());src=Native(cache);checks=[]
    for key,s in r['stations'].items():
        if abs(float(src.heights(s['lon'],s['lat']))-s['ground_m'])>1e-6:raise AssertionError('independent eye sample mismatch')
        for name,p in r['targets'].items():
            a=common(src,s,p,False);b=common(src,s,p,True)
            checks.append(dict(station=key,target=name,sphere=a,WGS84=b,endpoint_sensitive=r['target_roles'].get(name)=='sampled-control-endpoint-sensitive',classification_agreement=a['visible']==b['visible']))
        # Independent ECEF angle of every saved key horizon, at the exact saved geographic point.
        O=sphere_xyz(s['lon'],s['lat'],s['eye_absolute_m'])
        for d in r['directions'][key]:
            h=d['horizon'];P=sphere_xyz(h['lon'],h['lat'],float(src.heights(h['lon'],h['lat'])))
            err=float(angles(O,P,s['lon'],s['lat']))-h['angle_deg']
            if abs(err)>1e-6:raise AssertionError('ECEF angle mismatch')
            d['independent_sphere_angle_error_deg']=err
            for angle,hit in d['first_hits'].items():
                if hit:
                    P=sphere_xyz(hit['lon'],hit['lat'],float(src.heights(hit['lon'],hit['lat'])))
                    if abs(float(angles(O,P,s['lon'],s['lat']))-float(angle))>1e-6:raise AssertionError('first-hit ECEF angle mismatch')
    value=dict(common_targets=checks,max_sphere_angle_error_deg=max(abs(q['independent_sphere_angle_error_deg']) for ds in r['directions'].values() for q in ds),note='Orthometric heights approximated as ellipsoid heights; no geoid correction, no second DEM. Terminal samples 1m to 10 micrometres before target plus native grid crossings; interior30 excludes 30m at both ends.')
    (out/'independent.json').write_text(json.dumps(value,indent=2)+'\n')
    print(json.dumps(value,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--cache',required=True);p.add_argument('--out',required=True);a=p.parse_args();run(a.cache,a.out)
