"""Article 4 research diagrams; optional hash-pinned external photographs."""
from __future__ import annotations
import hashlib, html, json, os, shutil
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
WORLD = REPO / 'research/world'
INPUT_LOCK = Path(__file__).parent / 'data/article4_inputs.json'
PETERSBURG_FILES = ('comparison.json', 'profiles.json', 'contours.json', 'harbor-map.json', 'terrain.json', 'sources.json')
CAVEATS = {'perspective': '固定眼位只换焦距或裁幅，不改变透视、遮挡或景物的角度比；前后移动才改变前后景的相对尺度。', 'harbor': '95 mm仍是长焦。两图GPS元数据点相差约27 m，实际站位差未核；同日不同时刻，不能把全部画面变化归给焦距。', 'proxy': '约48 km对应BC官方地名近似中心／GLO-90模型代理，不是照片峰尖的实测距离；2621 m也不是具名岩针真高。', 'terrain': '事后GLO-90表面模型；海拔10 m假设（非离地眼高），球曲率、无折射。前1 km港区未模拟；最高前脊检查排除目标前最后1 km，不证明连续通视。', 'fov': '400 mm按24×36 mm全幅竖幅；95 mm按36 mm宽、仅纵裁至6720×3096推算，额外裁切／拼接未核。60°为假想水平针孔3:2画幅，不是裸眼或真实广角照片。', 'azumino': '安曇野两幅约113 m只是页面元数据点距，不是测得站距；常念岳方向与同片田渠区域支持，不认证相机共址或逐峰对应。', 'photos': '照片从公开来源获取并核对固定哈希；Namik 按记录缩小转 JPEG。全幅只指保留来源版本全部画框，不排除作者先前裁切、拼接或后期。每幅只支持当时同框，不是每日视野或心理吸引力测量。'}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def verify_inputs():
    lock=json.loads(INPUT_LOCK.read_text())
    required={'research/world/article4_photos.json'}|{'research/world/petersburg/'+n for n in PETERSBURG_FILES}
    names=[r['file'] for r in lock['inputs']]
    if lock.get('schema_version')!=2 or len(names)!=len(set(names)) or set(names)!=required:
        raise ValueError('Incomplete research input lock')
    for row in lock['inputs']:
        p=REPO/row['file']
        if digest(p)!=row['sha256'] or p.stat().st_size!=row['bytes']:
            raise ValueError('Pinned research input changed: '+row['file'])
    return lock


def photos():
    return json.loads((WORLD/'article4_photos.json').read_text())['photos']


def photo_path(photo):
    cache=Path(os.environ.get('ALTIORA_PHOTO_CACHE',Path.home()/'.cache/altiora/photos'))
    return cache/(photo['sha256']+'.jpg')


def fetch_photo(photo):
    """Only the listed public version is accepted; no silent identity refresh."""
    p=photo_path(photo)
    if p.is_file():
        if digest(p)!=photo['sha256']:
            raise ValueError('Cached photograph changed: '+photo['file'])
        return p
    req=Request(photo['download_url'],headers={'User-Agent':'AltioraResearch/1.0'})
    with urlopen(req,timeout=60) as r:
        data=r.read(32*1024*1024+1)
    recipe=photo.get('source_record',{}).get('resize_recipe')
    if recipe:
        # Namik is the single explicitly documented resized JPEG derivative.
        expected='Pillow: thumbnail((1800,1800)), RGB, JPEG quality=88 optimize=True; no upscaling, cropping, colour adjustment or EXIF copying.'
        if recipe!=expected or hashlib.sha256(data).hexdigest()!=photo['source_record']['download_sha256']:
            raise ValueError('Cannot reproduce pinned upstream photograph: '+photo['file'])
        with Image.open(BytesIO(data)) as im:
            im.thumbnail((1800,1800));im=im.convert('RGB')
            stream=BytesIO();im.save(stream,format='JPEG',quality=88,optimize=True);data=stream.getvalue()
    if len(data)!=photo['bytes'] or hashlib.sha256(data).hexdigest()!=photo['sha256']:
        raise ValueError('Cannot reproduce pinned photograph (including any JPEG recipe): '+photo['file'])
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb') as f:
        f.write(data)
    return p


