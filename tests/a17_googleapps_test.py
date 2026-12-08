#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Google apps of the GApps edition reproduced from the official Pixel OTA
(vendor/aosp/googleapps): Phone, Messages, Contacts, Calendar, Clock, Photos,
Chrome and the Google WebView instead of the AOSP apps."""
import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
APPS = ROOT / "googleapps"
_spec = importlib.util.spec_from_file_location("extract_google_apps", APPS / "extract_google_apps.py")
ext = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ext)

SOURCE = json.loads((APPS / "google-apps-source.json").read_text())
BY_MODULE = {a["module"]: a for a in SOURCE["apps"]}
# The AOSP app each Google app keeps out of the product.
REPLACES = {
    "GoogleDialer": ("com.google.android.dialer", ["Dialer"]),
    "PrebuiltBugle": ("com.google.android.apps.messaging", ["messaging"]),
    "GoogleContacts": ("com.google.android.contacts", ["Contacts"]),
    "CalendarGooglePrebuilt": ("com.google.android.calendar", ["Calendar"]),
    "PrebuiltDeskClockGoogle": ("com.google.android.deskclock", ["DeskClock"]),
    "Photos": ("com.google.android.apps.photos", ["Gallery2"]),
    # Browser2 is the "WebView Browser Tester" (org.chromium.webview_shell).
    "Chrome-Stub": ("com.android.chrome", ["Browser2"]),
    "TrichromeLibrary-Stub": ("com.google.android.trichromelibrary", []),
    "WebViewGoogle-Stub": ("com.google.android.webview", ["webview"]),
}
PRIVILEGED = {"GoogleDialer", "PrebuiltBugle", "PrebuiltDeskClockGoogle"}
HEX64 = r"^[0-9a-f]{64}$"


def make_list(text: str, variable: str) -> list[str]:
    """The values of every `variable += \\` block of a makefile."""
    values = []
    for block in re.findall(rf"^{variable} \+= \\\n((?:    .*\n)+)", text, re.M):
        values += [line.strip().rstrip("\\").strip() for line in block.splitlines()]
    return values


class SourceTest(unittest.TestCase):
    def test_same_official_ota_as_gboard(self):
        gboard = json.loads((ROOT / "gboard/gboard-source.json").read_text())
        self.assertEqual(SOURCE["ota"], gboard["ota"])
        self.assertTrue(SOURCE["ota"]["url"].startswith("https://dl.google.com/dl/android/aosp/"))

    def test_the_apps_and_what_they_replace(self):
        self.assertEqual(set(BY_MODULE), set(REPLACES))
        for module, (package, overrides) in REPLACES.items():
            with self.subTest(module=module):
                app = BY_MODULE[module]
                self.assertEqual(app["package"], package)
                self.assertEqual(app["overrides"], overrides)
                self.assertEqual(app["privileged"], module in PRIVILEGED)

    def test_pinned_files(self):
        for app in SOURCE["apps"]:
            with self.subTest(module=app["module"]):
                self.assertRegex(app["signer_sha256"], HEX64)
                f = app["file"]
                self.assertRegex(f["sha256"], HEX64)
                self.assertGreater(f["size"], 0)
                # Where Pixel installs it: priv-app for the privileged apps.
                folder = "priv-app" if app["privileged"] else "app"
                self.assertRegex(f["path"], rf"^{folder}/[^/]+/[^/]+\.apk$")
                if app["module"].endswith("-Stub"):
                    self.assertEqual(f["path"], f"app/{app['module']}/{app['module']}.apk")
                    name = app["module"].removesuffix("-Stub")
                    c = app["compressed"]
                    self.assertEqual(c["path"], f"app/{name}/{name}.apk.gz")
                    self.assertRegex(c["sha256"], HEX64)
                    self.assertRegex(c["uncompressed_sha256"], HEX64)
                    self.assertGreater(c["uncompressed_size"], c["size"])
                else:
                    self.assertNotIn("compressed", app)

    def test_files_are_not_in_git(self):
        self.assertIn("/proprietary/", (APPS / ".gitignore").read_text().splitlines())
        self.assertIn("/proprietary.new/", (APPS / ".gitignore").read_text().splitlines())


class ModuleTest(unittest.TestCase):
    def test_generated_modules(self):
        bp = ext.android_bp(SOURCE)
        modules = re.findall(r"android_app_import \{\n(.*?)\n\}", bp, re.S)
        self.assertEqual(len(modules), len(SOURCE["apps"]))
        for app, body in zip(SOURCE["apps"], modules):
            with self.subTest(module=app["module"]):
                self.assertIn(f'name: "{app["module"]}",', body)
                self.assertIn(f'apk: "{app["module"]}/{Path(app["file"]["path"]).name}",', body)
                for line in ("presigned: true,", "preprocessed: true,", "product_specific: true,",
                             "dex_preopt: {\n        enabled: false,\n    },"):
                    self.assertIn(line, body)
                self.assertEqual("privileged: true," in body, app["privileged"])
                overrides = re.search(r"overrides: \[(.*)\],", body)
                self.assertEqual(json.loads(f"[{overrides.group(1)}]") if overrides else [],
                                 app["overrides"])

    def _source(self, d: Path) -> tuple[Path, Path]:
        """A pinned source of two small files, both in a cache."""
        files = {"app/A-Stub/A-Stub.apk": b"stub", "app/A/A.apk.gz": b"compressed apk"}
        cache = d / "cache"
        for rel, data in files.items():
            sha = hashlib.sha256(data).hexdigest()
            (cache / sha).mkdir(parents=True)
            (cache / sha / Path(rel).name).write_bytes(data)

        def pin(rel):
            return {"path": rel, "size": len(files[rel]), "sha256": hashlib.sha256(files[rel]).hexdigest()}
        source = {"ota": SOURCE["ota"], "apps": [{
            "module": "A-Stub", "privileged": False, "overrides": ["B"],
            "file": pin("app/A-Stub/A-Stub.apk"), "compressed": pin("app/A/A.apk.gz")}]}
        (d / "source.json").write_text(json.dumps(source))
        return d / "source.json", cache

    def test_cached_files_and_modules(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            source, cache = self._source(d)
            out = d / "proprietary"
            self.assertEqual(ext.main(["--source", str(source), "--out", str(out), "--cache", str(cache)]), 0)
            self.assertEqual((out / "A-Stub/A-Stub.apk").read_bytes(), b"stub")
            self.assertEqual((out / "A/A.apk.gz").read_bytes(), b"compressed apk")
            self.assertIn('name: "A-Stub"', (out / "Android.bp").read_text())
            self.assertFalse((d / "proprietary.new").exists())

    def test_nothing_changes_when_a_file_fails(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            source, cache = self._source(d)
            out = d / "proprietary"
            ext.main(["--source", str(source), "--out", str(out), "--cache", str(cache)])
            before = sorted(p.relative_to(out) for p in out.rglob("*"))
            # A cached file that is not the pinned one is not used: the tool
            # reads the OTA again, here a missing local one. (A new file: the
            # output is a hard link to the verified cached file, and the tool
            # replaces cached files, it never writes them in place.)
            for f in cache.rglob("A.apk.gz"):
                f.unlink()
                f.write_bytes(b"something else")
            with self.assertRaises(OSError):
                ext.main(["--source", str(source), "--out", str(out), "--cache", str(cache),
                          "--ota", str(d / "missing.zip")])
            self.assertEqual(sorted(p.relative_to(out) for p in out.rglob("*")), before)
            self.assertEqual((out / "A/A.apk.gz").read_bytes(), b"compressed apk")
            # No half-written copy is left next to it (Soong would read its Android.bp).
            self.assertFalse((d / "proprietary.new").exists())


class ProductTest(unittest.TestCase):
    MK = (APPS / "googleapps.mk").read_text()

    def test_packages(self):
        self.assertEqual(sorted(make_list(self.MK, "PRODUCT_PACKAGES")), sorted(
            list(BY_MODULE) + ["privapp-permissions-google-apps.xml",
                               "initial-package-stopped-states-google-apps.xml",
                               "FrameworksResPixelExperienceGoogleApps"]))

    def test_compressed_apks_next_to_their_stubs(self):
        expected = sorted(
            f"vendor/aosp/googleapps/proprietary/{a['module'].removesuffix('-Stub')}/"
            f"{Path(a['compressed']['path']).name}:$(TARGET_COPY_OUT_PRODUCT)/{a['compressed']['path']}"
            for a in SOURCE["apps"] if "compressed" in a)
        self.assertEqual(sorted(make_list(self.MK, "PRODUCT_COPY_FILES")), expected)

    def test_only_the_gms_product_once_extracted(self):
        common = (ROOT / "config/common.mk").read_text()
        gms = common[common.index("CUSTOM_GAPPS := MindTheGapps\n"):]
        gms = gms[:gms.index("\nendif\n") + len("\nendif\n")]
        self.assertIn("ifneq ($(wildcard vendor/aosp/googleapps/proprietary/Android.bp),)\n"
                      "$(call inherit-product, vendor/aosp/googleapps/googleapps.mk)\nendif", gms)
        self.assertEqual(common.count("vendor/aosp/googleapps/googleapps.mk)"), 1)
        before = common[:common.index("CUSTOM_GAPPS := MindTheGapps\n")]
        self.assertTrue(before.rstrip().endswith(
            "$(call inherit-product, vendor/gapps/$(TARGET_GAPPS_ARCH)/$(TARGET_GAPPS_ARCH)-vendor.mk)\n"
            "# Shown in the build information (lunch and the build server banners).".rstrip()))
        self.assertIn("ifeq ($(WITH_GMS),true)\nTARGET_GAPPS_ARCH ?= arm64", before)

    def test_configuration_modules(self):
        bp = (APPS / "Android.bp").read_text()
        for name, sub_dir in (("privapp-permissions-google-apps.xml", "permissions"),
                              ("initial-package-stopped-states-google-apps.xml", "sysconfig")):
            with self.subTest(module=name):
                self.assertRegex(bp, rf'prebuilt_etc \{{\n    name: "{re.escape(name)}",\n'
                                     rf'    src: "etc/{sub_dir}/{re.escape(name)}",\n'
                                     rf'    sub_dir: "{sub_dir}",\n    product_specific: true,\n\}}')


class PermissionsTest(unittest.TestCase):
    def test_privileged_apps_are_allowlisted(self):
        root = ET.parse(APPS / "etc/permissions/privapp-permissions-google-apps.xml").getroot()
        allow = {e.get("package"): [p.get("name") for p in e] for e in root}
        self.assertEqual(set(allow), {BY_MODULE[m]["package"] for m in PRIVILEGED})
        for package, permissions in allow.items():
            with self.subTest(package=package):
                self.assertTrue(permissions)
                self.assertEqual(permissions, sorted(set(permissions)))
                self.assertFalse(root.findall(".//deny-permission"))
        # Phone records and routes calls, Messages handles SMS and RCS.
        self.assertIn("android.permission.CAPTURE_AUDIO_OUTPUT", allow["com.google.android.dialer"])
        self.assertIn("android.permission.MODIFY_PHONE_STATE", allow["com.google.android.apps.messaging"])

    def test_not_stopped_on_the_first_boot(self):
        root = ET.parse(APPS / "etc/sysconfig/initial-package-stopped-states-google-apps.xml").getroot()
        states = {e.get("package"): e.get("stopped") for e in root.iter("initial-package-state")}
        self.assertEqual(states, {p: "false" for p in (
            "com.android.chrome", "com.google.android.apps.messaging", "com.google.android.apps.photos",
            "com.google.android.calendar", "com.google.android.contacts")})


class FrameworkDefaultsTest(unittest.TestCase):
    OVERLAY = ROOT / "overlay/a17/FrameworksResPixelExperienceGoogleApps"

    def test_default_apps(self):
        values = {e.get("name"): e.text for e in ET.parse(self.OVERLAY / "res/values/config.xml").getroot()}
        self.assertEqual(values, {
            "config_defaultDialer": BY_MODULE["GoogleDialer"]["package"],
            "config_defaultSms": BY_MODULE["PrebuiltBugle"]["package"],
            "config_systemContacts": BY_MODULE["GoogleContacts"]["package"],
            "config_systemGallery": BY_MODULE["Photos"]["package"],
            "config_dreamsDefaultComponent":
                BY_MODULE["PrebuiltDeskClockGoogle"]["package"] + "/com.android.deskclock.Screensaver",
        })

    def test_google_webview_is_the_default_implementation(self):
        providers = ET.parse(self.OVERLAY / "res/xml/config_webview_packages.xml").getroot()
        self.assertEqual(providers.tag, "webviewproviders")
        available = [p for p in providers if p.get("availableByDefault") == "true"]
        # The first provider available by default is the default one.
        webview = BY_MODULE["WebViewGoogle-Stub"]
        self.assertEqual(available[0].get("packageName"), webview["package"])
        for p in providers:
            with self.subTest(provider=p.get("packageName")):
                self.assertTrue(p.get("packageName").startswith("com.google.android.webview"))
                self.assertTrue(p.get("description"))
                self.assertIsNone(p.get("isFallback"))
                self.assertEqual(len(p.findall("signature")), 1)
        # The installed Google WebView is signed with the certificate listed for it.
        cert = base64.b64decode(available[0].find("signature").text)
        self.assertEqual(hashlib.sha256(cert).hexdigest(), webview["signer_sha256"])


if __name__ == "__main__":
    unittest.main()
