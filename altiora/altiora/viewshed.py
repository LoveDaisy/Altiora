"""Unified spherical-earth + atmospheric-refraction viewshed and relief envelope engine."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numba import njit, prange
from scipy.ndimage import grey_dilation

from altiora.dem import DEMGrid
from altiora.peaks import Peak, Viewpoint

EARTH_RADIUS_M = 6_371_000.0
DEFAULT_REFRACTION_K = 0.13


def effective_earth_radius(
    earth_radius_m: float = EARTH_RADIUS_M, refraction_k: float = DEFAULT_REFRACTION_K
) -> float:
    return earth_radius_m / (1.0 - refraction_k)


def geodesic_distance_and_bearing(
    lat1_deg: float, lon1_deg: float, lat2_deg: float, lon2_deg: float
) -> tuple[float, float]:
    """Spherical great-circle distance (m) and initial forward azimuth (deg, 0=N, 90=E)."""
    phi1 = math.radians(lat1_deg)
    phi2 = math.radians(lat2_deg)
    dphi = phi2 - phi1
    dlam = math.radians(lon2_deg - lon1_deg)
    a = (
        math.sin(dphi * 0.5) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlam * 0.5) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(1.0 - a, 0.0)))
    dist_m = EARTH_RADIUS_M * c
    y = math.sin(dlam) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlam)
    az = (math.degrees(math.atan2(y, x)) + 360.0) % 360.0
    return dist_m, az


@njit(inline="always")
def _bilinear_sample(
    elev: np.ndarray,
    nrows: int,
    ncols: int,
    lat_north: float,
    lon_west: float,
    dlat: float,
    dlon: float,
    lat: float,
    lon: float,
) -> float:
    r = (lat_north - lat) / dlat
    c = (lon - lon_west) / dlon
    if r < 0.0 or c < 0.0 or r >= nrows - 1 or c >= ncols - 1:
        return np.nan
    r0 = int(r)
    c0 = int(c)
    fr = r - r0
    fc = c - c0
    v00 = elev[r0, c0]
    v01 = elev[r0, c0 + 1]
    v10 = elev[r0 + 1, c0]
    v11 = elev[r0 + 1, c0 + 1]
    return (
        v00 * (1.0 - fr) * (1.0 - fc)
        + v01 * (1.0 - fr) * fc
        + v10 * fr * (1.0 - fc)
        + v11 * fr * fc
    )


@njit(inline="always")
def _sample_hillshade(
    elev: np.ndarray,
    nrows: int,
    ncols: int,
    lat_north: float,
    lon_west: float,
    dlat: float,
    dlon: float,
    lat: float,
    lon: float,
    sun_x: float,
    sun_y: float,
    sun_z: float,
) -> float:
    """Compute local terrain surface normal lighting at (lat, lon) in [0, 1]."""
    r = (lat_north - lat) / dlat
    c = (lon - lon_west) / dlon
    ri = int(r + 0.5)
    ci = int(c + 0.5)
    if ri <= 0 or ci <= 0 or ri >= nrows - 1 or ci >= ncols - 1:
        return 0.65

    dx_m = dlon * 111320.0 * math.cos(math.radians(lat))
    dy_m = dlat * 111320.0
    dz_dx = (elev[ri, ci + 1] - elev[ri, ci - 1]) / (2.0 * dx_m)
    dz_dy = (elev[ri - 1, ci] - elev[ri + 1, ci]) / (2.0 * dy_m)  # north is +y

    # Normal vector n = (-dz_dx, -dz_dy, 1) normalized
    nx = -dz_dx
    ny = -dz_dy
    nz = 1.0
    inv_len = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
    nx *= inv_len
    ny *= inv_len
    nz *= inv_len

    ndotl = nx * sun_x + ny * sun_y + nz * sun_z
    if ndotl < 0.0:
        ndotl = 0.0
    # Soft ambient + directional mix for crisp yet gentle relief shading
    return 0.32 + 0.68 * ndotl


@njit(parallel=True)
def _trace_summit_360_kernel(
    elev: np.ndarray,
    lat_north: float,
    lon_west: float,
    dlat: float,
    dlon: float,
    lat0_deg: float,
    lon0_deg: float,
    h0_m: float,
    az_deg: np.ndarray,
    el_deg: np.ndarray,
    r_steps: np.ndarray,
    r_eff: float,
    sun_x: float,
    sun_y: float,
    sun_z: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Polar raycasting from summit across 360 deg azimuths.

    Returns arrays of shape (n_el, n_az):
        hit_elev:  elevation (m) of first-hit terrain (NaN for sky)
        hit_dist:  horizontal geodesic distance (m) of first-hit terrain (NaN for sky)
        hit_shade: local terrain hillshade in [0, 1] (NaN for sky)
    """
    nrows, ncols = elev.shape
    n_az = az_deg.shape[0]
    n_el = el_deg.shape[0]
    n_r = r_steps.shape[0]

    hit_elev = np.full((n_el, n_az), np.nan, dtype=np.float32)
    hit_dist = np.full((n_el, n_az), np.nan, dtype=np.float32)
    hit_shade = np.full((n_el, n_az), np.nan, dtype=np.float32)

    el_min = el_deg[0]
    el_step = el_deg[1] - el_deg[0]

    phi0 = math.radians(lat0_deg)
    lam0 = math.radians(lon0_deg)
    sin_phi0 = math.sin(phi0)
    cos_phi0 = math.cos(phi0)
    inv_2reff = 0.5 / r_eff
    rad_to_deg = 180.0 / math.pi

    for j in prange(n_az):
        az_rad = math.radians(az_deg[j])
        sin_az = math.sin(az_rad)
        cos_az = math.cos(az_rad)

        max_el = -90.0
        prev_r = r_steps[0]
        prev_h = np.nan
        prev_el = -90.0
        prev_lat = lat0_deg
        prev_lon = lon0_deg
        first_valid = True

        for k in range(n_r):
            r = r_steps[k]
            ang = r / EARTH_RADIUS_M
            sin_ang = math.sin(ang)
            cos_ang = math.cos(ang)
            sin_phi = sin_phi0 * cos_ang + cos_phi0 * sin_ang * cos_az
            phi = math.asin(sin_phi)
            lam = lam0 + math.atan2(
                sin_az * sin_ang * cos_phi0,
                cos_ang - sin_phi0 * sin_phi,
            )
            lat = phi * rad_to_deg
            lon = lam * rad_to_deg

            h = _bilinear_sample(elev, nrows, ncols, lat_north, lon_west, dlat, dlon, lat, lon)
            if np.isnan(h):
                continue

            dh_app = h - h0_m - r * r * inv_2reff
            el = math.atan2(dh_app, r) * rad_to_deg

            if first_valid:
                # Fill from bottom of grid up to first ring elevation (near slope face)
                idx_hi = int(math.floor((el - el_min) / el_step))
                if idx_hi >= n_el:
                    idx_hi = n_el - 1
                if idx_hi >= 0:
                    sh = _sample_hillshade(
                        elev, nrows, ncols, lat_north, lon_west, dlat, dlon,
                        lat, lon, sun_x, sun_y, sun_z,
                    )
                    for i in range(0, idx_hi + 1):
                        hit_elev[i, j] = h
                        hit_dist[i, j] = r
                        hit_shade[i, j] = sh
                max_el = el
                prev_r = r
                prev_h = h
                prev_el = el
                prev_lat = lat
                prev_lon = lon
                first_valid = False
                continue

            if el > max_el:
                # Visible terrain rises above previous horizon: fill el grid cells in (max_el, el]
                idx_lo = int(math.floor((max_el - el_min) / el_step)) + 1
                idx_hi = int(math.floor((el - el_min) / el_step))
                if idx_lo < 0:
                    idx_lo = 0
                if idx_hi >= n_el:
                    idx_hi = n_el - 1

                if idx_lo <= idx_hi:
                    denom = el - prev_el
                    for i in range(idx_lo, idx_hi + 1):
                        target_el = el_deg[i]
                        if denom > 1e-6 and target_el >= prev_el:
                            t = (target_el - prev_el) / denom
                            if t < 0.0:
                                t = 0.0
                            elif t > 1.0:
                                t = 1.0
                            ih = prev_h + t * (h - prev_h)
                            ir = prev_r + t * (r - prev_r)
                            ilat = prev_lat + t * (lat - prev_lat)
                            ilon = prev_lon + t * (lon - prev_lon)
                        else:
                            ih = h
                            ir = r
                            ilat = lat
                            ilon = lon
                        hit_elev[i, j] = ih
                        hit_dist[i, j] = ir
                        hit_shade[i, j] = _sample_hillshade(
                            elev, nrows, ncols, lat_north, lon_west, dlat, dlon,
                            ilat, ilon, sun_x, sun_y, sun_z,
                        )
                max_el = el

            prev_r = r
            prev_h = h
            prev_el = el
            prev_lat = lat
            prev_lon = lon

    return hit_elev, hit_dist, hit_shade


