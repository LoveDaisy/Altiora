"""Native GLO-30 surface; explicit bilinear interpolation of pixel centres."""
import hashlib
import json
from pathlib import Path
import time
import urllib.request

import numpy as np
import rasterio
from rasterio.merge import merge

TILES = [f'Copernicus_DSM_COG_10_N29_00_E{lon:03d}_00_DEM' for lon in (94, 95)]
URLS = [f'https://copernicus-dem-30m.s3.amazonaws.com/{t}/{t}.tif' for t in TILES]
SEED = (95.05483, 29.63144)  # GeoNames 1280498; only a search seed
R = 6371008.8


def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def fetch(cache, expected=None):
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    records = []
    for url, tile in zip(URLS, TILES):
        dest = cache / (tile + '.tif')
        start = time.monotonic()
        if not dest.exists():
            tmp = dest.with_suffix('.part')
            with urllib.request.urlopen(url, timeout=20) as src, open(tmp, 'wb') as out:
                while chunk := src.read(65536):
                    if time.monotonic()-start>120:raise TimeoutError('bounded source download exceeded 120s')
                    out.write(chunk)
            tmp.rename(dest)
        sha = digest(dest)
        if expected:
            assert sha == next(r['sha256'] for r in expected if r['url'] == url), url
        records.append(dict(url=url, sha256=sha, bytes=dest.stat().st_size,
                            fetch_or_hash_seconds=round(time.monotonic()-start, 3)))
    return records


class Terrain:
    def __init__(self, cache):
        sources = [rasterio.open(Path(cache)/(t+'.tif')) for t in TILES]
        self.source_metadata = [dict(url=u, crs=str(s.crs), transform=list(s.transform)[:6],
                                    shape=[s.height,s.width], tags=s.tags())
                                for u,s in zip(URLS,sources)]
        # Align crop EDGES to native source edges; arbitrary degree bounds shift centres.
        base = sources[0].transform
        west = base.c + 2160*base.a
        north = base.f
        a, transform = merge(sources, bounds=(west,north-2701*base.a,west+3241*base.a,north))
        assert abs(((transform.c-base.c)/base.a)-round((transform.c-base.c)/base.a))<1e-7
        for s in sources:
            s.close()
        self.a = a[0]
        self.lon0, self.lat0 = transform * (.5,.5)
        self.dx, self.dy = transform.a, transform.e
        if not np.isfinite(self.a).all() or self.a.min() <= 0:
            raise ValueError('void, sea or invalid height in bounded land window')
        yy = self.lat0 + np.arange(self.a.shape[0])*self.dy
        xx = self.lon0 + np.arange(self.a.shape[1])*self.dx
        mask = (abs(yy[:,None]-SEED[1])<.012)&(abs(xx[None,:]-SEED[0])<.012)
        r,c = np.unravel_index(np.where(mask,self.a,-np.inf).argmax(),self.a.shape)
        self.summit = dict(lon=float(xx[c]),lat=float(yy[r]),height_m=float(self.a[r,c]),
                           row=int(r),col=int(c),search_seed_lon_lat=SEED,
                           search_halfwidth_deg=.012)

    def sample(self, lon, lat):
        x = (np.asarray(lon)-self.lon0)/self.dx
        y = (np.asarray(lat)-self.lat0)/self.dy
        c,r = np.floor(x).astype(int), np.floor(y).astype(int)
        if np.any(c<0) or np.any(r<0) or np.any(c+1>=self.a.shape[1]) or np.any(r+1>=self.a.shape[0]):
            raise ValueError('outside source window')
        fx,fy=x-c,y-r
        return ((1-fy)*((1-fx)*self.a[r,c]+fx*self.a[r,c+1])+
                fy*((1-fx)*self.a[r+1,c]+fx*self.a[r+1,c+1]))


def forward(lon,lat,bearing,d):
    """Spherical great-circle destination; meters and degrees."""
    p,l,b=np.deg2rad(lat),np.deg2rad(lon),np.deg2rad(bearing)
    q=np.asarray(d)/R
    p2=np.arcsin(np.sin(p)*np.cos(q)+np.cos(p)*np.sin(q)*np.cos(b))
    l2=l+np.arctan2(np.sin(b)*np.sin(q)*np.cos(p),np.cos(q)-np.sin(p)*np.sin(p2))
    return np.rad2deg(l2),np.rad2deg(p2)


def slope(d,h,peak,k=0):
    """Exact spherical chord tangent slope at summit; effective radius for k."""
    radius=R/(1-k)
    a=np.asarray(d)/radius
    return ((radius+h)*np.cos(a)-(radius+peak))/((radius+h)*np.sin(a))


def write_json(path, value):
    Path(path).write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n')


def image_extent(lon0, lat0, dx, dy, shape):
    """imshow outer edges from first sample centre and signed sample spacing.

    For a decimated image, pass the decimated spacing AND actual array shape.
    """
    rows, cols = shape
    if rows < 1 or cols < 1 or dx <= 0 or dy >= 0:
        raise ValueError('expected a nonempty north-up geographic image')
    return [lon0-dx/2, lon0+(cols-.5)*dx,
            lat0+(rows-.5)*dy, lat0-dy/2]
