"""On-demand 10m cloudless Sentinel-2 satellite imagery fetcher and Web Mercator mosaic.

Default source: EOX Sentinel-2 Cloudless 2024 (CC BY-NC-SA 4.0, contains modified Copernicus Sentinel data).
Tiles are cached externally in ~/.cache/altiora/imagery/ (never inside the git repo).
"""

from __future__ import annotations

import math
import hashlib
import os
import tempfile
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image


EOX_S2_2024_URL = (
    "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2024_3857/default/"
    "GoogleMapsCompatible/{z}/{y}/{x}.jpg"
)
EOX_S2_2023_URL = (
    "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2023_3857/default/"
    "GoogleMapsCompatible/{z}/{y}/{x}.jpg"
)


def default_imagery_cache_dir() -> Path:
    env_dir = os.environ.get("ALTIORA_IMAGERY_CACHE")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return (Path.home() / ".cache" / "altiora" / "imagery").resolve()


def latlon_to_tile_float(lat_deg: float, lon_deg: float, zoom: int) -> tuple[float, float]:
    """Convert WGS84 (lat, lon) in degrees to fractional Web Mercator (tx, ty) at zoom."""
    n = float(1 << zoom)
    tx = (lon_deg + 180.0) / 360.0 * n
    lat_r = math.radians(max(-85.0511, min(85.0511, lat_deg)))
    ty = (1.0 - math.asinh(math.tan(lat_r)) / math.pi) * 0.5 * n
    return tx, ty


def tile_center_latlon(tx: int, ty: int, zoom: int) -> tuple[float, float]:
    n = float(1 << zoom)
    lon = (tx + 0.5) / n * 360.0 - 180.0
    lat_r = math.atan(math.sinh(math.pi * (1.0 - 2.0 * (ty + 0.5) / n)))
    return math.degrees(lat_r), lon


def ensure_imagery_tile(
    z: int,
    x: int,
    y: int,
    layer: str = "s2cloudless-2024",
    cache_dir: Path | None = None,
    timeout: float = 25.0,
) -> Path | None:
    """Download a single 256x256 JPEG tile to external cache if missing."""
    cdir = (cache_dir or default_imagery_cache_dir()) / layer / str(z) / str(x)
    cdir.mkdir(parents=True, exist_ok=True)
    local_path = cdir / f"{y}.jpg"
    if local_path.exists() and local_path.stat().st_size > 200:
        return local_path

    tmpl = EOX_S2_2024_URL if layer == "s2cloudless-2024" else EOX_S2_2023_URL
    url = tmpl.format(z=z, x=x, y=y)
    req = urllib.request.Request(url, headers={"User-Agent": "altiora-imagery/0.1"})

    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
            if len(data) < 200:
                return None
            fd, tmp_name = tempfile.mkstemp(prefix=".dl_", suffix=".jpg", dir=str(cdir))
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(data)
                os.replace(tmp_name, local_path)
            except Exception:
                if os.path.exists(tmp_name):
                    os.unlink(tmp_name)
                raise
            return local_path
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            if attempt == 2:
                raise RuntimeError(f"Failed downloading imagery tile {url}: HTTP {exc.code}") from exc
        except Exception:
            if attempt == 2:
                raise
    return None


@dataclass(frozen=True)
class ImageryMosaic:
    """Web Mercator RGB mosaic stitched at native tile resolution (zero reprojection blur).

    Pixel (px, py) maps directly from fractional tile coordinates:
        px = (tx_float - tx_min) * 256.0 - 0.5
        py = (ty_float - ty_min) * 256.0 - 0.5
    """

    rgb: np.ndarray     # uint8, shape (height, width, 3)
    zoom: int
    tx_min: int
    ty_min: int
    layer: str
    tiles_loaded: int
    tile_sources: tuple = ()
    missing_tiles: tuple = ()


