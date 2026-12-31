"""Two-stage real-settlement scan. No aesthetic score or population exposure model.

GeoNames centroids are reference eyes, not surveyed accessible camera locations.
Finite angular/radial sampling can miss narrow peaks, ridges and nearby blockers.
"""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib,http.client,json,math,os,tempfile,time,urllib.request,urllib.error,zipfile
from pathlib import Path
import numpy as np
from numba import njit,prange
from scipy.ndimage import map_coordinates
from altiora.dem import DEMGrid,_read_geotiff_tile
from altiora.metrics import destination,TargetSector,compute_metrics,wall_metrics,radial_samples
from altiora.peaks import Peak,Viewpoint
from altiora.viewshed import _bilinear_sample,EARTH_RADIUS_M,effective_earth_radius

# Explicit windows, not exhaustive national or mountain-range boundaries.
REGIONS=[
 ('himalaya','喜马拉雅南麓',[(26.4,29.5,79.0,90.5)]),
 ('hengduan','横断山',[(25.,30.5,98.,103.)]),
 ('kpt','喀喇昆仑—帕米尔—天山',[(35.,38.5,72.,77.),(40.,43.5,73.,79.)]),
 ('andes','安第斯', [(-10.,-8.5,-78.3,-77.),(-14.,-12.,-73.,-70.),(-17.5,-15.,-70.,-67.),(-34.,-32.,-71.5,-68.),(-2.,1.,-79.5,-77.)]),
 ('alps','阿尔卑斯',[(45.,48.,6.,15.)]),
 ('caucasus','高加索',[(41.,44.,42.,46.)]),
 ('northamerica','阿拉斯加与北美西部',[(58.,61.5,-137.,-133.),(46.,49.,-123.,-120.),(50.,52.,-117.,-114.)]),
 ('patagonia','巴塔哥尼亚', [(-51.5,-45.,-74.,-71.)]),
 ('japan','日本阿尔卑斯与富士山',[(35.,37.5,136.5,139.5)]),
 ('eastafrica','东非火山', [(-4.,0.,35.,38.),(-2.,0.,28.5,30.5)])]
GEONAMES_URL='https://download.geonames.org/export/dump/cities500.zip'
CACHE=Path(os.environ.get('ALTIORA_CACHE',Path.home()/'.cache/altiora'))
FAR=100000.;NEAR=3000.;HALF=40.


def digest(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def write_json(path,obj):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=path.name+'.',suffix='.part',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as stream:stream.write(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2)+'\n')
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def read_range(url,start,end,etag):
    """Retry a truncated shard, keeping all successful neighbouring shards."""
    for attempt in range(4):
        try:
            request=urllib.request.Request(url,headers={'Range':f'bytes={start}-{end}','If-Match':etag})
            with urllib.request.urlopen(request,timeout=60) as response:
                if response.status!=206 or not response.headers.get('Content-Range','').startswith(f'bytes {start}-{end}/'):
                    raise ValueError('Invalid HTTP range identity')
                value=response.read()
                if len(value)!=end-start+1:raise http.client.IncompleteRead(value,end-start+1-len(value))
                return value
        except urllib.error.HTTPError as exc:
            if exc.code not in (429,500,502,503,504) or attempt==3:raise
        except (OSError,TimeoutError,http.client.IncompleteRead):
            if attempt==3:raise
        time.sleep(2**attempt)


