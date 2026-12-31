"""Adversarial offline geometry for directional, visible intervening abyss."""
from dataclasses import replace
import unittest
import numpy as np
from numba import set_num_threads
from altiora.dem import DEMGrid
from altiora.metrics import compute_metrics, TargetSector, same_sector_abyss
from altiora.peaks import Viewpoint
from altiora.render3d import CameraSpec, render_perspective_satellite
from altiora.imagery import ImageryMosaic

set_num_threads(4)


class AbyssTests(unittest.TestCase):
    def setUp(self):
        self.v=Viewpoint('test','合成','test',0.,0.,'synthetic')
        self.sector=TargetSector(90,40,1500,3500,2)
        self.x=np.broadcast_to((np.arange(801)*.0001-.04)*111195,(801,801))
        self.z=1000-300*np.clip(self.x/500,0,1)+1800*np.exp(-((self.x-2600)/300)**2)
        self.dem=DEMGrid(self.z.astype('f4'),.04,-.04,.0001,.0001)

    def metric(self,dem):return compute_metrics(dem,self.v,sector=self.sector)

    def test_behind_observer_gorge_does_not_inflate_same_sector(self):
        a=self.metric(self.dem)
        changed=replace(self.dem,elev=np.where(self.x<-200,self.dem.elev-3000,self.dem.elev).astype('f4'))
        b=self.metric(changed)
        for k in a:
            if k.startswith('same_sector'):self.assertEqual(a[k],b[k])
        self.assertGreater(a['same_sector_valley_drop_m'],200)
        self.assertGreater(a['same_sector_max_plunge_deg'],10)
        self.assertAlmostEqual(a['same_sector_downward_area_deg2'],80*a['same_sector_mean_plunge_deg'])

    def test_hidden_bottom_dig_and_beyond_wall_do_not_change_visible_abyss(self):
        # Positive near ridge blocks a deep bottom, even though it is in the sector.
        z=self.z+600*np.exp(-((self.x-400)/100)**2)
        dem=replace(self.dem,elev=z.astype('f4'));a=self.metric(dem)
        edited=np.where(((self.x>800)&(self.x<1300))|(self.x>3000),z-3000,z)
        b=self.metric(replace(dem,elev=edited.astype('f4')))
        for k in a:
            if k.startswith('same_sector'):self.assertEqual(a[k],b[k])

    def test_no_exposed_positive_wall_means_no_intervening_abyss(self):
        z=1000-300*np.clip(self.x/500,0,1)
        r=self.metric(replace(self.dem,elev=z.astype('f4')))
        self.assertEqual(r['same_sector_valley_drop_m'],0)
        self.assertEqual(r['same_sector_downward_area_deg2'],0)

    def test_flat_floor_is_not_a_cliff_and_independent_quadrature(self):
        r=self.metric(replace(self.dem,elev=(self.z+300*np.clip(self.x/500,0,1)).astype('f4')))
        self.assertLess(r['same_sector_max_plunge_deg'],1.2)
        x=[-30,-10,10,30];d=[0,100,200,300];p=[0,5,10,15]
        a=same_sector_abyss(x,d,p)
        self.assertEqual(a['same_sector_valley_drop_m'],300)
        self.assertEqual(a['same_sector_downward_area_deg2'],600)
        self.assertEqual(a['same_sector_mean_plunge_deg'],7.5)
        with self.assertRaises(ValueError):same_sector_abyss(x,d,[0,-1,0,0])


class NearClipTests(unittest.TestCase):
    def test_zero_default_is_identical_and_clips_foreground_without_moving_skyline(self):
        x=np.broadcast_to((np.arange(401)*.00002-.002)*111320,(601,401))
        z=1000-100*np.clip((x-80)/80,0,1)+6*np.exp(-((x-45)/15)**2)+250*np.exp(-((x-600)/100)**2)
        dem=DEMGrid(z.astype('f4'),.006,-.002,.00002,.00002)
        image=ImageryMosaic(np.full((256,256,3),125,dtype='u1'),0,0,0,'synthetic',1)
        c=CameraSpec(0.,0.,azimuth_deg=90,pitch_deg=8,hfov_deg=55,width=40,height=32,max_dist_m=900)
        a=render_perspective_satellite(dem,image,c)
        b=render_perspective_satellite(dem,image,replace(c,near_clip_m=0.))
        np.testing.assert_array_equal(a.depth_m,b.depth_m)
        np.testing.assert_array_equal(a.image_rgb,b.image_rgb)
        clipped=render_perspective_satellite(dem,image,replace(c,near_clip_m=100.))
        foreground=np.isfinite(a.depth_m)&(a.depth_m<80)
        self.assertTrue(foreground.any())
        self.assertTrue(np.any(clipped.depth_m[foreground]>200))
        # Every real surviving intersection in this fixture is the far wall.
        # A hit at the clip radius would be an invented cylinder/cut face.
        self.assertGreater(float(np.nanmin(clipped.depth_m)),200.)
        far=np.isfinite(a.depth_m)&(a.depth_m>200)
        self.assertTrue(far.any())
        np.testing.assert_allclose(clipped.depth_m[far],a.depth_m[far],atol=1.)
        np.testing.assert_array_equal(np.isnan(clipped.depth_m),np.isnan(a.depth_m))
        for bad in [-1,float('nan'),float('inf'),900]:
            with self.assertRaises(ValueError):replace(c,near_clip_m=bad)


if __name__=='__main__':unittest.main()
