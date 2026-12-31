"""Bounded polar search, not a proof of a continuous global optimum."""
import argparse
import csv
from pathlib import Path
import time
import numpy as np
from terrain import Terrain, fetch, forward, slope, write_json


def ray(terrain, lon, lat, eye=2., step=2., k=0., ignore=0., peak_delta=0.):
    # This chain uses spherical haversine/inverse, separate from polar scan indices.
    s=terrain.summit
    p1,p2=np.deg2rad([s['lat'],lat]); dl=np.deg2rad(lon-s['lon'])
    from terrain import R
    dist=2*R*np.arcsin(np.sqrt(np.sin((p2-p1)/2)**2+np.cos(p1)*np.cos(p2)*np.sin(dl/2)**2))
    az=np.rad2deg(np.arctan2(np.sin(dl)*np.cos(p2),np.cos(p1)*np.sin(p2)-np.sin(p1)*np.cos(p2)*np.cos(dl)))%360
    d=np.unique(np.r_[.25,.5,1.,np.arange(step,dist,step)])
    d=np.r_[d[d<dist-1e-5],dist]
    lo,la=forward(s['lon'],s['lat'],az,d)
    h=terrain.sample(lo,la)
    H=s['height_m']+peak_delta
    observer_h=float(terrain.sample(lon,lat))+eye
    a=slope(dist,observer_h,H,k)
    interior=(d<dist-1e-5)&(d>=ignore)
    residual=(a-slope(d,h,H,k))*(6371008.8/(1-k)+h)*np.sin(d/(6371008.8/(1-k)))
    idx=np.flatnonzero(interior)[np.argmin(residual[interior])]
    # Central clearance is diagnostic, not a replacement for full-ray visibility.
    central=(d>.05*dist)&(d<.95*dist)
    return dict(distance_m=float(dist),bearing_deg=float(az),visible=bool(np.min(residual[interior])>=-1e-6),
                min_clearance_m=float(residual[idx]),bottleneck_from_peak_m=float(d[idx]),
                central_clearance_m=float(np.min(residual[central])),
                ground_m=observer_h-eye,drop_m=H-(observer_h-eye),
                lon=float(lon),lat=float(lat)), (d,h,residual)


def perturb(terrain,lon,lat,step=10.):
    trials=[]
    # Centre + eight 30m destinations; each eye is 1m above its own DSM surface.
    for az in [None,*range(0,360,45)]:
        lo,la=(lon,lat) if az is None else forward(lon,lat,az,30.)
        r,_=ray(terrain,float(lo),float(la),eye=1.,step=step)
        trials.append(dict(offset_bearing_deg=az,**r))
        if not r['visible']:
            return False,trials
    return True,trials


def scan(t, az_offset, radial_offset):
    s=t.summit
    ds=np.unique(np.r_[.25,.5,1,2,5,np.arange(10,40000.01,10),
                       np.arange(1000+radial_offset,40000.01,100)])
    targets=np.isclose((ds-1000-radial_offset)%100,0)&(ds>=1000)
    records=[]; counts={'sampled':0,'visible':0,'legacy_only':0}
    for az in np.arange(0,360,.25)+az_offset:
        lo,la=forward(s['lon'],s['lat'],az,ds)
        h=t.sample(lo,la)
        terrain_sl=slope(ds,h,s['height_m'])
        horizon=np.maximum.accumulate(terrain_sl)
        legacy=np.maximum.accumulate(np.where(ds>=500,terrain_sl,-np.inf))
        a=slope(ds,h+2,s['height_m'])
        vis=a>=horizon-1e-12
        lv=a>=legacy-1e-12
        ix=np.flatnonzero(targets)
        records.append(np.column_stack([ds[ix],np.full(len(ix),az),lo[ix],la[ix],h[ix],vis[ix],lv[ix]]))
        counts['sampled']+=len(ix);counts['visible']+=int(vis[ix].sum())
        counts['legacy_only']+=int((lv[ix]&~vis[ix]).sum())
    return np.concatenate(records),counts