def fetch(url,path):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():return path
    for retry in range(4):
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'Altiora/0.1 (noncommercial geographic research)'})
            connections=int(os.environ.get('ALTIORA_DOWNLOAD_CONNECTIONS','1'))
            if connections>1 and url.endswith('.tif'):
                head=urllib.request.Request(url,method='HEAD',headers={'User-Agent':'Altiora/0.1'})
                with urllib.request.urlopen(head,timeout=30) as response:headers=response.headers;size=int(headers['Content-Length'])
                def part(start):
                    end=min(start+262144,size)-1
                    return read_range(url,start,end,headers['ETag'])
                with ThreadPoolExecutor(max_workers=connections) as pool:data=b''.join(pool.map(part,range(0,size,262144)))
                meta={'url':url,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'etag':headers.get('ETag'),'last_modified':headers.get('Last-Modified'),'retrieved_utc':datetime.now(timezone.utc).isoformat(),'transport':'ETag-conditional 256KiB HTTP ranges'}
            else:
                with urllib.request.urlopen(req,timeout=120) as r:
                    data=r.read();meta={'url':url,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'etag':r.headers.get('ETag'),'last_modified':r.headers.get('Last-Modified'),'retrieved_utc':datetime.now(timezone.utc).isoformat()}
            fd,tmp=tempfile.mkstemp(prefix=path.name+'.',suffix='.part',dir=path.parent)
            try:
                with os.fdopen(fd,'wb') as stream:stream.write(data)
                os.replace(tmp,path)
            finally:
                if os.path.exists(tmp):os.unlink(tmp)
            write_json(path.with_suffix(path.suffix+'.source.json'),meta);return path
        except urllib.error.HTTPError as e:
            if e.code==404:raise
            if retry==3:raise
        except (OSError,TimeoutError,http.client.IncompleteRead):
            if retry==3:raise
        time.sleep(2**retry)


def catalog():
    p=fetch(GEONAMES_URL,CACHE/'geonames/cities500.zip');rows=[]
    with zipfile.ZipFile(p) as z:
        for line in z.read('cities500.txt').decode('utf-8').splitlines():
            a=line.split('\t');lat,lon,pop=float(a[4]),float(a[5]),int(a[14])
            if a[6]!='P' or pop<=0:continue
            for key,zh,boxes in REGIONS:
                if any(s<=lat<=n and w<=lon<=e for s,n,w,e in boxes):
                    rows.append(dict(geonameid=int(a[0]),name=a[1],ascii_name=a[2],lat=lat,lon=lon,population=pop,country=a[8],feature_code=a[7],modified=a[18],region=key));break
    return rows,dict(url=GEONAMES_URL,sha256=digest(p),license='CC BY 4.0',author='GeoNames',license_url='https://creativecommons.org/licenses/by/4.0/',scope='cities500 populated places with positive catalog population within declared windows; administrative seats may have <500 residents; not an exhaustive village census')


def tile_identity(la,lo,res):
    code='10' if res==30 else '30';ns='N' if la>=0 else 'S';ew='E' if lo>=0 else 'W'
    name=f'Copernicus_DSM_COG_{code}_{ns}{abs(la):02d}_00_{ew}{abs(lo):03d}_00_DEM.tif'
    return name,f'https://copernicus-dem-{res}m.s3.amazonaws.com/{name[:-4]}/{name}'


class MissingLandTile(ValueError):
    def __init__(self,name,url):
        self.name=name;self.url=url
        super().__init__('GLO30 missing over land: '+name)


