import importlib.util
import os
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location(
    "deduplicate_tools", Path(__file__).resolve().parents[1] / "scripts/deduplicate-tools.py")
dedup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dedup)


class DeduplicateTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name) / "tools"
        self.root.mkdir()

    def file(self, name, data=b"a" * 65536, mode=0o644):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        path.chmod(mode)
        os.utime(path, ns=(1_000_000_000, 2_000_000_000))
        return path

    def test_preserves_existing_aliases_and_is_idempotent(self):
        a = self.file("v1/a")
        b = self.file("v2/b")
        alias = self.root / "v2/alias"
        os.link(b, alias)
        before = dedup.snapshot(self.root)
        expected = {p: (dedup.attributes(p), dedup.digest(p)) for p in (a, b, alias)}
        result = dedup.deduplicate(self.root)
        self.assertEqual(result["saved_bytes"], 65536)
        self.assertEqual(result["groups"], 1)
        self.assertEqual(len({p.stat().st_ino for p in expected}), 1)
        after = dedup.snapshot(self.root)
        self.assertEqual(before["files"], after["files"])
        self.assertEqual(before["unique_bytes"] - after["unique_bytes"], 65536)
        for p in expected:
            self.assertEqual((dedup.attributes(p), dedup.digest(p)), expected[p])
        self.assertEqual(dedup.deduplicate(self.root)["saved_bytes"], 0)

    def test_dry_run_does_not_relink(self):
        a, b = self.file("a"), self.file("b")
        self.assertEqual(dedup.deduplicate(self.root, dry_run=True)["saved_bytes"], 65536)
        self.assertNotEqual(a.stat().st_ino, b.stat().st_ino)

    def test_distinct_content_mode_mtime_and_small_files_stay_separate(self):
        paths = [self.file("a"), self.file("content", b"b" * 65536),
                 self.file("mode", mode=0o600), self.file("mtime"),
                 self.file("small-a", b"small"), self.file("small-b", b"small")]
        os.utime(paths[3], ns=(1_000_000_000, 3_000_000_000))
        self.assertEqual(dedup.deduplicate(self.root)["saved_bytes"], 0)
        self.assertEqual(len({p.stat().st_ino for p in paths}), len(paths))

    def test_symlink_and_external_aliases_are_excluded(self):
        a, b = self.file("a"), self.file("b")
        os.link(a, self.root.parent / "external-alias")
        (self.root / "symlink").symlink_to(b)
        outside = self.root.parent / "outside"
        outside.mkdir()
        (outside / "copy").write_bytes(b.read_bytes())
        (self.root / "linked-dir").symlink_to(outside, target_is_directory=True)
        self.assertEqual(dedup.deduplicate(self.root)["saved_bytes"], 0)
        self.assertNotEqual(a.stat().st_ino, b.stat().st_ino)
        self.assertTrue((self.root / "symlink").is_symlink())

    def test_executable_names_keep_their_behavior(self):
        data = b'#!/bin/sh\nprintf "%s\\n" "$0"\n'
        a, b = self.file("bin/first", data, 0o755), self.file("bin/second", data, 0o755)
        result = dedup.deduplicate(self.root, min_size=1)
        self.assertEqual(result["verified_commands"], 2)
        self.assertEqual(a.stat().st_ino, b.stat().st_ino)

    @unittest.skipUnless(hasattr(os, "setxattr"), "xattrs unavailable")
    def test_different_xattrs_are_not_merged(self):
        a, b = self.file("a"), self.file("b")
        name = "com.example.dedup" if os.uname().sysname == "Darwin" else "user.dedup"
        os.setxattr(a, name, b"a")
        os.setxattr(b, name, b"b")
        self.assertEqual(dedup.deduplicate(self.root)["saved_bytes"], 0)


if __name__ == "__main__":
    unittest.main()