@dataclass
class SummitViewshedResult:
    peak: Peak
    summit_lat: float
    summit_lon: float
    dsm_summit_m: float
    used_summit_m: float
    r_min_m: float
    r_max_m: float
    refraction_k: float
    az_deg: np.ndarray        # (n_az,)
    el_deg: np.ndarray        # (n_el,)
    hit_elev_m: np.ndarray    # (n_el, n_az)
    hit_dist_m: np.ndarray    # (n_el, n_az)
    hit_shade: np.ndarray     # (n_el, n_az)
    r_bins_km: np.ndarray     # (n_bins,)
    max_relief_m: np.ndarray  # (n_bins,) lower envelope of h_used - h_visible
    min_elev_m: np.ndarray    # (n_bins,)


def build_distance_steps(r_min_m: float = 500.0, r_max_m: float = 80_000.0) -> np.ndarray:
    """Adaptive radial step spacing (~25 m near summit, ~35 m mid, ~50 m far)."""
    parts = []
    cur = r_min_m
    segments = [
        (min(r_max_m, 10_000.0), 25.0),
        (min(r_max_m, 30_000.0), 35.0),
        (r_max_m, 50.0),
    ]
    for end_r, step in segments:
        if cur < end_r:
            arr = np.arange(cur, end_r, step, dtype=np.float64)
            parts.append(arr)
            cur = end_r
    parts.append(np.array([r_max_m], dtype=np.float64))
    return np.concatenate(parts)


