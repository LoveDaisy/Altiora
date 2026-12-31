"""Offline delivered-file identity, dimensions, DPI and preview link verification."""
import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
from PIL import Image


def verify(out: Path, complete=True) -> dict:
    manifest=json.loads((out/'manifest.json').read_text())
    names=[a['file'] for a in manifest['assets']]
    if len(names)!=len(set(names)):raise ValueError('Duplicate asset filename')
    for a in manifest['assets']:
        path=out/a['file']
        if path.parent!=out:raise ValueError('Non-local asset path')
        if hashlib.sha256(path.read_bytes()).hexdigest()!=a['sha256']:raise ValueError('SHA256 mismatch: '+a['file'])
        with Image.open(path) as im:
            if list(im.size)!=a['dimensions_px']:raise ValueError('Dimensions mismatch')
            if a['type']!='photograph' and any(abs(d-300)>.1 for d in im.info.get('dpi',[0,0])):
                raise ValueError('Generated figure lacks 300 DPI metadata')
            im.verify()
        if not a.get('author') or not a.get('license'):raise ValueError('Missing attribution')
    class Links(HTMLParser):
        images=[]
        def handle_starttag(self,tag,attrs):
            if tag=='img':self.images.append(dict(attrs)['src'])
    parser=Links();parser.images=[];parser.feed((out/'preview.html').read_text())
    if sorted(parser.images)!=sorted(names):raise ValueError('Preview images differ from manifest')
    counts={k:sum(a['type']==k for a in manifest['assets']) for k in ['concept_figure','data_figure','terrain_plate','photograph']}
    if complete and (counts['concept_figure']+counts['data_figure']!=6 or counts['terrain_plate']!=9 or counts['photograph']<7):
        raise ValueError('Incomplete publication kit: '+str(counts))
    return {'status':'passed','counts':counts,'files_verified':len(names),'broken_image_links':0}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('out_dir',type=Path);p.add_argument('--generated-only',action='store_true')
    args=p.parse_args();print(json.dumps(verify(args.out_dir,not args.generated_only),ensure_ascii=False,indent=2))
