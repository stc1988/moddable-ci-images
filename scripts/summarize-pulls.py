#!/usr/bin/env python3
"""Summarize independent cold samples without hiding failures."""
import json
from pathlib import Path
import statistics
import sys

results = [json.loads(p.read_text()) for p in Path(sys.argv[1]).rglob("result.json")]
expected = int(sys.argv[2])
print("| Format | Passed / expected | Measurement | Median | Min | Max |")
print("| --- | ---: | --- | ---: | ---: | ---: |")
complete = True
for compression in ("baseline", "hardlinks"):
    samples = [r for r in results if r["format"] == compression and r["status"] == "passed"]
    complete &= len(samples) == expected
    for key in ("pull_seconds", "startup_seconds", "build_seconds", "total_seconds", "compressed_bytes"):
        values = [r[key] for r in samples]
        if values:
            print(f"| {compression} | {len(samples)} / {expected} | {key} | "
                  f"{statistics.median(values):.2f} | {min(values):.2f} | {max(values):.2f} |")
        else:
            print(f"| {compression} | 0 / {expected} | {key} | — | — | — |")
if not complete:
    print("\nIncomplete experiment: inspect failed or missing samples before comparing.")
    sys.exit(1)
