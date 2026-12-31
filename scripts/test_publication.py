"""Publication coverage and disclosure regressions, including Git-free exports."""
import gzip
import importlib.util
import json
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

spec = importlib.util.spec_from_file_location('audit', Path(__file__).with_name('audit-publication.py'))
audit = importlib.util.module_from_spec(spec); spec.loader.exec_module(audit)


class PublicationTests(unittest.TestCase):
    def test_all_directories_and_hidden_metadata_without_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            names = ['altiora/package.py', 'articles/a/assets/evidence.json',
                     'research/world/petersburg/data.json', '.github/workflows/pages.yml',
                     '.gitattributes', 'new-research/unknown.json']
            for name in names:
                p = root/name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text('{}')
            report = audit.audit(root, expected=names)
            self.assertTrue(report['passed'], report['issues'])
            self.assertEqual(report['checked_files'], len(names))
            (root/'research/world/leak.json').write_bytes(b'/' + b'Users/person/private')
            report = audit.audit(root, expected=names)
            self.assertFalse(report['passed'])
            self.assertIn('research/world/leak.json', report['coverage']['unexpected_in_scan'])
            self.assertTrue(any('private marker' in x for x in report['issues']))

    def test_missing_tracked_and_ignored_directory_fail_independent_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root/'.venv').mkdir(); (root/'.venv/private.py').write_text('x')
            report = audit.audit(root, expected=['.venv/private.py', 'missing.json'])
            self.assertFalse(report['passed'])
            self.assertEqual(report['coverage']['missing_from_scan'], ['.venv/private.py', 'missing.json'])

    def test_gzip_png_metadata_symlink_and_unclassified_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); secret = b'/' + b'Users/person/private'
            (root/'payload.bin.gz').write_bytes(gzip.compress(secret, mtime=0))
            chunk = b'zTXt'; payload = b'Comment\0\0'+zlib.compress(secret)
            encoded = struct.pack('>I', len(payload))+chunk+payload+struct.pack('>I', zlib.crc32(chunk+payload))
            (root/'figure.png').write_bytes(b'\x89PNG\r\n\x1a\n'+encoded)
            (root/'alias').symlink_to(root/'payload.bin.gz')
            (root/'raw.zip').write_bytes(b'PK')
            (root/'escaped.json').write_text('{"path":"' + r'\u002f' + 'Users/person/private"}')
            report = audit.audit(root)
            self.assertFalse(report['passed'])
            for text in ['private marker', 'decoded JSON private marker', 'private image metadata', 'symlink', 'unexpected process/raw artifact']:
                self.assertTrue(any(text in x for x in report['issues']), text)

    def test_site_has_no_exclusions_and_requires_exact_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root/'site-manifest.json').write_text('{"files":{}}')
            self.assertTrue(audit.audit(root, 'site')['passed'])
            (root/'.nojekyll').write_text('')
            (root/'node_modules').mkdir(); (root/'node_modules/leak.json').write_text('{}')
            report = audit.audit(root, 'site')
            self.assertFalse(report['passed']); self.assertEqual(report['checked_files'], 3)
            self.assertEqual(report['excluded_local_paths'], [])

    def test_article_references_sizes_and_external_images(self):
        root = audit.ROOT
        rows = json.loads((root/'docs/article-source-links.json').read_text())['links']
        self.assertEqual(len(rows), 16)
        for row in rows:
            p = root/row['source_relative_path']; body = p.read_bytes()
            self.assertEqual(len(body), row['bytes'], p)
            self.assertEqual(audit.hashlib.sha256(body).hexdigest(), row['sha256'], p)
            self.assertTrue(row['public_url'].endswith('/main/'+row['source_relative_path']))
        images = json.loads((root/'articles/reference-map.json').read_text())['images']
        self.assertEqual(len(images), 67)
        self.assertEqual(len({x['public_url'] for x in images}), 65)
        self.assertEqual(sum(x['article_url'] != x['served_by_article_url'] for x in images), 2)
        self.assertTrue(all(x['public_url'].startswith(x['served_by_article_url']+'img/') for x in images))
        self.assertFalse(any(name in x['reference'] for name in ['fig02_petersburg_layers', 'fig03_framing_and_scale_overview'] for x in images))
        contract = json.loads((root/'public/article-links.json').read_text())
        self.assertEqual({key for a in contract['articles'] for key in a.get('sections', {})},
                         {'relative-height','viewshed-envelope','gongga-window','angle-reduced-height','hidden-valley','mountain-wall','viewpoint-parallax'})


if __name__ == '__main__': unittest.main()
