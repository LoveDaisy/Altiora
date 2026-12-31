"""Offline regression controls. Set TMPDIR to a task-owned external directory."""
import copy,json,shutil,tempfile,unittest
from pathlib import Path
from verify import HERE,ROOT,check,compare_evidence

class Evidence(unittest.TestCase):
    def fixture(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        folder=Path(tmp.name)
        for p in (HERE/'evidence').glob('*.json'):shutil.copy2(p,folder/p.name)
        return folder

    def test_meili_nearest_only_rejected(self):
        folder=self.fixture();p=folder/'points.json';report=json.loads(p.read_text())
        point=next(p for p in report['points'] if p['id']=='meili_eye');support=point['support']
        vertex=support['vertices'][0];vertex['weight']=1.;support['vertices']=[vertex]
        raw=next(c for c in report['cells'][support['tile']] if c['row']==vertex['row'] and c['col']==vertex['col'])
        support['native_weighted_height_m']=raw['DEM']
        p.write_text(json.dumps(report))
        with self.assertRaisesRegex(AssertionError,'support count'):check(folder)

    def test_meili_weight_reassignment_rejected(self):
        folder=self.fixture();p=folder/'points.json';report=json.loads(p.read_text())
        support=next(p for p in report['points'] if p['id']=='meili_eye')['support']
        a,b=support['vertices'][:2];a['weight'],b['weight']=b['weight'],a['weight']
        cells={f"{c['row']},{c['col']}":c for c in report['cells'][support['tile']]}
        support['native_weighted_height_m']=sum(v['weight']*cells[v['cell']]['DEM'] for v in support['vertices'])
        p.write_text(json.dumps(report))
        with self.assertRaises(AssertionError):check(folder)

    def test_data_lock_remains_strict(self):
        folder=self.fixture();p=folder/'points.json';report=json.loads(p.read_text())
        report['input_files']['public/data/meili.u16']='0'*64;p.write_text(json.dumps(report))
        with self.assertRaisesRegex(AssertionError,'meili.u16'):check(folder)

    def test_replay_separates_source_versions(self):
        expected=json.loads((HERE/'evidence/points.json').read_text());current=copy.deepcopy(expected)
        current['source_versions']['src/mesh-section.js']='f'*64
        self.assertEqual(list(compare_evidence(current,expected)),['src/mesh-section.js'])
        current['points'][0]['lon']+=.001
        with self.assertRaisesRegex(AssertionError,'evidence changed'):compare_evidence(current,expected)

    def test_source_change_requires_equivalent_extraction(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name)
        for name in ['research','public','scripts']:(root/name).symlink_to(ROOT/name,target_is_directory=True)
        (root/'src').mkdir()
        for name in ['model.js','mesh-section.js']:shutil.copy2(ROOT/'src'/name,root/'src'/name)
        # Node treats an external fixture as ESM through this tiny package file.
        (root/'package.json').write_text('{"type":"module"}')
        mesh=root/'src/mesh-section.js';mesh.write_text(mesh.read_text()+'\n// harmless source-version change\n')
        result=check(HERE/'evidence',root=root)
        self.assertEqual(list(result['source_changes']),['src/mesh-section.js'])
        model=root/'src/model.js';model.write_text(model.read_text().replace('eye = ground + o.eye','eye = ground + o.eye + 1'))
        with self.assertRaises(AssertionError):check(HERE/'evidence',root=root)

if __name__=='__main__':unittest.main()
