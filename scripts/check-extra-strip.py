#!/usr/bin/env python3
"""Snapshot in an image; compare JSON snapshots on the host.

docker run --rm --entrypoint python3 --mount type=bind,src=$PWD/scripts/check-extra-strip.py,dst=/tmp/check.py,readonly IMAGE /tmp/check.py > snapshot.json
python3 scripts/check-extra-strip.py before.json after.json [--unchanged]
"""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

NAMES = {"libgcc.a", "libstdc++exp.a", "libsupc++.a", "libgcov.a"}


def snapshot():
    files = {}
    other_archives = {}
    seen = set()
    total = 0
    for target in ("xtensa-esp-elf", "riscv32-esp-elf"):
        for root in sorted(Path(f"/opt/esp/tools/tools/{target}").glob(f"*/{target}")):
            for path in sorted(root.rglob("*.a")):
                if path.name not in NAMES:
                    with path.open("rb") as archive:
                        other_archives[str(path)] = hashlib.file_digest(archive, "sha256").hexdigest()
                    continue
                stat = path.stat()
                inode = (stat.st_dev, stat.st_ino)
                if inode not in seen:
                    total += stat.st_size
                    seen.add(inode)
                symbols = subprocess.check_output(
                    [str(root / f"bin/{target}-nm"), "-g", "--defined-only", str(path)],
                    stderr=subprocess.DEVNULL,
                )
                sections = subprocess.check_output(
                    [str(root / f"bin/{target}-readelf"), "-SW", str(path)],
                    stderr=subprocess.DEVNULL,
                ).decode()
                debug = sum(
                    int(size, 16)
                    for size in re.findall(
                        r"\[\s*\d+\]\s+\.(?:z?debug\S*)\s+\S+\s+\S+\s+\S+\s+([0-9a-fA-F]+)",
                        sections,
                    )
                )
                with path.open("rb") as archive:
                    digest = hashlib.file_digest(archive, "sha256").hexdigest()
                files[str(path)] = {
                    "sha256": digest,
                    "symbols": hashlib.sha256(symbols).hexdigest(),
                    "debug_bytes": debug,
                }
    if not files:
        raise SystemExit("No extra archives found")
    print(json.dumps({"unique_bytes": total, "files": files,
                      "other_archives": other_archives}, indent=2))


def compare():
    before, after = (json.loads(Path(p).read_text()) for p in sys.argv[1:3])
    unchanged = "--unchanged" in sys.argv[3:]
    if before["files"].keys() != after["files"].keys():
        raise SystemExit("Archive path set changed")
    errors = []
    if before["other_archives"] != after["other_archives"]:
        errors.append("An archive outside the extra strip set changed")
    for path, old in before["files"].items():
        new = after["files"][path]
        if old["symbols"] != new["symbols"]:
            errors.append(f"Link symbols changed: {path}")
        if unchanged:
            if old["sha256"] != new["sha256"]:
                errors.append(f"Disabled strip changed archive: {path}")
        elif old["debug_bytes"] and new["debug_bytes"] >= old["debug_bytes"]:
            errors.append(f"Debug sections not reduced: {path}")
    if not unchanged and after["unique_bytes"] >= before["unique_bytes"]:
        errors.append("No size reduction")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"PASS: {len(before['files'])} archives; unique bytes "
          f"{before['unique_bytes']} -> {after['unique_bytes']}")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        snapshot()
    else:
        compare()
