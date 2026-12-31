"""Offline regression checks for publication geometry and kit integrity."""
import tempfile
import unittest
from pathlib import Path
import numpy as np
from PIL import Image
from altiora.dem import DEMGrid
from altiora.render3d import (AtmosphereStyle, CameraSpec,
    _build_eroded_10m_frustum_grid, _sample_elev_dual, _sample_grid_ll)
from altiora.article1 import SCENES, file_record, write_preview
from altiora.peaks import VIEWPOINTS

class Article1Tests(unittest.TestCase):
    def test_exact_native_geometry_beyond_fade_even_between_grid_vertices(self):
        # A rough synthetic ridge makes cubic vs native-bilinear disagreement measurable.
        n=160; d=1/3600; rows,cols=np.mgrid[:n,:n]
        z=(2400+200*np.sin(rows*.33)+500*np.cos(cols*.21)+cols*7).astype(np.float32)
        dem=DEMGrid(z,29.62,94.88,d,d)
        cam=CameraSpec(29.60,94.89,azimuth_deg=90,max_dist_m=4000)
        st=AtmosphereStyle(erosion_fade_start_m=1200,erosion_fade_end_m=2200,erosion_droplets=1000)
        delta,ao,lat,lon,dy,dx,diag=_build_eroded_10m_frustum_grid(dem,cam,st)
        args=(dem.elev,n,n,dem.lat_north,dem.lon_west,d,d)
        fine=(True,delta,*delta.shape,lat,lon,dy,dx)
        for distance in [2200,2200.7,2208.4,2219.9,2250,2600,3200]:
            qlat=cam.lat+.23*d
            qlon=cam.lon+distance/(111320*np.cos(np.radians(cam.lat)))
            native=_sample_grid_ll(*args,qlat,qlon)
            actual=_sample_elev_dual(*args,*fine,qlat,qlon)
            self.assertEqual(actual,native,f'{distance} m changes far geometry')
        self.assertLess(diag.pixel_size_m,11)
        self.assertLess(delta.min(),-1)
        self.assertLessEqual(delta.max(),1.5)

    def test_scene_identities_and_sister_peak_fov(self):
        scenes={s[1]:s for s in SCENES}
        self.assertEqual(len(scenes),9)
        self.assertEqual(scenes['namcha_suosong'][3],scenes['nanga_fairy_meadows'][3])
        vp=VIEWPOINTS['namcha_suosong']
        self.assertEqual((vp.lat,vp.lon),(29.5750,94.8943))

    def test_offline_preview_escapes_attribution_and_records_file_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'photo.jpg'; Image.new('RGB',(12,8)).save(p)
            a=file_record(p,'photograph','山 < & >',author='A & B',license='CC BY 4.0',changes='原图')
            self.assertEqual(a['dimensions_px'],[12,8]);self.assertEqual(len(a['sha256']),64)
            write_preview(Path(tmp),{'assets':[a],'gaps':[]})
            text=(Path(tmp)/'preview.html').read_text()
            self.assertIn('src="photo.jpg"',text);self.assertIn('A &amp; B',text)
            self.assertNotIn('<script',text)

class DeliveryIdentityTests(unittest.TestCase):
    def test_checker_rejects_tampered_delivery(self):
        import json
        from altiora.article1_check import verify
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);p=out/'photo.jpg';Image.new('RGB',(12,8)).save(p)
            a=file_record(p,'photograph','山',author='Author',license='CC BY-SA 4.0')
            manifest={'assets':[a],'gaps':[]}
            (out/'manifest.json').write_text(json.dumps(manifest));write_preview(out,manifest)
            self.assertEqual(verify(out,False)['files_verified'],1)
            p.write_bytes(p.read_bytes()+b'changed')
            with self.assertRaisesRegex(ValueError,'SHA256 mismatch'):
                verify(out,False)

class FramingGuardTests(unittest.TestCase):
    def test_arrow_cannot_label_foreground_as_distant_peak(self):
        from types import SimpleNamespace
        from altiora.article1 import check_peak_framing
        from altiora.render3d import RenderResult
        c=CameraSpec(29.0,95.0,azimuth_deg=0,pitch_deg=20,hfov_deg=60,width=300,height=200)
        a=SimpleNamespace(summit_lat=29.05,summit_lon=95.0,dsm_summit_m=3000.)
        r=RenderResult(np.zeros((200,300,3),dtype=np.uint8),np.full((200,300),500,dtype=np.float32),c,1000.)
        with self.assertRaisesRegex(ValueError,'foreground'):
            check_peak_framing(r,a)
        self.assertEqual(check_peak_framing(r,a,allow_occluded=True)['status'],'occluded')
        r.depth_m[:]=6000
        self.assertGreater(check_peak_framing(r,a)['target_range_m'],5000)
