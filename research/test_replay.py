"""Counterexamples for the read-only consumer, with no raster/browser packages."""
import copy
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
import replay


class Replay(unittest.TestCase):
    def fixture(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        shutil.copytree(replay.ROOT/'research', root/'research')
        return root

    def mutate(self, root, name, change):
        path = root/'research'/name
        data = json.loads(path.read_text())
        change(data)
        path.write_text(json.dumps(data))

    def test_delivered_tables(self):
        # Full check is also run separately on an exported clean checkout.
        for name in ['hidden','saddle','gongga','namcha']:
            with self.subTest(group=name):replay.CHECKS[name](replay.ROOT)

    def test_gongga_changed_profile_height(self):
        root = self.fixture()
        path = root/'research/gongga/profiles/A.csv.gz'
        with gzip.open(path,'rt') as stream:lines = stream.readlines()
        row = lines[50].strip().split(',')
        row[3] = str(float(row[3])+10)
        lines[50] = ','.join(row)+'\n'
        with gzip.open(path,'wt') as stream:stream.writelines(lines)
        with self.assertRaisesRegex(ValueError,'A terrain angle at'):replay.gongga(root)

    def test_gongga_preserved_extrema_do_not_replace_station_coverage(self):
        original = replay.table
        def sparse(path):
            rows = original(path)
            if path.name=='C.csv.gz':return [rows[i] for i in [0,291,len(rows)-1]]
            return rows
        with patch.object(replay,'table',side_effect=sparse):
            with self.assertRaisesRegex(ValueError,'C station coverage'):replay.gongga(replay.ROOT)

    def test_namcha_preserved_minimum_does_not_replace_station_coverage(self):
        original = replay.table
        def sparse(path):
            rows = original(path)
            if path.name=='max_line_profile.csv':return [rows[0],rows[-1]]
            return rows
        with patch.object(replay,'table',side_effect=sparse):
            with self.assertRaisesRegex(ValueError,'max_line station coverage'):replay.namcha(replay.ROOT)

    def test_gongga_zero_candidate_is_not_a_survivor(self):
        self.assertFalse(replay.strictly_clear(0))
        original = replay.table
        def zero(path):
            rows = original(path)
            if path.name=='refined-candidates.csv':
                row = next(r for r in rows if float(r['east_m'])==800 and float(r['north_m'])==-3000)
                row['strict_margin_deg'] = '0'
            return rows
        with patch.object(replay,'table',side_effect=zero):
            with self.assertRaisesRegex(ValueError,'18 -> 13'):replay.gongga(replay.ROOT)

    def test_gongga_refined_members_not_only_counts(self):
        original = replay.table
        for mode in ['one-duplicate','two-points','replacement','coordinate-drift','relabeled-duplicate','missing']:
            def changed(path):
                rows = original(path)
                if path.name=='refined-candidates.csv':
                    if mode=='one-duplicate':rows[1]=copy.deepcopy(rows[0])
                    elif mode=='two-points':
                        good=next(r for r in rows if float(r['strict_margin_deg'])>0 and 0<float(r['foreground_margin_deg'])<=.25)
                        bad=next(r for r in rows if float(r['strict_margin_deg'])<0)
                        rows=[copy.deepcopy(good) for _ in range(13)]+[copy.deepcopy(bad) for _ in range(5)]
                    elif mode=='replacement':rows[0]['east_m']='10000'
                    elif mode=='coordinate-drift':rows[0]['lon']=str(float(rows[0]['lon'])+.001)
                    elif mode=='relabeled-duplicate':
                        identity={k:rows[1][k] for k in ['east_m','north_m']}
                        rows[1]=copy.deepcopy(rows[0]);rows[1].update(identity)
                    else:del rows[0]
                return rows
            with self.subTest(mode=mode),patch.object(replay,'table',side_effect=changed):
                with self.assertRaisesRegex(ValueError,'refined (identity|coverage)'):replay.gongga(replay.ROOT)

    def test_gongga_refined_pairing_is_order_independent(self):
        original = replay.table
        def reordered(path):
            rows=original(path)
            return rows[::-1] if path.name=='refined-candidates.csv' else rows
        with patch.object(replay,'table',side_effect=reordered):
            result=replay.gongga(replay.ROOT)
        self.assertEqual(result['paired_refined_candidates'],18)
        self.assertEqual(result['refined_survivors'],13)

    def test_namcha_north_counterexample_cannot_be_centre_failure(self):
        root = self.fixture()
        for file in ['cases.json','independent.json']:
            def changed(data):
                data['max_line']['stencil_trials']=data['max_line']['stencil_trials'][:1]
                centre=data['max_line']['stencil_trials'][0]
                centre.update(visible=False,min_clearance_m=-1)
                if file=='independent.json':centre.update(primary_visible=False)
            self.mutate(root,'namcha/results/'+file,changed)
        with self.assertRaisesRegex(ValueError,'centre clear / north blocked'):replay.namcha(root)

    def test_profile_single_station_removed_or_shifted(self):
        original = replay.table
        for group,filename,column in [('gongga','C.csv.gz','distance_m'),
                                      ('namcha','max_line_profile.csv','from_peak_m')]:
            for mode in ['missing','shifted']:
                def changed(path):
                    rows = original(path)
                    if path.name==filename:
                        middle = len(rows)//2
                        if mode=='missing':del rows[middle]
                        else:rows[middle][column]=str(float(rows[middle][column])+.1)
                    return rows
                with self.subTest(group=group,mode=mode),patch.object(replay,'table',side_effect=changed):
                    with self.assertRaisesRegex(ValueError,'station coverage'):replay.CHECKS[group](replay.ROOT)

    def test_gongga_point_is_not_visible_body(self):
        root = self.fixture()
        self.mutate(root,'gongga/results.json',lambda d:d['cases'][0]['dem_target'].update(strict_margin_deg=.1))
        with self.assertRaisesRegex(ValueError,'DSM summit visibility'):replay.gongga(root)

    def test_namcha_perturbed_relief_cannot_use_old_height(self):
        root = self.fixture()
        def bad(data):data['max_line']['target_height_sensitivity'][0]['drop_m'] = data['max_line']['drop_m']
        self.mutate(root,'namcha/results/cases.json',bad)
        with self.assertRaisesRegex(ValueError,'perturbed relief'):replay.namcha(root)

    def test_namcha_vector_order_despite_same_aggregate(self):
        root = self.fixture()
        def bad(data):
            trials = data['max_stencil']['stencil_trials']
            self.assertTrue(all(t['visible'] for t in trials))
            trials[1],trials[2] = trials[2],trials[1]
            self.assertTrue(all(t['visible'] for t in trials))
        self.mutate(root,'namcha/results/independent.json',bad)
        with self.assertRaisesRegex(ValueError,'stencil direction/order'):replay.namcha(root)

    def test_namcha_changed_profile_minimum(self):
        root = self.fixture()
        path = root/'research/namcha/results/max_line_profile.csv'
        lines = path.read_text().splitlines()
        row = lines[1].split(',');row[2] = '-50';lines[1] = ','.join(row)
        path.write_text('\n'.join(lines)+'\n')
        with self.assertRaisesRegex(ValueError,'per-station spherical clearance'):replay.namcha(root)

    def test_namcha_curve_distance_domains(self):
        for key in ['line','stencil','radius_line','radius_stencil']:
            root = self.fixture()
            def bad(data):data[31][key]['distance_m'] = 1234 if key in ['line','stencil'] else 34000
            self.mutate(root,'namcha/results/curves.json',bad)
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError,'(distance domain|spherical distance)'):replay.namcha(root)

    def test_namcha_maximum_single_field_pairing(self):
        for kind in ['line','stencil']:
            for field, delta in [('distance_m',1),('lon',.001),('lat',.001)]:
                root = self.fixture()
                def bad(data):
                    best = max((b[kind] for b in data),key=lambda c:c['drop_m'])
                    old = best[field]
                    best[field] += delta
                    # Keep cumulative copies consistent to reach final case pairing.
                    for band in data:
                        if band['radius_'+kind]['drop_m']==best['drop_m']:
                            band['radius_'+kind][field] = old+delta
                self.mutate(root,'namcha/results/curves.json',bad)
                with self.subTest(kind=kind,field=field):
                    with self.assertRaisesRegex(ValueError,'(spherical distance|'+kind+' sampled maximum '+field+')'):replay.namcha(root)

    def test_namcha_wrong_scenario_tables_with_correct_manifest(self):
        root = self.fixture()
        source = root/'research/namcha/scenarios/geonames7782'
        target = root/'research/namcha/scenarios/wiki7782'
        for path in source.iterdir():
            if path.name!='manifest.json':shutil.copy2(path,target/path.name)
        with self.assertRaisesRegex(ValueError,'(case coverage|spherical distance)'):replay.namcha(root)

    def test_namcha_endpoint_identity(self):
        for field,value in [('lon',0),('lat',0),('height_m',7782),('endpoint_scenario','wiki7782')]:
            root = self.fixture()
            self.mutate(root,'namcha/results/manifest.json',lambda d:d['summit'].update({field:value}))
            with self.subTest(field=field):
                with self.assertRaisesRegex(ValueError,'endpoint'):replay.namcha(root)

    def test_namcha_wrong_endpoint_with_preserved_members(self):
        root = self.fixture()
        # Only replace shared max_line and its profile/independent record; all
        # wiki membership and its correct manifest remain to isolate geometry.
        source = root/'research/namcha/scenarios/geonames7782'
        target = root/'research/namcha/scenarios/wiki7782'
        for file in ['cases.json','independent.json']:
            record=json.loads((source/file).read_text())['max_line']
            self.mutate(root,'namcha/scenarios/wiki7782/'+file,lambda d:d.update(max_line=record))
        shutil.copy2(source/'max_line_profile.csv',target/'max_line_profile.csv')
        with self.assertRaisesRegex(ValueError,'wiki7782/max_line spherical distance'):replay.namcha(root)

    def test_namcha_case_and_independent_coverage(self):
        for file in ['cases.json','independent.json']:
            root = self.fixture()
            self.mutate(root,'namcha/results/'+file,lambda d:d.pop('west_8_12km'))
            with self.assertRaisesRegex(ValueError,'case coverage'):replay.namcha(root)

    def test_namcha_trial_position_drift(self):
        root = self.fixture()
        for file in ['cases.json','independent.json']:
            self.mutate(root,'namcha/results/'+file,
                        lambda d:d['max_stencil']['stencil_trials'][1].update(lon=95.4))
        with self.assertRaisesRegex(ValueError,'(spherical distance|trial offset)'):replay.namcha(root)

    def test_namcha_duplicate_json_case(self):
        root = self.fixture()
        path = root/'research/namcha/results/cases.json'
        text = path.read_text()
        path.write_text('{"max_line": {},'+text[1:])
        with self.assertRaisesRegex(ValueError,'duplicate JSON member max_line'):replay.namcha(root)

    def test_namcha_missing_height_trials(self):
        root = self.fixture()
        self.mutate(root,'namcha/results/cases.json',lambda d:d['max_line'].update(target_height_sensitivity=[]))
        with self.assertRaisesRegex(ValueError,'target-height trial coverage'):replay.namcha(root)

    def test_masks_required_members(self):
        for mode in ['empty','missing','duplicate']:
            root = self.fixture()
            def bad(d):
                if mode=='empty':d['named_points']=[]
                elif mode=='missing':d['named_points']=[p for p in d['named_points'] if p['name']!='peakwiki']
                else:d['named_points'].append(copy.deepcopy(d['named_points'][0]))
            self.mutate(root,'namcha/results/followup.json',bad)
            with self.subTest(mode=mode),patch.object(replay,'run_json',return_value={}):
                with self.assertRaisesRegex(ValueError,'named-point coverage'):replay.masks(root)

    def test_masks_position_and_grid_drift(self):
        for mode in ['point','swapped-points','negative-index','spacing','shape']:
            root = self.fixture()
            if mode=='swapped-points':
                def swap(d):
                    a,b=d['named_points'][:2]
                    for key in ['lon','lat']:a[key],b[key]=b[key],a[key]
                self.mutate(root,'namcha/results/followup.json',swap)
            elif mode=='point':
                self.mutate(root,'namcha/results/followup.json',lambda d:d['named_points'][0].update(lon=95.0))
            else:
                def bad(d):
                    if mode=='negative-index':d['first_center'][0]+=1
                    elif mode=='spacing':d['spacing'][0]*=2
                    else:d['shape'][1]-=1
                self.mutate(root,'namcha/results/source_mask_runs.json',bad)
            with self.subTest(mode=mode),patch.object(replay,'run_json',return_value={}):
                with self.assertRaisesRegex(ValueError,'(mask position|mask grid)'):replay.masks(root)

    def test_gongga_missing_or_duplicate_case(self):
        for ids in [['A'],['A','B','C','C']]:
            root = self.fixture()
            def bad(data):
                cases = {c['id']:c for c in data['cases']}
                data['cases'] = [cases[id] for id in ids]
            self.mutate(root,'gongga/results.json',bad)
            with self.assertRaisesRegex(ValueError,'A/B/C/D'):replay.gongga(root)

    def test_namcha_missing_stencil_maximum(self):
        root = self.fixture()
        self.mutate(root,'namcha/results/cases.json',lambda data:data.pop('max_stencil'))
        with self.assertRaisesRegex(ValueError,'required maximum cases'):replay.namcha(root)

    def test_namcha_line_cannot_replace_stencil_maximum(self):
        root = self.fixture()
        def bad(data):data[31]['stencil'] = copy.deepcopy(data[31]['line'])
        self.mutate(root,'namcha/results/curves.json',bad)
        with self.assertRaisesRegex(ValueError,'stencil.*(cumulative|sampled maximum)'):replay.namcha(root)

    def test_namcha_max_stencil_requires_all_nine_trials(self):
        for count in [0,8]:
            root = self.fixture()
            self.mutate(root,'namcha/results/cases.json',
                        lambda data:data['max_stencil'].update(stencil_trials=data['max_stencil']['stencil_trials'][:count]))
            self.mutate(root,'namcha/results/independent.json',
                        lambda data:data['max_stencil'].update(stencil_trials=data['max_stencil']['stencil_trials'][:count]))
            with self.subTest(count=count):
                with self.assertRaisesRegex(ValueError,'nine passing trials'):replay.namcha(root)

    def test_namcha_cumulative_extrema_pairing(self):
        for kind in ['line','stencil']:
            for field,value in [('distance_m',1234),('lon',95.0),('lat',29.0)]:
                root = self.fixture()
                self.mutate(root,'namcha/results/curves.json',
                            lambda data:data[-1]['radius_'+kind].update({field:value}))
                with self.subTest(kind=kind,field=field):
                    with self.assertRaisesRegex(ValueError,'(spherical distance|'+kind+' cumulative '+field+')'):replay.namcha(root)

    def test_sampled_connection_is_rejected_even_with_updated_digest(self):
        root = self.fixture()
        def bad(data):
            level = data['cases']['wall']['levels'][0]
            # Old false connection; algebra internally consistent, passed stays.
            level['analytic'] = copy.deepcopy(level['sampling']['fine005'])
        self.mutate(root,'wall-width/evidence/saddle-results.json',bad)
        # Exercise semantics independently of the historical checksum gate.
        with patch.object(replay,'historical',return_value={}):
            with self.assertRaisesRegex(ValueError,'gap roots must delimit'):replay.saddle(root)

    def test_hidden_summary_change_after_history_gate(self):
        root = self.fixture()
        self.mutate(root,'hidden-valley/evidence/results.json',
                    lambda d:d['cases']['hidden_dig'].update(areaBelowEyeSummitLine=1))
        with patch.object(replay,'historical',return_value={}):
            with self.assertRaisesRegex(ValueError,'hidden_dig section area'):replay.hidden(root)

    def test_historical_table_corruption_detected(self):
        root = self.fixture()
        path = root/'research/hidden-valley/evidence/sections.csv'
        path.write_text(path.read_text().replace('3433.09188746','3434.09188746',1))
        with self.assertRaisesRegex(ValueError,'sections.csv: historical SHA256'):replay.hidden(root)

    def test_historical_source_and_doc_bytes_are_not_delivery_locks(self):
        root = self.fixture()
        folder = root/'research/wall-width'
        before = set(replay.saddle(root)['history']['source_or_doc_drift'])
        (folder/'README.md').write_text('Updated documentation\n')
        (folder/'verify.mjs').unlink()
        result = replay.saddle(root)
        self.assertEqual(set(result['history']['source_or_doc_drift']), before | {'README.md','verify.mjs'})

    def test_cli_failure_has_returncode_and_group(self):
        tmp = tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        result = subprocess.run([sys.executable,'-B',str(replay.HERE/'replay.py'),'--root',tmp.name,'--only','gongga'],
                                text=True,capture_output=True)
        self.assertEqual(result.returncode,1)
        report = json.loads(result.stdout)
        self.assertEqual(report['status'],'failed')
        self.assertIn('results.json',report['checks']['gongga']['error'])
        self.assertEqual(list(Path(tmp.name).iterdir()),[])


if __name__=='__main__':unittest.main()
