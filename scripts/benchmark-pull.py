#!/usr/bin/env python3
"""Measure one immutable image on a fresh Linux runner; retain failed results too."""
import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def run(command, log):
    start = time.monotonic()
    with log.open("w") as output, subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1) as process:
        for line in process.stdout:
            stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
            output.write(f"{stamp} {line}")
            output.flush()
            print(line, end="", flush=True)
        code = process.wait()
    elapsed = time.monotonic() - start
    if code:
        raise subprocess.CalledProcessError(code, command)
    return elapsed


def main():
    image, target, directory = sys.argv[1:]
    if "@sha256:" not in image or target not in ("esp32", "simulator"):
        raise ValueError("Use an immutable digest and target esp32 or simulator")
    output = Path(directory)
    output.mkdir(parents=True, exist_ok=True)
    result = {"image": image, "target": target, "status": "failed",
              "runner_image": os.environ.get("ImageVersion"),
              "format": os.environ.get("COMPRESSION"), "sample": os.environ.get("SAMPLE")}
    # Do not silently count a warm pull as a cold sample.
    if subprocess.run(["docker", "image", "inspect", image], stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL).returncode == 0:
        raise ValueError("Image is already present; use a fresh runner")
    for name, command in (("docker-version", ["docker", "version"]),
                          ("docker-info", ["docker", "info"]),
                          ("cpu", ["lscpu"]), ("disks", ["lsblk"]),
                          ("kernel", ["uname", "-a"])):
        run(command, output / f"{name}.log")
    stats = (output / "vmstat.log").open("w")
    monitor = subprocess.Popen(["vmstat", "-w", "1"], stdout=stats)
    try:
        result["pull_seconds"] = run(["docker", "pull", image], output / "pull.log")
        result["startup_seconds"] = run(
            ["docker", "run", "--rm", "--pull=never", image,
             "cat", "/opt/moddable/.release-version"], output / "startup.log")
        command = ["docker", "run", "--rm", "--pull=never"]
        if target == "esp32":
            command += ["-w", "/workspace/esp32-smoke", "--mount",
                        f"type=bind,src={Path.cwd()}/examples/esp32-smoke,dst=/workspace/esp32-smoke,readonly",
                        image, "mcconfig", "-d", "-m", "-p", "esp32/m5stack_cores3", "-t", "build", "-o", "/tmp"]
        else:
            command += ["-w", "/opt/moddable/tools/test262", "--mount",
                        f"type=bind,src={Path.cwd()}/scripts/test-simulator.mjs,dst=/tmp/test-simulator.mjs,readonly",
                        image, "node", "/tmp/test-simulator.mjs"]
        result["build_seconds"] = run(command, output / "build.log")
        result["total_seconds"] = sum(result[key] for key in
                                      ("pull_seconds", "startup_seconds", "build_seconds"))
        manifest = json.loads(subprocess.check_output(
            ["docker", "buildx", "imagetools", "inspect", "--raw", image], text=True))
        (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        result["compressed_bytes"] = sum(layer["size"] for layer in manifest["layers"])
        result["status"] = "passed"
    finally:
        monitor.terminate()
        monitor.wait()
        stats.close()
        (output / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        with open(os.environ.get("GITHUB_STEP_SUMMARY", os.devnull), "a") as summary:
            summary.write(f"### {result['format']} · sample {result['sample']} · {result['status']}\n\n")
            summary.write(f"`{image}`\n\n| Measurement | Seconds |\n| --- | ---: |\n")
            for key, value in result.items():
                if key.endswith("_seconds"):
                    summary.write(f"| {key} | {value:.2f} |\n")


if __name__ == "__main__":
    main()
