"""Shared terrain input and geodesic/effective-Earth geometry (no remote I/O on import)."""
from pathlib import Path
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
import numpy as np
import rasterio
from pyproj import Geod
from identity import expected_sources, verify_file

GEOD = Geod(ellps="WGS84")
R = 6371008.8
ANCHOR = (102.28449611, 29.27514694)  # lon, lat; heritage marker, not viewpoint
SEED = (101.8791666667, 29.5958333333)
EYE = 2.0
ATTRIBUTION = ('© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 '
               'provided under COPERNICUS by the European Union and ESA; all rights reserved')


def tile_url(lon):
    name = f"Copernicus_DSM_COG_10_N29_00_E{lon:03d}_00_DEM"
    return f"https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif"


def fetch(cache):
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    manifest = []
    expected = expected_sources([tile_url(lon) for lon in (101, 102)])
    for lon in (101, 102):
        url = tile_url(lon)
        path = cache / url.rsplit('/', 1)[-1]
        if not path.exists():
            tmp = path.with_suffix('.part')
            head = urllib.request.Request(url, method='HEAD')
            with urllib.request.urlopen(head, timeout=30) as response:
                size = int(response.headers['Content-Length'])
            def get_chunk(start):
                end = min(start+2*1024*1024, size)-1
                request = urllib.request.Request(url, headers={'Range': f'bytes={start}-{end}'})
                for attempt in range(3):
                    try:
                        with urllib.request.urlopen(request, timeout=90) as response:
                            assert response.status == 206
                            assert response.headers['Content-Range'] == f'bytes {start}-{end}/{size}'
                            data = response.read()
                            assert len(data) == end-start+1
                            return start, data
                    except Exception:
                        if attempt == 2:
                            raise
            with tmp.open('wb') as out, ThreadPoolExecutor(max_workers=4) as pool:
                out.truncate(size)
                pending = [pool.submit(get_chunk, start) for start in range(0, size, 2*1024*1024)]
                for future in as_completed(pending):
                    start, data = future.result()
                    out.seek(start)
                    out.write(data)
            tmp.rename(path)
        identity = verify_file(path, url, expected)
        with rasterio.open(path) as ds:
            assert ds.shape == (3600, 3600), ds.shape
            assert ds.crs.to_epsg() == 4326
            assert np.allclose(ds.xy(0, 0), (lon, 30), atol=1e-10, rtol=0)
            manifest.append(dict(**identity,
                                 shape=list(ds.shape), transform=list(ds.transform),
                                 crs=str(ds.crs), nodata=ds.nodata,
                                 first_pixel_center=list(ds.xy(0, 0)), tags=ds.tags()))
    return manifest


class Terrain:
    def __init__(self, cache):
        arrays = []
        expected = expected_sources([tile_url(lon) for lon in (101, 102)])
        for lon in (101, 102):
            path = Path(cache) / tile_url(lon).rsplit('/', 1)[-1]
            verify_file(path, tile_url(lon), expected)
            with rasterio.open(path) as ds:
                assert ds.shape == (3600, 3600)
                assert np.allclose(ds.xy(0, 0), (lon, 30), atol=1e-10, rtol=0)
                a = ds.read(1)
                assert np.all(np.isfinite(a))
                if ds.nodata is not None:
                    assert not np.any(a == ds.nodata)
                arrays.append(a)
        self.a = np.concatenate(arrays, axis=1)

    def sample(self, lon, lat, nearest=False):
        x = (np.asarray(lon) - 101) * 3600
        y = (30 - np.asarray(lat)) * 3600
        if np.any((x < 0) | (x >= 7199) | (y < 0) | (y >= 3599)):
            raise ValueError('Outside loaded pixel centres; no edge clamping allowed')
        if nearest:
            return self.a[np.rint(y).astype(int), np.rint(x).astype(int)].astype(float)
        i, j = np.floor(y).astype(int), np.floor(x).astype(int)
        fy, fx = y - i, x - j
        return ((1-fy)*((1-fx)*self.a[i,j]+fx*self.a[i,j+1]) +
                fy*((1-fx)*self.a[i+1,j]+fx*self.a[i+1,j+1]))

    def summit(self):
        # A priori 1 km circle around public coordinate; select highest native centre.
        j0, i0 = (SEED[0]-101)*3600, (30-SEED[1])*3600
        ii, jj = np.mgrid[int(i0)-40:int(i0)+41, int(j0)-45:int(j0)+46]
        lon, lat = 101+jj/3600, 30-ii/3600
        _, _, d = GEOD.inv(np.full(lon.shape, SEED[0]), np.full(lat.shape, SEED[1]), lon, lat)
        z = np.where(d <= 1000, self.a[ii,jj], -np.inf)
        q = np.unravel_index(np.argmax(z), z.shape)
        return dict(lon=float(lon[q]), lat=float(lat[q]), dem_m=float(z[q]),
                    source_seed_lon=SEED[0], source_seed_lat=SEED[1], search_radius_m=1000)


