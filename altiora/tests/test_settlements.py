"""Offline terrain phantoms and deterministic selection regression cases."""
import json,math,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from numba import set_num_threads
from altiora.settlements import horizon_batch,broad_metrics,pareto_indices,select_precision,aggregate,tile_identity
set_num_threads(4)


class SettlementTests(unittest.TestCase):
    def test_official_resolution_names(self):
        n,u=tile_identity(-1,36,90)
        self.assertIn('COG_30_S01',n);self.assertIn('dem-90m',u)
        self.assertIn('COG_10_N27',tile_identity(27,85,30)[0])

    def test_visible_ridge_blocks_higher_back_peak(self):
        # North ray: 1km ridge 500m high masks a 5km / 1500m mountain.
        z=np.zeros((241,241),np.float32);step=.0005;north=.06;west=-.06
        z[100:106,:]=500;z[28:34,:]=1500
        radii=np.arange(30.,5500.,30.)
        a=horizon_batch(z,north,west,step,step,np.array([[0.,0.]]),np.array([0.,90.]),radii)[0]
        self.assertGreater(a[0,0],20);self.assertLess(a[0,2],1)
        self.assertEqual(a[0,6],2.) # flat ground below +2m eye
        self.assertEqual(a[0,9],0)

    def test_missing_samples_fail_closed(self):
        z=np.zeros((10,10),np.float32)
        a=horizon_batch(z,.005,-.005,.001,.001,np.array([[0.,0.]]),np.arange(0.,360.,2.),np.array([30.,100000.]))[0]
        with self.assertRaisesRegex(ValueError,'Incomplete'):broad_metrics({},a,np.arange(0.,360.,2.))

    def test_circular_wall_sector(self):
        az=np.arange(0.,360.,2.);a=np.zeros((180,10));a[:,0]=1;a[:,1]=0
        a[np.r_[0:10,170:180],1]=10
        r=broad_metrics({},a,az)
        self.assertLess(min(r['primary_wall_bearing_deg'],360-r['primary_wall_bearing_deg']),45)
        self.assertEqual(r['wall']['visible_width_deg'],40)
        self.assertAlmostEqual(r['wall']['angular_area_deg2'],360.)

    @staticmethod
    def row(i,region='alps',v=1,pop=1000):
        return dict(geonameid=i,region=region,ascii_name=str(i),population=pop,relief_m=v,summit_angle_deg=v,angle_reduced_height_m=v,wall=dict(visible_width_deg=v,angular_area_deg2=v))

    def test_pareto_keeps_tradeoffs_and_ties(self):
        a=self.row(1,v=2);b=self.row(2,v=1);c=self.row(3,v=1);c['wall']['angular_area_deg2']=3
        self.assertEqual(pareto_indices([a,b,c,a]),[0,2,3])

    def test_incremental_frontier_matches_independent_pairwise_definition(self):
        rng=np.random.default_rng(5926);matrix=rng.integers(0,8,(200,5));rows=[]
        for i,x in enumerate(matrix):
            row=self.row(i);row.update(relief_m=int(x[0]),summit_angle_deg=int(x[1]),angle_reduced_height_m=int(x[2]));row['wall'].update(visible_width_deg=int(x[3]),angular_area_deg2=int(x[4]));rows.append(row)
        expected=[i for i,a in enumerate(matrix) if not any(all(b>=a) and any(b>a) for b in matrix)]
        self.assertEqual(pareto_indices(rows),expected)

    def test_selection_preserves_population_and_independent_extrema(self):
        rows=[self.row(i,v=i,pop=10000-i) for i in range(1,21)]
        s=select_precision(rows,10)
        self.assertEqual(len(s),10);ids={r['geonameid'] for r in s}
        self.assertTrue({1,2,20}<=ids)
        self.assertEqual(s,select_precision(rows,10))

    def test_population_is_catalog_sum_with_explicit_condition(self):
        a=self.row(1,v=1200,pop=10);b=self.row(2,v=1,pop=20)
        summaries=aggregate([a,b]);self.assertEqual(summaries,json.loads(json.dumps(summaries)))
        r=next(x for x in summaries if x['key']=='alps')
        self.assertEqual(r['catalog_population'],30);self.assertEqual(r['wall_condition_catalog_population'],10)


if __name__=='__main__':unittest.main()


class GalleryGuardTests(unittest.TestCase):
    def test_paths_and_offline_dependencies(self):
        from altiora.article3_check import local_path,Links
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)
            for bad in ('../outside.png','https://example.com/a.png','//example.com/a.png','%2e%2e/outside.png'):
                with self.assertRaises(ValueError):local_path(out,bad)
            self.assertEqual(local_path(out,'plate.png'),out.resolve()/'plate.png')
        for bad in ('<img src="https://example.com/a.jpg">','<img src="//example.com/a.jpg">','<script src="a.js"></script>','<iframe src="a.html">'):
            with self.assertRaises(ValueError):Links().feed(bad)