def build_envelope_bin_edges_km(r_max_km: float = 80.0) -> np.ndarray:
    """Smooth, publication-clean radial bin edges (km)."""
    edges = np.concatenate([
        np.arange(0.5, 5.0, 0.25),
        np.arange(5.0, 20.0, 0.5),
        np.arange(20.0, r_max_km + 0.01, 1.0),
    ])
    return edges[edges <= r_max_km + 1e-6]


def compute_summit_viewshed(
    dem: DEMGrid,
    peak: Peak,
    r_min_m: float = 500.0,
    r_max_m: float = 80_000.0,
    az_step_deg: float = 0.15,
    el_min_deg: float = -40.0,
    el_max_deg: float = 5.0,
    el_step_deg: float = 0.1,
    use_nominal_summit: bool = True,
    refraction_k: float = DEFAULT_REFRACTION_K,
    sun_azimuth_deg: float = 315.0,
    sun_elevation_deg: float = 35.0,
    search_radius_m: float = 600.0,
) -> SummitViewshedResult:
    """Run 360-deg polar viewshed from a peak and extract relief lower envelope."""
    summit_lat, summit_lon, dsm_summit_m = dem.find_local_peak(
        peak.lat, peak.lon, search_radius_m=search_radius_m
    )
    used_summit_m = peak.nominal_elev_m if use_nominal_summit else dsm_summit_m

    az_deg = np.arange(0.0, 360.0, az_step_deg, dtype=np.float64)
    el_deg = np.arange(el_min_deg, el_max_deg + 1e-9, el_step_deg, dtype=np.float64)
    r_steps = build_distance_steps(r_min_m=r_min_m, r_max_m=r_max_m)

    sun_az_rad = math.radians(sun_azimuth_deg)
    sun_el_rad = math.radians(sun_elevation_deg)
    sun_x = math.cos(sun_el_rad) * math.sin(sun_az_rad)
    sun_y = math.cos(sun_el_rad) * math.cos(sun_az_rad)
    sun_z = math.sin(sun_el_rad)

    r_eff = effective_earth_radius(refraction_k=refraction_k)

    hit_elev, hit_dist, hit_shade = _trace_summit_360_kernel(
        dem.elev,
        dem.lat_north,
        dem.lon_west,
        dem.dlat,
        dem.dlon,
        summit_lat,
        summit_lon,
        used_summit_m,
        az_deg,
        el_deg,
        r_steps,
        r_eff,
        sun_x,
        sun_y,
        sun_z,
    )

    # Filter isolated 1-pixel azimuthal/elevation spikes using a small morphological dilation
    # (mirrors the clean outlier suppression in the original MATLAB workflow)
    valid_mask = np.isfinite(hit_elev) & np.isfinite(hit_dist) & (hit_dist >= r_min_m)
    filled = np.where(valid_mask, hit_elev, 99999.0).astype(np.float32)
    # 1x3 horizontal (azimuthal) grey dilation suppresses isolated single-ray pits
    # Only replace pixels that remain valid
    elev_clean = grey_dilation(filled, size=(1, 3))
    elev_clean = np.where(valid_mask & (elev_clean < 90000.0), elev_clean, hit_elev)

    edges_km = build_envelope_bin_edges_km(r_max_m / 1000.0)
    r_bins_km = 0.5 * (edges_km[:-1] + edges_km[1:])
    n_bins = len(r_bins_km)

    dist_km = hit_dist[valid_mask] / 1000.0
    elev_v = elev_clean[valid_mask]
    bin_idx = np.searchsorted(edges_km, dist_km, side="right") - 1

    min_elev_m = np.full(n_bins, np.nan, dtype=np.float64)
    in_range = (bin_idx >= 0) & (bin_idx < n_bins)
    if np.any(in_range):
        # Compute minimum visible elevation per radial bin
        np.minimum.at(
            min_elev_m,
            bin_idx[in_range],
            np.where(np.isfinite(elev_v[in_range]), elev_v[in_range], np.inf),
        )
        # Note: minimum.at with NaN needs finite initialization
        tmp = np.full(n_bins, np.inf, dtype=np.float64)
        np.minimum.at(tmp, bin_idx[in_range], elev_v[in_range])
        min_elev_m = np.where(np.isfinite(tmp), tmp, np.nan)

    max_relief_m = used_summit_m - min_elev_m

    return SummitViewshedResult(
        peak=peak,
        summit_lat=summit_lat,
        summit_lon=summit_lon,
        dsm_summit_m=dsm_summit_m,
        used_summit_m=used_summit_m,
        r_min_m=r_min_m,
        r_max_m=r_max_m,
        refraction_k=refraction_k,
        az_deg=az_deg,
        el_deg=el_deg,
        hit_elev_m=hit_elev,
        hit_dist_m=hit_dist,
        hit_shade=hit_shade,
        r_bins_km=r_bins_km,
        max_relief_m=max_relief_m,
        min_elev_m=min_elev_m,
    )


