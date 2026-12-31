"""Small analytic and retained-evidence checks, runnable without downloading DEM."""
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import unittest
import numpy as np
from terrain import R, Terrain, angle, foreground_height_tests
from independent import TO_LLH, TO_XYZ, chord_check

ROOT = Path(os.environ.get("GONGGA_EVIDENCE_DIR", Path(__file__).parent))


class Geometry(unittest.TestCase):
    def test_flat_and_curvature(self):
        self.assertAlmostEqual(float(angle(50000, 7508.9, 1308.9, flat=True)),
                               np.degrees(np.arctan(6200/50000)), places=10)
        # Equal-height points on an exact sphere subtend -s/(2R) at the observer.
        for s in (100, 50000):
            self.assertAlmostEqual(float(angle(s, 0, 0, k=0)), -np.degrees(s/(2*R)), places=7)
        a = [float(angle(50000, 7508.9, 1310.9, k=k)) for k in (0, .13, .25)]
        self.assertTrue(a[0] < a[1] < a[2])

    def test_pixel_centres_and_seam(self):
        dem=Terrain.__new__(Terrain)
        dem.a=np.tile(np.arange(7200,dtype=float),(2,1))
        self.assertAlmostEqual(float(dem.sample(102,30)),3600,places=7)
        self.assertAlmostEqual(float(dem.sample(101+3599.5/3600,30-.5/3600)),3599.5,places=7)
        with self.assertRaises(ValueError):dem.sample(100.99,29.9)

    def test_ecef_roundtrip(self):
        llh = (102.2, 29.3, 1500)
        self.assertTrue(np.allclose(TO_LLH.transform(*TO_XYZ.transform(*llh)), llh, atol=1e-6, rtol=0))

    def test_ecef_minima_locations(self):
        class Surface:
            def sample(self, lon, lat, nearest=False):
                if np.ndim(lon)==0:return 0.
                self.lon,self.lat=np.asarray(lon),np.asarray(lat)
                z=np.zeros(len(lon));z[0]=1e6;z[10]=1e5
                return z
        dem=Surface()
        obs=dict(lon=0,lat=0,eye_m=2)
        target=dict(lon=.002,lat=0,height_m=100)
        r=chord_check(dem,obs,target,step=5)
        p=np.array(TO_XYZ.transform(0,0,2))
        q=np.array(TO_XYZ.transform(.002,0,100))
        for prefix,index,surface_height,value_key in [('',0,1e6,'min_clearance_m'),
                ('min_30m_inset_',10,1e5,'min_clearance_30m_inset_m')]:
            fraction=(index+1)/(r['chord_samples']+1)
            fraction_key='at_fraction' if not prefix else prefix+'at_fraction'
            lon_key='min_lon' if not prefix else prefix+'lon'
            lat_key='min_lat' if not prefix else prefix+'lat'
            self.assertAlmostEqual(r[fraction_key],fraction)
            self.assertAlmostEqual(r[lon_key],dem.lon[index])
            self.assertAlmostEqual(r[lat_key],dem.lat[index])
            height=TO_LLH.transform(*(p+(q-p)*fraction))[2]
            self.assertAlmostEqual(r[value_key],height-surface_height,places=6)

    def test_synthetic_foreground_definition(self):
        # A summit's continuous rising flank approaches the summit angle.
        # This must not force the reported foreground exposure to zero.
        d = np.array([10000, 20000, 49000, 49999])
        el = np.array([4, 5, 6.9, 6.99999])
        summit = 7
        self.assertLess(summit-max(el), .001)
        self.assertEqual(summit-max(el[d < 45000]), 2)


