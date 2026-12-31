"""Small post-photo terrain check. Native grid, spherical geometry, no refraction.
--out DIR writes results there; --check compares against retained results.
No fitting of terrain, positions or peak names to the photograph.
"""
import argparse, gzip, hashlib, json, math
from pathlib import Path
import numpy as np

P = Path(__file__).resolve().parent
R = 6371008.8
CAM = [56.811218,-132.968595]
WIDE = [56.810993,-132.968420]
NAME = [57.09111111111111,-132.36944444444444]
META = json.loads((P/'terrain.json').read_text())
GRID = None

def load_grid(directory):
    global GRID
    raw=gzip.decompress((Path(directory)/'terrain.i16.gz').read_bytes())
    if hashlib.sha256(raw).hexdigest()!=META['grid_sha256']:
        raise ValueError('Terrain input hash mismatch')
    GRID=np.frombuffer(raw,dtype='<i2').reshape(META['height'],META['width'])

def inverse(a,b):
    p,q = np.radians([a[0],b[0]])
    dl = math.radians(b[1]-a[1])
    c = 2*math.asin(math.sqrt(math.sin((q-p)/2)**2+math.cos(p)*math.cos(q)*math.sin(dl/2)**2))
    az = math.atan2(math.sin(dl)*math.cos(q),math.cos(p)*math.sin(q)-math.sin(p)*math.cos(q)*math.cos(dl))
    return float(c*R), math.degrees(az)%360

def destination(cam,az,d):
    p,l = np.radians(cam)
    t = np.radians(az)
    c = np.asarray(d)/R
    lat = np.arcsin(np.sin(p)*np.cos(c)+np.cos(p)*np.sin(c)*np.cos(t))
    lon = l+np.arctan2(np.sin(t)*np.sin(c)*np.cos(p),np.cos(c)-np.sin(p)*np.sin(lat))
    return np.degrees(lat),np.degrees(lon)

def sample(lat,lon):
    x = (lon-META['lon0'])/META['dx']
    y = (META['lat0']-lat)/META['dy']
    if np.any(x<0) or np.any(y<0) or np.any(x>=GRID.shape[1]-1) or np.any(y>=GRID.shape[0]-1):
        raise ValueError('Ray outside retained terrain')
    ix,iy = np.floor(x).astype(int),np.floor(y).astype(int)
    u,v = x-ix,y-iy
    return ((1-u)*(1-v)*GRID[iy,ix]+u*(1-v)*GRID[iy,ix+1]
            +(1-u)*v*GRID[iy+1,ix]+u*v*GRID[iy+1,ix+1])

def elevation(h,d,eye):
    return np.degrees(np.arctan2((R+h)*np.cos(d/R)-(R+eye),(R+h)*np.sin(d/R)))

def scan(cam=CAM,eye=10,step=100):
    azs = np.linspace(19.2,79.2,601)
    ds = np.arange(1000,60000+step/2,step)
    lat,lon = destination(cam,azs[:,None],ds[None,:])
    h = sample(lat,lon)
    ang = elevation(h,ds[None,:],eye)
    layers=[]
    for lo,hi in [(1000,25000),(25000,40000),(40000,60001)]:
        ids = np.where((ds>=lo)&(ds<hi))[0]
        best = ids[np.argmax(ang[:,ids],axis=1)]
        layers.append(dict(range_m=[lo,min(hi,60000)],elevation_deg=ang[np.arange(len(azs)),best].tolist(),
                           distance_m=ds[best].tolist(),height_m=h[np.arange(len(azs)),best].tolist()))
    return dict(azimuth_deg=azs.tolist(),layers=layers)

def profile(az,cam=CAM,eye=10,step=100):
    ds = np.arange(1000,60000+step/2,step)
    lat,lon = destination(cam,az,ds)
    h = sample(lat,lon)
    ang = elevation(h,ds,eye)
    return dict(azimuth_deg=az, distance_m=ds.tolist(),height_m=h.tolist(),elevation_deg=ang.tolist())

