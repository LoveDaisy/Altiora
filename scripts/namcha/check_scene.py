"""Compare a rebuild to the committed scene; runtime timing alone may differ."""
import argparse, hashlib, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(candidate):
    reference=ROOT/'public/namcha'
    baseline=json.loads((reference/'scene.json').read_text())
    rebuilt=json.loads((candidate/'scene.json').read_text())
    assert baseline['builder_sha256']==digest(ROOT/'scripts/namcha/build_scene.py'),'Builder differs from this scene version'
    files={'map.bin.gz':baseline['map_sha256'],'curves.json':baseline['curves_sha256'],'independent.json':baseline['independent_sha256']}
    for st in baseline['stations']:
        files[st['surface_file']]=st['surface_sha256'];files[st['id']+'.json']=st['detail_sha256']
    for name,expected in files.items():
        assert digest(reference/name)==expected,f'Committed product identity mismatch: {name}'
        assert digest(candidate/name)==expected,f'Cannot reproduce this version: {name}'
    baseline.pop('seconds');rebuilt.pop('seconds')
    assert baseline==rebuilt,'Scene metadata differs (other than runtime)'
    return {'verified_products':len(files),'all_product_hashes_match':True,'ignored_metadata':['seconds']}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--candidate',required=True,type=Path);a=p.parse_args()
    print(json.dumps(verify(a.candidate),indent=2))
