import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PullPerformanceTests(unittest.TestCase):
    def test_prefix_requires_digest_size_and_media_type(self):
        check = load("check-layer-prefix").check
        layer = {"digest": "sha256:a", "size": 10, "mediaType": "gzip"}
        self.assertEqual(check({"layers": [layer]}, {"layers": [layer, layer]}), 10)
        for key, value in (("digest", "sha256:b"), ("size", 11), ("mediaType", "zstd")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                check({"layers": [layer]}, {"layers": [{**layer, key: value}, layer]})
        for layers in ([], [layer]):
            with self.assertRaises(ValueError):
                check({"layers": [layer]}, {"layers": layers})

    def test_timestamped_process_log_and_failure(self):
        benchmark = load("benchmark-pull")
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            log = Path(directory) / "process.log"
            benchmark.run([sys.executable, "-c", "print('Download complete')"], log)
            self.assertRegex(log.read_text(), r"^\d{4}-\d\d-\d\dT.*\+00:00 Download complete\n$")
            with self.assertRaises(subprocess.CalledProcessError):
                benchmark.run([sys.executable, "-c", "raise SystemExit(7)"], log)

    def test_failed_pull_still_writes_result_and_stops_monitor(self):
        benchmark = load("benchmark-pull")
        monitor = Mock()
        failure = subprocess.CalledProcessError(1, ["docker", "pull"])
        with tempfile.TemporaryDirectory() as directory:
            result_dir = Path(directory) / "measurements"
            with patch.object(sys, "argv", ["benchmark", "repo@sha256:abc", "esp32", str(result_dir)]), \
                 patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(Path(directory) / "summary")}), \
                 patch.object(benchmark.subprocess, "run", return_value=Mock(returncode=1)), \
                 patch.object(benchmark.subprocess, "Popen", return_value=monitor), \
                 patch.object(benchmark, "run", side_effect=[0] * 5 + [failure]), \
                 self.assertRaises(subprocess.CalledProcessError):
                benchmark.main()
            self.assertEqual(json.loads((result_dir / "result.json").read_text())["status"], "failed")
            monitor.terminate.assert_called_once()
            monitor.wait.assert_called_once()

    def test_warm_image_is_rejected(self):
        benchmark = load("benchmark-pull")
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(sys, "argv", ["benchmark", "repo@sha256:abc", "esp32", directory]), \
             patch.object(benchmark.subprocess, "run", return_value=Mock(returncode=0)), \
             self.assertRaisesRegex(ValueError, "already present"):
            benchmark.main()

    def test_summary_reports_medians_and_rejects_missing_samples(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for compression in ("gzip", "zstd"):
                for sample, seconds in enumerate((1, 3, 8)):
                    path = root / f"{compression}-{sample}"
                    path.mkdir()
                    result = {"format": compression, "status": "passed", "compressed_bytes": 100}
                    result.update({key: seconds for key in (
                        "pull_seconds", "startup_seconds", "build_seconds", "total_seconds")})
                    (path / "result.json").write_text(json.dumps(result))
            command = [sys.executable, str(ROOT / "scripts/summarize-pulls.py"), directory, "3"]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("| gzip | 3 / 3 | pull_seconds | 3.00 | 1.00 | 8.00 |", result.stdout)
            (root / "zstd-0/result.json").write_text('{"format":"zstd","status":"failed"}')
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("Incomplete experiment", result.stdout)


if __name__ == "__main__":
    unittest.main()
