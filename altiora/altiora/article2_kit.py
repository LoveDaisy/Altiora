"""Pinned photographs, provenance manifest and a dependency-free offline gallery."""
from __future__ import annotations
import hashlib,html,json,os,shutil,urllib.request,platform
from importlib.metadata import version
from pathlib import Path
from altiora.article1 import file_record,DATA_SOURCES,S2_CREDIT
from altiora.article2_compute import json_write

FIGURES={
 'fig01_angle_reduced_height.png':'高差与仰角修正高差：18 个经典眼位',
 'fig02_meili_valley_profile.png':'飞来寺到卡瓦格博：隐藏谷底挖填与视线',
 'fig03_wall_width_profiles.png':'梅里、索松、博卡拉和大渡河的可见山墙',
 'fig04_multidim_pareto.png':'山景的多维投影：没有统一总分'}
PLATES={
 'sim01_meili_valley_fill_compare.png':'梅里：真实深谷、半填与填平到观察点高度',
 'sim02_meili_wings_compare.png':'梅里：中心不变，两翼降低或抬宽',
 'sim03_gongga_window_shift.png':'贡嘎：沿山梁移动 10 m，近坡吞掉雪尖',
 'sim04_namcha_parallax_shift.png':'南迦巴瓦：横移约 87 m，近坡让出远脊'}


def add_photos(out):
    assets=[];catalog=json.loads((Path(__file__).parent/'data/article2_photos.json').read_text())
    cache=Path(os.environ.get('ALTIORA_PHOTO_CACHE',Path.home()/'.cache/altiora/photos'));cache.mkdir(parents=True,exist_ok=True)
    for p in catalog['photos']:
        src=cache/(p['sha256']+'.jpg')
        if not src.exists() or hashlib.sha256(src.read_bytes()).hexdigest()!=p['sha256']:
            request=urllib.request.Request(p['download_url'],headers={'User-Agent':'AltioraPublication/1.0 (noncommercial science)'})
            with urllib.request.urlopen(request,timeout=90) as response:data=response.read()
            if hashlib.sha256(data).hexdigest()!=p['sha256']:raise ValueError('Photo version changed: '+p['file'])
            src.write_bytes(data)
        dest=out/p['file'];shutil.copyfile(src,dest)
        assets.append(file_record(dest,'photograph',p['caption'],**{k:v for k,v in p.items() if k not in ('file','caption','sha256')}))
    return assets


def preview(out,manifest):
    e=html.escape;parts=[]
    for a in manifest['assets']:
        w,h=a['dimensions_px']
        credit=f'{a["author"]} · {a["license"]}'
        links=''.join(f' · <a href="{e(a[k],quote=True)}">{label}</a>' for k,label in [('source_page_url','原文件页'),('source_revision_url','核验版本'),('license_url','许可')] if a.get(k))
        parts.append(f'<figure><a href="{e(a["file"])}"><img src="{e(a["file"])}" width="{w}" height="{h}" alt="{e(a["caption"])}"></a><figcaption><b>{e(a["caption"])}</b><p>{e(credit)}{links}</p><p>{e(a.get("changes",""))}</p></figcaption></figure>')
    sources=''.join(f'<p>{e(s["name"])} · {e(s["author"])} · <a href="{e(s["license_url"])}">{e(s["license"])}</a></p>' for s in DATA_SOURCES)
    page='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>寻找高山（二）· 配图全册</title><style>
