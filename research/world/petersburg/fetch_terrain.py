"""Bounded GLO-90 rebuild. Full TIFFs exist only in memory, one at a time.
Use --out TASK_EXCLUSIVE_DIR; existing source lock is checked, never re-signed.
"""
import argparse, datetime, gzip, hashlib, io, json
from pathlib import Path
from urllib.request import urlopen
import numpy as np
import tifffile

HERE = Path(__file__).resolve().parent

def sha(b):
    return hashlib.sha256(b).hexdigest()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    lock = json.loads((HERE/'terrain.json').read_text()) if (HERE/'terrain.json').exists() else None
    # Native centers: 56.75..57.4N, -133..-131.95E. Four bounded windows.
    parts, records = [], []
    for lat, row0, row1 in [(57,720,1200), (56,0,301)]:
        rowparts = []
        for west, col0, col1 in [(133,0,800), (132,0,41)]:
            name = f'Copernicus_DSM_COG_30_N{lat}_00_W{west}_00_DEM'
            url = f'https://copernicus-dem-90m.s3.amazonaws.com/{name}/{name}.tif'
            with urlopen(url, timeout=30) as response:
                b = response.read()
                headers = {k:response.headers.get(k) for k in ['ETag','Last-Modified','Content-Length']}
            with tifffile.TiffFile(io.BytesIO(b)) as f:
                p = f.pages[0]
                tags = {str(k):p.tags[k].value for k in [33550,33922,34735]}
                scale, tie, keys = [tags[str(k)] for k in [33550,33922,34735]]
                entries = [keys[i:i+4] for i in range(4,len(keys),4)]
                if (p.shape != (1200,800) or abs(scale[0]-1/800)>1e-12
                    or abs(scale[1]-1/1200)>1e-12 or tie[3:5] != (-float(west),float(lat+1))
                    or next(e[3] for e in entries if e[0]==1025) != 2):
                    raise ValueError('Unexpected native georeferencing')
                window = p.asarray(maxworkers=1)[row0:row1,col0:col1]
            if not np.isfinite(window).all() or window.min() < -100:
                raise ValueError('Invalid terrain window')
            record = dict(url=url, headers=headers,source_bytes=len(b),source_sha256=sha(b),
                          window=[col0,row0,col1-col0,row1-row0],tags=tags,
                          float32_window_sha256=sha(window.astype('<f4').tobytes()))
            records.append(record)
            rowparts.append(np.rint(window).astype('<i2'))
            print(name, len(b), window.shape, flush=True)
        parts.append(np.concatenate(rowparts,axis=1))
    grid = np.concatenate(parts,axis=0)
    raw = grid.astype('<i2').tobytes()
    meta = dict(dataset='Copernicus DEM 2021 release / AWS GLO-90',
                accessed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                lon0=-133, lat0=57.4, dx=1/800,dy=1/1200,
                width=grid.shape[1],height=grid.shape[0],
                encoding='int16 little endian rounded metres, north to south; native PixelIsPoint centers; EGM2008',
                sources=records,grid_sha256=sha(raw))
    if lock:
        if lock['grid_sha256'] != meta['grid_sha256'] or [r['source_sha256'] for r in lock['sources']] != [r['source_sha256'] for r in records]:
            raise ValueError('Cannot reproduce locked inputs: upstream changed')
        meta = lock
    for filename, content in [('terrain.i16.gz',gzip.compress(raw,mtime=0)),
                              ('terrain.json',(json.dumps(meta,indent=2)+'\n').encode())]:
        target = args.out/filename
        if target.exists():
            raise FileExistsError(target)
        target.write_bytes(content)
    print('grid',grid.shape,sha(raw),flush=True)

if __name__ == '__main__':
    main()
