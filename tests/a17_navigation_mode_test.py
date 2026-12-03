#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Gesture navigation by default on the PE product (Android 17)

framework-res has config_navBarInteractionMode 0 (three buttons). The overlay of
each navigation mode (frameworks/base packages/overlays at android-17.0.0_r1:
product_specific, category com.android.internal.navigation_bar_mode) also sets the
height of the navigation bar, the gesture area and the booleans of its mode, so the
product names the gestural overlay in ro.boot.vendor.overlay.theme instead of changing
the base value: OverlayManagerServiceImpl enables a default overlay for a user only
while its category has no enabled overlay, so a new install or a factory reset starts
with gestures and a mode chosen in Settings is kept

Not an init script: init refuses exec_background of /system/bin/sh without a domain
transition, even in permissive mode (seen on mondrian with the 20261203 build)
Not an OverlayConfig of /product (overlay/config/config.xml): with that file in the
partition, OverlayConfig ignores android:isStatic and leaves every static overlay of
/product disabled (the PixelExperience ones, with the default wallpaper, the fonts and
the launcher, and the MindTheGapps ones), and a configured overlay that is not in the
partition stops zygote at boot
"""
from pathlib import Path
import importlib.util
import unittest

ROOT = Path(__file__).resolve().parents[1]
GESTURAL = "com.android.internal.systemui.navbar.gestural"
DEFAULT_PROPERTY = "ro.boot.vendor.overlay.theme=" + GESTURAL

_spec = importlib.util.spec_from_file_location(
    "a17_common_port_test", Path(__file__).with_name("a17_common_port_test.py"))
_common = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_common)


class NavigationModeDefault(unittest.TestCase):
    def test_no_overlay_config_in_the_product_partition(self):
        # A config.xml in /product/overlay disables every static overlay not listed in it.
        self.assertFalse((ROOT / "config/overlay-config").exists())
        mk = (ROOT / "config/common.mk").read_text(encoding="utf-8")
        self.assertNotIn("overlay/config/config.xml", mk)
        self.assertNotIn("overlay-config", mk)

    def test_no_init_script_for_the_navigation_mode(self):
        # init refuses exec_background of /system/bin/sh without a domain transition
        self.assertFalse((ROOT / "config/init/pe_navigation_mode.rc").exists())
        self.assertFalse((ROOT / "config/init/pe_navigation_mode.sh").exists())
        mk = (ROOT / "config/common.mk").read_text(encoding="utf-8")
        self.assertNotIn("pe_navigation_mode", mk)

    def test_default_overlay_names_only_the_gestural_overlay(self):
        # ro.boot.vendor.overlay.theme takes a list split by ";": only the navigation
        # mode goes in it, so no other category gets a default overlay by accident
        mk = (ROOT / "config/common.mk").read_text(encoding="utf-8")
        values = [l.strip().rstrip("\\").strip() for l in mk.splitlines()
                  if l.strip().startswith("ro.boot.vendor.overlay.theme=")]
        self.assertEqual(values, [DEFAULT_PROPERTY])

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
        return (set(lines["PACKAGES"].split()), set(lines["COPY"].split()),
                set(lines["PROPERTIES"].split()))

    def test_overlays_and_default_property_ship_together_in_both_editions(self):
        gapps = self.root / "vendor/gapps/arm64"
        gapps.mkdir(parents=True)
        (gapps / "arm64-vendor.mk").write_text("PRODUCT_PACKAGES += Phonesky\n")
        for gms in ("false", "true"):
            with self.subTest(WITH_GMS=gms):
                packages, copied, properties = self.product(WITH_GMS=gms)
                self.assertLessEqual({"NavigationBarModeGesturalOverlay",
                                      "NavigationBarMode3ButtonOverlay"}, packages)
                self.assertIn(DEFAULT_PROPERTY, properties)
                self.assertFalse([c for c in copied if "pe_navigation_mode" in c])
                self.assertFalse([c for c in copied if c.endswith("overlay/config/config.xml")])


if __name__ == "__main__":
    unittest.main()
