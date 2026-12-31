"""Bounded global benchmark computation and mechanism evidence."""
from __future__ import annotations
from dataclasses import asdict
import gc
import hashlib
import json
import math
from pathlib import Path
import numpy as np
from altiora.dem import load_dem_around, load_dem_region, default_cache_dir, tile_name
from altiora.peaks import Peak,Viewpoint
from altiora.metrics import compute_metrics,TargetSector,sightline_profile,destination
from altiora.viewshed import geodesic_distance_and_bearing
from altiora.article2_terrain import modify_meili

CATALOG=Path(__file__).parent/'data'/'article2_viewpoints.json'


def json_write(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')


def dem_sources(dem):
    sources=[]
    pins={p['file']:p for p in json.loads((Path(__file__).parent/'data/article2_dem_sources.json').read_text())['tiles']}
    for la in range(math.floor(dem.lat_south),math.floor(dem.lat_north)+1):
        for lo in range(math.floor(dem.lon_west),math.floor(dem.lon_east)+1):
            p=default_cache_dir()/tile_name(la,lo)
            if p.exists():
                with p.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
                expected=pins.get(p.name)
                if expected is None or expected['sha256']!=digest:
                    raise ValueError('DEM input differs from verified official object: '+p.name)
                sources.append({'file':p.name,'sha256':digest,'official_etag':expected['official_etag'],
                                'official_last_modified':expected['official_last_modified'],'url':expected['url']})
    return sources


def load_sector_dem(observer,sector,margin_km=2.):
    az=np.linspace(sector.azimuth_deg-sector.half_span_deg,sector.azimuth_deg+sector.half_span_deg,101)
    la,lo=destination(observer.lat,observer.lon,az,sector.far_m)
    la=np.r_[la,observer.lat];lo=np.r_[lo,observer.lon]
    pad=margin_km/111.195
    return load_dem_region(float(la.min()-pad),float(la.max()+pad),
                           float(lo.min()-pad/math.cos(math.radians(observer.lat))),
                           float(lo.max()+pad/math.cos(math.radians(observer.lat))))


def benchmark(out):
    results=[]
    for item in json.loads(CATALOG.read_text())['viewpoints']:
        v,p=Viewpoint(**item['observer']),Peak(**item['peak'])
        d,az=geodesic_distance_and_bearing(v.lat,v.lon,p.lat,p.lon)
        near=item['near_m'] or .65*d; far=item['far_m'] or 1.25*d
        print(f'[metrics] {v.key}: {far/1000:.1f} km',flush=True)
        sector=TargetSector(az,item['half_span_deg'],near,far)
        dem=load_sector_dem(v,sector)
        sources=dem_sources(dem)
        r=compute_metrics(dem,v,p,sector)
        r.update(coordinate_basis=item['coordinate_basis'],context_map=item['context_map'],coordinate_source=item.get('coordinate_source'),dem_sources=sources)
        results.append(r)
        print(f"  H={r['relief_m']:.0f} theta={r['summit_angle_deg']:.2f} Hsin={r['angle_reduced_height_m']:.0f} W={r['wall']['visible_width_deg']:.1f} area={r['wall']['angular_area_deg2']:.1f}",flush=True)
        del dem;gc.collect()
    doc=dict(schema_version=1,dem='Copernicus DEM GLO-30 AWS 2021 release',earth_radius_m=6371000.,refraction_k=.13,
        definitions={
            'relief_m':'local DEM summit elevation minus observer eye elevation',
            'angle_reduced_height_m':'relief_m * sin(summit_angle_deg); Beyond Elevation angle-reduced height, same formula as Part 2 draft; no psycho-perceptual calibration',
            'foreground_clearance_deg':'summit angle minus maximum terrain angle at r < target sector near_m; not full LOS',
            'wall':'target near_m <= r <= far_m above max(foreground horizon,0 degrees); distance band, not snow or named massif segmentation',
            'visible_width_deg':'sum of exposed azimuth cells; center_connected_width_deg excludes detached windows; extent includes gaps',
            'angular_area_deg2':'sum of target vertical angular excess * azimuth cell width',
            'solid_angle_sr':'integral of sin(target top)-sin(lower boundary) over azimuth',
            'void_fraction':'integral max(LOS-apparent terrain,0) dr / integral (LOS-min(apparent terrain,eye,target)) dr; profile-specific floor recorded',
            'hidden_share_of_void':'share of the sub-LOS area lying behind an earlier horizon sample',
            'summit_interior_clear':'sampled complete target ray excluding terminal 30 m; not certified surface attachment',
            'formula_reference':'Kai Xu (2023), Beyond Elevation, arXiv:2208.01600v2 https://arxiv.org/abs/2208.01600v2',
            'baseline':'spherical R=6371 km, k=.13; effective curvature R/(1-k); approximate tangent drop r²/(2 R_eff)',
            'scope':'18 curated finite observers, not range optima; partitions and sector edge censoring retained; widths across different sector windows are conditional'},
        catalog_sha256=hashlib.sha256(CATALOG.read_bytes()).hexdigest(),viewpoints=results)
    json_write(out/'metrics_world_viewpoints.json',doc)
    return doc


def meili_mechanism(out,record):
    v=Viewpoint(**record['observer']);target=record['target'];az=record['azimuth_deg']
    dem=load_sector_dem(v,TargetSector(**record['sector']))
    rows={}; profiles={}; skylines={}
    # Dense centre profiles support the figure, separate from broader sector summaries.
    for kind in ['real','hidden_fill','hidden_dig','visible_raise','lower_wings','broaden_wings']:
        edited,spec=modify_meili(dem,v,az,kind)
        p=sightline_profile(edited,v,target['lat'],target['lon'],target['dem_elev_m'],step_m=5.)
        r=np.array(p['distance_m']);h=np.array(p['apparent_terrain_m']);eye=p['observer_eye_m']
        angles=np.rad2deg(np.arctan2(h[1:]-eye,r[1:]))
        # Compare horizon of ALL terrain before/through the edited region, not just the edit mask.
        rows[kind]=dict(edit=spec,void_fraction=p['void_fraction'],void_area_m2=p['void_area_m2'],
            max_angle_through_10km_deg=float(angles[r[1:]<=10000].max()),
            observer_eye_m=eye)
        profiles[kind]=p
        metric=compute_metrics(edited,v,Peak(**record['peak']),TargetSector(**record['sector']))
        skylines[kind]=metric['skyline']
        rows[kind]['wall']=metric['wall']
        if kind in ('lower_wings','broaden_wings'):
            if p['terrain_m']!=profiles['real']['terrain_m']:raise ValueError('Wing edit changed centre profile')
        del edited
    base=profiles['real'];r=np.array(base['distance_m']);z=np.array(base['apparent_terrain_m']);eye=base['observer_eye_m']
    # Compare the above-eye mountain geometry, retaining below-eye prefix changes
    # separately. The 8km visible positive control must increase that geometry.
    maxangle=lambda p: np.maximum.accumulate(np.rad2deg(np.arctan2(np.array(p['apparent_terrain_m'])[1:]-eye,r[1:])))
    b=maxangle(base)
    mountain_b=np.maximum(b,0.)
    for kind in ['hidden_fill','hidden_dig']:
        raw_delta=float(abs(maxangle(profiles[kind])-b).max())
        delta=float(abs(np.maximum(maxangle(profiles[kind]),0.)-mountain_b).max())
        rows[kind]['all_elevations_prefix_horizon_change_deg']=raw_delta
        rows[kind]['max_center_above_eye_horizon_change_deg']=delta
        rows[kind]['invariance_domain']='mountain geometry at or above eye-level; low foreground is not claimed invariant'
        sector_change=max(float(np.max(abs(np.maximum(np.array(skylines[kind][k]),0.)-np.maximum(np.array(skylines['real'][k]),0.)))) for k in ('foreground_deg','target_deg'))
        rows[kind]['max_sector_above_eye_horizon_change_deg']=sector_change
        if sector_change>1e-9:raise ValueError(f'{kind} changes visible sector horizon: {sector_change}')
        if delta>1e-9:raise ValueError(f'{kind} crosses foreground horizon: {delta}')
    delta=float((np.maximum(maxangle(profiles['visible_raise']),0.)-mountain_b).max())
    rows['visible_raise']['max_center_above_eye_horizon_change_deg']=delta
    if delta<.1:raise ValueError('Visible slope control failed to change geometry')
    evidence=dict(states=rows,profiles=profiles,observer=asdict(v),target=target,
                  conditions={'earth_radius_m':6371000,'refraction_k':.13,'profile_step_m':5.})
    json_write(out/'mechanism_evidence.json',evidence)
    return evidence