def _tile_intersects_frustum(
    tx: int,
    ty: int,
    zoom: int,
    cam_lat: float,
    cam_lon: float,
    az_deg: float,
    half_fov_margin_deg: float,
    max_dist_m: float,
) -> bool:
    """Conservative test whether a Mercator tile can be seen by the camera frustum."""
    tlat, tlon = tile_center_latlon(tx, ty, zoom)
    m_per_lat = 111_320.0
    m_per_lon = 111_320.0 * math.cos(math.radians(cam_lat))
    # Approximate tile half-diagonal padding (~3 km at z=13, ~1.5 km at z=14)
    tile_pad_m = (40_075_000.0 * math.cos(math.radians(cam_lat)) / (1 << zoom)) * 0.85

    ex = (tlon - cam_lon) * m_per_lon
    ny = (tlat - cam_lat) * m_per_lat
    dist = math.hypot(ex, ny)
    if dist <= tile_pad_m * 2.2:
        return True
    if dist > max_dist_m + tile_pad_m:
        return False

    bearing = (math.degrees(math.atan2(ex, ny)) + 360.0) % 360.0
    diff = abs((bearing - az_deg + 180.0) % 360.0 - 180.0)
    ang_pad = math.degrees(math.atan2(tile_pad_m, max(dist, 1.0)))
    return diff <= half_fov_margin_deg + ang_pad


def load_imagery_for_camera(
    cam_lat: float,
    cam_lon: float,
    azimuth_deg: float,
    hfov_deg: float,
    max_dist_m: float,
    zoom: int = 14,
    layer: str = "s2cloudless-2024",
    cache_dir: Path | None = None,
    max_workers: int = 6,
) -> ImageryMosaic:
    """Fetch only tiles intersecting the camera's horizontal frustum and stitch into a Mercator mosaic."""
    m_per_lat = 111_320.0
    m_per_lon = 111_320.0 * math.cos(math.radians(cam_lat))

    half_fov = hfov_deg * 0.5 + 6.0  # generous margin for perspective corners & vertical pitch
    # Sample frustum boundary points to get conservative lat/lon bbox
    lats = [cam_lat]
    lons = [cam_lon]
    for a_off in np.linspace(-half_fov, half_fov, 25):
        a_rad = math.radians(azimuth_deg + a_off)
        ex = (max_dist_m + 2000.0) * math.sin(a_rad)
        ny = (max_dist_m + 2000.0) * math.cos(a_rad)
        lats.append(cam_lat + ny / m_per_lat)
        lons.append(cam_lon + ex / m_per_lon)

    tx0_f, ty0_f = latlon_to_tile_float(max(lats), min(lons), zoom)
    tx1_f, ty1_f = latlon_to_tile_float(min(lats), max(lons), zoom)

    tx_min = int(math.floor(tx0_f))
    tx_max = int(math.floor(tx1_f))
    ty_min = int(math.floor(ty0_f))
    ty_max = int(math.floor(ty1_f))

    needed: list[tuple[int, int]] = []
    for tx in range(tx_min, tx_max + 1):
        for ty in range(ty_min, ty_max + 1):
            if _tile_intersects_frustum(
                tx, ty, zoom, cam_lat, cam_lon, azimuth_deg, half_fov, max_dist_m
            ):
                needed.append((tx, ty))

    if not needed:
        raise RuntimeError("No imagery tiles matched camera frustum")

    # Tighten mosaic bounds to actually needed tiles
    tx_min = min(t[0] for t in needed)
    tx_max = max(t[0] for t in needed)
    ty_min = min(t[1] for t in needed)
    ty_max = max(t[1] for t in needed)

    width = (tx_max - tx_min + 1) * 256
    height = (ty_max - ty_min + 1) * 256
    canvas = np.zeros((height, width, 3), dtype=np.uint8)

    loaded_paths: list[tuple[int, int, Path]] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = {
            pool.submit(ensure_imagery_tile, zoom, tx, ty, layer, cache_dir): (tx, ty)
            for tx, ty in needed
        }
        for fut in as_completed(futs):
            tx, ty = futs[fut]
            p = fut.result()
            if p is not None:
                loaded_paths.append((tx, ty, p))

    for tx, ty, p in loaded_paths:
        with Image.open(p) as im:
            arr = np.asarray(im.convert("RGB"), dtype=np.uint8)
        ox = (tx - tx_min) * 256
        oy = (ty - ty_min) * 256
        canvas[oy : oy + 256, ox : ox + 256, :] = arr

    return ImageryMosaic(
        rgb=np.ascontiguousarray(canvas),
        zoom=zoom,
        tx_min=tx_min,
        ty_min=ty_min,
        layer=layer,
        tiles_loaded=len(loaded_paths),
        tile_sources=tuple({'z':zoom,'x':tx,'y':ty,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for tx,ty,p in sorted(loaded_paths)),
        missing_tiles=tuple(sorted(set(needed)-{(tx,ty) for tx,ty,_ in loaded_paths})),
    )
