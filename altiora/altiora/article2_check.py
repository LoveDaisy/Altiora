"""Offline integrity and semantic checks for the complete Article 2 kit."""
from __future__ import annotations
import argparse,hashlib,json,math
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote,urlsplit
import numpy as np
from PIL import Image
from altiora.article2_kit import FIGURES,PLATES


def require(ok,message):
    if not ok:raise ValueError(message)


def local_path(out,name):
    path=(out/unquote(urlsplit(name).path)).resolve()
    require(path.is_relative_to(out.resolve()),'Non-local path: '+name)
    return path


def verify_data(out):
    out=Path(out)
    d=json.loads((out/'metrics_world_viewpoints.json').read_text());catalog=Path(__file__).parent/'data/article2_viewpoints.json'
    require(d['catalog_sha256']==hashlib.sha256(catalog.read_bytes()).hexdigest(),'Viewpoint catalog drift')
    keys={p['observer']['key'] for p in json.loads(catalog.read_text())['viewpoints']}
    require(len(d['viewpoints'])==18 and {r['observer']['key'] for r in d['viewpoints']}==keys,'Incomplete benchmark')
    pins={p['file']:p for p in json.loads((Path(__file__).parent/'data/article2_dem_sources.json').read_text())['tiles']}
    for r in d['viewpoints']:
        require(abs(r['relief_m']-(r['target']['dem_elev_m']-r['observer_eye_m']))<1e-8,'Relief identity failed')
        require(abs(r['angle_reduced_height_m']-r['relief_m']*math.sin(math.radians(r['summit_angle_deg'])))<1e-8,'Angle reduction identity failed')
        s=r['skyline'];x=np.array(s['offset_deg']);fg=np.array(s['foreground_deg']);target=np.array(s['target_deg']);w=r['wall']
        step=2*r['sector']['half_span_deg']/len(x);lower=np.maximum(fg,r['sector']['floor_deg']);active=target>lower
        area=float(np.maximum(target-lower,0).sum()*step)
        require(abs(area-w['angular_area_deg2'])<1e-7,'Angular area inconsistent')
        require(abs(active.sum()*step-w['visible_width_deg'])<1e-7,'Width inconsistent')
        require(0<=r['profile']['void_fraction']<=1 and bool(r['dem_sources']),'Invalid void fraction or missing DEM identities')
        for source in r['dem_sources']:
            require(source['file'] in pins and source['sha256']==pins[source['file']]['sha256'],'DEM identity is not the verified official object')
    evidence=json.loads((out/'mechanism_evidence.json').read_text())['states']
    for k in ['hidden_fill','hidden_dig']:
        require(evidence[k]['max_center_above_eye_horizon_change_deg']<1e-9 and evidence[k]['max_sector_above_eye_horizon_change_deg']<1e-9,'Hidden edit changes visible horizon')
    for k in ['lower_wings','broaden_wings']:require(evidence[k]['edit']['protected_center_exact'],'Wing edit changes centre')
    require(evidence['visible_raise']['max_center_above_eye_horizon_change_deg']>.1,'Visible control absent')


def verify(out):
    out=Path(out);m=json.loads((out/'manifest.json').read_text())
    require(m['generated_by']=='altiora article2' and not m['partial'],'Incomplete publication kit')
    require(m['earth_radius_m']==6371000 and m['refraction_k']==.13,'Wrong physical baseline')
    names=[a['file'] for a in m['assets']]
    require(len(set(names))==len(names),'Duplicate asset')
    photo_catalog=json.loads((Path(__file__).parent/'data/article2_photos.json').read_text())['photos']
    required=set(FIGURES)|set(PLATES)|{p['file'] for p in photo_catalog}
    require(set(names)==required,'Missing or unexpected assets')
    for a in m['assets']:
        path=local_path(out,a['file']);require(path.parent==out.resolve(),'Nested asset path')
        require(hashlib.sha256(path.read_bytes()).hexdigest()==a['sha256'],'SHA256 mismatch: '+a['file'])
        with Image.open(path) as im:
            require(list(im.size)==a['dimensions_px'],'Dimensions mismatch: '+a['file'])
            if a['type']!='photograph':
                dpi=im.info.get('dpi',[])
                require(len(dpi)==2 and all(abs(x-300)<.1 for x in dpi),'Missing 300 DPI: '+a['file'])
                require(im.width>=2500 and im.height>=1500,'Insufficient figure dimensions')
                require(a['sources'][0]['name'].startswith('Copernicus DEM'),'Missing DEM source')
            im.verify()
        require(bool(a.get('author') and a.get('license') and a.get('license_url')),'Missing attribution')
        if a['file'] in PLATES:
            require(a['license'].startswith('CC BY-NC-SA 4.0'),'Wrong EOX license')
            require(a['parameters']['mode']==m['mode'],'Mixed rendering modes')
            for state in a['parameters']['states']:
                require(state['camera']['refraction_k']==.13,'Wrong rendering refraction')
                if m['mode']=='enhanced':
                    require(state['erosion'] is not None and state['erosion']['pixel_size_m']<=11 and state['erosion']['droplets']==600000,'Missing 10m hydraulic erosion')
        if a['type']=='photograph':
            p=next(p for p in photo_catalog if p['file']==a['file'])
            require(a['sha256']==p['sha256'] and a['author']==p['author'] and a['license']==p['license'],'Unpinned photograph')
    require({p['file'] for p in m['data_files']}=={'metrics_world_viewpoints.json','mechanism_evidence.json','render_evidence.json'},'Missing evidence files')
    for p in m['data_files']:
        path=local_path(out,p['file'])
        require(hashlib.sha256(path.read_bytes()).hexdigest()==p['sha256'] and path.stat().st_size==p['bytes'],'Data file mismatch: '+p['file'])
    verify_data(out)
    class Links(HTMLParser):
        def __init__(self):super().__init__();self.images=[];self.local=[]
        def handle_starttag(self,tag,attrs):
            a=dict(attrs)
            if tag=='img':self.images.append(a['src'])
            for key in ('src','href'):
                if key in a:
                    url=a[key];parsed=urlsplit(url)
                    require(not (key=='src' and parsed.scheme),'Online display dependency')
                    if not parsed.scheme and parsed.path:self.local.append(url)
            require(tag not in ('script','iframe'),'Unexpected active preview dependency')
    links=Links();links.feed((out/'preview.html').read_text())
    require(sorted(links.images)==sorted(names),'Preview does not show every asset exactly once')
    for link in links.local:require(local_path(out,link).is_file(),'Broken local link: '+link)
    return dict(status='passed',data_figures=4,terrain_plates=4,verified_photographs=2,viewpoints=18,
                files_verified=len(names)+len(m['data_files']),broken_local_links=0,mode=m['mode'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('out_dir',type=Path)
    print(json.dumps(verify(p.parse_args().out_dir),ensure_ascii=False,indent=2))
