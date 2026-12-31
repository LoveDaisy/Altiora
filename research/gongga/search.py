"""Bounded early probe: 200 m AEQD grid within 10 km of the heritage marker."""
import argparse
import csv
from pathlib import Path
import numpy as np
from pyproj import CRS, Transformer
from terrain import ANCHOR, GEOD, Terrain, ray, write_json


def grid():
    crs = CRS.from_proj4(f'+proj=aeqd +lat_0={ANCHOR[1]} +lon_0={ANCHOR[0]} +datum=WGS84 +units=m')
    tf = Transformer.from_crs(crs, 4326, always_xy=True)
    x, y = np.meshgrid(np.arange(-10000, 10001, 200), np.arange(-10000, 10001, 200))
    keep = x*x+y*y <= 10000**2
    x, y = x[keep], y[keep]
    lon, lat = tf.transform(x, y)
    return x, y, lon, lat


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--cache', required=True)
    p.add_argument('--out', required=True)
    args = p.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    dem = Terrain(args.cache)
    target = dem.summit() | dict(height_m=7508.9)
    write_json(out/'target.json', target)
    x, y, lon, lat = grid()
    z = dem.sample(lon, lat)
    rows = []
    for i, (lo, la, zz) in enumerate(zip(lon, lat, z)):
        _, _, d = GEOD.inv(lo, la, target['lon'], target['lat'])
        base = dict(east_m=int(x[i]), north_m=int(y[i]), lon=float(lo), lat=float(la),
                    ground_m=float(zz), distance_m=float(d))
        eligible = 800 <= zz <= 1800 and 45000 <= d <= 60000
        if eligible:
            result, _ = ray(dem, lo, la, target, step=60)
            base.update(result)
        rows.append(base | dict(evaluated=eligible))
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with (out/'search.csv').open('w') as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    valid = [r for r in rows if r['evaluated']]
    near = [r for r in valid if abs(r['height_difference_m']-6200) <= 100]
    visible = [r for r in near if r['strict_margin_deg']>0]
    small = [r for r in visible if 0 < r['foreground_margin_deg'] <= 0.25]
    near50=[r for r in small if 48000 <= r['distance_m'] <= 52000]
    refined=[]
    for r in small:
        q,_=ray(dem,r['lon'],r['lat'],target,step=5)
        refined.append(dict(east_m=r['east_m'],north_m=r['north_m'],
                            coarse_foreground_margin_deg=r['foreground_margin_deg'],**q))
    with (out/'refined-candidates.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(refined[0]) if refined else ['east_m','north_m'])
        w.writeheader();w.writerows(refined)
    survivors=[r for r in refined if r['strict_margin_deg']>0 and 0<r['foreground_margin_deg']<=.25]
    fine50=[r for r in survivors if 48000<=r['distance_m']<=52000]
    def bounds(rs):
        if not rs:
            return None
        return {k:[min(r[k] for r in rs),max(r[k] for r in rs)]
                for k in ('lon','lat','ground_m','distance_m','height_difference_m','foreground_margin_deg')}
    # Conservative minimum over a native-centre rectangle covering the whole circle.
    # An extra two-cell margin bounds bilinear samples, including boundary neighbours.
    azs=np.linspace(0,360,3601)
    blo,bla,_=GEOD.fwd(np.full(azs.shape,ANCHOR[0]),np.full(azs.shape,ANCHOR[1]),azs,np.full(azs.shape,10000.))
    j0=int(np.floor((min(blo)-101)*3600))-2; j1=int(np.ceil((max(blo)-101)*3600))+2
    i0=int(np.floor((30-max(bla))*3600))-2; i1=int(np.ceil((30-min(bla))*3600))+2
    box=dem.a[i0:i1+1,j0:j1+1]
    ii,jj=np.unravel_index(np.argmin(box),box.shape)
    minimum=dict(height_m=float(box[ii,jj]),lon=101+(j0+jj)/3600,lat=30-(i0+ii)/3600,
                 rectangle_lon=[101+j0/3600,101+j1/3600],rectangle_lat=[30-i1/3600,30-i0/3600],
                 maximum_relief_bound_m=float(target['height_m']-np.min(box)))
    summary = dict(grid_points=len(rows), evaluated=len(valid), near_6200=len(near),
                   conservative_neighbourhood_minimum=minimum,
                   near_6200_visible=len(visible), near_6200_small=len(small),
                   joint_48_52km_count=len(near50),joint_48_52km_bounds=bounds(near50),
                   refined_survivors=len(survivors), refined_joint_48_52km_count=len(fine50),
                   refined_joint_48_52km_bounds=bounds(fine50),
                   near_6200_bounds=bounds(near), visible_bounds=bounds(visible), small_bounds=bounds(small),
                   nearest_matches=sorted(fine50 if fine50 else survivors, key=lambda r: abs(r['height_difference_m']-6200))[:12])
    write_json(out/'search-summary.json',summary)
    print(summary)

if __name__ == '__main__':
    main()
