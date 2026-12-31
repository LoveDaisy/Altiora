"""Fail closed against the versioned input identity, before opening any raster."""
import hashlib
import json
from pathlib import Path

MANIFEST = Path(__file__).with_name('data-manifest.json')


def expected_sources(urls):
    rows = json.loads(MANIFEST.read_text())
    expected = {r['url']: r for r in rows}
    if len(expected) != len(rows) or set(expected) != set(urls):
        raise ValueError('Cannot reproduce this version: source URL mismatch with data-manifest.json')
    return expected


def verify_file(path, url, expected):
    path = Path(path)
    if url not in expected:
        raise ValueError(f'Cannot reproduce this version: unrecognized source URL {url}')
    h = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            h.update(block)
    actual = dict(url=url, bytes=path.stat().st_size, sha256=h.hexdigest())
    wanted = expected[url]
    if any(actual[k] != wanted[k] for k in ('url', 'bytes', 'sha256')):
        raise ValueError(f'Cannot reproduce this version: input identity mismatch for {url}; '
                         f'expected {wanted["bytes"]} bytes / {wanted["sha256"]}, '
                         f'got {actual["bytes"]} / {actual["sha256"]}. '
                         'Preserve the pinned manifest; obtain the matching source in an external cache.')
    return actual
