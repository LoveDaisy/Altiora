"""Matching-direction satellite terrain plates; cameras are explicit source or centroid references."""
from dataclasses import asdict
from pathlib import Path
import gc,json,math
import numpy as np
from altiora.settlements import terrain,bounds_for,write_json
from altiora.render3d import CameraSpec,AtmosphereStyle,render_perspective_satellite
from altiora.imagery import load_imagery_for_camera
from altiora.viz import plot_3d_plate
from altiora.article1 import S2_CREDIT
from altiora.metrics import compute_metrics,TargetSector,destination
from altiora.peaks import Viewpoint



def camera_bounds(lat,lon,azimuth,hfov,far):
    """Frustum footprint plus 12km buffer for near enhancement and shadows."""
    az=np.linspace(azimuth-hfov/2,azimuth+hfov/2,81)
    la,lo=destination(lat,lon,az[:,None],np.linspace(0,far,81)[None,:])
    pad=12000/111000;px=pad/max(.15,math.cos(math.radians(lat)))
    return float(la.min()-pad),float(la.max()+pad),float(lo.min()-px),float(lo.max()+px)


def plates(out,mode='enhanced',threads=4,files=None):
    out=Path(out);doc=json.loads((out/'pareto_frontier_glo30.json').read_text());c=json.loads((out/'discovery_candidates.json').read_text());byid={r['settlement']['geonameid']:r for r in doc['settlements']};
    if (out/'abyss_wall_glo30.json').exists():
        byid.update({r['settlement']['geonameid']:r for r in json.loads((out/'abyss_wall_glo30.json').read_text())['settlements'] if r['settlement']['geonameid'] not in byid})
    records=json.loads((out/'render_evidence.json').read_text())['plates'] if files else {}
    for item in c['terrain_plates']:
        if files and item['file'] not in files:continue
        r=byid[item['geonameid']];s=r['settlement'];name=item['file'];distance=r.get('distance_m',50000.)
        eye=dict(s,lat=item.get('camera_lat',s['lat']),lon=item.get('camera_lon',s['lon']));basis=item.get('position_basis','GeoNames 聚落参考点')
        az=item.get('azimuth_deg',r['primary_wall_bearing_deg']);far=item.get('max_dist_m',min(100000,max(15000,distance+10000)));hfov=item.get('hfov_deg',65.)
        print(f'[terrain] {s["name"]} {mode} heading={az:.1f} far={far/1000:.0f}km',flush=True)
        dem,sources=terrain(camera_bounds(eye['lat'],eye['lon'],az,hfov,far),30)
        camera=CameraSpec(eye['lat'],eye['lon'],eye_height_m=2.,azimuth_deg=az,pitch_deg=item.get('pitch_deg',max(5,min(17,r.get('summit_angle_deg',12.)*.45))),hfov_deg=hfov,width=2800,height=1500,max_dist_m=far,near_clip_m=item.get('near_clip_m',0.))
        style=AtmosphereStyle(erosion_fade_start_m=4000,erosion_fade_end_m=9000,sun_azimuth_deg=(az-65)%360,sun_elevation_deg=35)
        imagery=load_imagery_for_camera(camera.lat,camera.lon,az,hfov,far,zoom=14,max_workers=min(threads,8))
        if imagery.missing_tiles or imagery.tiles_loaded!=len(imagery.tile_sources):raise ValueError('Missing imagery provenance')
        result=render_perspective_satellite(dem,imagery,camera,mode,style)
        camera_wall=compute_metrics(dem,Viewpoint('plate-eye',s['name'],s['ascii_name'],eye['lat'],eye['lon'],'source_or_centroid_reference'),sector=TargetSector(az,hfov/2,3000,far,.25))
        plot_3d_plate(result,title=item['caption'],subtitle=f"{s['ascii_name']} · {basis} · 朝向 {az:.0f}° · 卫星纹理地形模拟",footnote='不是实拍机位复原；30 米地形'+('，近景约 10 米增强。' if mode=='enhanced' else '，忠实几何。')+(f' 近旁 {camera.near_clip_m:.0f} 米仅作渲染避让。' if camera.near_clip_m else '')+'\n'+S2_CREDIT+' · CC BY-NC-SA 4.0',markers=[],out_path=out/name)
        records[name]=dict(caption=item['caption'],geonameid=s['geonameid'],mode=mode,camera=asdict(camera),camera_wall_check=camera_wall,photo_direction_basis=item.get('photo_direction_basis'),position_basis=basis,camera_ground_m=result.cam_elev_m-2,style=asdict(style),erosion=asdict(result.erosion) if result.erosion else None,dem_sources=sources,imagery=dict(layer='s2cloudless-2024_3857',zoom=14,tiles_loaded=imagery.tiles_loaded,missing_tiles=imagery.missing_tiles,source_tiles=imagery.tile_sources),photo_pairing_scope=item.get('photo_pairing_scope','same settlement and mountain-wall direction; exact camera co-location unverified'))
        write_json(out/'render_evidence.json',dict(plates=records));del dem,imagery,result;gc.collect()
