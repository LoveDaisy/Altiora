"""Article 3 asset identities, explicit photo closure levels and offline gallery."""
from pathlib import Path
import hashlib,html,json,shutil
from PIL import Image
from altiora.article3_figures import FIGURES
from altiora.article1 import DATA_SOURCES,S2_CREDIT
from altiora.settlements import CACHE,fetch,digest,write_json

DATA_FILES=('settlement_scan_regions.json','pareto_frontier_glo30.json','discovery_candidates.json','render_evidence.json','abyss_wall_glo30.json')
PHOTO_CATALOG=Path(__file__).parent/'data/article3_photos.json'


def file_record(path,kind,caption,**extra):
    with Image.open(path) as im:size=list(im.size)
    return dict(file=path.name,type=kind,caption=caption,sha256=digest(path),bytes=path.stat().st_size,dimensions_px=size,**extra)


def add_photos(out):
    assets=[]
    for p in json.loads(PHOTO_CATALOG.read_text())['photos']:
        cache=out/p['file']
        if not cache.exists():cache=fetch(p['download_url'],CACHE/'photos'/p['file'])
        if digest(cache)!=p['sha256']:raise ValueError('Pinned photograph changed: '+p['file'])
        if cache.resolve()!=(out/p['file']).resolve():shutil.copyfile(cache,out/p['file'])
        assets.append(file_record(out/p['file'],'photograph',p['caption'],**{k:v for k,v in p.items() if k not in ('file','caption','sha256')}))
    return assets


def preview(out,m):
    e=html.escape;parts=[]
    for a in m['assets']:
        links=''.join(f' · <a href="{e(a[k],quote=True)}">{label}</a>' for k,label in [('source_page_url','来源原页'),('license_url','许可')] if a.get(k))
        scope=a.get('matching_scope','三维图是同方向地形模拟，不能代替现场照片。' if a['type']=='terrain_plate' else '')
        parts.append(f'<figure><a href="{e(a["file"])}"><img src="{e(a["file"])}" width="{a["dimensions_px"][0]}" height="{a["dimensions_px"][1]}" alt="{e(a["caption"])}"></a><figcaption><b>{e(a["caption"])}</b><p>{e(a["author"])} · {e(a["license"])}{links}</p><p>{e(scope)}</p></figcaption></figure>')
    candidates=json.loads((out/'discovery_candidates.json').read_text())
    gaps=''.join(f'<li><b>{e(d["label_zh"])}</b>：{e(d["photo_status"])}。{e(d["assessment"])}</li>' for d in candidates['candidates']+candidates.get('abyss_discoveries',[]))
    page='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>寻找高山（三）· 站在人类居住的地方抬头看</title><style>*{box-sizing:border-box}body{margin:0;background:#FAF8F3;color:#1E2226;font:16px/1.8 system-ui,"PingFang SC","Noto Sans CJK SC",sans-serif}main{max-width:1340px;margin:auto;padding:44px 24px}h1{font-size:36px;line-height:1.5}figure{margin:50px 0 70px}img{display:block;width:100%;height:auto}figcaption{padding:14px 0}p{margin:.45em 0;color:#525860}figcaption p,footer{font-size:13px;overflow-wrap:anywhere}a{color:#2B6A99}footer{border-top:1px solid #C8C2B6;padding-top:24px}</style><main><p>ALTIORA / 寻找高山 · 03</p><h1>站在人类居住的地方抬头看</h1><p>从聚落出发，看高差、仰角、宽墙与同方向可见谷地怎样进入日常视野。十片山地的目录样本给出线索，实拍保留房屋、道路和人的尺度。</p><p>新增 105 个同扇区眼位：89 处既有精算 + 15 处定向候选 + 飞来寺校准。飞来寺不是第三篇新发现；Crans-Montana 与 Karimabad 配对至同一聚落和山墙方向，数值属于目录眼位，实拍不声称精确共址。</p><p>眼位是聚落坐标参考点。目录人口不等于实际看见山墙的人数；地形模型也不包含树木、天气、街道遮挡与可达性核验。</p>'''
    page+=''.join(parts)+'<h2>实拍找到了什么，还缺什么</h2><ul>'+gaps+'</ul><footer>'
    page+=f'<p>{e(S2_CREDIT)} · CC BY-NC-SA 4.0。增强图采用约 10 米工作格网的地形锐化，仍以 30 米原始地形为依据。</p>'
    page+='<p>GeoNames · CC BY 4.0；地形：Copernicus DEM GLO-90 / GLO-30；海岸轮廓：Natural Earth（公共领域）。没有统一“世界第一”总分。</p>'
    for name in DATA_FILES:page+=f'<p><a href="{name}">{name}</a></p>'
    page+='<p><a href="manifest.json">全部素材、来源与复现参数</a></p></footer></main></html>'
    (out/'preview.html').write_text(page,encoding='utf-8')


def finalize(out,mode):
    out=Path(out);renders=json.loads((out/'render_evidence.json').read_text());assets=[]
    for name,caption in FIGURES.items():
        assets.append(file_record(out/name,'data_figure',caption,author='Altiora',license='CC BY 4.0; Copernicus DEM terms apply',license_url='https://creativecommons.org/licenses/by/4.0/',sources=DATA_SOURCES[:1]+[dict(name='GeoNames cities500',author='GeoNames',license='CC BY 4.0',url='https://download.geonames.org/export/dump/'),dict(name='Natural Earth',license='Public Domain',url='https://www.naturalearthdata.com/about/terms-of-use/')]))
    for name,r in renders['plates'].items():
        assets.append(file_record(out/name,'terrain_plate',r['caption'],author='Altiora; satellite imagery by EOX IT Services GmbH',license='CC BY-NC-SA 4.0; Copernicus DEM terms apply',license_url='https://creativecommons.org/licenses/by-nc-sa/4.0/',sources=DATA_SOURCES,parameters=r,changes=S2_CREDIT))
    assets+=add_photos(out)
    m=dict(schema_version=1,generated_by='altiora article3',partial=False,mode=mode,earth_radius_m=6371000,refraction_k=.13,assets=assets,data_files=[dict(file=n,sha256=digest(out/n),bytes=(out/n).stat().st_size) for n in DATA_FILES],source_versions={p.name:digest(p) for p in Path(__file__).parent.glob('*.py') if p.name.startswith(('article3','settlements','metrics','render3d'))},reproduction=f'uv run --project altiora altiora article3 --threads 32 --mode {mode} --count 90 --out-dir <external-output>',extension_reproduction='Copy delivered settlement_scan_regions.json, pareto_frontier_glo30.json and discovery_candidates.json to an external directory; run article3 --only abyss, then --only charts, --only terrain and --only finalize there. No broad scan needed.',scope='Finite GeoNames centroid sample in explicit ten-region windows; no global optimum, population exposure or camera co-location claim')
    write_json(out/'manifest.json',m);preview(out,m)
    from altiora.article3_check import verify
    print(json.dumps(verify(out),ensure_ascii=False,indent=2),flush=True)
    return m
