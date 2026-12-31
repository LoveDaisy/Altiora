"""Lightweight boundary regression; uses retained bytes, never raw DEM or network.

TMPDIR may point at an owned evidence directory. Temporary fixtures are removed
on exit. The mocked orchestration tests exercise scheduling, not terrain rebuild.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import reproduce
import verify

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
REAL_RUN=subprocess.run


def copy_fixture(out):
    out.mkdir(parents=True,exist_ok=True)
    for source in (ROOT/'public/namcha-track').iterdir():
        if source.suffix != '.mjs':
            shutil.copyfile(source,out/source.name)
    shutil.copyfile(HERE/'evidence/sensitivity.json',out/'sensitivity.json')
    (out/'tables').mkdir()
    for name in ['stations.csv','points.csv','READOUTS.md']:
        shutil.copyfile(HERE/'evidence'/name,out/'tables'/name)
    (out/'figures').mkdir()
    shutil.copyfile(HERE/'evidence/same-fov.png',out/'figures/same-fov.png')
    # A synthetic candidate uses today's public lock, while retaining the
    # original scientific source inventory; this is not a fresh terrain run.
    run=json.loads((HERE/'evidence/run.json').read_text())
    run['source_sha256']['research/namcha-track/inputs.json']=verify.sha(HERE/'inputs.json')
    (out/'run.json').write_text(json.dumps(run)+'\n')


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.owned=tempfile.TemporaryDirectory(prefix='namcha-replay-test-')
        cls.base=Path(cls.owned.name)
        cls.data=cls.base/'candidate'
        copy_fixture(cls.data)

    @classmethod
    def tearDownClass(cls):
        cls.owned.cleanup()

    def cli(self,script='verify.py',args=(),flags=(),extra_env=None):
        env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
        env.pop('PYTHONOPTIMIZE',None)
        env.update(extra_env or {})
        return REAL_RUN([sys.executable,*flags,str(HERE/script),*map(str,args)],
                        capture_output=True,text=True,env=env,timeout=20)

    def candidate(self):
        return self.cli(args=['--data',self.data])

    def test_default_and_complete_candidate(self):
        default=self.cli()
        self.assertEqual(default.returncode,0,default.stderr)
        self.assertEqual(json.loads(default.stdout)['mode'],'retained_records')
        result=self.candidate()
        self.assertEqual(result.returncode,0,result.stderr)
        report=json.loads(result.stdout)
        self.assertEqual(report['mode'],'external_candidate')
        self.assertEqual(report['replayed_witnesses'],json.loads(default.stdout)['replayed_witnesses'])
        self.assertIn('research/namcha-track/verify.py',report['build_provenance']['source_changes'])
        self.assertEqual(report['figure']['sha256'],verify.sha(self.data/'figures/same-fov.png'))

    def test_explicit_public_directory_is_incomplete(self):
        result=self.cli(args=['--data',ROOT/'public/namcha-track'])
        self.assertNotEqual(result.returncode,0)
        self.assertIn('Missing product',result.stderr)
        self.assertIn('tables/READOUTS.md',result.stderr)

    def test_each_candidate_missing_or_replaced(self):
        # Enumerate fixture files independently of verifier product-path mapping.
        candidates=sorted(p for p in self.data.rglob('*') if p.is_file())
        self.assertEqual(len(candidates),20)
        for path in candidates:
            original=path.read_bytes()
            try:
                with self.subTest(file=str(path.relative_to(self.data)),mutation='missing'):
                    path.unlink()
                    result=self.candidate()
                    self.assertNotEqual(result.returncode,0)
                    self.assertIn('Missing',result.stderr)
                    self.assertIn(str(path),result.stderr)
                path.write_bytes(original)
                with self.subTest(file=str(path.relative_to(self.data)),mutation='replaced'):
                    path.write_bytes(b'{}\n' if path.name == 'run.json' else b'replaced candidate')
                    result=self.candidate()
                    self.assertNotEqual(result.returncode,0)
                    self.assertIn(str(path),result.stderr)
            finally:
                path.write_bytes(original)

    def test_rebuilt_png_can_differ_from_history(self):
        path=self.data/'figures/same-fov.png'
        original=path.read_bytes()
        try:
            # A valid ancillary text chunk changes bytes while preserving pixels.
            import struct,zlib
            kind=b'tEXt';body=b'Environment\0independent rendering'
            chunk=struct.pack('>I',len(body))+kind+body+struct.pack('>I',zlib.crc32(kind+body))
            path.write_bytes(original[:33]+chunk+original[33:])
            result=self.candidate()
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertNotEqual(verify.sha(path),verify.sha(HERE/'evidence/same-fov.png'))
            # Even a valid container CRC must not hide corrupt image data.
            raw=bytearray(original);pos=8
            while raw[pos+4:pos+8] != b'IDAT':
                pos+=12+struct.unpack_from('>I',raw,pos)[0]
            n=struct.unpack_from('>I',raw,pos)[0]
            raw[pos+8]^=255
            struct.pack_into('>I',raw,pos+8+n,zlib.crc32(raw[pos+4:pos+8+n]))
            path.write_bytes(raw)
            result=self.candidate()
            self.assertNotEqual(result.returncode,0)
            self.assertIn('Invalid generated figure',result.stderr)
        finally:
            path.write_bytes(original)

    def test_historical_inputs_are_explicit(self):
        manifest=json.loads((HERE/'products.json').read_text())
        historical=[name for name in manifest if verify.product_path(name,self.data).is_relative_to(ROOT)]
        self.assertEqual(historical,['public/namcha-track/load.mjs'])
        track=json.loads((self.data/'track.json').read_text())
        for s,key in [(track['stations'][0],'max_line'),(track['stations'][-1],'max_stencil')]:
            self.assertEqual(s['surface']['url'],f'/namcha/{key}.bin.gz')
            path=ROOT/'public/namcha'/f'{key}.bin.gz'
            lock=json.loads((HERE/'inputs.json').read_text())['references']
            verify.checked_hash(path,lock[str(path.relative_to(ROOT))],'historical A/B')
            verify.decode(path)
        with self.assertRaisesRegex(ValueError,'Unclassified product'):
            verify.product_path('future/unclassified.json',self.data)

    def test_build_provenance_requires_computation_sources(self):
        path=self.data/'run.json';original=path.read_bytes()
        record=json.loads(original)
        sources=['scripts/namcha/build_scene.py','research/namcha/terrain.py',
                 'research/namcha/compute.py','research/namcha/independent.py',
                 'research/namcha-parallax/probe.py','research/namcha-parallax/independent.py']
        try:
            for name in sources:
                with self.subTest(missing=name):
                    bad=json.loads(original)
                    del bad['source_sha256'][name]
                    path.write_text(json.dumps(bad))
                    result=self.candidate()
                    self.assertNotEqual(result.returncode,0)
                    self.assertIn('Missing build source records',result.stderr)
                    self.assertIn(name,result.stderr)
                    self.assertIn(str(path),result.stderr)
            # Inventory is required; historical code hashes may still drift.
            record['source_sha256'][sources[0]]='0'*64
            path.write_text(json.dumps(record))
            result=self.candidate()
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn(sources[0],json.loads(result.stdout)['build_provenance']['source_changes'])
        finally:
            path.write_bytes(original)

    def test_build_provenance_requires_string_digests(self):
        path=self.data/'run.json';original=path.read_bytes()
        name='research/namcha-track/build.py'
        record=json.loads(original);digest=record['source_sha256'][name]
        try:
            for invalid in [list(digest), {'sha256':digest}, None, 123, True,
                            digest[:-1], digest+'0', 'g'*64, 'A'*64]:
                with self.subTest(digest=invalid):
                    record['source_sha256'][name]=invalid
                    path.write_text(json.dumps(record))
                    result=self.candidate()
                    self.assertNotEqual(result.returncode,0)
                    self.assertIn('Invalid build provenance',result.stderr)
                    self.assertIn(name,result.stderr)
                    self.assertIn('64-character lowercase hexadecimal SHA256 string',result.stderr)
                    self.assertIn(str(path),result.stderr)
            record['source_sha256'][name]='0'*64
            path.write_text(json.dumps(record))
            result=self.candidate()
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn(name,json.loads(result.stdout)['build_provenance']['source_changes'])
        finally:
            path.write_bytes(original)

    def test_build_provenance_keeps_input_lock(self):
        path=self.data/'run.json';original=path.read_bytes()
        try:
            record=json.loads(original)
            record['source_sha256']['research/namcha-track/inputs.json']='0'*64
            path.write_text(json.dumps(record))
            result=self.candidate()
            self.assertNotEqual(result.returncode,0)
            self.assertIn('build input lock differs from retained input lock',result.stderr)
        finally:
            path.write_bytes(original)

    def test_optimization_is_rejected_before_output(self):
        for script in ['verify.py','reproduce.py']:
            for flags,env in [(('-O',),{}),(('-OO',),{}),((),{'PYTHONOPTIMIZE':'1'})]:
                with self.subTest(script=script,flags=flags,env=env):
                    result=self.cli(script=script,flags=flags,extra_env=env)
                    self.assertNotEqual(result.returncode,0)
                    self.assertIn('remove -O/-OO and PYTHONOPTIMIZE',result.stderr)
                    self.assertNotIn('"passed": true',result.stdout)

    def test_each_historical_reference_missing_or_replaced(self):
        # A shadow root protects shared repository inputs while exercising main().
        with tempfile.TemporaryDirectory(prefix='historical-',dir=self.base) as owned:
            shadow=Path(owned)
            refs=json.loads((HERE/'inputs.json').read_text())['references']
            for name in [*refs,'research/namcha-track/inputs.json']:
                dest=shadow/name;dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(ROOT/name,dest)
            for name in refs:
                path=shadow/name;original=path.read_bytes()
                try:
                    for mutation in ['missing','replaced']:
                        with self.subTest(input=name,mutation=mutation):
                            if mutation == 'missing':path.unlink()
                            else:path.write_bytes(b'changed historical input')
                            with patch.object(verify,'ROOT',shadow),patch.object(verify,'HERE',shadow/'research/namcha-track'),patch.object(sys,'argv',['verify.py','--data',str(self.data)]):
                                with self.assertRaisesRegex(ValueError,'historical input') as error:
                                    verify.main()
                            self.assertIn(str(path),str(error.exception))
                finally:
                    path.write_bytes(original)

    def test_reproduce_paths_and_survival(self):
        with tempfile.TemporaryDirectory(prefix='paths-',dir=self.base) as owned:
            base=Path(owned);out=base/'out';cache=base/'cache'
            out.mkdir();marker=out/'previous-result';marker.write_text('keep')
            result=self.cli('reproduce.py',['--cache',cache,'--out',out])
            self.assertNotEqual(result.returncode,0)
            self.assertIn('must be empty',result.stderr)
            self.assertEqual(marker.read_text(),'keep')
            self.assertFalse(cache.exists())
            for c,o in [(cache,cache/'nested'),(out/'raw',out),(ROOT/'raw',base/'external'),(base/'raw',ROOT/'output')]:
                with self.subTest(cache=c,out=o),self.assertRaises(ValueError):
                    reproduce.prepare_paths(c,o)
            fresh=base/'fresh'
            self.assertEqual(reproduce.prepare_paths(cache,fresh),(cache.resolve(),fresh.resolve()))
            self.assertEqual(list(fresh.iterdir()),[])

    def test_reproduce_orchestration_with_retained_fixture(self):
        for omit in [None,'sensitivity.json','tables/points.csv','figures/same-fov.png','run.json']:
            with self.subTest(omit=omit),tempfile.TemporaryDirectory(prefix='flow-',dir=self.base) as owned:
                base=Path(owned);out=base/'out';cache=base/'raw';calls=[]
                def stage(command,**kwargs):
                    script=Path(command[1]).name;calls.append(script)
                    if script == 'verify.py':
                        return REAL_RUN(command,**kwargs)
                    if script == 'build.py' and 'negative-owned-' in str(command):
                        return subprocess.CompletedProcess(command,1,stderr='Locked source mismatch: poisoned DEM')
                    if script == 'build.py':
                        copy_fixture(out)
                        # Move later-stage artifacts aside until their stages run.
                        for name in ['sensitivity.json','tables','figures']:
                            shutil.move(str(out/name),str(base/name))
                        if omit == 'run.json':(out/'run.json').unlink()
                    elif script == 'sensitivity.py':
                        shutil.move(str(base/'sensitivity.json'),str(out/'sensitivity.json'))
                    elif script == 'figures.py':
                        shutil.move(str(base/'figures'),str(out/'figures'))
                    elif script == 'export.py':
                        shutil.move(str(base/'tables'),str(out/'tables'))
                    if omit and (out/omit).is_file():(out/omit).unlink()
                    return subprocess.CompletedProcess(command,0)
                with patch.object(sys,'argv',['reproduce.py','--cache',str(cache),'--out',str(out)]),patch.object(reproduce.subprocess,'run',side_effect=stage),contextlib.redirect_stdout(io.StringIO()):
                    if omit:
                        with self.assertRaisesRegex(RuntimeError,'verify.py.log'):
                            reproduce.run()
                        self.assertFalse((out/'replay.json').exists())
                        self.assertIn(omit,(out/'verify.py.log').read_text())
                    else:
                        reproduce.run()
                        report=json.loads((out/'replay.json').read_text())
                        self.assertTrue(report['passed'] and report['all_subprocesses_finished'])
                        self.assertTrue(report['poisoned_cache_rejected'])
                        self.assertEqual(calls,['build.py','sensitivity.py','figures.py','export.py','verify.py','build.py'])
                        self.assertFalse(list(out.glob('negative-owned-*')))
                        self.assertEqual(json.loads((out/'offline.json').read_text())['mode'],'external_candidate')


if __name__=='__main__':
    unittest.main(verbosity=2)
