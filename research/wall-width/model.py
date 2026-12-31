"""Wall experiment. Shared baseline/renderer stay authoritative in hidden-valley.

No terrain or renderer forks; only the new wing deformation and azimuth cuts
live here. Coordinates and height increments are physical metres.
"""
import hashlib
import json
import sys
from pathlib import Path
import numpy as np
from numba import njit

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / 'hidden-valley'))
from geometry import load, section, coordinates, camera, CAMERA, EXPECTED_SHA  # noqa: E402
from render import raster, shade, ray_first  # noqa: E402


def config():
    spec = json.loads((HERE / 'cases.json').read_text())
    assert spec['baselineSha256'] == EXPECTED_SHA
    meta_path=HERE.parents[1] / 'public/data/meili.json'
    assert hashlib.sha256(meta_path.read_bytes()).hexdigest() == spec['metadataSha256'], 'Baseline metadata differs; cannot reproduce this version'
    CAMERA.update(spec['camera'])
    return spec


def smooth(a, b, x):
    q = np.clip((x-a)/(b-a), 0, 1)
    return q*q*(3-2*q)


def weight(g, support):
    q = support
    s, t = np.abs(g['side']), g['along']
    return (smooth(q['sideInner'], q['sideFull'], s)
            * (1-smooth(q['sidePlateau'], q['sideOuter'], s))
            * smooth(q['alongStart'], q['alongFull'], t)
            * (1-smooth(q['alongPlateau'], q['alongEnd'], t)))


def ridge_mask(g, support):
    """Fixed identity in baseline sea-level coordinates, never changed heights."""
    tri = g['tri']; q = support
    return ((g['along'][tri].mean(axis=1) >= q['alongStart'])
            & (g['along'][tri].mean(axis=1) <= q['alongEnd'])
            & (abs(g['side'][tri].mean(axis=1)) <= q['sideOuter']))


def deform(g, spec, w):
    if spec['mode'] == 'baseline':
        dh = np.zeros_like(w)
    elif spec['mode'] == 'lower':
        dh = -spec['metres']*w
    elif spec['mode'] == 'raiseTo':
        dh = np.maximum(0, spec['metres']-g['h'])*w
    else:
        raise ValueError(spec)
    base64 = g['local'](g['lon'], g['lat'], g['h'])
    target = g['local'](g['lon'], g['lat'], g['h']+dh)
    delta = (target-base64).astype('f4').astype(float)
    return (g['base']+delta).astype('f4').astype(float), dh


@njit(cache=True)
def skyline(d, x, y, tri, theta, ridge):
    """Exact triangle/vertical-plane intersections at sampled azimuths.

    dist stores horizontal range, not slant range.
    All forward terrain participates in the physical maximum. The ridge-only
    maximum is a separate diagnostic, NEVER an occluder removal from that max.
    Wrap is irrelevant: delivered forward mesh has angles within (-90,90).
    """
    n = len(theta)
    top, own, dist = np.full(n, -np.inf), np.full(n, -1, np.int32), np.zeros(n)
    ridge_top = np.full(n, -np.inf)
    foreground_top = np.full(n, -np.inf)
    ang = np.arctan2(x, d)
    step = theta[1]-theta[0]
    cs, sn = np.cos(theta), np.sin(theta)
    for tid in range(len(tri)):
        ids = tri[tid]
        # No changed terrain or relevant horizon crosses d=0; retain safe
        # full angular scan for such near/back triangles instead of dropping.
        if max(d[ids[0]], d[ids[1]], d[ids[2]]) <= 0:
            continue
        if min(d[ids[0]], d[ids[1]], d[ids[2]]) <= 0:
            lo, hi = 0, n-1
        else:
            lo = max(0, int(np.ceil((min(ang[ids[0]], ang[ids[1]], ang[ids[2]])-theta[0])/step))-1)
            hi = min(n-1, int(np.floor((max(ang[ids[0]], ang[ids[1]], ang[ids[2]])-theta[0])/step))+1)
        for k in range(lo, hi+1):
            for j in range(3):
                a, b = ids[j], ids[(j+1)%3]
                sa, sb = x[a]*cs[k]-d[a]*sn[k], x[b]*cs[k]-d[b]*sn[k]
                if sa*sb > 0 or abs(sa-sb) < 1e-12:
                    continue
                f = sa/(sa-sb)
                dd, xx = d[a]+f*(d[b]-d[a]), x[a]+f*(x[b]-x[a])
                rr = dd*cs[k]+xx*sn[k]
                if rr <= .5:
                    continue
                elev = np.arctan2(y[a]+f*(y[b]-y[a]), rr)
                if ridge[tid]:
                    ridge_top[k] = max(ridge_top[k], elev)
                else:
                    foreground_top[k] = max(foreground_top[k], elev)
                if elev > top[k]:
                    top[k], own[k], dist[k] = elev, tid, rr
    return top, own, dist, ridge_top, foreground_top


def horizon(g, p, theta, ridge):
    d, s = coordinates(g, p)
    return skyline(d, -s, p[:, 1]-g['eye'], g['tri'], np.deg2rad(theta), ridge)


def component(theta, values, threshold):
    """Connected superlevel interval containing azimuth zero; interpolate edges.

    Returns censored edges explicitly; no gap closing or joining other peaks.
    Linear angle interpolation has sampling error; 2x checks at declared q
    do not certify extrema or topology between azimuth samples.
    """
    i = int(np.argmin(abs(theta)))
    if values[i] < threshold:
        return dict(widthDegrees=0., leftDegrees=0., rightDegrees=0., censored=False)
    a = b = i
    while a > 0 and values[a-1] >= threshold:
        a -= 1
    while b < len(theta)-1 and values[b+1] >= threshold:
        b += 1
    left = float(theta[a]) if a == 0 else float(np.interp(threshold, [values[a-1], values[a]], [theta[a-1], theta[a]]))
    right = float(theta[b]) if b == len(theta)-1 else float(np.interp(threshold, [values[b+1], values[b]], [theta[b+1], theta[b]]))
    return dict(widthDegrees=right-left, leftDegrees=left, rightDegrees=right,
                censored=bool(a == 0 or b == len(theta)-1))
