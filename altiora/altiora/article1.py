"""Reproducible publication kit for 寻找高山（一）; source data stay in external caches."""
from __future__ import annotations

from dataclasses import asdict, replace
import gc
import hashlib
import html
import json
import math
import platform
from pathlib import Path

import numpy as np
from PIL import Image

from altiora.dem import load_dem_around, load_dem_region
from altiora.imagery import load_imagery_for_camera
from altiora.peaks import ENVELOPE_PEAK_KEYS, PEAKS, VIEWPOINTS
from altiora.render3d import AtmosphereStyle, CameraSpec, render_perspective_satellite, project_point_to_pixel
from altiora.viewshed import (assess_viewpoint, compute_summit_viewshed,
    geodesic_distance_and_bearing, effective_earth_radius)
from altiora.viz import (plot_namcha_scatter, plot_namcha_summit_360,
    plot_peaks_envelope, plot_3d_plate)
from altiora.article1_concepts import plot_prominence_diagram, plot_world_prominence

DEM_CREDIT = '© DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA; all rights reserved'
S2_CREDIT = 'EOxCloudless https://cloudless.eox.at by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2024)'
DATA_SOURCES = [
    {'name': 'Copernicus DEM GLO-30, AWS 2021 release',
     'url': 'https://registry.opendata.aws/copernicus-dem/', 'author': DEM_CREDIT,
     'license': 'Copernicus DEM License (free use, adaptation and redistribution with attribution)',
     'license_url': 'https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM'},
    {'name': 'EOX Sentinel-2 Cloudless 2024', 'url': 'https://eox.at/2025/03/sentinel-2-cloudless-2024/',
     'author': S2_CREDIT, 'license': 'CC BY-NC-SA 4.0', 'license_url': 'https://creativecommons.org/licenses/by-nc-sa/4.0/'}]

# camera framing is explicit; all geographic observer identities are in peaks.py.
ELEVATED_CAMERA_EYE_M = 22.0
ELEVATED_CAMERA_SCENES = frozenset({'namcha_cliff', 'gyala_south', 'namcha_suosong'})
OMIT_ARROW_SCENES = frozenset({'namcha_cliff'})

SCENES = [
    ('sim01_everest_ebc.png', 'everest_ebc', '从绒布河谷望珠穆朗玛峰', 30., 8., 32_000., 0.),
    ('sim02_rakaposhi_kkh.png', 'rakaposhi_kkh', '从喀喇昆仑公路望拉卡波希峰', 50., 13., 38_000., 0.),
    ('sim03_namcha_cliff.png', 'namcha_cliff', '从雅鲁藏布江东侧悬崖望南迦巴瓦', 55., 8., 52_000., 0.),
    ('sim04_namcha_suosong.png', 'namcha_suosong', '从索松村河谷高台望南迦巴瓦', 50., 10.5, 42_000., -1.5),
    ('sim05_nanga_fairy_meadows.png', 'nanga_fairy_meadows', '从童话草甸望南迦帕尔巴特峰', 50., 11., 36_000., 0.),
    ('sim06_nanga_indus.png', 'nanga_indus', '从印度河北岸望南迦帕尔巴特峰', 45., 6., 55_000., 0.),
    ('sim07_kangchenjunga_darjeeling.png', 'kangchenjunga_darjeeling', '从大吉岭丘陵远眺干城章嘉峰', 34., 5., 88_000., 0.),
    ('sim08_gyala_peri.png', 'gyala_south', '加拉白垒峰南坡：近距离仰望陡壁', 66., 31., 26_000., 0.),
    ('sim09_gongga_dadu.png', 'gongga_dadu', '从大渡河山梁远眺贡嘎雪尖', 40., 4.8, 62_000., 1.5),
]


