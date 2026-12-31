"""Bounded native-DSM angular surface rendering, no invented summit. Run remote, one thread.
python build_scene.py --cache <external dir> --out <external dir>
"""
import argparse, gzip, hashlib, json, sys, time, struct
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'research/namcha'))
from terrain import Terrain, fetch, forward, R
from compute import ray

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,v): Path(p).write_text(json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n')
def angle(d,h,eye):
    return np.rad2deg(np.arctan2((R+h)*np.cos(d/R)-(R+eye),(R+h)*np.sin(d/R)))
def bearing(lon,lat,target):
    p,q=np.deg2rad([lat,target['lat']]);dl=np.deg2rad(target['lon']-lon)
    return float(np.rad2deg(np.arctan2(np.sin(dl)*np.cos(q),np.cos(p)*np.sin(q)-np.sin(p)*np.cos(q)*np.cos(dl)))%360)
def normal_light(t,lo,la):
    a=1/3600
    east=(t.sample(lo+a,la)-t.sample(lo-a,la))/(2*a*111195*np.cos(np.deg2rad(la)))
    north=(t.sample(lo,la+a)-t.sample(lo,la-a))/(2*a*111195)
    # Northwest light at 45 degrees. Analytic DSM gradient, no painted relief.
    light=(-east*(-.5)-north*.5+2**-.5)/np.sqrt(east*east+north*north+1)
    return np.rint(255*np.clip(.26+.74*np.maximum(0,light),0,1)).astype('u1')
def encode(t,key,c,eye,out):
    result,(d,h,clear)=ray(t,c['lon'],c['lat'],eye=eye,step=1)
    if abs(result['ground_m']-c['ground_m'])>1e-6 or result['visible']!=c['visible']:
        raise ValueError(f'Original research ray mismatch {key}')
    for field in ['distance_m','drop_m','min_clearance_m']:
        if abs(result[field]-c[field])>1e-5:raise ValueError(f'Research mismatch {key}: {field}')
    E=result['ground_m']+eye; D=result['distance_m']; H=t.summit['height_m'];az=bearing(c['lon'],c['lat'],t.summit)
    offsets=np.linspace(-30,30,1201); low=-12.; high=36.;quantum=.012
    # Include a 1 m central line exactly; other rays are for depiction only.
    regular=np.unique(np.r_[.5,1,2,5,np.arange(10,201,2),np.arange(210,4001,10),np.arange(4020,14001,20),np.arange(14040,45001,40),D])
    runs=[];indices=[0]; skylines=[]
    for i,off in enumerate(offsets):
        if i==600:
            ranges=np.unique(np.r_[D-d[d<D],D,np.arange(D+40,45001,40)])
        else:ranges=regular
        lo,la=forward(c['lon'],c['lat'],az+off,ranges);z=t.sample(lo,la);e=angle(ranges,z,E)
        bins=np.ceil((e-low)/quantum).astype('i4')
        prev=np.r_[0,np.maximum.accumulate(bins[:-1])]
        use=np.flatnonzero((bins>np.maximum(0,prev))&(prev<4000))
        light=normal_light(t,lo[use],la[use])
        for j,l in zip(use,light):runs.append((max(0,min(4000,int(bins[j]))),round(float(ranges[j])),round(float(z[j])),int(l)))
        skylines.append(float(e.max())); indices.append(len(runs))
    # SoA arrays, gzip; browser decodes Uint16 top bin/range/height + Uint8 light.
    runs=np.array(runs,dtype='u2')
    raw=struct.pack('<4sIIfff',b'NMC1',len(offsets),len(runs),low,high,quantum)
    raw+=np.array(indices,dtype='<u4').tobytes()
    for j in range(3):raw+=runs[:,j].astype('<u2').tobytes()
    raw+=runs[:,3].astype('u1').tobytes()
    name=key+'.bin.gz';(out/name).write_bytes(gzip.compress(raw,mtime=0))
    target_angle=float(angle(D,H,E))
    # Control = most elevated surface strictly before target, measured from the eye.
    sd=D-d; angles=angle(sd[:-1],h[:-1],E)
    ci=int(np.argmax(angles));bi=int(np.argmin(clear[:-1]));
    keep={0,len(d)-1,bi,ci}
    for a in np.array_split(np.arange(len(d)),600):
        if len(a):keep.update([int(a[np.argmax(h[a])]),int(a[np.argmin(clear[a])])])
    keep.update(np.flatnonzero(d<60).tolist());keep.update(np.flatnonzero(sd<220).tolist())
    result.update(id=key,eye_m=eye,azimuth_deg=az,target_angle_deg=target_angle,
        control_angle_deg=float(angles[ci]),control_from_eye_m=float(sd[ci]),control_height_m=float(h[ci]),
        control_lon_lat=[float(v) for v in forward(c['lon'],c['lat'],az,sd[ci])],
        bottleneck_from_eye_m=float(sd[bi]),
        surface_file=name,surface_sha256=sha(out/name),surface_bytes=(out/name).stat().st_size,
        profile=[[round(float(D-d[j]),5),round(float(h[j]),5),round(float(clear[j]),7)] for j in sorted(keep,reverse=True)],
        central_skyline_deg=skylines[600],stencil_pass=c.get('stencil_pass'),stencil_trials=c.get('stencil_trials',[]))
    assert abs(result['central_skyline_deg']-max(result['control_angle_deg'],target_angle))<1e-6
    write(out/(key+'.json'),result)
    print(key, len(runs), (out/name).stat().st_size,flush=True)
    return {k:result[k] for k in ['id','surface_file','surface_sha256','surface_bytes']} | dict(detail_sha256=sha(out/(key+'.json')))
def main():
    p=argparse.ArgumentParser();p.add_argument('--cache',required=True);p.add_argument('--out',required=True);a=p.parse_args()
    out=Path(a.out).resolve();out.mkdir(parents=True,exist_ok=True)
    if ROOT==out or ROOT in out.parents:raise ValueError('Output must be external')
    start=time.monotonic();lock=json.loads((ROOT/'scripts/namcha/sources.json').read_text())
    sources=fetch(a.cache,lock['sources']);t=Terrain(a.cache);t.summit=lock['target']
    cs=json.loads((ROOT/'research/namcha/results/cases.json').read_text());stations=[]
    for key in ['max_line','max_stencil','west_8_12km','terrain_low_40km','legacy_false']:
        stations.append(encode(t,key,cs[key],2,out))
    stations.append(encode(t,'north30',cs['max_line']['stencil_trials'][1],1,out))
    curves=json.loads((ROOT/'research/namcha/results/curves.json').read_text())
    # Preserve native point coordinates and both semantics; no cropped-window statistics.
    rows=[{k:c[k] for k in ['band_start_km','band_end_km','line','stencil','radius_line','radius_stencil','terrain_only_drop_m']} for c in curves]
    write(out/'curves.json',rows)
    independent=json.loads((ROOT/'research/namcha/results/independent.json').read_text())
    audit={k:independent[k] for k in ['max_line','max_stencil','west_8_12km','terrain_low_40km','legacy_false']}
    write(out/'independent.json',audit)
    # Honest local context map from same source, approximately 175 m samples; no external map service.
    lo=np.linspace(94.85,95.48,351);la=np.linspace(29.30,29.80,321);xx,yy=np.meshgrid(lo,la)
    zz=t.sample(xx,yy);lights=normal_light(t,xx,yy)
    raw=struct.pack('<II4d',351,321,lo[0],lo[-1],la[0],la[-1])+zz.round().astype('<u2').tobytes()+lights.tobytes()
    (out/'map.bin.gz').write_bytes(gzip.compress(raw,mtime=0))
    write(out/'scene.json',dict(version=1,target=t.summit,sources=lock['sources'],stations=stations,
         projection=dict(type='equal-angle cylindrical',center_elevation_deg=15,offset_deg=[-30,30],elevation_deg=[-12,36],columns=1201,quantum_deg=.012,
                         max_range_m=45000,central_step_m=1,near_step_m=2,far_step_m=40,k=0),
         builder_sha256=sha(__file__),seconds=round(time.monotonic()-start,3),
         map_sha256=sha(out/'map.bin.gz'),curves_sha256=sha(out/'curves.json'),independent_sha256=sha(out/'independent.json')))
    print('seconds',time.monotonic()-start,flush=True)
if __name__=='__main__':main()
