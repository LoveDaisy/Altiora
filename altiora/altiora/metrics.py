"""Independent viewpoint dimensions on the GLO-30 surface (metres/degrees).

A target sector is an explicit distance band, not a named-massif segmentation or
snow classifier. All nearer terrain participates in its foreground horizon.
No weighted total or universal ranking is defined here. Reusable by settlement scans.
"""
from __future__ import annotations
from dataclasses import asdict, dataclass
import math
import numpy as np
from numba import njit, prange
from scipy.integrate import trapezoid
from altiora.dem import DEMGrid
from altiora.peaks import Peak, Viewpoint
from altiora.viewshed import (EARTH_RADIUS_M, DEFAULT_REFRACTION_K, _bilinear_sample,
                              effective_earth_radius, geodesic_distance_and_bearing)


@dataclass(frozen=True)
class TargetSector:
    azimuth_deg: float
    half_span_deg: float
    near_m: float
    far_m: float
    az_step_deg: float = .1
    floor_deg: float = 0.

    def __post_init__(self):
        if not all(math.isfinite(v) for v in asdict(self).values()):
            raise ValueError('Sector parameters must be finite')
        if not (0 < self.half_span_deg < 180 and 0 < self.az_step_deg <= self.half_span_deg
                and 30 < self.near_m < self.far_m and -89 < self.floor_deg < 89):
            raise ValueError('Invalid target sector or distance partition')


def destination(lat, lon, azimuth_deg, distance_m):
    """Spherical destination; scalar or broadcastable numpy arrays."""
    p, l, a = np.deg2rad(lat), np.deg2rad(lon), np.deg2rad(azimuth_deg)
    s = np.asarray(distance_m) / EARTH_RADIUS_M
    q = np.arcsin(np.sin(p)*np.cos(s)+np.cos(p)*np.sin(s)*np.cos(a))
    t = l + np.arctan2(np.sin(a)*np.sin(s)*np.cos(p), np.cos(s)-np.sin(p)*np.sin(q))
    return np.rad2deg(q), (np.rad2deg(t)+180) % 360 - 180


def radial_samples(far_m):
    # Resolve nearby ridges separately; no extra claimed DEM measurement resolution.
    return np.unique(np.r_[np.arange(.5, min(1000.,far_m), 2.),
                           np.arange(1000., min(5000.,far_m), 10.),
                           np.arange(5000., far_m, 30.), far_m])


@njit(parallel=True)
def _polar_with_abyss(dem, north, west, dlat, dlon, lat, lon, eye, az, radii, split, reff):
    fg, wall = np.full(len(az), -90.), np.full(len(az), -90.)
    drop, plunge = np.zeros(len(az)), np.zeros(len(az))
    missing = np.zeros(len(az), np.int64)
    p, l = math.radians(lat), math.radians(lon)
    for j in prange(len(az)):
        a = math.radians(az[j])
        horizon = -90.
        for r in radii:
            s = r/EARTH_RADIUS_M
            q = math.asin(math.sin(p)*math.cos(s)+math.cos(p)*math.sin(s)*math.cos(a))
            t = l+math.atan2(math.sin(a)*math.sin(s)*math.cos(p), math.cos(s)-math.sin(p)*math.sin(q))
            h = _bilinear_sample(dem, dem.shape[0], dem.shape[1], north, west, dlat, dlon,
                                 math.degrees(q), (math.degrees(t)+180)%360-180)
            if not math.isfinite(h):
                missing[j] += 1
                continue
            angle = math.degrees(math.atan2(h-eye-r*r/(2*reff), r))
            if r < split:
                fg[j] = max(fg[j],angle)
            else:
                wall[j] = max(wall[j],angle)
            # Closer samples (including <100 m) always participate in occlusion.
            # Once a positive wall is reached, no later negative sample is visible.
            if angle > horizon:
                if r >= 100. and angle < 0. and h < eye:
                    drop[j] = max(drop[j], eye-h)
                    plunge[j] = max(plunge[j], -angle)
                horizon = angle
        # Intervening abyss must share a ray with an exposed above-eye far wall.
        if wall[j] <= max(fg[j], 0.):
            drop[j] = 0.
            plunge[j] = 0.
    return fg, wall, missing, drop, plunge


def _polar(*args):
    """Backward-compatible horizon-only interface."""
    return _polar_with_abyss(*args)[:3]