def check_peak_framing(render, assessment, allow_occluded=False) -> dict:
    """Reject clipped targets and arrows landing on much closer foreground terrain.

    This coarse render-depth guard supplements (and does not replace) visual review.
    A 500 m depth tolerance accommodates silhouette pixel sampling, not visibility proof.
    """
    a = assessment
    xy = project_point_to_pixel(render.camera, render.cam_elev_m, a.summit_lat, a.summit_lon, a.dsm_summit_m)
    if xy is None:
        raise ValueError('Target peak is behind the camera')
    u, v = map(lambda x:int(round(x)), xy)
    h, w = render.depth_m.shape
    if not (2 <= u < w-2 and 2 <= v < h-2):
        raise ValueError('Target peak is clipped by the frame')
    depths = render.depth_m[v-2:v+3,u-2:u+3]
    depths = depths[np.isfinite(depths)]
    dx = (a.summit_lon-render.camera.lon)*111320*math.cos(math.radians(render.camera.lat))
    dy = (a.summit_lat-render.camera.lat)*111320
    horizontal = math.hypot(dx,dy)
    dz = a.dsm_summit_m-render.cam_elev_m-horizontal**2/(2*effective_earth_radius())
    target = math.hypot(horizontal,dz)
    occluded = not len(depths) or float(depths.max()) < target-500
    if occluded and (not allow_occluded or not len(depths)):
        raise ValueError(f'Peak label would land on foreground terrain: target={target:.0f}m, rendered={float(depths.max()) if len(depths) else 0:.0f}m; recalibrate the observer')
    return {'status':'occluded' if occluded else 'clear', 'target_pixel':[u,v], 'target_range_m':round(target,1),
            'neighborhood_max_depth_m':round(float(depths.max()),1), 'foreground_tolerance_m':500}


def file_record(path: Path, kind: str, caption: str, **extra) -> dict:
    with Image.open(path) as im:
        size = list(im.size)
        dpi = [float(d) for d in im.info.get('dpi', [])]
    return dict(file=path.name, type=kind, caption=caption, dimensions_px=size,
                dpi=dpi, sha256=hashlib.sha256(path.read_bytes()).hexdigest(), **extra)


def write_preview(out: Path, manifest: dict) -> None:
    """Static HTML: works on file:// without JS, fetch, remote fonts or image dependencies."""
    esc = html.escape
    groups = [('concept_figure', '概念与数据'), ('data_figure', None),
              ('terrain_plate', '三维地形'), ('photograph', '开放许可实拍')]
    body = []
    for kind, title in groups:
        if title:
            body.append(f'<h2>{title}</h2>')
        for a in manifest['assets']:
            if a['type'] != kind:
                continue
            credit = a['author'] + ' · ' + a['license']
            links = ''
            if a.get('source_page_url'):
                links += f' · <a href="{esc(a["source_page_url"], quote=True)}">原文件页</a>'
            if a.get('license_url'):
                links += f' · <a href="{esc(a["license_url"], quote=True)}">许可</a>'
            w, h = a['dimensions_px']
            body.append(f'<figure id="{esc(a["file"])}"><a href="{esc(a["file"])}"><img src="{esc(a["file"])}" width="{w}" height="{h}" alt="{esc(a["caption"])}"></a><figcaption><b>{esc(a["caption"])}</b><p>{esc(a["file"])} · {w} × {h} px</p><p>{esc(credit)}{links}</p><p>{esc(a.get("changes", ""))}</p></figcaption></figure>')
    gaps = ''.join(f'<li><b>{esc(g["scene"])}</b>：{esc(g["reason"])}</li>' for g in manifest.get('gaps', []))
    sources = ''.join(f'<p>{esc(s["name"])} · {esc(s["author"])} · <a href="{esc(s["license_url"], quote=True)}">{esc(s["license"])}</a></p>' for s in DATA_SOURCES)
    page = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>寻找高山（一）· 配图全册</title><style>
