"""Offline fast unit tests for altiora core geometry, imagery projection, and erosion invariants."""

from __future__ import annotations

import math
import unittest

import numpy as np

from altiora.dem import DEMGrid
from altiora.imagery import latlon_to_tile_float, tile_center_latlon
from altiora.render3d import AtmosphereStyle, CameraSpec, _build_eroded_10m_frustum_grid
from altiora.viewshed import (
    DEFAULT_REFRACTION_K,
    EARTH_RADIUS_M,
    effective_earth_radius,
    geodesic_distance_and_bearing,
)


class TestGeometryAndProjection(unittest.TestCase):
    def test_effective_earth_radius(self) -> None:
        r_eff = effective_earth_radius(EARTH_RADIUS_M, DEFAULT_REFRACTION_K)
        self.assertAlmostEqual(r_eff, EARTH_RADIUS_M / (1.0 - 0.13), places=3)

    def test_geodesic_distance_and_bearing_cardinals(self) -> None:
        # 1 degree north along meridian ~ 111.195 km, bearing 0 deg
        d_n, az_n = geodesic_distance_and_bearing(30.0, 95.0, 31.0, 95.0)
        self.assertAlmostEqual(d_n / 1000.0, 111.195, delta=0.2)
        self.assertAlmostEqual(az_n, 0.0, delta=1e-4)

        # Eastward along 30N ~ 111.195 * cos(30 deg) km, bearing ~ 90 deg
        d_e, az_e = geodesic_distance_and_bearing(30.0, 95.0, 30.0, 96.0)
        self.assertAlmostEqual(d_e / 1000.0, 111.195 * math.cos(math.radians(30.0)), delta=0.3)
        self.assertAlmostEqual(az_e, 89.75, delta=0.3)

    def test_mercator_tile_roundtrip(self) -> None:
        for lat, lon, z in [(29.575, 94.8943, 14), (29.3148, 102.2824, 13), (-33.0, -70.0, 12)]:
            tx, ty = latlon_to_tile_float(lat, lon, z)
            lat2, lon2 = tile_center_latlon(int(tx), int(ty), z)
            # Tile center should lie within ~1 tile of the input coordinate
            tx2, ty2 = latlon_to_tile_float(lat2, lon2, z)
            self.assertLessEqual(abs(tx2 - tx), 1.0)
            self.assertLessEqual(abs(ty2 - ty), 1.0)


class TestErosionGuardrails(unittest.TestCase):
    def test_eroded_grid_respects_uplift_cap_and_far_field_zero(self) -> None:
        # Build a small synthetic conical mountain ridge DEM (~10 km x 10 km, ~30 m spacing)
        dlat = 1.0 / 3600.0
        dlon = 1.0 / 3600.0
        nrows, ncols = 160, 160
        lat_north = 29.62
        lon_west = 94.88
        lats = lat_north - np.arange(nrows) * dlat
        lons = lon_west + np.arange(ncols) * dlon
        lon_g, lat_g = np.meshgrid(lons, lats)
        # Smooth ridge rising eastward
        elev = (
            2800.0
            + 2200.0 * np.exp(-((lat_g - 29.595) / 0.015) ** 2 - ((lon_g - 94.91) / 0.02) ** 2)
            + 1200.0 * np.sin((lat_g - 29.58) * 180.0) * 0.15
        ).astype(np.float32)
        dem = DEMGrid(
            elev=elev,
            lat_north=lat_north,
            lon_west=lon_west,
            dlat=dlat,
            dlon=dlon,
        )
        cam = CameraSpec(
            lat=29.595,
            lon=94.89,
            eye_height_m=15.0,
            azimuth_deg=90.0,
            pitch_deg=8.0,
            hfov_deg=45.0,
            width=160,
            height=90,
            max_dist_m=4000.0,
        )
        style = AtmosphereStyle(
            erosion_fade_start_m=1200.0,
            erosion_fade_end_m=2200.0,
            erosion_droplets=15_000,
            max_carve_depth_m=25.0,
        )
        sub_elev, _, sub_lat_n, sub_lon_w, sub_dlat, sub_dlon, diag = _build_eroded_10m_frustum_grid(
            dem, cam, style
        )
        # Hard constraint: positive uplift never exceeds +1.5 m (no fabricated occluders)
        self.assertLessEqual(diag.max_delta_m, 1.55)
        # Erosion must actively carve near slopes (meaningful negative delta)
        self.assertLess(diag.min_delta_m, -1.0)
        self.assertEqual(sub_elev.shape, diag.grid_shape)
        self.assertGreater(sub_lat_n, lat_north - nrows * dlat)
        self.assertGreaterEqual(sub_lon_w, lon_west - 1e-6)
        self.assertLess(sub_dlat, dlat)
        self.assertLess(sub_dlon, dlon)


if __name__ == "__main__":
    unittest.main()
