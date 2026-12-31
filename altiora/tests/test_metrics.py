"""Offline analytic geometry, independent area quadrature, and edit invariants."""
from dataclasses import replace
import math
import unittest
import numpy as np
from altiora.dem import DEMGrid
from altiora.metrics import (TargetSector,wall_metrics,compute_metrics,destination,sightline_profile)
from altiora.peaks import Peak,Viewpoint
from altiora.article2_terrain import modify_meili,local_axes


class WallMetricsTests(unittest.TestCase):
    def test_rectangle_solid_angle_and_fragment_identity(self):
        x=np.arange(-9.5,10.,1.)
        r=wall_metrics(x,np.full(20,3.),np.full(20,13.))
        self.assertAlmostEqual(r['visible_width_deg'],20.)
        self.assertAlmostEqual(r['angular_area_deg2'],200.)
        self.assertAlmostEqual(r['solid_angle_sr'],math.radians(20)*(math.sin(math.radians(13))-math.sin(math.radians(3))))
        self.assertTrue(r['edge_censored'])
        top=np.full(20,13.);top[9:11]=2.
        r=wall_metrics(x,np.full(20,3.),top)
        self.assertEqual(r['fragments'],2)
        self.assertEqual(r['visible_width_deg'],18.)
        self.assertEqual(r['center_connected_width_deg'],0.)
        self.assertEqual(r['extent_deg'],20.)

    def test_raising_foreground_cannot_increase_wall(self):
        rng=np.random.default_rng(42);x=np.arange(-20,20,.25)
        f=rng.uniform(-4,10,len(x));t=rng.uniform(3,20,len(x))
        a=wall_metrics(x,f,t);b=wall_metrics(x,f+2,t)
        for k in ['visible_width_deg','angular_area_deg2','solid_angle_sr']:
            self.assertLessEqual(b[k],a[k])

    def test_floor_and_bad_inputs(self):
        r=wall_metrics([-1,0,1],[-10,-10,-10],[-1,-1,-1])
        self.assertEqual(r['angular_area_deg2'],0)
        with self.assertRaises(ValueError):wall_metrics([0,1,3],[0,0,0],[1,1,1])
        with self.assertRaises(ValueError):TargetSector(0,30,400,300)


