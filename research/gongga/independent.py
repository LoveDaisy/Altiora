"""Independent straight WGS84 ECEF chord check (no effective-sphere angle code)."""
import numpy as np
from pyproj import Transformer

TO_XYZ = Transformer.from_crs(4979, 4978, always_xy=True)
TO_LLH = Transformer.from_crs(4978, 4979, always_xy=True)


def chord_check(dem, observer, target, step=5, geoid_constant=0, differential=0, nearest=False, geoid_bulge=0):
    # Treat orthometric H as h-N. N is a test field, NOT an EGM2008 conversion.
    lo, la = observer['lon'], observer['lat']
    h0 = float(dem.sample(lo, la, nearest=nearest)) + observer.get('eye_m', 2) + geoid_constant
    p = np.array(TO_XYZ.transform(lo, la, h0))
    q = np.array(TO_XYZ.transform(target['lon'], target['lat'],
                                  target['height_m']+geoid_constant+differential))
    d = np.linalg.norm(q-p)
    t = np.linspace(0, 1, int(np.ceil(d/step))+1)[1:-1]
    xyz = p[:,None]+(q-p)[:,None]*t
    lons, lats, heights = TO_LLH.transform(*xyz)
    surface = dem.sample(lons, lats, nearest=nearest)+geoid_constant+differential*t+geoid_bulge*np.sin(np.pi*t)
    clearance = heights-surface
    idx = int(np.argmin(clearance))
    far = (t*d > 30) & ((1-t)*d > 30)
    idx30 = int(np.argmin(np.where(far, clearance, np.inf)))
    # An independently formed observer local normal and horizontal projection.
    normal = np.array([np.cos(np.radians(la))*np.cos(np.radians(lo)),
                       np.cos(np.radians(la))*np.sin(np.radians(lo)),np.sin(np.radians(la))])
    v = q-p
    u = float(v@normal)
    el = np.degrees(np.arctan2(u, np.sqrt(v@v-u*u)))
    return dict(min_clearance_m=float(clearance[idx]),
                min_clearance_30m_inset_m=float(clearance[idx30]),
                min_lon=float(lons[idx]), min_lat=float(lats[idx]),
                at_fraction=float(t[idx]),
                min_30m_inset_lon=float(lons[idx30]), min_30m_inset_lat=float(lats[idx30]),
                min_30m_inset_at_fraction=float(t[idx30]), any_blocked=bool(np.any(clearance < 0)),
                summit_elevation_deg=float(el), chord_samples=len(t),
                geoid_constant_m=geoid_constant, geoid_end_minus_start_m=differential,
                geoid_midpoint_bulge_m=geoid_bulge,
                nearest=nearest)