def same_sector_abyss(offset_deg, visible_drop_m, visible_plunge_deg):
    """Midpoint angular envelope of visible intervening terrain, not gorge volume.

    Per-ray drop/plunge are already visibility- and wall-gated by the polar scan.
    Mean includes zero rays across the entire sector; area = width * mean.
    """
    x, d, p = (np.asarray(a, dtype=float) for a in
               (offset_deg, visible_drop_m, visible_plunge_deg))
    if len(x)<2 or x.shape!=d.shape or x.shape!=p.shape or not np.isfinite([x,d,p]).all():
        raise ValueError('Finite equally sized abyss arrays required')
    step = float(x[1]-x[0])
    if step<=0 or not np.allclose(np.diff(x),step) or (d<0).any() or (p<0).any() or (p>=90).any():
        raise ValueError('Invalid abyss cells')
    return dict(same_sector_valley_drop_m=float(d.max()),
                same_sector_downward_area_deg2=float(p.sum()*step),
                same_sector_max_plunge_deg=float(p.max()),
                same_sector_mean_plunge_deg=float(p.mean()))


def wall_metrics(offset_deg, foreground_deg, target_deg, floor_deg=0.):
    """Midpoint quadrature over equal azimuth cells. Gaps remain separate.

    Vertical intervals [max(foreground,floor), target] belong to target terrain.
    Their area in degree² differs from solid angle by cos(elevation).
    W sums exposed cells; connected width refers only to the centre component.
    Extent includes internal gaps and is reported separately; edge censoring explicit.
    """
    x, f, t = map(lambda a:np.asarray(a,dtype=float), (offset_deg,foreground_deg,target_deg))
    if len(x)<2 or x.shape!=f.shape or x.shape!=t.shape or not np.all(np.isfinite([x,f,t])):
        raise ValueError('Finite, equally sized horizon arrays required')
    step = float(x[1]-x[0])
    if step<=0 or not np.allclose(np.diff(x),step):
        raise ValueError('Azimuth cells must increase uniformly')
    lower = np.maximum(f, floor_deg)
    height = np.maximum(t-lower,0.)
    active = height>0
    edges = np.diff(np.r_[False,active,False].astype(int))
    starts, ends = np.flatnonzero(edges==1), np.flatnonzero(edges==-1)
    segments = [[float(x[a]-step/2),float(x[b-1]+step/2)] for a,b in zip(starts,ends)]
    center = int(np.argmin(abs(x)))
    connected = next((r-l for l,r in segments if l<=x[center]<=r),0.) if active[center] else 0.
    solid = np.sum(np.where(active, np.sin(np.deg2rad(t))-np.sin(np.deg2rad(lower)),0))*math.radians(step)
    return dict(visible_width_deg=float(active.sum()*step), center_connected_width_deg=float(connected),
        extent_deg=float(segments[-1][1]-segments[0][0]) if segments else 0.,
        angular_area_deg2=float(height.sum()*step), solid_angle_sr=float(solid),
        fragments=len(segments), segments_deg=segments, edge_censored=bool(active[0] or active[-1]))


def sightline_profile(dem, observer, target_lat, target_lon, target_elev_m,
                      refraction_k=DEFAULT_REFRACTION_K, step_m=15.):
    """Height curtain in effective-Earth tangent coordinates; includes exact endpoints."""
    if step_m<=0 or not math.isfinite(step_m): raise ValueError('step_m must be positive')
    d, az = geodesic_distance_and_bearing(observer.lat,observer.lon,target_lat,target_lon)
    if d<=30: raise ValueError('Target must be farther than 30 m')
    r = np.unique(np.r_[0., np.arange(step_m,d,step_m),d])
    lat, lon = destination(observer.lat,observer.lon,az,r)
    h = np.array([dem.sample_bilinear(a,b) for a,b in zip(lat,lon)])
    if not np.all(np.isfinite(h)): raise ValueError('Incomplete DEM coverage on target ray')
    eye = float(h[0]+observer.eye_height_m)
    reff = effective_earth_radius(refraction_k=refraction_k)
    apparent = h-r*r/(2*reff)
    top = target_elev_m-d*d/(2*reff)
    los = eye+(top-eye)*r/d
    gap = np.maximum(los-apparent,0.)
    # Floor is explicit, per profile: lowest apparent terrain, not a psychological scale.
    floor = float(min(apparent.min(),eye,top))
    denominator = float(trapezoid(los-floor,r))
    void = float(trapezoid(gap,r)/denominator) if denominator>0 else 0.
    angles = np.rad2deg(np.arctan2(apparent[1:]-eye,r[1:]))
    prefix = np.maximum.accumulate(angles)
    hidden = angles < np.r_[-90.,prefix[:-1]]
    hidden_fraction = float(trapezoid(np.r_[0.,hidden.astype(float)]*gap,r)/max(trapezoid(gap,r),1e-15))
    return dict(distance_m=r.tolist(), terrain_m=h.tolist(), apparent_terrain_m=apparent.tolist(),
        sightline_m=los.tolist(), void_fraction=void, void_floor_m=floor,
        void_area_m2=float(trapezoid(gap,r)), normalization_area_m2=denominator,
        hidden_share_of_void=hidden_fraction, observer_eye_m=eye, azimuth_deg=az,
        target_distance_m=d, target_elev_m=float(target_elev_m), refraction_k=refraction_k)


