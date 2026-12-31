"""Derive an offline angular terrain scene. Run single-threaded on a checked remote.
Outputs MUST be external to this checkout. No raw elevations are delivered.
"""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import struct
import platform
import rasterio
import pyproj
import sys
import time
import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'research/gongga'))
from terrain import Terrain, GEOD, angle, ray, fetch, write_json
from independent import chord_check

COLS = 1025
LOW, HIGH, QUANTUM = 2., 10., .002


def digest(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def shade(dem, lon, lat):
    # Surface normal in local east/north metres; fixed NW sunlight, 45° elevation.
    delta = 1 / 3600
    east = (dem.sample(lon+delta,lat)-dem.sample(lon-delta,lat)) / (2*delta*111320*np.cos(np.radians(lat)))
    north = (dem.sample(lon,lat+delta)-dem.sample(lon,lat-delta)) / (2*delta*110850)
    light = (-east*(-.5)-north*.5+2**-.5) / np.sqrt(east*east+north*north+1)
    return np.rint(np.clip(.28+.72*np.maximum(light,0),0,1)*255).astype(np.uint8)


def encode_station(dem, spec, target, out):
    result, profile = ray(dem, spec['lon'], spec['lat'], target, step=5)
    result['offset_m'] = spec['offset_m']
    for key in ('ground_m','distance_m','foreground_margin_deg','control_distance_m','summit_elevation_deg'):
        if abs(result[key]-spec[key]) > 1e-6:
            raise ValueError(f'Committed transect differs at {spec["offset_m"]}: {key}')
    eye = result['ground_m'] + result['eye_m']
    regular = np.r_[np.arange(1,201),np.arange(205,2001,5),np.arange(2025,65001,25)].astype(float)
    offsets = np.linspace(-4,4,COLS)
    bands = []; indices = [0]; contours = []
    for col, offset in enumerate(offsets):
        # Central column uses the existing 5 m profile exactly, including its near slope.
        distances = np.r_[profile['s'][1:], np.arange(result['distance_m']+25,65001,25)] if col == COLS//2 else regular
        lo,la,_=GEOD.fwd(np.full(distances.shape,result['lon']),np.full(distances.shape,result['lat']),
                         np.full(distances.shape,result['azimuth_deg']+offset),distances)
        z = dem.sample(lo,la)
        el = angle(distances,z,eye)
        _,_,td=GEOD.inv(lo,la,np.full(lo.shape,target['lon']),np.full(la.shape,target['lat']))
        mass = td <= 5000
        before = distances < distances[np.flatnonzero(mass)[0]] if np.any(mass) else np.ones(len(distances),bool)
        fi = int(np.argmax(np.where(before,el,-np.inf)))
        mi = int(np.argmax(np.where(mass,el,-np.inf))) if np.any(mass) else None
        contours.append([float(offset), float(el[fi]), float(el[mi]) if mi is not None else -90., float(distances[fi])])
        # Each run is the nearest visible terrain between two increasing elevation bins.
        # Quantize upward (<.002° error) so no slit is invented between adjoining runs.
        quantized=np.ceil((el-LOW)/QUANTUM).astype(np.int32)
        previous=np.r_[0,np.maximum.accumulate(quantized[:-1])]
        visible=(quantized>np.maximum(previous,0)) & (previous<round((HIGH-LOW)/QUANTUM))
        use=np.flatnonzero(visible)
        lights=shade(dem,lo[use],la[use])
        for i,light in zip(use,lights):
            bands.append((min(4000,max(0,int(quantized[i]))),round(float(distances[i])),int(light),int(mass[i])))
        indices.append(len(bands))
    name=f'station-{int(spec["offset_m"]):+04d}.bin'
    # Little endian, six bytes per band: top bin, distance m, light, target-disk flag.
    raw=bytearray(struct.pack('<4sIIddd',b'GGA1',COLS,len(bands),LOW,HIGH,QUANTUM))
    raw.extend(np.array(indices,dtype='<u4').tobytes())
    for band in bands: raw.extend(struct.pack('<HHBB',*band))
    with (out/name).open('wb') as file:
        file.write(gzip.compress(raw,compresslevel=9,mtime=0))
    # Preserve peaks at sampling buckets (max elevation angle), exact control and endpoints.
    s=profile['s']; elevation=profile['elevation']
    keep={0,len(s)-1,int(np.argmax(np.where((s>0)&(s<result['distance_m']-5000),elevation,-np.inf)))}
    for chunk in np.array_split(np.arange(1,len(s)),480):
        if len(chunk):
            keep.add(int(chunk[np.argmax(elevation[chunk])]))
            keep.add(int(chunk[np.argmin(profile['z'][chunk])]))
    for i in np.flatnonzero(s<=200):keep.add(int(i))
    result['profile']=[[round(float(s[i]),4),round(float(profile['z'][i]),4)] for i in sorted(keep)]
    result['contours']=[[round(v,7) for v in row] for row in contours]
    result['terrain_file']=name
    result['terrain_sha256']=digest(out/name)
    result['terrain_bytes']=(out/name).stat().st_size
    result['bands']=len(bands)
    centre=contours[COLS//2]
    # Exact source/visual cross-link; allowance is 5 km disk geodesic geometry vs along-line distance.
    assert abs(centre[1]-result['control_elevation_deg'])<1e-5
    dt=target|dict(height_m=target['dem_m'])
    result['dem_target'],_=ray(dem,spec['lon'],spec['lat'],dt,step=5)
    if spec['offset_m'] in (-100,0,175,200,300):
        result['ecef_k0']=chord_check(dem,result,target,step=2)
        result['ray_k0'],_=ray(dem,spec['lon'],spec['lat'],target,step=5,k=0)
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--cache',required=True)
    parser.add_argument('--out',required=True)
    args=parser.parse_args()
    out=Path(args.out).resolve(); cache=Path(args.cache).resolve()
    for path in (out,cache):
        if path==REPO or REPO in path.parents:parser.error('Use cache/output outside the checkout')
    start=time.monotonic()
    sources=fetch(cache)  # shared pinned URL/byte/hash gate, before any scene output
    dem=Terrain(cache)
    target=json.loads((REPO/'research/gongga/target.json').read_text())
    assert dem.summit()['dem_m']==target['dem_m']
    out.mkdir(parents=True,exist_ok=True)
    with (REPO/'research/gongga/transect.csv').open() as f:
        transect=[{k:float(v) for k,v in r.items()} for r in csv.DictReader(f)]
    stations=[]
    for spec in transect:
        result=encode_station(dem,spec,target,out)
        stations.append(result)
        print(f'{spec["offset_m"]:+g} m: {result["bands"]} runs, {result["terrain_bytes"]} bytes',flush=True)
    index=[]
    for station in stations:
        filename=station['terrain_file'].replace('.bin','.json')
        (out/filename).write_text(json.dumps(station,separators=(',',':'),allow_nan=False)+'\n')
        index.append({k:v for k,v in station.items() if k not in ('profile','contours','dem_target','ray_k0','ecef_k0')} | dict(detail_file=filename,detail_sha256=digest(out/filename)))
    meta=dict(version=1,target=target,sources=sources,
              versions=dict(python=platform.python_version(),numpy=np.__version__,rasterio=rasterio.__version__,pyproj=pyproj.__version__),
              source_manifest_sha256=digest(REPO/'research/gongga/data-manifest.json'),
              transect_sha256=digest(REPO/'research/gongga/transect.csv'),
              builder_sha256=digest(__file__),
              definition=dict(k=.13,eye_m=2,target_disk_m=5000,azimuth_deg=[-4,4],
                              elevation_deg=[LOW,HIGH],columns=COLS,quantum_deg=QUANTUM,
                              distance_m=[1,65000],near_step_m=1,mid_step_m=5,far_step_m=25,
                              central_ray_step_m=5,light_azimuth_deg=315,light_elevation_deg=45),
              stations=index)
    write_json(out/'scene.json',meta)
    audit=[]
    for s in stations:
        if s['offset_m'] not in (-100,0,175,200,300):continue
        old=np.genfromtxt(REPO/f'research/gongga/figures/panorama-{"A" if s["offset_m"]==0 else "B"}.csv',delimiter=',',names=True) if s['offset_m'] in (0,300) else None
        c=s['contours'][COLS//2]
        audit.append(dict(offset_m=s['offset_m'],foreground_margin_arcmin=s['foreground_margin_deg']*60,
                          control_distance_m=s['control_distance_m'],control_elevation_deg=s['control_elevation_deg'],
                          rendered_foreground_deg=c[1],rendered_dsm_envelope_deg=c[2],
                          old_25m_foreground_deg=float(old['foreground_elevation_deg'][len(old)//2]) if old is not None else None,
                          old_25m_dsm_envelope_deg=float(old['target_disk_elevation_deg'][len(old)//2]) if old is not None else None,
                          point_k0_margin_deg=s['ray_k0']['strict_margin_deg'],ecef_k0_min_m=s['ecef_k0']['min_clearance_m'],
                          dsm_point_strict_margin_deg=s['dem_target']['strict_margin_deg']))
        assert (s['ray_k0']['strict_margin_deg']>0)==(s['ecef_k0']['min_clearance_m']>0)
    write_json(out/'audit.json',dict(stations=audit,seconds=time.monotonic()-start,
                                    total_terrain_bytes=sum(s['terrain_bytes'] for s in stations),
                                    sources_verified_against='research/gongga/data-manifest.json'))
    print(json.dumps(json.loads((out/'audit.json').read_text()),indent=2))

if __name__=='__main__':main()
