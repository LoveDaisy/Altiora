"""Double-sided CPU pinhole depth raster; near-plane clipping, no GPU/shader.

Single-thread numba loops, no shadow, fog, atmosphere, texture or indirect light.
Pixel centres are finite probes; continuous coverage is separately certified.
"""
import numpy as np
from numba import njit
from geometry import camera, CAMERA


@njit(cache=True)
def _raster(projected, tri, width, height, near):
    depth = np.full((height, width), np.inf)
    owner = np.full((height, width), -1, np.int32)
    for tid in range(len(tri)):
        # Homogeneous pixel coordinates, clip before perspective divide.
        source = np.empty((3, 3))
        for i in range(3):
            q = projected[tri[tid, i]]
            source[i] = np.array([(q[0]-width/2)*q[2], (q[1]-height/2)*q[2], q[2]])
        poly = np.empty((5, 3))
        count = 0
        for i in range(3):
            a, b = source[i-1], source[i]
            ina, inb = a[2]>=near, b[2]>=near
            if ina != inb:
                poly[count] = a+(b-a)*((near-a[2])/(b[2]-a[2]))
                count += 1
            if inb:
                poly[count] = b
                count += 1
        for j in range(1, count-1):
            clip = np.empty((3, 3))
            clip[0], clip[1], clip[2] = poly[0], poly[j], poly[j+1]
            x, y, iz = np.empty(3), np.empty(3), np.empty(3)
            for k in range(3):
                iz[k] = 1/clip[k, 2]
                x[k] = width/2+clip[k, 0]*iz[k]
                y[k] = height/2+clip[k, 1]*iz[k]
            xmin = max(0, int(np.ceil(x.min()-.5)))
            xmax = min(width-1, int(np.floor(x.max()-.5)))
            ymin = max(0, int(np.ceil(y.min()-.5)))
            ymax = min(height-1, int(np.floor(y.max()-.5)))
            den = (y[1]-y[2])*(x[0]-x[2])+(x[2]-x[1])*(y[0]-y[2])
            if abs(den)<1e-16:
                continue
            for row in range(ymin, ymax+1):
                for col in range(xmin, xmax+1):
                    px, py = col+.5, row+.5
                    u = ((y[1]-y[2])*(px-x[2])+(x[2]-x[1])*(py-y[2]))/den
                    v = ((y[2]-y[0])*(px-x[2])+(x[0]-x[2])*(py-y[2]))/den
                    if u>=-1e-12 and v>=-1e-12 and u+v<=1+1e-12:
                        z = 1/(u*iz[0]+v*iz[1]+(1-u-v)*iz[2])
                        if z<depth[row, col] and z<=90000:
                            depth[row, col], owner[row, col] = z, tid
    return depth, owner


def raster(g, vertices, width=1294, height=230, triangles=None):
    return _raster(camera(g, vertices, width, height),
                   g['tri'] if triangles is None else triangles, width, height, CAMERA['nearMetres'])


def shade(g, vertices, owner):
    faces = vertices[g['tri']]
    normals = np.cross(faces[:, 1]-faces[:, 0], faces[:, 2]-faces[:, 0])
    normals *= np.where(normals[:, 1]<0, -1, 1)[:, None]
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    sun = np.array([.85, .65, .4]); sun /= np.linalg.norm(sun)
    light = .48+.65*np.maximum(0, normals@sun)
    h = np.linalg.norm(faces+np.array([0, 6371008.8, 0]), axis=2).mean(axis=1)-6371008.8
    snow = np.clip((h-4600)/600, 0, 1)
    col = (1-snow[:, None])*np.array([.36,.40,.34])+snow[:, None]*np.array([.9,.93,.94])
    col *= light[:, None]
    rgb = np.full((*owner.shape, 3), [205,217,224], np.uint8)
    valid = owner>=0
    rgb[valid] = np.clip(col[owner[valid]]*255, 0, 255).astype('u1')
    return rgb


@njit(cache=True)
def ray_first(vertices, tri, origin, targets):
    """Independent Möller–Trumbore; normalized target parameter=1."""
    hits, tids = np.full(len(targets), np.inf), np.full(len(targets), -1, np.int32)
    for k in range(len(targets)):
        direction = targets[k]-origin
        for tid in range(len(tri)):
            a, b, c = vertices[tri[tid,0]], vertices[tri[tid,1]], vertices[tri[tid,2]]
            e1, e2 = b-a, c-a
            h = np.cross(direction, e2)
            det = np.sum(e1*h)
            if abs(det)<1e-10:
                continue
            s = origin-a
            u = np.sum(s*h)/det
            if u < -1e-10 or u > 1+1e-10:
                continue
            q = np.cross(s, e1)
            v = np.sum(direction*q)/det
            if v < -1e-10 or u+v > 1+1e-10:
                continue
            t = np.sum(e2*q)/det
            if t>1e-9 and t<hits[k]:
                hits[k], tids[k] = t, tid
    return hits, tids