def sample_scatter_points(
    res: SummitViewshedResult,
    r_max_km: float = 50.0,
    max_points: int = 45_000,
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray]:
    """Subsample visible (distance_km, relief_m) points weighted gently by distance for density display."""
    mask = (
        np.isfinite(res.hit_elev_m)
        & np.isfinite(res.hit_dist_m)
        & (res.hit_dist_m >= res.r_min_m)
        & (res.hit_dist_m <= r_max_km * 1000.0)
    )
    d_km = res.hit_dist_m[mask].astype(np.float64) / 1000.0
    relief_m = res.used_summit_m - res.hit_elev_m[mask].astype(np.float64)
    if len(d_km) <= max_points:
        return d_km, relief_m

    rng = np.random.default_rng(seed)
    # Slight radial weighting so far visible valleys aren't drowned out by near-slope pixels
    weights = 0.25 + (d_km / r_max_km)
    weights /= weights.sum()
    idx = rng.choice(len(d_km), size=max_points, replace=False, p=weights)
    return d_km[idx], relief_m[idx]


@dataclass(frozen=True)
class ViewpointAssessment:
    viewpoint: Viewpoint
    peak: Peak
    obs_ground_m: float
    obs_eye_m: float
    summit_lat: float
    summit_lon: float
    dsm_summit_m: float
    used_summit_m: float
    distance_km: float
    azimuth_deg: float
    relief_m: float
    summit_elev_angle_deg: float
    foreground_max_angle_deg: float
    angular_clearance_deg: float
    visible: bool


