"""Audit every publication file, including dotfiles; works without Git.

Only local tooling/output directories are excluded from source audits. Supply an
independent NUL-separated file list (e.g. git ls-files -z) to enforce coverage.
Site audits exclude nothing and also check the build manifest's exact file set.
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import struct
import zlib
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
LOCAL_DIRS = {'.git', '.venv', 'node_modules', 'dist', '__pycache__'}
PATTERNS = [b'/' + b'Users/', b'/' + b'home/', b'Virtual-' + b'Jiajie',
            b'Writing-' + b'Lab', b'home-' + b'wsl', b'home-' + b'win',
            b'scratch' + b'pad/', b'-----BEGIN ' + b'PRIVATE KEY-----',
            b'-----BEGIN RSA ' + b'PRIVATE KEY-----']
TEXT_SUFFIXES = {'.py', '.js', '.mjs', '.css', '.html', '.md', '.json', '.txt',
                 '.toml', '.lock', '.yml', '.yaml', '.csv', '.svg'}


def files(root, kind):
    """Walk directories rather than a list of admitted content locations."""
    excluded = []
    found = []
    for base, dirs, names in os.walk(root, followlinks=False):
        for name in list(dirs):
            p = Path(base) / name
            if p.is_symlink():
                found.append(p); dirs.remove(name)
            elif kind == 'source' and name in LOCAL_DIRS:
                excluded.append(p.relative_to(root).as_posix() + '/'); dirs.remove(name)
        for name in names:
            p = Path(base) / name
            if kind == 'source' and (name in {'.git', '.DS_Store'} or p.suffix == '.pyc'):
                excluded.append(p.relative_to(root).as_posix())
            else:
                found.append(p)
    return sorted(found), sorted(excluded)


def license_scope(rel, suffix, kind):
    # A classification is an index into the notices, never a new grant.
    if rel == 'public/licenses/THREE.txt' or rel == 'licenses/THREE.txt':
        return 'Three.js MIT; bundled dependency notices in THIRD_PARTY_NOTICES.md'
    if kind == 'site' and rel.startswith('assets/') and suffix in {'.js', '.css'}:
        return 'own software MIT and bundled Three.js MIT; see notices'
    if suffix in {'.json', '.csv', '.gz', '.u16', '.bin', '.png', '.jpg'}:
        return 'data / figure / source records: THIRD_PARTY_NOTICES.md and per-source records; no blanket MIT grant'
    if rel == 'LICENSE' or suffix in TEXT_SUFFIXES or Path(rel).name in {'.gitignore', '.gitattributes', '.nojekyll'}:
        return 'own software and software documentation MIT; non-software text and third-party exceptions in THIRD_PARTY_NOTICES.md'
    return None


def audit(root=ROOT, kind='source', expected=None):
    root = Path(root).resolve()
    issues, inventory, metadata = [], [], []
    paths, excluded = files(root, kind)
    for p in paths:
        rel = p.relative_to(root).as_posix()
        if p.is_symlink():
            issues.append(rel + ': symlink'); continue
        body = p.read_bytes()
        scope = license_scope(rel, p.suffix.lower(), kind)
        if scope is None:
            issues.append(rel + ': unclassified publication file')
        if p.suffix.lower() in {'.log', '.tif', '.tiff', '.zip', '.sqlite', '.db'}:
            issues.append(rel + ': unexpected process/raw artifact')
        expanded = body
        try:
            if body[:2] == b'\x1f\x8b': expanded = gzip.decompress(body)
        except (OSError, EOFError, zlib.error):
            issues.append(rel + ': invalid gzip')
        if any(pattern in body or pattern in expanded for pattern in PATTERNS):
            issues.append(rel + ': private marker')
        if p.suffix == '.json':
            try:
                document = json.loads(body)
                def inspect(value):
                    if isinstance(value, str):
                        return any(pattern in value.encode('utf-8') for pattern in PATTERNS)
                    if isinstance(value, dict):
                        return any(inspect(k) or inspect(v) for k, v in value.items())
                    if isinstance(value, list): return any(inspect(v) for v in value)
                    return False
                if inspect(document): issues.append(rel + ': decoded JSON private marker')
            except (ValueError, UnicodeError): issues.append(rel + ': invalid JSON')
        if body.startswith(b'\x89PNG'):

            n, chunks = 8, []
            try:
                while n + 12 <= len(body):
                    size = struct.unpack('>I', body[n:n+4])[0]
                    raw_kind = body[n+4:n+8]; payload = body[n+8:n+8+size]
                    if n + size + 12 > len(body): raise ValueError('truncated chunk')
                    if zlib.crc32(raw_kind + payload) != struct.unpack('>I', body[n+8+size:n+12+size])[0]:
                        raise ValueError('CRC')
                    chunk = raw_kind.decode('ascii'); n += size + 12
                    if chunk in {'tEXt', 'zTXt', 'iTXt', 'eXIf'}:
                        chunks.append(chunk); decoded = payload
                        if chunk == 'zTXt': decoded = zlib.decompress(payload.split(b'\0', 1)[1][1:])
                        if chunk == 'iTXt':
                            _, rest = payload.split(b'\0', 1); flag = rest[0]
                            _, _, decoded = rest[2:].split(b'\0', 2)
                            if flag: decoded = zlib.decompress(decoded)
                        if any(pattern in decoded for pattern in PATTERNS):
                            issues.append(rel + ': private image metadata')
                metadata.append({'path': rel, 'ancillary_metadata_types': chunks})
            except (ValueError, IndexError, struct.error, zlib.error):
                issues.append(rel + ': invalid PNG metadata')
        if body.startswith(b'\xff\xd8'):
            n, chunks = 2, []
            while n + 4 <= len(body) and body[n] == 255:
                marker = body[n+1]
                if marker in {0xDA, 0xD9}: break
                size = int.from_bytes(body[n+2:n+4], 'big')
                if size < 2 or n+2+size > len(body):
                    issues.append(rel + ': invalid JPEG metadata'); break
                if 0xE0 <= marker <= 0xEF or marker == 0xFE: chunks.append(hex(marker))
                n += 2 + size
            metadata.append({'path': rel, 'metadata_segments': chunks})
        if p.suffix == '.md':
            for target in re.findall(r'\]\(([^)\s]+)\)', body.decode()):
                if target.startswith(('http:', 'https:', 'mailto:', '#', '/')): continue
                dest = unquote(target.split('#')[0])
                if dest and not (p.parent / dest).exists(): issues.append(rel + ': missing local link ' + target)
        inventory.append({'path': rel, 'bytes': len(body), 'sha256': hashlib.sha256(body).hexdigest(), 'license_scope': scope})
    actual = {p.relative_to(root).as_posix() for p in paths}
    coverage = None
    if expected is not None:
        wanted = set(expected)
        coverage = {'expected_files': len(wanted), 'missing_from_scan': sorted(wanted-actual), 'unexpected_in_scan': sorted(actual-wanted)}
        if wanted != actual: issues.append('publication file set differs from independent inventory')
    if kind == 'site':
        try:
            manifest = json.loads((root/'site-manifest.json').read_text())['files']
            if set(manifest) != actual - {'site-manifest.json'}: issues.append('site manifest file set mismatch')
            for rel, digest in manifest.items():
                if Path(rel).is_absolute() or '..' in Path(rel).parts:
                    issues.append('unsafe manifest path'); continue
                p = root/rel
                if not p.is_file() or p.is_symlink() or hashlib.sha256(p.read_bytes()).hexdigest() != digest:
                    issues.append(rel + ': site manifest identity mismatch')
        except (OSError, ValueError, KeyError): issues.append('missing or invalid site manifest')
    return {'passed': not issues, 'kind': kind, 'checked_files': len(inventory), 'coverage': coverage,
            'excluded_local_paths': excluded, 'issues': issues, 'inventory': inventory, 'image_metadata': metadata}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--kind', choices=['source', 'site'], default='source')
    parser.add_argument('--expected-files', type=Path, help='independently collected NUL-separated relative paths')
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    expected = args.expected_files.read_bytes().decode().rstrip('\0').split('\0') if args.expected_files else None
    result = audit(args.root, args.kind, expected)
    if args.out: args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in {'inventory','image_metadata','excluded_local_paths'}}, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['passed'] else 1)
