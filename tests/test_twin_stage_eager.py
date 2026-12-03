"""Optional eager transport staging must not change the canonical pack or its range."""
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from src.twin.stage_eager import stage


def digest(data):
    return hashlib.sha256(data).hexdigest()


class StageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "canonical"
        self.source.mkdir()
        self.output = self.root / "stage"
        self.header = struct.pack("<4s7I", b"NJTS", *[0] * 7)
        self.raw = struct.pack("<4s7I", b"NJTS", 0, 1, 0, 0, 0, 0, 0) + bytes(32)
        self.pack = self.raw + self.header * 2
        self.desc = {"format": "njupt-twin/1", "pack": "twin.pack", "eager": {"offset": 0, "length": 64},
                     "palette": {"offset": 64, "length": 32}, "chunks": [{"offset": 96, "length": 32}]}
        self.manifest_file = self.source / "manifest.json"
        self.pack_file = self.source / "twin.pack"
        self.manifest = json.dumps(self.desc).encode()
        self.manifest_file.write_bytes(self.manifest)
        self.pack_file.write_bytes(self.pack)

    def test_identity_exact_range_and_unchanged_inputs(self):
        receipt = stage(self.source, self.output)
        rep = receipt["representations"]["identity"]
        self.assertEqual(rep["sha256"], digest(self.raw))
        self.assertEqual(receipt["manifest_sha256"], digest(self.manifest))
        self.assertEqual(receipt["range"], {"offset": 0, "length": 64})
        self.assertEqual((self.output / rep["file"]).read_bytes(), self.raw)
        self.assertEqual(json.loads((self.output / "receipt.json").read_bytes()), receipt)
        self.assertEqual(receipt, stage(self.source, self.root / "again"))
        self.assertEqual(self.manifest_file.read_bytes(), self.manifest)
        self.assertEqual(self.pack_file.read_bytes(), self.pack)
        self.assertEqual(sorted(p.name for p in self.source.iterdir()), ["manifest.json", "twin.pack"])

    def test_cache_key_changes_even_when_length_and_manifest_do_not(self):
        first = stage(self.source, self.output)
        self.pack_file.write_bytes(self.raw[:-1] + b"\x01" + self.pack[len(self.raw):])
        second = stage(self.source, self.root / "second")
        self.assertEqual(first["range"], second["range"])
        self.assertEqual(first["manifest_sha256"], second["manifest_sha256"])
        self.assertNotEqual(first["eager_sha256"], second["eager_sha256"])
        self.assertNotEqual(first["representations"]["identity"]["file"], second["representations"]["identity"]["file"])
        self.manifest_file.write_bytes(self.manifest + b"\n")
        third = stage(self.source, self.root / "third")
        self.assertEqual(second["eager_sha256"], third["eager_sha256"])
        self.assertNotEqual(second["representations"]["identity"]["file"], third["representations"]["identity"]["file"])

    @unittest.skipUnless(shutil.which("node"), "optional build-time Node.js Brotli")
    def test_brotli_receipt_wire_and_decoded_hashes(self):
        receipt = stage(self.source, self.output, brotli=True)
        rep = receipt["representations"]["br"]
        compressed = (self.output / rep["file"]).read_bytes()
        self.assertEqual(digest(compressed), rep["sha256"])
        self.assertEqual(len(compressed), rep["bytes"])
        restored = subprocess.check_output(["node", "-e", "process.stdout.write("
            "require('node:zlib').brotliDecompressSync(require('node:fs').readFileSync(0)))"], input=compressed)
        self.assertEqual(restored, self.raw)
        self.assertEqual(digest(restored), receipt["eager_sha256"])

    def test_invalid_layout_never_produces_an_output(self):
        for path, val in [(["format"], "njupt-twin/2"), (["pack"], "../twin.pack"),
                          (["eager", "length"], True), (["eager", "offset"], 4),
                          (["palette", "offset"], 60), (["chunks", 0, "length"], 64)]:
            with self.subTest(path=path):
                desc = json.loads(self.manifest)
                entry = desc
                for key in path[:-1]:
                    entry = entry[key]
                entry[path[-1]] = val
                self.manifest_file.write_bytes(json.dumps(desc).encode())
                with self.assertRaises(ValueError):
                    stage(self.source, self.output)
                self.assertFalse(self.output.exists())

    def test_invalid_section_never_produces_an_output(self):
        for blob in [self.pack[:42], b"XXXX" + self.pack[4:], self.header + self.pack[32:]]:
            self.pack_file.write_bytes(blob)
            with self.assertRaises(ValueError):
                stage(self.source, self.output)
            self.assertFalse(self.output.exists())

    def test_reject_inside_or_overlapping_source_and_preserve_existing_output(self):
        for path in (self.source / "subdir", self.source, self.root):
            with self.assertRaises(ValueError):
                stage(self.source, path)
        self.output.mkdir()
        marker = self.output / "existing"
        marker.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            stage(self.source, self.output)
        self.assertEqual([p.name for p in self.output.iterdir()], ["existing"])
        self.assertEqual(marker.read_bytes(), b"keep")

    def test_missing_compressor_does_not_silently_publish_raw_only(self):
        with patch.dict("os.environ", {"PATH": ""}):
            with self.assertRaisesRegex(ValueError, "requires Node"):
                stage(self.source, self.output, brotli=True)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
