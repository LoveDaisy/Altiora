"""Targeted same-sector GLO30 extension; never reruns the global broad scan."""
from pathlib import Path
from datetime import datetime, timezone
import json, gc
import numpy as np
from altiora.metrics import TargetSector, compute_metrics
from altiora.peaks import Viewpoint
from altiora.settlements import (terrain, precision_bounds, precision_tiles, bounds_for,
    horizon_batch, broad_metrics, FAR, HALF, NEAR, write_json)

# Ten owner leads plus five explicit high-drop leads in the delivered broad catalog.
ADDITIONAL_IDS=(6559506,2658126,1283546,1283018,1268403,3693981,3693028,
                6379694,2782115,3176577,6620445,3165526,1283333,3695321,6379697)
CONTROL_IDS=(6534731,2661209,3169851,1849876)


def calibration():
    r=dict(geonameid='feilaisi-calibration',name='飞来寺 → 梅里',ascii_name='Feilaisi → Meili',
           lat=28.44121,lon=98.87596,region='hengduan',population=None,
           role='Article 2 calibration reference; not an Article 3 discovery')
    # Exactly the broad-stage direction rule used for all settlement rows.
    dem, sources=terrain(bounds_for([r]),90)
    az=np.arange(0.,360.,2.)
    radii=np.unique(np.r_[np.arange(30,1000,60),np.arange(1000,3000,100),np.arange(3000,FAR,300),FAR])
    a=horizon_batch(dem.elev,dem.lat_north,dem.lon_west,dem.dlat,dem.dlon,
                    np.array([[r['lat'],r['lon']]]),az,radii)[0]
    return broad_metrics(r,a,az), sources


def evaluate(row):
    dem,sources=terrain(precision_bounds(row),30,required_tiles=precision_tiles(row))
    sector=TargetSector(row['primary_wall_bearing_deg'],HALF,NEAR,FAR,.25)
    v=Viewpoint(str(row['geonameid']),row['name'],row['ascii_name'],row['lat'],row['lon'],'centroid_or_calibration')
    m=compute_metrics(dem,v,sector=sector)
    m.update(settlement=row,primary_wall_bearing_deg=sector.azimuth_deg,
             dem_source_files=[s['file'] for s in sources])
    return m,sources


def scan(out,probe=False):
    out=Path(out);b=json.loads((out/'settlement_scan_regions.json').read_text())
    p=json.loads((out/'pareto_frontier_glo30.json').read_text());byid={r['geonameid']:r for r in b['settlements']}
    base=[r['settlement'] for r in p['settlements']]
    if set(ADDITIONAL_IDS)&{r['geonameid'] for r in base}:raise ValueError('Additional sample overlaps base')
    f,fs=calibration()
    rows=([f]+[byid[k] for k in CONTROL_IDS+(6559506,1271631,6941691)]) if probe else base+[byid[k] for k in ADDITIONAL_IDS]+[f]
    results=[];sources={};started=datetime.now(timezone.utc).isoformat()
    for i,row in enumerate(rows):
        print(f'[abyss] {i+1}/{len(rows)} {row["name"]}',flush=True)
        m,ss=evaluate(row);results.append(m);sources.update({s['file']:s for s in ss})
        print('  wall={:.1f} drop={:.1f} area={:.1f} plunge={:.1f}'.format(m['wall']['angular_area_deg2'],m['same_sector_valley_drop_m'],m['same_sector_downward_area_deg2'],m['same_sector_max_plunge_deg']),flush=True)
        write_json(out/('abyss_probe.json' if probe else 'abyss_wall_glo30.json'),dict(
            schema_version=1,stage='GLO-30',earth_radius_m=6371000,refraction_k=.13,
            started_utc=started,completed_utc=datetime.now(timezone.utc).isoformat(),
            base_geonameids=[r['geonameid'] for r in base],additional_geonameids=list(ADDITIONAL_IDS),
            calibration_id=f['geonameid'],calibration_direction_sources=fs,
            definitions=dict(direction='GLO90 circular maximum visible-area 80-degree sector held fixed for GLO30, including calibration',
                visibility='Strictly increasing apparent elevation records from 0.5m outward; all nearer terrain occludes; minimum reported abyss range 100m',
                intervening='Only rays with far wall above foreground and eye level; negative visible records necessarily precede that wall',
                drop='Maximum observer_eye_m minus uncurved terrain elevation among visible negative-angle records',
                plunge='Maximum downward angle per ray; area is midpoint sum plunge * 0.25 degrees; mean includes zero rays across all 80 degrees',
                limits='Finite DSM samples; no buildings/trees/weather/accessibility or aesthetic claims. Near clip never applies to metrics.'),
            settlements=results,dem_sources=list(sources.values())))
        gc.collect()
    return results


if __name__=='__main__':
    import argparse
    from altiora.cli import _cap_cpu_threads
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('out',type=Path);parser.add_argument('--probe',action='store_true');parser.add_argument('--threads',type=int,default=4)
    args=parser.parse_args();_cap_cpu_threads(args.threads);scan(args.out,args.probe)
