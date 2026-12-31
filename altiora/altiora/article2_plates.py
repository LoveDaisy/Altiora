"""Satellite-textured counterfactual plates with locked camera/FOV contracts."""
from dataclasses import asdict,replace
import gc,json,math
import numpy as np
import matplotlib.pyplot as plt
from altiora.dem import load_dem_around
from altiora.imagery import load_imagery_for_camera
from altiora.peaks import Viewpoint
from altiora.metrics import destination,sightline_profile,TargetSector
from altiora.article2_terrain import modify_meili
from altiora.article2_compute import json_write,dem_sources,load_sector_dem
from altiora.render3d import (CameraSpec,AtmosphereStyle,render_perspective_satellite,project_point_to_pixel)
from altiora.viz import apply_editorial_style,_add_header_and_footer,PAPER_BG
from altiora.article1 import S2_CREDIT

CAPTIONS={
 'sim01_meili_valley_fill_compare.png':('把脚下的峡谷一路填平：眼平线上雪山没动，压迫感却大打折扣','飞来寺 → 梅里 · 三态同一镜头；从幽深峡谷到半填，再到与眼齐平的台地'),
 'sim02_meili_wings_compare.png':('峰顶和中心剖面不动，两翼仍能改变山墙','飞来寺 → 梅里 · 三态同一镜头；只改变远山两侧，保留中心两侧各 700 m 保护带'),
 'sim03_gongga_window_shift.png':('沿山梁移开 10 米，一道近坡吞掉远处的雪尖','大渡河山梁 → 贡嘎 · 保持朝向与视场，眼高均为当地地面 +2 m'),
 'sim04_namcha_parallax_shift.png':('横移约 87 米，近坡像帘子一样让开','南迦巴瓦东侧峡谷 · 同一远脊、同一朝向与视场；眼位随地面升降')}


def _plate(out,name,renders,labels,note,markers=None):
    apply_editorial_style()
    n=len(renders);fig,axes=plt.subplots(n,1,figsize=(12,4.1*n+2.3))
    fig.subplots_adjust(left=.045,right=.955,top=.88 if n==3 else .84,bottom=.105 if n==3 else .14,hspace=.22)
    for i,(ax,render,label) in enumerate(zip(axes,renders,labels)):
        ax.imshow(render.image_rgb);ax.set_axis_off()
        if name.startswith('sim01'):
            f=render.camera.width/(2*math.tan(math.radians(render.camera.hfov_deg)/2))
            eye_row=render.camera.height/2+f*math.tan(math.radians(render.camera.pitch_deg))
            ax.axhline(eye_row,color='white',ls=(0,(4,5)),lw=.65,alpha=.8)
            ax.text(render.camera.width-30,eye_row-18,'眼平线',ha='right',fontsize=8,color='white')
        ax.set_title(label,loc='left',fontsize=12,pad=8,color='#1E2226')
        if markers:
            for m in markers:
                if m.get('states') is not None and i not in m['states']:continue
                xy=project_point_to_pixel(render.camera,render.cam_elev_m,m['lat'],m['lon'],m['elev_m'])
                if xy and 0<xy[0]<render.camera.width and 0<xy[1]<render.camera.height:
                    ax.annotate(m['label'],xy=xy,xytext=(xy[0]+m.get('dx',80),xy[1]-m.get('dy',100)),
                        color='white',fontsize=10,arrowprops=dict(arrowstyle='->',color='white'),
                        bbox=dict(boxstyle='round,pad=.25',fc='#26353B',alpha=.75,ec='none'))
    title,sub=CAPTIONS[name]
    foot='Copernicus DEM GLO-30 · 三维地形模拟 · EOX 影像衍生 CC BY-NC-SA 4.0\n'+S2_CREDIT+'\n'+note
    _add_header_and_footer(fig,title,sub,foot,left=.045,top_title=.97,top_sub=.94)
    fig.savefig(out/name,dpi=300,facecolor=PAPER_BG);plt.close(fig)


def _render(dem,imagery,camera,mode,style,reference=None):
    if imagery.missing_tiles:raise ValueError('Incomplete satellite imagery coverage')
    print(f'[render/{mode}] {camera.lat:.6f},{camera.lon:.6f}',flush=True)
    return render_perspective_satellite(dem,imagery,camera,mode=mode,style=style,enhancement_reference=reference)


def _record(render,edit=None):
    return dict(camera=asdict(render.camera),absolute_eye_m=render.cam_elev_m,
                erosion=asdict(render.erosion) if render.erosion else None,edit=edit)