def terrain(bounds,res=90,workers=8,required_tiles=None):
    """Mosaic official tiles on a uniform latitude/longitude pixel-centre grid.

    AWS 404 tiles are documented ocean=0 cells; all other download failures raise.
    Variable longitude spacing is bilinearly resampled; original inputs are pinned.
    """
    s,n,w,e=bounds;step=1/(3600 if res==30 else 1200)
    north=math.ceil(n/step)*step;west=math.floor(w/step)*step
    nr=math.ceil((north-s)/step)+1;nc=math.ceil((e-west)/step)+1
    canvas=np.full((nr,nc),np.nan,np.float32);sources=[]
    coords=[(la,lo) for la in range(math.floor(s),math.floor(n)+1) for lo in range(math.floor(w),math.floor(e)+1) if required_tiles is None or (la,lo) in required_tiles]
    def load(coord):
        la,lo=coord;name,url=tile_identity(la,lo,res);p=CACHE/('dem' if res==30 else 'dem90')/name
        marker=p.with_suffix('.tif.404')
        if marker.exists() and res==90:return la,lo,None,dict(file=name,url=url,status='ocean_404',elevation_fill_m=0)
        try:fetch(url,p)
        except urllib.error.HTTPError as exc:
            if exc.code!=404:raise
            if res==30:
                name90,url90=tile_identity(la,lo,90)
                try:
                    p90=fetch(url90,CACHE/'dem90'/name90)
                    a90=_read_geotiff_tile(p90,preserve_invalid=True)[0]
                    if not np.isfinite(a90).all() or np.max(np.abs(a90))>1:raise MissingLandTile(name,url)
                except urllib.error.HTTPError as e90:
                    if e90.code!=404:raise
            marker.write_text(url+'\n');return la,lo,None,dict(file=name,url=url,status='ocean_404',elevation_fill_m=0)
        metadata=p.with_suffix('.tif.source.json')
        if metadata.exists():
            meta=json.loads(metadata.read_text())
            if meta['sha256']!=digest(p):raise ValueError('Cached DEM differs from download identity: '+name)
        else:
            # Existing shared caches predate this scanner. Authenticate their bytes
            # against the official single-part S3 object ETag before accepting them.
            request=urllib.request.Request(url,method='HEAD')
            with urllib.request.urlopen(request,timeout=30) as response:
                etag=response.headers['ETag'].strip('\"');modified=response.headers.get('Last-Modified')
            with p.open('rb') as stream:md5=hashlib.file_digest(stream,'md5').hexdigest()
            if len(etag)!=32 or md5!=etag:raise ValueError('Unauthenticated shared DEM cache: '+name)
            meta=dict(url=url,sha256=digest(p),bytes=p.stat().st_size,etag=etag,last_modified=modified,transport='existing bytes verified against official S3 MD5 ETag')
            write_json(metadata,meta)
        loaded=_read_geotiff_tile(p,preserve_invalid=True)
        if not np.isfinite(loaded[0]).all() or loaded[0].min() < -1000 or loaded[0].max()>10000:
            raise ValueError('Invalid or nodata heights in official DEM: '+name)
        return la,lo,loaded,dict(file=name,status='downloaded',**meta)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for la,lo,loaded,meta in pool.map(load,coords):
            sources.append(meta)
            r0=max(0,math.ceil((north-(la+1))/step-1e-7));r1=min(nr,math.ceil((north-la)/step-1e-7))
            c0=max(0,math.ceil((lo-west)/step-1e-7));c1=min(nc,math.ceil((lo+1-west)/step-1e-7))
            if r1<=r0 or c1<=c0:continue
            if loaded is None:canvas[r0:r1,c0:c1]=0;continue
            arr,tn,tw,dy,dx=loaded
            yy=(tn-(north-np.arange(r0,r1)*step))/dy;xx=(west+np.arange(c0,c1)*step-tw)/dx
            rr,cc=np.meshgrid(yy,xx,indexing='ij')
            canvas[r0:r1,c0:c1]=map_coordinates(arr,[rr,cc],order=1,mode='nearest',prefilter=False)
    if required_tiles is None and not np.all(np.isfinite(canvas)):raise ValueError('Mosaic contains unfilled cells')
    return DEMGrid(canvas,north,west,step,step),sources


def bounds_for(rows,radius=FAR):
    lat=np.array([r['lat'] for r in rows]);lon=np.array([r['lon'] for r in rows]);pad=(radius+2000)/111000
    px=pad/max(.15,float(np.cos(np.deg2rad(lat)).min()))
    return float(lat.min()-pad),float(lat.max()+pad),float(lon.min()-px),float(lon.max()+px)


@njit(parallel=True)
def horizon_batch(z,north,west,dy,dx,eyes,azimuths,radii):
    """Per-ray horizon with visible-sample target identity; no hidden summit relief."""
    out=np.zeros((len(eyes),len(azimuths),10),np.float64)
    reff=EARTH_RADIUS_M/(1-.13)
    for ij in prange(len(eyes)*len(azimuths)):
        i=ij//len(azimuths);j=ij%len(azimuths)
        lat,lon=eyes[i];ground=_bilinear_sample(z,z.shape[0],z.shape[1],north,west,dy,dx,lat,lon);eye=ground+2
        p=math.radians(lat);l=math.radians(lon)
        a=math.radians(azimuths[j]);horizon=-90.;fg=-90.;wall=-90.;relief=0.;tr=0.;tla=lat;tlo=lon;drop=0.;opening=0.
        for r in radii:
            s=r/EARTH_RADIUS_M;q=math.asin(math.sin(p)*math.cos(s)+math.cos(p)*math.sin(s)*math.cos(a))
            t=l+math.atan2(math.sin(a)*math.sin(s)*math.cos(p),math.cos(s)-math.sin(p)*math.sin(q))
            la=math.degrees(q);lo=(math.degrees(t)+180)%360-180
            h=_bilinear_sample(z,z.shape[0],z.shape[1],north,west,dy,dx,la,lo)
            if not math.isfinite(h):
                out[i,j,9]+=1
                continue
            angle=math.degrees(math.atan2(h-eye-r*r/(2*reff),r))
            if r<NEAR:fg=max(fg,angle)
            else:wall=max(wall,angle)
            if angle>horizon:
                if h<eye and r>=100:drop=max(drop,eye-h);opening=max(opening,-angle)
                if r>=NEAR and angle>0 and h-eye>relief:relief=h-eye;tr=r;tla=la;tlo=lo
                horizon=angle
        out[i,j,0]=fg;out[i,j,1]=wall;out[i,j,2]=relief;out[i,j,3]=tr;out[i,j,4]=tla;out[i,j,5]=tlo
        out[i,j,6]=drop;out[i,j,7]=opening;out[i,j,8]=ground
    return out


