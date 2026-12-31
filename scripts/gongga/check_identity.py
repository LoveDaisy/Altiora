"""Standard-library red/green probes: no raster dependencies or large downloads."""
from pathlib import Path
import hashlib
import json
import sys
import tempfile
import unittest
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'research/gongga'))
from identity import expected_sources, verify_file, MANIFEST


class Identity(unittest.TestCase):
    def test_versioned_url_set(self):
        rows = json.loads(MANIFEST.read_text())
        self.assertEqual(set(expected_sources([r['url'] for r in rows])), {r['url'] for r in rows})
        with self.assertRaisesRegex(ValueError, 'source URL mismatch'):
            expected_sources([r['url'] + '?changed' for r in rows])

    def test_same_size_different_bytes_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix='gongga-identity-') as directory:
            path = Path(directory) / 'source.tif'
            path.write_bytes(b'original')
            url = 'https://example.invalid/pinned.tif'
            expected = {url: dict(url=url, bytes=8, sha256=hashlib.sha256(b'original').hexdigest())}
            verify_file(path, url, expected)
            path.write_bytes(b'changed!')
            with self.assertRaisesRegex(ValueError, 'Cannot reproduce this version: input identity mismatch'):
                verify_file(path, url, expected)
            with self.assertRaisesRegex(ValueError, 'unrecognized source URL'):
                verify_file(path, url + '?changed', expected)


if __name__ == '__main__': unittest.main(verbosity=2)
