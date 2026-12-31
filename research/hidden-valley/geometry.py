"""Independent NumPy rebuild of the delivered spherical, Float32 mesh (metres).

Does not import application geometry. All hypothetical changes are radial height
increments, sampled at original grid vertices; original topology is preserved.
"""
import hashlib
import json
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
R = 6371008.8
EXPECTED_SHA = 'abcca8fe160cc0fa4bb6455fc8187c873dc433c047b96c76d8a0031637d467fe'
CAMERA = dict(pitchDegrees=2, verticalFovDegrees=38, nearMetres=.5,
              farMetres=90000, width=1294, height=230)


def load():
    meta = json.loads((ROOT / 'public/data/meili.json').read_text())
    raw = (ROOT / 'public/data/meili.u16').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == EXPECTED_SHA == meta['sha256']
    h = np.frombuffer(raw, dtype='<u2').astype(float)
    w, n = meta['width'], meta['height']
    assert len(h) == w * n
    lon, lat = np.meshgrid(meta['lon0'] + np.arange(w)*meta['dLon'],
                          meta['lat0'] + np.arange(n)*meta['dLat'])
    o, p = meta['observer'], meta['summit']
    la0 = np.deg2rad(o['lat'])

    def local(lon, lat, h):
        la, dl = np.deg2rad(lat), np.deg2rad(lon-o['lon'])
        return np.stack([(R+h)*np.cos(la)*np.sin(dl),
                         (R+h)*(np.sin(la)*np.sin(la0)+np.cos(la)*np.cos(la0)*np.cos(dl))-R,
                         -(R+h)*(np.sin(la)*np.cos(la0)-np.cos(la)*np.sin(la0)*np.cos(dl))], axis=-1)

    c, r = (o['lon']-meta['lon0'])/meta['dLon'], (o['lat']-meta['lat0'])/meta['dLat']
    ic, ir = int(c), int(r)
    u, v = c-ic, r-ir
    a, b, cc, d = h[ir*w+ic], h[ir*w+ic+1], h[(ir+1)*w+ic], h[(ir+1)*w+ic+1]
    ground = a+(b-a)*u+(cc-a)*v if u+v <= 1 else d+(cc-d)*(1-u)+(b-d)*(1-v)
    eye = ground + o['eye']
    peak = local(p['lon'], p['lat'], p['height']).astype('f4').astype(float)
    distance = np.hypot(peak[0], peak[2])
    direction = peak[[0, 2]]/distance
    sea = local(lon.ravel(), lat.ravel(), 0.)
    along = sea[:, 0]*direction[0] + sea[:, 2]*direction[1]
    side = sea[:, 0]*direction[1] - sea[:, 2]*direction[0]
    base = local(lon.ravel(), lat.ravel(), h).astype('f4').astype(float)
    ids = np.arange(n*w).reshape(n, w)[:-1, :-1].ravel()
    tri = np.stack([np.stack([ids, ids+w, ids+1], axis=1),
                    np.stack([ids+1, ids+w, ids+w+1], axis=1)], axis=1).reshape(-1, 3)
    return dict(meta=meta, h=h, local=local, lon=lon.ravel(), lat=lat.ravel(),
                ground=ground, eye=eye, peak=peak, distance=distance,
                direction=direction, along=along, side=side, base=base, tri=tri)


def deform(g, spec):
    e = ((g['along']-spec['centerAlong'])/spec['radiusAlong'])**2 + ((g['side']-spec.get('centerSide', 0))/spec['radiusSide'])**2
    dh = spec['amplitude'] * np.maximum(0, 1-e)**2
    # Keep original attributes bit-for-bit outside support. Match application
    # convention: Float32 position and Float32 delta, then an endpoint round.
    q = g['local'](g['lon'], g['lat'], g['h']+dh)
    p = g['local'](g['lon'], g['lat'], g['h'])
    delta = (q-p).astype('f4').astype(float)
    vertices = (g['base']+delta).astype('f4').astype(float)
    return vertices, dh


def coordinates(g, vertices):
    d = vertices[:, 0]*g['direction'][0] + vertices[:, 2]*g['direction'][1]
    s = vertices[:, 0]*g['direction'][1] - vertices[:, 2]*g['direction'][0]
    return d, s


def section(g, vertices):
    d, s = coordinates(g, vertices)
    tr = g['tri']
    cross = (s[tr].min(axis=1) <= 0) & (s[tr].max(axis=1) >= 0)
    edges = tr[cross][:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    edges = np.unique(np.sort(edges, axis=1), axis=0)
    edges = edges[(s[edges[:, 0]]*s[edges[:, 1]] <= 0) & (np.abs(s[edges[:, 0]]-s[edges[:, 1]]) > 1e-12)]
    a, b = edges[:, 0], edges[:, 1]
    f = s[a]/(s[a]-s[b])
    pts = vertices[a]+f[:, None]*(vertices[b]-vertices[a])
    x = d[a]+f*(d[b]-d[a])
    order = np.argsort(x)
    x, pts = x[order], pts[order]
    keep = np.r_[True, np.diff(x)>1e-6]
    x, pts = x[keep], pts[keep]
    ends = [np.array([np.interp(t, x, pts[:, j]) for j in range(3)]) for t in [0, g['distance']]]
    keep = (x>1e-6) & (x<g['distance']-1e-6)
    return np.r_[0, x[keep], g['distance']], np.vstack([ends[0], pts[keep], ends[1]])


def camera(g, vertices, width, height):
    d, s = coordinates(g, vertices)
    y = vertices[:, 1]-g['eye']
    pitch = np.deg2rad(CAMERA['pitchDegrees'])
    z = d*np.cos(pitch)+y*np.sin(pitch)
    vertical = y*np.cos(pitch)-d*np.sin(pitch)
    scale = height/(2*np.tan(np.deg2rad(CAMERA['verticalFovDegrees']/2)))
    # Our signed side is camera LEFT; THREE lookAt uses forward cross up
    # as screen right. Keep the same handedness as the existing application.
    return np.stack([width/2 - scale*s/z, height/2-scale*vertical/z, z], axis=1)
