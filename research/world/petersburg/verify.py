"""Standard-library independent geometry and input checks. Never rewrites evidence.
--out FILE optionally records this execution. Does not import compute.py.
"""
import argparse,array,datetime,gzip,hashlib,json,math,re,sys
from pathlib import Path
from html.parser import HTMLParser

P=Path(__file__).resolve().parent
R=6371008.8

def require(ok,message):
    if not ok:raise ValueError(message)

def close(a,b,tol,label):
    require(abs(a-b)<=tol,f'{label}: {a} != {b}')

def dot(a,b):return sum(x*y for x,y in zip(a,b))

def basis(cam):
    p,l=map(math.radians,cam)
    return ([math.cos(p)*math.cos(l),math.cos(p)*math.sin(l),math.sin(p)],
            [-math.sin(l),math.cos(l),0],
            [-math.sin(p)*math.cos(l),-math.sin(p)*math.sin(l),math.cos(p)])

def unit_at(cam,az,d):
    c,e,n=basis(cam);a=math.radians(az);t=d/R
    return [c[i]*math.cos(t)+(n[i]*math.cos(a)+e[i]*math.sin(a))*math.sin(t) for i in range(3)]

def ll(v):return math.degrees(math.atan2(v[2],math.hypot(v[0],v[1]))),math.degrees(math.atan2(v[1],v[0]))

def angle(cam,eye,v,h):
    c,e,n=basis(cam);q=[(R+h)*v[i]-(R+eye)*c[i] for i in range(3)]
    return math.degrees(math.atan2(dot(q,c),math.hypot(dot(q,e),dot(q,n))))

class Links(HTMLParser):
    def __init__(self):super().__init__();self.paths=[]
    def handle_starttag(self,tag,attrs):
        d=dict(attrs)
        for k in ['href','src']:
            if k in d:self.paths.append(d[k])

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path);ap.add_argument('--terrain-dir',type=Path,required=True);args=ap.parse_args()
    m=json.loads((P/'terrain.json').read_text());c=json.loads((P/'comparison.json').read_text());cont=json.loads((P/'contours.json').read_text());profiles=json.loads((P/'profiles.json').read_text());s=json.loads((P/'sources.json').read_text())
    raw=gzip.decompress((args.terrain_dir/'terrain.i16.gz').read_bytes());require(hashlib.sha256(raw).hexdigest()==m['grid_sha256'],'grid hash')
    grid=array.array('h');grid.frombytes(raw)
    if sys.byteorder!='little':grid.byteswap()
    require(len(grid)==m['width']*m['height'],'grid length')
    def height(v):
        lat,lon=ll(v);u=(lon-m['lon0'])/m['dx'];w=(m['lat0']-lat)/m['dy'];x,y=math.floor(u),math.floor(w);u-=x;w-=y
        require(0<=x<m['width']-1 and 0<=y<m['height']-1,'outside grid')
        at=lambda row,col:grid[row*m['width']+col]
        north=at(y,x)+(at(y,x+1)-at(y,x))*u;south=at(y+1,x)+(at(y+1,x+1)-at(y+1,x))*u
        return north+(south-north)*w
    cam=c['conditions']['camera'];eye=c['conditions']['eye_altitude_m'];count=0;max_h_error=0;max_angle_error=0
    # All retained dominant points and all full profiles; this verifies point
    # identity and projection, not unsampled maxima between the scan rays.
    for i,az in enumerate(cont['azimuth_deg']):
        for layer in cont['layers']:
            d=layer['distance_m'][i];v=unit_at(cam,az,d);h=height(v);a=angle(cam,eye,v,h)
            he=abs(h-layer['height_m'][i]);ae=abs(a-layer['elevation_deg'][i]);max_h_error=max(max_h_error,he);max_angle_error=max(max_angle_error,ae)
            close(h,layer['height_m'][i],1e-5,'dominant point height');close(a,layer['elevation_deg'][i],1e-7,'dominant point angle');count+=1
    pc=0
    for q in [profiles['proxy_direction'],*profiles['side_directions']]:
        for d,h0,a0 in zip(q['distance_m'],q['height_m'],q['elevation_deg']):
            v=unit_at(cam,q['azimuth_deg'],d);h=height(v);a=angle(cam,eye,v,h)
            close(h,h0,1e-5,'profile height');close(a,a0,1e-7,'profile angle');pc+=1
    proxy=c['proxy'];pv=basis(proxy['coordinate'])[0];cv=basis(cam)[0]
    dist=R*math.atan2(math.sqrt(sum((pv[(i+1)%3]*cv[(i+2)%3]-pv[(i+2)%3]*cv[(i+1)%3])**2 for i in range(3))),dot(pv,cv))
    close(dist,proxy['distance_m'],1e-5,'proxy distance');close(angle(cam,eye,pv,proxy['height_m']),proxy['elevation_deg'],1e-7,'proxy angle')
    sensitivity_checks=[]
    for t in c['sensitivities']:
        cam2=t['camera'];eye2=t['eye_m'];az=t['proxy_azimuth_deg'];d=t['proxy_distance_m']
        # Full forward segment with the same explicit excluded final 1 km.
        amax=max(angle(cam2,eye2,(v:=unit_at(cam2,az,x)),height(v)) for x in range(1000,60001,100) if x<d-1000)
        close(amax,t['fore_max_deg'],1e-7,'sensitivity foreground');close(angle(cam2,eye2,pv,proxy['height_m']),t['proxy_elevation_deg'],1e-7,'sensitivity target')
        sensitivity_checks.append(t['label'])
    f=c['fov'];close(math.degrees(2*math.atan(24/800)),f['portrait_400mm_24mm_width_deg'],1e-12,'portrait fov')
    close(math.degrees(2*math.atan(36/190)),f['landscape_95mm_36mm_width_deg'],1e-12,'wide fov')
    full_height=2*math.tan(math.radians(30))*2/3
    close(math.tan(math.radians(proxy['elevation_deg']))/full_height,f['proxy_above_horizon_fraction_60deg_3to2'],1e-12,'wide frame fraction')
    # Map vertices, not a fitted position or a photographic building identity.
    harbor=json.loads((P/'harbor-map.json').read_text());ranges=[]
    for pos in harbor['feature']['geometry'][:-1]:
        v=basis(pos)[0];ranges.append(R*math.acos(max(-1,min(1,dot(v,cv)))))
    close(min(ranges),harbor['feature']['vertex_distance_range_m'][0],.001,'harbor near');close(max(ranges),harbor['feature']['vertex_distance_range_m'][1],.001,'harbor far')
    report=dict(passed=True,executed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),python=sys.version.split()[0],terrain_grid_sha256=m['grid_sha256'],independent_method='3D unit-vector destination + Cartesian ECEF/ENU angles + scalar bilinear interpolation; no compute import',dominant_points=count,profile_points=pc,dominant_max_height_difference_m=max_h_error,dominant_max_angle_difference_deg=max_angle_error,sensitivity_checks=sensitivity_checks,photo_hashes='excluded; use optional article4 --with-photos',harbor_vertex_distances_m=[min(ranges),max(ranges)],limits='Same retained DSM and radius, not independent terrain truth. Checks discrete points/profiles; no continuous visibility or camera validation.')
    if args.out:
        if args.out.exists():raise FileExistsError(args.out)
        args.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
