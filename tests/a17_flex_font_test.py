"""Google Sans Flex as the system font: the overlay only names families that exist."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OVERLAY = ROOT / "rro_overlays/PixelExperienceFlexFontOverlay"
NS = "{http://schemas.android.com/apk/res/android}"


class FlexFontTest(unittest.TestCase):
    def test_overlay_names_defined_families(self):
        families = {f.get("name") for f in ET.parse(ROOT / "fonts/fonts_customization.xml").getroot().findall("family")}
        strings = {s.get("name"): s.text for s in ET.parse(OVERLAY / "res/values/strings.xml").getroot().findall("string")}
        self.assertEqual(sorted(strings), ["config_bodyFontFamily", "config_bodyFontFamilyMedium",
                                           "config_headlineFontFamily", "config_headlineFontFamilyMedium"])
        for name, family in strings.items():
            self.assertIn(family, families, name)

    def test_medium_family_is_one_weight_of_the_flex_font(self):
        root = ET.parse(ROOT / "fonts/fonts_customization.xml").getroot()
        family = next(f for f in root.findall("family") if f.get("name") == "google-sans-flex-medium")
        fonts = family.findall("font")
        self.assertEqual(len(fonts), 1)
        self.assertEqual(fonts[0].get("weight"), "500")
        self.assertEqual((fonts[0].text or "").strip(), "GoogleSansFlex-Regular.ttf")
        self.assertEqual([(a.get("tag"), a.get("stylevalue")) for a in fonts[0].findall("axis")], [("wght", "500")])

    def test_overlay_is_static_above_the_pixel_config_and_listed(self):
        overlay = ET.parse(OVERLAY / "AndroidManifest.xml").getroot().find("overlay")
        base = ET.parse(ROOT / "rro_overlays/PixelConfigOverlayCommon/AndroidManifest.xml").getroot().find("overlay")
        self.assertEqual(overlay.get(NS + "targetPackage"), "android")
        self.assertEqual(overlay.get(NS + "isStatic"), "true")
        self.assertGreater(int(overlay.get(NS + "priority")), int(base.get(NS + "priority")))
        self.assertRegex((ROOT / "config/rro_overlays.mk").read_text(), r"(?m)^\s+PixelExperienceFlexFontOverlay( \\)?$")

    def test_the_font_file_is_packaged(self):
        self.assertIn("GoogleSansFlex-Regular.ttf", (ROOT / "config/fonts.mk").read_text())


if __name__ == "__main__":
    unittest.main()
