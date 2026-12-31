"""Primary spherical radial LOS; finite native-grid and dense terminal probes."""
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'research/namcha-parallax'))
from probe import distance, bearing, elevation, forward, horizon, first_hit, station, masks
from terrain import R


def distances(s, target, origin, dx, dy, coordinates):
    """All native-centre grid crossings, uniform samples, and terminal witnesses.

    Coordinates are monotone on these short Namcha rays. Crossings use 42
    vectorised bisections; no 1m endpoint blind interval is retained.
    """
    D = distance(s, target)
    ends = np.array([0., D])
    crosses = []
    for axis, step in enumerate([dx, dy]):
        a, b = (coordinates(ends)[axis] - origin[axis]) / step
        indices = np.arange(np.ceil(min(a, b)), np.floor(max(a, b)) + 1)
        left = np.zeros(len(indices)); right = np.full(len(indices), D)
        for _ in range(42):
            mid = (left + right) / 2
            v = (coordinates(mid)[axis] - origin[axis]) / step
            lower = (v < indices) == (a < b)
            left = np.where(lower, mid, left); right = np.where(lower, right, mid)
        crosses.extend(((left + right) / 2).tolist())
    terminal = np.unique(np.r_[np.geomspace(1e-5, 1, 1025), .003])
    d = np.unique(np.r_[.25, .5, np.arange(1, min(1000, D), .5),
                        np.arange(1000, D, 1), D-terminal, crosses])
    return d[(d > 0) & (d < D-1e-6)], np.asarray(crosses)


def los(t, s, target):
    D = distance(s, target); az = bearing(s, target)
    coords = lambda d: forward(s['lon'], s['lat'], az, d)
    d, crossings = distances(s, target, (t.lon0, t.lat0), t.dx, t.dy, coords)
    lo, la = coords(d); h = t.sample(lo, la)
    alpha = np.deg2rad(elevation(D, target['height_m'], s['eye_absolute_m']))
    # Intersection of straight sightline with the radial at each surface point.
    clear = (R+s['eye_absolute_m'])*np.cos(alpha)/np.cos(alpha+d/R) - (R+h)
    j = int(clear.argmin()); inner = np.flatnonzero((d > 30) & (d < D-30))
    jj = int(inner[np.argmin(clear[inner])]); term = np.flatnonzero(d > D-1)
    jt = int(term[np.argmin(clear[term])])
    neg = np.flatnonzero(clear < -1e-5)
    # Four-cell support makes retained witnesses replayable without original TIFFs.
    witnesses = []
    keep = {j, jj, jt, int(np.argmin(abs(d-(D-.003)))), int(np.argmin(abs(d-(D-1e-5))))}
    terminal_crossings=crossings[(crossings>D-1)&(crossings<D-1e-6)]
    for crossing in terminal_crossings:keep.add(int(np.argmin(abs(d-crossing))))
    for k in sorted(keep):
        x = (lo[k]-t.lon0)/t.dx; y = (la[k]-t.lat0)/t.dy
        c, r = int(np.floor(x)), int(np.floor(y))
        witnesses.append(dict(distance_m=float(d[k]),lon=float(lo[k]),lat=float(la[k]),
            height_m=float(h[k]),clearance_m=float(clear[k]),
            cell_origin=[t.lon0+c*t.dx,t.lat0+r*t.dy],spacing=[t.dx,t.dy],
            cells=t.a[r:r+2,c:c+2].tolist()))
    return dict(visible=bool(clear[j] >= -1e-5),min_clearance_m=float(clear[j]),
        control_distance_m=float(d[j]),control_lon=float(lo[j]),control_lat=float(la[j]),
        interior30_clearance_m=float(clear[jj]),terminal_min_clearance_m=float(clear[jt]),
        first_negative_sample_m=float(d[neg[0]]) if len(neg) else None,
        sample_count=len(d),native_grid_crossings='whole ray',terminal_offsets_m=[1e-5,1],
        native_crossing_count=len(crossings),terminal_native_crossing_offsets_m=(D-terminal_crossings).tolist(),
        tolerance_m=1e-5,witnesses=witnesses)