class Evidence(unittest.TestCase):
    @unittest.skipUnless((ROOT/'results.json').exists(), 'run analysis first')
    def test_foreground_height_perturbations(self):
        result=json.loads((ROOT/'results.json').read_text())
        for case in result['cases']:
            a=np.genfromtxt(ROOT/'profiles'/f"{case['id']}.csv.gz",delimiter=',',names=True)
            values=foreground_height_tests(a['distance_m'],a['terrain_m'],
                case['ground_m']+case['eye_m'],case['summit_elevation_deg'])
            self.assertAlmostEqual(values['0'],case['foreground_margin_deg']*60,places=7)
            # Independent oracle: modify only >=100 m; compare ALL foreground stations.
            stations=[(d,z) for d,z in zip(a['distance_m'],a['terrain_m'])
                      if 0<d<case['distance_m']-5000]
            ordered=[]
            for dz in (-30,-10,0,10,30):
                top=max(float(angle(d,z+(dz if d>=100 else 0),
                         case['ground_m']+case['eye_m'])) for d,z in stations)
                expected=(case['summit_elevation_deg']-top)*60
                self.assertAlmostEqual(values[str(dz)],expected,places=7)
                if dz != 0 or '0' in case['foreground_height_tests']:
                    self.assertAlmostEqual(case['foreground_height_tests'][str(dz)],expected,places=7)
                ordered.append(values[str(dz)])
            self.assertTrue(np.all(np.diff(ordered)<=1e-8))
            if case['id']=='B':
                for value in ordered:
                    self.assertAlmostEqual(value,case['foreground_margin_deg']*60,places=7)

    @unittest.skipUnless((ROOT/'search.csv.gz').exists(), 'run search first')
    def test_search_counts_and_provenance(self):
        with gzip.open(ROOT/'search.csv.gz','rt') as f:rows=list(csv.DictReader(f))
        summary=json.loads((ROOT/'search-summary.json').read_text())
        self.assertEqual(len(rows),summary['grid_points'])
        valid=[r for r in rows if r['evaluated']=='True']
        near=[r for r in valid if abs(float(r['height_difference_m'])-6200)<=100]
        vis=[r for r in near if float(r['strict_margin_deg'])>0]
        small=[r for r in vis if 0<float(r['foreground_margin_deg'])<=.25]
        joint=[r for r in small if 48000<=float(r['distance_m'])<=52000]
        for rs,key in [(valid,'evaluated'),(near,'near_6200'),(vis,'near_6200_visible'),
                       (small,'near_6200_small'),(joint,'joint_48_52km_count')]:
            self.assertEqual(len(rs),summary[key])
        with (ROOT/'refined-candidates.csv').open() as f:refined=list(csv.DictReader(f))
        survivors=[r for r in refined if float(r['strict_margin_deg'])>0 and 0<float(r['foreground_margin_deg'])<=.25]
        tight=[r for r in survivors if 48000<=float(r['distance_m'])<=52000]
        self.assertEqual(len(refined),len(small))
        self.assertEqual(len(survivors),summary['refined_survivors'])
        self.assertEqual(len(tight),summary['refined_joint_48_52km_count'])
        run=json.loads((ROOT/'run.json').read_text())
        with gzip.open(ROOT/'search.csv.gz','rb') as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(),run['search_file_sha256'])

    @unittest.skipUnless((ROOT/'results.json').exists(), 'run analysis first')
    def test_profiles_and_independent_results(self):
        result = json.loads((ROOT/'results.json').read_text())
        for case in result['cases']:
            a = np.genfromtxt(ROOT/'profiles'/f"{case['id']}.csv.gz", delimiter=',', names=True)
            self.assertTrue(np.all(np.diff(a['distance_m']) > 0))
            self.assertTrue(np.all(np.isfinite(a['terrain_m'])))
            self.assertAlmostEqual(a['distance_m'][-1], case['distance_m'], places=4)
            interior = (a['distance_m'] > 0) & (a['distance_m'] < a['distance_m'][-1])
            margin = case['summit_elevation_deg']-np.max(a['terrain_elevation_deg'][interior])
            self.assertAlmostEqual(margin,case['strict_margin_deg'], places=7)
            fg = interior & (a['distance_m'] < a['distance_m'][-1]-5000)
            self.assertAlmostEqual(case['foreground_margin_deg'],
                                   case['summit_elevation_deg']-np.max(a['terrain_elevation_deg'][fg]), places=7)
            ecef = case['ecef']
            self.assertEqual(ecef['any_blocked'], case['geometric']['strict_margin_deg'] < 0)
            self.assertLess(abs(ecef['summit_elevation_deg']-case['geometric']['summit_elevation_deg']), .002)

if __name__ == '__main__':
    unittest.main(verbosity=2)