def broad_metrics(row,arr,az,bearing=None):
    if np.any(arr[:,9]):raise ValueError('Incomplete horizon DEM')
    # Max-area 80-degree window, circular seam included exactly once.
    step=float(az[1]-az[0])
    if bearing is None:
        height=np.maximum(arr[:,1]-np.maximum(arr[:,0],0),0);cells=int(2*HALF/step)
        sums=np.array([sum(height[(j+np.arange(cells))%len(az)]) for j in range(len(az))]);start=int(sums.argmax());indices=(start+np.arange(cells))%len(az)
        bearing=float((az[start]+(cells-1)*step/2)%360);off=(np.arange(cells)+.5)*step-HALF
    else:
        indices=np.arange(len(az));off=az-bearing
    wall=wall_metrics(off,arr[indices,0],arr[indices,1]);top=int(np.argmax(arr[indices,2]));k=int(indices[top]);relief=float(arr[k,2]);distance=float(arr[k,3]);theta=math.degrees(math.atan2(relief-distance*distance/(2*effective_earth_radius()),distance)) if distance else 0
    global_k=int(np.argmax(arr[:,2]));global_h=float(arr[global_k,2]);global_d=float(arr[global_k,3])
    global_theta=math.degrees(math.atan2(global_h-global_d**2/(2*effective_earth_radius()),global_d)) if global_d else 0.
    globals_=dict(all_direction_max_visible_relief_m=global_h,all_direction_relief_target=dict(lat=float(arr[global_k,4]),lon=float(arr[global_k,5]),distance_m=global_d,azimuth_deg=float(az[global_k]),elevation_angle_deg=global_theta)) if abs(len(az)*step-360)<1e-6 else {}
    return {**row,**globals_,**dict(primary_wall_bearing_deg=bearing,relief_m=relief,summit_angle_deg=theta,angle_reduced_height_m=relief*math.sin(math.radians(theta)),distance_m=distance,
        target_lat=float(arr[k,4]),target_lon=float(arr[k,5]),observer_ground_m=float(arr[0,8]),wall=wall,
        max_positive_horizon_angle_deg=float(max(arr[:,1].max(),arr[:,0].max())),
        visible_valley_drop_m=float(arr[:,6].max()),downward_opening_deg=float(arr[:,7].max()))}


DIMENSIONS=('relief_m','summit_angle_deg','angle_reduced_height_m','visible_width_deg','angular_area_deg2')

def vector(row):return [row['wall'][k] if k in row['wall'] else row[k] for k in DIMENSIONS]


def pareto_indices(rows):
    if not rows:return []
    x=np.array([vector(r) for r in rows]);front=[]
    if not np.isfinite(x).all():raise ValueError('Nonfinite Pareto dimensions')
    # Exact incremental skyline. A removed dominator is replaced by a point
    # that also dominates everything it dominated (transitivity).
    for i,a in enumerate(x):
        f=x[front]
        if len(front) and np.any(np.all(f>=a,axis=1)&np.any(f>a,axis=1)):continue
        dominated=np.all(a>=f,axis=1)&np.any(a>f,axis=1) if len(front) else []
        front=[j for j,drop in zip(front,dominated) if not drop]+[i]
    return front


