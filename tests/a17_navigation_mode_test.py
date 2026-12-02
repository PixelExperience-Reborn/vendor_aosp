#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Gesture navigation by default on the PE product (Android 17).

framework-res has config_navBarInteractionMode 0 (three buttons). The overlay of
each navigation mode (frameworks/base packages/overlays at android-17.0.0_r1:
product_specific, category com.android.internal.navigation_bar_mode) also sets the
height of the navigation bar, the gesture area and the booleans of its mode, so the
product enables the gestural overlay by default with the OverlayConfig of /product
(/product/overlay/config/config.xml) instead of changing the base value.

OverlayConfig throws at boot (zygote) when a configured overlay is not in the
partition of the file, so the file and the overlays are tested to ship together.
"""
from pathlib import Path
import importlib.util
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config/overlay-config/config.xml"
GESTURAL = "com.android.internal.systemui.navbar.gestural"

_spec = importlib.util.spec_from_file_location(
    "a17_common_port_test", Path(__file__).with_name("a17_common_port_test.py"))
_common = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_common)


class NavigationModeConfigTest(unittest.TestCase):
    def test_gestural_overlay_is_enabled_by_default_and_stays_mutable(self):
        root = ET.parse(CONFIG).getroot()
        self.assertEqual(root.tag, "config")  # the root OverlayConfigParser expects
        self.assertEqual([dict(o.attrib) for o in root],
                         [{"package": GESTURAL, "enabled": "true", "mutable": "true"}])

    def test_base_navigation_mode_is_not_changed(self):
        # A base value of 2 would keep the dimensions of three buttons (the mode
        # overlays carry the dimensions of their mode), and going back to three
        # buttons would not restore them.
        for f in sorted((ROOT / "overlay").rglob("*.xml")):
            self.assertNotIn("config_navBarInteractionMode", f.read_text(encoding="utf-8"), str(f))


class NavigationModeInProduct(unittest.TestCase):
    # The product make harness of a17_common_port_test, without its tests.
    setUp = _common.HistoricalPeCommonOnAosp17.setUp
    make = _common.HistoricalPeCommonOnAosp17.make

    def product(self, **variables):
        p = self.make(**variables)
        self.assertEqual(p.returncode, 0, p.stderr)
        lines = dict(l.split("=", 1) for l in p.stdout.splitlines() if "=" in l)
        return set(lines["PACKAGES"].split()), set(lines["COPY"].split())

    def test_config_and_overlays_ship_together_in_both_editions(self):
        gapps = self.root / "vendor/gapps/arm64"
        gapps.mkdir(parents=True)
        (gapps / "arm64-vendor.mk").write_text("PRODUCT_PACKAGES += Phonesky\n")
        for gms in ("false", "true"):
            with self.subTest(WITH_GMS=gms):
                packages, copied = self.product(WITH_GMS=gms)
                self.assertLessEqual({"NavigationBarModeGesturalOverlay",
                                      "NavigationBarMode3ButtonOverlay"}, packages)
                self.assertIn("vendor/aosp/config/overlay-config/config.xml:"
                              "product/overlay/config/config.xml", copied)


if __name__ == "__main__":
    unittest.main()
