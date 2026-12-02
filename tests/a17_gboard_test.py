#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Gboard reproduced from the official Pixel OTA (vendor/aosp/gboard)."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("extract_gboard", ROOT / "gboard/extract_gboard.py")
gb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gb)


class SourceTest(unittest.TestCase):
    def test_pinned_official_ota(self):
        source = json.loads((ROOT / "gboard/gboard-source.json").read_text())
        ota = source["ota"]
        self.assertTrue(ota["url"].startswith("https://dl.google.com/dl/android/aosp/"))
        self.assertTrue(ota["url"].endswith("/" + ota["file"]))
        # Google names the OTA after the first 8 hex digits of its SHA-256.
        self.assertRegex(ota["sha256"], r"^[0-9a-f]{64}$")
        self.assertIn("-" + ota["sha256"][:8] + ".zip", ota["file"])
        self.assertRegex(ota["payload_metadata"]["sha256"], r"^[0-9a-f]{64}$")
        f = source["file"]
        self.assertEqual(f["package"], "com.google.android.inputmethod.latin")
        self.assertEqual(Path(f["path"]).name, source["module"] + ".apk")
        self.assertRegex(f["sha256"], r"^[0-9a-f]{64}$")

    def test_apk_is_not_in_git(self):
        self.assertIn("/proprietary/", (ROOT / "gboard/.gitignore").read_text())

    def test_module_replaces_the_aosp_keyboard(self):
        with tempfile.TemporaryDirectory() as d:
            apk = Path(d) / "LatinIMEGooglePrebuilt.apk"
            apk.write_bytes(b"PK")
            gb.write_module(Path(d) / "out", apk, "LatinIMEGooglePrebuilt")
            bp = (Path(d) / "out/Android.bp").read_text()
        self.assertIn('name: "LatinIMEGooglePrebuilt"', bp)
        self.assertIn("presigned: true", bp)
        self.assertIn("preprocessed: true", bp)
        self.assertIn("product_specific: true", bp)
        self.assertIn('overrides: ["LatinIME"]', bp)

    def test_gms_product_installs_gboard(self):
        common = (ROOT / "config/common.mk").read_text()
        gms = common[common.index("# Google keyboard and SetupWizard settings only when GMS is "
                                  "enabled.\nifeq ($(WITH_GMS),true)\n"):]
        self.assertIn("vendor/aosp/gboard/extract_gboard.py", common)
        self.assertRegex(gms, r"ifneq \(\$\(wildcard vendor/aosp/gboard/proprietary/"
                              r"LatinIMEGooglePrebuilt\.apk\),\)\nPRODUCT_PACKAGES \+= \\\n"
                              r"    LatinIMEGooglePrebuilt\nendif")


@unittest.skipUnless(shutil.which("mkfs.erofs"), "mkfs.erofs (erofs-utils) is needed")
class ErofsTest(unittest.TestCase):
    def _image(self, d: Path, *opts: str) -> tuple[Path, dict]:
        tree = d / "tree"
        files = {
            "app/LatinIMEGooglePrebuilt/LatinIMEGooglePrebuilt.apk": os.urandom(300 * 1024 + 123),
            "app/Other/Other.apk": os.urandom(5000),
            "etc/small.txt": b"inline tail",
        }
        for rel, data in files.items():
            (tree / rel).parent.mkdir(parents=True, exist_ok=True)
            (tree / rel).write_bytes(data)
        image = d / "product.img"
        subprocess.run(["mkfs.erofs", *opts, str(image), str(tree)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return image, files

    def test_reads_plain_and_chunk_based_files(self):
        for opts in ((), ("--chunksize=4096",)):
            with self.subTest(opts=opts), tempfile.TemporaryDirectory() as d:
                image, files = self._image(Path(d), *opts)
                fs = gb.Erofs(gb.ImageFile(image))
                for rel, data in files.items():
                    self.assertEqual(hashlib.sha256(fs.file(rel)).digest(),
                                     hashlib.sha256(data).digest(), rel)
                with self.assertRaises(gb.ExtractError):
                    fs.file("app/Missing/Missing.apk")


if __name__ == "__main__":
    unittest.main()