def run():
    dist,az = inverse(CAM,NAME)
    base=scan()
    # A nearby maximum is a terrain proxy, not certification of the photographed tip.
    lat,lon=np.meshgrid(META['lat0']-np.arange(GRID.shape[0])*META['dy'],META['lon0']+np.arange(GRID.shape[1])*META['dx'],indexing='ij')
    box=(abs(lat-NAME[0])<.012)&(abs(lon-NAME[1])<.018)
    ri,ci=np.unravel_index(np.where(box,GRID,-32768).argmax(),GRID.shape)
    proxy=[float(lat[ri,ci]),float(lon[ri,ci])]
    pd,pa=inverse(CAM,proxy)
    pe=float(elevation(float(GRID[ri,ci]),pd,10))
    prof=profile(pa)
    before=np.array(prof['distance_m'])<pd-1000
    ba=np.array(prof['elevation_deg'])[before]
    bi=int(np.argmax(ba))
    shift=[]
    for label,cam,eye in [('wide_metadata',WIDE,10),('eye_2m',CAM,2),('eye_20m',CAM,20),('north_100m',[CAM[0]+math.degrees(100/R),CAM[1]],10),('east_100m',[CAM[0],CAM[1]+math.degrees(100/(R*math.cos(math.radians(CAM[0]))))],10)]:
        sd,sa=inverse(cam,proxy)
        pp=profile(sa,cam,eye)
        mask=np.array(pp['distance_m'])<sd-1000
        fore=float(np.max(np.array(pp['elevation_deg'])[mask]))
        el=float(elevation(float(GRID[ri,ci]),sd,eye))
        shift.append(dict(label=label,camera=cam,eye_m=eye,proxy_distance_m=sd,proxy_azimuth_deg=sa,proxy_elevation_deg=el,fore_max_deg=fore,proxy_minus_fore_deg=el-fore))
    fine=scan(step=50)
    delta=max(float(np.max(np.abs(np.array(a['elevation_deg'])-np.array(b['elevation_deg'])))) for a,b in zip(base['layers'],fine['layers']))
    fov=lambda s,f:math.degrees(2*math.atan(s/(2*f)))
    result=dict(conditions=dict(radius_m=R,camera=CAM,eye_altitude_m=10,height_datum_assumption='common EGM2008 / sea level; 10 m absolute altitude, not height above local ground; no tide or geoid correction',near_cutoff_m=1000,far_cutoff_m=60000,azimuth_step_deg=.1,radial_step_m=100,refraction=False,interpretation='distance envelopes, not snow/forest classification or continuous visibility'),
                name_reference=dict(coordinate=NAME,distance_m=dist,azimuth_deg=az),
                proxy=dict(coordinate=proxy,height_m=int(GRID[ri,ci]),distance_m=pd,azimuth_deg=pa,elevation_deg=pe,role='native maximum in fixed box +/-0.012 lat, +/-0.018 lon around official approximate feature center; post-photo proxy, not named peak tip',fore_max_before_proxy_minus_1km_deg=float(ba[bi]),fore_distance_m=prof['distance_m'][bi],fore_height_m=prof['height_m'][bi]),
                fov=dict(portrait_400mm_24mm_width_deg=fov(24,400),portrait_400mm_36mm_height_deg=fov(36,400),landscape_95mm_36mm_width_deg=fov(36,95),landscape_95mm_retained_height_deg=fov(36*3096/6720,95),hypothetical_wide_deg=60,hypothetical_wide_3to2_vertical_deg=fov(24,36/(2*math.tan(math.radians(30)))) ,proxy_above_horizon_fraction_60deg_3to2=math.tan(math.radians(pe))/(2*math.tan(math.radians(30))*2/3),proxy_above_fore_fraction_60deg_3to2=(math.tan(math.radians(pe))-math.tan(math.radians(float(ba[bi]))))/(2*math.tan(math.radians(30))*2/3)),
                camera_separation_m=inverse(CAM,WIDE)[0],sensitivities=shift,radial_100_vs_50m_max_layer_difference_deg=delta)
    return {'comparison.json':result,'contours.json':base,'profiles.json':{'proxy_direction':prof,'side_directions':[profile(a) for a in [47.5,50.5,52]]}}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path);ap.add_argument('--check',action='store_true');ap.add_argument('--terrain-dir',type=Path,required=True);args=ap.parse_args()
    load_grid(args.terrain_dir)
    if not args.check and args.out is None:ap.error('use --check or --out DIR')
    for filename,data in run().items():
        b=(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n').encode()
        if args.check:
            if json.loads((P/filename).read_text())!=data:raise ValueError('Rebuild differs: '+filename)
        else:
            args.out.mkdir(parents=True,exist_ok=True)
            target=args.out/filename
            if target.exists():raise FileExistsError(target)
            target.write_bytes(b)
    print('terrain computation checked' if args.check else 'terrain computation written')

if __name__=='__main__':main()
