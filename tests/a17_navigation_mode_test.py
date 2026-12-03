#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Gesture navigation by default on the PE product (Android 17).

framework-res has config_navBarInteractionMode 0 (three buttons). The overlay of
each navigation mode (frameworks/base packages/overlays at android-17.0.0_r1:
product_specific, category com.android.internal.navigation_bar_mode) also sets the
height of the navigation bar, the gesture area and the booleans of its mode, so the
product enables the gestural overlay by default instead of changing the base value:
config/init/pe_navigation_mode.sh does it while the setup wizard has not finished.

It is not done with an OverlayConfig of /product (overlay/config/config.xml): with that
file in the partition, OverlayConfig ignores android:isStatic and leaves every static
overlay of /product disabled (the PixelExperience ones, with the default wallpaper, the
fonts and the launcher, and the MindTheGapps ones), and a configured overlay that is not
in the partition stops zygote at boot.
"""
from pathlib import Path
import importlib.util
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "config/init/pe_navigation_mode.sh"
RC = ROOT / "config/init/pe_navigation_mode.rc"
GESTURAL = "com.android.internal.systemui.navbar.gestural"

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

    def test_gestural_overlay_is_enabled_only_before_the_setup_wizard_ends(self):
        script = SCRIPT.read_text(encoding="utf-8")
        self.assertTrue(script.startswith("#!/system/bin/sh\n"))
        # a device that is already set up keeps the mode its user chose
        self.assertIn('[ "$(/system/bin/settings get secure user_setup_complete)" = "1" ] && exit 0', script)
        # exclusive in its category: the three buttons overlay is turned off, and stays mutable
        self.assertIn("/system/bin/cmd overlay enable-exclusive --user 0 --category", script)
        self.assertIn(GESTURAL, script)

    def test_init_runs_the_script_once_per_boot_after_boot_completed(self):
        rc = RC.read_text(encoding="utf-8")
        self.assertIn("on property:sys.boot_completed=1\n"
                      "    exec_background - root root -- /system/bin/sh /system_ext/bin/pe_navigation_mode.sh\n", rc)
        # init expands $ in the arguments of a command: the logic lives in the script
        self.assertNotIn("$", "\n".join(l for l in rc.splitlines() if not l.lstrip().startswith("#")))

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

    def test_overlays_script_and_init_ship_together_in_both_editions(self):
        gapps = self.root / "vendor/gapps/arm64"
        gapps.mkdir(parents=True)
        (gapps / "arm64-vendor.mk").write_text("PRODUCT_PACKAGES += Phonesky\n")
        for gms in ("false", "true"):
            with self.subTest(WITH_GMS=gms):
                packages, copied = self.product(WITH_GMS=gms)
                self.assertLessEqual({"NavigationBarModeGesturalOverlay",
                                      "NavigationBarMode3ButtonOverlay"}, packages)
                self.assertIn("vendor/aosp/config/init/pe_navigation_mode.rc:"
                              "system_ext/etc/init/pe_navigation_mode.rc", copied)
                self.assertIn("vendor/aosp/config/init/pe_navigation_mode.sh:"
                              "system_ext/bin/pe_navigation_mode.sh", copied)
                self.assertFalse([c for c in copied if c.endswith("overlay/config/config.xml")])


if __name__ == "__main__":
    unittest.main()