def assess_viewpoint(
    dem: DEMGrid,
    viewpoint: Viewpoint,
    peak: Peak,
    use_nominal_summit: bool = True,
    refraction_k: float = DEFAULT_REFRACTION_K,
    step_m: float = 15.0,
    near_peak_exclude_m: float = 500.0,
) -> ViewpointAssessment:
    """Evaluate distance, relief, elevation angle, and visibility from viewpoint to peak."""
    summit_lat, summit_lon, dsm_summit_m = dem.find_local_peak(
        peak.lat, peak.lon, search_radius_m=peak.search_radius_m
    )
    used_summit_m = peak.nominal_elev_m if use_nominal_summit else dsm_summit_m

    obs_ground_m = dem.sample_bilinear(viewpoint.lat, viewpoint.lon)
    obs_eye_m = obs_ground_m + viewpoint.eye_height_m

    dist_m, az_deg = geodesic_distance_and_bearing(
        viewpoint.lat, viewpoint.lon, summit_lat, summit_lon
    )
    r_eff = effective_earth_radius(refraction_k=refraction_k)

    dh_app_target = used_summit_m - obs_eye_m - (dist_m * dist_m) / (2.0 * r_eff)
    summit_angle_deg = math.degrees(math.atan2(dh_app_target, dist_m))

    # Trace line of sight from observer to target
    phi0 = math.radians(viewpoint.lat)
    lam0 = math.radians(viewpoint.lon)
    sin_phi0 = math.sin(phi0)
    cos_phi0 = math.cos(phi0)
    az_rad = math.radians(az_deg)
    sin_az = math.sin(az_rad)
    cos_az = math.cos(az_rad)

    max_fg_angle = -90.0
    r_limit = max(step_m, dist_m - near_peak_exclude_m)
    n_steps = int(r_limit / step_m)
    for k in range(1, n_steps + 1):
        r = k * step_m
        ang = r / EARTH_RADIUS_M
        sin_ang = math.sin(ang)
        cos_ang = math.cos(ang)
        sin_phi = sin_phi0 * cos_ang + cos_phi0 * sin_ang * cos_az
        phi = math.asin(sin_phi)
        lam = lam0 + math.atan2(
            sin_az * sin_ang * cos_phi0,
            cos_ang - sin_phi0 * sin_phi,
        )
        h = dem.sample_bilinear(math.degrees(phi), math.degrees(lam))
        if math.isnan(h):
            continue
        dh_app = h - obs_eye_m - (r * r) / (2.0 * r_eff)
        el = math.degrees(math.atan2(dh_app, r))
        if el > max_fg_angle:
            max_fg_angle = el

    clearance = summit_angle_deg - max_fg_angle
    return ViewpointAssessment(
        viewpoint=viewpoint,
        peak=peak,
        obs_ground_m=obs_ground_m,
        obs_eye_m=obs_eye_m,
        summit_lat=summit_lat,
        summit_lon=summit_lon,
        dsm_summit_m=dsm_summit_m,
        used_summit_m=used_summit_m,
        distance_km=dist_m / 1000.0,
        azimuth_deg=az_deg,
        relief_m=used_summit_m - obs_ground_m,
        summit_elev_angle_deg=summit_angle_deg,
        foreground_max_angle_deg=max_fg_angle,
        angular_clearance_deg=clearance,
        visible=clearance > 0.0,
    )
