"""Google Sans Flex as the system font: the framework overlay only names families that exist."""
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OVERLAY = ROOT / "overlay/a17/FrameworksResPixelExperience/res/values/config.xml"
FONTS = ROOT / "fonts/fonts_customization.xml"
FONT_NAMES = ("config_headlineFontFamily", "config_headlineFontFamilyMedium", "config_bodyFontFamily",
              "config_bodyFontFamilyMedium", "config_clockFontFamily")


class FlexFontTest(unittest.TestCase):
    def test_the_overlay_names_defined_families(self):
        families = {f.get("name") for f in ET.parse(FONTS).getroot().findall("family")}
        strings = {s.get("name"): s.text for s in ET.parse(OVERLAY).getroot().findall("string")}
        for name in FONT_NAMES:
            self.assertIn(strings[name], families, name)
        self.assertEqual(strings["config_bodyFontFamily"], "google-sans-flex")
        self.assertEqual(strings["config_bodyFontFamilyMedium"], "google-sans-flex-medium")

    def test_the_medium_family_is_one_weight_of_the_flex_font(self):
        root = ET.parse(FONTS).getroot()
        family = next(f for f in root.findall("family") if f.get("name") == "google-sans-flex-medium")
        fonts = family.findall("font")
        self.assertEqual(len(fonts), 1)
        self.assertEqual(fonts[0].get("weight"), "500")
        self.assertEqual((fonts[0].text or "").strip(), "GoogleSansFlex-Regular.ttf")
        self.assertEqual([(a.get("tag"), a.get("stylevalue")) for a in fonts[0].findall("axis")],
                         [("wght", "500")])

    def test_the_font_file_is_packaged(self):
        self.assertIn("GoogleSansFlex-Regular.ttf", (ROOT / "config/fonts.mk").read_text())


if __name__ == "__main__":
    unittest.main()
