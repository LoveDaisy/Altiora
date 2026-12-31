"""Offline evidence audit; no network, no probe imports, no raster libraries."""
import argparse
from decimal import Decimal, ROUND_FLOOR
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
sys.dont_write_bytecode=True
from paths import external_paths

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]

def read(p):return json.loads(Path(p).read_text())

def compare_evidence(actual,expected):
    """Only source version records may differ; data and extracted geometry are exact."""
    actual=dict(actual);expected=dict(expected)
    current=actual.pop('source_versions');historical=expected.pop('source_versions')
    assert current.keys()==historical.keys()
    assert actual==expected,'data or extracted evidence changed'
    return {f:dict(historical=historical[f],current=current[f]) for f in current if current[f]!=historical[f]}


def check(folder,cache=None,root=ROOT):
    report=read(folder/'points.json');sources=read(folder/'sources.json')
    for file,expected in report['input_files'].items():
        assert hashlib.sha256((root/file).read_bytes()).hexdigest()==expected,file
    source_changes={file:dict(historical=expected,current=hashlib.sha256((root/file).read_bytes()).hexdigest())
        for file,expected in report['source_versions'].items()
        if hashlib.sha256((root/file).read_bytes()).hexdigest()!=expected}
    # Independent source identity vs the existing, external-to-this-run locks.
    for source in read(root/'research/gongga/data-manifest.json'):
        name=source['url'].split('/')[-2]
        assert sources[name]['DEM']['sha256']==source['sha256']
    cells={n:{f"{v['row']},{v['col']}":v for v in values} for n,values in report['cells'].items()}
    raw_objects=0
    if cache is not None:
        # Optional fresh raw audit: independent direct windows for *each* retained
        # source cell, after checking whole-file identities against fixed locks.
        import rasterio
        from rasterio.windows import Window
        for tile,kinds in sources.items():
            for kind,source in kinds.items():
                path=cache/source['url'].split('/')[-1]
                h=hashlib.sha256()
                with open(path,'rb') as stream:
                    for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
                assert h.hexdigest()==source['sha256'],str(path)
                with rasterio.open(path) as ds:
                    for cell in cells[tile].values():
                        value=ds.read(1,window=Window(cell['col'],cell['row'],1,1))[0,0]
                        assert float(value)==cell[kind],(tile,kind,cell)
                raw_objects+=1
    meta=read(root/'public/data/meili.json');binary=(root/'public/data/meili.u16').read_bytes()
    assert hashlib.sha256(binary).hexdigest()==meta['sha256']==report['meili_chain']['sha256']
    assert report['meili_chain']['full_delivered_grid_rebuilt']
    gg=read(root/'research/gongga/results.json');by_id={p['id']:p for p in report['points']}
    expected={'gongga_summit':(gg['target']['lon'],gg['target']['lat'])}
    for case in gg['cases'][:2]:
        tag='gongga_'+case['id'];expected[tag+'_eye']=(case['lon'],case['lat'])
        expected[tag+'_control']=(case['control_lon'],case['control_lat'])
        expected[tag+'_native_target_min']=(case['dem_target_ecef']['min_lon'],case['dem_target_ecef']['min_lat'])
        import gzip,csv
        with gzip.open(root/f"research/gongga/profiles/{case['id']}.csv.gz",'rt') as stream:
            rows=list(csv.DictReader(stream))
        row=max((r for r in rows if case['distance_m']-5000<float(r['distance_m'])<case['distance_m']-1e-5),
            key=lambda r:float(r['terrain_elevation_deg']))
        expected[tag+'_near_peak']=(float(row['lon']),float(row['lat']))
    for id,(lon,lat) in expected.items():
        assert by_id[id]['lon']==lon and by_id[id]['lat']==lat,id
    modes=set();max_residual=0
    for point in report['points']:
        support=point['support'];vertices=support['vertices'];tile=support['tile'];source=sources[tile]['DEM']['geometry']
        assert all(sources[tile][kind]['geometry'][k]==source[k] for kind in ['FLM','EDM'] for k in ['shape','crs','transform'])
        assert abs(sum(v['weight'] for v in vertices)-1)<1e-7
        assert all(v['weight']>0 for v in vertices)
        classes={kind:sorted({cells[tile][v['cell']][kind] for v in vertices}) for kind in ['FLM','EDM']}
        assert classes==support['classes']
        h=sum(v['weight']*cells[tile][v['cell']]['DEM'] for v in vertices)
        assert abs(h-support['native_weighted_height_m'])<1e-7
        for v in vertices:
            raw=cells[tile][v['cell']];dx,_,x0,_,dy,y0=source['transform']
            assert raw['row']==v['row'] and raw['col']==v['col']
            assert abs(raw['lon']-(x0+(v['col']+.5)*dx))<3e-14
            assert abs(raw['lat']-(y0+(v['row']+.5)*dy))<3e-14
        if point['id'].startswith('gongga') or point['id']=='meili_native_summit':
            # Decimal arithmetic and tile-name origin, independent of rasterio
            # affine and probe.supports implementation.
            lon0=int(tile.split('_E')[1][:3]);lat0=int(tile.split('_N')[1][:2])+1
            x=(Decimal(str(point['lon']))-lon0)*3600
            y=(lat0-Decimal(str(point['lat'])))*3600
            if abs(x-round(x))<Decimal('1e-7'):x=Decimal(round(x))
            if abs(y-round(y))<Decimal('1e-7'):y=Decimal(round(y))
            c=int(x.to_integral_value(rounding=ROUND_FLOOR));r=int(y.to_integral_value(rounding=ROUND_FLOOR))
            u=float(x-c);v=float(y-r)
            want={(r,c):(1-u)*(1-v),(r,c+1):u*(1-v),(r+1,c):(1-u)*v,(r+1,c+1):u*v}
            want={k:w for k,w in want.items() if w>0}
            assert set(want)=={(v['row'],v['col']) for v in vertices},point['id']
            assert all(abs(v['weight']-want[(v['row'],v['col'])])<1e-7 for v in vertices)
            if 'reference_height_m' in point:assert abs(h-point['reference_height_m'])<1e-5
            modes.add('bilinear')
        else:
            material=point['mesh_point'];mesh=material['mesh_support']['vertices'];pos=[0.,0.,0.]
            assert len(vertices)==len(mesh),point['id']+' support count'
            for vertex,extracted in zip(vertices,mesh):
                assert (vertex['derived_row'],vertex['derived_col'])==(extracted['row'],extracted['col'])
                assert vertex['weight']==extracted['weight']
                assert vertex['rounded_height_m']==extracted['height_m']
            if point['id']=='meili_eye':
                ground=sum(v['weight']*v['rounded_height_m'] for v in vertices)
                assert abs(ground-material['ground_m'])<1e-9,'eye ground interpolation'
            for v in vertices:
                rr,cc=v['derived_row'],v['derived_col']
                assert v['row']==meta['sourceWindow'][1]+2*rr and v['col']==meta['sourceWindow'][0]+2*cc
                height=struct.unpack_from('<H',binary,2*(rr*meta['width']+cc))[0]
                assert height==v['rounded_height_m']==round(cells[tile][v['cell']]['DEM'])
                lo=math.radians(meta['lon0']+cc*meta['dLon']-meta['observer']['lon'])
                la=math.radians(meta['lat0']+rr*meta['dLat']);eye_lat=math.radians(meta['observer']['lat']);rad=6371008.8+height
                xyz=[rad*math.cos(la)*math.sin(lo),
                    rad*(math.sin(la)*math.sin(eye_lat)+math.cos(la)*math.cos(eye_lat)*math.cos(lo))-6371008.8,
                    -rad*(math.sin(la)*math.cos(eye_lat)-math.cos(la)*math.sin(eye_lat)*math.cos(lo))]
                for k in range(3):pos[k]+=struct.unpack('<f',struct.pack('<f',xyz[k]))[0]*v['weight']
            if 'original_position_m' in material:
                residual=max(abs(a-b) for a,b in zip(pos,material['original_position_m']))
                assert residual<1e-5,(point['id'],residual);max_residual=max(residual,max_residual)
                # Independently reconstruct face IDs from the documented index
                # topology [a,below,right], [right,below,diagonal].
                face=material['mesh_support']['face'];cell,side=divmod(face,2);rr,cc=divmod(cell,meta['width']-1)
                allowed={(rr,cc),(rr+1,cc),(rr,cc+1)} if side==0 else {(rr,cc+1),(rr+1,cc),(rr+1,cc+1)}
                assert all((v['row'],v['col']) in allowed for v in mesh)
            modes.add('stride2_triangle')
    # Re-extract only a short triangle cut from delivered mesh, and compare exact
    # point identity/support with retained evidence (all computation finished).
    fresh=json.loads(subprocess.check_output(['node',str(HERE/'meili-points.mjs'),str(root)],text=True))
    assert fresh==read(folder/'meili-points.json')
    for point in fresh['points']:assert by_id['meili_'+point['id']]['mesh_point']==point
    assert abs(by_id['meili_native_summit']['support']['native_weighted_height_m']-meta['nativeSummit']['height'])<1e-6
    assert len(report['points'])==17
    return dict(passed=True,points=len(report['points']),cells=sum(map(len,cells.values())),
        input_hashes_checked=len(report['input_files']),support_methods=sorted(modes),max_material_residual_m=max_residual,
        meili_exact_reextraction=True,raw_objects_checked=raw_objects,source_changes=source_changes)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--evidence',default=str(HERE/'evidence'));p.add_argument('--out');p.add_argument('--cache');p.add_argument('--root',default=str(ROOT));a=p.parse_args()
    if not __debug__:raise RuntimeError('Do not disable verification with -O')
    if a.out:external_paths(a.root,a.out)
    result=check(Path(a.evidence),Path(a.cache) if a.cache else None,Path(a.root).resolve());text=json.dumps(result,indent=2)+'\n'
    if a.out:Path(a.out).write_text(text)
    print(text)
