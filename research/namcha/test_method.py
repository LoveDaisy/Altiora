"""Small mechanism tests; run before accepting data-derived claims."""
import unittest
import numpy as np
from terrain import Terrain,forward,slope,R,image_extent
from compute import ray
from independent import check,validate_trials


class Artificial:
    summit=dict(lon=95.,lat=29.6,height_m=1000.)
    def __init__(self,ridge=False):self.ridge=ridge
    def sample(self,lon,lat):
        p1,p2=np.deg2rad(self.summit['lat']),np.deg2rad(lat)
        dl=np.deg2rad(np.asarray(lon)-self.summit['lon'])
        d=2*R*np.arcsin(np.sqrt(np.sin((p2-p1)/2)**2+np.cos(p1)*np.cos(p2)*np.sin(dl/2)**2))
        h=np.maximum(1000*(1-d/100),0)
        if self.ridge:h=np.maximum(h,np.maximum(1-abs(d-200)/40,0)*1200)
        return h


class Method(unittest.TestCase):
    def test_closed_window_real_coordinates_and_all_edges(self):
        from followup import closed_indices, BOUNDS
        # Integer arcseconds give an independent expected source lattice.
        # GLO/Skadi centre at (95,30); AW centre displaced by half a pixel.
        for shift,expected in [(0,([1224,1386],[126,306])),(.5,([1224,1385],[126,305]))]:
            x0=95+shift/3600;y0=30-shift/3600
            ix=closed_indices(x0,1/3600,3600,BOUNDS[0],BOUNDS[2])
            iy=closed_indices(y0,-1/3600,3600,BOUNDS[1],BOUNDS[3])
            self.assertEqual([int(iy[0]),int(iy[-1])],expected[0])
            self.assertEqual([int(ix[0]),int(ix[-1])],expected[1])
            self.assertEqual((len(iy),len(ix)),(163,181) if shift==0 else (162,180))
        # All four closed sides survive either sign of degree-coordinate noise.
        for spacing in [1/3600,-1/3600]:
            origin=95.035 if spacing>0 else 29.66
            lower,upper=sorted([origin+3*spacing,origin+7*spacing])
            for dl in [-1e-14,0,1e-14]:
                for du in [-1e-14,0,1e-14]:
                    np.testing.assert_array_equal(closed_indices(origin,spacing,12,lower+dl,upper+du),np.arange(3,8))
            # A genuinely off-lattice boundary must not be snapped.
            lower,upper=sorted([origin+3.001*spacing,origin+6.999*spacing])
            np.testing.assert_array_equal(closed_indices(origin,spacing,12,lower,upper),np.arange(4,7))

    def test_committed_window_has_four_closed_sides(self):
        import json,os
        from pathlib import Path
        p=Path(os.environ.get('NAMCHA_RESULTS',str(Path(__file__).parent/'results')))
        runs=json.loads((p/'source_mask_runs.json').read_text())
        self.assertEqual(runs['shape'],[163,181])
        x,y=runs['first_center'];dx,dy=runs['spacing']
        np.testing.assert_allclose([x,y,x+180*dx,y+162*dy],[95.035,29.660,95.085,29.615],atol=2e-14,rtol=0)

    def test_eastern_column_source_classes(self):
        import json,os
        from collections import Counter
        from pathlib import Path
        folder=Path(os.environ.get('NAMCHA_RESULTS',str(Path(__file__).parent/'results')))
        runs=json.loads((folder/'source_mask_runs.json').read_text())
        east=[]
        for row in runs['rows']:
            cells=[(flm,edm) for start,length,flm,edm in row for _ in range(length)]
            self.assertEqual(len(cells),181)
            east.append(cells[-1])
        self.assertEqual(east[:3],[(4,2)]*3)  # global rows1224..1226,col306
        self.assertEqual(east[3:],[(3,2)]*160)
        self.assertEqual(Counter(east),{(4,2):3,(3,2):160})
        counts=json.loads((folder/'followup.json').read_text())['glo_mask_window_counts']
        self.assertEqual(counts['FLM']['4'],157)
        self.assertEqual(counts['FLM']['7'],1031)

    def test_imshow_centres_including_decimated_last_sample(self):
        # Native dimensions deliberately not both multiples of the display stride.
        for rows,cols,step in [(163,181,1),(2701,3241,5),(12,14,5),(1,1,5)]:
            shape=(len(range(0,rows,step)),len(range(0,cols,step)))
            dx,dy=step/3600,-step/3600
            left,right,bottom,top=image_extent(95,30,dx,dy,shape)
            x=left+(np.arange(shape[1])+.5)*(right-left)/shape[1]
            y=top+(np.arange(shape[0])+.5)*(bottom-top)/shape[0]
            np.testing.assert_allclose(x,95+np.arange(0,cols,step)/3600,atol=1e-12,rtol=0)
            np.testing.assert_allclose(y,30-np.arange(0,rows,step)/3600,atol=1e-12,rtol=0)

    def test_ordered_trial_contract_all_four_scenarios_and_mutations(self):
        import copy,json,os
        from pathlib import Path
        p=Path(os.environ.get('NAMCHA_RESULTS',str(Path(__file__).parent/'results')))
        folders=[p,*sorted((p.parent/'scenarios').iterdir())]
        count=0;unchanged_aggregate_mutations=0
        for folder in folders:
            cases=json.loads((folder/'cases.json').read_text())
            independent=json.loads((folder/'independent.json').read_text())
            self.assertEqual(set(cases),set(independent))
            for name,c in cases.items():
                q=independent[name]
                self.assertTrue(validate_trials(c,q),str(folder/name))
                count+=len(c['stencil_trials'])
                mutations=[]
                bad=copy.deepcopy(q);bad['stencil_trials'][0]['visible']=not bad['stencil_trials'][0]['visible'];mutations.append(bad)
                bad=copy.deepcopy(q);bad['stencil_trials'][0]['lon']+=.001;mutations.append(bad)
                bad=copy.deepcopy(q);bad['stencil_trials'].pop();mutations.append(bad)
                if len(q['stencil_trials'])>=3:
                    # All-visible swaps used to pass the aggregate all() check.
                    bad=copy.deepcopy(q);bad['stencil_trials'][1],bad['stencil_trials'][2]=bad['stencil_trials'][2],bad['stencil_trials'][1];mutations.append(bad)
                    bad=copy.deepcopy(q);bad['stencil_trials'][1]['visible'],bad['stencil_trials'][2]['visible']=False,False;mutations.append(bad)
                if not c['stencil_pass']:
                    for i,trial in enumerate(q['stencil_trials']):
                        if trial['visible']:
                            bad=copy.deepcopy(q);bad['stencil_trials'][i]['visible']=False
                            self.assertEqual(all(v['visible'] for v in bad['stencil_trials']),all(v['visible'] for v in q['stencil_trials']))
                            mutations.append(bad);unchanged_aggregate_mutations+=1;break
                for bad in mutations:
                    with self.assertRaises(ValueError,msg=str(folder/name)):validate_trials(c,bad)
                if len(c['stencil_trials'])>=3:
                    bad=copy.deepcopy(c);bad['stencil_trials'][1],bad['stencil_trials'][2]=bad['stencil_trials'][2],bad['stencil_trials'][1]
                    with self.assertRaises(ValueError):validate_trials(bad,q)
        self.assertEqual(len(folders),4)
        self.assertGreater(count,100)
        self.assertGreater(unchanged_aggregate_mutations,0)

    def test_compressed_masks_and_candidate_support(self):
        import json,os
        from pathlib import Path
        p=Path(os.environ.get('NAMCHA_RESULTS',str(Path(__file__).parent/'results')))
        evidence=json.loads((p/'followup.json').read_text())
        runs=json.loads((p/'source_mask_runs.json').read_text())
        rows,cols=runs['shape'];masks={k:np.zeros((rows,cols),dtype=int) for k in ['FLM','EDM']}
        self.assertEqual(len(runs['rows']),rows)
        for r,row in enumerate(runs['rows']):
            end=0
            for start,length,flm,edm in row:
                self.assertEqual(start,end);self.assertGreater(length,0);end=start+length
                masks['FLM'][r,start:end]=flm;masks['EDM'][r,start:end]=edm
            self.assertEqual(end,cols)
        for k,a in masks.items():
            counts={str(int(v)):int(n) for v,n in zip(*np.unique(a,return_counts=True))}
            self.assertEqual(counts,evidence['glo_mask_window_counts'][k])
        lon0,lat0=runs['first_center'];dx,dy=runs['spacing']
        for point in evidence['named_points']:
            x=(point['lon']-lon0)/dx;y=(point['lat']-lat0)/dy
            x=round(x) if abs(x-round(x))<1e-7 else x
            y=round(y) if abs(y-round(y))<1e-7 else y
            c=int(np.floor(x));r=int(np.floor(y));x-=c;y-=r
            self.assertTrue(0<=r<rows-1 and 0<=c<cols-1)
            for k,a in masks.items():
                weights=np.array([[(1-x)*(1-y),x*(1-y)],[(1-x)*y,x*y]])
                self.assertEqual(np.unique(a[r:r+2,c:c+2][weights>1e-7]).tolist(),point['glo_support_masks'][k])
                if point['name']!='aw_max':
                    self.assertEqual(point['glo_support_masks'][k],[3] if k=='FLM' else [2])

    def test_bilinear_centres_and_plane(self):
        t=Terrain.__new__(Terrain);t.a=np.array([[10.,20.,30.],[30.,40.,50.],[50.,60.,70.]])
        t.lon0=95.;t.lat0=30.;t.dx=.01;t.dy=-.01
        self.assertAlmostEqual(float(t.sample(95.005,29.995)),25.)
        self.assertAlmostEqual(float(t.sample(95.01,29.99)),40.)
        with self.assertRaises(ValueError):t.sample(94.9,30.)

    def test_near_peak_blocker_is_not_silently_removed(self):
        t=Artificial(True);lo,la=forward(95.,29.6,100.,30000.)
        r,_=ray(t,float(lo),float(la),step=1.)
        legacy,_=ray(t,float(lo),float(la),step=1.,ignore=500.)
        self.assertFalse(r['visible']);self.assertTrue(legacy['visible'])
        self.assertLess(r['bottleneck_from_peak_m'],500)

    def test_no_ridge_visible_reciprocal_geometry(self):
        t=Artificial();lo,la=forward(95.,29.6,270.,10000.)
        r,_=ray(t,float(lo),float(la),step=1.)
        self.assertTrue(r['visible']);self.assertAlmostEqual(r['distance_m'],10000.,places=5)
        self.assertGreater(slope(10000,2,1000,.13),slope(10000,2,1000,0))

    def test_perturbed_target_drop_identity_and_unique_endpoint(self):
        t=Artificial();lo,la=forward(95.,29.6,270.,10000.)
        for delta in [-20.,20.,427.1142578125]:
            r,(d,_,_)=ray(t,float(lo),float(la),step=1.,peak_delta=delta)
            self.assertAlmostEqual(r['drop_m']+r['ground_m'],1000.+delta,places=8)
            self.assertTrue(np.all(np.diff(d)>1e-5))
            self.assertEqual(int(np.sum(abs(d-r['distance_m'])<1e-5)),1)

    def test_all_artifact_contracts(self):
        import csv,json,math,os
        from pathlib import Path
        primary=Path(os.environ.get('NAMCHA_RESULTS',str(Path(__file__).parent/'results')))
        folders=[primary,*sorted((primary.parent/'scenarios').iterdir())]
        sensitivity_count=0
        for folder in folders:
            height=json.loads((folder/'manifest.json').read_text())['summit']['height_m']
            cases=json.loads((folder/'cases.json').read_text())
            for name,c in cases.items():
                for row in c['target_height_sensitivity']:
                    self.assertAlmostEqual(row['drop_m'],height+row['peak_delta_m']-row['ground_m'],places=7)
                    sensitivity_count+=1
                with open(folder/(name+'_profile.csv'),newline='') as f:
                    d=[float(row['from_peak_m']) for row in csv.DictReader(f)]
                self.assertTrue(all(b>a for a,b in zip(d,d[1:])),str(folder/name))
                self.assertAlmostEqual(d[-1],c['distance_m'],places=3)
        self.assertEqual(sensitivity_count,111)

    def test_stability_csv_contract(self):
        import csv,math,os
        from pathlib import Path
        primary=Path(os.environ.get('NAMCHA_RESULTS',str(Path(__file__).parent/'results')))
        with open(primary/'stability_samples.csv',newline='') as f:
            rows=list(csv.reader(f))
        self.assertEqual(rows[0],['case','from_observer_m','terrain_m','los_clearance_m'])
        groups={}
        for row in rows[1:]:
            self.assertEqual(len(row),4)
            x,h,clear=map(float,row[1:])
            self.assertTrue(all(map(math.isfinite,[x,h,clear])))
            self.assertTrue(0<=x<=400);self.assertGreater(h,0)
            groups.setdefault(row[0],[]).append(clear)
        self.assertEqual(len(groups),4)
        self.assertLess(min(groups['max_line north 30m, 1m eye']),0)
        self.assertGreaterEqual(min(groups['max_line centre, 1m eye']),0)
        self.assertGreaterEqual(min(groups['max_stencil north 30m, 1m eye']),0)
        self.assertGreaterEqual(min(groups['max_stencil centre, 1m eye']),0)

    def test_ecef_independent_flat_surface(self):
        class Flat:
            def heights(self,lon,lat):return np.zeros_like(np.asarray(lon),dtype=float)
        q=check(Flat(),dict(lon=95.,lat=29.6,height_m=1000.),95.1,29.6,step=10.)
        self.assertTrue(q['visible']);self.assertGreater(q['target_elevation_deg'],0)

    def test_native_grid_alignment_real_data(self):
        import os
        if not os.environ.get('NAMCHA_CACHE'):self.skipTest('set NAMCHA_CACHE for input grid check')
        from independent import Native
        t=Terrain(os.environ['NAMCHA_CACHE']);native=Native(os.environ['NAMCHA_CACHE'])
        lo=t.lon0+np.arange(0,t.a.shape[1]-1,73)*t.dx
        la=t.lat0+np.arange(len(lo))*t.dy*31
        la=np.maximum(la,t.lat0+(t.a.shape[0]-2)*t.dy)
        self.assertLess(float(np.max(abs(t.sample(lo,la)-native.heights(lo,la)))),.001)
        self.assertAlmostEqual(t.summit['height_m'],float(native.heights(t.summit['lon'],t.summit['lat'])),places=5)

    def test_real_result_invariants(self):
        import json
        from pathlib import Path
        import os
        p=Path(os.environ.get('NAMCHA_RESULTS',str(Path(__file__).parent/'results')))
        if not (p/'curves.json').exists():self.skipTest('no committed result set in this location')
        cs=json.loads((p/'curves.json').read_text());last={k:-np.inf for k in ['line','stencil']}
        for c in cs:
            for k in last:
                r=c['radius_'+k]
                if r:
                    self.assertGreaterEqual(r['drop_m'],last[k]);last[k]=r['drop_m']
                v=c[k]
                if v:
                    self.assertTrue(v['visible'])
                    self.assertGreaterEqual(v['distance_m']+1e-5,c['band_start_km']*1000)
                    self.assertLessEqual(v['distance_m'],c['band_end_km']*1000+1e-5)
            if c['line'] and c['stencil']:
                self.assertLessEqual(c['stencil']['drop_m'],c['line']['drop_m']+1e-6)
        independent=json.loads((p/'independent.json').read_text())
        for v in independent.values():
            self.assertTrue(v['agreement']);self.assertTrue(v['stencil_agreement'])
            self.assertLess(abs(v['source_height_difference_m']),.001)

if __name__=='__main__':unittest.main()
