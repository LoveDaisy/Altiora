"""Seal/verify an already tested static artifact, never rebuild in deploy."""
import argparse,hashlib,json,os,shutil
from pathlib import Path
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def verify(root):
 receipt=json.loads((root/'receipt.json').read_text());report=json.loads((root/'validation.json').read_text());site=root/'site'
 assert report['passed'] and report['staticHosting']
 assert receipt['source_sha']==os.environ.get('GITHUB_SHA',receipt['source_sha'])
 assert receipt['manifest_sha256']==report['site_manifest_sha256']==sha(site/'site-manifest.json')
 manifest=json.loads((site/'site-manifest.json').read_text())
 actual={p.relative_to(site).as_posix() for p in site.rglob('*') if p.is_file() and p.name!='site-manifest.json'}
 assert actual==set(manifest['files']),'extra or missing site files'
 for name,digest in manifest['files'].items():
  assert not Path(name).is_absolute() and '..' not in Path(name).parts
  assert sha(site/name)==digest,name
 return receipt
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--verify',type=Path);p.add_argument('--site',type=Path);p.add_argument('--report',type=Path);p.add_argument('--out',type=Path);a=p.parse_args()
 if a.verify:r=verify(a.verify)
 else:
  assert a.site and a.report and a.out
  report=json.loads(a.report.read_text());assert report['passed']
  a.out.mkdir(parents=True,exist_ok=False);shutil.copytree(a.site,a.out/'site');shutil.copyfile(a.report,a.out/'validation.json')
  r={'source_sha':os.environ.get('GITHUB_SHA','local-unpublished'),'manifest_sha256':sha(a.site/'site-manifest.json')}
  (a.out/'receipt.json').write_text(json.dumps(r,indent=2)+'\n');verify(a.out)
 print(json.dumps({'passed':True,**r}))
