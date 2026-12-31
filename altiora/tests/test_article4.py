"""Acceptance and adversarial integrity probes for the local Article 4 kit."""
import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from altiora.article4_check import local_path, verify, verify_links, verify_optics, verify_petersburg
from altiora.article4_kit import REPO, digest, run_article4, write_json


class Article4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix='article4-fixture-')
        cls.fixture=Path(cls.tmp.name)/'kit'
        run_article4(cls.fixture)
        cls.addClassCleanup(cls.tmp.cleanup)

    def setUp(self):
        self.manifest=json.loads((self.fixture/'manifest.json').read_text())

    def test_generated_kit_matches_public_sources(self):
        result=verify(self.fixture)
        self.assertEqual(result['errors'],0)
        self.assertEqual(result['photographs'],0)
        self.assertEqual(result['diagrams'],3)
        self.assertEqual(result['petersburg_source_documents'],6)

    def kit(self):
        tmp = tempfile.TemporaryDirectory(prefix='article4-test-')
        self.addCleanup(tmp.cleanup)
        out = Path(tmp.name)
        shutil.copytree(self.fixture, out, dirs_exist_ok=True)
        return out

    def resign(self, out, name):
        m = json.loads((out/'manifest.json').read_text())
        for row in m['assets'] + m['data_files']:
            if row['file'] == name:
                row['sha256'] = digest(out/name)
                row['bytes'] = (out/name).stat().st_size
        write_json(out/'manifest.json', m)

    def test_diagram_credit_and_terrain_terms_are_required(self):
        out = self.kit()
        for key, value in [('license', ''), ('license', 'CC BY 4.0'), ('author', 'Someone else'), ('license_url', 'https://example.com/license')]:
            with self.subTest(key=key, value=value):
                m = copy.deepcopy(self.manifest)
                next(a for a in m['assets'] if a['file'].startswith('fig02'))[key] = value
                write_json(out/'manifest.json', m)
                with self.assertRaisesRegex(ValueError, 'Missing credit|Diagram credit'):
                    verify(out)

    def test_resigned_petersburg_numbers_are_compared_to_source(self):
        out = self.kit(); name = 'petersburg_data.json'
        data = json.loads((out/name).read_text())
        data['comparison.json']['fov']['proxy_above_fore_fraction_60deg_3to2'] = .14
        write_json(out/name, data); self.resign(out, name)
        with self.assertRaisesRegex(ValueError, 'Petersburg source drift'):
            verify(out)

    def test_all_terrain_data_match_independent_spherical_arithmetic(self):
        verify_petersburg(json.loads((REPO/'articles/04-scale-and-lens/assets/petersburg_data.json').read_text()))

    def test_retreat_requires_both_object_ranges_to_change(self):
        g = json.loads((REPO/'articles/04-scale-and-lens/assets/optical_geometry.json').read_text())
        verify_optics(g)
        self.assertAlmostEqual(g['views'][0]['projected_ratio'], .1365104167, places=9)
        self.assertAlmostEqual(g['views'][1]['projected_ratio'], 1.5820743653421634, places=12)
        g['views'][1]['mountain_distance_m'] = 48000
        with self.assertRaisesRegex(ValueError, 'both ranges'):
            verify_optics(g)

    def test_angular_ratio_is_not_pinhole_projection_ratio(self):
        g = json.loads((REPO/'articles/04-scale-and-lens/assets/optical_geometry.json').read_text())
        g['views'][0]['projected_ratio'] = g['views'][0]['angular_ratio']
        with self.assertRaisesRegex(ValueError, 'projected ratio'):
            verify_optics(g)

    def test_portrait_width_cannot_be_replaced_by_landscape_width(self):
        g = json.loads((REPO/'articles/04-scale-and-lens/assets/optical_geometry.json').read_text())
        g['overview'][-1]['sensor_width_mm'] = 36
        with self.assertRaisesRegex(ValueError, 'orientation'):
            verify_optics(g)

    def test_resigned_broken_gallery_link_fails(self):
        out = self.kit(); name = 'preview.html'
        page = (out/name).read_text().replace('href="README.md"', 'href="missing.md"')
        (out/name).write_text(page); self.resign(out, name)
        with self.assertRaisesRegex(ValueError, 'Broken local gallery link'):
            verify(out)

    def test_online_images_and_wrong_image_identity_fail(self):
        page = (self.fixture/'preview.html').read_text()
        names = [a['file'] for a in self.manifest['assets']]
        for value, error in [('https://example.com/image.jpg', 'Online image'), (names[1], 'Missing or duplicate')]:
            changed = page.replace(f'src="{names[0]}"', f'src="{value}"')
            with self.assertRaisesRegex(ValueError, error):
                verify_links(self.fixture, changed, names)

    def test_path_escape_symlink_and_protected_output_fail(self):
        for name in ('../README.md', '%2e%2e/README.md', '/tmp/external.png', 'https://example.com/a'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'Unsafe local path'):
                local_path(self.fixture, name)
        out = self.kit()
        (out/'outside.jpg').symlink_to(self.fixture/'fig01_focal_length_vs_distance.png')
        with self.assertRaisesRegex(ValueError, 'Unsafe local path'):
            local_path(out, 'outside.jpg')
        with self.assertRaisesRegex(ValueError, 'restricted'):
            run_article4(REPO/'research/world/petersburg')
        for threads in (0, 5):
            with self.assertRaisesRegex(ValueError, 'between 1 and 4'):
                run_article4(out, threads=threads)
        with self.assertRaises(FileExistsError):
            run_article4(out)


if __name__ == '__main__':
    unittest.main()
