"""Pure-Python (NumPy + Numba) pinhole-camera 3D alpine terrain renderer.

Supports two satellite-textured modes:
- "faithful" (Version A): 100% native Copernicus GLO-30 (30 m) geometry + 10 m cloudless
  Sentinel-2 satellite imagery (direct Mercator sampling, zero reprojection blur) + gentle
  relief lighting, soft cast shadows, and altitude-attenuated aerial perspective.
- "enhanced" (Version B): Upsamples the near-to-mid camera frustum to a ~10 m working grid
  (matching 10 m Sentinel-2 imagery), runs genuine Numba particle hydraulic droplet erosion
  + slope-modulated ridge/gully carving (strictly carve-dominant with <= +1.5 m upward cap
  and smooth distance fade to 0 m before far skylines/peaks), computes normals & cast shadows
  directly on the carved 10 m geometry, and layers 10 m satellite photometric micro-normals
  + multi-scale valley ambient occlusion (AO).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numba import njit, prange
from PIL import Image
from scipy.ndimage import gaussian_filter, zoom

from altiora.dem import DEMGrid
from altiora.imagery import ImageryMosaic
from altiora.viewshed import DEFAULT_REFRACTION_K, effective_earth_radius


@dataclass(frozen=True)
class CameraSpec:
    lat: float
    lon: float
    eye_height_m: float = 2.0
    azimuth_deg: float = 0.0
    pitch_deg: float = 6.0
    hfov_deg: float = 46.0
    width: int = 1600
    height: int = 900
    max_dist_m: float = 75_000.0
    refraction_k: float = DEFAULT_REFRACTION_K
    # Horizontal camera radius; rendering only, never applied to scientific metrics.
    near_clip_m: float = 0.0

    def __post_init__(self):
        if not math.isfinite(self.near_clip_m) or not 0 <= self.near_clip_m < self.max_dist_m:
            raise ValueError("near_clip_m must be finite, nonnegative and below max_dist_m")


@dataclass(frozen=True)
class AtmosphereStyle:
    sun_azimuth_deg: float = 218.0
    sun_elevation_deg: float = 22.0
    haze_density: float = 1.0 / 112_000.0
    haze_scale_height_m: float = 3600.0
    # Version B (10 m hydraulic erosion + carving) controls
    erosion_fade_start_m: float = 12_000.0
    erosion_fade_end_m: float = 22_000.0
    erosion_droplets: int = 600_000
    max_carve_depth_m: float = 34.0
    micro_normal_strength: float = 1.05
    ao_strength: float = 1.15


@dataclass(frozen=True)
class ErosionDiagnostics:
    grid_shape: tuple[int, int]
    pixel_size_m: float
    droplets: int
    min_delta_m: float
    max_delta_m: float
    p05_delta_m: float
    elapsed_s: float


@njit(inline="always")
def _hash2(ix: int, iy: int) -> float:
    n = ix * 374761393 + iy * 668265263
    n = (n ^ (n >> 13)) * 1274126177
    n = n ^ (n >> 16)
    return (n & 0xFFFF) / 65535.0


@njit(inline="always")
def _value_noise(x: float, y: float) -> float:
    ix = int(math.floor(x))
    iy = int(math.floor(y))
    fx = x - ix
    fy = y - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a = _hash2(ix, iy)
    b = _hash2(ix + 1, iy)
    c = _hash2(ix, iy + 1)
    d = _hash2(ix + 1, iy + 1)
    return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy


@njit(inline="always")
def _ridged_3oct(x: float, y: float) -> float:
    """Three-octave ridged multifractal in [0, 1] for crisp rocky spurs & micro-gullies."""
    n1 = 1.0 - abs(2.0 * _value_noise(x, y) - 1.0)
    n1 = n1 * n1
    n2 = 1.0 - abs(2.0 * _value_noise(x * 2.19 + 11.7, y * 2.19 - 5.3) - 1.0)
    n2 = n2 * n2
    n3 = 1.0 - abs(2.0 * _value_noise(x * 4.63 - 7.1, y * 4.63 + 19.4) - 1.0)
    n3 = n3 * n3
    return 0.56 * n1 + 0.29 * n2 + 0.15 * n3


@njit(inline="always")
def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    if edge1 <= edge0:
        return 1.0 if x >= edge1 else 0.0
    t = (x - edge0) / (edge1 - edge0)
    if t < 0.0:
        return 0.0
    if t > 1.0:
        return 1.0
    return t * t * (3.0 - 2.0 * t)


@njit(parallel=True)
def _pre_carve_ridges_kernel(
    elev: np.ndarray,
    slope_deg: np.ndarray,
    weight_map: np.ndarray,
    pixel_m: float,
    carve_scale_m: float,
) -> np.ndarray:
    """Seed fine-scale rocky clefts & spurs (strictly downward carving <= 0) on the 10 m grid.

    Provides natural micro-catchments for hydraulic droplet erosion and immediately breaks
    30 m rounded pillow silhouettes into faceted alpine flanks without raising any ridge.
    """
    nrows, ncols = elev.shape
    out = elev.copy()
    for r in prange(nrows):
        wy = r * pixel_m
        for c in range(ncols):
            w = weight_map[r, c]
            if w <= 1e-4:
                continue
            slp = slope_deg[r, c]
            if slp < 10.0:
                continue
            slp_w = _smoothstep(10.0, 32.0, slp)
            wx = c * pixel_m
            # Domain-warped ridged multifractal (~160 m, ~72 m, ~34 m scales)
            warp_x = (_value_noise(wx * 0.0032, wy * 0.0032) - 0.5) * 65.0
            warp_y = (_value_noise(wx * 0.0032 + 31.4, wy * 0.0032 - 17.2) - 0.5) * 65.0
            ridge = _ridged_3oct((wx + warp_x) * 0.0058, (wy + warp_y) * 0.0058)
            # Invert ridged signal into V-shaped downward clefts: 0 on ridge crests, -1 in gullies
            cleft = -(1.0 - ridge)
            # Secondary sharper high-frequency rock-facet chatter (~38 m)
            fine_r = _ridged_3oct(wx * 0.0175 + 5.2, wy * 0.0175 - 9.8)
            cleft_fine = -(1.0 - fine_r)
            dh = (0.72 * cleft + 0.28 * cleft_fine) * carve_scale_m * slp_w * w
            out[r, c] = elev[r, c] + dh
    return out


@njit
def _hydraulic_droplet_erosion_kernel(
    elev: np.ndarray,
    weight_map: np.ndarray,
    pixel_m: float,
    n_droplets: int,
    seed: int = 2026,
) -> np.ndarray:
    """Particle hydraulic erosion carving coherent dendritic gullies on a ~10 m terrain grid.

    Carve-dominant: droplets accelerate down steepest local gradients, carving branching V-gullies
    with minimal deposition so ridges sharpen without inventing false upward blockers.
    """
    nrows, ncols = elev.shape
    h = elev.copy()

    # Precompute 3x3 / 5x5 radial erosion brush (radius = 2 pixels -> ~20 m soft gully cross-section)
    br_r = 2
    br_size = (2 * br_r + 1) * (2 * br_r + 1)
    br_dr = np.empty(br_size, dtype=np.int32)
    br_dc = np.empty(br_size, dtype=np.int32)
    br_w = np.empty(br_size, dtype=np.float32)
    w_sum = 0.0
    idx = 0
    for dr in range(-br_r, br_r + 1):
        for dc in range(-br_r, br_r + 1):
            d = math.sqrt(float(dr * dr + dc * dc))
            wt = max(0.0, 1.0 - d / (br_r + 0.35))
            br_dr[idx] = dr
            br_dc[idx] = dc
            br_w[idx] = wt
            w_sum += wt
            idx += 1
    for i in range(br_size):
        br_w[i] /= w_sum

    # Simple fast LCG PRNG inside Numba (deterministic, zero Python overhead)
    rng = np.uint64(seed * 6364136223846793005 + 1442695040888963407)

    inertia = 0.14
    sed_capacity_factor = 7.5
    min_sed_capacity = 0.04
    erode_speed = 0.42
    deposit_speed = 0.06   # strongly suppress deposition to avoid upward bumps
    evaporate_speed = 0.025
    gravity = 9.8
    max_steps = 48

    margin = 4
    span_r = float(nrows - 2 * margin - 1)
    span_c = float(ncols - 2 * margin - 1)
    if span_r <= 2.0 or span_c <= 2.0:
        return h

    for _ in range(n_droplets):
        rng = rng * np.uint64(6364136223846793005) + np.uint64(1442695040888963407)
        u1 = float((rng >> np.uint64(32)) & np.uint64(0xFFFFFFFF)) / 4294967296.0
        rng = rng * np.uint64(6364136223846793005) + np.uint64(1442695040888963407)
        u2 = float((rng >> np.uint64(32)) & np.uint64(0xFFFFFFFF)) / 4294967296.0

        pos_r = margin + u1 * span_r
        pos_c = margin + u2 * span_c

        # Skip regions outside erosion weight mask
        w0 = weight_map[int(pos_r), int(pos_c)]
        if w0 <= 0.02:
            continue

        dir_r = 0.0
        dir_c = 0.0
        speed = 1.5
        water = 1.0
        sediment = 0.0

        for _step in range(max_steps):
            r0 = int(pos_r)
            c0 = int(pos_c)
            if r0 < 3 or c0 < 3 or r0 >= nrows - 4 or c0 >= ncols - 4:
                break

            w_local = weight_map[r0, c0]
            if w_local <= 0.01:
                break

            fr = pos_r - r0
            fc = pos_c - c0

            h00 = h[r0, c0]
            h01 = h[r0, c0 + 1]
            h10 = h[r0 + 1, c0]
            h11 = h[r0 + 1, c0 + 1]

            # Bilinear height and gradient (in meters per pixel)
            h_old = (
                h00 * (1.0 - fr) * (1.0 - fc)
                + h01 * (1.0 - fr) * fc
                + h10 * fr * (1.0 - fc)
                + h11 * fr * fc
            )
            grad_c = (h01 - h00) * (1.0 - fr) + (h11 - h10) * fr
            grad_r = (h10 - h00) * (1.0 - fc) + (h11 - h01) * fc

            dir_r = dir_r * inertia - grad_r * (1.0 - inertia)
            dir_c = dir_c * inertia - grad_c * (1.0 - inertia)
            dlen = math.sqrt(dir_r * dir_r + dir_c * dir_c)
            if dlen < 1e-5:
                break
            dir_r /= dlen
            dir_c /= dlen

            new_r = pos_r + dir_r
            new_c = pos_c + dir_c
            nr0 = int(new_r)
            nc0 = int(new_c)
            if nr0 < 3 or nc0 < 3 or nr0 >= nrows - 4 or nc0 >= ncols - 4:
                break

            nfr = new_r - nr0
            nfc = new_c - nc0
            h_new = (
                h[nr0, nc0] * (1.0 - nfr) * (1.0 - nfc)
                + h[nr0, nc0 + 1] * (1.0 - nfr) * nfc
                + h[nr0 + 1, nc0] * nfr * (1.0 - nfc)
                + h[nr0 + 1, nc0 + 1] * nfr * nfc
            )
            dh = h_new - h_old

            # Slope normalized by pixel size
            slope = -dh / pixel_m
            cap = max(slope * speed * water * sed_capacity_factor, min_sed_capacity)

            if sediment > cap or dh > 0.0:
                amt = (sediment - cap) * deposit_speed if dh <= 0.0 else min(dh * 0.4, sediment)
                amt *= 0.35 * w_local
                sediment -= amt
                h[r0, c0] += amt * (1.0 - fr) * (1.0 - fc)
                h[r0, c0 + 1] += amt * (1.0 - fr) * fc
                h[r0 + 1, c0] += amt * fr * (1.0 - fc)
                h[r0 + 1, c0 + 1] += amt * fr * fc
            else:
                erode_amt = min((cap - sediment) * erode_speed, -dh * 0.85)
                # Cap per-step carve to keep gullies smooth and geological
                if erode_amt > 1.8:
                    erode_amt = 1.8
                erode_amt *= w_local
                sediment += erode_amt
                for bi in range(br_size):
                    h[r0 + br_dr[bi], c0 + br_dc[bi]] -= erode_amt * br_w[bi]

            speed_sq = speed * speed - dh * gravity * 0.15
            speed = math.sqrt(speed_sq) if speed_sq > 0.25 else 0.5
            if speed > 14.0:
                speed = 14.0
            water *= (1.0 - evaporate_speed)
            pos_r = new_r
            pos_c = new_c

    return h


@njit(inline="always")
def _sample_grid_ll(
    grid: np.ndarray,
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
        return -1e9
    r0 = int(r)
    c0 = int(c)
    fr = r - r0
    fc = c - c0
    v00 = grid[r0, c0]
    v01 = grid[r0, c0 + 1]
    v10 = grid[r0 + 1, c0]
    v11 = grid[r0 + 1, c0 + 1]
    return (
        v00 * (1.0 - fr) * (1.0 - fc)
        + v01 * (1.0 - fr) * fc
        + v10 * fr * (1.0 - fc)
        + v11 * fr * fc
    )


@njit(inline="always")
def _sample_elev_dual(
    base_elev: np.ndarray,
    b_nr: int,
    b_nc: int,
    b_lat_n: float,
    b_lon_w: float,
    b_dlat: float,
    b_dlon: float,
    has_fine: bool,
    fine_elev: np.ndarray,
    f_nr: int,
    f_nc: int,
    f_lat_n: float,
    f_lon_w: float,
    f_dlat: float,
    f_dlon: float,
    lat: float,
    lon: float,
) -> float:
    """Add the fine displacement to native bilinear geometry; zero means exactly native."""
    native = _sample_grid_ll(base_elev, b_nr, b_nc, b_lat_n, b_lon_w, b_dlat, b_dlon, lat, lon)
    if has_fine:
        hf = _sample_grid_ll(fine_elev, f_nr, f_nc, f_lat_n, f_lon_w, f_dlat, f_dlon, lat, lon)
        if hf > -1e8 and native > -1e8:
            return native + hf
    return native


@njit(inline="always")
def _sample_normal_dual(
    base_elev: np.ndarray,
    b_nr: int,
    b_nc: int,
    b_lat_n: float,
    b_lon_w: float,
    b_dlat: float,
    b_dlon: float,
    has_fine: bool,
    fine_elev: np.ndarray,
    f_nr: int,
    f_nc: int,
    f_lat_n: float,
    f_lon_w: float,
    f_dlat: float,
    f_dlon: float,
    cam_lat: float,
    cam_lon: float,
    inv_m_per_lat: float,
    inv_m_per_lon: float,
    ex: float,
    ny: float,
    step_m: float,
) -> tuple[float, float, float]:
    lat_c = cam_lat + ny * inv_m_per_lat
    lon_c = cam_lon + ex * inv_m_per_lon
    dlat_s = step_m * inv_m_per_lat
    dlon_s = step_m * inv_m_per_lon

    h_l = _sample_elev_dual(
        base_elev, b_nr, b_nc, b_lat_n, b_lon_w, b_dlat, b_dlon,
        has_fine, fine_elev, f_nr, f_nc, f_lat_n, f_lon_w, f_dlat, f_dlon,
        lat_c, lon_c - dlon_s,
    )
    h_r = _sample_elev_dual(
        base_elev, b_nr, b_nc, b_lat_n, b_lon_w, b_dlat, b_dlon,
        has_fine, fine_elev, f_nr, f_nc, f_lat_n, f_lon_w, f_dlat, f_dlon,
        lat_c, lon_c + dlon_s,
    )
    h_d = _sample_elev_dual(
        base_elev, b_nr, b_nc, b_lat_n, b_lon_w, b_dlat, b_dlon,
        has_fine, fine_elev, f_nr, f_nc, f_lat_n, f_lon_w, f_dlat, f_dlon,
        lat_c - dlat_s, lon_c,
    )
    h_u = _sample_elev_dual(
        base_elev, b_nr, b_nc, b_lat_n, b_lon_w, b_dlat, b_dlon,
        has_fine, fine_elev, f_nr, f_nc, f_lat_n, f_lon_w, f_dlat, f_dlon,
        lat_c + dlat_s, lon_c,
    )
    if h_l < -1e8 or h_r < -1e8 or h_d < -1e8 or h_u < -1e8:
        return 0.0, 0.0, 1.0
    dz_dx = (h_r - h_l) / (2.0 * step_m)
    dz_dy = (h_u - h_d) / (2.0 * step_m)
    nx = -dz_dx
    ny_v = -dz_dy
    nz = 1.0
    inv_len = 1.0 / math.sqrt(nx * nx + ny_v * ny_v + nz * nz)
    return nx * inv_len, ny_v * inv_len, nz * inv_len


@njit(inline="always")
def _trace_shadow_dual(
    base_elev: np.ndarray,
    b_nr: int,
    b_nc: int,
    b_lat_n: float,
    b_lon_w: float,
    b_dlat: float,
    b_dlon: float,
    has_fine: bool,
    fine_elev: np.ndarray,
    f_nr: int,
    f_nc: int,
    f_lat_n: float,
    f_lon_w: float,
    f_dlat: float,
    f_dlon: float,
    cam_lat: float,
    cam_lon: float,
    inv_m_per_lat: float,
    inv_m_per_lon: float,
    px: float,
    py: float,
    pz: float,
    sx: float,
    sy: float,
    sz: float,
    inv_2reff: float,
    min_shadow: float,
) -> float:
    """Soft cast-shadow ray traced directly against the carved 10 m grid (+ 30 m far grid)."""
    shadow = 1.0
    t = 22.0 if has_fine else 45.0
    horiz_s = math.sqrt(sx * sx + sy * sy)
    for _ in range(52):
        rx = px + t * sx
        ry = py + t * sy
        horiz = t * horiz_s
        rz = pz + t * sz + horiz * horiz * inv_2reff
        lat = cam_lat + ry * inv_m_per_lat
        lon = cam_lon + rx * inv_m_per_lon
        h = _sample_elev_dual(
            base_elev, b_nr, b_nc, b_lat_n, b_lon_w, b_dlat, b_dlon,
            has_fine, fine_elev, f_nr, f_nc, f_lat_n, f_lon_w, f_dlat, f_dlon,
            lat, lon,
        )
        if h < -1e8:
            break
        diff = rz - h
        if diff <= 0.0:
            return min_shadow
        soft = 5.2 * diff / t
        if soft < shadow:
            shadow = soft
        t += max(16.0 if has_fine else 35.0, 0.075 * t)
        if t > 25000.0 or rz > 9200.0:
            break
    if shadow < min_shadow:
        shadow = min_shadow
    return shadow


@njit(inline="always")
def _sample_imagery_px(
    sat_rgb: np.ndarray,
    sat_h: int,
    sat_w: int,
    px: float,
    py: float,
) -> tuple[float, float, float, bool]:
    if px < 0.0 or py < 0.0 or px >= sat_w - 1 or py >= sat_h - 1:
        return 0.0, 0.0, 0.0, False
    x0 = int(px)
    y0 = int(py)
    fx = px - x0
    fy = py - y0
    w00 = (1.0 - fy) * (1.0 - fx)
    w01 = (1.0 - fy) * fx
    w10 = fy * (1.0 - fx)
    w11 = fy * fx

    inv255 = 1.0 / 255.0
    r = (
        sat_rgb[y0, x0, 0] * w00
        + sat_rgb[y0, x0 + 1, 0] * w01
        + sat_rgb[y0 + 1, x0, 0] * w10
        + sat_rgb[y0 + 1, x0 + 1, 0] * w11
    ) * inv255
    g = (
        sat_rgb[y0, x0, 1] * w00
        + sat_rgb[y0, x0 + 1, 1] * w01
        + sat_rgb[y0 + 1, x0, 1] * w10
        + sat_rgb[y0 + 1, x0 + 1, 1] * w11
    ) * inv255
    b = (
        sat_rgb[y0, x0, 2] * w00
        + sat_rgb[y0, x0 + 1, 2] * w01
        + sat_rgb[y0 + 1, x0, 2] * w10
        + sat_rgb[y0 + 1, x0 + 1, 2] * w11
    ) * inv255
    if r + g + b < 0.005:
        return 0.0, 0.0, 0.0, False
    return r, g, b, True


@njit(inline="always")
def _latlon_to_mercator_px(
    lat_deg: float, lon_deg: float, n_tiles: float, tx_min: int, ty_min: int
) -> tuple[float, float]:
    tx_f = (lon_deg + 180.0) / 360.0 * n_tiles
    lat_r = math.radians(lat_deg)
    ty_f = (1.0 - math.asinh(math.tan(lat_r)) / math.pi) * 0.5 * n_tiles
    px = (tx_f - tx_min) * 256.0 - 0.5
    py = (ty_f - ty_min) * 256.0 - 0.5
    return px, py


@njit(inline="always")
def _sky_color_linear(
    rdx: float, rdy: float, rdz: float, sx: float, sy: float, sz: float
) -> tuple[float, float, float]:
    el = max(0.0, min(1.0, rdz))
    t_sky = math.pow(el, 0.50)
    hor_r, hor_g, hor_b = 0.36, 0.50, 0.67
    zen_r, zen_g, zen_b = 0.055, 0.165, 0.405
    r = hor_r + (zen_r - hor_r) * t_sky
    g = hor_g + (zen_g - hor_g) * t_sky
    b = hor_b + (zen_b - hor_b) * t_sky

    cos_sun = max(0.0, rdx * sx + rdy * sy + rdz * sz)
    glow = math.pow(cos_sun, 5.5) * 0.12
    r += glow * 1.12
    g += glow * 0.96
    b += glow * 0.72
    return r, g, b


@njit(parallel=True)
def _render_satellite_dual_kernel(
    base_elev: np.ndarray,
    b_lat_n: float,
    b_lon_w: float,
    b_dlat: float,
    b_dlon: float,
    has_fine: bool,
    fine_elev: np.ndarray,
    fine_ao: np.ndarray,
    f_lat_n: float,
    f_lon_w: float,
    f_dlat: float,
    f_dlon: float,
    sat_rgb: np.ndarray,
    sat_zoom: int,
    sat_tx_min: int,
    sat_ty_min: int,
    cam_lat: float,
    cam_lon: float,
    cam_z: float,
    az_rad: float,
    pitch_rad: float,
    tan_hx: float,
    tan_hy: float,
    width: int,
    height: int,
    max_dist_m: float,
    r_eff: float,
    sx: float,
    sy: float,
    sz: float,
    haze_density: float,
    haze_scale_h: float,
    micro_normal_strength: float,
    ao_strength: float,
    near_clip_m: float = 0.0,
) -> tuple[np.ndarray, np.ndarray]:
    b_nr, b_nc = base_elev.shape
    f_nr, f_nc = fine_elev.shape
    sat_h, sat_w, _ = sat_rgb.shape
    n_tiles = float(1 << sat_zoom)

    img = np.zeros((height, width, 3), dtype=np.float32)
    depth = np.full((height, width), np.nan, dtype=np.float32)

    m_per_lat = 111_320.0
    m_per_lon = 111_320.0 * math.cos(math.radians(cam_lat))
    inv_m_per_lat = 1.0 / m_per_lat
    inv_m_per_lon = 1.0 / m_per_lon
    inv_2reff = 0.5 / r_eff

    cos_p = math.cos(pitch_rad)
    sin_p = math.sin(pitch_rad)
    sin_a = math.sin(az_rad)
    cos_a = math.cos(az_rad)

    fwd_x = cos_p * sin_a
    fwd_y = cos_p * cos_a
    fwd_z = sin_p

    right_x = cos_a
    right_y = -sin_a
    right_z = 0.0

    up_x = -sin_p * sin_a
    up_y = -sin_p * cos_a
    up_z = cos_p

    for u in prange(width):
        ndc_x = (2.0 * (u + 0.5) / width - 1.0) * tan_hx
        prev_hit_t = 22.0

        for v in range(height - 1, -1, -1):
            ndc_y = (1.0 - 2.0 * (v + 0.5) / height) * tan_hy
            rdx = fwd_x + ndc_x * right_x + ndc_y * up_x
            rdy = fwd_y + ndc_x * right_y + ndc_y * up_y
            rdz = fwd_z + ndc_x * right_z + ndc_y * up_z
            inv_r = 1.0 / math.sqrt(rdx * rdx + rdy * rdy + rdz * rdz)
            rdx *= inv_r
            rdy *= inv_r
            rdz *= inv_r

            horiz_factor = math.sqrt(rdx * rdx + rdy * rdy)

            t = max(20.0, prev_hit_t * 0.72)
            if v == height - 1:
                t = 20.0

            # Convert horizontal clipping radius to distance along this pixel ray.
            # The zero default follows the original start/refinement path exactly.
            if near_clip_m > 0.0:
                # The previous-pixel depth hint assumes an immediate hit when
                # starting underground. Clipped rays must inspect from the clip
                # boundary, otherwise that hint can skip their emergence entirely.
                t = max(20.0, near_clip_m / max(horiz_factor, 1e-12))
            hit = False
            # A clipped entry can start underneath the height field. It is not a
            # surface intersection: wait until the ray emerges, then accept the
            # next front-facing crossing. Otherwise the clip cylinder itself is
            # painted as a smeared, fictitious terrain wall.
            above_surface = near_clip_m == 0.0
            t_prev = t
            t_hit = max_dist_m

            while t < max_dist_m:
                ex = t * rdx
                ny = t * rdy
                hs = t * horiz_factor
                rz = cam_z + t * rdz + hs * hs * inv_2reff

                if rdz > 0.0 and rz > 9300.0:
                    break

                lat = cam_lat + ny * inv_m_per_lat
                lon = cam_lon + ex * inv_m_per_lon
                h = _sample_elev_dual(
                    base_elev, b_nr, b_nc, b_lat_n, b_lon_w, b_dlat, b_dlon,
                    has_fine, fine_elev, f_nr, f_nc, f_lat_n, f_lon_w, f_dlat, f_dlon,
                    lat, lon,
                )
                if h < -1e8:
                    break

                if rz > h:
                    above_surface = True
                if rz <= h and above_surface:
                    lo = t_prev
                    hi = t
                    for _ in range(8):
                        mid = 0.5 * (lo + hi)
                        mex = mid * rdx
                        mny = mid * rdy
                        mhs = mid * horiz_factor
                        mrz = cam_z + mid * rdz + mhs * mhs * inv_2reff
                        mlat = cam_lat + mny * inv_m_per_lat
                        mlon = cam_lon + mex * inv_m_per_lon
                        mh = _sample_elev_dual(
                            base_elev, b_nr, b_nc, b_lat_n, b_lon_w, b_dlat, b_dlon,
                            has_fine, fine_elev, f_nr, f_nc, f_lat_n, f_lon_w, f_dlat, f_dlon,
                            mlat, mlon,
                        )
                        if mrz <= mh:
                            hi = mid
                        else:
                            lo = mid
                    t_hit = 0.5 * (lo + hi)
                    hit = True
                    break

                t_prev = t
                # Fine ray step in enhanced mode so 10 m carved gullies & crisp silhouettes never alias
                if has_fine:
                    step = 4.5 + 0.0018 * t
                else:
                    step = 9.0 + 0.0024 * t
                if rz - h > 180.0:
                    extra = 0.30 * (rz - h)
                    if extra > step:
                        step = min(extra, 260.0)
                t += step

            sky_r, sky_g, sky_b = _sky_color_linear(rdx, rdy, rdz, sx, sy, sz)

            if not hit:
                img[v, u, 0] = sky_r
                img[v, u, 1] = sky_g
                img[v, u, 2] = sky_b
                prev_hit_t = max_dist_m
                continue

            prev_hit_t = t_hit
            depth[v, u] = t_hit

            hx = t_hit * rdx
            hy = t_hit * rdy
            hhs = t_hit * horiz_factor
            hz = cam_z + t_hit * rdz + hhs * hhs * inv_2reff

            hit_lat = cam_lat + hy * inv_m_per_lat
            hit_lon = cam_lon + hx * inv_m_per_lon

            # Direct Mercator pixel lookup
            px, py = _latlon_to_mercator_px(hit_lat, hit_lon, n_tiles, sat_tx_min, sat_ty_min)
            sr, sg, sb, sat_ok = _sample_imagery_px(sat_rgb, sat_h, sat_w, px, py)

            if sat_ok:
                sr_l = math.pow(sr, 2.05)
                sg_l = math.pow(sg, 2.05)
                sb_l = math.pow(sb, 2.05)
                alb_r = sr_l * 0.92 + 0.008
                alb_g = sg_l * 0.94 + 0.010
                alb_b = sb_l * 0.92 + 0.009
            else:
                alb_r, alb_g, alb_b = 0.07, 0.10, 0.06

            sat_lum = 0.299 * sr + 0.587 * sg + 0.114 * sb if sat_ok else 0.25
            snow_w = _smoothstep(0.52, 0.82, sat_lum)

            # Crisp 10 m normal on carved grid vs 30 m normal on faithful grid
            n_step = max(7.0, min(26.0, 0.00065 * t_hit)) if has_fine else max(22.0, min(42.0, 0.0011 * t_hit))
            nx, ny_v, nz = _sample_normal_dual(
                base_elev, b_nr, b_nc, b_lat_n, b_lon_w, b_dlat, b_dlon,
                has_fine, fine_elev, f_nr, f_nc, f_lat_n, f_lon_w, f_dlat, f_dlon,
                cam_lat, cam_lon, inv_m_per_lat, inv_m_per_lon, hx, hy, n_step,
            )

            # Version B: Weber-normalized 10 m satellite photometric micro-normal
            if has_fine and sat_ok and t_hit < 42_000.0:
                r_l, g_l, b_l, ok_l = _sample_imagery_px(sat_rgb, sat_h, sat_w, px - 1.0, py)
                r_r, g_r, b_r, ok_r = _sample_imagery_px(sat_rgb, sat_h, sat_w, px + 1.0, py)
                r_u, g_u, b_u, ok_u = _sample_imagery_px(sat_rgb, sat_h, sat_w, px, py - 1.0)
                r_d, g_d, b_d, ok_d = _sample_imagery_px(sat_rgb, sat_h, sat_w, px, py + 1.0)
                if ok_l and ok_r and ok_u and ok_d:
                    lum_l = 0.299 * r_l + 0.587 * g_l + 0.114 * b_l
                    lum_r = 0.299 * r_r + 0.587 * g_r + 0.114 * b_r
                    lum_u = 0.299 * r_u + 0.587 * g_u + 0.114 * b_u
                    lum_d = 0.299 * r_d + 0.587 * g_d + 0.114 * b_d
                    denom_l = max(0.13, sat_lum)
                    gx = max(-0.60, min(0.60, (lum_r - lum_l) / denom_l))
                    gy = max(-0.60, min(0.60, (lum_u - lum_d) / denom_l))
                    bump_w = micro_normal_strength * math.exp(-t_hit / 26_000.0)
                    nx += gx * bump_w * 1.05
                    ny_v += gy * bump_w * 1.05
                    inv_n = 1.0 / math.sqrt(nx * nx + ny_v * ny_v + nz * nz)
                    nx *= inv_n
                    ny_v *= inv_n
                    nz *= inv_n

            # Cast shadow directly on the carved 10 m grid so every hydraulic gully casts real shadows
            min_sh = 0.34 if has_fine else 0.50
            sh = _trace_shadow_dual(
                base_elev, b_nr, b_nc, b_lat_n, b_lon_w, b_dlat, b_dlon,
                has_fine, fine_elev, f_nr, f_nc, f_lat_n, f_lon_w, f_dlat, f_dlon,
                cam_lat, cam_lon, inv_m_per_lat, inv_m_per_lon,
                hx, hy, hz + (2.5 if has_fine else 5.0), sx, sy, sz, inv_2reff, min_sh,
            )

            ndotl = max(0.0, nx * sx + ny_v * sy + nz * sz)
            half_l = 0.5 * (nx * sx + ny_v * sy + nz * sz) + 0.5
            wrap_forest = (0.62 * ndotl + 0.38 * math.pow(half_l, 1.35)) if has_fine else (
                0.45 * ndotl + 0.55 * math.pow(half_l, 1.25)
            )
            wrap_snow = 0.85 * ndotl + 0.15 * half_l
            wrap_lit = wrap_forest * (1.0 - snow_w) + wrap_snow * snow_w

            snow_atten = 1.0 - 0.24 * snow_w

            if has_fine:
                ao_raw = _sample_grid_ll(
                    fine_ao, f_nr, f_nc, f_lat_n, f_lon_w, f_dlat, f_dlon, hit_lat, hit_lon
                )
                if ao_raw < -1e8:
                    ao_raw = 1.0
                ao = 1.0 + (ao_raw - 1.0) * ao_strength
                ao = max(0.45, min(1.25, ao))

                # Crisp sculpting sunlight + transparent cool alpine shadow fill
                dir_gain = (0.28 + 1.15 * wrap_lit * sh) * snow_atten
                fill_w = 1.0 - 0.58 * (wrap_lit * sh)
                sky_r = (0.19 - 0.08 * snow_w) * fill_w
                sky_g = (0.25 - 0.06 * snow_w) * fill_w
                sky_b = (0.36 - 0.02 * snow_w) * fill_w

                lit_r = alb_r * (dir_gain * 1.06 + sky_r) * ao
                lit_g = alb_g * (dir_gain * 1.00 + sky_g) * ao
                lit_b = alb_b * (dir_gain * 0.91 + sky_b) * (0.28 + 0.72 * ao)
            else:
                dir_gain = (0.48 + 0.74 * wrap_lit * sh) * snow_atten
                fill_w = 1.0 - 0.40 * (wrap_lit * sh)
                sky_r = (0.22 - 0.08 * snow_w) * fill_w
                sky_g = (0.27 - 0.06 * snow_w) * fill_w
                sky_b = (0.36 - 0.02 * snow_w) * fill_w

                lit_r = alb_r * (dir_gain * 1.03 + sky_r)
                lit_g = alb_g * (dir_gain * 1.00 + sky_g)
                lit_b = alb_b * (dir_gain * 0.94 + sky_b)

            # Altitude-attenuated exponential aerial perspective
            avg_h = 0.5 * (cam_z + hz)
            alt_factor = math.exp(-max(0.0, avg_h - 1000.0) / haze_scale_h)
            opt_depth = t_hit * haze_density * (0.20 + 0.80 * alt_factor)
            trans = math.exp(-opt_depth)

            cos_sun = max(0.0, rdx * sx + rdy * sy + rdz * sz)
            haze_r = 0.29 + 0.09 * math.pow(cos_sun, 3.0)
            haze_g = 0.43 + 0.06 * math.pow(cos_sun, 3.0)
            haze_b = 0.62 + 0.03 * math.pow(cos_sun, 3.0)

            img[v, u, 0] = lit_r * trans + haze_r * (1.0 - trans)
            img[v, u, 1] = lit_g * trans + haze_g * (1.0 - trans)
            img[v, u, 2] = lit_b * trans + haze_b * (1.0 - trans)

    return img, depth


@dataclass
class RenderResult:
    image_rgb: np.ndarray   # uint8, shape (H, W, 3)
    depth_m: np.ndarray     # float32, shape (H, W)
    camera: CameraSpec
    cam_elev_m: float
    mode: str = "faithful"
    erosion: ErosionDiagnostics | None = None


def _build_eroded_10m_frustum_grid(
    dem: DEMGrid,
    camera: CameraSpec,
    style: AtmosphereStyle,
    upsample_factor: int = 3,
) -> tuple[np.ndarray, np.ndarray, float, float, float, float, ErosionDiagnostics]:
    """Return a ~10 m displacement grid, AO, georeference and erosion diagnostics.

    Strictly enforces:
      - Zero modification beyond style.erosion_fade_end_m (far peaks/skylines 100% untouched).
      - Upward elevation change capped at <= +1.5 m (cannot create new foreground blockers).
    """
    import time
    t0 = time.perf_counter()

    m_per_lat = 111_320.0
    m_per_lon = 111_320.0 * math.cos(math.radians(camera.lat))
    roi_dist = style.erosion_fade_end_m + 1200.0

    half_fov = camera.hfov_deg * 0.5 + 8.0
    lats = [camera.lat]
    lons = [camera.lon]
    for a_off in np.linspace(-half_fov, half_fov, 21):
        a_rad = math.radians(camera.azimuth_deg + a_off)
        lats.append(camera.lat + roi_dist * math.cos(a_rad) / m_per_lat)
        lons.append(camera.lon + roi_dist * math.sin(a_rad) / m_per_lon)

    lat_hi = min(dem.lat_north - 2 * dem.dlat, max(lats) + 800.0 / m_per_lat)
    lat_lo = max(dem.lat_south + 2 * dem.dlat, min(lats) - 800.0 / m_per_lat)
    lon_lo = max(dem.lon_west + 2 * dem.dlon, min(lons) - 800.0 / m_per_lon)
    lon_hi = min(dem.lon_east - 2 * dem.dlon, max(lons) + 800.0 / m_per_lon)

    r0 = max(0, int(math.floor((dem.lat_north - lat_hi) / dem.dlat)))
    r1 = min(dem.nrows - 1, int(math.ceil((dem.lat_north - lat_lo) / dem.dlat)))
    c0 = max(0, int(math.floor((lon_lo - dem.lon_west) / dem.dlon)))
    c1 = min(dem.ncols - 1, int(math.ceil((lon_hi - dem.lon_west) / dem.dlon)))

    sub = dem.elev[r0 : r1 + 1, c0 : c1 + 1].astype(np.float32)
    sub_lat_n = dem.lat_north - r0 * dem.dlat
    sub_lon_w = dem.lon_west + c0 * dem.dlon

    # Smooth cubic upsample 3x: ~30 m -> ~10 m (exact boundary preservation)
    f_nr = (sub.shape[0] - 1) * upsample_factor + 1
    f_nc = (sub.shape[1] - 1) * upsample_factor + 1
    f_dlat = dem.dlat / upsample_factor
    f_dlon = dem.dlon / upsample_factor

    zoom_r = f_nr / sub.shape[0]
    zoom_c = f_nc / sub.shape[1]
    base_10m = zoom(sub, (zoom_r, zoom_c), order=3).astype(np.float32)
    f_nr, f_nc = base_10m.shape
    f_dlat = (dem.dlat * (sub.shape[0] - 1)) / max(f_nr - 1, 1)
    f_dlon = (dem.dlon * (sub.shape[1] - 1)) / max(f_nc - 1, 1)

    dx_m = f_dlon * m_per_lon
    dy_m = f_dlat * m_per_lat
    pixel_m = 0.5 * (dx_m + dy_m)

    # Compute distance-fade + frustum weight mask (1.0 in near foreground, 0.0 at erosion_fade_end_m & edges)
    rows = np.arange(f_nr, dtype=np.float32)
    cols = np.arange(f_nc, dtype=np.float32)
    lats_1d = sub_lat_n - rows * f_dlat
    lons_1d = sub_lon_w + cols * f_dlon
    dy = (lats_1d[:, None] - camera.lat) * m_per_lat
    dx = (lons_1d[None, :] - camera.lon) * m_per_lon
    dist_m = np.hypot(dx, dy)

    # Smooth distance fade: 1.0 in near-field (0.25 km .. fade_start), 0.0 beyond fade_end
    # Keep every bilinear stencil beyond the promised boundary entirely zero.
    # Masking only vertex centers would leak interpolated changes across that boundary.
    fade_end = style.erosion_fade_end_m - 2.0 * math.hypot(dx_m, dy_m)
    t_far = np.clip(
        (dist_m - style.erosion_fade_start_m) / max(fade_end - style.erosion_fade_start_m, 1.0),
        0.0,
        1.0,
    )
    w_far = 1.0 - (t_far * t_far * (3.0 - 2.0 * t_far))
    # Stronger emphasis on near slopes (0.4 - 9 km) where 30 m roundness is most noticeable
    t_near = np.clip((dist_m - 120.0) / 280.0, 0.0, 1.0)
    w_near = t_near * t_near * (3.0 - 2.0 * t_near)

    # Smooth edge taper (40 px border) so transition back to 30 m base DEM is 100% seamless
    border = 35
    wr = np.minimum(rows / border, (f_nr - 1 - rows) / border)
    wc = np.minimum(cols / border, (f_nc - 1 - cols) / border)
    w_edge = np.clip(np.minimum(wr[:, None], wc[None, :]), 0.0, 1.0)
    w_edge = w_edge * w_edge * (3.0 - 2.0 * w_edge)

    weight_map = np.ascontiguousarray((w_far * w_near * w_edge).astype(np.float32))

    # Slope in degrees on the 10 m grid
    gy, gx = np.gradient(base_10m, dy_m, dx_m)
    slope_deg = np.ascontiguousarray(np.degrees(np.arctan(np.hypot(gx, gy))).astype(np.float32))

    # Stage 1: Slope-modulated micro-cleft pre-carving (strictly downward <= 0)
    carved = _pre_carve_ridges_kernel(
        base_10m, slope_deg, weight_map, pixel_m, carve_scale_m=style.max_carve_depth_m * 0.45
    )

    # Stage 2: Genuine Numba hydraulic droplet erosion (branching V-shaped gullies)
    eroded = _hydraulic_droplet_erosion_kernel(
        carved, weight_map, pixel_m, n_droplets=style.erosion_droplets, seed=2026
    )

    # Stage 3: Ridge-crest sharpening & deep-gully accentuation (carve-dominant)
    s_35 = gaussian_filter(eroded, sigma=max(1.8, 35.0 / pixel_m))
    s_110 = gaussian_filter(eroded, sigma=max(4.5, 110.0 / pixel_m))
    lap_fine = eroded - s_35
    lap_mid = eroded - s_110

    t_slp = np.clip((slope_deg - 12.0) / 22.0, 0.0, 1.0)
    slp_w = t_slp * t_slp * (3.0 - 2.0 * t_slp)

    # Deepen V-valleys cleanly, keep crests sharp without raising them
    accent = np.where(lap_fine < 0.0, 0.52 * lap_fine, 0.16 * lap_fine)
    accent += np.where(lap_mid < 0.0, 0.18 * lap_mid, 0.04 * lap_mid)
    eroded = eroded + accent * slp_w * weight_map

    # Hard physical safety clamp relative to native GLO-30:
    # - Upward lift strictly <= +1.5 m (never creates false foreground occlusion!)
    # - Max downward carve bounded by -style.max_carve_depth_m
    delta = eroded - base_10m
    delta = np.clip(delta, -style.max_carve_depth_m, 1.5) * weight_map
    fine_elev = np.ascontiguousarray((base_10m + delta).astype(np.float32))

    # Multi-scale crevice & valley AO computed directly on the carved 10 m geometry
    ao_s1 = gaussian_filter(fine_elev, sigma=max(1.5, 28.0 / pixel_m))
    ao_s2 = gaussian_filter(fine_elev, sigma=max(4.0, 85.0 / pixel_m))
    ao_s3 = gaussian_filter(fine_elev, sigma=max(9.0, 210.0 / pixel_m))
    c1 = np.clip((fine_elev - ao_s1) / 14.0, -1.0, 1.0)
    c2 = np.clip((fine_elev - ao_s2) / 42.0, -1.0, 1.0)
    c3 = np.clip((fine_elev - ao_s3) / 115.0, -1.0, 1.0)
    conv = 0.42 * c1 + 0.36 * c2 + 0.22 * c3
    fine_ao = np.where(conv < 0.0, 1.0 + 0.42 * conv, 1.0 + 0.16 * conv).astype(np.float32)
    # Blend AO gently toward 1.0 at the ROI boundary
    fine_ao = np.ascontiguousarray((1.0 + (fine_ao - 1.0) * w_edge).astype(np.float32))

    active = delta[weight_map > 0.2]
    diag = ErosionDiagnostics(
        grid_shape=(f_nr, f_nc),
        pixel_size_m=round(pixel_m, 2),
        droplets=style.erosion_droplets,
        min_delta_m=round(float(active.min()) if active.size else 0.0, 2),
        max_delta_m=round(float(active.max()) if active.size else 0.0, 2),
        p05_delta_m=round(float(np.percentile(active, 5)) if active.size else 0.0, 2),
        elapsed_s=round(time.perf_counter() - t0, 2),
    )

    # Sampling an absolute cubic-upsampled surface changes far geometry even when
    # erosion is zero. Only this bounded displacement enters the actual ray tracer.
    return np.ascontiguousarray(delta), fine_ao, sub_lat_n, sub_lon_w, f_dlat, f_dlon, diag


def render_perspective_satellite(
    dem: DEMGrid,
    imagery: ImageryMosaic,
    camera: CameraSpec,
    mode: str = "faithful",
    style: AtmosphereStyle | None = None,
    enhancement_reference: DEMGrid | None = None,
) -> RenderResult:
    """Render a 3D perspective terrain view textured with real 10 m cloudless Sentinel-2 imagery."""
    if mode not in ("faithful", "enhanced"):
        raise ValueError(f"Unsupported mode: {mode!r}; expected 'faithful' or 'enhanced'")

    # Counterfactual comparisons may use identical baseline sharpening, so only
    # the declared native-surface edit changes geometry, not droplet trajectories.
    if enhancement_reference is not None:
        if (enhancement_reference.elev.shape != dem.elev.shape or
            (enhancement_reference.lat_north, enhancement_reference.lon_west,
             enhancement_reference.dlat, enhancement_reference.dlon) !=
            (dem.lat_north, dem.lon_west, dem.dlat, dem.dlon)):
            raise ValueError("Enhancement reference must have identical grid coordinates")
    st = style or AtmosphereStyle()
    ground_m = dem.sample_bilinear(camera.lat, camera.lon)
    if math.isnan(ground_m):
        raise ValueError(f"Camera ({camera.lat}, {camera.lon}) is outside DEM bounds")
    cam_z = ground_m + camera.eye_height_m

    enhanced = (mode == "enhanced")
    erosion_diag = None
    if enhanced:
        (
            fine_elev,
            fine_ao,
            f_lat_n,
            f_lon_w,
            f_dlat,
            f_dlon,
            erosion_diag,
        ) = _build_eroded_10m_frustum_grid(enhancement_reference if enhancement_reference is not None else dem, camera, st)
    else:
        fine_elev = np.zeros((1, 1), dtype=np.float32)
        fine_ao = np.ones((1, 1), dtype=np.float32)
        f_lat_n = dem.lat_north
        f_lon_w = dem.lon_west
        f_dlat = dem.dlat
        f_dlon = dem.dlon

    az_rad = math.radians(camera.azimuth_deg)
    pitch_rad = math.radians(camera.pitch_deg)
    tan_hx = math.tan(math.radians(camera.hfov_deg) * 0.5)
    tan_hy = tan_hx * (camera.height / camera.width)

    sun_az_rad = math.radians(st.sun_azimuth_deg)
    sun_el_rad = math.radians(st.sun_elevation_deg)
    sx = math.cos(sun_el_rad) * math.sin(sun_az_rad)
    sy = math.cos(sun_el_rad) * math.cos(sun_az_rad)
    sz = math.sin(sun_el_rad)

    r_eff = effective_earth_radius(refraction_k=camera.refraction_k)

    raw_rgb, depth = _render_satellite_dual_kernel(
        dem.elev,
        dem.lat_north,
        dem.lon_west,
        dem.dlat,
        dem.dlon,
        enhanced,
        fine_elev,
        fine_ao,
        f_lat_n,
        f_lon_w,
        f_dlat,
        f_dlon,
        imagery.rgb,
        imagery.zoom,
        imagery.tx_min,
        imagery.ty_min,
        camera.lat,
        camera.lon,
        cam_z,
        az_rad,
        pitch_rad,
        tan_hx,
        tan_hy,
        camera.width,
        camera.height,
        camera.max_dist_m,
        r_eff,
        sx,
        sy,
        sz,
        st.haze_density,
        st.haze_scale_height_m,
        st.micro_normal_strength,
        st.ao_strength,
        camera.near_clip_m,
    )

    # Balanced ACES filmic tone curve
    x = np.clip(raw_rgb, 0.0, None)
    mapped = (x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14)
    mapped = np.clip(mapped, 0.0, 1.0)
    srgb = np.power(mapped, 1.0 / 2.2)
    rgb_u8 = np.clip(np.rint(srgb * 255.0), 0, 255).astype(np.uint8)

    return RenderResult(
        image_rgb=rgb_u8,
        depth_m=depth,
        camera=camera,
        cam_elev_m=cam_z,
        mode=mode,
        erosion=erosion_diag,
    )


def project_point_to_pixel(
    camera: CameraSpec,
    cam_elev_m: float,
    target_lat: float,
    target_lon: float,
    target_elev_m: float,
) -> tuple[float, float] | None:
    """Project a geographic 3D target (with Earth curvature + refraction) to image (u, v)."""
    m_per_lat = 111_320.0
    m_per_lon = 111_320.0 * math.cos(math.radians(camera.lat))
    ex = (target_lon - camera.lon) * m_per_lon
    ny = (target_lat - camera.lat) * m_per_lat
    hs = math.hypot(ex, ny)
    r_eff = effective_earth_radius(refraction_k=camera.refraction_k)
    uz = target_elev_m - cam_elev_m - (hs * hs) / (2.0 * r_eff)

    az_rad = math.radians(camera.azimuth_deg)
    pitch_rad = math.radians(camera.pitch_deg)
    cos_p, sin_p = math.cos(pitch_rad), math.sin(pitch_rad)
    sin_a, cos_a = math.sin(az_rad), math.cos(az_rad)

    fwd = (cos_p * sin_a, cos_p * cos_a, sin_p)
    right = (cos_a, -sin_a, 0.0)
    up = (-sin_p * sin_a, -sin_p * cos_a, cos_p)

    z_cam = ex * fwd[0] + ny * fwd[1] + uz * fwd[2]
    if z_cam <= 0.0:
        return None
    x_cam = ex * right[0] + ny * right[1] + uz * right[2]
    y_cam = ex * up[0] + ny * up[1] + uz * up[2]

    tan_hx = math.tan(math.radians(camera.hfov_deg) * 0.5)
    tan_hy = tan_hx * (camera.height / camera.width)

    ndc_x = (x_cam / z_cam) / tan_hx
    ndc_y = (y_cam / z_cam) / tan_hy

    u = (ndc_x + 1.0) * 0.5 * camera.width
    v = (1.0 - ndc_y) * 0.5 * camera.height
    return u, v


def save_render_png(result: RenderResult, path: str) -> None:
    Image.fromarray(result.image_rgb, mode="RGB").save(path)
