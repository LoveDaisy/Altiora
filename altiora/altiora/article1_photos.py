"""Fetch pinned, source-verified Commons originals and attach them to an Article 1 kit."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import shutil
import time
import urllib.request
from pathlib import Path
from altiora.article1 import file_record, write_preview


def add_photos(out: Path) -> dict:
    catalog=json.loads((Path(__file__).parent/'data'/'article1_photos.json').read_text())
    manifest=json.loads((out/'manifest.json').read_text())
    cache=Path(os.environ.get('ALTIORA_PHOTO_CACHE',Path.home()/'.cache/altiora/photos'))
    cache.mkdir(parents=True,exist_ok=True)
    for photo in catalog['photos']:
        dest=out/photo['file']; cached=cache/(photo['sha256']+'.jpg')
        valid=lambda p:p.exists() and hashlib.sha256(p.read_bytes()).hexdigest()==photo['sha256']
        if not valid(dest):
            if not valid(cached):
                for attempt in range(6):
                    try:
                        req=urllib.request.Request(photo['original_url'],headers={'User-Agent':'AltioraPublication/1.0'})
                        with urllib.request.urlopen(req,timeout=90) as response: data=response.read()
                        if hashlib.sha256(data).hexdigest()!=photo['sha256']:
                            raise ValueError('Original changed: SHA256 mismatch for '+photo['file'])
                        cached.write_bytes(data);break
                    except OSError:
                        if attempt==5:raise
                        time.sleep(15)
            shutil.copyfile(cached,dest)
        fields={k:v for k,v in photo.items() if k not in ('file','caption','sha256','dimensions_px')}
        record=file_record(dest,'photograph',photo['caption'],**fields)
        if record['dimensions_px']!=photo['dimensions_px']:raise ValueError('Wrong photo dimensions')
        manifest['assets']=[a for a in manifest['assets'] if a['file']!=photo['file']]+[record]
    manifest['gaps']=catalog['gaps']
    manifest['assets'].sort(key=lambda a:a['file'])
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    write_preview(out,manifest)
    return manifest

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out-dir',type=Path,required=True)
    args=parser.parse_args();add_photos(args.out_dir)