class ExactSurfaceTargetTests(unittest.TestCase):
    def test_zero_search_radius_preserves_supplied_surface_coordinate(self):
        from altiora.dem import DEMGrid
        from altiora.metrics import compute_metrics,TargetSector
        from altiora.peaks import Peak,Viewpoint
        z=np.zeros((101,101),np.float32);z[19,50]=1100;z[20,50]=1000
        d=DEMGrid(z,.05,-.05,.001,.001)
        v=Viewpoint('v','v','v',0,0,'p');peak=Peak('p','p','p',.03,0,1000,'black',0)
        result=compute_metrics(d,v,peak,TargetSector(0,5,1000,4500,1))
        self.assertEqual(result['target']['lat'],.03)
        self.assertEqual(result['target']['lon'],0)
        self.assertAlmostEqual(result['target']['dem_elev_m'],1000)


class TwoStagePipelineTests(unittest.TestCase):
    def test_precision_accepts_enriched_broad_record(self):
        from altiora.dem import DEMGrid
        from altiora.settlements import precision_scan
        import json
        dem=DEMGrid(np.zeros((601,601),np.float32),1.5,-1.5,.005,.005)
        row=dict(geonameid=1,region='alps',name='Phantom',ascii_name='Phantom',population=1000,lat=0.,lon=0.,country='XX')
        a=np.zeros((180,10));a[:,0]=-1;a[:,1]=-1
        enriched=broad_metrics(row,a,np.arange(0.,360.,2.))
        with tempfile.TemporaryDirectory() as d,patch('altiora.settlements.terrain',return_value=(dem,[])):
            results=precision_scan(Path(d),[enriched],1)
            self.assertEqual(len(results),1)
            self.assertEqual(results[0]['relief_m'],0)
            self.assertEqual(results[0]['wall']['visible_width_deg'],0)
            self.assertEqual(len(results[0]['skyline']['offset_deg']),320)
            self.assertEqual(json.loads((Path(d)/'pareto_frontier_glo30.json').read_text())['requested_count'],1)


class MissingHeightTests(unittest.TestCase):
    def test_scanner_does_not_convert_unknown_heights_to_sea(self):
        import tifffile
        from altiora.dem import _read_geotiff_tile
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'unknown.tif'
            tifffile.imwrite(p,np.array([[0,np.nan],[5,6]],np.float32),extratags=[(33550,'d',3,(.01,.01,0),False),(33922,'d',6,(0,0,0,1,2,0),False)])
            self.assertTrue(math.isnan(_read_geotiff_tile(p,preserve_invalid=True)[0][0,1]))


class InputTransportTests(unittest.TestCase):
    def test_truncated_range_retried_without_changing_identity(self):
        import http.client
        from unittest.mock import MagicMock
        from altiora.settlements import read_range
        first=MagicMock();first.__enter__.return_value=first;first.status=206;first.headers={'Content-Range':'bytes 0-3/100'};first.read.side_effect=http.client.IncompleteRead(b'ab',2)
        good=MagicMock();good.__enter__.return_value=good;good.status=206;good.headers={'Content-Range':'bytes 0-3/100'};good.read.return_value=b'abcd'
        with patch('altiora.settlements.urllib.request.urlopen',side_effect=[first,good]) as call,patch('altiora.settlements.time.sleep'):
            self.assertEqual(read_range('https://example.test/tile.tif',0,3,'pinned-etag'),b'abcd')
            self.assertEqual(call.call_count,2)
            self.assertEqual(call.call_args.args[0].get_header('If-match'),'pinned-etag')

    def test_wrong_range_cannot_be_accepted(self):
        from unittest.mock import MagicMock
        from altiora.settlements import read_range
        response=MagicMock();response.__enter__.return_value=response;response.status=206;response.headers={'Content-Range':'bytes 4-7/100'};response.read.return_value=b'abcd'
        with patch('altiora.settlements.urllib.request.urlopen',return_value=response):
            with self.assertRaisesRegex(ValueError,'identity'):read_range('https://example.test/tile.tif',0,3,'pin')


class RequiredDomainTests(unittest.TestCase):
    def test_tbilisi_excludes_unused_armenia_corner_but_keeps_required_tile(self):
        from altiora.settlements import precision_tiles
        required=precision_tiles(dict(lat=41.69143,lon=44.83412,primary_wall_bearing_deg=239.))
        self.assertNotIn((40,43),required)
        self.assertIn((40,44),required)
        self.assertIn((41,43),required)

    def test_missing_land_is_a_recorded_gap_without_substituting_sea(self):
        from altiora.settlements import precision_scan,MissingLandTile
        import json
        row=SettlementTests.row(1);row.update(name='Missing',lat=0.,lon=0.,primary_wall_bearing_deg=0.)
        with tempfile.TemporaryDirectory() as d,patch('altiora.settlements.terrain',side_effect=MissingLandTile('tile.tif','https://copernicus-dem-30m.s3.amazonaws.com/tile.tif')):
            self.assertEqual(precision_scan(Path(d),[row],1),[])
            p=json.loads((Path(d)/'pareto_frontier_glo30.json').read_text())
            self.assertTrue(p['complete']);self.assertEqual(p['completed_count'],0)
            self.assertEqual(len(p['coverage_gaps']),1)
