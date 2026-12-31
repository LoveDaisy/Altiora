"""Fast offline consumer audit of delivered evidence (Python standard library).

Does not rerun or replace the independent geometric computation in saddle.py.
Detects stale hashes, broken data/summary pairing and the known missed-gap case.
"""
import csv
import gzip
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]


def main():
    if not __debug__:raise RuntimeError('Do not disable verification with -O')
    manifest=json.loads((HERE/'evidence-manifest.json').read_text())
    for name,digest in manifest['files'].items():
        assert hashlib.sha256((HERE/name).read_bytes()).hexdigest()==digest, name
    for name,digest in manifest.get('sharedDependencies',{}).items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest, name
    spec=json.loads((HERE/'cases.json').read_text())
    for name,key in [('meili.u16','baselineSha256'),('meili.json','metadataSha256')]:
        assert hashlib.sha256((ROOT/'public/data'/name).read_bytes()).hexdigest()==spec[key]
    report=json.loads((HERE/'evidence/saddle-results.json').read_text())
    assert report['status']=='passed'
    rows=list(csv.DictReader(gzip.open(HERE/'evidence/saddle-skyline.csv.gz','rt')))
    local=list(csv.DictReader((HERE/'evidence/saddle-local-cuts.csv').open()))
    assert len(rows)==24002 and len(local)==1202
    for name,case in report['cases'].items():
        assert len([r for r in rows if r['case']==name])==12001
        for level in case['levels']+case['interactiveLevels']:
            exact=level['analytic'];iv=exact['intervalsDegrees']
            assert all(-30<=a<b<=30 for a,b in iv)
            assert all(iv[k][1]<iv[k+1][0] for k in range(len(iv)-1))
            assert abs(sum(b-a for a,b in iv)-exact['totalDegrees'])<1e-9
            central=[(a,b) for a,b in iv if a<=0<=b]
            assert len(central)==1
            assert abs(central[0][1]-central[0][0]-exact['connectedDegrees'])<1e-9
        before,after=[r['analytic'] for r in case['interactiveLevels']]
        assert abs(before['connectedDegrees']-after['connectedDegrees']-
                   case['definitionExcludedDegrees']-case['belowHighWithinFormerCentreDegrees'])<1e-8
        events=list(csv.DictReader((HERE/f'evidence/{name}-saddle-events.csv').open()))
        angles=[float(r['azimuth_deg']) for r in events]
        assert all(a<b for a,b in zip(angles,angles[1:])), f'{name}: duplicate/non-increasing output azimuth'
        s=case['saddle'];data=[(float(r['azimuth_deg']),float(r['elevation_deg'])) for r in local if r['case']==name]
        nearest=min(data,key=lambda r:abs(r[0]-s['azimuthDegrees']))
        assert abs(nearest[1]-s['elevationDegrees'])<1e-8
        for record in s['local0001DegreeCutCrossings']:
            level=next(r['elevationDegrees'] for r in case['levels'] if r['q']==record['q'])
            crossings=[]
            for (a,v),(b,w) in zip(data,data[1:]):
                if (v>=level)!=(w>=level):crossings.append(a+(level-v)*(b-a)/(w-v))
            assert len(crossings)==len(record['analyticCrossingsDegrees'])
            assert all(abs(a-b)<1e-6 for a,b in zip(crossings,record['analyticCrossingsDegrees']))
        # Audit that the coarse plot data really imply its reported sampled
        # central component, including the known false connection at wall .870.
        fine=[r for r in rows if r['case']==name]
        for level in case['levels']:
            centre=len(fine)//2;a=b=centre;threshold=level['elevationDegrees']
            while a>0 and float(fine[a-1]['elevation_deg'])>=threshold:a-=1
            while b<len(fine)-1 and float(fine[b+1]['elevation_deg'])>=threshold:b+=1
            def crossing(i,j):
                x,y=float(fine[i]['azimuth_deg']),float(fine[j]['azimuth_deg'])
                v,w=float(fine[i]['elevation_deg']),float(fine[j]['elevation_deg'])
                return x+(threshold-v)*(y-x)/(w-v)
            width=crossing(b,b+1)-crossing(a-1,a)
            assert abs(width-level['sampling']['fine005']['connectedDegrees'])<1e-6
    wall=report['cases']['wall'];lo,hi=wall['levels']
    assert not wall['saddle']['requestedPairBracketsSaddle']
    assert lo['sampling']['original025']['connectedDegrees']-lo['analytic']['connectedDegrees']>19
    assert lo['sampling']['fine005']['connectedDegrees']-lo['analytic']['connectedDegrees']>19
    assert lo['analytic']['connectedDegrees']-hi['analytic']['connectedDegrees']<.1
    assert report['cases']['real']['saddle']['requestedPairBracketsSaddle']
    for row in report['sensitivity']:
        lo,hi=row['interactiveLevels']
        assert lo['connectedDegrees']-hi['connectedDegrees']>5
    ui=json.loads((HERE/'interactive.json').read_text())
    for name,digest in ui['sourceSha256'].items():
        assert hashlib.sha256((HERE/name).read_bytes()).hexdigest()==digest, name
    assert ui['inputTerrainSha256']==spec['baselineSha256']
    assert ui['inputMetadataSha256']==spec['metadataSha256']
    assert len(ui['levels'])==8 and len(ui['cases'])==3
    for name,case in ui['cases'].items():
        assert [row['q'] for row in case['levels']]==ui['levels']
        for row in case['levels']:
            iv=row['intervalsDegrees'];central=[(a,b) for a,b in iv if a<=0<=b]
            assert all(-30<=a<b<=30 for a,b in iv)
            assert all(a[1]<b[0] for a,b in zip(iv,iv[1:]))
            assert len(central)==1 and abs(central[0][1]-central[0][0]-row['connectedDegrees'])<1e-9
            assert abs(sum(b-a for a,b in iv)-row['totalDegrees'])<1e-9
            assert not row['censored']
        if 'localEnvelope' in case:
            ev=case['localEnvelope'];assert all(a[0]<b[0] for a,b in zip(ev,ev[1:]))
    for name,levels in [('real',[.761,.762]),('wall',[.870,.871])]:
        case=ui['cases'][name];theta=case['saddle']['azimuthDegrees']
        for q in levels:
            row=next(r for r in case['levels'] if r['q']==q);iv=row['intervalsDegrees']
            gap=next((a[1],b[0]) for a,b in zip(iv,iv[1:]) if a[1]<theta<b[0])
            left,right=row['zoomBoundsDegrees']
            assert left<gap[0]<theta<gap[1]<right
            assert case['localEnvelope'][0][0]<=left+1e-11 and right<=case['localEnvelope'][-1][0]+1e-11
    assert abs(ui['cases']['wall']['levels'][5]['connectedDegrees']-25.250090)<1e-6
    baseline=json.loads((HERE/'evidence/verification.json').read_text())
    assert baseline['status']=='passed' and baseline['depthAttributionResolutions']==[[1200,600],[600,300]]
    print('PASS: hashes, fixed inputs, 24002 global / 1202 local cuts, interval identities, gap roots, known sampling failure, five sensitivity variants, two depth-attribution grids, 24 analytic UI presets')


if __name__=='__main__':main()
