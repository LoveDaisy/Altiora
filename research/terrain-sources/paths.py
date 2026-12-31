"""Validate every destination before creating directories or fetching inputs."""
from pathlib import Path
import os
import stat


def identity(path):
    try:
        info = path.stat()
        return info.st_dev, info.st_ino
    except FileNotFoundError:
        return None


def ancestors(path):
    return {key for p in [path, *path.parents] if (key := identity(p)) is not None}


def external_paths(root, *destinations):
    protected = {Path(__file__).resolve().parents[2], Path(root).resolve(), Path(os.path.abspath(root))}
    root_ids = {key for p in protected if (key := identity(p)) is not None}
    root_ancestors = set().union(*(ancestors(p) for p in protected))

    def check(path):
        # Textual checks preserve lexical containment through outward symlinks.
        # Filesystem identities also catch case aliases on insensitive volumes.
        for base in protected:
            if path.is_relative_to(base) or base.is_relative_to(path):
                raise ValueError(f'write destination overlaps read-only checkout: {path} ({base})')
        if root_ids & ancestors(path) or identity(path) in root_ancestors:
            raise ValueError(f'write destination aliases read-only checkout: {path}')

    paths = [Path(p).resolve() for p in destinations]
    for original, path in zip(destinations, paths):
        check(Path(os.path.abspath(original)))
        check(path)
        # Preflight all existing writable children, including cache .part files.
        # Follow directory aliases with an inode visited set; no cycles or gaps.
        pending, visited = [path], set()
        while pending:
            child = pending.pop()
            check(child.resolve())
            try:
                info = child.stat()
            except FileNotFoundError:
                continue
            if stat.S_ISREG(info.st_mode) and info.st_nlink > 1:
                raise ValueError(f'write destination is a hard-link (multiple links): {child}')
            if stat.S_ISDIR(info.st_mode):
                key = info.st_dev, info.st_ino
                if key not in visited:
                    visited.add(key)
                    pending.extend(child.iterdir())
    return paths
