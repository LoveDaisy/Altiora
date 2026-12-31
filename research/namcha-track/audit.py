"""Independent raw-tile sampling, Cartesian LOS, sphere and WGS84.

Uses the prior independent chain, including its own terminal grid indexing;
does not import track.geometry or its radial clearance formula.
"""
import importlib.util
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'research/namcha'))
spec = importlib.util.spec_from_file_location('parallax_audit',ROOT/'research/namcha-parallax/independent.py')
prior = importlib.util.module_from_spec(spec); spec.loader.exec_module(prior)


class EyeSource:
    """Only the origin height is overridden for the explicitly raised-eye control."""
    def __init__(self, src, s):
        self.src=src; self.s=s
        self.origin=src.origin; self.dx=src.dx; self.dy=src.dy
    def heights(self, lo, la):
        if np.ndim(lo)==0 and lo==self.s['lon'] and la==self.s['lat']:
            return self.s['eye_absolute_m']-2
        return self.src.heights(lo,la)


def run(cache, stations, targets):
    src=prior.Native(cache); rows=[]
    for s in stations:
        assert abs(float(src.heights(s['lon'],s['lat']))-s['ground_m']) < 1e-6
        O=prior.sphere_xyz(s['lon'],s['lat'],s['eye_absolute_m'])
        skyline=s['relative10']
        for p,angle in [(skyline,skyline['angle_deg']),
                        *[(hit,float(a)) for a,hit in s['first_hits'].items() if hit is not None]]:
            height=float(src.heights(p['lon'],p['lat']))
            assert abs(height-p['height_m'])<1e-6
            P=prior.sphere_xyz(p['lon'],p['lat'],height)
            assert abs(float(prior.angles(O,P,s['lon'],s['lat']))-angle)<1e-6
        for name, target in targets.items():
            assert abs(float(src.heights(target['lon'],target['lat']))-target['height_m']) < 1e-6
            source=EyeSource(src,s)
            sphere=prior.common(source,s,target,False)
            wgs=prior.common(source,s,target,True)
            primary=s['points'][name]['los']
            assert primary['visible']==sphere['visible']==wgs['visible'], (s['id'],name)
            assert abs(sphere['target_angle_deg']-s['points'][name]['elevation_deg'])<1e-6
            rows.append(dict(station=s['id'],target=name,sphere=sphere,WGS84=wgs,
                             classifications_agree=True))
    return rows