def main():
    p=argparse.ArgumentParser();p.add_argument('--cache',required=True);p.add_argument('--out',required=True)
    p.add_argument('--lock'); p.add_argument('--target',choices=['native','geonames7782','wiki7782','native7782'],default='native'); args=p.parse_args()
    out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    start=time.monotonic()
    import json
    lock=Path(args.lock) if args.lock else out/'manifest.json'
    expected=json.loads(lock.read_text())['sources'] if lock.exists() else None
    sources=fetch(args.cache,expected); t=Terrain(args.cache)
    native_summit=dict(t.summit)
    if args.target=='geonames7782':t.summit=dict(lon=95.05483,lat=29.63144,height_m=7782.)
    if args.target=='wiki7782':t.summit=dict(lon=95.05583,lat=29.62917,height_m=7782.)
    if args.target=='native7782':t.summit.update(height_m=7782.)
    t.summit['endpoint_scenario']=args.target
    t.summit['surface_at_endpoint_m']=float(t.sample(t.summit['lon'],t.summit['lat']))
    print('summit',t.summit,flush=True)
    primary,c1=scan(t,0,0); shifted,c2=scan(t,.125,50)
    a=np.concatenate([primary,shifted]); visible=a[:,5]>0
    curves=[]; selected={}; checked=0; robust_checked=0
    for band in range(1,40):
        mask=((a[:,0]>=1000) if band==1 else (a[:,0]>band*1000))&(a[:,0]<=(band+1)*1000)
        order=np.flatnonzero(mask&visible);order=order[np.argsort(a[order,4],kind='stable')]
        simple=None;stable=None;trials=[];ntry=0
        for idx in order[:400]:
            v=a[idx]; r,_=ray(t,v[2],v[3],step=2.)
            checked+=1
            if not r['visible']:
                continue
            if simple is None: simple=r
            good,probes=perturb(t,v[2],v[3]);ntry+=1;robust_checked+=1
            if good:
                # Fine check every probe, not only the successful centre.
                good,probes=perturb(t,v[2],v[3],step=2.)
            if good: stable=r;trials=probes;break
        raw=a[mask][np.argmin(a[mask,4])]
        prim=primary[((primary[:,0]>=1000) if band==1 else (primary[:,0]>band*1000))&(primary[:,0]<=(band+1)*1000)&(primary[:,5]>0)]
        coarse_drop=None if not len(prim) else t.summit['height_m']-float(prim[:,4].min())
        curves.append(dict(band_start_km=band,band_end_km=band+1,sampled_count=int(mask.sum()),
            visible_candidates=int((mask&visible).sum()),terrain_only_drop_m=t.summit['height_m']-float(raw[4]),
            primary_coarse_drop_m=coarse_drop,line=simple,stencil=stable,
            stencil_candidates_tested=ntry,search_cap=400,
            stencil_search_exhausted=bool(stable is None and len(order)>400)))
        print('band',band,'line',None if simple is None else round(simple['drop_m'],1),'stencil',None if stable is None else round(stable['drop_m'],1),'tries',ntry,flush=True)
    for key in ('line','stencil'):
        best=None
        for c in curves:
            v=c[key]
            if v and (best is None or v['drop_m']>best['drop_m']): best=v
            c['radius_'+key]=best
    for name,kind in [('max_line','line'),('max_stencil','stencil')]:
        selected[name]=max((c[kind] for c in curves if c[kind]),key=lambda x:x['drop_m'])
    # The endpoints of a large band change; a western short-distance comparison.
    jumps=sorted(range(1,len(curves)),key=lambda i:abs(curves[i]['line']['drop_m']-curves[i-1]['line']['drop_m']),reverse=True)
    for i in jumps[:2]:
        selected[f'jump_{i+1}_before']=curves[i-1]['line'];selected[f'jump_{i+1}_after']=curves[i]['line']
    for name,mask in [('west_8_12km',(a[:,1]>=225)&(a[:,1]<=315)&(a[:,0]>=8000)&(a[:,0]<=12000)),
                      ('east_32_34km',(a[:,1]>=90)&(a[:,1]<=120)&(a[:,0]>=32000)&(a[:,0]<=34000)),
                      ('terrain_low_40km',np.ones(len(a),bool)),
                      ('legacy_false',(a[:,6]>0)&~visible)]:
        candidates=a[mask if name in ('terrain_low_40km','legacy_false') else mask&visible]
        if len(candidates):
            v=candidates[np.argmin(candidates[:,4])]
            selected[name]=ray(t,v[2],v[3],step=2.)[0]
    cases={}
    for name,r in selected.items():
        r,profile=ray(t,r['lon'],r['lat'],step=1.)
        ok,probes=perturb(t,r['lon'],r['lat'],step=2.)
        r.update(stencil_pass=ok,stencil_trials=probes)
        r['sensitivity']=[]
        for step in [20.,10.,5.,2.,1.]:
            q,_=ray(t,r['lon'],r['lat'],step=step)
            r['sensitivity'].append(dict(step_m=step,**q))
        for k in [0.,.13,.2]:
            q,_=ray(t,r['lon'],r['lat'],step=1.,k=k)
            r.setdefault('refraction',[]).append(dict(k=k,**q))
        for delta in [-20.,20.,7782-t.summit['height_m']]:
            q,_=ray(t,r['lon'],r['lat'],step=1.,peak_delta=delta)
            r.setdefault('target_height_sensitivity',[]).append(dict(peak_delta_m=delta,**q))
        legacy,_=ray(t,r['lon'],r['lat'],step=1.,ignore=500.)
        r['ignore_500m_visible']=legacy['visible']
        d,h,clear=profile
        central=(d>.05*r['distance_m'])&(d<.95*r['distance_m'])
        r['central_uniform_terrain_raise_tests']=[dict(raise_m=e,central_only_pass=bool(np.min(clear[central])>=e)) for e in [5,10,20]]
        # End-anchored smooth positive terrain error, maximum amplitude E at midpoint.
        taper=4*(d/r['distance_m'])*(1-d/r['distance_m'])
        interior=(d>0)&(d<r['distance_m']-1e-5)
        r['tapered_terrain_raise_tests']=[dict(max_raise_m=e,pass_test=bool(np.min((clear-e*taper)[interior])>=-1e-6)) for e in [5,10,20]]
        ix=np.unique(np.r_[0,np.arange(0,len(d),10),len(d)-1,np.flatnonzero(interior)[np.argmin(clear[interior])]]).astype(int)
        with open(out/(name+'_profile.csv'),'w') as f:
            f.write('from_peak_m,terrain_m,los_clearance_m\n')
            for j in ix:f.write(f'{d[j]:.3f},{h[j]:.3f},{clear[j]:.6f}\n')
        cases[name]=r
    write_json(out/'curves.json',curves);write_json(out/'cases.json',cases)
    manifest=dict(sources=sources,source_metadata=t.source_metadata,summit=t.summit,native_surface_max=native_summit,
        crop_shape=list(t.a.shape),crop_origin_pixel_center=[t.lon0,t.lat0],crop_step=[t.dx,t.dy],
        scan_primary=c1,scan_shifted=c2,ray_candidates_checked=checked,stencil_candidates_checked=robust_checked,
        elapsed_seconds=round(time.monotonic()-start,3),sampling=dict(bands='[1,2], (2,3], ..., (39,40] km; radius curves maximize over [1,R] only',azimuth_step_deg=.25,
        radial_candidate_step_m=100,terrain_step_m=10,shifted_azimuth_deg=.125,shifted_radial_m=50,
        radial_range_m=[1000,40000],eye_m=2,stencil_offset_m=30,stencil_eye_m=1,earth_radius_m=6371008.8,k=0))
    write_json(out/'manifest.json',manifest)
    np.savez_compressed(Path(args.cache)/'scan.npz',a=a)
    print('finished',manifest['elapsed_seconds'],flush=True)

if __name__=='__main__':main()
