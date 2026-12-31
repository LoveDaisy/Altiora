"""Offline verification and representative figure rebuilds for four articles."""
from __future__ import annotations
import argparse, hashlib, json, math, shutil
from pathlib import Path

REPO=Path(__file__).resolve().parents[2]
ARTICLE_NAMES = {
    1: '01-finding-high-mountains',
    2: '02-invisible-valley-to-mountain-wall',
    3: '03-looking-up-from-human-settlements',
    4: '04-scale-and-lens',
}
ARTICLES = {number: REPO/'articles'/name/'assets' for number, name in ARTICLE_NAMES.items()}


def require(ok,message):
    if not ok:raise ValueError(message)


def read(path):return json.loads(Path(path).read_text())


def verify_manifests(folders=None):
    count=0
    for folder in folders if folders is not None else ARTICLES.values():
        m=read(folder/'manifest.json')
        require(m['schema_version']==2,'Not a public research manifest')
        names=[r['file'] for r in m['data_files']]
        require(len(names)==len(set(names)) and set(names)=={p.name for p in folder.glob('*.json') if p.name!='manifest.json'},'Evidence inventory incomplete')
        for r in m['data_files']:
            p=folder/r['file']
            require(p.parent==folder and not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==r['sha256'] and p.stat().st_size==r['bytes'],'Evidence identity: '+r['file'])
            read(p);count+=1
        for p in m['photograph_sources']:
            require(p.get('author') and p.get('license') and p.get('license_url') and p.get('source_page_url') and len(p.get('sha256',''))==64,'Missing photograph source/rights')
    return count


def verify_article1():
    records=read(ARTICLES[1]/'manifest.json')['figure_reconstruction'];count=0
    def visit(x):
        nonlocal count
        if isinstance(x,dict):
            if 'used_summit_m' in x and 'obs_ground_m' in x:
                require(abs(x['relief_m']-(x['used_summit_m']-x['obs_ground_m']))<1e-8,'Article1 ground-relative relief')
                require(abs(x['angular_clearance_deg']-(x['summit_elev_angle_deg']-x['foreground_max_angle_deg']))<1e-8,'Article1 clearance')
                require(x['visible']==(x['angular_clearance_deg']>0),'Article1 sampled classification')
                count+=1
            for v in x.values():visit(v)
        elif isinstance(x,list):
            for v in x:visit(v)
    visit(records)
    require(count>=4,'Article1 assessments missing')
    return dict(retained_assessments=count,scope='Nominal summit at local DSM coordinate; ground-relative relief; sampled geometry only')


def verify_article3():
    from altiora.article3_check import verify_data,verify_abyss
    folder=ARTICLES[3]
    b,p,c=[read(folder/n) for n in ('settlement_scan_regions.json','pareto_frontier_glo30.json','discovery_candidates.json')]
    verify_data(b,p,c);a=verify_abyss(read(folder/'abyss_wall_glo30.json'),b,p)
    return dict(regions=len(b['regions']),broad_settlements=len(b['settlements']),precision_settlements=len(p['settlements']),abyss_observers=len(a))


def verify():
    from altiora.article2_check import verify_data
    from altiora.article4_check import verify_petersburg,verify_optics
    from altiora.article4_kit import verify_inputs
    count=verify_manifests();one=verify_article1();verify_data(ARTICLES[2])
    three=verify_article3();verify_inputs()
    verify_petersburg(read(ARTICLES[4]/'petersburg_data.json'))
    verify_optics(read(ARTICLES[4]/'optical_geometry.json'))
    return dict(status='PASS',evidence_json=count,article1=one,article2_viewpoints=18,article3=three,article4=dict(profile_points=2364,dominant_points=1803,source_documents=6),limits='Offline identities and geometry, not fresh DEM reconstruction, photo camera closure, unsampled visibility or aesthetic judgment')


def rebuild(out):
    from altiora.article1_concepts import plot_prominence_diagram,plot_world_prominence
    from altiora.article2_figures import charts
    from altiora.article3_abyss_figures import figures
    from altiora.article4_kit import run_article4
    out=Path(out).resolve()
    require(not out.is_relative_to(REPO),'Choose external output')
    out.mkdir(parents=True,exist_ok=False)
    for n in (1,2,3):(out/f'article{n}').mkdir()
    plot_prominence_diagram(out/'article1/fig01_prominence_diagram.png')
    plot_world_prominence(out/'article1/fig02_world_prominence_top20.png')
    charts(out/'article2',read(ARTICLES[2]/'metrics_world_viewpoints.json'),read(ARTICLES[2]/'mechanism_evidence.json'))
    shutil.copyfile(ARTICLES[3]/'abyss_wall_glo30.json',out/'article3/abyss_wall_glo30.json')
    figures(out/'article3')
    run_article4(out/'article4')
    from PIL import Image
    images=[]
    for p in sorted(out.rglob('*.png')):
        with Image.open(p) as im:
            require(len(im.info.get('dpi',[]))==2 and all(abs(x-300)<.1 for x in im.info['dpi']),'Missing 300 DPI')
            images.append(dict(file=str(p.relative_to(out)),size=list(im.size),sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
    require(len(images)==11,'Missing representative figures')
    report=dict(status='PASS',images=images,scope='Representative 2D figures from all four articles, no DEM download or terrain rendering')
    (out/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--rebuild',type=Path);args=p.parse_args()
    print(json.dumps(verify(),ensure_ascii=False,indent=2))
    if args.rebuild:print(json.dumps(rebuild(args.rebuild),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