def select_precision(rows,count=80):
    """Regional Pareto dimensions, population hubs, classics; deterministic diversity."""
    reasons={};byid={r['geonameid']:r for r in rows}
    def add(r,reason):reasons.setdefault(r['geonameid'],[]).append(reason)
    classics={'Pokhara','Darjeeling','Darjiling','Toyama','La Paz','Mendoza','Innsbruck','Chamonix-Mont-Blanc','Fujiyoshida','Mestia','Huaraz','El Chalten','Juneau'}
    for key,_,_ in REGIONS:
        rr=[r for r in rows if r['region']==key]
        if not rr:continue
        for r in sorted(rr,key=lambda r:(-r['population'],r['geonameid']))[:2]:add(r,'regional_population_hub')
        front=[rr[i] for i in pareto_indices(rr)]
        # Independent dimension extrema, not a weighted scalar ranking.
        for j,dimension in enumerate(DIMENSIONS):
            if front:add(max(front,key=lambda r:(vector(r)[j],-r['geonameid'])),'regional_frontier_'+dimension)
        for r in rr:
            if r['ascii_name'] in classics:add(r,'classic_archetype')
    if len(reasons)>count:raise ValueError(f'{len(reasons)} mandatory candidates exceed count {count}')
    front=[rows[i] for i in pareto_indices(rows)]
    remaining=sorted([r for r in front if r['geonameid'] not in reasons],key=lambda r:r['geonameid'])
    # Round-robin across regions and population <20,000; sparse places are clues, not aesthetic discoveries.
    for pool in (remaining,sorted(rows,key=lambda r:(r['population']>=20000,-r['relief_m'],r['geonameid']))):
        queues={key:[r for r in pool if r['region']==key and r['geonameid'] not in reasons] for key,_,_ in REGIONS}
        while len(reasons)<count and any(queues.values()):
            for key,_,_ in REGIONS:
                if queues[key] and len(reasons)<count:add(queues[key].pop(0),'diverse_global_frontier' if pool is remaining else 'regional_small_settlement_relief')
    return [dict(**byid[k],selection_reasons=v) for k,v in reasons.items()]


def aggregate(rows):
    out=[]
    for key,zh,boxes in REGIONS:
        rr=[r for r in rows if r['region']==key]
        # Physical inclusion condition, NOT a scenic score: positive far wall >=5 degrees, >=1km relief.
        dramatic=[r for r in rr if r['relief_m']>=1000 and r['summit_angle_deg']>=5 and r['wall']['visible_width_deg']>=10]
        out.append(dict(key=key,name_zh=zh,windows_s_n_w_e=[list(box) for box in boxes],settlements=len(rr),catalog_population=sum(r['population'] for r in rr),wall_condition_settlements=len(dramatic),wall_condition_catalog_population=sum(r['population'] for r in dramatic)))
    return out


def broad_scan(out):
    rows,source=catalog();results=[];sources={};az=np.arange(0.,360.,2.);radii=np.unique(np.r_[np.arange(30,1000,60),np.arange(1000,3000,100),np.arange(3000,FAR,300),FAR])
    for key,zh,boxes in REGIONS:
        for box in boxes:
            rr=[r for r in rows if r['region']==key and box[0]<=r['lat']<=box[1] and box[2]<=r['lon']<=box[3] and r['geonameid'] not in {x['geonameid'] for x in results}]
            if not rr:continue
            print(f'[GLO90] {key} {len(rr)} settlements; loading DEM',flush=True)
            dem,ss=terrain(bounds_for(rr),90);sources.update({s['file']:s for s in ss})
            a=horizon_batch(dem.elev,dem.lat_north,dem.lon_west,dem.dlat,dem.dlon,np.array([[r['lat'],r['lon']] for r in rr]),az,radii)
            results.extend(broad_metrics(r,t,az) for r,t in zip(rr,a));del dem,a
            write_json(out/'settlement_scan_regions.json',dict(schema_version=1,stage='GLO-90',definitions=dict(primary_wall='maximum visible angular area in a circular 80-degree sector; 3–100 km target band above foreground and eye level',relief_m='highest exposed positive terrain sample within the selected primary sector; paired target angle is not the maximum horizon angle',all_direction_max_visible_relief_m='highest exposed positive terrain sample anywhere in the full 360-degree 3–100 km sweep',population='sum of GeoNames catalog entries; no spatial population exposure model; overlapping administrative populations are not deduplicated',downward='exposed below-eye samples at radial distance >=100 m; not psychological openness'),source=source,regions=aggregate(results),settlements=results,dem_sources=list(sources.values()),sampling=dict(az_step_deg=2,radial_samples_m=radii.tolist(),far_m=FAR,near_m=NEAR,sector_width_deg=80),earth_radius_m=6371000,refraction_k=.13))
            print(f'[GLO90] complete {len(results)}',flush=True)
    return results


