"""Small, bounded GLO-30 window → every second source pixel, uint16 metres.
Run with uv run --python 3.13 --with rasterio==1.4.3 --with numpy==2.5.5 scripts/build_terrain.py
No source TIFF or temporary dataset is written into the repository.
"""
from pathlib import Path
import hashlib, json
import numpy as np
import rasterio
from rasterio.windows import Window

ROOT = Path(__file__).resolve().parents[1]
URL = ('https://copernicus-dem-30m.s3.amazonaws.com/'
       'Copernicus_DSM_COG_10_N28_00_E098_00_DEM/'
       'Copernicus_DSM_COG_10_N28_00_E098_00_DEM.tif')
# Rows north→south. Pixel centres, not TIFF outer bounds. Preserve native peaks
# by retaining every second sample (no overview/average filtering).
WINDOW = Window(1940, 1370, 1321, 1301)
with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR', GDAL_HTTP_TIMEOUT='30'):
    with rasterio.open(URL) as ds:
        a = ds.read(1, window=WINDOW)
        if not np.isfinite(a).all() or a.min() < 0:
            raise ValueError('Invalid or missing land heights')
        heights = np.rint(a[::2, ::2]).astype('<u2')
        lon0, lat0 = ds.xy(int(WINDOW.row_off), int(WINDOW.col_off))
        # Locate local summit using full native window near gazetteer position.
        llon = lon0 + np.arange(a.shape[1]) * ds.transform.a
        llat = lat0 + np.arange(a.shape[0]) * ds.transform.e
        roi = ((abs(llat[:, None] - 28.44004) < .018) &
               (abs(llon[None, :] - 98.68726) < .018))
        row, col = np.unravel_index(np.where(roi, a, -1).argmax(), a.shape)
        summit_native = {'lon': float(llon[col]), 'lat': float(llat[row]),
                         'height': float(a[row, col])}
        meta = {'source': URL, 'sourceCrs': str(ds.crs),
                'sourceTransform': list(ds.transform)[:6],
                'sourceWindow': [1940, 1370, 1321, 1301],
                'width': heights.shape[1], 'height': heights.shape[0],
                'lon0': lon0, 'lat0': lat0,
                'dLon': ds.transform.a * 2, 'dLat': ds.transform.e * 2,
                'encoding': 'uint16 little endian, rounded metres EGM2008, row-major north to south',
                'observer': {'lon':98.87596, 'lat':28.44121, 'eye':1.7},
                'nativeSummit': summit_native,
                'processing': 'native pixel centres, stride 2, round to nearest integer metre; no fabricated detail'}
        # Use highest retained sample near actual local maximum as model peak.
        rr, cc = np.indices(heights.shape)
        mask = ((abs(lat0 + rr * meta['dLat'] - summit_native['lat']) < .002) &
                (abs(lon0 + cc * meta['dLon'] - summit_native['lon']) < .002))
        r, c = np.unravel_index(np.where(mask, heights, 0).argmax(), heights.shape)
        meta['summit'] = {'lon':lon0 + int(c)*meta['dLon'],
                          'lat':lat0 + int(r)*meta['dLat'],
                          'height':int(heights[r,c]), 'row':int(r), 'col':int(c)}
        meta['sha256'] = hashlib.sha256(heights.tobytes()).hexdigest()
        out = ROOT / 'public/data'
        out.mkdir(parents=True, exist_ok=True)
        (out / 'meili.u16').write_bytes(heights.tobytes())
        (out / 'meili.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2)+'\n')
        print(json.dumps(meta, ensure_ascii=False, indent=2))