*{box-sizing:border-box}body{margin:0;background:#FAF8F3;color:#1E2226;font:16px/1.8 system-ui,"PingFang SC","Noto Sans CJK SC",sans-serif}main{max-width:1320px;margin:auto;padding:44px 24px}h1{font-size:36px;line-height:1.4}figure{margin:48px 0 72px}img{display:block;width:100%;height:auto}figcaption{padding:14px 0}p{margin:.35em 0;color:#525860}figcaption p,footer{font-size:13px;overflow-wrap:anywhere}a{color:#2B6A99}footer{border-top:1px solid #C8C2B6;padding-top:24px}code{white-space:pre-wrap}</style><main><p>ALTIORA / 寻找高山 · 02</p><h1>看不见的深谷不算数<br>从仰角到可见山墙</h1><p>同一峰顶的高差和仰角，无法描述完整山墙。四幅数据图与四组卫星纹理地形模拟，把隐藏谷底、左右两翼和前景开窗分开看。</p><p>图像可离线浏览，点击打开完整尺寸。实拍中的白塔、聚落与前景山脊提供人文地理线索；它们没有证明寺庙或村落选址的历史原因。</p>'''
    page+=''.join(parts)+f'<footer>{sources}<p>子梅垭口位置：© <a href="https://www.openstreetmap.org/node/710090121">OpenStreetMap contributors</a> · <a href="https://opendatacommons.org/licenses/odbl/1-0/">ODbL 1.0</a></p><p>EOX 2024 图层：<a href="https://s2maps.eu">Sentinel-2 cloudless</a> by <a href="https://eox.at">EOX IT Services GmbH</a> (Contains modified Copernicus Sentinel data 2024)。</p><p>三维图为地形模拟；“假想”态改变地形，沿用真实卫星纹理。增强模式为 10 m 水力侵蚀锐化，远山轮廓保真。</p><p>计算口径、坐标和来源见 <a href="metrics_world_viewpoints.json">18 个眼位数据</a>；全部文件身份与渲染参数见 <a href="manifest.json">manifest.json</a>。</p><p>完整复现：<code>uv run --project altiora altiora article2 --threads 4 --mode {e(manifest["mode"])} --out-dir /absolute/output</code></p></footer></main></html>'
    (out/'preview.html').write_text(page,encoding='utf-8')


def finalize(out,mode,threads,partial=False):
    assets=[];repro={'command':f'uv run --project altiora altiora article2 --threads {threads} --mode {mode} --out-dir <external-dir>'}
    render=json.loads((out/'render_evidence.json').read_text()) if (out/'render_evidence.json').exists() else {}
    for name,caption in {**FIGURES,**PLATES}.items():
        if not (out/name).exists():
            if partial:continue
            raise ValueError('Missing generated asset '+name)
        plate=name in PLATES
        assets.append(file_record(out/name,'terrain_plate' if plate else 'data_figure',caption,
            author='Altiora',license='CC BY-NC-SA 4.0 (EOX 2024 imagery derivative); Copernicus DEM terms also apply' if plate else 'CC BY 4.0; Copernicus DEM terms also apply',
            license_url='https://creativecommons.org/licenses/by-nc-sa/4.0/' if plate else 'https://creativecommons.org/licenses/by/4.0/',
            sources=DATA_SOURCES if plate else DATA_SOURCES[:1],reproduction=repro,
            parameters=render.get(name) if plate else {'metrics':'metrics_world_viewpoints.json','mechanism':'mechanism_evidence.json'},
            changes='卫星纹理地形模拟；假想改动与相机参数逐态记录。'+S2_CREDIT if plate else '统一地形计算与中文排版；不提供壮观程度总分。'))
    assets+=add_photos(out)
    data_files=[]
    for name in ['metrics_world_viewpoints.json','mechanism_evidence.json','render_evidence.json']:
        p=out/name
        if p.exists():data_files.append({'file':name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size})
    manifest=dict(schema_version=1,generated_by='altiora article2',title='寻找高山（二）· 从仰角到可见山墙',
        mode=mode,partial=partial,threads=threads,earth_radius_m=6371000,refraction_k=.13,
        assets=assets,data_files=data_files,sources=DATA_SOURCES,
        environment={'python':platform.python_version(),**{p:version(p) for p in ('numpy','numba','scipy','matplotlib','pillow')}},
        coordinate_sources=[r['coordinate_source'] for r in json.loads((out/'metrics_world_viewpoints.json').read_text())['viewpoints'] if r.get('coordinate_source')],
        source_versions={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(__file__).parent.glob('*.py'))},
        model_scope='GLO-30 DSM; synthetic terrain edits are not reconstructed historic or future landscapes; distance bands are explicit modelling choices',
        attribution_verified='2026-12-30 against EOX official 2024 license and pinned Commons file pages')
    json_write(out/'manifest.json',manifest);preview(out,manifest)
    if not partial:
        from altiora.article2_check import verify
        print(json.dumps(verify(out),ensure_ascii=False),flush=True)
    return manifest
