"""The greeting of the Google setup wizard says the name of the ROM in every language:
Pixel Experience Reborn, one word per line."""
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OVERLAY = ROOT / "rro_overlays/PixelExperienceWelcomeOverlay"


class WelcomeOverlayTest(unittest.TestCase):
    def test_targets_the_google_setup_wizard_as_a_static_overlay(self):
        overlay = ET.parse(OVERLAY / "AndroidManifest.xml").getroot().find("overlay")
        ns = "{http://schemas.android.com/apk/res/android}"
        self.assertEqual(overlay.get(ns + "targetPackage"), "com.google.android.setupwizard")
        self.assertEqual(overlay.get(ns + "isStatic"), "true")

    def test_every_language_of_the_target_says_the_rom_name(self):
        files = sorted((OVERLAY / "res").glob("values*/strings.xml"))
        self.assertGreaterEqual(len(files), 81)  # default + the 80 languages of the wizard
        for f in files:
            strings = {s.get("name"): s.text for s in ET.parse(f).getroot().findall("string")}
            self.assertEqual(strings, {"welcome_message": r"Pixel\nExperience\nReborn"}, f)

    def test_installed_only_with_gms(self):
        text = (ROOT / "config/common.mk").read_text()
        at = text.index("PixelExperienceWelcomeOverlay")
        self.assertIn("ifeq ($(WITH_GMS),true)", text[:at])
        gms = text.rindex("ifeq ($(WITH_GMS),true)", 0, at)
        self.assertNotIn("\nendif", text[gms:at])


if __name__ == "__main__":
    unittest.main()
