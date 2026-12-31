"""On-demand Copernicus DEM GLO-30 COG fetcher, cache manager, and mosaic loader.

Uses tifffile + imagecodecs (zero GDAL dependency) for fast, lightweight GeoTIFF reading.
"""

from __future__ import annotations

import math
import os
import tempfile
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import tifffile


COPERNICUS_GLO30_URL = (
    "https://copernicus-dem-30m.s3.amazonaws.com/"
    "Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM/"
    "Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM.tif"
)


def default_cache_dir() -> Path:
    """Return external cache directory for raw DEM tiles (never inside repo)."""
    env_dir = os.environ.get("ALTIORA_DEM_CACHE")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return (Path.home() / ".cache" / "altiora" / "dem").resolve()


def tile_name(lat_floor: int, lon_floor: int) -> str:
    ns = "N" if lat_floor >= 0 else "S"
    ew = "E" if lon_floor >= 0 else "W"
    return f"Copernicus_DSM_COG_10_{ns}{abs(lat_floor):02d}_00_{ew}{abs(lon_floor):03d}_00_DEM.tif"


def tile_url(lat_floor: int, lon_floor: int) -> str:
    ns = "N" if lat_floor >= 0 else "S"
    ew = "E" if lon_floor >= 0 else "W"
    return COPERNICUS_GLO30_URL.format(
        ns=ns, lat=abs(lat_floor), ew=ew, lon=abs(lon_floor)
    )


