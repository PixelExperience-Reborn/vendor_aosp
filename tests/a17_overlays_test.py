#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Runtime resource overlays of the PE product on Android 17 (overlay/a17).

They replace the legacy static overlay/common, which stays opt-in behind
PE_A17_PORT_LEGACY_OVERLAYS. Every resource they set must exist in its target
on Android 17 (checked against android-17.0.0_r1): a name the target no
longer defines is ignored at runtime and the value lost. Add a name to
VERIFIED_A17 only after checking it there.
"""
from pathlib import Path
import importlib.util
import re
import struct
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OVERLAYS = ROOT / "overlay/a17"
ANDROID_NS = "{http://schemas.android.com/apk/res/android}"

VERIFIED_A17 = {
    "com.android.wallpaper": {"themed_icon_metadata_key"},
    "com.android.systemui": {"config_preferredScreenshotEditor", "custom_lockscreen_shortcuts_enabled",
                             "config_keyguardQuickAffordanceDefaults"},
    "com.android.settings": {"config_wallpaper_picker_package", "config_wallpaper_picker_class",
                             "config_styles_and_wallpaper_picker_class"},
    "android": {"config_enableMultiUserUI", "config_multiuserMaximumUsers",
                "config_supportLongPressPowerWhenNonInteractive", "config_ntpServers",
                "config_enableAutoPowerModes", "config_icon_mask", "config_headlineFontFamily",
                "config_headlineFontFamilyMedium", "config_bodyFontFamily",
                "config_bodyFontFamilyMedium", "config_clockFontFamily",
                "config_defaultAutofillService", "config_defaultCredentialManagerHybridService",
                "config_defaultDialer", "config_defaultSms", "config_systemContacts",
                "config_systemGallery", "config_dreamsDefaultComponent",
                "config_defaultContextualSearchPackageName", "config_defaultContextualSearchKey",
                "config_defaultContextualSearchEnabled",
                "config_defaultContextualSearchLegacyEnabled", "config_defaultNightMode"},
    "com.android.providers.settings": {"def_immersive_mode_confirmations"},
    "com.android.launcher3": {"fallback_search_package_name", "wallpaper_picker_package"},
    # Added to the overlayable DocumentsUICustomization of the PE DocumentsUI
    # (packages/apps/DocumentsUI in the manifest), not android-17.0.0_r1.
    "com.android.documentsui": {"preferred_viewer_package"},
}
# Legacy overlay/common names Android 17 does not define, or that belong to a
# device tree, or to MindTheGapps' own overlays (config_persistentDataPackageName).
NOT_HERE = {"global_device_configs_override", "config_globallyDisabledComponents", "config_ntpServer",
            "config_lockscreenAntiFalsingClassifierEnabled", "config_gesture_settings_enabled",
            "status_bar_height_default", "status_bar_height_portrait", "config_setColorTransformAccelerated",
            "config_persistentDataPackageName"}
EXPECTED = {"FrameworksResPixelExperience", "FrameworksResPixelExperienceGms",
            "FrameworksResPixelExperienceGoogleApps", "SettingsProviderResPixelExperience",
            "ThemePickerResPixelExperience", "Launcher3ResPixelExperienceGms",
            "Launcher3ResPixelExperience", "SystemUIResPixelExperienceGms",
            "DocumentsUIResPixelExperienceGoogleApps", "SystemUIResPixelExperience",
            "SettingsResPixelExperience"}
# Modules an overlay keeps out of the product (Android.bp overrides).
OVERRIDES = {"Launcher3ResPixelExperienceGms": '"QuickSearchBox"'}

_spec = importlib.util.spec_from_file_location("a17_common_port_test", Path(__file__).with_name(
    "a17_common_port_test.py"))
_common = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_common)


class Aosp17OverlaysTest(unittest.TestCase):
    def test_overlays_are_valid_and_verified(self):
        found = {d.name for d in OVERLAYS.iterdir() if d.is_dir()}
        self.assertEqual(found, EXPECTED)
        packages = set()
        for name in sorted(found):
            with self.subTest(overlay=name):
                d = OVERLAYS / name
                overrides = rf'\s+overrides: \[{OVERRIDES[name]}\],' if name in OVERRIDES else ""
                self.assertRegex((d / "Android.bp").read_text(),
                                 rf'runtime_resource_overlay \{{\s+name: "{name}",\s+product_specific: true,'
                                 rf'{overrides}\s+\}}')
                manifest = ET.parse(d / "AndroidManifest.xml").getroot()
                overlay = manifest.find("overlay")
                attrs = {k.replace(ANDROID_NS, ""): v for k, v in overlay.attrib.items()}
                self.assertEqual(attrs["isStatic"], "true")
                self.assertNotIn(manifest.get("package"), packages)
                packages.add(manifest.get("package"))
                target = attrs["targetPackage"]
                for f in sorted((d / "res").glob("values*/*.xml")):
                    for element in ET.parse(f).getroot():
                        n = element.get("name")
                        self.assertIn(n, VERIFIED_A17[target], f"{f}: {n}")
                        self.assertNotIn(n, NOT_HERE)

    def test_pixel_icon_shape_and_fonts(self):
        """Circle icon mask and the Google Sans families, each one a named
        family the product installs (fonts_customization.xml)."""
        values = {e.get("name"): e.text for e in ET.parse(
            OVERLAYS / "FrameworksResPixelExperience/res/values/config.xml").getroot()}
        self.assertTrue(values["config_icon_mask"].startswith("M50 0C77.6 0 100 22.4"))
        families = {e.get("name") for e in ET.parse(ROOT / "fonts/fonts_customization.xml").getroot()}
        for key in ("config_headlineFontFamily", "config_headlineFontFamilyMedium",
                    "config_bodyFontFamily", "config_bodyFontFamilyMedium", "config_clockFontFamily"):
            self.assertIn(values[key], families, key)

    def test_dark_theme_by_default(self):
        """MODE_NIGHT_YES from the first boot, the setup wizard included: the
        legacy PixelConfigOverlay2021 that set it is not built on Android 17."""
        values = {e.get("name"): e.text for e in ET.parse(
            OVERLAYS / "FrameworksResPixelExperience/res/values/config.xml").getroot()}
        self.assertEqual(values["config_defaultNightMode"], "2")

    def test_default_wallpaper(self):
        """The PE default wallpaper (home and lock screen: Android 17 uses
        R.drawable.default_wallpaper for both). A portrait sRGB PNG of about
        the phone aspect ratio, without metadata chunks."""
        res = OVERLAYS / "FrameworksResPixelExperience/res"
        drawables = sorted(str(f.relative_to(res)) for f in res.glob("drawable*/*"))
        self.assertEqual(drawables, ["drawable-nodpi/default_wallpaper.png"])
        data = (res / "drawable-nodpi/default_wallpaper.png").read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        chunks, i = [], 8
        while i < len(data):
            length, kind = struct.unpack(">I4s", data[i:i + 8])
            chunks.append(kind.decode())
            i += 12 + length
        self.assertEqual(set(chunks), {"IHDR", "sRGB", "IDAT", "IEND"})
        width, height = struct.unpack(">II", data[16:24])
        self.assertGreaterEqual(width, 1080)
        self.assertAlmostEqual(width / height, 9 / 20, delta=0.01)

    def test_themed_icons(self):
        """Wallpaper & style offers the themed (Monet) icon style only when the
        home activity names the launcher provider under themed_icon_metadata_key.
        AOSP Launcher3 serves themed icons from the provider it names under
        com.android.launcher3.grid.control, the key of the app grid."""
        values = {e.get("name"): e.text for e in ET.parse(
            OVERLAYS / "ThemePickerResPixelExperience/res/values/config.xml").getroot()}
        self.assertEqual(values, {"themed_icon_metadata_key": "com.android.launcher3.grid.control"})

    def test_google_search_bar(self):
        """GApps edition: the hotseat search bar of Launcher3 (OSEManager) uses
        the Google app. Its default engine is the system app that handles
        global search, and only without one fallback_search_package_name, so
        the overlay also keeps AOSP QuickSearchBox out of the product."""
        d = OVERLAYS / "Launcher3ResPixelExperienceGms"
        values = {e.get("name"): e.text for e in ET.parse(d / "res/values/config.xml").getroot()}
        self.assertEqual(values, {"fallback_search_package_name": "com.google.android.googlequicksearchbox"})
        self.assertIn('overrides: ["QuickSearchBox"],', (d / "Android.bp").read_text())

    def test_wallpaper_and_style_without_a_chooser(self):
        """The home screen menu sends ACTION_SET_WALLPAPER to ThemePicker only,
        whose single handler of it is CustomizationPickerActivity, so Live
        wallpapers and Photos are not offered first. Both editions ship it."""
        d = OVERLAYS / "Launcher3ResPixelExperience"
        values = {e.get("name"): e.text for e in ET.parse(d / "res/values/config.xml").getroot()}
        self.assertEqual(values, {"wallpaper_picker_package": "com.android.wallpaper"})
        common = (ROOT / "config/common.mk").read_text()
        self.assertRegex(common, r"PRODUCT_PACKAGES \+= \\\n    ThemePicker \\\n"
                                 r"(    \w+ \\\n)*    Launcher3ResPixelExperience\n")

    def test_lock_screen_shortcuts(self):
        """Both editions: the shortcuts of the lock screen can be chosen, each
        slot also set to None, in Wallpaper & style. Until then the flashlight
        is on the left and the camera on the right. Without
        custom_lockscreen_shortcuts_enabled System UI keeps its defaults and
        Settings shows no Shortcuts entry."""
        root = ET.parse(OVERLAYS / "SystemUIResPixelExperience/res/values/config.xml").getroot()
        self.assertEqual(root.find("bool[@name='custom_lockscreen_shortcuts_enabled']").text, "true")
        defaults = root.find("string-array[@name='config_keyguardQuickAffordanceDefaults']")
        self.assertEqual([i.text for i in defaults], ["bottom_start:flashlight", "bottom_end:camera"])
        self.assertEqual(len(root), 2)

    def test_settings_opens_wallpaper_and_style(self):
        """The Shortcuts entry of the lock screen settings (and the power button
        tip) send ACTION_SET_WALLPAPER to config_wallpaper_picker_package with
        destination=quick_affordances; Settings, the AOSP value, has no activity
        for it. The top level entry opens the same exported alias of
        ThemePicker, the only handler of that action in its package."""
        values = {e.get("name"): e.text for e in ET.parse(
            OVERLAYS / "SettingsResPixelExperience/res/values/config.xml").getroot()}
        picker = "com.android.customization.picker.CustomizationPickerActivity"
        self.assertEqual(values, {"config_wallpaper_picker_package": "com.android.wallpaper",
                                  "config_wallpaper_picker_class": picker,
                                  "config_styles_and_wallpaper_picker_class": picker})

    def test_screenshots_are_edited_in_markup(self):
        """GApps edition: "Edit" of a screenshot opens Markup of MindTheGapps,
        as on Pixel. config_preferredScreenshotEditor is used only while the
        activity is installed (ActionIntentCreator); config_screenshotEditor
        stays unset, so without Markup the chooser is offered."""
        values = {e.get("name"): e.text for e in ET.parse(
            OVERLAYS / "SystemUIResPixelExperienceGms/res/values/config.xml").getroot()}
        self.assertEqual(values, {"config_preferredScreenshotEditor":
                                  "com.google.android.markup/com.google.android.markup.AnnotateActivity"})

    def test_files_opens_images_in_photos(self):
        """Google apps: images and videos opened in Files go to Photos. The
        string is overlayable only through DocumentsUICustomization."""
        d = OVERLAYS / "DocumentsUIResPixelExperienceGoogleApps"
        values = {e.get("name"): e.text for e in ET.parse(d / "res/values/config.xml").getroot()}
        self.assertEqual(values, {"preferred_viewer_package": "com.google.android.apps.photos"})
        overlay = ET.parse(d / "AndroidManifest.xml").getroot().find("overlay")
        self.assertEqual(overlay.get(ANDROID_NS + "targetName"), "DocumentsUICustomization")
        self.assertIn("    DocumentsUIResPixelExperienceGoogleApps",
                      (ROOT / "googleapps/googleapps.mk").read_text())

    def test_circle_to_search(self):
        """GApps edition: the Google app handles contextual search, with the
        values of Pixel (PixelConfigOverlayCommon). Without a package the
        system does not start ContextualSearchManagerService and a long press
        of the navigation handle does nothing. The vanilla edition has no
        Google app and leaves it unset."""
        gms = {e.get("name"): e.text for e in ET.parse(
            OVERLAYS / "FrameworksResPixelExperienceGms/res/values/config.xml").getroot()}
        self.assertEqual({k: v for k, v in gms.items() if "ContextualSearch" in k}, {
            "config_defaultContextualSearchPackageName": "com.google.android.googlequicksearchbox",
            "config_defaultContextualSearchKey": "omni.entry_point",
            "config_defaultContextualSearchEnabled": "omni.enable_cs_helper",
            "config_defaultContextualSearchLegacyEnabled": "omni.enable_vis",
        })
        for f in (OVERLAYS / "FrameworksResPixelExperience/res").glob("values*/*.xml"):
            self.assertNotIn("ContextualSearch", f.read_text(), f)

    def test_ntp_servers_of_china_keep_a_fallback(self):
        root = ET.parse(OVERLAYS / "FrameworksResPixelExperience/res/values-mcc460/config.xml").getroot()
        servers = [i.text for i in root.find("string-array[@name='config_ntpServers']")]
        self.assertTrue(all(re.fullmatch(r"ntp://[a-z0-9.-]+", s) for s in servers), servers)
        self.assertEqual(servers[-1], "ntp://time.android.com")


class Aosp17OverlaysInProduct(unittest.TestCase):
    # The product make harness of a17_common_port_test, without its tests.
    setUp = _common.HistoricalPeCommonOnAosp17.setUp
    make = _common.HistoricalPeCommonOnAosp17.make

    def packages(self, **variables):
        p = self.make(**variables)
        self.assertEqual(p.returncode, 0, p.stderr)
        line = next(l for l in p.stdout.splitlines() if l.startswith("PACKAGES="))
        return set(line.split("=", 1)[1].split())

    def test_vanilla_edition(self):
        packages = self.packages(WITH_GMS="false")
        self.assertLessEqual({"FrameworksResPixelExperience", "SettingsProviderResPixelExperience",
                              "ThemePickerResPixelExperience", "ThemePicker", "ThemesStub",
                              "Launcher3ResPixelExperience", "SystemUIResPixelExperience",
                              "SettingsResPixelExperience"}, packages)
        self.assertNotIn("FrameworksResPixelExperienceGms", packages)
        self.assertNotIn("Launcher3ResPixelExperienceGms", packages)
        self.assertNotIn("SystemUIResPixelExperienceGms", packages)

    def test_gapps_edition(self):
        gapps = self.root / "vendor/gapps/arm64"
        gapps.mkdir(parents=True)
        (gapps / "arm64-vendor.mk").write_text("PRODUCT_PACKAGES += Phonesky\n")
        packages = self.packages(WITH_GMS="true")
        self.assertLessEqual({"FrameworksResPixelExperience", "SettingsProviderResPixelExperience",
                              "FrameworksResPixelExperienceGms", "ThemePickerResPixelExperience",
                              "ThemePicker", "ThemesStub", "Launcher3ResPixelExperienceGms",
                              "Launcher3ResPixelExperience", "SystemUIResPixelExperienceGms",
                              "SystemUIResPixelExperience", "SettingsResPixelExperience",
                              "Phonesky"}, packages)


if __name__ == "__main__":
    unittest.main()