def angle(s, z, eye_z, k=0.13, flat=False):
    s, z = np.asarray(s), np.asarray(z)
    if flat:
        return np.degrees(np.arctan2(z-eye_z, s))
    re = R/(1-k)
    t = s/re
    return np.degrees(np.arctan2((re+z)*np.cos(t)-(re+eye_z), (re+z)*np.sin(t)))


def foreground_height_tests(s, z, eye_z, summit_el, offsets=(-30,-10,0,10,30)):
    """Perturb distant foreground, but keep unchanged near terrain in occlusion."""
    foreground = (s > 0) & (s < s[-1]-5000)
    perturb = foreground & (s >= 100)
    return {str(dz):float((summit_el-np.max(angle(
        s[foreground], (z+np.where(perturb,dz,0))[foreground], eye_z)))*60)
        for dz in offsets}


def ray(dem, lon, lat, target, step=20, k=0.13, eye=EYE, nearest=False, flat=False):
    az, _, dist = GEOD.inv(lon, lat, target['lon'], target['lat'])
    s = np.linspace(0, dist, int(np.ceil(dist/step))+1)
    lo, la, _ = GEOD.fwd(np.full(s.shape, lon), np.full(s.shape, lat), np.full(s.shape, az), s)
    z = dem.sample(lo, la, nearest=nearest)
    eye_z = float(dem.sample(lon, lat, nearest=nearest)) + eye
    el = angle(s[1:], z[1:], eye_z, k, flat)
    summit_el = float(angle(dist, target['height_m'], eye_z, k, flat))
    # Exclude only exact endpoints for strict point visibility, NOT a summit disk.
    strict = summit_el - float(np.max(el[:-1]))
    mask = (s[1:] < dist-5000)
    idx = int(np.argmax(np.where(mask, el, -np.inf)))+1
    fg = summit_el - float(el[idx-1])
    re = R/(1-k)
    # Height of the summit ray above effective sphere at each geodesic station.
    beta = np.radians(summit_el)
    theta = s/re
    if flat:
        los_z = eye_z + s*np.tan(beta)
    else:
        los_z = (re+eye_z)*np.cos(beta)/np.cos(theta+beta)-re
    out = dict(lon=float(lon), lat=float(lat), ground_m=eye_z-eye, eye_m=eye,
               distance_m=float(dist), azimuth_deg=float(az % 360),
               height_difference_m=float(target['height_m']-(eye_z-eye)),
               summit_elevation_deg=summit_el, strict_margin_deg=strict,
               foreground_margin_deg=fg, exposure_arcmin=max(0, fg)*60,
               control_lon=float(lo[idx]), control_lat=float(la[idx]),
               control_ground_m=float(z[idx]), control_distance_m=float(s[idx]),
               control_elevation_deg=float(el[idx-1]),
               control_ray_clearance_m=float(los_z[idx]-z[idx]),
               min_interior_clearance_m=float(np.min(los_z[1:-1]-z[1:-1])),
               actual_step_m=float(s[1]-s[0]))
    return out, dict(s=s, lon=lo, lat=la, z=z, los_z=los_z,
                     elevation=np.r_[np.nan, el])


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False)+'\n')
