"""Both checkouts are read-only, including aliases; reject before any mutation."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
from paths import external_paths
from verify import HERE, ROOT
import probe
import reproduce


class Paths(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base/'read-only'
        self.root.mkdir()
        self.alias = self.base/'alias'
        self.alias.symlink_to(self.root,target_is_directory=True)

    def test_all_writer_arguments_reject_before_mkdir_or_download(self):
        for module in [probe,reproduce]:
            for option in ['--out','--cache']:
                for bad in [self.root/'new',self.alias/'new',self.alias/'sub/../new',ROOT/'new']:
                    with self.subTest(module=module.__name__,option=option,bad=bad):
                        args = [module.__name__,'--root',str(self.root),'--cache',str(self.base/'cache'),'--out',str(self.base/'out')]
                        args[args.index(option)+1] = str(bad)
                        with patch.object(sys,'argv',args),patch.object(probe,'download',side_effect=AssertionError('download started')):
                            with self.assertRaisesRegex(ValueError,'read-only checkout'):module.main()
                        self.assertFalse((self.base/'cache').exists())
                        self.assertFalse((self.base/'out').exists())
                        self.assertFalse((self.root/'new').exists())

    def test_external_directory_with_nested_alias_rejected(self):
        out = self.base/'out';out.mkdir()
        (out/'evidence').symlink_to(self.root,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'read-only checkout'):external_paths(self.root,out)

    def test_input_tree_alias_to_external_directory_is_still_read_only(self):
        external = self.base/'external';external.mkdir()
        (self.root/'linked').symlink_to(external,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'read-only checkout'):external_paths(self.root,self.root/'linked/new')
        for module in [probe,reproduce]:
            args = [module.__name__,'--root',str(self.alias),'--cache',str(self.base/'cache'),
                    '--out',str(self.alias/'linked/new')]
            with patch.object(sys,'argv',args):
                with self.assertRaisesRegex(ValueError,'read-only checkout'):module.main()
            self.assertFalse((self.base/'cache').exists())
            self.assertFalse((external/'new').exists())

    def test_legal_external_paths(self):
        paths = [self.base/'cache',self.base/'out']
        self.assertEqual(external_paths(self.root,*paths),[p.resolve() for p in paths])
        self.assertTrue(all(not p.exists() for p in paths))
        external = self.base/'external';external.mkdir()
        alias = self.base/'external-alias';alias.symlink_to(external,target_is_directory=True)
        self.assertEqual(external_paths(self.root,alias/'new'),[(external/'new').resolve()])
        self.assertFalse((external/'new').exists())

    def test_case_aliases_of_both_roots(self):
        for root in [self.root, ROOT]:
            alias = root.with_name(root.name.swapcase())
            if not alias.exists() or not alias.samefile(root):
                self.skipTest('requires a case-insensitive volume')
            with self.subTest(root=root):
                with self.assertRaisesRegex(ValueError,'read-only checkout'):
                    external_paths(self.root,alias/'new')

    def test_hardlinks_rejected_before_any_mutation(self):
        source = self.root/'input';source.write_text('read-only input')
        for kind in ['direct','child','part']:
            folder = self.base/kind;folder.mkdir()
            target = folder/('object.part' if kind=='part' else 'points.json')
            os.link(source,target)
            self.assertTrue(target.samefile(source))
            destination = target if kind=='direct' else folder
            with self.subTest(kind=kind):
                with self.assertRaisesRegex(ValueError,'hard.link'):
                    external_paths(self.root,destination)
                for module in [probe,reproduce]:
                    args = [module.__name__,'--root',str(self.root),'--out',str(self.base/'new-out'),
                            '--cache',str(self.base/'new-cache')]
                    args[args.index('--cache' if kind=='part' else '--out')+1] = str(destination)
                    with patch.object(sys,'argv',args),patch.object(probe,'download',side_effect=AssertionError('download started')):
                        with self.assertRaisesRegex(ValueError,'hard.link'):module.main()
                    self.assertFalse((self.base/'new-out').exists())
                    self.assertFalse((self.base/'new-cache').exists())
                result = subprocess.run([sys.executable,'-B','-S',str(HERE/'verify.py'),'--root',str(self.root),
                                         '--out',str(target)],capture_output=True,text=True)
                self.assertNotEqual(result.returncode,0)
                self.assertIn('hard-link',result.stderr)
                self.assertEqual(source.read_text(),'read-only input')

    def test_cli_rejects_without_optional_packages(self):
        for script in ['reproduce.py','probe.py','verify.py']:
            args = [sys.executable,'-B','-S',str(HERE/script),'--root',str(self.root),'--out',str(self.alias/'new')]
            if script!='verify.py':args += ['--cache',str(self.base/'cache')]
            result = subprocess.run(args,capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)
            self.assertIn('read-only checkout',result.stderr)
            self.assertNotIn('ModuleNotFoundError',result.stderr)
            self.assertFalse((self.base/'cache').exists())

    def test_legal_external_audit_still_writes(self):
        out = self.base/'audit.json'
        for name in ['research','public','src','scripts']:
            (self.root/name).symlink_to(ROOT/name,target_is_directory=True)
        # Verify does not need raw data or scientific Python dependencies.
        result = subprocess.run([sys.executable,'-B','-S',str(HERE/'verify.py'),'--root',str(self.root),'--out',str(out)],
                                capture_output=True,text=True,timeout=45)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue(json.loads(out.read_text())['passed'])


if __name__=='__main__':unittest.main()
