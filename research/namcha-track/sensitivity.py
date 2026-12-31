"""Small eye-height / radial phase checks at the actual switch-adjacent stations."""
import argparse
import json
from pathlib import Path
from geometry import horizon, los, station
from terrain import Terrain
from probe import ranges
from audit import run as independent

HERE=Path(__file__).resolve().parent


def run(cache,out):
    # Sources are checked by build.py before this serial subprocess is run.
    from build import checked_inputs,write
    lock=checked_inputs(cache);t=Terrain(cache);t.summit=lock['target'];eyes=[];sampling=[]
    for identity in [lock['stations'][i] for i in [0,5,6,12]]:
        base=station(t,identity)
        for height in [1,2,3]:
            s=dict(base);s.update(id=base['id']+f'_eye{height}',eye_m=height,
                eye_absolute_m=base['ground_m']+height)
            s['relative10']=horizon(t,s,s['azimuth_deg']+10)
            s['first_hits']={};s['points']={}
            from geometry import distance,elevation
            for name,p in lock['targets'].items():
                s['points'][name]=dict(elevation_deg=float(elevation(distance(s,p),p['height_m'],s['eye_absolute_m'])),los=los(t,s,p))
            eyes.append(s)
        for step in [.25,.5,1,2,5]:
            for phase in [0,step/2]:
                h=horizon(t,base,base['azimuth_deg']+10,d=ranges(step,phase))
                sampling.append(dict(station=base['id'],step_m=step,phase_m=phase,**h))
    audits=independent(cache,eyes,lock['targets'])
    # Diagnostic only: strip duplicate geographic witnesses already kept for baseline.
    compact=[]
    for s in eyes:
        compact.append(dict(id=s['id'],ground_m=s['ground_m'],eye_m=s['eye_m'],
            eye_absolute_m=s['eye_absolute_m'],relative10=s['relative10'],
            points={name:{k:v for k,v in p['los'].items() if k!='witnesses'} for name,p in s['points'].items()}))
    write(out,dict(eye_heights=compact,radial_phase=sampling,independent=audits,
        note='Fixed baseline 3D targets, same terrain; +1/+2/+3m relative eyes. Finite numeric checks, not field error bounds.'))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--cache',required=True,type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args();run(a.cache,a.out)