class GeometryTests(unittest.TestCase):
    def setUp(self):
        # ~33 km eastward scene. A near ridge masks a deep valley; far peak at 20km.
        self.v=Viewpoint('synthetic','合成','synthetic',0.,0.,'p')
        h=np.zeros((201,1201),dtype='f4')+1000
        self.dem=DEMGrid(h,.03,-.01,.0003,.0003)
        t,s=local_axes(self.dem,self.v,90.)
        h[:]=1000+60*np.exp(-((t-2000)/450)**2)+3000*np.exp(-((t-20000)/1800)**2)
        h[:]-=800*np.exp(-((t-3952)/600)**2)
        self.dem=replace(self.dem,elev=h)
        la,lo=destination(0,0,90,20000)
        self.p=Peak('p','山','peak',float(la),float(lo),4100,'#000',100)

    def test_physical_peak_relief_and_independent_angle(self):
        r=compute_metrics(self.dem,self.v,self.p,TargetSector(90,5,13000,24000,1.))
        t=r['target'];d=r['distance_m'];h=t['dem_elev_m']-r['observer_eye_m']
        # Independent tangent geometry calculation, not another call to the metric.
        angle=math.atan((h-(1-.13)*d*d/(2*6371000))/d)
        self.assertAlmostEqual(r['summit_angle_deg'],math.degrees(angle))
        self.assertAlmostEqual(r['relief_m'],h)
        self.assertAlmostEqual(r['angle_reduced_height_m'],h*math.sin(angle))
        self.assertNotEqual(t['dem_elev_m'],t['nominal_elev_m'])
        profile=r['profile'];floor=profile['void_floor_m']
        a=np.array(profile['sightline_m']);z=np.array(profile['apparent_terrain_m']);x=np.array(profile['distance_m'])
        # Explicit independent trapezoid sum of geometric areas.
        numerator=sum((max(a[i]-z[i],0)+max(a[i+1]-z[i+1],0))*(x[i+1]-x[i])/2 for i in range(len(x)-1))
        denom=sum((a[i]+a[i+1]-2*floor)*(x[i+1]-x[i])/2 for i in range(len(x)-1))
        self.assertAlmostEqual(profile['void_fraction'],numerator/denom)
        self.assertTrue(0<=profile['void_fraction']<=1)

    def test_hidden_edit_changes_void_not_horizon_and_visible_control(self):
        args=(self.v,self.p.lat,self.p.lon,4000.)
        base=sightline_profile(self.dem,*args,step_m=10)
        x=np.array(base['distance_m']);eye=base['observer_eye_m']
        def horizon(p):return np.maximum.accumulate(np.arctan2(np.array(p['apparent_terrain_m'])[1:]-eye,x[1:]))
        for kind in ['hidden_fill','hidden_dig']:
            edited,_=modify_meili(self.dem,self.v,90,kind)
            p=sightline_profile(edited,*args,step_m=10)
            np.testing.assert_allclose(np.maximum(horizon(base),0),np.maximum(horizon(p),0),atol=1e-12)
            self.assertNotEqual(base['void_area_m2'],p['void_area_m2'])
        edited,_=modify_meili(self.dem,self.v,90,'visible_raise')
        p=sightline_profile(edited,*args,step_m=10)
        self.assertGreater(np.max(horizon(p)-horizon(base)),.001)

    def test_wings_preserve_center_and_foreground_with_bilinear_support(self):
        # wide grid includes both wing supports, so test has nonzero edited cells.
        h=np.full((801,1201),4500.,dtype='f4')
        dem=DEMGrid(h,.12,-.01,.0003,.0003)
        t,s=local_axes(dem,self.v,90.)
        before=dem.elev.copy()
        for kind in ['lower_wings','broaden_wings']:
            new,e=modify_meili(dem,self.v,90,kind)
            self.assertGreater(e['changed_cells'],0)
            self.assertTrue(e['protected_center_exact'])
            np.testing.assert_array_equal(new.elev[abs(s)<=700],before[abs(s)<=700])
            np.testing.assert_array_equal(new.elev[t<=14500],before[t<=14500])
            la,lo=destination(0,0,90,np.linspace(0,30000,301))
            for a,b in zip(la,lo):self.assertEqual(dem.sample_bilinear(a,b),new.sample_bilinear(a,b))
        np.testing.assert_array_equal(dem.elev,before)

    def test_half_fill_preserves_complete_above_eye_interpolation_cells(self):
        from scipy.ndimage import maximum_filter
        t,s=local_axes(self.dem,self.v,90.)
        before=self.dem.elev.copy()
        edited,record=modify_meili(self.dem,self.v,90.,'hidden_fill')
        protected=maximum_filter(before>=self.dem.sample_bilinear(0.,0.),size=3,mode='nearest')
        np.testing.assert_array_equal(edited.elev[protected],before[protected])
        self.assertGreater(record['changed_cells'],0)
        sector=TargetSector(90.,5.,13000.,24000.,1.)
        a=compute_metrics(self.dem,self.v,sector=sector)
        b=compute_metrics(edited,self.v,sector=sector)
        for k in ['foreground_deg','target_deg']:
            np.testing.assert_array_equal(np.maximum(a['skyline'][k],0.),np.maximum(b['skyline'][k],0.))

    def test_counterfactual_renderer_rejects_misaligned_sharpening_reference(self):
        from altiora.render3d import render_perspective_satellite,CameraSpec
        reference=replace(self.dem,lon_west=self.dem.lon_west+.0001)
        with self.assertRaisesRegex(ValueError,'identical grid coordinates'):
            render_perspective_satellite(self.dem,None,CameraSpec(0.,0.),
                                         mode='enhanced',enhancement_reference=reference)

    def test_same_named_bad_dem_cache_cannot_resign_its_own_hash(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from altiora.article2_compute import dem_sources
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'Copernicus_DSM_COG_10_N28_00_E098_00_DEM.tif'
            path.write_bytes(b'changed cached input')
            dem=DEMGrid(np.zeros((2,2),dtype='f4'),28.5,98.5,.0002,.0002)
            with patch('altiora.article2_compute.default_cache_dir',return_value=Path(temp)):
                with self.assertRaisesRegex(ValueError,'verified official object'):dem_sources(dem)

    def test_sector_only_and_missing_coverage_rejected(self):
        r=compute_metrics(self.dem,self.v,sector=TargetSector(90,3,13000,24000,1))
        self.assertNotIn('relief_m',r)
        with self.assertRaises(ValueError):compute_metrics(self.dem,self.v,sector=TargetSector(270,20,13000,24000,1))
        with self.assertRaises(ValueError):compute_metrics(self.dem,self.v,self.p,refraction_k=1)


if __name__=='__main__':unittest.main()
