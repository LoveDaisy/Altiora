"""Bounded calibration probe; writes JSON to stdout, no production output."""
from geometry import *
from shapely import polygons, union_all, convex_hull, multipoints, difference


def coverage(g, low, high, cutoff=3000, support_mask=None):
    """Conservative continuous angular coverage, independent of viewport pixels.

    Coordinates are side/along and (y-eye)/along. Along is positive. Every
    occluder vertex precedes every swept support vertex, so projection coverage
    also proves depth order. Sweep hulls over-approximate moving triangles.
    """
    changed = np.any(low != g['base'], axis=1) | np.any(high != g['base'], axis=1)
    if support_mask is not None:
        changed |= support_mask
    touched = np.any(changed[g['tri']], axis=1)
    support = g['tri'][touched]
    ids = np.unique(support)

    def angular(p):
        d, s = coordinates(g, p)
        return np.stack([s/d, (p[:, 1]-g['eye'])/d], axis=1), d

    a, da = angular(low)
    b, db = angular(high)
    original, _ = angular(g['base'])
    sweep = convex_hull(multipoints(np.concatenate([a[support], b[support], original[support]], axis=1)))
    target = union_all(sweep)
    lo, hi = target.bounds[:2], target.bounds[2:]
    baseline, depth = angular(g['base'])
    tr = g['tri']
    ok = (~touched) & (depth[tr].min(axis=1)>1) & (depth[tr].max(axis=1)<cutoff)
    projected = baseline[tr]
    ok &= np.all(projected.max(axis=1)>=lo, axis=1) & np.all(projected.min(axis=1)<=hi, axis=1)
    occluders = polygons(projected[ok])
    curtain = union_all(occluders)
    uncovered = difference(target, curtain)
    padded = target.buffer(1e-6)
    return dict(touchedTriangles=int(touched.sum()), vertices=int(changed.sum()),
                supportMinAlong=float(min(da[ids].min(), db[ids].min())),
                foregroundMaxAlong=float(depth[tr[ok]].max()),
                foregroundTriangles=int(ok.sum()),
                sweptAngularArea=float(target.area), uncoveredAngularArea=float(uncovered.area),
                coverage=bool(curtain.covers(target)),
                paddedCoverage=bool(curtain.covers(padded)),
                paddedUncoveredArea=float(difference(padded, curtain).area),
                padding=1e-6,
                angularMargin=float(target.distance(curtain.boundary)) if curtain.covers(target) else 0.,
                angularBounds=list(target.bounds)), target, curtain


if __name__ == '__main__':
    g = load()
    for radius in [450, 600, 750]:
        for amplitude in [100, 250, 400, 718]:
            spec = dict(centerAlong=3952.296141497731, radiusAlong=radius, radiusSide=450, amplitude=amplitude)
            high, _ = deform(g, spec)
            low, _ = deform(g, dict(spec, amplitude=-718))
            r, _, _ = coverage(g, low, high)
            print(json.dumps(dict(radius=radius, amplitude=amplitude, **r)), flush=True)
