#!/usr/bin/env python3
"""Hardlink identical installed tools; never inspect IDF sources or Python envs."""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import uuid


def attributes(path):
    info = path.lstat()
    xattrs = tuple((name, os.getxattr(path, name, follow_symlinks=False))
                   for name in sorted(os.listxattr(path, follow_symlinks=False)))
    return (info.st_dev, info.st_size, info.st_uid, info.st_gid,
            stat.S_IMODE(info.st_mode), info.st_mtime_ns, xattrs)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def command_result(path):
    result = subprocess.run([str(path), "--version"], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=15)
    if result.returncode < 0:
        raise RuntimeError(f"Command terminated by signal: {path}")
    return result.returncode, hashlib.sha256(result.stdout).hexdigest()


def snapshot(root):
    root = Path(root)
    files = {}
    seen = set()
    unique_bytes = 0
    for directory, names, entries in os.walk(root, followlinks=False):
        for name in sorted(names + entries):
            path = Path(directory) / name
            info = path.lstat()
            record = {"mode": info.st_mode, "uid": info.st_uid, "gid": info.st_gid}
            if stat.S_ISLNK(info.st_mode):
                record["target"] = os.readlink(path)
            elif stat.S_ISREG(info.st_mode):
                record["sha256"] = digest(path)
                record["size"] = info.st_size
                record["xattrs"] = {key: value.hex() for key, value in attributes(path)[-1]}
                inode = (info.st_dev, info.st_ino)
                if inode not in seen:
                    unique_bytes += info.st_size
                    seen.add(inode)
            files[str(path.relative_to(root))] = record
    return {"files": files, "unique_bytes": unique_bytes}


def deduplicate(root, *, dry_run=False, min_size=65536, verify_commands=True):
    root = Path(root).absolute()
    if root.is_symlink() or not root.is_dir():
        raise ValueError(f"Expected a real installed-tools directory: {root}")
    directories = {}
    inodes = defaultdict(list)
    for directory, names, files in os.walk(root, followlinks=False):
        directory = Path(directory)
        directories[directory] = directory.stat()
        names[:] = sorted(name for name in names if not (directory / name).is_symlink())
        for name in sorted(files):
            path = directory / name
            info = path.lstat()
            if stat.S_ISREG(info.st_mode) and info.st_size >= min_size:
                inodes[(info.st_dev, info.st_ino)].append(path)

    # Account for an inode once, and preserve every pre-existing alias. Exclude
    # inodes with links outside this scope so no external alias is detached.
    candidates = defaultdict(list)
    for paths in inodes.values():
        if paths[0].stat().st_nlink == len(paths):
            candidates[attributes(paths[0])].append(paths)
    groups = []
    for metadata, aliases in candidates.items():
        if len(aliases) < 2:
            continue
        by_content = defaultdict(list)
        for paths in aliases:
            by_content[digest(paths[0])].append(paths)
        for sha256, matches in by_content.items():
            if len(matches) > 1:
                groups.append((metadata, sha256, matches))

    report = {"groups": len(groups), "relinked_paths": 0,
              "saved_bytes": 0, "verified_commands": 0, "dry_run": dry_run}
    for metadata, sha256, matches in groups:
        source = matches[0][0]
        paths = [path for aliases in matches for path in aliases]
        commands = [path for path in paths if metadata[4] & 0o111]
        report["saved_bytes"] += metadata[1] * (len(matches) - 1)
        report["relinked_paths"] += len(paths) - 1
        if dry_run:
            continue
        before = {path: command_result(path) for path in commands} if verify_commands else {}
        try:
            # Also relink the retained inode's existing aliases. OverlayFS can
            # copy up source on the first link, leaving lower-layer aliases on
            # their old inode until they too are replaced.
            for path in paths:
                if path == source:
                    continue
                temporary = path.with_name(f".dedup-{uuid.uuid4().hex}")
                try:
                    os.link(source, temporary, follow_symlinks=False)
                    os.replace(temporary, path)
                finally:
                    temporary.unlink(missing_ok=True)
            source_inode = source.stat().st_ino
            for path in paths:
                if attributes(path) != metadata or path.stat().st_ino != source_inode:
                    raise RuntimeError(f"File attributes or inode verification failed: {path}")
                if digest(path) != sha256:
                    raise RuntimeError(f"File content verification failed: {path}")
            for path, expected in before.items():
                if command_result(path) != expected:
                    raise RuntimeError(f"Command behavior changed: {path}")
            report["verified_commands"] += len(before)
        finally:
            # Linking changes directory timestamps; retain the installation's
            # original directory metadata, including nested bin/lib paths.
            for directory, info in directories.items():
                os.utime(directory, ns=(info.st_atime_ns, info.st_mtime_ns))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--snapshot", action="store_true")
    args = parser.parse_args()
    result = snapshot(args.root) if args.snapshot else deduplicate(args.root, dry_run=args.dry_run)
    print(json.dumps(result, sort_keys=True))