def precision_bounds(row):
    """100km primary 80° sector plus a uniform 15km all-direction valley window."""
    az=np.linspace(row['primary_wall_bearing_deg']-HALF,row['primary_wall_bearing_deg']+HALF,101)
    la,lo=destination(row['lat'],row['lon'],az,FAR)
    pad=17000/111000;px=pad/max(.15,math.cos(math.radians(row['lat'])))
    la=np.r_[la,row['lat']-pad,row['lat']+pad];lo=np.r_[lo,row['lon']-px,row['lon']+px]
    return float(la.min()-.02),float(la.max()+.02),float(lo.min()-.03),float(lo.max()+.03)


def precision_tiles(row):
    """Only native tiles touched by the actual rays and their interpolation stencils.

    Unknown rectangular corners remain NaN. Each downstream sampler still rejects
    any missing required height, including profile samples between radial knots.
    """
    radii=np.unique(np.r_[radial_samples(FAR),NEAR,NEAR-.01])
    az=row['primary_wall_bearing_deg']+np.arange(-HALF+.125,HALF,.25)
    required=set()
    for bearings,distances in ((az,radii),(np.arange(0.,360.,1.),radial_samples(15000.))):
        la,lo=destination(row['lat'],row['lon'],bearings[:,None],distances[None,:])
        for da in (-.001,.001):
            for dl in (-.001,.001):
                codes=np.unique((np.floor(la+da).astype(np.int32)+90)*360+np.floor(lo+dl).astype(np.int32)+180)
                required.update((int(code)//360-90,int(code)%360-180) for code in codes)
    return required


def precision_document(results,sources,gaps,count):
    front=pareto_indices(results)
    return dict(schema_version=1,stage='GLO-30',earth_radius_m=6371000,refraction_k=.13,requested_count=count,
        completed_count=len(results),complete=len(results)+len(gaps)==count,coverage_gaps=gaps,
        evaluation_schedule='Broad global-frontier diversity additions first, then mandatory regional dimensions/hubs/classics; final rows remain in canonical selection order',
        selection='regional independent-dimension Pareto extrema + two regional population hubs + classics + round-robin global frontier and small-settlement relief; no weighted total',
        dimensions=DIMENSIONS,frontier_geonameids=[results[j]['settlement']['geonameid'] for j in front],
        regional_frontier_geonameids={key:[subset[j]['settlement']['geonameid'] for j in pareto_indices(subset)] for key,_,_ in REGIONS for subset in [[x for x in results if x['settlement']['region']==key]]},
        settlements=results,dem_sources=list(sources.values()))


def precision_scan(out,rows,count=80):
    selected=select_precision(rows,count);canonical={r['geonameid']:i for i,r in enumerate(selected)}
    evaluation_order=sorted(selected,key=lambda r:('diverse_global_frontier' not in r['selection_reasons'],canonical[r['geonameid']]))
    results=[];sources={};gaps=[];radii=np.unique(np.r_[radial_samples(FAR),NEAR,NEAR-.01])
    for i,r in enumerate(evaluation_order):
        print(f'[GLO30] {i+1}/{len(selected)} {r["name"]}',flush=True)
        try:
            dem,ss=terrain(precision_bounds(r),30,required_tiles=precision_tiles(r))
        except MissingLandTile as exc:
            gaps.append(dict(settlement=r,reason='Official GLO30 public object unavailable in required ray domain; no substitute surface used',missing_tile=exc.name,source_url=exc.url,http_status=404,checked_utc=datetime.now(timezone.utc).isoformat()))
            write_json(out/'pareto_frontier_glo30.json',precision_document(results,sources,gaps,count))
            print('  coverage gap: '+exc.name,flush=True)
            continue
        sources.update({s['file']:s for s in ss})
        az=r['primary_wall_bearing_deg']+np.arange(-HALF+.125,HALF,.25)
        a=horizon_batch(dem.elev,dem.lat_north,dem.lon_west,dem.dlat,dem.dlon,np.array([[r['lat'],r['lon']]]),az,radii)[0]
        b=broad_metrics(r,a,az,bearing=r['primary_wall_bearing_deg']);v=Viewpoint(str(r['geonameid']),r['name'],r['ascii_name'],r['lat'],r['lon'],'sampled_visible_surface')
        # Re-discover on GLO30 before evaluating the same physical target via metrics.py.
        if b['distance_m']>30:
            h=dem.sample_bilinear(b['target_lat'],b['target_lon'])
            peak=Peak('sampled_visible_surface','可见地形样本','Visible terrain sample',b['target_lat'],b['target_lon'],h,'#2B6A99',0.)
            sector=TargetSector(b['primary_wall_bearing_deg'],HALF,NEAR,FAR,.25)
            m=compute_metrics(dem,v,peak,sector,profile_step_m=15.)
            refinements=0
            while not m['summit_interior_clear'] and refinements<4:
                # A finer full ray may expose a missed blocker. Keep the ray,
                # choose its highest truly exposed positive surface sample.
                profile=m['profile'];rays=np.array(profile['distance_m']);heights=np.array(profile['terrain_m']);apparent=np.array(profile['apparent_terrain_m'])
                angles=np.rad2deg(np.arctan2(apparent[1:]-profile['observer_eye_m'],rays[1:]))
                visible=angles>=np.r_[-90.,np.maximum.accumulate(angles)[:-1]]
                valid=visible&(rays[1:]>=NEAR)&(angles>0)
                if not valid.any():raise ValueError('No exposed target after precision ray refinement')
                k=int(np.argmax(np.where(valid,heights[1:],-np.inf)))+1
                la,lo=destination(v.lat,v.lon,m['azimuth_deg'],rays[k])
                peak=Peak('sampled_visible_surface','可见地形样本','Visible terrain sample',float(la),float(lo),float(heights[k]),'#2B6A99',0.)
                m=compute_metrics(dem,v,peak,sector,profile_step_m=15.);refinements+=1
            if not m['summit_interior_clear']:raise ValueError('Visible-target refinement did not converge')
            m['target_refinements']=refinements
        else:
            m=compute_metrics(dem,v,sector=TargetSector(b['primary_wall_bearing_deg'],HALF,NEAR,FAR,.25))
            m.update(relief_m=0.,summit_angle_deg=0.,angle_reduced_height_m=0.,distance_m=0.,foreground_clearance_deg=None)
        down_r=radial_samples(15000.)
        valley=horizon_batch(dem.elev,dem.lat_north,dem.lon_west,dem.dlat,dem.dlon,np.array([[r['lat'],r['lon']]]),np.arange(0.,360.,1.),down_r)[0]
        if np.any(valley[:,9]):raise ValueError('Missing valley window DEM')
        m.update(settlement=r,primary_wall_bearing_deg=b['primary_wall_bearing_deg'],discovery_sampling=dict(az_step_deg=.25,radial_schedule='metrics.radial_samples; 30m beyond 5km'),bearing_policy='GLO90 max-area primary sector held fixed for uniform GLO30 refinement; no claim of full-circle GLO30 optimum',visible_valley_drop_m=float(valley[:,6].max()),downward_opening_deg=float(valley[:,7].max()),downward_sampling=dict(az_step_deg=1,minimum_visible_drop_range_m=100,maximum_range_m=15000,radial_samples_m=down_r.tolist()),dem_source_files=[s['file'] for s in ss])
        results.append(m);results.sort(key=lambda r:canonical[r['settlement']['geonameid']]);del dem,a
        front=pareto_indices(results)
        write_json(out/'pareto_frontier_glo30.json',precision_document(results,sources,gaps,count))
        print(f'  H={m["relief_m"]:.0f} angle={m["summit_angle_deg"]:.1f} area={m["wall"]["angular_area_deg2"]:.1f}',flush=True)
    if count>=60 and len(results)<60:raise RuntimeError('Fewer than 60 complete GLO30 observers; inspect coverage_gaps')
    return results
