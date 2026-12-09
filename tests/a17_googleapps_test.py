#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Google apps of the GApps edition reproduced from the official Pixel OTA
(vendor/aosp/googleapps): Phone, Messages, Contacts, Calendar, Clock, Photos
and Chrome instead of the AOSP apps; the WebView stays the AOSP one."""
import gzip
import hashlib
import io
import importlib.util
import json
from pathlib import Path
import re
import struct
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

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
}
PRIVILEGED = {"GoogleDialer", "PrebuiltBugle", "PrebuiltDeskClockGoogle"}
HEX64 = r"^[0-9a-f]{64}$"


def axml(elements: list[tuple[str, dict[int, tuple[int, int]]]]) -> bytes:
    """A binary XML document of flat elements: [(name, {attribute resource ID: (type, data)})]."""
    ids = sorted({i for _, attrs in elements for i in attrs})
    strings = [f"a{i:x}" for i in ids] + sorted({name for name, _ in elements})
    index = {s: n for n, s in enumerate(strings)}
    data = b"".join(struct.pack("<H", len(s)) + s.encode("utf-16-le") + b"\0\0" for s in strings)
    data += b"\0" * (-len(data) % 4)
    offsets, o = [], 0
    for s in strings:
        offsets.append(o)
        o += 2 + 2 * len(s) + 2
    pool_header = 28 + 4 * len(strings)
    pool = struct.pack("<HHIIIIII", 0x0001, 28, pool_header + len(data), len(strings), 0, 0,
                       pool_header, 0) + struct.pack(f"<{len(strings)}I", *offsets) + data
    res_map = struct.pack("<HHI", 0x0180, 8, 8 + 4 * len(ids)) + struct.pack(f"<{len(ids)}I", *ids)
    body = b""
    for name, attrs in elements:
        a = b"".join(struct.pack("<iiiHBBI", -1, index[f"a{i:x}"], -1, 8, 0, t, d)
                     for i, (t, d) in attrs.items())
        body += struct.pack("<HHIiiiiHHHHHH", 0x0102, 16, 36 + len(a), 1, -1, -1, index[name],
                            20, 20, len(attrs), 0, 0, 0) + a
        body += struct.pack("<HHIiiii", 0x0103, 16, 24, 1, -1, -1, index[name])
    doc = pool + res_map + body
    return struct.pack("<HHI", 0x0003, 8, 8 + len(doc)) + doc


def apk(multi_arch: bool = False, target_sdk: int = 36, abis: tuple[str, ...] = ()) -> bytes:
    """A minimal APK: its manifest and a native library for each ABI."""
    manifest = axml([("uses-sdk", {ext.ATTR_TARGET_SDK: (ext.TYPE_INT_DEC, target_sdk)}),
                     ("application", {ext.ATTR_MULTI_ARCH: (ext.TYPE_INT_BOOLEAN,
                                                            0xFFFFFFFF if multi_arch else 0)})])
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("AndroidManifest.xml", manifest)
        for abi in abis:
            z.writestr(f"lib/{abi}/libapp.so", b"\x7fELF")
    return out.getvalue()


# A stub and the compressed multiArch APK of a 64/32-bit build.
STUB = apk()
COMPRESSED = gzip.compress(apk(multi_arch=True, abis=("arm64-v8a", "armeabi-v7a")), mtime=0)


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
        files = {"app/A-Stub/A-Stub.apk": STUB, "app/A/A.apk.gz": COMPRESSED}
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
            self.assertEqual((out / "A-Stub/A-Stub.apk").read_bytes(), STUB)
            self.assertEqual((out / "A/A.apk.gz").read_bytes(), COMPRESSED)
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
            self.assertEqual((out / "A/A.apk.gz").read_bytes(), COMPRESSED)
            # No half-written copy is left next to it (Soong would read its Android.bp).
            self.assertFalse((d / "proprietary.new").exists())


class NativeAbiTest(unittest.TestCase):
    """The package manager of a device that also runs 32-bit apps does not install a multiArch
    app targeting SDK 35 or later without libraries for every native ABI."""

    def test_manifest_values(self):
        values = ext.manifest_values(axml([("uses-sdk", {ext.ATTR_TARGET_SDK: (ext.TYPE_INT_DEC, 36)})]))
        self.assertEqual(values, {("uses-sdk", ext.ATTR_TARGET_SDK): (ext.TYPE_INT_DEC, 36)})

    def test_installable_apps(self):
        for name, data in (
                ("64/32-bit multiArch", apk(True, 36, ("arm64-v8a", "armeabi-v7a"))),
                ("compressed", gzip.compress(apk(True, 36, ("arm64-v8a", "armeabi-v7a")))),
                ("64-bit only, not multiArch", apk(False, 36, ("arm64-v8a",))),
                ("multiArch for an older SDK", apk(True, 34, ("arm64-v8a",))),
                ("no native code", apk(True, 36)),
                ("stub", STUB)):
            with self.subTest(name):
                ext.check_native_abis("app.apk.gz" if name == "compressed" else "app.apk", data)

    def test_64_bit_only_multiarch_app_is_rejected(self):
        # The Google WebView of a 64-bit only Pixel: disabled on the first boot, no WebView left.
        for name, data in (("app.apk", apk(True, 36, ("arm64-v8a",))),
                           ("app.apk.gz", gzip.compress(apk(True, 35, ("arm64-v8a",)))),
                           ("app.apk", apk(True, 36, ("x86_64", "arm64-v8a", "armeabi-v7a")))):
            with self.subTest(name), self.assertRaisesRegex(ext.ExtractError, "multiArch"):
                ext.check_native_abis(name, data)

    def test_unreadable_apk(self):
        for name, data in (("app.apk", b"not a zip"), ("app.apk.gz", b"not gzip")):
            with self.subTest(name), self.assertRaisesRegex(ext.ExtractError, "not a readable APK"):
                ext.check_native_abis(name, data)

    def test_extraction_stops_on_it(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            bad = gzip.compress(apk(True, 36, ("arm64-v8a",)), mtime=0)
            sha = hashlib.sha256(bad).hexdigest()
            (d / "cache" / sha).mkdir(parents=True)
            (d / "cache" / sha / "A.apk.gz").write_bytes(bad)
            stub_sha = hashlib.sha256(STUB).hexdigest()
            (d / "cache" / stub_sha).mkdir(parents=True)
            (d / "cache" / stub_sha / "A-Stub.apk").write_bytes(STUB)
            source = {"ota": SOURCE["ota"], "apps": [{
                "module": "A-Stub", "privileged": False, "overrides": [],
                "file": {"path": "app/A-Stub/A-Stub.apk", "size": len(STUB), "sha256": stub_sha},
                "compressed": {"path": "app/A/A.apk.gz", "size": len(bad), "sha256": sha}}]}
            (d / "source.json").write_text(json.dumps(source))
            out = d / "proprietary"
            with self.assertRaisesRegex(ext.ExtractError, "armeabi-v7a"):
                ext.main(["--source", str(d / "source.json"), "--out", str(out),
                          "--cache", str(d / "cache")])
            self.assertFalse(out.exists())
            self.assertFalse((d / "proprietary.new").exists())


class ProductTest(unittest.TestCase):
    MK = (APPS / "googleapps.mk").read_text()

    def test_packages(self):
        self.assertEqual(sorted(make_list(self.MK, "PRODUCT_PACKAGES")), sorted(
            list(BY_MODULE) + ["privapp-permissions-google-apps.xml",
                               "initial-package-stopped-states-google-apps.xml",
                               "FrameworksResPixelExperienceGoogleApps",
                               "DocumentsUIResPixelExperienceGoogleApps"]))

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

    def test_the_aosp_webview_is_the_webview(self):
        # No Google app replaces the AOSP WebView and no overlay changes the framework default
        # (com.android.webview, frameworks/base config_webview_packages.xml): the first provider
        # available by default is the WebView, so one that is not installed leaves none.
        self.assertFalse((self.OVERLAY / "res/xml").exists())
        for app in SOURCE["apps"]:
            with self.subTest(module=app["module"]):
                self.assertNotIn("webview", app["overrides"])
                self.assertFalse(app["package"].startswith("com.google.android.webview"))
        rro = (ROOT / "config/rro_overlays.mk").read_text()
        self.assertNotIn("GoogleWebViewOverlay", rro)
        self.assertFalse((ROOT / "rro_overlays/GoogleWebViewOverlay").exists())
        overlays = [p for p in ROOT.rglob("config_webview_packages.xml") if ".git" not in p.parts]
        self.assertEqual(overlays, [])

if __name__ == "__main__":
    unittest.main()
