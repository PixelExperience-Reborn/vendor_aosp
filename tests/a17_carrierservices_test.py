"""Google Carrier Services is the pinned APK of Google Play, installed with GMS only."""
import hashlib
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "carrierservices"
SOURCE = json.loads((DIR / "carrierservices-source.json").read_text())["apk"]


class CarrierServicesTest(unittest.TestCase):
    def test_the_apk_is_the_pinned_file(self):
        data = (DIR / SOURCE["file"]).read_bytes()
        self.assertEqual(len(data), SOURCE["size"])
        self.assertEqual(hashlib.sha256(data).hexdigest(), SOURCE["sha256"])
        self.assertEqual(SOURCE["package"], "com.google.android.ims")
        self.assertTrue(data.startswith(b"PK"))

    def test_presigned_unmodified_product_app(self):
        bp = (DIR / "Android.bp").read_text()
        self.assertIn('name: "GoogleCarrierServices"', bp)
        self.assertIn('apk: "CarrierServices.apk"', bp)
        for flag in ("presigned: true", "preprocessed: true", "product_specific: true"):
            self.assertIn(flag, bp)
        self.assertNotIn("privileged", bp)

    def test_installed_only_with_gms(self):
        text = (ROOT / "config/common.mk").read_text()
        m = re.search(r"(?m)^\s+GoogleCarrierServices( \\)?$", text)
        self.assertIsNotNone(m)
        gms = text.rindex("ifeq ($(WITH_GMS),true)", 0, m.start())
        self.assertNotIn("\nendif", text[gms:m.start()])


if __name__ == "__main__":
    unittest.main()