def petersburg_data():
    return {n:json.loads((WORLD/'petersburg'/n).read_text()) for n in PETERSBURG_FILES}


def identity(path):
    return dict(file=path.name,sha256=digest(path),bytes=path.stat().st_size)


def image_record(path,**metadata):
    with Image.open(path) as im:
        size=list(im.size)
    return dict(**metadata,**identity(path),dimensions_px=size)


def readme(manifest):
    return '# 第四篇重建结果\n\n'+'\n\n'.join(CAVEATS.values())+'\n\n本目录是本次生成的研究图及可选照片；不是正文交付。输入、许可与哈希见 manifest.json；来源相机元数据见 petersburg_data.json 与逐图记录。\n'


def preview(out,manifest):
    e=html.escape
    parts=['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>第四篇研究图重建</title><style>body{max-width:1100px;margin:auto;padding:24px;background:#FAF8F3;font:17px/1.7 sans-serif}img{max-width:100%;height:auto}pre{white-space:pre-wrap}</style><h1>尺度、距离与镜头</h1>']
    for a in manifest['assets']:
        parts.append(f'<figure><a href="{e(a["file"])}"><img src="{e(a["file"])}" alt="{e(a["caption"])}"></a><figcaption>{e(a["caption"])} · {e(a["author"])} · <a href="{e(a["license_url"])}">{e(a["license"])}</a><p>{e(a["caveat"])}</p></figcaption></figure>')
        if a.get('source_page_url'):
            parts.append(f'<p><a href="{e(a["source_page_url"])}">照片来源</a> · {e(a["upstream_changes"])} {e(a["changes"])}</p>')
    parts+=['<p>'+e(c)+'</p>' for c in CAVEATS.values()]
    parts+=['<p>'+e(manifest['data_provenance']['terrain']['attribution'])+'</p>', '<p>© OpenStreetMap contributors · ODbL 1.0</p>']
    parts += [f'<p><a href="{n}">{n}</a></p>' for n in ('README.md','manifest.json','petersburg_data.json','optical_geometry.json')]
    (out/'preview.html').write_text('\n'.join(parts),encoding='utf-8')


def run_article4(out_dir,threads=4,with_photos=False):
    if not 1<=threads<=4:
        raise ValueError('Article 4 threads must be between 1 and 4')
    out=Path(out_dir).resolve()
    if out.is_relative_to(REPO):
        raise ValueError('Repository output is restricted; choose an external directory')
    lock=verify_inputs()
    from altiora.article4_figures import FIGURES,build_figures,geometry
    # New directory only: never overwrite or mix a previous run.
    out.mkdir(parents=True,exist_ok=False)
    data=petersburg_data();optical=geometry()
    write_json(out/'petersburg_data.json',data);write_json(out/'optical_geometry.json',optical)
    build_figures(out,data,optical)
    assets=[]
    for n,caption in FIGURES.items():
        caveat=CAVEATS['perspective'] if n.startswith('fig01') else CAVEATS['terrain']+CAVEATS['fov'] if n.startswith('fig02') else '等效／全幅角宽比较，不验证真实站位或裁幅。'
        assets.append(image_record(out/n,type='data_figure',caption=caption,caveat=caveat,author='Altiora',license='CC BY 4.0'+('; Copernicus DEM terms apply' if n.startswith('fig02') else ''),license_url='https://creativecommons.org/licenses/by/4.0/'))
    if with_photos:
        for photo in photos():
            shutil.copyfile(fetch_photo(photo),out/photo['file'])
            assets.append(photo)
    m=dict(schema_version=2,generated_by='altiora article4',with_photos=with_photos,assets=assets,input_lock=lock,caveats=CAVEATS,data_provenance=dict(terrain=data['sources.json']['terrain']))
    (out/'README.md').write_text(readme(m),encoding='utf-8');preview(out,m)
    m['data_files']=[identity(out/n) for n in ('petersburg_data.json','optical_geometry.json','README.md','preview.html')]
    write_json(out/'manifest.json',m)
    from altiora.article4_check import verify
    print(json.dumps(verify(out),ensure_ascii=False,indent=2))
    return m
