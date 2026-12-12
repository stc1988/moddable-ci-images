#!/usr/bin/env python3
"""Require every simulator blob to be an unchanged prefix of ESP32's layers."""
import json
import sys


def check(simulator, esp32):
    parent = simulator["layers"]
    child = esp32["layers"]
    if not parent or len(child) <= len(parent):
        raise ValueError("Expected simulator layers plus ESP32 layers")
    keys = ("digest", "size", "mediaType")
    if any(any(a[key] != b[key] for key in keys) for a, b in zip(parent, child)):
        raise ValueError("Published simulator layers are not an exact ESP32 prefix")
    return sum(layer["size"] for layer in parent)


if __name__ == "__main__":
    from pathlib import Path

    manifests = [json.loads(Path(path).read_text()) for path in sys.argv[1:]]
    size = check(*manifests)
    print(f"Shared simulator → ESP32 prefix: {size / 1_000_000:.2f} MB (compressed).")