def ensure_tile(
    lat_floor: int,
    lon_floor: int,
    cache_dir: Path | None = None,
    timeout: float = 60.0,
) -> Path | None:
    """Ensure a 1x1 degree GLO-30 GeoTIFF tile exists locally. Returns None on HTTP 404 (ocean)."""
    cdir = cache_dir or default_cache_dir()
    cdir.mkdir(parents=True, exist_ok=True)
    fname = tile_name(lat_floor, lon_floor)
    local_path = cdir / fname
    missing_marker = cdir / f"{fname}.404"

    if local_path.exists() and local_path.stat().st_size > 0:
        return local_path
    if missing_marker.exists():
        return None

    url = tile_url(lat_floor, lon_floor)
    req = urllib.request.Request(url, headers={"User-Agent": "altiora-dem/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            fd, tmp_name = tempfile.mkstemp(prefix=".dl_", suffix=".tif", dir=str(cdir))
            try:
                with os.fdopen(fd, "wb") as f:
                    while True:
                        chunk = resp.read(1024 * 256)
                        if not chunk:
                            break
                        f.write(chunk)
                os.replace(tmp_name, local_path)
            except Exception:
                if os.path.exists(tmp_name):
                    os.unlink(tmp_name)
                raise
        return local_path
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            missing_marker.write_text("404\n", encoding="utf-8")
            return None
        raise RuntimeError(f"Failed downloading {url}: HTTP {exc.code}") from exc


def ensure_tiles_for_bounds(
    lat_min: float,
    lat_max: float,
    lon_min: float,
    lon_max: float,
    cache_dir: Path | None = None,
    max_workers: int = 3,
) -> list[tuple[int, int, Path]]:
    """Download all GLO-30 tiles intersecting the bounding box in parallel."""
    lat_lo = math.floor(lat_min)
    lat_hi = math.floor(lat_max - 1e-9)
    lon_lo = math.floor(lon_min)
    lon_hi = math.floor(lon_max - 1e-9)

    coords = [
        (la, lo)
        for la in range(lat_lo, lat_hi + 1)
        for lo in range(lon_lo, lon_hi + 1)
    ]

    results: list[tuple[int, int, Path]] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = {
            pool.submit(ensure_tile, la, lo, cache_dir): (la, lo)
            for la, lo in coords
        }
        for fut in as_completed(futs):
            la, lo = futs[fut]
            res = fut.result()
            if res is not None:
                results.append((la, lo, res))
    results.sort()
    return results


def _read_geotiff_tile(path: Path, *, preserve_invalid: bool = False) -> tuple[np.ndarray, float, float, float, float]:
    """Read a GLO-30 GeoTIFF tile.

    Returns (elev_float32, lat_north_center, lon_west_center, dlat, dlon).
    """
    with tifffile.TiffFile(path) as tif:
        page = tif.pages[0]
        arr = page.asarray().astype(np.float32)
        tags = page.tags
        scale = tags["ModelPixelScaleTag"].value  # (dlon, dlat, dz)
        tie = tags["ModelTiepointTag"].value      # (i, j, k, x, y, z)
        dlon = float(scale[0])
        dlat = float(scale[1])
        # Check GTRasterTypeGeoKey (1025): 1 = PixelIsArea, 2 = PixelIsPoint
        pixel_is_point = False
        if "GeoKeyDirectoryTag" in tags:
            gkd = tags["GeoKeyDirectoryTag"].value
            # Header is 4 shorts, followed by (key_id, tiff_tag_loc, count, value_offset)
            for idx in range(4, len(gkd), 4):
                if gkd[idx] == 1025 and gkd[idx + 1] == 0:
                    pixel_is_point = (gkd[idx + 3] == 2)
                    break
        i0, j0 = float(tie[0]), float(tie[1])
        x0, y0 = float(tie[3]), float(tie[4])
        if pixel_is_point:
            lon_west = x0 - i0 * dlon
            lat_north = y0 + j0 * dlat
        else:
            lon_west = x0 + (0.5 - i0) * dlon
            lat_north = y0 - (0.5 - j0) * dlat

    arr = np.where(np.isfinite(arr), arr, np.nan if preserve_invalid else 0.0).astype(np.float32)
    return arr, lat_north, lon_west, dlat, dlon


@dataclass(frozen=True)
class DEMGrid:
    """Regular geographic elevation grid (row 0 = north, col 0 = west).

    Pixel centers lie at:
        lat(row) = lat_north - row * dlat
        lon(col) = lon_west  + col * dlon
    """

    elev: np.ndarray  # float32, shape (nrows, ncols)
    lat_north: float
    lon_west: float
    dlat: float
    dlon: float

    @property
    def nrows(self) -> int:
        return int(self.elev.shape[0])

    @property
    def ncols(self) -> int:
        return int(self.elev.shape[1])

    @property
    def lat_south(self) -> float:
        return self.lat_north - (self.nrows - 1) * self.dlat

    @property
    def lon_east(self) -> float:
        return self.lon_west + (self.ncols - 1) * self.dlon

    def latlon_to_rc(self, lat: float, lon: float) -> tuple[float, float]:
        r = (self.lat_north - lat) / self.dlat
        c = (lon - self.lon_west) / self.dlon
        return r, c

    def rc_to_latlon(self, row: float, col: float) -> tuple[float, float]:
        lat = self.lat_north - row * self.dlat
        lon = self.lon_west + col * self.dlon
        return lat, lon

    def sample_bilinear(self, lat: float, lon: float) -> float:
        r, c = self.latlon_to_rc(lat, lon)
        if r < 0.0 or c < 0.0 or r > self.nrows - 1 or c > self.ncols - 1:
            return float("nan")
        r0 = int(math.floor(r))
        c0 = int(math.floor(c))
        r1 = min(r0 + 1, self.nrows - 1)
        c1 = min(c0 + 1, self.ncols - 1)
        fr = r - r0
        fc = c - c0
        v00 = float(self.elev[r0, c0])
        v01 = float(self.elev[r0, c1])
        v10 = float(self.elev[r1, c0])
        v11 = float(self.elev[r1, c1])
        return (
            v00 * (1.0 - fr) * (1.0 - fc)
            + v01 * (1.0 - fr) * fc
            + v10 * fr * (1.0 - fc)
            + v11 * fr * fc
        )

    def find_local_peak(
        self, lat: float, lon: float, search_radius_m: float = 500.0
    ) -> tuple[float, float, float]:
        """Search a small neighborhood around (lat, lon) for the highest DSM pixel."""
        dlat_deg = search_radius_m / 111320.0
        dlon_deg = search_radius_m / (111320.0 * max(math.cos(math.radians(lat)), 0.1))
        r_center, c_center = self.latlon_to_rc(lat, lon)
        dr = max(1, int(math.ceil(dlat_deg / self.dlat)))
        dc = max(1, int(math.ceil(dlon_deg / self.dlon)))
        r0 = max(0, int(round(r_center)) - dr)
        r1 = min(self.nrows, int(round(r_center)) + dr + 1)
        c0 = max(0, int(round(c_center)) - dc)
        c1 = min(self.ncols, int(round(c_center)) + dc + 1)

        sub = self.elev[r0:r1, c0:c1]
        flat_idx = int(np.nanargmax(sub))
        lr, lc = divmod(flat_idx, sub.shape[1])
        best_r = r0 + lr
        best_c = c0 + lc
        best_lat, best_lon = self.rc_to_latlon(best_r, best_c)
        return best_lat, best_lon, float(self.elev[best_r, best_c])


def load_dem_region(
    lat_min: float,
    lat_max: float,
    lon_min: float,
    lon_max: float,
    cache_dir: Path | None = None,
) -> DEMGrid:
    """Load and mosaic Copernicus GLO-30 tiles covering [lat_min, lat_max] x [lon_min, lon_max]."""
    tiles = ensure_tiles_for_bounds(
        lat_min, lat_max, lon_min, lon_max, cache_dir=cache_dir
    )
    if not tiles:
        raise RuntimeError(
            f"No GLO-30 tiles found for bounds lat=[{lat_min}, {lat_max}], lon=[{lon_min}, {lon_max}]"
        )

    # Read tiles and determine common resolution (1 arcsec = 1/3600 deg below 50 deg lat)
    loaded = []
    dlat_ref = None
    dlon_ref = None
    for _, _, p in tiles:
        arr, t_lat_n, t_lon_w, t_dlat, t_dlon = _read_geotiff_tile(p)
        if dlat_ref is None:
            dlat_ref = t_dlat
            dlon_ref = t_dlon
        loaded.append((arr, t_lat_n, t_lon_w, t_dlat, t_dlon))

    assert dlat_ref is not None and dlon_ref is not None

    # Snap output grid to tile lattice (aligned with integer degrees)
    # Using reference pixel phase from the first tile
    _, ref_lat_n, ref_lon_w, _, _ = loaded[0]
    r_top_idx = math.floor((ref_lat_n - lat_max) / dlat_ref)
    r_bot_idx = math.ceil((ref_lat_n - lat_min) / dlat_ref)
    c_left_idx = math.floor((lon_min - ref_lon_w) / dlon_ref)
    c_right_idx = math.ceil((lon_max - ref_lon_w) / dlon_ref)

    out_lat_north = ref_lat_n - r_top_idx * dlat_ref
    out_lon_west = ref_lon_w + c_left_idx * dlon_ref
    out_nrows = r_bot_idx - r_top_idx + 1
    out_ncols = c_right_idx - c_left_idx + 1

    canvas = np.zeros((out_nrows, out_ncols), dtype=np.float32)

    for arr, t_lat_n, t_lon_w, t_dlat, t_dlon in loaded:
        tnr, tnc = arr.shape
        if abs(t_dlat - dlat_ref) < 1e-9 and abs(t_dlon - dlon_ref) < 1e-9:
            dr = int(round((out_lat_north - t_lat_n) / dlat_ref))
            dc = int(round((t_lon_w - out_lon_west) / dlon_ref))
            # Destination slice
            dst_r0 = max(0, dr)
            dst_r1 = min(out_nrows, dr + tnr)
            dst_c0 = max(0, dc)
            dst_c1 = min(out_ncols, dc + tnc)
            if dst_r0 < dst_r1 and dst_c0 < dst_c1:
                src_r0 = dst_r0 - dr
                src_r1 = src_r0 + (dst_r1 - dst_r0)
                src_c0 = dst_c0 - dc
                src_c1 = src_c0 + (dst_c1 - dst_c0)
                canvas[dst_r0:dst_r1, dst_c0:dst_c1] = arr[src_r0:src_r1, src_c0:src_c1]
        else:
            # Fallback nearest-index resampling when crossing latitude bands with differing dlon
            t_lat_s = t_lat_n - (tnr - 1) * t_dlat
            t_lon_e = t_lon_w + (tnc - 1) * t_dlon
            r0 = max(0, int(math.floor((out_lat_north - t_lat_n) / dlat_ref)))
            r1 = min(out_nrows, int(math.ceil((out_lat_north - t_lat_s) / dlat_ref)) + 1)
            c0 = max(0, int(math.floor((t_lon_w - out_lon_west) / dlon_ref)))
            c1 = min(out_ncols, int(math.ceil((t_lon_e - out_lon_west) / dlon_ref)) + 1)
            if r0 < r1 and c0 < c1:
                lats = out_lat_north - np.arange(r0, r1) * dlat_ref
                lons = out_lon_west + np.arange(c0, c1) * dlon_ref
                sr = np.clip(np.rint((t_lat_n - lats) / t_dlat).astype(int), 0, tnr - 1)
                sc = np.clip(np.rint((lons - t_lon_w) / t_dlon).astype(int), 0, tnc - 1)
                canvas[r0:r1, c0:c1] = arr[np.ix_(sr, sc)]

    return DEMGrid(
        elev=np.ascontiguousarray(canvas),
        lat_north=out_lat_north,
        lon_west=out_lon_west,
        dlat=dlat_ref,
        dlon=dlon_ref,
    )


def load_dem_around(
    lat: float,
    lon: float,
    radius_km: float,
    margin_km: float = 5.0,
    cache_dir: Path | None = None,
) -> DEMGrid:
    """Convenience loader for a square region centered at (lat, lon) covering radius_km."""
    total_km = radius_km + margin_km
    dlat = total_km / 111.0
    dlon = total_km / (111.0 * max(math.cos(math.radians(lat)), 0.15))
    return load_dem_region(
        lat - dlat, lat + dlat, lon - dlon, lon + dlon, cache_dir=cache_dir
    )