def _depth_difference(a,b):
    common=np.isfinite(a.depth_m)&np.isfinite(b.depth_m)
    change=np.isfinite(a.depth_m)!=np.isfinite(b.depth_m)
    # Ray marching has terrain-dependent step scheduling; report stable geometric
    # changes >2 m and sky changes, separate from shading/texture differences.
    change[common]|=abs(a.depth_m[common]-b.depth_m[common])>2.
    return dict(changed_depth_pixels=int(change.sum()),total_pixels=change.size,
                geometric_depth_threshold_m=2.)


def plates(out,doc,mode,threads):
    by={r['observer']['key']:r for r in doc['viewpoints']};records={}
    r=by['meili_feilaisi'];v=Viewpoint(**r['observer']);az=r['azimuth_deg']
    dem=load_sector_dem(v,TargetSector(az-8,60.,1000.,34000.),margin_km=3.)
    camera=CameraSpec(v.lat,v.lon,eye_height_m=2,azimuth_deg=az-8,pitch_deg=6.,hfov_deg=70.,
                      width=2800,height=1100,max_dist_m=34000.)
    # No sharpening on the edited valley/slope or the protected mountain wall:
    # distant silhouette is native; identical baseline enhancement in all states.
    style=AtmosphereStyle(erosion_fade_start_m=6500,erosion_fade_end_m=12000,sun_azimuth_deg=225,sun_elevation_deg=25)
    imagery=load_imagery_for_camera(v.lat,v.lon,camera.azimuth_deg,camera.hfov_deg,camera.max_dist_m,zoom=14,max_workers=min(threads,4))
    base=_render(dem,imagery,camera,mode,style,dem)
    for filename,kinds,labels in [
      ('sim01_meili_valley_fill_compare.png',['hidden_fill','flat_to_eye'],['真实地形：眼平线以下深谷幽暗下坠','假想：谷地填高一半（+718 m），眼平线上方雪山不变，脚下实地开始浮起','假想：峡谷一路填平到飞来寺海拔——眼平线上方雪山仍未变，却退回平地望山']),
      ('sim02_meili_wings_compare.png',['lower_wings','broaden_wings'],['真实地形','假想：两翼降低，中心不变','假想：两翼抬宽，中心不变'])]:
        renders=[base];states=[_record(base,{'kind':'real'})]
        for kind in kinds:
            edited,spec=modify_meili(dem,v,az,kind)
            render=_render(edited,imagery,camera,mode,style,dem)
            states.append(_record(render,spec));renders.append(render)
            del edited
        diffs=[_depth_difference(base,rr) for rr in renders[1:]]
        if filename.startswith('sim01') and diffs[1]['changed_depth_pixels']<100:raise ValueError('Flat-to-eye valley fill has no visible geometry effect')
        if filename.startswith('sim02') and any(d['changed_depth_pixels']<100 for d in diffs):raise ValueError('Wing edits lack visible effect')
        marks=None
        _plate(out,filename,renders,labels,'两次填谷均严格保持眼平线上方梅里山墙不动，仅抬高眼平线以下谷地。真实影像纹理沿用。' if filename.startswith('sim01') else '所有假想态沿用真实影像纹理与同一组地形锐化；纹理不是改造后实拍。',markers=marks)
        records[filename]=dict(mode=mode,style=asdict(style),states=states,depth_comparisons=diffs,dem_sources=dem_sources(dem),
            imagery={'layer':'s2cloudless-2024_3857','zoom':14,'tiles_loaded':imagery.tiles_loaded,'source_tiles':imagery.tile_sources},
            comparison='identical camera and baseline 10m displacement; only declared native terrain edit varies')
        del renders[1:];gc.collect()
    del base,dem,imagery;gc.collect()
    # Gongga: same historical geodesic transect, uniform k=.13 and native DEM target.
    r=by['gongga_dadu'];v=Viewpoint(**r['observer']);dem=load_dem_around(v.lat,v.lon,65,2)
    style=AtmosphereStyle(erosion_fade_start_m=14500,erosion_fade_end_m=23500,sun_azimuth_deg=225,sun_elevation_deg=25)
    camera=CameraSpec(v.lat,v.lon,azimuth_deg=r['azimuth_deg'],pitch_deg=6.6,hfov_deg=22,
        width=2800,height=1250,max_dist_m=62000.)
    imagery=load_imagery_for_camera(camera.lat,camera.lon,camera.azimuth_deg,camera.hfov_deg,camera.max_dist_m,zoom=14,max_workers=min(threads,4))
    renders=[];states=[]
    for m in (175.,185.):
        la,lo=destination(v.lat,v.lon,90,m);cam=replace(camera,lat=float(la),lon=float(lo))
        render=_render(dem,imagery,cam,mode,style);renders.append(render);states.append(_record(render,{'observer_shift_east_from_A_m':m}))
    for render,state in zip(renders,states):
        xy=project_point_to_pixel(render.camera,render.cam_elev_m,r['target']['lat'],r['target']['lon'],r['target']['dem_elev_m'])
        u,vv=[int(round(t)) for t in xy]
        patch=render.depth_m[vv-2:vv+3,u-2:u+3];finite=patch[np.isfinite(patch)]
        state['target_direction_pixel']=[u,vv]
        state['target_direction_patch_max_depth_m']=float(finite.max()) if len(finite) else None
    if states[0]['target_direction_patch_max_depth_m']<40000 or states[1]['target_direction_patch_max_depth_m']>2000:
        raise ValueError('Gongga tip does not undergo a rendered far-to-near occlusion')
    _plate(out,'sim03_gongga_window_shift.png',renders,['山梁 +175 m：前山上方还留一角远峰','山梁 +185 m：近坡升入视线，远峰被挡'],
        '两站相隔 10 m；近景锐化在 23.5 km 前归零，26 km 前景山脊与贡嘎远峰保持原始轮廓。',
        markers=[dict(lat=r['target']['lat'],lon=r['target']['lon'],elev_m=r['target']['dem_elev_m'],label='贡嘎方向',dx=130,dy=140)])
    records['sim03_gongga_window_shift.png']=dict(mode=mode,style=asdict(style),states=states,
        dem_sources=dem_sources(dem),imagery={'layer':'s2cloudless-2024_3857','zoom':14,'tiles_loaded':imagery.tiles_loaded,'source_tiles':imagery.tile_sources},
        shift_m=10.,comparison='same world heading, FOV, +2m relative eye; camera ground follows native surface')
    del renders,dem,imagery;gc.collect()
    # Namcha: original A/B endpoints; heading fixed in world coordinates, not re-aimed.
    v=Viewpoint('namcha_A','东崖A','East cliff A',29.618160348471516,95.4037638798517,'namcha_barwa')
    # B was the 87.34058m endpoint used in public/namcha-track/track.json.
    end_lat,end_lon=NAMCHA_B
    dem=load_dem_around(v.lat,v.lon,49,2)
    camera=CameraSpec(v.lat,v.lon,azimuth_deg=284.1673400428938,pitch_deg=10.,hfov_deg=44.,
        width=2800,height=1400,max_dist_m=45000.)
    style=AtmosphereStyle(erosion_fade_start_m=6500,erosion_fade_end_m=14000,sun_azimuth_deg=225,sun_elevation_deg=25)
    imagery=load_imagery_for_camera(v.lat,v.lon,camera.azimuth_deg,camera.hfov_deg,camera.max_dist_m,zoom=14,max_workers=min(threads,4))
    renders=[];states=[]
    for lat,lon in [(v.lat,v.lon),(end_lat,end_lon)]:
        cam=replace(camera,lat=lat,lon=lon);render=_render(dem,imagery,cam,mode,style)
        states.append(_record(render));renders.append(render)
    marker=dict(lat=29.67364949448777,lon=95.14938764343974,elev_m=6053.133262804302,label='同一段远脊方向',dx=-400,dy=120)
    for render,state in zip(renders,states):
        xy=project_point_to_pixel(render.camera,render.cam_elev_m,marker['lat'],marker['lon'],marker['elev_m'])
        u,w=map(lambda x:int(round(x)),xy)
        patch=render.depth_m[max(0,w-2):w+3,max(0,u-2):u+3]
        finite=patch[np.isfinite(patch)]
        state['fixed_far_ridge_pixel']=[u,w]
        state['fixed_far_ridge_patch_range_m']=[float(finite.min()),float(finite.max())] if len(finite) else None
    if states[0]['fixed_far_ridge_patch_range_m'][1]>2000 or states[1]['fixed_far_ridge_patch_range_m'][0]<20000:
        raise ValueError('Namcha fixed far ridge failed near-to-far depth transition')
    _plate(out,'sim04_namcha_parallax_shift.png',renders,['A：近坡挡住这段远脊','B：沿地面横移约 87 m，远脊从近坡后露出'],
        '白色箭头追踪同一远脊方向；A 中该方向落在近坡上。两站都保持当地地面 +2 m 眼高。',markers=[marker])
    records['sim04_namcha_parallax_shift.png']=dict(mode=mode,style=asdict(style),states=states,
        dem_sources=dem_sources(dem),fixed_far_target=marker,imagery={'layer':'s2cloudless-2024_3857','zoom':14,'tiles_loaded':imagery.tiles_loaded,'source_tiles':imagery.tile_sources},
        shift_m=87.34058,comparison='same world heading/FOV; historical A and B; native ground plus 2m')
    json_write(out/'render_evidence.json',records)

# Filled from the locked historical track; kept as a scalar pair, never loaded
# from historical research at runtime (the installed CLI is self-contained).
NAMCHA_B=(29.617484908366453,95.404225070285)