*{box-sizing:border-box}body{margin:0;background:#FAF8F3;color:#1E2226;font:16px/1.8 system-ui,"PingFang SC","Noto Sans CJK SC",sans-serif}main{max-width:1320px;margin:auto;padding:48px 24px}h1{font-size:38px;letter-spacing:.04em}h2{margin-top:64px;border-top:1px solid #C8C2B6;padding-top:20px}figure{margin:36px 0 60px}img{display:block;width:100%;height:auto}figcaption{padding:18px 0;max-width:1100px}p{margin:.3em 0;color:#525860}figcaption p{font-size:13px;overflow-wrap:anywhere}a{color:#2B6A99}footer{border-top:1px solid #C8C2B6;padding-top:24px;font-size:13px}li{margin:12px 0}</style><main><p>ALTIORA / 寻找高山</p><h1>一座山，究竟有多高？</h1><p>《寻找高山（一）》配图全册。点击任意配图打开原尺寸；本页及所有图像均可离线查看。</p>'''
    page += ''.join(body) + '<h2>素材缺口与分辨率记录</h2><ul>' + gaps + '</ul><footer><h3>地形与卫星底图署名</h3>' + sources + '<p>三维图为卫星纹理地形模拟；详细相机、计算口径、模式及文件指纹见 <a href="manifest.json">manifest.json</a>。复现方法见 <a href="../README.md">专题说明</a>。</p></footer></main></html>'
    (out / 'preview.html').write_text(page, encoding='utf-8')


def run_article1(out_dir: Path, mode: str = 'enhanced', threads: int = 4,
                 only: str | None = None) -> dict:
    from altiora.cli import _cap_cpu_threads
    _cap_cpu_threads(threads)
    if mode not in ('enhanced', 'faithful'):
        raise ValueError('mode must be enhanced or faithful')
    out_dir.mkdir(parents=True, exist_ok=True)
    assets = []
    command = f'uv run --project altiora altiora article1 --threads {threads} --mode {mode} --out-dir <output>'
    common = dict(author='Altiora', license='CC BY 4.0 (Altiora visualization); underlying terrain data terms also apply',
                  license_url='https://creativecommons.org/licenses/by/4.0/',
                  sources=DATA_SOURCES[:1], reproduction={'command': command}, changes='原始计算与排版；地形及影像来源署名见本页页尾。')
    if only != 'terrain':
        for name, caption, plot in [
            ('fig01_prominence_diagram.png', '地形凸起度：从关键鞍部量到峰顶', plot_prominence_diagram),
            ('fig02_world_prominence_top20.png', '世界凸起度前二十：海拔与独立程度', plot_world_prominence)]:
            plot(out_dir / name)
            entry = file_record(out_dir / name, 'concept_figure' if name.startswith('fig01') else 'data_figure', caption, **common)
            if name.startswith('fig01'):
                entry['sources'] = [{'name':'Original analytic two-peak conceptual surface; no real terrain', 'author':'Altiora'}]
            else:
                entry['sources'] = json.loads((Path(__file__).parent / 'data' / 'prominence.json').read_text())['sources']
            assets.append(entry)
        results = {}
        for key in ENVELOPE_PEAK_KEYS:
            print(f'[viewshed] {key}', flush=True)
            peak = PEAKS[key]
            dem = load_dem_around(peak.lat, peak.lon, radius_km=80, margin_km=5)
            results[key] = compute_summit_viewshed(dem, peak, search_radius_m=peak.search_radius_m)
            del dem
            gc.collect()
        dem = load_dem_region(29.15, 29.75, 101.65, 102.45)
        gongga = assess_viewpoint(dem, VIEWPOINTS['gongga_dadu'], PEAKS['gongga'])
        for name, keys, point in [('fig05_peaks_envelope_4.png', ENVELOPE_PEAK_KEYS[:4], None),
                                  ('fig06_peaks_envelope_5.png', ENVELOPE_PEAK_KEYS, gongga)]:
            plot_peaks_envelope({k:results[k] for k in keys}, point, out_dir / name)
            assets.append(file_record(out_dir / name, 'data_figure', f'{len(keys)} 座名山的距离—高差包络线', **common,
                parameters={'peaks':keys, 'radius_km':80, 'az_step_deg':.15, 'el_step_deg':.1, 'exclusion_m':500,
                            'summit':'local DSM peak coordinate with nominal elevation', 'gongga':asdict(point) if point else None}))
        del results, dem
        gc.collect()
        peak = PEAKS['namcha_barwa']
        dem = load_dem_around(peak.lat, peak.lon, radius_km=52, margin_km=5)
        suosong = assess_viewpoint(dem, VIEWPOINTS['namcha_suosong'], peak)
        cliff = assess_viewpoint(dem, VIEWPOINTS['namcha_cliff'], peak)
        panorama = compute_summit_viewshed(dem, peak, r_max_m=50_000, az_step_deg=.12, search_radius_m=peak.search_radius_m)
        plot_namcha_scatter(panorama, suosong, cliff, out_dir / 'fig04_namcha_scatter.png')
        gp = PEAKS['gyala_peri']
        dist, az = geodesic_distance_and_bearing(panorama.summit_lat, panorama.summit_lon, gp.lat, gp.lon)
        el = math.degrees(math.atan2(gp.nominal_elev_m - panorama.used_summit_m - dist**2 / (2*effective_earth_radius()), dist))
        plot_namcha_summit_360(panorama, suosong, cliff, az, el, out_dir / 'fig03_namcha_summit_360.png')
        for name, caption in [('fig03_namcha_summit_360.png','南迦巴瓦峰顶 360° 通视全景'),
                              ('fig04_namcha_scatter.png','南迦巴瓦：无人悬崖与人间村落')]:
            assets.append(file_record(out_dir / name, 'data_figure', caption, **common,
                parameters={'radius_km':50, 'az_step_deg':.12, 'el_step_deg':.1, 'exclusion_m':500,
                            'summit':'local DSM peak coordinate with nominal elevation',
                            'suosong':asdict(suosong), 'cliff':asdict(cliff)}))
        del dem, panorama
        gc.collect()
    if only != 'charts':
        for name, key, caption, hfov, pitch, far, offset in SCENES:
            print(f'[terrain/{mode}] {name}', flush=True)
            vp = VIEWPOINTS[key]
            peak = PEAKS[vp.target_peak_key]
            # A full camera-centered disk includes sunward shadow rays and the entire view cone.
            dem = load_dem_around(vp.lat, vp.lon, radius_km=far/1000+3, margin_km=2)
            camera_eye = ELEVATED_CAMERA_EYE_M if key in ELEVATED_CAMERA_SCENES else vp.eye_height_m
            a = assess_viewpoint(dem, replace(vp, eye_height_m=camera_eye), peak)
            camera = CameraSpec(vp.lat, vp.lon, eye_height_m=camera_eye,
                azimuth_deg=a.azimuth_deg+offset, pitch_deg=pitch, hfov_deg=hfov,
                width=3000, height=1688, max_dist_m=far)
            # Fade before the target to preserve the far summit silhouette. Gongga is fixed at 23.5 km.
            end = 23_500. if key == 'gongga_dadu' else min(22_500., a.distance_km*1000*.82)
            style = AtmosphereStyle(erosion_fade_start_m=end*.62, erosion_fade_end_m=end,
                sun_azimuth_deg=225., sun_elevation_deg=25., micro_normal_strength=1.1, ao_strength=1.2)
            imagery = load_imagery_for_camera(camera.lat, camera.lon, camera.azimuth_deg,
                camera.hfov_deg, camera.max_dist_m, zoom=14, max_workers=min(threads,4))
            render = render_perspective_satellite(dem, imagery, camera, mode=mode, style=style)
            framing = check_peak_framing(render, a, allow_occluded=key == 'nanga_fairy_meadows')
            subtitle = f'距主峰 {a.distance_km:.1f} km · 谷地与峰顶高差 {a.relief_m:.0f} m'
            if key in ELEVATED_CAMERA_SCENES:
                subtitle += f' · 镜头高出地面 {int(ELEVATED_CAMERA_EYE_M)} m'
            if key == 'gongga_dadu':
                subtitle += f' · 前景之上仅露约 {a.angular_clearance_deg*60:.0f} 角分雪尖'
            # Marker points to the rendered DSM summit, not a nonexistent nominal-height mesh vertex.
            markers = [dict(lat=a.summit_lat, lon=a.summit_lon, elev_m=a.dsm_summit_m,
                label=peak.name_zh, offset_y=-70, offset_x=0)]
            if framing['status'] == 'occluded':
                markers = []
                framing['label_policy'] = 'Massif caption only; no arrow at the occluded DSM summit'
            elif key in OMIT_ARROW_SCENES:
                markers = []
                framing['label_policy'] = 'Massif caption only; no single-point arrow at the ASTER-filled DSM summit'
            plot_3d_plate(render, caption+' · 三维地形模拟', subtitle,
                'Copernicus DEM GLO-30 · CC BY-NC-SA 4.0\n'+S2_CREDIT,
                markers, out_dir / name)
            plate_common = {**common, 'sources': DATA_SOURCES, 'license': 'CC BY-NC-SA 4.0 (EOX imagery derivative); Copernicus DEM terms also apply',
                            'license_url': 'https://creativecommons.org/licenses/by-nc-sa/4.0/'}
            assets.append(file_record(out_dir / name, 'terrain_plate', caption, **plate_common,
                parameters={'mode':mode, 'framing_check':framing, 'camera':asdict(camera), 'style':asdict(style),
                            'assessment':asdict(a), 'imagery':{'layer':'s2cloudless-2024', 'zoom':14,
                            'tiles_loaded':imagery.tiles_loaded}, 'erosion':asdict(render.erosion) if render.erosion else None,
                            'geometry':'native GLO-30 bilinear terrain plus bounded 10m displacement; nominal summit only used for distance-relief text'}))
            del dem, imagery, render
            gc.collect()
    # Merge only explicitly generated items; no stale-file discovery or silently reused images.
    manifest = {'schema_version':1, 'generated_by':'altiora article1', 'title':'寻找高山（一）· 出版配图', 'mode':mode,
        'earth_radius_m':6371000., 'refraction_k':.13, 'threads':threads,
        'environment':{'python':platform.python_version()}, 'assets':sorted(assets,key=lambda a:a['file']), 'gaps':[]}
    (out_dir / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    write_preview(out_dir, manifest)
    print(f'Generated {len(assets)} assets → {out_dir}', flush=True)
    return manifest
