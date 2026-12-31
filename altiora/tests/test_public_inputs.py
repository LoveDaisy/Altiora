"""Integrity guards must reject missing input-lock entries and altered photo bytes."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from altiora.article4_kit import INPUT_LOCK, fetch_photo, verify_inputs


class PublicInputTests(unittest.TestCase):
    def test_missing_lock_row_is_not_a_smaller_valid_inventory(self):
        doc=json.loads(INPUT_LOCK.read_text());doc['inputs'].pop()
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/'lock.json';p.write_text(json.dumps(doc))
            with patch('altiora.article4_kit.INPUT_LOCK',p):
                with self.assertRaisesRegex(ValueError,'Incomplete research input lock'):
                    verify_inputs()

    def test_bad_cached_photo_is_rejected_without_network(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/'cached.jpg';p.write_bytes(b'corrupted')
            with patch('altiora.article4_kit.photo_path',return_value=p),patch('altiora.article4_kit.urlopen') as net:
                with self.assertRaisesRegex(ValueError,'Cached photograph changed'):
                    fetch_photo(dict(file='photo.jpg',sha256='0'*64))
                net.assert_not_called()

    def test_changed_upstream_namik_cannot_be_reencoded_and_resigned(self):
        from io import BytesIO
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/'missing.jpg'
            photo=dict(file='namik.jpg',sha256='0'*64,bytes=10,download_url='https://example.com/photo.jpg',source_record=dict(resize_recipe='Pillow: thumbnail((1800,1800)), RGB, JPEG quality=88 optimize=True; no upscaling, cropping, colour adjustment or EXIF copying.',download_sha256='0'*64))
            with patch('altiora.article4_kit.photo_path',return_value=p),patch('altiora.article4_kit.urlopen',return_value=BytesIO(b'changed upstream')):
                with self.assertRaisesRegex(ValueError,'pinned upstream photograph'):
                    fetch_photo(photo)
            self.assertFalse(p.exists())

if __name__=='__main__':unittest.main()