def compute_metrics(dem: DEMGrid, observer: Viewpoint, peak: Peak | None = None,
                    sector: TargetSector | None = None, *, refraction_k=.13,
                    profile_step_m=15.) -> dict:
    """Compute orthogonal dimensions. Pass peak and/or explicit target sector.

    Peak location is the local GLO-30 maximum; search_radius_m=0 preserves an
    exact supplied surface sample. Nominal elevation is reference only.
    H is DEM summit minus observer eye; H*sin(theta) uses that same physical target.
    Foreground clearance is not full summit visibility. LOS interior margin excludes
    the last 30 m (surface attachment); its finite sampling is recorded, not a proof.
    """
    if not math.isfinite(refraction_k) or not 0<=refraction_k<1: raise ValueError('Invalid refraction')
    if not math.isfinite(observer.eye_height_m) or observer.eye_height_m<=0: raise ValueError('Invalid eye height')
    ground = dem.sample_bilinear(observer.lat,observer.lon)
    if not math.isfinite(ground): raise ValueError('Observer outside DEM')
    eye = ground+observer.eye_height_m
    result = dict(observer=asdict(observer), observer_ground_m=ground, observer_eye_m=eye,
                  earth_radius_m=EARTH_RADIUS_M, refraction_k=refraction_k)
    if peak is not None:
        if peak.search_radius_m==0:
            lat,lon,h=peak.lat,peak.lon,dem.sample_bilinear(peak.lat,peak.lon)
            if not math.isfinite(h):raise ValueError('Target outside DEM')
        else:
            lat,lon,h = dem.find_local_peak(peak.lat,peak.lon,peak.search_radius_m)
        d,az = geodesic_distance_and_bearing(observer.lat,observer.lon,lat,lon)
        if d<=30: raise ValueError('Observer coincides with target')
        theta = math.degrees(math.atan2(h-eye-d*d/(2*effective_earth_radius(refraction_k=refraction_k)),d))
        profile = sightline_profile(dem,observer,lat,lon,h,refraction_k,profile_step_m)
        r=np.array(profile['distance_m']); z=np.array(profile['apparent_terrain_m'])
        interior=(r>0)&(r<d-30)
        margin=float(np.min(np.array(profile['sightline_m'])[interior]-z[interior]))
        if sector is None: sector=TargetSector(az,50.,.65*d,1.25*d)
        result.update(peak=asdict(peak), target={'lat':lat,'lon':lon,'dem_elev_m':h,'nominal_elev_m':peak.nominal_elev_m},
            distance_m=d, azimuth_deg=az, relief_m=h-eye, summit_angle_deg=theta,
            angle_reduced_height_m=(h-eye)*math.sin(math.radians(theta)),
            nominal_relief_reference_m=peak.nominal_elev_m-eye,
            interior_los_margin_m=margin, summit_interior_clear=margin>=0,
            los_terminal_exclusion_m=30., profile=profile)
    elif sector is None: raise ValueError('A peak or target sector is required')
    # Midpoint cells cover exactly the requested sector, no azimuth seam duplication.
    n=int(math.ceil(2*sector.half_span_deg/sector.az_step_deg))
    delta=2*sector.half_span_deg/n
    offset=-sector.half_span_deg+(np.arange(n)+.5)*delta
    radii=np.unique(np.r_[radial_samples(sector.far_m),sector.near_m,sector.near_m-.01])
    fg,wall,missing,drop,plunge=_polar_with_abyss(dem.elev,dem.lat_north,dem.lon_west,dem.dlat,dem.dlon,
        observer.lat,observer.lon,eye,sector.azimuth_deg+offset,radii,sector.near_m,
        effective_earth_radius(refraction_k=refraction_k))
    if missing.any(): raise ValueError(f'Incomplete DEM sector coverage: {int(missing.sum())} missing samples')
    result.update(**same_sector_abyss(offset,drop,plunge))
    result.update(sector=asdict(sector),wall=wall_metrics(offset,fg,wall,sector.floor_deg),
        skyline={'offset_deg':offset.tolist(),'foreground_deg':fg.tolist(),'target_deg':wall.tolist(),'visible_drop_m':drop.tolist(),'visible_plunge_deg':plunge.tolist()},
        sampling={'radial_schedule_m':[[.5,1000,2],[1000,5000,10],[5000,sector.far_m,30]],
                  'actual_az_step_deg':delta,'profile_step_m':profile_step_m})
    if peak is not None:
        # Exactly the summit bearing, not its neighbouring panorama cell.
        _,fg0,_=_polar(dem.elev,dem.lat_north,dem.lon_west,dem.dlat,dem.dlon,observer.lat,observer.lon,eye,
            np.array([az]),radii[radii<sector.near_m],0.,effective_earth_radius(refraction_k=refraction_k))
        result['foreground_max_angle_deg']=float(fg0[0])
        result['foreground_clearance_deg']=theta-float(fg0[0])
    return result
