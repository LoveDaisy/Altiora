"""Small offline UI data: analytic interval unions, not sampled connectivity.
Run with the pinned wall-width requirements, single thread, external --out.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from model import HERE, config, load, weight, deform, ridge_mask, horizon
from saddle import edges, edge_intervals, metrics, local_envelope, output_events

LEVELS = [.760, .761, .762, .800, .869, .870, .871, .950]


def main(out):
    if not __debug__: raise RuntimeError('Do not disable assertions')
    out=out.resolve()
    if HERE == out or HERE in out.parents: raise ValueError('Use external output')
    out.mkdir(parents=True,exist_ok=True)
    spec=config();g=load();w=weight(g,spec['support']);ridge=ridge_mask(g,spec['support'])
    centre=float(np.rad2deg(horizon(g,g['base'],np.array([-.001,0,.001]),ridge)[0][1]))
    old=json.loads((HERE/'evidence/saddle-results.json').read_text())
    result=dict(centreElevationDegrees=centre,domainDegrees=[-30,30],levels=LEVELS,cases={},
                definition='analytic projected-edge superlevel union; centre component W, all intervals sum T',
                inputTerrainSha256=spec['baselineSha256'],inputMetadataSha256=spec['metadataSha256'],
                sourceSha256={p:hashlib.sha256((HERE/p).read_bytes()).hexdigest() for p in ['interactive.py','model.py','saddle.py','cases.json']})
    for name in spec['cases']:
        p,dh=deform(g,spec['cases'][name],w);e=edges(g,p)
        levels=[dict(q=q,elevationDegrees=q*centre,**metrics(edge_intervals(e,q*centre))) for q in LEVELS]
        assert all(not row['censored'] for row in levels)
        assert all(a['connectedDegrees']>=b['connectedDegrees'] for a,b in zip(levels,levels[1:]))
        for row in old['cases'].get(name,{}).get('levels',[])+old['cases'].get(name,{}).get('interactiveLevels',[]):
            current=next(v for v in levels if v['q']==row['q'])
            assert abs(current['connectedDegrees']-row['analytic']['connectedDegrees'])<1e-8
            assert abs(current['totalDegrees']-row['analytic']['totalDegrees'])<1e-8
        record=dict(levels=levels, vertexSha256=hashlib.sha256(p.astype("<f4").tobytes()).hexdigest())
        if name in old['cases']:
            saddle=old['cases'][name]['saddle'];x=saddle['azimuthDegrees'];span=.2 if name=='real' else .012
            default=[x-span,x+span]
            for row in levels:
                bounds=default.copy()
                # Locate the entire gap in full analytic intervals, before cropping.
                gap=next(([a[1],b[0]] for a,b in zip(row['intervalsDegrees'],row['intervalsDegrees'][1:])
                          if a[1]<x<b[0]),None)
                if gap and abs(row['q']-saddle['q'])<.003:
                    pad=max(span*.25,(gap[1]-gap[0])*.25)
                    bounds=[min(bounds[0],gap[0]-pad),max(bounds[1],gap[1]+pad)]
                    assert bounds[0]<gap[0]<x<gap[1]<bounds[1]
                row['zoomBoundsDegrees']=bounds
            left=min(row['zoomBoundsDegrees'][0] for row in levels)
            right=max(row['zoomBoundsDegrees'][1] for row in levels)
            bounds=np.linspace(left,right,int(np.ceil((right-left)/.025))+1)
            events=output_events(np.vstack([local_envelope(e,[a,b])[1] for a,b in zip(bounds,bounds[1:])]))
            record.update(saddle=dict(azimuthDegrees=x,elevationDegrees=saddle['elevationDegrees'],q=saddle['q']),localEnvelope=events.tolist())
            # Independent triangle cuts check every event (uniform two-point pair).
            for a,b in events:
                hh=horizon(g,p,np.array([a,a+1e-7]),ridge)
                assert abs(float(np.rad2deg(hh[0][0]))-b)<1e-7
        result['cases'][name]=record
        print(name,[(r['q'],round(r['connectedDegrees'],6)) for r in levels],flush=True)
    assert abs(result['cases']['wall']['levels'][5]['connectedDegrees']-25.250090)<1e-6
    (out/'interactive.json').write_text(json.dumps(result,separators=(',',':'))+'\n')
    print('PASS: 24 analytic presets; prior independent values; every local event vs triangle cut')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);main(p.parse_args().out)
